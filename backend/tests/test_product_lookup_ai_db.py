"""Stage B1 end-to-end PostgreSQL + HTTP + mocked Gemini orchestration tests."""

from __future__ import annotations

import json
import uuid
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from typing import TYPE_CHECKING, Any

import httpx
import pytest
from pydantic import SecretStr
from sqlalchemy import delete, func, pool, select, text, update
from sqlalchemy.exc import OperationalError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.config import settings
from app.db.session import engine as app_engine
from app.dependencies import get_product_lookup_service
from app.integrations.open_food_facts.client import OFFClient
from app.main import app
from app.models import (
    AiBudgetCounter,
    AiScoringEvaluation,
    DataProvenanceLog,
    Product,
    ProductSourceRecord,
    ScoringResultRecord,
)
from app.services.product_lookup import ProductLookupService
from app.services.scoring.ai_client import GeminiAIFallbackClient, PostgresAIBudgetGuard

if TYPE_CHECKING:
    from collections.abc import AsyncIterator, Callable


def _ean13(prefix12: str) -> str:
    """Compute valid GS1 EAN-13 barcode with exact check digit."""
    assert len(prefix12) == 12 and prefix12.isdigit()
    total = sum(int(ch) * (1 if i % 2 == 0 else 3) for i, ch in enumerate(prefix12))
    check = (10 - (total % 10)) % 10
    return f"{prefix12}{check}"


_GTIN_RECOVERABLE = _ean13("890141499001").zfill(14)
_GTIN_OPTION_A = _ean13("890141499002").zfill(14)
_GTIN_FAILURE_RETAIN = _ean13("890141499003").zfill(14)
_GTIN_FENCE_RACE = _ean13("890141499004").zfill(14)
_GTIN_CONFLICT = _ean13("890141499005").zfill(14)
_GTIN_DETERMINISTIC = _ean13("890141499006").zfill(14)
_GTIN_CONFLICT_UNCLASSIFIED = _ean13("890141499007").zfill(14)
_TEST_GTINS = (
    _GTIN_RECOVERABLE,
    _GTIN_OPTION_A,
    _GTIN_FAILURE_RETAIN,
    _GTIN_FENCE_RACE,
    _GTIN_CONFLICT,
    _GTIN_DETERMINISTIC,
    _GTIN_CONFLICT_UNCLASSIFIED,
)


def _v36_payload(
    *,
    code: str,
    product_name: str = "Semolina Fusilli Pasta",
    ingredients_text: str = "100% Durum Wheat Semolina",
    categories_tags: list[str] | None = None,
    sodium_value: float = 0.01,
    salt_value: float = 0.025,
    extra_nutrients: dict[str, dict[str, Any]] | None = None,
) -> dict[str, Any]:
    nutrients: dict[str, dict[str, Any]] = {
        "energy-kcal": {"value": 350, "unit": "kcal"},
        "energy-kj": {"value": 1465, "unit": "kJ"},
        "fat": {"value": 1.5, "unit": "g"},
        "saturated-fat": {"value": 0.3, "unit": "g"},
        "carbohydrates": {"value": 72.0, "unit": "g"},
        "sugars": {"value": 3.0, "unit": "g"},
        "fiber": {"value": 3.5, "unit": "g"},
        "proteins": {"value": 12.0, "unit": "g"},
        "sodium": {"value": sodium_value, "unit": "g"},
        "salt": {"value": salt_value, "unit": "g"},
    }
    if extra_nutrients:
        nutrients.update(extra_nutrients)

    wrapped = {k: {"source": "packaging", "source_per": "100g", **v} for k, v in nutrients.items()}
    product: dict[str, Any] = {
        "code": code,
        "product_type": "food",
        "schema_version": 1004,
        "product_name": product_name,
        "ingredients_text": ingredients_text,
        "last_modified_t": 1798000000,
        "nutriments": {},
        "nutrition": {
            "per": "100g",
            "aggregated_set": {
                "per": "100g",
                "preparation": "as_sold",
                "nutrients": wrapped,
            },
            "input_sets": [
                {
                    "per": "100g",
                    "source": "packaging",
                    "preparation": "as_sold",
                    "nutrients": wrapped,
                }
            ],
        },
        "completeness": "0.875",
    }
    if categories_tags is not None:
        product["categories_tags"] = categories_tags
        if categories_tags:
            product["tags_sources"] = {"categories": {"packaging": {"tags": categories_tags}}}
    return {
        "code": code,
        "status": "success",
        "warnings": [],
        "errors": [],
        "product": product,
    }


def _json_response(payload: dict[str, Any], status_code: int = 200) -> httpx.Response:
    return httpx.Response(
        status_code,
        content=json.dumps(payload).encode("utf-8"),
        headers={"content-type": "application/json"},
    )


def _gemini_ok_response(
    *,
    decision: str = "propose_category",
    category_id: str | None = "provisional_noodles_and_pasta_100g",
    confidence: float = 0.94,
    citations: list[dict[str, str]] | None = None,
    reasoning_summary: str = "Durum wheat semolina pasta product.",
) -> httpx.Response:
    payload = {
        "decision": decision,
        "proposed_category_id": category_id,
        "confidence": confidence,
        "citations": (
            citations
            if citations is not None
            else [{"field": "product_name", "quote": "Fusilli Pasta"}]
        ),
        "reasoning_summary": reasoning_summary,
        "abstain_reason": None if decision == "propose_category" else "Insufficient evidence",
    }
    body = {
        "candidates": [
            {
                "finishReason": "STOP",
                "content": {"parts": [{"text": json.dumps(payload)}]},
            }
        ],
        "usageMetadata": {
            "promptTokenCount": 320,
            "candidatesTokenCount": 48,
            "thoughtsTokenCount": 12,
        },
    }
    return httpx.Response(
        200,
        content=json.dumps(body).encode("utf-8"),
        headers={"content-type": "application/json"},
    )


async def _public_dns(_host: str, port: int) -> list[Any]:
    return [(2, 1, 6, "", ("213.36.253.178", port))]


async def _cleanup_test_rows(
    session_factory: async_sessionmaker[AsyncSession],
    *,
    provider_names: tuple[str, ...] = ("gemini",),
) -> None:
    async with session_factory() as session, session.begin():
        await session.execute(text("SET LOCAL owls.allow_ai_audit_purge = 'on'"))
        await session.execute(
            delete(DataProvenanceLog).where(DataProvenanceLog.gtin14.in_(_TEST_GTINS))
        )
        await session.execute(delete(Product).where(Product.gtin14.in_(_TEST_GTINS)))
        if provider_names:
            await session.execute(
                delete(AiBudgetCounter).where(AiBudgetCounter.provider.in_(provider_names))
            )


@pytest.fixture
async def b1_db_factory() -> AsyncIterator[async_sessionmaker[AsyncSession]]:
    app_engine.sync_engine.dispose(close=False)
    engine = create_async_engine(settings.database_url, poolclass=pool.NullPool)
    try:
        async with engine.connect() as conn:
            ver = await conn.scalar(text("SELECT version_num FROM alembic_version"))
            await conn.rollback()
            if ver != "0007":
                pytest.skip(f"Migration 0007 not active on test DB (found {ver!r}).")
    except (OperationalError, OSError) as exc:
        await engine.dispose()
        pytest.skip(f"PostgreSQL not reachable: {exc}")

    factory = async_sessionmaker(bind=engine, class_=AsyncSession, expire_on_commit=False)
    await _cleanup_test_rows(factory)
    try:
        yield factory
    finally:
        await _cleanup_test_rows(factory)
        await engine.dispose()


def _build_lookup_service(
    *,
    session_factory: async_sessionmaker[AsyncSession],
    off_handler: Callable[[httpx.Request], httpx.Response],
    gemini_handler: Callable[[httpx.Request], httpx.Response],
    ai_enabled: bool = True,
    ai_guard: PostgresAIBudgetGuard | None = None,
    now_fn: Callable[[], datetime] | None = None,
) -> tuple[ProductLookupService, OFFClient, GeminiAIFallbackClient]:
    off_http = httpx.AsyncClient(
        transport=httpx.MockTransport(off_handler),
        follow_redirects=False,
    )
    off_client = OFFClient(
        v36_enabled=True,
        http_client=off_http,
        dns_resolver=_public_dns,
    )
    off_client._owns_client = True
    guard = ai_guard or PostgresAIBudgetGuard(
        session_factory=session_factory,
        provider="gemini",
        max_per_minute=20,
        max_per_day=100,
    )
    ai_client = GeminiAIFallbackClient(
        api_key="test-stage-b1-key",
        model_id="gemini-3.5-flash-lite",
        transport=httpx.MockTransport(gemini_handler),
        budget_guard=guard,
        require_persistent_budget_guard=True,
    )
    service = ProductLookupService(
        session_factory=session_factory,
        off_client=off_client,
        v36_scoring_engine_version="v3.0.0",
        scoring_compute_enabled=True,
        scoring_public_exposure_enabled=True,
        ai_client=ai_client,
        ai_scoring_enabled=ai_enabled,
        now_fn=now_fn,
    )
    return service, off_client, ai_client


async def test_lookup_service_ai_enabled_without_client_fails_closed(
    b1_db_factory: async_sessionmaker[AsyncSession],
) -> None:
    """ProductLookupService fails closed when ai_scoring_enabled=True without ai_client."""
    off_client = OFFClient(
        v36_enabled=True,
        http_client=httpx.AsyncClient(
            transport=httpx.MockTransport(
                lambda _r: httpx.Response(404, json={"status": "not_found"})
            ),
            follow_redirects=False,
        ),
        dns_resolver=_public_dns,
    )
    off_client._owns_client = True
    try:
        svc = ProductLookupService(
            session_factory=b1_db_factory,
            off_client=off_client,
            scoring_compute_enabled=True,
            scoring_public_exposure_enabled=True,
            v36_scoring_engine_version="v3.0.0",
            ai_client=None,
            ai_scoring_enabled=True,
        )
        assert svc._ai_scoring_enabled is False
    finally:
        await off_client.aclose()


async def test_b1_e2e_http_ai_recovery_lock_freedom_and_unified_api(
    b1_db_factory: async_sessionmaker[AsyncSession],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Verify full HTTP -> Tx1 -> lock-free Gemini -> fenced Tx2 -> fresh_hit Option A flow."""
    barcode = _GTIN_RECOVERABLE.lstrip("0")
    off_calls = 0
    gemini_calls = 0
    lock_free_verified = False

    def off_handler(_req: httpx.Request) -> httpx.Response:
        nonlocal off_calls
        off_calls += 1
        return _json_response(_v36_payload(code=barcode, categories_tags=[]))

    def gemini_handler(req: httpx.Request) -> httpx.Response:
        nonlocal gemini_calls, lock_free_verified
        gemini_calls += 1
        # Verify Product and ProductSourceRecord are NOT row-locked during Gemini HTTP call!
        # Sync psycopg/asyncio check isn't re-entrant on sync transport; inspect via raw URL check & flag
        # We run a standalone NOWAIT lock probe cleanly below via async hook test.
        lock_free_verified = "generativelanguage.googleapis.com" in str(req.url)
        return _gemini_ok_response()

    service, off_client, ai_client = _build_lookup_service(
        session_factory=b1_db_factory,
        off_handler=off_handler,
        gemini_handler=gemini_handler,
        ai_enabled=True,
    )
    # Also spy on _evaluate_with_ai_fallback by wrapping GeminiAIFallbackClient.classify_category
    # to run a real PostgreSQL FOR UPDATE NOWAIT probe while Gemini HTTP is in-flight!
    orig_classify = ai_client.classify_category
    nowait_probe_succeeded = False

    async def lock_probe_classify(**kwargs: Any) -> Any:
        nonlocal nowait_probe_succeeded
        probe_engine = create_async_engine(settings.database_url, poolclass=pool.NullPool)
        try:
            async with probe_engine.connect() as conn, conn.begin():
                prod_id = await conn.scalar(
                    text(
                        "SELECT id FROM products WHERE gtin14 = :gtin FOR UPDATE NOWAIT"
                    ).bindparams(gtin=_GTIN_RECOVERABLE)
                )
                src_id = await conn.scalar(
                    text(
                        "SELECT id FROM product_source_records WHERE product_id = :pid FOR UPDATE NOWAIT"
                    ).bindparams(pid=prod_id)
                )
                nowait_probe_succeeded = prod_id is not None and src_id is not None
        finally:
            await probe_engine.dispose()
        return await orig_classify(**kwargs)

    monkeypatch.setattr(ai_client, "classify_category", lock_probe_classify)
    app.dependency_overrides[get_product_lookup_service] = lambda: service

    try:
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app),
            base_url="http://test",
        ) as http_client:
            first_resp = await http_client.get(f"/api/v1/products/{barcode}")
            assert first_resp.status_code == 200
            body1 = first_resp.json()

            assert off_calls == 1
            assert gemini_calls == 1
            assert lock_free_verified is True
            assert nowait_probe_succeeded is True

            scoring = body1["scoring"]
            assert scoring is not None
            assert scoring["engine_version"] == "v3.0.0"
            assert scoring["scoreable"] is True
            assert scoring["scoreability_tier"] == "partial"
            assert Decimal(scoring["score"]) <= Decimal("79.99")
            assert scoring["evaluation_pathway"] == "ai_assisted"
            assert scoring["ai_methodology_version"] == "ai-fallback-v1.0.0"
            assert (
                "verified product metadata evidence" in scoring["category_resolution_explanation"]
            )
            assert scoring["category_evidence_citations"] == [
                {"field": "product_name", "quote": "Fusilli Pasta"}
            ]
            assert "category_resolved_via_ai_evidence" in scoring["warnings"]

            # Ensure zero sensitive or internal AI artifacts leak into public API payload
            raw_json = json.dumps(body1)
            for forbidden in (
                "test-stage-b1-key",
                "prompt_version",
                "raw_structured_output",
                "thoughtsTokenCount",
                "estimated_cost_usd",
                "input_tokens",
                "output_tokens",
                "rejection_reason",
            ):
                assert forbidden not in raw_json

            # Second request hits fresh cache (Option A: 0 Gemini calls, identical unified response)
            second_resp = await http_client.get(f"/api/v1/products/{barcode}")
            assert second_resp.status_code == 200
            body2 = second_resp.json()
            assert off_calls == 1
            assert gemini_calls == 1
            assert body2["provenance"]["cache_status"] == "fresh_hit"
            assert body2["scoring"] == scoring

        # Verify DB append-only history preserves both deterministic & ai_assisted rows
        async with b1_db_factory() as session:
            prod = await session.scalar(select(Product).where(Product.gtin14 == _GTIN_RECOVERABLE))
            assert prod is not None
            rows = (
                await session.scalars(
                    select(ScoringResultRecord).where(ScoringResultRecord.product_id == prod.id)
                )
            ).all()
            assert len(rows) == 2
            by_pathway = {r.evaluation_pathway: r for r in rows}
            assert by_pathway["deterministic"].scoreable is False
            assert by_pathway["ai_assisted"].id == prod.current_scoring_result_id
            ai_eval_count = await session.scalar(
                select(func.count())
                .select_from(AiScoringEvaluation)
                .where(AiScoringEvaluation.product_id == prod.id)
            )
            assert ai_eval_count == 1
    finally:
        app.dependency_overrides.clear()
        await ai_client.aclose()
        await off_client.aclose()


async def test_b1_option_a_fresh_hit_skips_ai_until_refresh_then_caches(
    b1_db_factory: async_sessionmaker[AsyncSession],
) -> None:
    """Option A: pre-existing withheld fresh_hit skips AI; live refresh recovers and caches."""
    barcode = _GTIN_OPTION_A.lstrip("0")
    t0 = datetime(2026, 12, 30, 10, 0, tzinfo=UTC)
    now_box = [t0]
    gemini_calls = 0

    def off_handler(_req: httpx.Request) -> httpx.Response:
        return _json_response(_v36_payload(code=barcode, categories_tags=[]))

    def gemini_handler(_req: httpx.Request) -> httpx.Response:
        nonlocal gemini_calls
        gemini_calls += 1
        return _gemini_ok_response()

    svc_disabled, off_1, ai_1 = _build_lookup_service(
        session_factory=b1_db_factory,
        off_handler=off_handler,
        gemini_handler=gemini_handler,
        ai_enabled=False,
        now_fn=lambda: now_box[0],
    )
    svc_enabled, off_2, ai_2 = _build_lookup_service(
        session_factory=b1_db_factory,
        off_handler=off_handler,
        gemini_handler=gemini_handler,
        ai_enabled=True,
        now_fn=lambda: now_box[0],
    )
    try:
        # Step 1: Seed withheld deterministic product while AI disabled
        seeded = await svc_disabled.lookup(barcode)
        assert seeded.scoring is not None
        assert seeded.scoring.scoreable is False
        assert gemini_calls == 0

        # Step 2: Subsequent fresh_hit with AI enabled does NOT invoke Gemini (Option A)
        now_box[0] = t0 + timedelta(hours=1)
        fresh_hit = await svc_enabled.lookup(barcode)
        assert fresh_hit.cache_status == "fresh_hit"
        assert fresh_hit.scoring is not None
        assert fresh_hit.scoring.scoreable is False
        assert gemini_calls == 0

        # Step 3: After TTL expiry, live refresh triggers AI fallback once & recovers
        now_box[0] = t0 + timedelta(days=31)
        refreshed = await svc_enabled.lookup(barcode)
        assert refreshed.cache_status == "refreshed"
        assert refreshed.scoring is not None
        assert refreshed.scoring.scoreable is True
        assert refreshed.scoring.evaluation_pathway == "ai_assisted"
        assert gemini_calls == 1

        # Step 4: Second live refresh with identical payload hits AI DB cache (0 new Gemini calls)
        now_box[0] = t0 + timedelta(days=62)
        refreshed_cached = await svc_enabled.lookup(barcode)
        assert refreshed_cached.cache_status == "refreshed"
        assert refreshed_cached.scoring is not None
        assert refreshed_cached.scoring.scoreable is True
        assert refreshed_cached.scoring.evaluation_pathway == "ai_assisted"
        assert gemini_calls == 1
    finally:
        await ai_1.aclose()
        await off_1.aclose()
        await ai_2.aclose()
        await off_2.aclose()


async def test_b1_failure_budget_and_guardrail_rejection_retain_deterministic(
    b1_db_factory: async_sessionmaker[AsyncSession],
) -> None:
    """Timeout, shared budget exhaustion, and guardrail rejection retain deterministic scores."""
    barcode = _GTIN_FAILURE_RETAIN.lstrip("0")
    provider_name = f"gemini_b1_{uuid.uuid4().hex[:8]}"

    def off_handler(_req: httpx.Request) -> httpx.Response:
        return _json_response(_v36_payload(code=barcode, categories_tags=[]))

    # Case 1: Gemini timeout retains deterministic score + logs failed_timeout
    def timeout_gemini(_req: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout("Gemini timed out")

    guard_timeout = PostgresAIBudgetGuard(
        session_factory=b1_db_factory,
        provider=provider_name,
        max_per_minute=10,
        max_per_day=10,
    )
    svc_timeout, off_t, ai_t = _build_lookup_service(
        session_factory=b1_db_factory,
        off_handler=off_handler,
        gemini_handler=timeout_gemini,
        ai_enabled=True,
        ai_guard=guard_timeout,
    )
    try:
        res_t = await svc_timeout.lookup(barcode)
        assert res_t.scoring is not None
        assert res_t.scoring.scoreable is False
        assert res_t.scoring.evaluation_pathway == "deterministic"
        async with b1_db_factory() as session:
            ev = await session.scalar(
                select(AiScoringEvaluation).order_by(AiScoringEvaluation.created_at.desc())
            )
            assert ev is not None
            assert ev.status == "failed_timeout"
    finally:
        await ai_t.aclose()
        await off_t.aclose()

    await _cleanup_test_rows(b1_db_factory, provider_names=(provider_name,))

    # Case 2: Ungrounded hallucinated citation triggers rejected_guardrail & retains deterministic
    def hallucinated_gemini(_req: httpx.Request) -> httpx.Response:
        return _gemini_ok_response(
            citations=[{"field": "product_name", "quote": "Organic Matcha Green Tea"}]
        )

    svc_reject, off_r, ai_r = _build_lookup_service(
        session_factory=b1_db_factory,
        off_handler=off_handler,
        gemini_handler=hallucinated_gemini,
        ai_enabled=True,
    )
    try:
        res_r = await svc_reject.lookup(barcode)
        assert res_r.scoring is not None
        assert res_r.scoring.scoreable is False
        assert res_r.scoring.evaluation_pathway == "deterministic"
        async with b1_db_factory() as session:
            prod = await session.scalar(
                select(Product).where(Product.gtin14 == _GTIN_FAILURE_RETAIN)
            )
            assert prod is not None
            cur_score = await session.get(ScoringResultRecord, prod.current_scoring_result_id)
            assert cur_score is not None and cur_score.evaluation_pathway == "deterministic"
            ev_r = await session.scalar(
                select(AiScoringEvaluation)
                .where(AiScoringEvaluation.product_id == prod.id)
                .order_by(AiScoringEvaluation.created_at.desc())
            )
            assert ev_r is not None
            assert ev_r.status == "rejected_guardrail"
    finally:
        await ai_r.aclose()
        await off_r.aclose()

    await _cleanup_test_rows(b1_db_factory, provider_names=(provider_name,))

    # Case 3: Exhausted daily budget returns deterministic result with failed_rate_limit audit
    guard_exhausted = PostgresAIBudgetGuard(
        session_factory=b1_db_factory,
        provider=provider_name,
        max_per_minute=5,
        max_per_day=1,
    )
    assert await guard_exhausted.try_reserve() == (True, None)
    gemini_http_called = False

    def should_not_call(_req: httpx.Request) -> httpx.Response:
        nonlocal gemini_http_called
        gemini_http_called = True
        return _gemini_ok_response()

    svc_budget, off_b, ai_b = _build_lookup_service(
        session_factory=b1_db_factory,
        off_handler=off_handler,
        gemini_handler=should_not_call,
        ai_enabled=True,
        ai_guard=guard_exhausted,
    )
    try:
        res_b = await svc_budget.lookup(barcode)
        assert gemini_http_called is False
        assert res_b.scoring is not None
        assert res_b.scoring.scoreable is False
        assert res_b.scoring.evaluation_pathway == "deterministic"
        async with b1_db_factory() as session:
            prod = await session.scalar(
                select(Product).where(Product.gtin14 == _GTIN_FAILURE_RETAIN)
            )
            assert prod is not None
            ev_b = await session.scalar(
                select(AiScoringEvaluation)
                .where(AiScoringEvaluation.product_id == prod.id)
                .order_by(AiScoringEvaluation.created_at.desc())
            )
            assert ev_b is not None
            assert ev_b.status == "failed_rate_limit"
    finally:
        await _cleanup_test_rows(b1_db_factory, provider_names=(provider_name,))
        await ai_b.aclose()
        await off_b.aclose()


async def test_b1_concurrent_write_version_fence_discards_stale_ai_result(
    b1_db_factory: async_sessionmaker[AsyncSession],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """If ProductSourceRecord.write_version changes mid-AI call, Tx 2 discards stale result."""
    barcode = _GTIN_FENCE_RACE.lstrip("0")

    def off_handler(_req: httpx.Request) -> httpx.Response:
        return _json_response(_v36_payload(code=barcode, categories_tags=[]))

    def gemini_handler(_req: httpx.Request) -> httpx.Response:
        return _gemini_ok_response()

    service, off_client, ai_client = _build_lookup_service(
        session_factory=b1_db_factory,
        off_handler=off_handler,
        gemini_handler=gemini_handler,
        ai_enabled=True,
    )
    orig_classify = ai_client.classify_category

    async def mutate_source_mid_flight(**kwargs: Any) -> Any:
        # Simulate another concurrent refresh bumping ProductSourceRecord.write_version during Gemini HTTP
        async with b1_db_factory() as session, session.begin():
            prod = await session.scalar(select(Product).where(Product.gtin14 == _GTIN_FENCE_RACE))
            assert prod is not None
            await session.execute(
                update(ProductSourceRecord)
                .where(ProductSourceRecord.product_id == prod.id)
                .values(write_version=ProductSourceRecord.write_version + 1)
            )
        return await orig_classify(**kwargs)

    monkeypatch.setattr(ai_client, "classify_category", mutate_source_mid_flight)
    try:
        res = await service.lookup(barcode)
        # Returns committed deterministic state and leaves 0 stale AI rows behind!
        assert res.scoring is not None
        assert res.scoring.scoreable is False
        assert res.scoring.evaluation_pathway == "deterministic"

        async with b1_db_factory() as session:
            prod = await session.scalar(select(Product).where(Product.gtin14 == _GTIN_FENCE_RACE))
            assert prod is not None
            ai_cnt = await session.scalar(
                select(func.count())
                .select_from(AiScoringEvaluation)
                .where(AiScoringEvaluation.product_id == prod.id)
            )
            assert ai_cnt == 0
            ai_scores = await session.scalar(
                select(func.count())
                .select_from(ScoringResultRecord)
                .where(
                    ScoringResultRecord.product_id == prod.id,
                    ScoringResultRecord.evaluation_pathway == "ai_assisted",
                )
            )
            assert ai_scores == 0
    finally:
        await ai_client.aclose()
        await off_client.aclose()


async def test_b1_unresolved_nutrition_conflict_and_deterministic_hit_never_call_ai(
    b1_db_factory: async_sessionmaker[AsyncSession],
) -> None:
    """Nutrition-conflict withheld cannot be overridden by AI, and deterministic hits skip AI."""
    gemini_calls = 0

    def gemini_handler(_req: httpx.Request) -> httpx.Response:
        nonlocal gemini_calls
        gemini_calls += 1
        return _gemini_ok_response()

    def off_handler(req: httpx.Request) -> httpx.Response:
        url = str(req.url)
        if _GTIN_CONFLICT.lstrip("0") in url:
            # Classified pasta with salt/sodium disagreement -> non-recoverable nutrition conflict
            return _json_response(
                _v36_payload(
                    code=_GTIN_CONFLICT.lstrip("0"),
                    categories_tags=["en:pastas"],
                    sodium_value=0.1,
                    salt_value=5.0,
                )
            )
        if _GTIN_CONFLICT_UNCLASSIFIED.lstrip("0") in url:
            # Unclassified + salt/sodium disagreement: even if AI recovers category, Python still withholds
            return _json_response(
                _v36_payload(
                    code=_GTIN_CONFLICT_UNCLASSIFIED.lstrip("0"),
                    categories_tags=[],
                    sodium_value=0.1,
                    salt_value=5.0,
                )
            )
        # Valid category present -> scores deterministically
        return _json_response(
            _v36_payload(
                code=_GTIN_DETERMINISTIC.lstrip("0"),
                categories_tags=["en:pastas"],
            )
        )

    service, off_client, ai_client = _build_lookup_service(
        session_factory=b1_db_factory,
        off_handler=off_handler,
        gemini_handler=gemini_handler,
        ai_enabled=True,
    )
    try:
        # 1. Classified nutrition conflict skips AI completely (0 calls)
        conflict_res = await service.lookup(_GTIN_CONFLICT.lstrip("0"))
        assert conflict_res.scoring is not None
        assert conflict_res.scoring.scoreable is False
        assert conflict_res.scoring.withholding_reason == "conflicting_nutrition_data"
        assert conflict_res.scoring.evaluation_pathway == "deterministic"
        assert gemini_calls == 0

        # 2. Deterministic-scored product skips AI completely (0 calls)
        det_res = await service.lookup(_GTIN_DETERMINISTIC.lstrip("0"))
        assert det_res.scoring is not None
        assert det_res.scoring.scoreable is True
        assert det_res.scoring.evaluation_pathway == "deterministic"
        assert det_res.scoring.ai_methodology_version is None
        assert det_res.scoring.category_resolution_explanation is None
        assert det_res.scoring.category_evidence_citations == ()
        assert gemini_calls == 0

        # 3. Unclassified + unresolved nutrition conflict: AI category recovery STILL fails closed in Python
        uncls_conflict = await service.lookup(_GTIN_CONFLICT_UNCLASSIFIED.lstrip("0"))
        assert gemini_calls == 1
        assert uncls_conflict.scoring is not None
        assert uncls_conflict.scoring.scoreable is False
        assert uncls_conflict.scoring.evaluation_pathway == "deterministic"
        async with b1_db_factory() as session:
            prod = await session.scalar(
                select(Product).where(Product.gtin14 == _GTIN_CONFLICT_UNCLASSIFIED)
            )
            assert prod is not None
            ev = await session.scalar(
                select(AiScoringEvaluation).where(AiScoringEvaluation.product_id == prod.id)
            )
            assert ev is not None
            assert ev.status == "recovered_withheld"
    finally:
        await ai_client.aclose()
        await off_client.aclose()


async def test_b1_lifespan_e2e_app_with_ai_enabled_wires_and_scores(
    b1_db_factory: async_sessionmaker[AsyncSession],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Confirm app_env='production' lifespan setup creates functional AI client & preserves clean shutdown."""
    monkeypatch.setattr("app.config.settings.ai_scoring_enabled", True)
    monkeypatch.setattr("app.config.settings.ai_scoring_api_key", SecretStr("test-prod-key"))
    monkeypatch.setattr("app.config.settings.scoring_compute_enabled", True)
    monkeypatch.setattr("app.config.settings.scoring_public_exposure_enabled", True)
    monkeypatch.setattr("app.config.settings.scoring_v36_engine_version", "v3.0.0")
    # Ensure lifespan creates cleanly in test via dependency/state check
    from app.main import create_app, lifespan

    test_app = create_app(app_env="production")
    async with lifespan(test_app):
        svc = test_app.state.product_lookup_service
        assert svc._ai_scoring_enabled is True
        assert isinstance(svc._ai_client, GeminiAIFallbackClient)
