"""Dependency-free per-IP sliding-window HTTP rate limiter and proxy IP resolver.

Design & Deployment Limitation Notice:
- Stores per-client sliding timestamps in process-local memory protected by an
  async lock and bounded via OrderedDict LRU eviction (`max_clients`).
- Zero third-party dependencies are required (avoiding slowapi/limits overhead
  while matching the existing OFF SlidingWindowRateLimiter pattern).
- Single-process scope: each FastAPI/Uvicorn worker maintains an independent
  window. Multi-worker deployments must enforce global rate limits at a shared
  edge proxy or replace this store with a shared Redis backend.
"""

from __future__ import annotations

import asyncio
import ipaddress
import math
import time
from collections import OrderedDict, deque
from dataclasses import dataclass
from typing import TYPE_CHECKING

from fastapi import Request  # noqa: TC002 -- runtime FastAPI DI parameter

from app.config import settings

if TYPE_CHECKING:
    from collections.abc import Sequence

IPNetwork = ipaddress.IPv4Network | ipaddress.IPv6Network
IPAddress = ipaddress.IPv4Address | ipaddress.IPv6Address


class HttpRateLimitExceededError(Exception):
    """Raised when a client exceeds the HTTP ingress rate limit."""

    def __init__(self, *, retry_after_seconds: int, client_ip_bucket: str) -> None:
        self.retry_after_seconds = max(1, retry_after_seconds)
        self.client_ip_bucket = client_ip_bucket
        super().__init__("Too many product lookup requests. Please retry later.")


@dataclass(frozen=True, slots=True)
class RateLimitDecision:
    """Outcome of a single per-client sliding-window check."""

    allowed: bool
    limit: int
    remaining: int
    retry_after_seconds: int


def _parse_ip(raw: str | None) -> IPAddress | None:
    if not raw:
        return None
    cleaned = raw.strip()
    if not cleaned:
        return None
    try:
        return ipaddress.ip_address(cleaned)
    except ValueError:
        return None


def _is_trusted_proxy(addr: IPAddress, trusted_networks: tuple[IPNetwork, ...]) -> bool:
    return any(addr in net for net in trusted_networks)


def resolve_client_ip(
    *,
    peer_host: str | None,
    x_forwarded_for: str | Sequence[str] | None,
    trusted_networks: tuple[IPNetwork, ...],
) -> str:
    """Resolve client IP bucket enforcing explicit trusted-proxy CIDR boundaries.

    - If trusted_networks is empty OR peer_host is not inside trusted_networks,
      X-Forwarded-For is ignored completely to prevent header spoofing.
    - Accepts either a single header string or multiple raw X-Forwarded-For header
      lines (combined left-to-right into one forwarding chain).
    - When peer_host IS inside trusted_networks, the rightmost untrusted IP in
      X-Forwarded-For is selected; malformed/missing XFF falls back safely to
      direct peer_host.
    """
    peer_ip = _parse_ip(peer_host)
    if not trusted_networks or peer_ip is None or not _is_trusted_proxy(peer_ip, trusted_networks):
        if peer_ip is not None:
            return str(peer_ip)
        cleaned_peer = (peer_host or "").strip()
        return cleaned_peer if cleaned_peer else "unknown"

    combined_xff = (
        x_forwarded_for
        if isinstance(x_forwarded_for, str)
        else ",".join(x_forwarded_for)
        if x_forwarded_for
        else ""
    )
    if not combined_xff:
        return str(peer_ip)

    parsed_chain: list[IPAddress] = []
    for raw_part in combined_xff.split(","):
        parsed = _parse_ip(raw_part)
        if parsed is None:
            # Fail closed to direct trusted peer on malformed proxy chain
            return str(peer_ip)
        parsed_chain.append(parsed)

    for candidate in reversed(parsed_chain):
        if not _is_trusted_proxy(candidate, trusted_networks):
            return str(candidate)

    # Every hop was a trusted proxy; fall back to leftmost parsed hop deterministically
    return str(parsed_chain[0]) if parsed_chain else str(peer_ip)


class PerIpSlidingWindowLimiter:
    """Bounded process-local per-IP sliding-window HTTP ingress rate limiter."""

    def __init__(
        self,
        *,
        max_requests: int,
        window_seconds: float = 60.0,
        max_clients: int = 10_000,
    ) -> None:
        if max_requests < 1:
            raise ValueError("max_requests must be >= 1.")
        if window_seconds <= 0:
            raise ValueError("window_seconds must be positive.")
        if max_clients < 1:
            raise ValueError("max_clients must be >= 1.")
        self._max_requests = max_requests
        self._window_seconds = window_seconds
        self._max_clients = max_clients
        self._lock = asyncio.Lock()
        self._buckets: OrderedDict[str, deque[float]] = OrderedDict()

    @property
    def max_requests(self) -> int:
        return self._max_requests

    async def check(self, client_key: str, *, now: float | None = None) -> RateLimitDecision:
        """Evaluate and record one request for client_key within the active sliding window."""
        current = time.monotonic() if now is None else now
        cutoff = current - self._window_seconds

        async with self._lock:
            bucket = self._buckets.get(client_key)
            if bucket is None:
                while len(self._buckets) >= self._max_clients:
                    self._buckets.popitem(last=False)
                bucket = deque()
                self._buckets[client_key] = bucket
            else:
                self._buckets.move_to_end(client_key)

            while bucket and bucket[0] <= cutoff:
                bucket.popleft()

            if len(bucket) >= self._max_requests:
                retry_after = max(1, math.ceil((bucket[0] + self._window_seconds) - current))
                return RateLimitDecision(
                    allowed=False,
                    limit=self._max_requests,
                    remaining=0,
                    retry_after_seconds=retry_after,
                )

            bucket.append(current)
            remaining = max(0, self._max_requests - len(bucket))
            return RateLimitDecision(
                allowed=True,
                limit=self._max_requests,
                remaining=remaining,
                retry_after_seconds=0,
            )


def get_http_rate_limiter(request: Request) -> PerIpSlidingWindowLimiter:
    """Return app-scoped HTTP rate limiter, lazily creating one when lifespan wasn't run."""
    limiter = getattr(request.app.state, "http_rate_limiter", None)
    if isinstance(limiter, PerIpSlidingWindowLimiter):
        return limiter
    limiter = PerIpSlidingWindowLimiter(
        max_requests=settings.http_rate_limit_per_minute,
        window_seconds=60.0,
        max_clients=settings.http_rate_limit_max_clients,
    )
    request.app.state.http_rate_limiter = limiter
    return limiter


async def enforce_http_rate_limit(request: Request) -> None:
    """FastAPI dependency enforcing per-IP ingress limits on public API routes."""
    if not settings.http_rate_limit_enabled:
        return
    limiter = get_http_rate_limiter(request)
    peer_host = request.client.host if request.client is not None else None
    xff_headers = request.headers.getlist("x-forwarded-for")
    client_ip = resolve_client_ip(
        peer_host=peer_host,
        x_forwarded_for=xff_headers if xff_headers else None,
        trusted_networks=settings.trusted_proxy_networks,
    )
    decision = await limiter.check(client_ip)
    if not decision.allowed:
        raise HttpRateLimitExceededError(
            retry_after_seconds=decision.retry_after_seconds,
            client_ip_bucket=client_ip,
        )
