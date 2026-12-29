"""Hardened Open Food Facts API v3 async HTTP client.

Security & transport design:
- Automatic HTTP redirects are disabled (`follow_redirects=False`); every redirect hop
  (up to `max_redirect_hops`, default 2 per attempt) is manually validated.
- Primary SSRF defense is strict exact/label-bounded HTTPS OFF hostname allow-listing,
  port 443 enforcement, absence of URL credentials, expected `/api/v3` product paths, and
  explicit rejection of IP literals and `localhost`.
- Non-blocking `asyncio.get_running_loop().getaddrinfo(...)` provides defense-in-depth
  verification that resolved IPs are globally routable. NOTE: Pre-request DNS checks do NOT
  guarantee complete socket-level SSRF protection against TOCTOU / DNS rebinding or
  multi-record resolution without custom `httpcore` socket IP pinning (not added in M1-B).
"""

from __future__ import annotations

import asyncio
import ipaddress
import math
import random
import re
import socket
import time
from collections import deque
from collections.abc import Awaitable, Callable
from email.utils import parsedate_to_datetime
from typing import Any
from urllib.parse import urljoin, urlsplit

import httpx

from app.config import settings
from app.integrations.open_food_facts.exceptions import (
    OFFInvalidBarcodeError,
    OFFMalformedResponseError,
    OFFNonFoodProductError,
    OFFNotFoundError,
    OFFRateLimitError,
    OFFUpstreamError,
)
from app.integrations.open_food_facts.mapper import (
    map_off_product_response,
    map_off_v36_product_response,
)
from app.integrations.open_food_facts.schemas import (
    OFF_PRODUCT_FIELDS,
    OFF_V36_PRODUCT_FIELDS,
    OFFFetchedProduct,
)

_ALLOWED_FOOD_EXACT_HOSTS = frozenset({"world.openfoodfacts.org"})
_ALLOWED_FOOD_STAGING_HOST = "world.openfoodfacts.net"
_ALLOWED_FOOD_SUBDOMAIN_RE = re.compile(r"^[a-z]{2,3}\.openfoodfacts\.org\Z")
_ALLOWED_NON_FOOD_HOST_RE = re.compile(
    r"^(?:world|[a-z]{2,3})\.(?:openbeautyfacts|openpetfoodfacts|openproductsfacts)\.org\Z"
)
_OFF_PRODUCT_PATH_RE = re.compile(r"^/api/v3(?:\.6)?/product/\d{8,14}(?:\.json)?\Z")
_LOOKUP_BARCODE_RE = re.compile(r"^\d{8,14}\Z")
_REDIRECT_STATUS_CODES = frozenset({301, 302, 303, 307, 308})
_TRANSIENT_RETRY_STATUS_CODES = frozenset({502, 503, 504})

DNSResolver = Callable[[str, int], Awaitable[list[Any]]]


class _RetryableUpstreamError(Exception):
    """Internal signal for transient HTTP statuses eligible for one retry."""

    def __init__(self, message: str, *, http_status: int | None = None) -> None:
        super().__init__(message)
        self.http_status = http_status


def _has_control_chars(value: str) -> bool:
    """Return True if value contains any ASCII control character (0x00-0x1F or 0x7F)."""
    return any(ord(ch) < 0x20 or ord(ch) == 0x7F for ch in value)


async def default_dns_resolver(host: str, port: int) -> list[Any]:
    """Resolve host addresses non-blockingly using the running asyncio event loop."""
    loop = asyncio.get_running_loop()
    return await loop.getaddrinfo(host, port, type=socket.SOCK_STREAM)


def _is_public_routable_ip(ip: ipaddress.IPv4Address | ipaddress.IPv6Address) -> bool:
    if isinstance(ip, ipaddress.IPv6Address) and ip.ipv4_mapped is not None:
        return _is_public_routable_ip(ip.ipv4_mapped)
    return bool(
        ip.is_global
        and not (
            ip.is_private
            or ip.is_loopback
            or ip.is_link_local
            or ip.is_reserved
            or ip.is_multicast
            or ip.is_unspecified
        )
    )


def _parse_retry_after_seconds(raw_value: str | None) -> int | None:
    """Parse HTTP Retry-After header (delta-seconds or HTTP-date) into non-negative seconds."""
    if raw_value is None:
        return None
    cleaned = raw_value.strip()
    if not cleaned:
        return None
    if cleaned.isdigit():
        return max(0, int(cleaned))
    try:
        dt = parsedate_to_datetime(cleaned)
    except (TypeError, ValueError):
        return None
    if dt.tzinfo is None:
        return None
    delta = dt.timestamp() - time.time()
    return max(0, math.ceil(delta))


class SlidingWindowRateLimiter:
    """Process-local concurrency-safe sliding-window rate limiter that fails fast."""

    def __init__(
        self,
        *,
        max_requests: int = 15,
        window_seconds: float = 60.0,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        if max_requests <= 0:
            raise ValueError("max_requests must be positive.")
        if window_seconds <= 0:
            raise ValueError("window_seconds must be positive.")
        self._max_requests = max_requests
        self._window_seconds = window_seconds
        self._clock = clock
        self._timestamps: deque[float] = deque()
        self._lock = asyncio.Lock()

    async def acquire(self) -> None:
        """Record an outbound request slot or raise OFFRateLimitError immediately."""
        async with self._lock:
            now = self._clock()
            cutoff = now - self._window_seconds
            while self._timestamps and self._timestamps[0] <= cutoff:
                self._timestamps.popleft()

            if len(self._timestamps) >= self._max_requests:
                wait_seconds = max(1, math.ceil(self._window_seconds - (now - self._timestamps[0])))
                raise OFFRateLimitError(
                    "Open Food Facts client local read rate limit "
                    f"({self._max_requests} req/{int(self._window_seconds)}s) exceeded.",
                    retry_after_seconds=wait_seconds,
                    is_local_limit=True,
                )

            self._timestamps.append(now)


async def validate_off_url(
    url: str,
    *,
    allow_staging: bool = False,
    dns_resolver: DNSResolver = default_dns_resolver,
) -> None:
    """Validate an initial or redirected OFF API v3 URL before opening a request.

    Checks HTTPS scheme, absence of embedded URL credentials, port 443, non-IP/non-localhost
    host, exact/label-bounded OFF hostname allow-list, expected `/api/v3` product path, and
    non-blocking defense-in-depth DNS resolution.
    """
    if _has_control_chars(url):
        raise OFFUpstreamError("Blocked Open Food Facts URL containing ASCII control characters.")

    try:
        parsed = urlsplit(url)
        port = parsed.port
    except ValueError as exc:
        raise OFFUpstreamError(f"Malformed Open Food Facts URL: {exc}") from exc

    if parsed.scheme.lower() != "https":
        raise OFFUpstreamError(f"Blocked non-HTTPS Open Food Facts URL scheme: {parsed.scheme!r}.")

    if parsed.username is not None or parsed.password is not None or "\\" in parsed.netloc:
        raise OFFUpstreamError(
            "Blocked Open Food Facts URL containing credentials or invalid authority."
        )

    if port not in (None, 443):
        raise OFFUpstreamError(f"Blocked disallowed Open Food Facts URL port: {port}.")

    hostname = (parsed.hostname or "").lower()
    if not hostname or hostname == "localhost" or hostname.endswith(".localhost"):
        raise OFFUpstreamError("Blocked missing or localhost hostname in Open Food Facts URL.")

    try:
        ipaddress.ip_address(hostname)
    except ValueError:
        pass
    else:
        raise OFFUpstreamError(
            f"Blocked IP-literal destination in Open Food Facts URL: {hostname}."
        )

    is_food_host = hostname in _ALLOWED_FOOD_EXACT_HOSTS or bool(
        _ALLOWED_FOOD_SUBDOMAIN_RE.match(hostname)
    )
    if allow_staging and hostname == _ALLOWED_FOOD_STAGING_HOST:
        is_food_host = True

    is_non_food_sister = bool(_ALLOWED_NON_FOOD_HOST_RE.match(hostname))

    if not is_food_host and not is_non_food_sister:
        raise OFFUpstreamError(f"Blocked unapproved Open Food Facts hostname: {hostname!r}.")

    if not _OFF_PRODUCT_PATH_RE.match(parsed.path):
        raise OFFUpstreamError(f"Blocked unexpected Open Food Facts URL path: {parsed.path!r}.")

    if is_non_food_sister:
        raise OFFNonFoodProductError(
            f"Open Food Facts redirected to non-food sister host {hostname!r}."
        )

    try:
        addrinfo = await dns_resolver(hostname, port or 443)
    except OSError as exc:
        raise OFFUpstreamError(
            f"DNS resolution failed for Open Food Facts host {hostname!r}: {exc}"
        ) from exc

    if not addrinfo:
        raise OFFUpstreamError(
            f"DNS resolution returned no addresses for Open Food Facts host {hostname!r}."
        )

    for entry in addrinfo:
        sockaddr = entry[4]
        raw_ip = sockaddr[0].split("%", 1)[0]
        try:
            ip_obj = ipaddress.ip_address(raw_ip)
        except ValueError as exc:
            raise OFFUpstreamError(
                f"Invalid resolved address {raw_ip!r} for host {hostname!r}."
            ) from exc
        if not _is_public_routable_ip(ip_obj):
            raise OFFUpstreamError(
                f"Blocked non-public resolved address {ip_obj} for Open Food Facts host {hostname!r}."
            )


class OFFClient:
    """Async Open Food Facts API v3 client with strict security, limits, and DI support.

    Independently constructed instances create independent ``SlidingWindowRateLimiter``
    objects unless ``rate_limiter`` is injected; M1-D application wiring must share one
    process-wide limiter (or one shared ``OFFClient``) across requests to enforce the
    15 requests/minute upstream read budget.
    """

    def __init__(
        self,
        *,
        http_client: httpx.AsyncClient | None = None,
        base_url: str | None = None,
        user_agent: str | None = None,
        connect_timeout_seconds: float | None = None,
        read_timeout_seconds: float | None = None,
        request_deadline_seconds: float | None = None,
        max_response_bytes: int | None = None,
        max_redirect_hops: int | None = None,
        max_retries: int | None = None,
        retry_jitter_max_seconds: float | None = None,
        allow_staging: bool | None = None,
        v36_enabled: bool | None = None,
        rate_limiter: SlidingWindowRateLimiter | None = None,
        dns_resolver: DNSResolver = default_dns_resolver,
    ) -> None:
        self._owns_client = http_client is None
        self._http_client = http_client or httpx.AsyncClient(follow_redirects=False)
        self._base_url = (base_url or settings.off_base_url).rstrip("/")
        self._user_agent = user_agent or settings.off_user_agent
        self._connect_timeout_seconds = (
            settings.off_connect_timeout_seconds
            if connect_timeout_seconds is None
            else connect_timeout_seconds
        )
        self._read_timeout_seconds = (
            settings.off_read_timeout_seconds
            if read_timeout_seconds is None
            else read_timeout_seconds
        )
        self._request_deadline_seconds = (
            settings.off_request_deadline_seconds
            if request_deadline_seconds is None
            else request_deadline_seconds
        )
        self._max_response_bytes = (
            settings.off_max_response_bytes if max_response_bytes is None else max_response_bytes
        )
        self._max_redirect_hops = (
            settings.off_max_redirect_hops if max_redirect_hops is None else max_redirect_hops
        )
        self._max_retries = settings.off_max_retries if max_retries is None else max_retries
        self._retry_jitter_max_seconds = (
            settings.off_retry_jitter_max_seconds
            if retry_jitter_max_seconds is None
            else retry_jitter_max_seconds
        )
        self._allow_staging = settings.off_allow_staging if allow_staging is None else allow_staging
        self._v36_enabled = settings.off_v36_enabled if v36_enabled is None else v36_enabled
        self._rate_limiter = rate_limiter or SlidingWindowRateLimiter(
            max_requests=settings.off_read_rate_limit_per_minute,
            window_seconds=60.0,
        )
        self._dns_resolver = dns_resolver

    async def __aenter__(self) -> OFFClient:
        return self

    async def __aexit__(self, *args: object) -> None:
        await self.aclose()

    async def aclose(self) -> None:
        """Close the HTTP client only when owned by this OFFClient instance."""
        if self._owns_client:
            await self._http_client.aclose()

    def _build_product_url(self, lookup_barcode: str, *, force_v3: bool = False) -> str:
        if not _LOOKUP_BARCODE_RE.fullmatch(lookup_barcode):
            raise OFFInvalidBarcodeError(
                f"Lookup barcode {lookup_barcode!r} is not a valid 8-14 digit string."
            )
        if self._v36_enabled and not force_v3:
            fields_param = ",".join(OFF_V36_PRODUCT_FIELDS)
            return f"{self._base_url}/api/v3.6/product/{lookup_barcode}?fields={fields_param}"
        fields_param = ",".join(OFF_PRODUCT_FIELDS)
        return f"{self._base_url}/api/v3/product/{lookup_barcode}?fields={fields_param}"

    async def _read_bounded_body(self, response: httpx.Response) -> bytes:
        content_length_raw = response.headers.get("content-length")
        if content_length_raw is not None:
            try:
                content_length = int(content_length_raw.strip())
            except ValueError:
                content_length = None
            if content_length is not None and content_length > self._max_response_bytes:
                raise OFFMalformedResponseError(
                    "Open Food Facts response Content-Length exceeds "
                    f"{self._max_response_bytes} byte limit.",
                    http_status=response.status_code,
                )

        chunks: list[bytes] = []
        total_bytes = 0
        async for chunk in response.aiter_bytes():
            total_bytes += len(chunk)
            if total_bytes > self._max_response_bytes:
                raise OFFMalformedResponseError(
                    "Open Food Facts streaming response exceeded "
                    f"{self._max_response_bytes} byte limit.",
                    http_status=response.status_code,
                )
            chunks.append(chunk)
        return b"".join(chunks)

    async def _execute_attempt(self, initial_url: str) -> tuple[int, bytes]:
        timeout = httpx.Timeout(
            timeout=self._request_deadline_seconds,
            connect=self._connect_timeout_seconds,
            read=self._read_timeout_seconds,
        )
        headers = {
            "User-Agent": self._user_agent,
            "Accept": "application/json",
        }
        current_url = initial_url
        hops_followed = 0

        async with asyncio.timeout(self._request_deadline_seconds):
            while True:
                await validate_off_url(
                    current_url,
                    allow_staging=self._allow_staging,
                    dns_resolver=self._dns_resolver,
                )
                await self._rate_limiter.acquire()

                async with self._http_client.stream(
                    "GET",
                    current_url,
                    headers=headers,
                    follow_redirects=False,
                    timeout=timeout,
                ) as response:
                    status = response.status_code

                    if status in _REDIRECT_STATUS_CODES:
                        location = response.headers.get("location")
                        if not location:
                            raise OFFUpstreamError(
                                "Open Food Facts redirect response missing Location header.",
                                http_status=status,
                            )
                        if _has_control_chars(location):
                            raise OFFUpstreamError(
                                "Blocked Open Food Facts redirect Location containing "
                                "ASCII control characters.",
                                http_status=status,
                            )
                        if hops_followed >= self._max_redirect_hops:
                            raise OFFUpstreamError(
                                "Open Food Facts exceeded maximum redirect hops "
                                f"({self._max_redirect_hops} per attempt).",
                                http_status=status,
                            )
                        current_url = urljoin(current_url, location)
                        hops_followed += 1
                        continue

                    if status == 429:
                        raw_retry_after = response.headers.get("retry-after")
                        raise OFFRateLimitError(
                            "Open Food Facts upstream rate limit exceeded (HTTP 429).",
                            http_status=429,
                            retry_after_seconds=_parse_retry_after_seconds(raw_retry_after),
                            retry_after_raw=raw_retry_after,
                            is_local_limit=False,
                        )

                    if status in _TRANSIENT_RETRY_STATUS_CODES:
                        raise _RetryableUpstreamError(
                            f"Open Food Facts returned transient HTTP {status}.",
                            http_status=status,
                        )

                    if status >= 500:
                        raise OFFUpstreamError(
                            f"Open Food Facts returned HTTP {status}.",
                            http_status=status,
                        )

                    if status not in (200, 400, 404):
                        raise OFFUpstreamError(
                            f"Unexpected Open Food Facts HTTP status {status}.",
                            http_status=status,
                        )

                    body = await self._read_bounded_body(response)
                    return status, body

    @staticmethod
    def _is_v36_nutrition_empty(fetched: OFFFetchedProduct) -> bool:
        """Return True ONLY when v3.6 product.nutrition & nutriments carry zero entries."""
        raw_prod = fetched.raw_payload.get("product")
        if not isinstance(raw_prod, dict):
            return False
        if raw_prod.get("nutriments"):
            return False
        nutrition = raw_prod.get("nutrition")
        if nutrition is None:
            return True
        if not isinstance(nutrition, dict):
            return False
        agg_nutrients = (nutrition.get("aggregated_set") or {}).get("nutrients")
        input_sets = nutrition.get("input_sets")
        has_agg = isinstance(agg_nutrients, dict) and len(agg_nutrients) > 0
        has_inputs = isinstance(input_sets, (list, tuple)) and len(input_sets) > 0
        return not has_agg and not has_inputs

    @staticmethod
    def _parse_last_modified_epoch(raw_val: Any) -> float | None:
        if raw_val is None or isinstance(raw_val, bool):
            return None
        try:
            num = float(raw_val)
        except (TypeError, ValueError):
            return None
        return num if math.isfinite(num) else None

    async def _fetch_once(
        self,
        *,
        lookup_barcode: str,
        expected_gtin14: str,
        force_v3: bool = False,
    ) -> OFFFetchedProduct:
        initial_url = self._build_product_url(lookup_barcode, force_v3=force_v3)
        started = time.monotonic()
        last_exc: Exception | None = None

        for attempt in range(self._max_retries + 1):
            try:
                status_code, raw_body = await self._execute_attempt(initial_url)
                elapsed_ms = max(0, round((time.monotonic() - started) * 1000))
                if self._v36_enabled and not force_v3:
                    return map_off_v36_product_response(
                        raw_body=raw_body,
                        http_status=status_code,
                        expected_gtin14=expected_gtin14,
                        elapsed_ms=elapsed_ms,
                    )
                return map_off_product_response(
                    raw_body=raw_body,
                    http_status=status_code,
                    expected_gtin14=expected_gtin14,
                    elapsed_ms=elapsed_ms,
                )
            except (TimeoutError, httpx.TimeoutException, httpx.TransportError) as exc:
                last_exc = exc
            except _RetryableUpstreamError as exc:
                last_exc = exc

            if attempt < self._max_retries:
                if self._retry_jitter_max_seconds > 0:
                    await asyncio.sleep(random.uniform(0.0, self._retry_jitter_max_seconds))
                continue

            http_status = getattr(last_exc, "http_status", None)
            raise OFFUpstreamError(
                f"Open Food Facts upstream request failed after {attempt + 1} attempt(s): "
                f"{last_exc}",
                http_status=http_status,
            ) from last_exc

        raise OFFUpstreamError("Open Food Facts upstream request failed unexpectedly.")

    async def fetch_product(
        self,
        *,
        lookup_barcode: str,
        expected_gtin14: str,
        allow_v3_fallback: bool = False,
    ) -> OFFFetchedProduct:
        """Fetch and validate an OFF product, with optional guarded v3 fallback if v3.6 nutrition is empty."""
        primary = await self._fetch_once(
            lookup_barcode=lookup_barcode,
            expected_gtin14=expected_gtin14,
            force_v3=False,
        )
        if not (
            allow_v3_fallback
            and self._v36_enabled
            and primary.source_api_version == "v3.6"
            and self._is_v36_nutrition_empty(primary)
        ):
            return primary

        try:
            fallback = await self._fetch_once(
                lookup_barcode=lookup_barcode,
                expected_gtin14=expected_gtin14,
                force_v3=True,
            )
        except (
            OFFNotFoundError,
            OFFNonFoodProductError,
            OFFInvalidBarcodeError,
            OFFMalformedResponseError,
            OFFRateLimitError,
            OFFUpstreamError,
        ):
            return primary

        v3_nutr = fallback.product.nutriments
        if not isinstance(v3_nutr, dict) or len(v3_nutr) == 0:
            return primary
        # Freshness guard: do not accept a v3 snapshot strictly older than v3.6.
        t_v36 = self._parse_last_modified_epoch(primary.product.last_modified_t)
        t_v3 = self._parse_last_modified_epoch(fallback.product.last_modified_t)
        if t_v36 is not None and (t_v3 is None or t_v3 < t_v36):
            return primary

        warnings = [
            *fallback.source_warnings,
            {
                "level": "warning",
                "id": "off_v3_fallback_used",
                "message": "OFF v3.6 nutrition container was empty; using guarded OFF v3 snapshot.",
            },
        ]
        return OFFFetchedProduct(
            source_product_id=fallback.source_product_id,
            gtin14=fallback.gtin14,
            product=fallback.product,
            envelope_status=fallback.envelope_status,
            source_warnings=warnings,
            raw_payload=fallback.raw_payload,
            http_status=fallback.http_status,
            elapsed_ms=primary.elapsed_ms + fallback.elapsed_ms,
            source_api_version="v3",
            source_snapshot_hash=None,
            source_envelope_hash=None,
        )
