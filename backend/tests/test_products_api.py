"""Offline FastAPI API, OpenAPI, error mapping, and lifespan tests for M1-E Stage 2."""

from __future__ import annotations

import json
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from typing import TYPE_CHECKING, Any
from unittest.mock import AsyncMock, MagicMock, patch

if TYPE_CHECKING:
    from collections.abc import AsyncGenerator

import httpx
import pytest

from app.dependencies import get_off_client, get_product_lookup_service
from app.integrations.open_food_facts.client import OFFClient, SlidingWindowRateLimiter
from app.main import app
from app.schemas import DEFAULT_SCORING_DISCLAIMER
from app.services.barcode import BarcodeValidationError, validate_barcode
from app.services.normalization_types import (
    AllergenConflict,
    NormalizedAllergenItem,
    NormalizedIngredientItem,
    NormalizedIngredientNode,
    NormalizedNutritionItem,
)
from app.services.product_lookup import (
    LookupInvalidBarcodeError,
    ProductLookupResult,
    ProductLookupScoring,
    ProductNotFoundError,
    ProductUpstreamUnavailableError,
)


def _sample_lookup_result(**overrides: Any) -> ProductLookupResult:
    now = datetime(2026, 12, 10, 18, 0, 0, tzinfo=UTC)
    defaults: dict[str, Any] = {
        "gtin14": "03017620422003",
        "barcode": "3017620422003",
        "barcode_format": "EAN_13",
        "product_type": "food",
        "source_name": "open_food_facts",
        "source_api_version": "v3",
        "name": "Hazelnut Spread",
        "brand": "Ferrero",
        "generic_name": None,
        "quantity_text": "400 g",
        "serving_size_text": "15 g",
        "serving_quantity": Decimal("15.000"),
        "serving_quantity_unit": "g",
        "image_url": "https://images.openfoodfacts.org/product.jpg",
        "image_thumb_url": "https://images.openfoodfacts.org/thumb.jpg",
        "primary_lang": "en",
        "countries_tags": ("en:france",),
        "languages_tags": ("en:english",),
        "source_completeness_score": Decimal("0.8750"),
        "source_completeness_origin": "open_food_facts_checklist",
        "nutrition_facts": (
            NormalizedNutritionItem(
                nutrient_key="energy_kcal",
                basis="100g",
                value_numeric=Decimal("539.0000"),
                unit="kcal",
                data_state="known",
                value_origin="inferred",
                raw_value_text="539",
                raw_unit="kcal",
            ),
            NormalizedNutritionItem(
                nutrient_key="fiber",
                basis="100g",
                value_numeric=None,
                unit=None,
                data_state="unknown",
                value_origin="none",
            ),
            NormalizedNutritionItem(
                nutrient_key="salt",
                basis="100g",
                value_numeric=Decimal("0.0000"),
                unit="g",
                data_state="known",
                value_origin="inferred",
                raw_value_text="0",
                raw_unit="g",
            ),
            NormalizedNutritionItem(
                nutrient_key="sugars",
                basis="100g",
                value_numeric=Decimal("58.0000"),
                unit="g",
                data_state="conflicting",
                value_origin="inferred",
                raw_value_text="58",
                raw_unit="g",
                notes="sugars exceeds carbohydrates beyond 0.5 g tolerance",
            ),
        ),
        "ingredients": (
            NormalizedIngredientItem(
                language="en",
                raw_text="Sugar, Hazelnuts (13%)",
                parsed_items=(
                    NormalizedIngredientNode(position=1, id="en:sugar", text="Sugar"),
                    NormalizedIngredientNode(
                        position=2,
                        id="en:hazelnuts",
                        text="Hazelnuts",
                        percent=Decimal("13"),
                        raw_percentages=(("percent", "13"),),
                        sub_ingredients=(
                            NormalizedIngredientNode(
                                position=1,
                                id="en:roasted-hazelnuts",
                                text="Roasted Hazelnuts",
                            ),
                        ),
                    ),
                ),
                parse_status="parsed",
            ),
        ),
        "allergens": (
            NormalizedAllergenItem(
                allergen_tag="en:milk",
                allergen_name="Milk",
                status="contains",
                source="inferred",
                raw_tag="milk",
            ),
            NormalizedAllergenItem(
                allergen_tag="en:milk",
                allergen_name="Milk",
                status="may_contain",
                source="off_tag",
                raw_tag="en:milk",
            ),
        ),
        "allergen_conflicts": (
            AllergenConflict(
                allergen_tag="en:milk",
                allergen_name="Milk",
                statuses=("contains", "may_contain"),
                sources=("inferred", "off_tag"),
            ),
        ),
        "data_quality_errors": (),
        "data_quality_warnings": ("conflicting_macros",),
        "field_states": (
            ("allergens", "conflicting"),
            ("brand", "known"),
            ("ingredients", "parsed"),
            ("name", "known"),
            ("nutrition", "conflicting"),
        ),
        "source_product_id": "3017620422003",
        "source_schema_version": 1004,
        "source_language": "en",
        "source_last_modified_at": datetime(2026, 11, 1, 10, 30, 0, tzinfo=UTC),
        "source_warnings_json": json.dumps([{"raw_internal": "must never leak"}]),
        "retrieved_at": now,
        "normalized_at": now,
        "expires_at": now + timedelta(days=30),
        "source_status": "active",
        "last_refresh_status": "success",
        "freshness_warning": False,
        "cache_status": "cache_miss_fetched",
        "stale_reason": None,
    }
    defaults.update(overrides)
    return ProductLookupResult(**defaults)


class _StubLookupService:
    def __init__(self, handler: Any) -> None:
        self._handler = handler
        self.calls: list[str] = []

    async def lookup(self, raw_barcode: str) -> ProductLookupResult:
        self.calls.append(raw_barcode)
        return await self._handler(raw_barcode)


@pytest.fixture
async def api_client() -> AsyncGenerator[httpx.AsyncClient, None]:
    app.dependency_overrides.clear()
    try:
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app),
            base_url="http://test",
        ) as client:
            yield client
    finally:
        app.dependency_overrides.clear()


async def test_product_lookup_success_exact_json_structure(
    api_client: httpx.AsyncClient,
) -> None:
    """GET /api/v1/products/{barcode} returns exact ProductResponse JSON contract."""
    sample = _sample_lookup_result()

    async def _ok(_barcode: str) -> ProductLookupResult:
        return sample

    stub = _StubLookupService(_ok)
    app.dependency_overrides[get_product_lookup_service] = lambda: stub

    response = await api_client.get("/api/v1/products/3017620422003")
    assert response.status_code == 200
    assert "application/json" in response.headers["content-type"]
    assert stub.calls == ["3017620422003"]

    body = response.json()
    assert body["gtin14"] == "03017620422003"
    assert body["barcode"] == "3017620422003"
    assert body["barcode_format"] == "EAN_13"
    assert body["product_type"] == "food"

    # Decimals serialize as exact precision JSON strings
    assert body["identity"]["serving_quantity"] == "15.000"
    assert body["data_quality"]["source_completeness_score"] == "0.8750"

    facts_by_key = {
        (item["basis"], item["nutrient_key"]): item for item in body["nutrition"]["facts"]
    }
    assert facts_by_key[("100g", "energy_kcal")]["value"] == "539.0000"
    assert facts_by_key[("100g", "salt")]["value"] == "0.0000"
    assert facts_by_key[("100g", "fiber")]["value"] is None
    assert facts_by_key[("100g", "sugars")]["value"] is None
    assert facts_by_key[("100g", "sugars")]["reported_value"] == "58.0000"
    assert body["nutrition"]["missing_fields"] == ["100g:fiber"]

    # Nested ingredient hierarchy preserved
    hazelnuts = body["ingredients"][0]["parsed_items"][1]
    assert hazelnuts["percent"] == "13"
    assert hazelnuts["raw_percentages"] == {"percent": "13"}
    assert hazelnuts["sub_ingredients"][0]["text"] == "Roasted Hazelnuts"

    # Allergen conflicts disclosed and no raw OFF leakage
    assert len(body["allergens"]["conflicts"]) == 1
    assert body["allergens"]["conflicts"][0]["statuses"] == ["contains", "may_contain"]
    assert "must never leak" not in response.text
    assert "raw_payload" not in body
    assert "source_warnings" not in body
    assert "refresh_claim_id" not in body["provenance"]


async def test_product_lookup_stale_fallback_and_control_char_invalid_barcode(
    api_client: httpx.AsyncClient,
) -> None:
    """Stale fallback surfaces freshness_warning; oversized invalid barcode omits echoed details."""
    stale = _sample_lookup_result(
        freshness_warning=True,
        cache_status="stale_fallback",
        stale_reason="upstream_timeout",
    )

    async def _stale(_barcode: str) -> ProductLookupResult:
        return stale

    app.dependency_overrides[get_product_lookup_service] = lambda: _StubLookupService(_stale)
    res = await api_client.get("/api/v1/products/3017620422003")
    assert res.status_code == 200
    prov = res.json()["provenance"]
    assert prov["freshness_warning"] is True
    assert prov["cache_status"] == "stale_fallback"
    assert prov["stale_reason"] == "upstream_timeout"

    async def _too_long(_barcode: str) -> ProductLookupResult:
        raise LookupInvalidBarcodeError("Barcode input exceeds maximum supported length of 64.")

    app.dependency_overrides[get_product_lookup_service] = lambda: _StubLookupService(_too_long)
    long_barcode = "1" * 65
    res_long = await api_client.get(f"/api/v1/products/{long_barcode}")
    assert res_long.status_code == 422
    assert res_long.json()["error"]["details"] is None

    res_ctrl = await api_client.get("/api/v1/products/1234%075678")
    assert res_ctrl.status_code == 422
    assert res_ctrl.json()["error"]["details"] is None


async def test_product_lookup_invalid_barcode_returns_422(
    api_client: httpx.AsyncClient,
) -> None:
    """Invalid barcode raises LookupInvalidBarcodeError mapped to 422 ErrorResponse."""

    async def _invalid(raw_barcode: str) -> ProductLookupResult:
        try:
            validate_barcode(raw_barcode)
        except BarcodeValidationError as exc:
            raise LookupInvalidBarcodeError(str(exc), code=exc.code) from exc
        raise AssertionError("Expected invalid barcode")

    app.dependency_overrides[get_product_lookup_service] = lambda: _StubLookupService(_invalid)

    response = await api_client.get("/api/v1/products/3017620422004")
    assert response.status_code == 422
    assert response.json() == {
        "error": {
            "code": "INVALID_BARCODE",
            "message": "Invalid GS1 check digit.",
            "details": {"submitted_barcode": "3017620422004"},
        }
    }


async def test_product_lookup_not_found_and_non_food_return_404(
    api_client: httpx.AsyncClient,
) -> None:
    """ProductNotFoundError distinguishes PRODUCT_NOT_FOUND vs NON_FOOD_PRODUCT on 404."""

    async def _not_found(_barcode: str) -> ProductLookupResult:
        raise ProductNotFoundError(
            "secret internal detail should not appear verbatim",
            gtin14="03017620422003",
            submitted_barcode="3017620422003",
            reason="not_found",
        )

    app.dependency_overrides[get_product_lookup_service] = lambda: _StubLookupService(_not_found)
    res_nf = await api_client.get("/api/v1/products/3017620422003")
    assert res_nf.status_code == 404
    assert res_nf.json() == {
        "error": {
            "code": "PRODUCT_NOT_FOUND",
            "message": "Product not found.",
            "details": {
                "gtin14": "03017620422003",
                "submitted_barcode": "3017620422003",
                "reason": "not_found",
            },
        }
    }

    async def _non_food(_barcode: str) -> ProductLookupResult:
        raise ProductNotFoundError(
            "secret sister-host url https://world.openbeautyfacts.org/...",
            gtin14="03017620422003",
            submitted_barcode="3017620422003",
            reason="non_food",
        )

    app.dependency_overrides[get_product_lookup_service] = lambda: _StubLookupService(_non_food)
    res_non_food = await api_client.get("/api/v1/products/3017620422003")
    assert res_non_food.status_code == 404
    assert res_non_food.json()["error"]["code"] == "NON_FOOD_PRODUCT"
    assert res_non_food.json()["error"]["details"]["reason"] == "non_food"
    assert "openbeautyfacts" not in res_non_food.text


@pytest.mark.parametrize(
    ("http_status", "retry_after", "expected_code"),
    [
        (None, 23, "LOCAL_RATE_LIMITED"),
        (None, None, "LOCAL_RATE_LIMITED"),
        (429, 120, "UPSTREAM_RATE_LIMITED"),
        (429, None, "UPSTREAM_RATE_LIMITED"),
    ],
)
async def test_product_lookup_rate_limits_and_retry_after_header(
    api_client: httpx.AsyncClient,
    http_status: int | None,
    retry_after: int | None,
    expected_code: str,
) -> None:
    """Local and upstream 429 both return 503 with distinct codes and truthful Retry-After."""

    async def _rate_limited(_barcode: str) -> ProductLookupResult:
        raise ProductUpstreamUnavailableError(
            "internal detail with https://world.openfoodfacts.org/api/v3/product/3017620422003",
            gtin14="03017620422003",
            submitted_barcode="3017620422003",
            outcome="rate_limited",
            retry_after_seconds=retry_after,
            http_status=http_status,
        )

    app.dependency_overrides[get_product_lookup_service] = lambda: _StubLookupService(_rate_limited)
    response = await api_client.get("/api/v1/products/3017620422003")

    assert response.status_code == 503
    body = response.json()
    assert body["error"]["code"] == expected_code
    assert body["error"]["details"]["outcome"] == "rate_limited"
    assert "world.openfoodfacts.org" not in response.text

    if retry_after is not None:
        assert response.headers["retry-after"] == str(retry_after)
        assert body["error"]["details"]["retry_after_seconds"] == retry_after
    else:
        assert "retry-after" not in response.headers
        assert "retry_after_seconds" not in body["error"]["details"]


async def test_product_lookup_timeout_upstream_malformed_and_unexpected_error(
    api_client: httpx.AsyncClient,
) -> None:
    """Timeout/upstream -> 503, malformed -> 502, unexpected exception -> 500 without leaks."""

    async def _timeout(_barcode: str) -> ProductLookupResult:
        raise ProductUpstreamUnavailableError(
            "Timeout connecting to 104.21.0.1:443",
            gtin14="03017620422003",
            submitted_barcode="3017620422003",
            outcome="timeout",
        )

    app.dependency_overrides[get_product_lookup_service] = lambda: _StubLookupService(_timeout)
    res_timeout = await api_client.get("/api/v1/products/3017620422003")
    assert res_timeout.status_code == 503
    assert res_timeout.json()["error"]["code"] == "UPSTREAM_TIMEOUT"
    assert "retry-after" not in res_timeout.headers
    assert "104.21.0.1" not in res_timeout.text

    async def _upstream(_barcode: str) -> ProductLookupResult:
        raise ProductUpstreamUnavailableError(
            "HTTP 502 from internal proxy",
            gtin14="03017620422003",
            submitted_barcode="3017620422003",
            outcome="upstream_error",
            http_status=502,
        )

    app.dependency_overrides[get_product_lookup_service] = lambda: _StubLookupService(_upstream)
    res_up = await api_client.get("/api/v1/products/3017620422003")
    assert res_up.status_code == 503
    assert res_up.json()["error"]["code"] == "UPSTREAM_UNAVAILABLE"
    assert "internal proxy" not in res_up.text

    async def _malformed(_barcode: str) -> ProductLookupResult:
        raise ProductUpstreamUnavailableError(
            "JSONDecodeError on raw body b'{corrupt}'",
            gtin14="03017620422003",
            submitted_barcode="3017620422003",
            outcome="malformed",
            http_status=200,
        )

    app.dependency_overrides[get_product_lookup_service] = lambda: _StubLookupService(_malformed)
    res_mal = await api_client.get("/api/v1/products/3017620422003")
    assert res_mal.status_code == 502
    assert res_mal.json()["error"]["code"] == "UPSTREAM_MALFORMED_RESPONSE"
    assert "corrupt" not in res_mal.text

    async def _unexpected(_barcode: str) -> ProductLookupResult:
        raise RuntimeError("postgresql+asyncpg://owl:secret-password@localhost:5432/owls_nest")

    app.dependency_overrides[get_product_lookup_service] = lambda: _StubLookupService(_unexpected)
    res_500 = await api_client.get("/api/v1/products/3017620422003")
    assert res_500.status_code == 500
    assert res_500.json() == {
        "error": {
            "code": "INTERNAL_ERROR",
            "message": "An unexpected internal error occurred.",
            "details": None,
        }
    }
    assert "secret-password" not in res_500.text


async def test_health_unchanged_no_search_route_and_openapi_contract(
    api_client: httpx.AsyncClient,
) -> None:
    """/health stays unchanged, search is absent, and OpenAPI documents the lookup endpoint."""
    health = await api_client.get("/health")
    assert health.status_code == 200
    assert health.json() == {
        "status": "ok",
        "service": "owls-nest-backend",
        "version": "0.1.0",
    }

    search_attempt = await api_client.get("/api/v1/products?q=nutella")
    assert search_attempt.status_code == 404

    openapi = await api_client.get("/openapi.json")
    assert openapi.status_code == 200
    schema = openapi.json()
    assert "/health" in schema["paths"]
    assert "/api/v1/products/{barcode}" in schema["paths"]
    assert "get" in schema["paths"]["/api/v1/products/{barcode}"]
    assert set(schema["paths"]["/api/v1/products/{barcode}"].keys()) == {"get"}
    assert "ProductResponse" in schema["components"]["schemas"]
    assert "ProductScoringResponse" in schema["components"]["schemas"]
    assert "ErrorResponse" in schema["components"]["schemas"]


async def test_uninitialized_lifespan_raises_without_silent_fallback() -> None:
    """Dependencies fail explicitly if lifespan has not initialized app.state."""
    for attr in ("product_lookup_service", "lock_registry", "off_client", "rate_limiter"):
        if hasattr(app.state, attr):
            delattr(app.state, attr)

    fake_request = MagicMock()
    fake_request.app = app

    with pytest.raises(RuntimeError, match="OFFClient"):
        get_off_client(fake_request)

    with pytest.raises(RuntimeError, match="ProductLookupService"):
        get_product_lookup_service(fake_request)


async def test_lifespan_constructs_reuses_and_closes_app_scoped_resources() -> None:
    """Lifespan shares one OFFClient/limiter/service across requests and closes cleanly."""
    mock_http_client = MagicMock(spec=httpx.AsyncClient)
    mock_http_client.aclose = AsyncMock()

    created_clients: list[OFFClient] = []
    created_limiters: list[SlidingWindowRateLimiter] = []

    def _build_limiter(
        *, max_requests: int = 15, window_seconds: float = 60.0
    ) -> SlidingWindowRateLimiter:
        limiter = SlidingWindowRateLimiter(max_requests=max_requests, window_seconds=window_seconds)
        created_limiters.append(limiter)
        return limiter

    def _build_client(*, rate_limiter: SlidingWindowRateLimiter) -> OFFClient:
        client = OFFClient(http_client=mock_http_client, rate_limiter=rate_limiter)
        client._owns_client = True  # verify OFFClient.aclose invokes http_client.aclose once
        created_clients.append(client)
        return client

    fake_engine = MagicMock()
    fake_engine.dispose = AsyncMock()

    app.dependency_overrides.clear()
    with (
        patch("app.main.SlidingWindowRateLimiter", side_effect=_build_limiter),
        patch("app.main.OFFClient", side_effect=_build_client),
        patch("app.main.engine", fake_engine),
    ):
        async with app.router.lifespan_context(app):
            assert len(created_limiters) == 1
            assert len(created_clients) == 1
            shared_service = app.state.product_lookup_service
            shared_client = app.state.off_client

            fake_request = MagicMock()
            fake_request.app = app
            assert get_off_client(fake_request) is shared_client
            assert get_product_lookup_service(fake_request) is shared_service

            shared_service.lookup = AsyncMock(return_value=_sample_lookup_result())  # type: ignore[method-assign]
            async with httpx.AsyncClient(
                transport=httpx.ASGITransport(app=app),
                base_url="http://test",
            ) as client:
                r1 = await client.get("/api/v1/products/3017620422003")
                r2 = await client.get("/api/v1/products/3017620422003")

            assert r1.status_code == 200
            assert r2.status_code == 200
            assert len(created_clients) == 1
            assert len(created_limiters) == 1
            assert shared_service.lookup.await_count == 2

        mock_http_client.aclose.assert_awaited_once()
        fake_engine.dispose.assert_awaited_once()
        assert not hasattr(app.state, "product_lookup_service")
        assert not hasattr(app.state, "off_client")


async def test_lifespan_disposes_engine_even_when_off_client_aclose_fails() -> None:
    """Shutdown disposes DB engine and cleans app.state across cleanup errors."""
    failing_client = MagicMock(spec=OFFClient)
    failing_client.aclose = AsyncMock(side_effect=RuntimeError("close failed"))
    fake_engine = MagicMock()
    fake_engine.dispose = AsyncMock()

    with (
        patch("app.main.OFFClient", return_value=failing_client),
        patch("app.main.engine", fake_engine),
        pytest.raises(RuntimeError, match="close failed"),
    ):
        async with app.router.lifespan_context(app):
            assert app.state.off_client is failing_client

    failing_client.aclose.assert_awaited_once()
    fake_engine.dispose.assert_awaited_once()
    assert not hasattr(app.state, "product_lookup_service")
    assert not hasattr(app.state, "off_client")

    ok_client = MagicMock(spec=OFFClient)
    ok_client.aclose = AsyncMock()
    failing_engine = MagicMock()
    failing_engine.dispose = AsyncMock(side_effect=RuntimeError("dispose failed"))

    with (
        patch("app.main.OFFClient", return_value=ok_client),
        patch("app.main.engine", failing_engine),
        pytest.raises(RuntimeError, match="dispose failed"),
    ):
        async with app.router.lifespan_context(app):
            pass

    ok_client.aclose.assert_awaited_once()
    failing_engine.dispose.assert_awaited_once()
    assert not hasattr(app.state, "product_lookup_service")

    failing_client2 = MagicMock(spec=OFFClient)
    failing_client2.aclose = AsyncMock(side_effect=RuntimeError("close failed 2"))
    failing_engine2 = MagicMock()
    failing_engine2.dispose = AsyncMock(side_effect=RuntimeError("dispose failed 2"))

    with (
        patch("app.main.OFFClient", return_value=failing_client2),
        patch("app.main.engine", failing_engine2),
        pytest.raises(ExceptionGroup, match="Lifespan shutdown cleanup errors"),
    ):
        async with app.router.lifespan_context(app):
            pass

    failing_client2.aclose.assert_awaited_once()
    failing_engine2.dispose.assert_awaited_once()
    assert not hasattr(app.state, "off_client")


async def test_uninitialized_lifespan_fails_explicitly_over_http(
    api_client: httpx.AsyncClient,
) -> None:
    """HTTP request without lifespan or dependency override raises RuntimeError directly."""
    for attr in ("product_lookup_service", "lock_registry", "off_client", "rate_limiter"):
        if hasattr(app.state, attr):
            delattr(app.state, attr)

    with pytest.raises(RuntimeError, match="Application lifespan has not initialized"):
        await api_client.get("/api/v1/products/3017620422003")


async def test_product_lookup_exposes_scoring_when_present_and_hides_hashes(
    api_client: httpx.AsyncClient,
) -> None:
    """When lookup result carries public scoring projection, GET serializes it safely."""
    unexposed = _sample_lookup_result()
    app.dependency_overrides[get_product_lookup_service] = lambda: _StubLookupService(
        lambda _b: AsyncMock(return_value=unexposed)()
    )
    res_null = await api_client.get("/api/v1/products/3017620422003")
    assert res_null.status_code == 200
    assert res_null.json()["scoring"] is None

    exposed = _sample_lookup_result(
        scoring=ProductLookupScoring(
            engine_version="v1.1.0",
            scoreable=True,
            profile="general_solid_foods_100g",
            basis="100g",
            sugar_basis="added_sugars",
            is_interval=False,
            score=Decimal("78.50"),
            score_min=None,
            score_max=None,
            grade="B",
            grade_min=None,
            grade_max=None,
            withholding_reason=None,
            missing_inputs=(),
            warnings=(),
            negative_points=6,
            positive_points_min=4,
            positive_points_max=4,
            protein_capped=False,
            computed_at=datetime(2026, 12, 22, 12, 0, 0, tzinfo=UTC),
        )
    )
    app.dependency_overrides[get_product_lookup_service] = lambda: _StubLookupService(
        lambda _b: AsyncMock(return_value=exposed)()
    )
    res_ok = await api_client.get("/api/v1/products/3017620422003")
    assert res_ok.status_code == 200
    scoring_json = res_ok.json()["scoring"]
    assert scoring_json["score"] == "78.50"
    assert scoring_json["grade"] == "B"
    assert scoring_json["disclaimer"] == DEFAULT_SCORING_DISCLAIMER
    for forbidden in (
        "input_hash",
        "taxonomy_hash",
        "tag_source_rule_hash",
        "input_snapshot",
        "product_id",
        "source_record_id",
    ):
        assert forbidden not in scoring_json

    # Single-band interval (grade_min == grade_max with matching grade) serializes cleanly
    single_band = _sample_lookup_result(
        scoring=ProductLookupScoring(
            engine_version="v1.1.0",
            scoreable=True,
            profile="general_solid_foods_100g",
            basis="100g",
            sugar_basis="added_sugars",
            is_interval=True,
            score=None,
            score_min=Decimal("64.00"),
            score_max=Decimal("74.00"),
            grade="B",
            grade_min="B",
            grade_max="B",
            withholding_reason=None,
            missing_inputs=("100g:fiber",),
            warnings=(),
            negative_points=10,
            positive_points_min=2,
            positive_points_max=7,
            protein_capped=False,
            computed_at=datetime(2026, 12, 22, 12, 0, 0, tzinfo=UTC),
        )
    )
    app.dependency_overrides[get_product_lookup_service] = lambda: _StubLookupService(
        lambda _b: AsyncMock(return_value=single_band)()
    )
    res_single_band = await api_client.get("/api/v1/products/3017620422003")
    assert res_single_band.status_code == 200
    sb_scoring = res_single_band.json()["scoring"]
    assert sb_scoring["is_interval"] is True
    assert sb_scoring["score"] is None
    assert sb_scoring["score_min"] == "64.00"
    assert sb_scoring["score_max"] == "74.00"
    assert sb_scoring["grade"] == "B"
    assert sb_scoring["grade_min"] == "B"
    assert sb_scoring["grade_max"] == "B"

    # v2.0.0 bounded total sugars interval exposes policy_status & domain cleanly without hashes
    v2_exposed = _sample_lookup_result(
        scoring=ProductLookupScoring(
            engine_version="v2.0.0",
            scoreable=True,
            profile="general_solid_foods_100g",
            basis="100g",
            sugar_basis="bounded_total_sugars_interval",
            is_interval=True,
            score=None,
            score_min=Decimal("86.00"),
            score_max=Decimal("88.00"),
            grade="A",
            grade_min="A",
            grade_max="A",
            withholding_reason=None,
            missing_inputs=("100g:added_sugars",),
            warnings=("added_sugars_bounded_by_total_sugars",),
            negative_points=2,
            positive_points_min=8,
            positive_points_max=8,
            protein_capped=False,
            classification_domain="human_edible",
            category_id="provisional_staple_solids_100g",
            policy_status="provisional_launch",
            computed_at=datetime(2026, 12, 22, 12, 0, 0, tzinfo=UTC),
        )
    )
    app.dependency_overrides[get_product_lookup_service] = lambda: _StubLookupService(
        lambda _b: AsyncMock(return_value=v2_exposed)()
    )
    res_v2 = await api_client.get("/api/v1/products/3017620422003")
    assert res_v2.status_code == 200
    v2_json = res_v2.json()["scoring"]
    assert v2_json["engine_version"] == "v2.0.0"
    assert v2_json["sugar_basis"] == "bounded_total_sugars_interval"
    assert v2_json["policy_status"] == "provisional_launch"
    assert v2_json["category_id"] == "provisional_staple_solids_100g"
    assert "registry_hash" not in v2_json
    assert "classifier_rule_hash" not in v2_json
