"""Offline MockTransport tests for the hardened Open Food Facts API v3 client."""

from __future__ import annotations

import asyncio
import json
import socket
from typing import TYPE_CHECKING, Any

import httpx
import pytest

from app.integrations.open_food_facts.client import (
    OFFClient,
    SlidingWindowRateLimiter,
    default_dns_resolver,
    validate_off_url,
)
from app.integrations.open_food_facts.exceptions import (
    OFFInvalidBarcodeError,
    OFFMalformedResponseError,
    OFFNonFoodProductError,
    OFFNotFoundError,
    OFFRateLimitError,
    OFFUpstreamError,
)
from app.integrations.open_food_facts.schemas import (
    OFF_PRODUCT_FIELDS,
    OFF_V36_PRODUCT_FIELDS,
)

if TYPE_CHECKING:
    from collections.abc import AsyncIterator, Callable


async def _public_dns_resolver(host: str, port: int) -> list[Any]:
    return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("213.36.253.214", port))]


def _food_json(code: str = "012345678905", name: str = "Mock Product") -> bytes:
    return json.dumps(
        {
            "code": code,
            "status": "success",
            "product": {
                "code": code,
                "product_type": "food",
                "product_name": name,
            },
        }
    ).encode("utf-8")


def _make_client(
    handler: Callable[[httpx.Request], httpx.Response],
    **kwargs: Any,
) -> tuple[OFFClient, httpx.AsyncClient]:
    async_client = httpx.AsyncClient(
        transport=httpx.MockTransport(handler),
        follow_redirects=False,
    )
    client = OFFClient(
        http_client=async_client,
        dns_resolver=kwargs.pop("dns_resolver", _public_dns_resolver),
        retry_jitter_max_seconds=kwargs.pop("retry_jitter_max_seconds", 0.0),
        v36_enabled=kwargs.pop("v36_enabled", False),
        **kwargs,
    )
    return client, async_client


async def test_off_client_sends_unpadded_barcode_fields_and_user_agent() -> None:
    """Verify exact v3 endpoint, unpadded lookup barcode, User-Agent, and fields query."""
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return httpx.Response(200, content=_food_json("012345678905"))

    off_client, raw_http = _make_client(handler)
    async with raw_http:
        result = await off_client.fetch_product(
            lookup_barcode="012345678905",
            expected_gtin14="00012345678905",
        )

    assert len(seen) == 1
    req = seen[0]
    assert req.url.path == "/api/v3/product/012345678905"
    assert req.url.params["fields"] == ",".join(OFF_PRODUCT_FIELDS)
    assert "traces" in OFF_PRODUCT_FIELDS
    assert "traces_from_ingredients" in OFF_PRODUCT_FIELDS
    assert "OWLsNest/" in req.headers["user-agent"]
    assert result.gtin14 == "00012345678905"
    assert result.source_product_id == "012345678905"
    assert result.source_api_version == "v3"


async def test_off_client_v36_enabled_routes_to_v36_endpoint_and_exact_decimal() -> None:
    """When v36_enabled=True, OFFClient targets /api/v3.6/ with 32-field allowlist."""
    seen: list[httpx.Request] = []
    v36_body = (
        b'{"code":"012345678905","status":"success","product":{'
        b'"code":"012345678905","product_type":"food","product_name":"v3.6 Test",'
        b'"nutrition":{"aggregated_set":{"nutrients":{'
        b'"sugars":{"value":1.25,"unit":"g","source":"packaging","source_per":"100g"}'
        b"}}}}}"
    )

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return httpx.Response(200, content=v36_body)

    off_client, raw_http = _make_client(handler, v36_enabled=True)
    async with raw_http:
        result = await off_client.fetch_product(
            lookup_barcode="012345678905",
            expected_gtin14="00012345678905",
        )

    assert len(seen) == 1
    req = seen[0]
    assert req.url.path == "/api/v3.6/product/012345678905"
    assert len(OFF_V36_PRODUCT_FIELDS) == 32
    assert "traces" not in OFF_V36_PRODUCT_FIELDS
    assert "traces_from_ingredients" not in OFF_V36_PRODUCT_FIELDS
    assert req.url.params["fields"] == ",".join(OFF_V36_PRODUCT_FIELDS)
    assert result.source_api_version == "v3.6"
    assert result.source_snapshot_hash is not None
    assert result.source_envelope_hash is not None


async def test_off_client_allows_up_to_two_valid_redirects_and_blocks_third() -> None:
    """Allow <= 2 valid HTTPS redirects per attempt and block the 3rd hop."""

    def two_hop_handler(request: httpx.Request) -> httpx.Response:
        if request.url.host == "world.openfoodfacts.org":
            return httpx.Response(
                302,
                headers={"location": "https://fr.openfoodfacts.org/api/v3/product/3017620422003"},
            )
        if request.url.host == "fr.openfoodfacts.org":
            return httpx.Response(
                307,
                headers={
                    "location": "https://uk.openfoodfacts.org/api/v3.6/product/3017620422003.json"
                },
            )
        return httpx.Response(200, content=_food_json("3017620422003", "Nutella"))

    off_client, raw_http = _make_client(two_hop_handler)
    async with raw_http:
        res = await off_client.fetch_product(
            lookup_barcode="3017620422003",
            expected_gtin14="03017620422003",
        )
    assert res.product.product_name == "Nutella"

    def three_hop_handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            302,
            headers={"location": "https://fr.openfoodfacts.org/api/v3/product/3017620422003"},
        )

    off_client_3, raw_http_3 = _make_client(three_hop_handler)
    async with raw_http_3:
        with pytest.raises(OFFUpstreamError, match="maximum redirect hops"):
            await off_client_3.fetch_product(
                lookup_barcode="3017620422003",
                expected_gtin14="03017620422003",
            )


@pytest.mark.parametrize(
    "unsafe_location",
    [
        "http://world.openfoodfacts.org/api/v3/product/3017620422003",
        "https://user:pass@world.openfoodfacts.org/api/v3/product/3017620422003",
        "https://world.openfoodfacts.org:8443/api/v3/product/3017620422003",
        "https://world.openfoodfacts.org/admin/internal",
        "https://world.openfoodfacts.org/api/v2/product/3017620422003",
        "https://world.openfoodfacts.org.evil.com/api/v3/product/3017620422003",
        "https://evil.com\\@world.openfoodfacts.org/api/v3/product/3017620422003",
        "https://127.0.0.1/api/v3/product/3017620422003",
        "https://169.254.169.254/api/v3/product/3017620422003",
        "https://[::1]/api/v3/product/3017620422003",
        "https://localhost/api/v3/product/3017620422003",
        "https://world.openfoodfacts.net/api/v3/product/3017620422003",
    ],
)
async def test_off_client_blocks_unsafe_redirects(unsafe_location: str) -> None:
    """Unsafe redirect targets raise OFFUpstreamError immediately without following."""
    hops: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        hops.append(str(request.url))
        return httpx.Response(302, headers={"location": unsafe_location})

    off_client, raw_http = _make_client(handler, allow_staging=False)
    async with raw_http:
        with pytest.raises(OFFUpstreamError):
            await off_client.fetch_product(
                lookup_barcode="3017620422003",
                expected_gtin14="03017620422003",
            )
    assert len(hops) == 1


@pytest.mark.parametrize(
    "bad_url",
    [
        "https://world.openfoodfacts.org/api/v3/product/3017620422003\n",
        "https://world.openfoodfacts.org/api/v3/product/3017620422003\r",
        "https://world.openfoodfacts.org/api/v3/product/3017620422003\x00",
        "https://world.openfoodfacts.org\t/api/v3/product/3017620422003",
        "https://world.openfoodfacts.org/api/v3/product/3017620422003\x7f",
        "https://world.openfoodfacts.org:abc/api/v3/product/3017620422003",
    ],
)
async def test_validate_off_url_rejects_control_chars_and_malformed_urls(bad_url: str) -> None:
    """Control chars (0x00-0x1F, 0x7F), trailing newlines, and bad ports fail validation."""
    with pytest.raises(OFFUpstreamError):
        await validate_off_url(bad_url, dns_resolver=_public_dns_resolver)


async def test_off_client_blocks_redirect_missing_location_or_control_chars() -> None:
    """Redirect missing Location header or containing control characters fails safely."""

    def missing_location_handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(302)

    off_client, raw_http = _make_client(missing_location_handler)
    async with raw_http:
        with pytest.raises(OFFUpstreamError, match="missing Location"):
            await off_client.fetch_product(
                lookup_barcode="3017620422003",
                expected_gtin14="03017620422003",
            )

    def crlf_location_handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            302,
            headers={"location": b"https://fr.openfoodfacts.org/api/v3/product/3017620422003\n"},
        )

    off_client_crlf, raw_http_crlf = _make_client(crlf_location_handler)
    async with raw_http_crlf:
        with pytest.raises(OFFUpstreamError, match="control characters|Invalid URL in location"):
            await off_client_crlf.fetch_product(
                lookup_barcode="3017620422003",
                expected_gtin14="03017620422003",
            )


async def test_off_client_staging_host_requires_explicit_flag() -> None:
    """Staging host world.openfoodfacts.net is allowed only when off_allow_staging=True."""

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, content=_food_json("3017620422003"))

    off_client, raw_http = _make_client(
        handler,
        base_url="https://world.openfoodfacts.net",
        allow_staging=True,
    )
    async with raw_http:
        res = await off_client.fetch_product(
            lookup_barcode="3017620422003",
            expected_gtin14="03017620422003",
        )
    assert res.gtin14 == "03017620422003"


@pytest.mark.parametrize(
    "sister_url",
    [
        "https://world.openbeautyfacts.org/api/v3/product/3017620422003",
        "https://fr.openpetfoodfacts.org/api/v3/product/3017620422003",
        "https://uk.openproductsfacts.org/api/v3/product/3017620422003",
    ],
)
async def test_off_client_classifies_non_food_sister_redirects(sister_url: str) -> None:
    """Allow-listed non-food OFF sister product redirects map to OFFNonFoodProductError."""

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(302, headers={"location": sister_url})

    off_client, raw_http = _make_client(handler)
    async with raw_http:
        with pytest.raises(OFFNonFoodProductError):
            await off_client.fetch_product(
                lookup_barcode="3017620422003",
                expected_gtin14="03017620422003",
            )


@pytest.mark.parametrize(
    "bad_ip",
    [
        "127.0.0.1",
        "10.0.0.1",
        "172.16.0.1",
        "192.168.1.1",
        "169.254.169.254",
        "100.64.0.1",
        "::1",
        "::ffff:127.0.0.1",
    ],
)
async def test_validate_off_url_blocks_private_dns_ips(bad_ip: str) -> None:
    """Defense-in-depth async DNS validation rejects non-public resolved IP addresses."""

    async def bad_resolver(host: str, port: int) -> list[Any]:
        family = socket.AF_INET6 if ":" in bad_ip else socket.AF_INET
        return [(family, socket.SOCK_STREAM, 6, "", (bad_ip, port))]

    with pytest.raises(OFFUpstreamError, match="non-public resolved address"):
        await validate_off_url(
            "https://world.openfoodfacts.org/api/v3/product/3017620422003",
            dns_resolver=bad_resolver,
        )


async def test_validate_off_url_rejects_dns_failure_and_empty_addrinfo() -> None:
    """DNS resolution errors or empty records fail safely with OFFUpstreamError."""

    async def failing_resolver(host: str, port: int) -> list[Any]:
        raise OSError("Temporary DNS failure")

    with pytest.raises(OFFUpstreamError, match="DNS resolution failed"):
        await validate_off_url(
            "https://world.openfoodfacts.org/api/v3/product/3017620422003",
            dns_resolver=failing_resolver,
        )

    async def empty_resolver(host: str, port: int) -> list[Any]:
        return []

    with pytest.raises(OFFUpstreamError, match="no addresses"):
        await validate_off_url(
            "https://world.openfoodfacts.org/api/v3/product/3017620422003",
            dns_resolver=empty_resolver,
        )


async def test_default_dns_resolver_uses_running_loop_getaddrinfo(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Verify default_dns_resolver delegates non-blockingly to loop.getaddrinfo."""
    calls: list[tuple[str, int, int]] = []

    async def fake_getaddrinfo(
        host: str,
        port: int,
        *,
        type: int = 0,
    ) -> list[Any]:
        calls.append((host, port, type))
        return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("213.36.253.214", port))]

    loop = asyncio.get_running_loop()
    monkeypatch.setattr(loop, "getaddrinfo", fake_getaddrinfo)
    res = await default_dns_resolver("world.openfoodfacts.org", 443)
    assert calls == [("world.openfoodfacts.org", 443, socket.SOCK_STREAM)]
    assert res[0][4][0] == "213.36.253.214"


async def test_off_client_enforces_2mb_body_cap_without_retry() -> None:
    """Streaming bodies exceeding 2 MB abort cleanly with stream cleanup and 0 retries."""
    attempts = 0
    closed_count = 0

    class ChunkedOverflowStream(httpx.AsyncByteStream):
        def __init__(self, chunk_size: int, count: int) -> None:
            self._chunk = b"x" * chunk_size
            self._count = count

        async def __aiter__(self) -> AsyncIterator[bytes]:
            for _ in range(self._count):
                yield self._chunk

        async def aclose(self) -> None:
            nonlocal closed_count
            closed_count += 1

    def stream_handler(request: httpx.Request) -> httpx.Response:
        nonlocal attempts
        attempts += 1
        return httpx.Response(200, stream=ChunkedOverflowStream(64, 5))

    off_client, raw_http = _make_client(stream_handler, max_response_bytes=200)
    async with raw_http:
        with pytest.raises(OFFMalformedResponseError, match="exceeded 200 byte limit"):
            await off_client.fetch_product(
                lookup_barcode="3017620422003",
                expected_gtin14="03017620422003",
            )
    assert attempts == 1
    assert closed_count == 1

    # Lying (under-reported) Content-Length or malformed Content-Length cannot bypass streaming cap
    def lying_cl_handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            headers={"content-length": "50"},
            stream=ChunkedOverflowStream(64, 5),
        )

    off_client_lying, raw_http_lying = _make_client(lying_cl_handler, max_response_bytes=200)
    async with raw_http_lying:
        with pytest.raises(OFFMalformedResponseError, match="exceeded 200 byte limit"):
            await off_client_lying.fetch_product(
                lookup_barcode="3017620422003",
                expected_gtin14="03017620422003",
            )
    assert closed_count == 2

    def malformed_cl_handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            headers={"content-length": "not-an-integer"},
            stream=ChunkedOverflowStream(64, 5),
        )

    off_client_bad_cl, raw_http_bad_cl = _make_client(malformed_cl_handler, max_response_bytes=200)
    async with raw_http_bad_cl:
        with pytest.raises(OFFMalformedResponseError, match="exceeded 200 byte limit"):
            await off_client_bad_cl.fetch_product(
                lookup_barcode="3017620422003",
                expected_gtin14="03017620422003",
            )
    assert closed_count == 3

    # Also fail fast on declared Content-Length header
    def cl_handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, headers={"content-length": "9999999"}, content=b"{}")

    off_client_cl, raw_http_cl = _make_client(cl_handler, max_response_bytes=1024)
    async with raw_http_cl:
        with pytest.raises(OFFMalformedResponseError, match="Content-Length exceeds"):
            await off_client_cl.fetch_product(
                lookup_barcode="3017620422003",
                expected_gtin14="03017620422003",
            )


@pytest.mark.parametrize("transient_status", [502, 503, 504])
async def test_off_client_retries_once_on_transient_5xx(transient_status: int) -> None:
    """HTTP 502/503/504 retries once; recovers on 2nd attempt or raises OFFUpstreamError."""
    calls = 0

    def recover_handler(request: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        if calls == 1:
            return httpx.Response(transient_status, content=b"bad gateway")
        return httpx.Response(200, content=_food_json("3017620422003"))

    off_client, raw_http = _make_client(recover_handler)
    async with raw_http:
        res = await off_client.fetch_product(
            lookup_barcode="3017620422003",
            expected_gtin14="03017620422003",
        )
    assert calls == 2
    assert res.gtin14 == "03017620422003"

    always_fail_calls = 0

    def always_fail(request: httpx.Request) -> httpx.Response:
        nonlocal always_fail_calls
        always_fail_calls += 1
        return httpx.Response(transient_status, content=b"down")

    off_client_2, raw_http_2 = _make_client(always_fail)
    async with raw_http_2:
        with pytest.raises(OFFUpstreamError) as exc_info:
            await off_client_2.fetch_product(
                lookup_barcode="3017620422003",
                expected_gtin14="03017620422003",
            )
    assert always_fail_calls == 2
    assert exc_info.value.http_status == transient_status


async def test_off_client_retries_once_on_timeout_and_enforces_overall_deadline() -> None:
    """TimeoutException retries once; asyncio.timeout enforces overall per-attempt deadline."""
    timeout_calls = 0

    def timeout_then_ok(request: httpx.Request) -> httpx.Response:
        nonlocal timeout_calls
        timeout_calls += 1
        if timeout_calls == 1:
            raise httpx.ReadTimeout("simulated read timeout", request=request)
        return httpx.Response(200, content=_food_json("3017620422003"))

    off_client, raw_http = _make_client(timeout_then_ok)
    async with raw_http:
        res = await off_client.fetch_product(
            lookup_barcode="3017620422003",
            expected_gtin14="03017620422003",
        )
    assert timeout_calls == 2
    assert res.gtin14 == "03017620422003"

    # Overall deadline via asyncio.timeout cuts off slow multi-chunk / slow-transport execution
    deadline_calls = 0
    slow_stream_closed = 0

    class SlowStream(httpx.AsyncByteStream):
        async def __aiter__(self) -> AsyncIterator[bytes]:
            yield b'{"status":'
            await asyncio.sleep(0.2)
            yield b'"success"}'

        async def aclose(self) -> None:
            nonlocal slow_stream_closed
            slow_stream_closed += 1

    def slow_handler(request: httpx.Request) -> httpx.Response:
        nonlocal deadline_calls
        deadline_calls += 1
        return httpx.Response(200, stream=SlowStream())

    off_client_slow, raw_http_slow = _make_client(
        slow_handler,
        request_deadline_seconds=0.05,
        connect_timeout_seconds=3.0,
        read_timeout_seconds=8.0,
    )
    async with raw_http_slow:
        with pytest.raises(OFFUpstreamError):
            await off_client_slow.fetch_product(
                lookup_barcode="3017620422003",
                expected_gtin14="03017620422003",
            )
    assert deadline_calls == 2
    assert slow_stream_closed == 2


@pytest.mark.parametrize(
    ("status_code", "expected_exc"),
    [
        (400, OFFInvalidBarcodeError),
        (404, OFFNotFoundError),
        (500, OFFUpstreamError),
    ],
)
async def test_off_client_never_retries_400_404_or_500(
    status_code: int,
    expected_exc: type[Exception],
) -> None:
    """HTTP 400, 404, and non-transient 500 never trigger retries."""
    calls = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        return httpx.Response(status_code, content=b"{}")

    off_client, raw_http = _make_client(handler)
    async with raw_http:
        with pytest.raises(expected_exc):
            await off_client.fetch_product(
                lookup_barcode="3017620422003",
                expected_gtin14="03017620422003",
            )
    assert calls == 1


async def test_off_client_429_never_retries_and_preserves_retry_after(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """HTTP 429 fails immediately without retrying across integer, HTTP-date, and bad headers."""
    calls = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        return httpx.Response(429, headers={"retry-after": "120"}, content=b"{}")

    off_client, raw_http = _make_client(handler)
    async with raw_http:
        with pytest.raises(OFFRateLimitError) as exc_info:
            await off_client.fetch_product(
                lookup_barcode="3017620422003",
                expected_gtin14="03017620422003",
            )
    assert calls == 1
    assert exc_info.value.http_status == 429
    assert exc_info.value.retry_after_seconds == 120
    assert exc_info.value.retry_after_raw == "120"
    assert exc_info.value.is_local_limit is False

    # HTTP-date Retry-After parsing (deterministic via patched time.time)
    monkeypatch.setattr("app.integrations.open_food_facts.client.time.time", lambda: 1700000000.0)
    http_date_header = "Tue, 14 Nov 2023 22:14:05 GMT"  # 1700000045.0 -> 45s delta
    off_client_date, raw_http_date = _make_client(
        lambda req: httpx.Response(429, headers={"retry-after": http_date_header}, content=b"{}")
    )
    async with raw_http_date:
        with pytest.raises(OFFRateLimitError) as date_exc:
            await off_client_date.fetch_product(
                lookup_barcode="3017620422003",
                expected_gtin14="03017620422003",
            )
    assert date_exc.value.retry_after_seconds == 45
    assert date_exc.value.retry_after_raw == http_date_header

    for raw_header in (None, "", "   ", "not-a-valid-date"):
        headers = {} if raw_header is None else {"retry-after": raw_header}
        off_client_bad, raw_http_bad = _make_client(
            lambda req, h=headers: httpx.Response(429, headers=h, content=b"{}")
        )
        async with raw_http_bad:
            with pytest.raises(OFFRateLimitError) as bad_exc:
                await off_client_bad.fetch_product(
                    lookup_barcode="3017620422003",
                    expected_gtin14="03017620422003",
                )
        assert bad_exc.value.retry_after_seconds is None


async def test_sliding_window_rate_limiter_fails_fast_and_is_concurrency_safe() -> None:
    """Sliding-window limiter enforces exact 60s boundary and isolates independent clients."""
    current_time = 100.0

    def fake_clock() -> float:
        return current_time

    limiter = SlidingWindowRateLimiter(max_requests=15, window_seconds=60.0, clock=fake_clock)

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, content=_food_json("3017620422003"))

    off_client, raw_http = _make_client(handler, rate_limiter=limiter)
    async with raw_http:
        results = await asyncio.gather(
            *[
                off_client.fetch_product(
                    lookup_barcode="3017620422003",
                    expected_gtin14="03017620422003",
                )
                for _ in range(15)
            ]
        )
        assert len(results) == 15

        # Just before 60.0s boundary: still exhausted (retry_after_seconds == 1)
        current_time = 159.999
        with pytest.raises(OFFRateLimitError) as exc_info:
            await off_client.fetch_product(
                lookup_barcode="3017620422003",
                expected_gtin14="03017620422003",
            )
        assert exc_info.value.is_local_limit is True
        assert exc_info.value.retry_after_seconds == 1

        # Independent OFFClient instance owns an independent limiter (not globally shared)
        independent_client, raw_http_indep = _make_client(handler)
        async with raw_http_indep:
            indep_res = await independent_client.fetch_product(
                lookup_barcode="3017620422003",
                expected_gtin14="03017620422003",
            )
            assert indep_res.gtin14 == "03017620422003"

        # Exact 60.0s expiration boundary (t = 160.0): evicts t=100.0 timestamps cleanly
        current_time = 160.0
        res_after_window = await off_client.fetch_product(
            lookup_barcode="3017620422003",
            expected_gtin14="03017620422003",
        )
        assert res_after_window.gtin14 == "03017620422003"


async def test_off_client_closes_owned_http_client_only() -> None:
    """Context manager closes owned httpx.AsyncClient but leaves injected client open."""
    async with OFFClient(dns_resolver=_public_dns_resolver) as owned_client:
        assert not owned_client._http_client.is_closed
    assert owned_client._http_client.is_closed

    injected = httpx.AsyncClient(
        transport=httpx.MockTransport(lambda req: httpx.Response(200)),
        follow_redirects=False,
    )
    async with OFFClient(http_client=injected, dns_resolver=_public_dns_resolver):
        assert not injected.is_closed
    assert not injected.is_closed
    await injected.aclose()
