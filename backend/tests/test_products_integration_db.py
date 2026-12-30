"""End-to-end HTTP -> FastAPI -> ProductLookupService -> PostgreSQL 16 integration tests."""

from __future__ import annotations

import asyncio
import json
from datetime import UTC, datetime, timedelta
from typing import TYPE_CHECKING, Any
from unittest.mock import AsyncMock, patch

import httpx
import pytest
from sqlalchemy import delete, func, pool, select, text, update
from sqlalchemy.exc import OperationalError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.config import settings
from app.db.session import engine as app_engine
from app.dependencies import get_product_lookup_service
from app.integrations.open_food_facts.client import OFFClient
from app.main import app
from app.models import (
    AiScoringEvaluation,
    DataProvenanceLog,
    Product,
    ProductAllergen,
    ProductIngredient,
    ProductNutrition,
    ProductSourceRecord,
    ScoringResultRecord,
)
from app.services.product_lookup import ProductLookupService
from app.services.scoring.ai_fallback import AI_CATEGORY_RESOLUTION_PUBLIC_EXPLANATION

if TYPE_CHECKING:
    from collections.abc import AsyncIterator

_TEST_GTINS = ("03017620422003", "00012345678905")


def _food_payload(
    *,
    code: str = "3017620422003",
    product_name: str = "Hazelnut Spread",
    brands: str = "Ferrero",
    sugars_100g: float = 56.3,
    salt_100g: float = 0.0,
    allergens_tags: list[str] | None = None,
    traces_tags: list[str] | None = None,
    envelope_status: str = "success",
    warnings: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    return {
        "code": code,
        "status": envelope_status,
        "warnings": warnings or [],
        "errors": [],
        "product": {
            "code": code,
            "product_type": "food",
            "product_name": product_name,
            "brands": brands,
            "nutrition_data_per": "100g",
            "nutriments": {
                "energy-kcal_100g": 539,
                "fat_100g": 30.9,
                "carbohydrates_100g": 57.5,
                "sugars_100g": sugars_100g,
                "proteins_100g": 6.3,
                "salt_100g": salt_100g,
            },
            "ingredients_text": "Sugar, Hazelnuts (13%)",
            "ingredients": [
                {"id": "en:sugar", "text": "Sugar"},
                {
                    "id": "en:hazelnuts",
                    "text": "Hazelnuts",
                    "percent": 13,
                    "ingredients": [{"id": "en:roasted-hazelnuts", "text": "Roasted Hazelnuts"}],
                },
            ],
            "lang": "en",
            "allergens_tags": allergens_tags or [],
            "traces_tags": traces_tags or [],
            "completeness": "0.875",
            "schema_version": 1004,
            "last_modified_t": 1700000000,
        },
    }


def _json_response(payload: dict[str, Any], status_code: int = 200) -> httpx.Response:
    return httpx.Response(
        status_code,
        content=json.dumps(payload).encode("utf-8"),
        headers={"content-type": "application/json"},
    )


async def _cleanup_gtins(session_factory: async_sessionmaker[AsyncSession]) -> None:
    async with session_factory() as session, session.begin():
        await session.execute(
            delete(DataProvenanceLog).where(DataProvenanceLog.gtin14.in_(_TEST_GTINS))
        )
        await session.execute(delete(Product).where(Product.gtin14.in_(_TEST_GTINS)))


@pytest.fixture
async def db_session_factory() -> AsyncIterator[async_sessionmaker[AsyncSession]]:
    # Detach any pooled connections left behind by earlier function-scoped event loop tests (e.g. test_db.py).
    app_engine.sync_engine.dispose(close=False)
    engine = create_async_engine(settings.database_url, poolclass=pool.NullPool)
    try:
        async with engine.connect() as conn:
            table_exists = await conn.scalar(text("SELECT to_regclass('public.products')"))
            if table_exists is None:
                pytest.skip("M1 schema migration 0001 has not been applied to PostgreSQL yet.")
    except (OperationalError, OSError) as exc:
        await engine.dispose()
        pytest.skip(
            f"PostgreSQL 16 not reachable at {settings.database_url} "
            f"(start with 'docker compose up -d db'): {exc}"
        )

    factory = async_sessionmaker(bind=engine, class_=AsyncSession, expire_on_commit=False)
    await _cleanup_gtins(factory)
    try:
        yield factory
    finally:
        await _cleanup_gtins(factory)
        await engine.dispose()


async def _public_dns(_host: str, _port: int) -> list[Any]:
    return [(2, 1, 6, "", ("213.36.253.178", 443))]


async def test_live_lifespan_http_to_postgres_cache_hit_and_shutdown(
    db_session_factory: async_sessionmaker[AsyncSession],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Real FastAPI lifespan initializes once, persists to Postgres, hits cache, and cleans up."""
    monkeypatch.setattr("app.config.settings.off_v36_enabled", False)
    monkeypatch.setattr("app.integrations.open_food_facts.client.settings.off_v36_enabled", False)
    monkeypatch.setattr("app.config.settings.scoring_compute_enabled", False)
    monkeypatch.setattr("app.services.product_lookup.settings.scoring_compute_enabled", False)
    off_requests: list[str] = []

    def off_handler(request: httpx.Request) -> httpx.Response:
        off_requests.append(str(request.url))
        return _json_response(
            _food_payload(
                code="3017620422003",
                salt_100g=0.0,
                allergens_tags=[],
                traces_tags=[],
                envelope_status="success_with_warnings",
                warnings=[{"raw_off_secret_warning": "must stay internal"}],
            )
        )

    real_async_client_cls = httpx.AsyncClient
    transport = httpx.MockTransport(off_handler)
    mocked_upstream_http = real_async_client_cls(transport=transport, follow_redirects=False)

    real_base_getaddrinfo = asyncio.BaseEventLoop.getaddrinfo

    async def fake_getaddrinfo(
        loop_self: asyncio.BaseEventLoop,
        host: Any,
        port: Any,
        *args: Any,
        **kwargs: Any,
    ) -> list[Any]:
        if isinstance(host, str) and "openfoodfacts.org" in host:
            return [(2, 1, 6, "", ("213.36.253.178", port))]
        return await real_base_getaddrinfo(loop_self, host, port, *args, **kwargs)

    app.dependency_overrides.clear()
    with (
        patch(
            "app.integrations.open_food_facts.client.httpx.AsyncClient",
            return_value=mocked_upstream_http,
        ),
        patch.object(asyncio.BaseEventLoop, "getaddrinfo", new=fake_getaddrinfo),
    ):
        async with app.router.lifespan_context(app):
            service_instance = app.state.product_lookup_service
            off_client_instance = app.state.off_client
            rate_limiter_instance = app.state.rate_limiter
            # Ensure OFFClient.aclose shuts down our mocked upstream client cleanly on exit.
            off_client_instance._owns_client = True

            async with real_async_client_cls(
                transport=httpx.ASGITransport(app=app),
                base_url="http://test",
            ) as api:
                health_res = await api.get("/health")
                assert health_res.status_code == 200
                assert health_res.json() == {
                    "status": "ok",
                    "service": "owls-nest-backend",
                    "version": "0.1.0",
                }

                # First lookup: cache miss -> OFF fetch -> persisted in all 6 tables
                miss_res = await api.get("/api/v1/products/3017620422003")
                assert miss_res.status_code == 200
                assert len(off_requests) == 1
                assert "/api/v3/product/3017620422003" in off_requests[0]

                miss_body = miss_res.json()
                assert miss_body["gtin14"] == "03017620422003"
                assert miss_body["provenance"]["cache_status"] == "cache_miss_fetched"
                assert miss_body["provenance"]["freshness_warning"] is False
                assert "must stay internal" not in miss_res.text
                assert "raw_payload" not in miss_body
                assert "refresh_claim_id" not in miss_body["provenance"]

                # Second lookup via canonical GTIN-14 alias -> DB cache hit with 0 OFF calls
                hit_res = await api.get("/api/v1/products/03017620422003")
                assert hit_res.status_code == 200
                assert len(off_requests) == 1
                hit_body = hit_res.json()
                assert hit_body["provenance"]["cache_status"] == "fresh_hit"
                assert hit_body["provenance"]["freshness_warning"] is False

                facts_by_key = {
                    (f["basis"], f["nutrient_key"]): f for f in hit_body["nutrition"]["facts"]
                }
                assert facts_by_key[("100g", "salt")]["value"] == "0.0000"
                assert facts_by_key[("100g", "fiber")]["value"] is None
                assert facts_by_key[("100g", "fiber")]["data_state"] == "unknown"
                assert "100g:fiber" in hit_body["nutrition"]["missing_fields"]
                assert hit_body["allergens"]["items"][0]["allergen_tag"] == "__all__"
                assert hit_body["allergens"]["items"][0]["status"] == "unknown"

            # Same app-scoped instances remained active across all requests
            assert app.state.product_lookup_service is service_instance
            assert app.state.off_client is off_client_instance
            assert app.state.rate_limiter is rate_limiter_instance

        # Shutdown closed OFFClient HTTP client and disposed SQLAlchemy engine pool
        assert mocked_upstream_http.is_closed is True
        assert app_engine.sync_engine.pool.checkedout() == 0
        assert not hasattr(app.state, "product_lookup_service")

    # Verify PostgreSQL persistence directly across normalized tables
    async with db_session_factory() as session:
        product = await session.scalar(select(Product).where(Product.gtin14 == "03017620422003"))
        assert product is not None
        assert product.barcode == "3017620422003"

        nutrition_count = await session.scalar(
            select(func.count(ProductNutrition.id)).where(ProductNutrition.product_id == product.id)
        )
        ingredient_count = await session.scalar(
            select(func.count(ProductIngredient.id)).where(
                ProductIngredient.product_id == product.id
            )
        )
        allergen_count = await session.scalar(
            select(func.count(ProductAllergen.id)).where(ProductAllergen.product_id == product.id)
        )
        source_rec = await session.scalar(
            select(ProductSourceRecord).where(ProductSourceRecord.product_id == product.id)
        )
        prov_rows = (
            await session.scalars(
                select(DataProvenanceLog).where(DataProvenanceLog.gtin14 == "03017620422003")
            )
        ).all()

        assert nutrition_count and nutrition_count >= 10
        assert ingredient_count == 1
        assert allergen_count == 1
        assert source_rec is not None
        assert source_rec.source_status == "active"
        assert source_rec.refresh_claim_id is None
        assert len(prov_rows) == 1
        assert prov_rows[0].barcode == "3017620422003"
        assert prov_rows[0].outcome == "found_with_warnings"


async def test_live_http_to_postgres_stale_fallback_refresh_and_invalidation(
    db_session_factory: async_sessionmaker[AsyncSession],
) -> None:
    """HTTP layer preserves stale fallback, atomic child refresh, and 404 invalidation."""
    phase = ["initial"]
    current_now = [datetime(2026, 12, 1, 12, 0, 0, tzinfo=UTC)]

    def handler(_request: httpx.Request) -> httpx.Response:
        if phase[0] == "initial":
            return _json_response(_food_payload(code="012345678905", product_name="Initial Oats"))
        if phase[0] == "transient_503":
            return httpx.Response(503, content=b"unavailable")
        if phase[0] == "refresh_ok":
            return _json_response(
                _food_payload(
                    code="012345678905",
                    product_name="Refreshed Oats",
                    sugars_100g=65.0,
                    allergens_tags=["en:milk"],
                    traces_tags=["en:milk"],
                )
            )
        return httpx.Response(
            404,
            content=json.dumps({"status": "failure", "result": {"id": "product_not_found"}}).encode(
                "utf-8"
            ),
            headers={"content-type": "application/json"},
        )

    transport = httpx.MockTransport(handler)
    upstream_http = httpx.AsyncClient(transport=transport, follow_redirects=False)
    off_client = OFFClient(
        http_client=upstream_http,
        dns_resolver=_public_dns,
        max_retries=0,
        retry_jitter_max_seconds=0.0,
        v36_enabled=False,
    )
    service = ProductLookupService(
        session_factory=db_session_factory,
        off_client=off_client,
        now_fn=lambda: current_now[0],
    )

    app.dependency_overrides[get_product_lookup_service] = lambda: service
    try:
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app),
            base_url="http://test",
        ) as api:
            # 1. Initial fetch -> 200 cache_miss_fetched
            r1 = await api.get("/api/v1/products/012345678905")
            assert r1.status_code == 200
            assert r1.json()["identity"]["name"] == "Initial Oats"
            assert r1.json()["provenance"]["cache_status"] == "cache_miss_fetched"

            # 2. Age past 30d TTL, upstream 503 -> 200 stale_fallback with freshness_warning
            current_now[0] += timedelta(days=31)
            phase[0] = "transient_503"
            r2 = await api.get("/api/v1/products/012345678905")
            assert r2.status_code == 200
            b2 = r2.json()
            assert b2["identity"]["name"] == "Initial Oats"
            assert b2["provenance"]["cache_status"] == "stale_fallback"
            assert b2["provenance"]["freshness_warning"] is True
            assert b2["provenance"]["stale_reason"] == "upstream_error"

            # 3. Advance past 15m cooldown, refresh succeeds with conflicting sugars + milk conflict
            current_now[0] += timedelta(minutes=16)
            phase[0] = "refresh_ok"
            r3 = await api.get("/api/v1/products/012345678905")
            assert r3.status_code == 200
            b3 = r3.json()
            assert b3["identity"]["name"] == "Refreshed Oats"
            assert b3["provenance"]["cache_status"] == "refreshed"
            assert b3["provenance"]["freshness_warning"] is False
            sugars = next(f for f in b3["nutrition"]["facts"] if f["nutrient_key"] == "sugars")
            assert sugars["data_state"] == "conflicting"
            assert sugars["value"] is None
            assert sugars["reported_value"] == "65.0000"
            assert len(b3["allergens"]["conflicts"]) == 1
            assert b3["allergens"]["conflicts"][0]["statuses"] == ["contains", "may_contain"]

            # 4. Expire TTL and OFF returns 404 -> 404 PRODUCT_NOT_FOUND + DB invalidated
            current_now[0] += timedelta(days=31)
            phase[0] = "not_found_404"
            r4 = await api.get("/api/v1/products/012345678905")
            assert r4.status_code == 404
            assert r4.json()["error"]["code"] == "PRODUCT_NOT_FOUND"
    finally:
        app.dependency_overrides.clear()
        await upstream_http.aclose()

    async with db_session_factory() as session, session.begin():
        # Verify source_status invalidated_not_found in DB
        src = await session.scalar(
            select(ProductSourceRecord).where(
                ProductSourceRecord.source_product_id == "012345678905"
            )
        )
        assert src is not None
        assert src.source_status == "invalidated_not_found"
        # Confirm DB cleanup helper still runs cleanly even if modified directly
        await session.execute(
            update(ProductSourceRecord)
            .where(ProductSourceRecord.id == src.id)
            .values(updated_at=current_now[0])
        )


async def test_live_lifespan_disposes_real_engine_when_off_aclose_fails(
    db_session_factory: async_sessionmaker[AsyncSession],
) -> None:
    """Real app lifespan disposes real PostgreSQL AsyncEngine even if OFFClient.aclose raises."""
    _ = db_session_factory  # ensures PostgreSQL 16 is reachable and migrated
    app.dependency_overrides.clear()

    with pytest.raises(RuntimeError, match="simulated off close error"):
        async with app.router.lifespan_context(app):
            # Touch real DB through engine so pool holds an active checked-in connection
            async with app_engine.connect() as conn:
                assert (await conn.execute(text("SELECT 1"))).scalar() == 1
            assert app_engine.sync_engine.pool.checkedin() >= 1  # type: ignore[attr-defined]
            app.state.off_client.aclose = AsyncMock(  # type: ignore[method-assign]
                side_effect=RuntimeError("simulated off close error")
            )

    assert app_engine.sync_engine.pool.checkedin() == 0  # type: ignore[attr-defined]
    assert app_engine.sync_engine.pool.checkedout() == 0  # type: ignore[attr-defined]
    assert not hasattr(app.state, "product_lookup_service")
    assert not hasattr(app.state, "off_client")


async def test_fresh_cache_hit_consolidates_queries_defers_raw_payload_and_gzips_response(
    db_session_factory: async_sessionmaker[AsyncSession],
) -> None:
    """Fresh cache hit runs <=4 SQL statements without loading raw_payload and compresses >=1KB."""
    from sqlalchemy import event

    payload = _food_payload()
    payload["product"]["categories_tags"] = ["en:breakfasts", "en:spreads"]

    async def _handler(_request: httpx.Request) -> httpx.Response:
        return _json_response(payload)

    upstream_http = httpx.AsyncClient(transport=httpx.MockTransport(_handler))
    off_client = OFFClient(
        http_client=upstream_http,
        v36_enabled=False,
        dns_resolver=lambda _h, _p: asyncio.sleep(0, result=[(2, 1, 6, "", ("104.26.0.1", 443))]),
    )
    service = ProductLookupService(
        session_factory=db_session_factory,
        off_client=off_client,
    )
    app.dependency_overrides[get_product_lookup_service] = lambda: service

    sync_engine = db_session_factory.kw["bind"].sync_engine
    sql_statements: list[str] = []

    def _on_sql(
        _conn: object,
        _cursor: object,
        statement: str,
        _params: object,
        _ctx: object,
        _many: bool,
    ) -> None:
        sql_statements.append(" ".join(statement.split()))

    try:
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app), base_url="http://test"
        ) as api:
            miss_resp = await api.get("/api/v1/products/3017620422003")
            assert miss_resp.status_code == 200
            assert miss_resp.json()["provenance"]["cache_status"] == "cache_miss_fetched"

            sql_statements.clear()
            event.listen(sync_engine, "before_cursor_execute", _on_sql)
            try:
                hit_resp = await api.get(
                    "/api/v1/products/3017620422003",
                    headers={"Accept-Encoding": "gzip"},
                )
            finally:
                event.remove(sync_engine, "before_cursor_execute", _on_sql)

            assert hit_resp.status_code == 200
            assert hit_resp.headers.get("content-encoding") == "gzip"
            assert hit_resp.headers["x-content-type-options"] == "nosniff"
            body = hit_resp.json()
            assert body["provenance"]["cache_status"] == "fresh_hit"
            assert body["identity"]["categories_tags"] == ["en:breakfasts", "en:spreads"]
            assert 1 <= len(sql_statements) <= 4
            assert sql_statements[0].count("product_source_records.raw_payload") == 1
            assert "jsonb_extract_path(product_source_records.raw_payload," in sql_statements[0]
    finally:
        app.dependency_overrides.clear()
        await upstream_http.aclose()


async def test_fresh_cache_hit_ai_assisted_preserves_fields_and_query_count(
    db_session_factory: async_sessionmaker[AsyncSession],
) -> None:
    """AI-assisted fresh hit uses <=4 SQL queries and preserves all 4 AI response fields."""
    from decimal import Decimal

    from sqlalchemy import event

    async with db_session_factory() as session:
        ver = await session.scalar(text("SELECT version_num FROM alembic_version"))
        if ver != "0007":
            pytest.skip(f"Migration 0007 not active on test DB (found {ver!r}).")

    payload = _food_payload(code="012345678905")
    payload["product"]["categories_tags"] = ["en:snacks"]

    async def _handler(_request: httpx.Request) -> httpx.Response:
        return _json_response(payload)

    upstream_http = httpx.AsyncClient(transport=httpx.MockTransport(_handler))
    off_client = OFFClient(
        http_client=upstream_http,
        v36_enabled=False,
        dns_resolver=lambda _h, _p: asyncio.sleep(0, result=[(2, 1, 6, "", ("104.26.0.1", 443))]),
    )
    service = ProductLookupService(
        session_factory=db_session_factory,
        off_client=off_client,
    )
    app.dependency_overrides[get_product_lookup_service] = lambda: service

    sync_engine = db_session_factory.kw["bind"].sync_engine
    sql_statements: list[str] = []

    def _on_sql(
        _conn: object,
        _cursor: object,
        statement: str,
        _params: object,
        _ctx: object,
        _many: bool,
    ) -> None:
        sql_statements.append(" ".join(statement.split()))

    try:
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app), base_url="http://test"
        ) as api:
            miss_resp = await api.get("/api/v1/products/012345678905")
            assert miss_resp.status_code == 200

            async with db_session_factory() as session, session.begin():
                prod = await session.scalar(
                    select(Product).where(Product.gtin14 == "00012345678905")
                )
                src = await session.scalar(
                    select(ProductSourceRecord).where(ProductSourceRecord.product_id == prod.id)
                )
                assert prod is not None and src is not None
                ai_eval = AiScoringEvaluation(
                    product_id=prod.id,
                    source_record_id=src.id,
                    deterministic_scoring_result_id=prod.current_scoring_result_id,
                    ai_methodology_version="ai-fallback-v1.0.0",
                    prompt_version="ai-prompt-v1",
                    provider="gemini",
                    model_id="gemini-3.5-flash-lite",
                    input_payload_hash="a" * 64,
                    deterministic_withholding_reason="missing_categories_tags",
                    status="recovered_scored",
                    recovered_category_id="provisional_chips_savoury_snacks_100g",
                    sanitized_input_snapshot={"product_name": "Hazelnut Spread"},
                    raw_structured_output={
                        "reasoning_summary": "Verified snack metadata from label.",
                    },
                    evidence_citations=[
                        {"field": "product_name", "quote": "Hazelnut Spread"},
                        {"field": "categories_tags", "quote": "en:snacks"},
                    ],
                )
                session.add(ai_eval)
                await session.flush()

                ai_scoring = ScoringResultRecord(
                    product_id=prod.id,
                    source_record_id=src.id,
                    engine_version="v3.0.0",
                    registry_hash="c" * 64,
                    classifier_rule_hash="d" * 64,
                    classification_domain="human_edible",
                    category_id="provisional_chips_savoury_snacks_100g",
                    policy_status="provisional_launch",
                    input_hash="b" * 64,
                    profile="general_solid_foods_100g",
                    engine_family="solid_core",
                    scoreability_tier="reliable",
                    basis="100g",
                    sugar_basis="added_sugars",
                    scoreable=True,
                    is_interval=False,
                    score=Decimal("79.99"),
                    grade="B",
                    warnings=[
                        "category_resolved_via_ai_evidence",
                        "grade_capped_to_b_ai_category_recovery",
                    ],
                    negative_points=8,
                    positive_points_min=2,
                    positive_points_max=2,
                    protein_capped=False,
                    evaluation_pathway="ai_assisted",
                    ai_evaluation_id=ai_eval.id,
                    ai_methodology_version="ai-fallback-v1.0.0",
                    input_snapshot={"profile": "general_solid_foods_100g"},
                )
                session.add(ai_scoring)
                await session.flush()
                prod.current_scoring_result_id = ai_scoring.id

            sql_statements.clear()
            event.listen(sync_engine, "before_cursor_execute", _on_sql)
            try:
                hit_resp = await api.get("/api/v1/products/012345678905")
            finally:
                event.remove(sync_engine, "before_cursor_execute", _on_sql)

            assert hit_resp.status_code == 200
            body = hit_resp.json()
            assert body["provenance"]["cache_status"] == "fresh_hit"
            scoring = body["scoring"]
            assert scoring["evaluation_pathway"] == "ai_assisted"
            assert scoring["ai_methodology_version"] == "ai-fallback-v1.0.0"
            assert (
                scoring["category_resolution_explanation"]
                == AI_CATEGORY_RESOLUTION_PUBLIC_EXPLANATION
            )
            assert scoring["category_evidence_citations"] == [
                {"field": "product_name", "quote": "Hazelnut Spread"},
                {"field": "categories_tags", "quote": "en:snacks"},
            ]
            assert 1 <= len(sql_statements) <= 4
            assert sql_statements[0].count("product_source_records.raw_payload") == 1
    finally:
        app.dependency_overrides.clear()
        await upstream_http.aclose()
        async with db_session_factory() as session, session.begin():
            await session.execute(text("SET LOCAL owls.allow_ai_audit_purge = 'on'"))
            await session.execute(
                delete(DataProvenanceLog).where(DataProvenanceLog.gtin14 == "00012345678905")
            )
            await session.execute(delete(Product).where(Product.gtin14 == "00012345678905"))


async def test_fresh_cache_hit_missing_or_null_categories_tags_safe_with_deferred_raw_payload(
    db_session_factory: async_sessionmaker[AsyncSession],
) -> None:
    """Null categories_tags or missing product key inside raw_payload safely returns [] on fresh hit."""
    payload = _food_payload(code="3017620422003")

    async def _handler(_request: httpx.Request) -> httpx.Response:
        return _json_response(payload)

    upstream_http = httpx.AsyncClient(transport=httpx.MockTransport(_handler))
    off_client = OFFClient(
        http_client=upstream_http,
        v36_enabled=False,
        dns_resolver=lambda _h, _p: asyncio.sleep(0, result=[(2, 1, 6, "", ("104.26.0.1", 443))]),
    )
    service = ProductLookupService(
        session_factory=db_session_factory,
        off_client=off_client,
    )
    app.dependency_overrides[get_product_lookup_service] = lambda: service

    try:
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app), base_url="http://test"
        ) as api:
            miss_resp = await api.get("/api/v1/products/3017620422003")
            assert miss_resp.status_code == 200

            # Case 1: categories_tags explicitly set to null inside product
            async with db_session_factory() as session, session.begin():
                await session.execute(
                    update(ProductSourceRecord)
                    .where(ProductSourceRecord.source_product_id == "3017620422003")
                    .values(
                        raw_payload={
                            "code": "3017620422003",
                            "status": "success",
                            "product": {"code": "3017620422003", "categories_tags": None},
                        }
                    )
                )
            hit_null = await api.get("/api/v1/products/3017620422003")
            assert hit_null.status_code == 200
            assert hit_null.json()["provenance"]["cache_status"] == "fresh_hit"
            assert hit_null.json()["identity"]["categories_tags"] == []

            # Case 2: missing product key inside raw_payload
            async with db_session_factory() as session, session.begin():
                await session.execute(
                    update(ProductSourceRecord)
                    .where(ProductSourceRecord.source_product_id == "3017620422003")
                    .values(raw_payload={"code": "3017620422003", "status": "success"})
                )
            hit_missing = await api.get("/api/v1/products/3017620422003")
            assert hit_missing.status_code == 200
            assert hit_missing.json()["provenance"]["cache_status"] == "fresh_hit"
            assert hit_missing.json()["identity"]["categories_tags"] == []
    finally:
        app.dependency_overrides.clear()
        await upstream_http.aclose()
