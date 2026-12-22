"""Unit and FastAPI integration tests for HTTP ingress rate limiting and telemetry."""

from __future__ import annotations

import ipaddress
import json
import logging
from datetime import UTC, datetime
from unittest.mock import AsyncMock, MagicMock

import httpx
import pytest

from app.config import settings
from app.main import app
from app.services.http_rate_limit import PerIpSlidingWindowLimiter, resolve_client_ip
from app.services.observability import emit_operational_event
from app.services.product_lookup import ProductLookupResult

pytestmark = pytest.mark.anyio


def _sample_lookup_result() -> ProductLookupResult:
    now = datetime(2026, 12, 22, 12, 0, tzinfo=UTC)
    return ProductLookupResult(
        gtin14="03017620422003",
        barcode="3017620422003",
        barcode_format="EAN_13",
        product_type="food",
        source_name="open_food_facts",
        source_api_version="v3",
        name="Whole Grain Crackers",
        brand="OWL Bakery",
        generic_name=None,
        quantity_text="200 g",
        serving_size_text="25 g",
        serving_quantity=None,
        serving_quantity_unit="g",
        image_url=None,
        image_thumb_url=None,
        primary_lang="en",
        countries_tags=("en:france",),
        languages_tags=("en:english",),
        source_completeness_score=None,
        source_completeness_origin=None,
        nutrition_facts=(),
        ingredients=(),
        allergens=(),
        allergen_conflicts=(),
        data_quality_errors=(),
        data_quality_warnings=(),
        field_states=(),
        source_product_id="3017620422003",
        source_schema_version=None,
        source_language="en",
        source_last_modified_at=None,
        source_warnings_json="[]",
        retrieved_at=now,
        normalized_at=now,
        expires_at=now,
        source_status="active",
        last_refresh_status="success",
        freshness_warning=False,
        cache_status="fresh_hit",
    )


def test_resolve_client_ip_enforces_trusted_proxy_boundaries() -> None:
    # No trusted CIDRs -> X-Forwarded-For MUST be ignored
    assert (
        resolve_client_ip(
            peer_host="198.51.100.10",
            x_forwarded_for="203.0.113.5",
            trusted_networks=(),
        )
        == "198.51.100.10"
    )

    trusted = (ipaddress.ip_network("10.0.0.0/8"), ipaddress.ip_network("172.16.0.0/12"))

    # Direct untrusted peer cannot spoof via XFF
    assert (
        resolve_client_ip(
            peer_host="198.51.100.10",
            x_forwarded_for="1.2.3.4, 203.0.113.99",
            trusted_networks=trusted,
        )
        == "198.51.100.10"
    )

    # Trusted proxy uses rightmost untrusted hop (left-side spoofed header is ignored)
    assert (
        resolve_client_ip(
            peer_host="10.1.2.3",
            x_forwarded_for="9.9.9.9, 203.0.113.42, 172.16.0.5",
            trusted_networks=trusted,
        )
        == "203.0.113.42"
    )

    # Malformed XFF fails closed to peer IP
    assert (
        resolve_client_ip(
            peer_host="10.1.2.3",
            x_forwarded_for="203.0.113.42, bad-ip",
            trusted_networks=trusted,
        )
        == "10.1.2.3"
    )

    # Multiple X-Forwarded-For header lines (Sequence[str]) preserve rightmost untrusted IP
    assert (
        resolve_client_ip(
            peer_host="10.1.2.3",
            x_forwarded_for=["1.2.3.4", "203.0.113.77, 172.16.0.5"],
            trusted_networks=trusted,
        )
        == "203.0.113.77"
    )

    # Untrusted direct peer sending multiple spoofed XFF headers is still ignored
    assert (
        resolve_client_ip(
            peer_host="198.51.100.10",
            x_forwarded_for=["1.2.3.4", "203.0.113.77"],
            trusted_networks=trusted,
        )
        == "198.51.100.10"
    )

    # Malformed or empty element across duplicate XFF headers fails closed to trusted peer IP
    assert (
        resolve_client_ip(
            peer_host="10.1.2.3",
            x_forwarded_for=["203.0.113.77", "bad-ip"],
            trusted_networks=trusted,
        )
        == "10.1.2.3"
    )
    assert (
        resolve_client_ip(
            peer_host="10.1.2.3",
            x_forwarded_for=["", "203.0.113.77"],
            trusted_networks=trusted,
        )
        == "10.1.2.3"
    )


async def test_per_ip_sliding_window_limiter_blocks_slides_and_evicts() -> None:
    limiter = PerIpSlidingWindowLimiter(max_requests=2, window_seconds=60.0, max_clients=2)

    d1 = await limiter.check("ip-a", now=100.0)
    d2 = await limiter.check("ip-a", now=110.0)
    d3 = await limiter.check("ip-a", now=120.0)
    assert d1.allowed and d1.remaining == 1
    assert d2.allowed and d2.remaining == 0
    assert not d3.allowed and d3.retry_after_seconds == 40

    # Window slides past 100.0
    d4 = await limiter.check("ip-a", now=161.0)
    assert d4.allowed

    # LRU eviction keeps bounded max_clients=2 without resetting active ip-b
    await limiter.check("ip-b", now=162.0)
    await limiter.check("ip-b", now=163.0)
    # Adding ip-c evicts oldest (ip-a), leaving ip-b saturated
    await limiter.check("ip-c", now=164.0)
    b_blocked = await limiter.check("ip-b", now=165.0)
    assert not b_blocked.allowed


def test_emit_operational_event_sanitizes_control_chars_and_long_barcodes(
    caplog: pytest.LogCaptureFixture,
) -> None:
    test_logger = logging.getLogger("tests.observability")
    with caplog.at_level(logging.INFO, logger="tests.observability"):
        emit_operational_event(
            test_logger,
            event="product_lookup_test",
            barcode="3017620422003\n\rFORGED",
            submitted_barcode="1" * 100,
            gtin14="03017620422003",
            long_msg="x" * 300,
        )

    assert len(caplog.records) == 1
    parsed = json.loads(caplog.records[0].getMessage())
    assert parsed["event"] == "product_lookup_test"
    assert parsed["barcode"] == "<redacted_invalid_barcode>"
    assert parsed["submitted_barcode"] == "<redacted_invalid_barcode>"
    assert parsed["gtin14"] == "03017620422003"
    assert len(parsed["long_msg"]) == 256


async def test_api_v1_http_rate_limit_enforces_429_and_exempts_health(
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    fake_service = MagicMock()
    fake_service.lookup = AsyncMock(return_value=_sample_lookup_result())

    monkeypatch.setattr(settings, "http_rate_limit_enabled", True)
    monkeypatch.setattr(settings, "http_rate_limit_per_minute", 2)
    monkeypatch.setattr(settings, "trusted_proxy_cidrs_raw", "127.0.0.1/32")
    app.state.http_rate_limiter = PerIpSlidingWindowLimiter(
        max_requests=2,
        window_seconds=60.0,
        max_clients=100,
    )
    app.state.product_lookup_service = fake_service

    try:
        with caplog.at_level(logging.WARNING, logger="app.main"):
            async with httpx.AsyncClient(
                transport=httpx.ASGITransport(app=app, client=("127.0.0.1", 50000)),
                base_url="http://testserver",
            ) as client:
                r1 = await client.get(
                    "/api/v1/products/3017620422003",
                    headers={"X-Forwarded-For": "203.0.113.10"},
                )
                r2 = await client.get(
                    "/api/v1/products/3017620422003",
                    headers={"X-Forwarded-For": "203.0.113.10"},
                )
                r3 = await client.get(
                    "/api/v1/products/3017620422003",
                    headers={"X-Forwarded-For": "203.0.113.10"},
                )
                # Different client IP behind trusted proxy retains its own bucket
                r_other = await client.get(
                    "/api/v1/products/3017620422003",
                    headers={"X-Forwarded-For": "203.0.113.11"},
                )
                # /health remains exempt even when bucket is saturated
                r_health = await client.get(
                    "/health",
                    headers={"X-Forwarded-For": "203.0.113.10"},
                )

        assert r1.status_code == 200
        assert r2.status_code == 200
        assert r3.status_code == 429
        assert int(r3.headers["Retry-After"]) >= 1
        assert r3.json()["error"]["code"] == "HTTP_RATE_LIMITED"
        assert r3.json()["error"]["details"]["retry_after_seconds"] >= 1
        assert r_other.status_code == 200
        assert r_health.status_code == 200

        warning_events = [
            json.loads(rec.getMessage())
            for rec in caplog.records
            if rec.name == "app.main" and rec.levelno == logging.WARNING
        ]
        assert any(ev.get("event") == "http_rate_limited" for ev in warning_events)
    finally:
        for attr in ("http_rate_limiter", "product_lookup_service"):
            if hasattr(app.state, attr):
                delattr(app.state, attr)


async def test_api_v1_duplicate_xff_headers_prevent_bucket_evasion(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Attacker prepending extra XFF headers cannot evade proxy-appended client bucket."""
    fake_service = MagicMock()
    fake_service.lookup = AsyncMock(return_value=_sample_lookup_result())

    monkeypatch.setattr(settings, "http_rate_limit_enabled", True)
    monkeypatch.setattr(settings, "http_rate_limit_per_minute", 1)
    monkeypatch.setattr(settings, "trusted_proxy_cidrs_raw", "127.0.0.1/32,10.0.0.0/8")
    app.state.http_rate_limiter = PerIpSlidingWindowLimiter(
        max_requests=1,
        window_seconds=60.0,
        max_clients=100,
    )
    app.state.product_lookup_service = fake_service

    try:
        # Trusted peer (127.0.0.1) appends real client IP as second X-Forwarded-For header line
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app, client=("127.0.0.1", 50000)),
            base_url="http://testserver",
        ) as trusted_client:
            r1 = await trusted_client.get(
                "/api/v1/products/3017620422003",
                headers=[
                    ("x-forwarded-for", "1.1.1.1"),
                    ("x-forwarded-for", "203.0.113.55, 10.10.0.1"),
                ],
            )
            # Attacker varies spoofed leading XFF header while proxy appends same real IP
            r2 = await trusted_client.get(
                "/api/v1/products/3017620422003",
                headers=[
                    ("x-forwarded-for", "8.8.8.8"),
                    ("x-forwarded-for", "203.0.113.55, 10.10.0.1"),
                ],
            )
            # Malformed trailing duplicate header fails closed to direct trusted peer (127.0.0.1)
            r_bad_1 = await trusted_client.get(
                "/api/v1/products/3017620422003",
                headers=[
                    ("x-forwarded-for", "203.0.113.99"),
                    ("x-forwarded-for", "not-an-ip"),
                ],
            )
            r_bad_2 = await trusted_client.get(
                "/api/v1/products/3017620422003",
                headers=[
                    ("x-forwarded-for", "203.0.113.88"),
                    ("x-forwarded-for", "also-bad"),
                ],
            )

        assert r1.status_code == 200
        assert r2.status_code == 429
        assert r_bad_1.status_code == 200
        assert r_bad_2.status_code == 429

        # Untrusted peer (198.51.100.40) ignores all XFF header lines completely
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app, client=("198.51.100.40", 50000)),
            base_url="http://testserver",
        ) as untrusted_client:
            u1 = await untrusted_client.get(
                "/api/v1/products/3017620422003",
                headers=[
                    ("x-forwarded-for", "203.0.113.1"),
                    ("x-forwarded-for", "203.0.113.2"),
                ],
            )
            u2 = await untrusted_client.get(
                "/api/v1/products/3017620422003",
                headers=[
                    ("x-forwarded-for", "203.0.113.3"),
                    ("x-forwarded-for", "203.0.113.4"),
                ],
            )

        assert u1.status_code == 200
        assert u2.status_code == 429
    finally:
        for attr in ("http_rate_limiter", "product_lookup_service"):
            if hasattr(app.state, attr):
                delattr(app.state, attr)
