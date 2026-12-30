"""PostgreSQL persistence, cache hit/miss, and append-only pathway tests for Phase A AI fallback."""

from __future__ import annotations

import asyncio
import json
import uuid
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from typing import TYPE_CHECKING, Any

import pytest
from sqlalchemy import delete, func, select, text
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.exc import DBAPIError, IntegrityError, OperationalError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.pool import NullPool

from app.config import settings
from app.integrations.open_food_facts.bounded_json import parse_bounded_json_text
from app.integrations.open_food_facts.mapper import map_off_v36_product_response
from app.models import (
    AiBudgetCounter,
    AiScoringEvaluation,
    Product,
    ProductSourceRecord,
    ScoringResultRecord,
)
from app.services.normalisation import normalize_product
from app.services.scoring.ai_client import (
    AICategoryEvidenceCitation,
    AICategoryProposal,
    AIClientCallResult,
    AIClientUsageTelemetry,
    GeminiAIFallbackClient,
    PostgresAIBudgetGuard,
    estimate_ai_cost_usd,
)
from app.services.scoring.ai_evaluation_store import evaluate_and_persist_ai_fallback
from app.services.scoring.ai_fallback import AI_METHODOLOGY_VERSION_V1, AI_PROMPT_VERSION_V1
from app.services.scoring.dispatcher import evaluate_v3_score, verify_persisted_scoring_snapshot

if TYPE_CHECKING:
    from collections.abc import AsyncIterator, Mapping, Sequence


async def _get_ai_live_session() -> AsyncIterator[AsyncSession]:
    """Yield an isolated rollback-only session when migration 0007 is present, else skip."""
    engine = create_async_engine(settings.database_url, poolclass=NullPool)
    try:
        async with engine.connect() as conn:
            ver = await conn.scalar(text("SELECT version_num FROM alembic_version"))
            await conn.rollback()
            if ver != "0007":
                pytest.skip(f"Migration 0007 not active on test DB (found {ver!r}).")
            trans = await conn.begin()
            session = AsyncSession(bind=conn, expire_on_commit=False)
            try:
                yield session
            finally:
                await session.close()
                await trans.rollback()
    except (OperationalError, OSError) as exc:
        pytest.skip(f"PostgreSQL not reachable for AI scoring DB test: {exc}")
    finally:
        await engine.dispose()


class _CountingMockAIClient:
    def __init__(self, responses: list[AIClientCallResult]) -> None:
        self._responses = list(responses)
        self.calls = 0

    @property
    def provider_name(self) -> str:
        return "gemini"

    @property
    def model_id(self) -> str:
        return "gemini-3.5-flash-lite"

    async def classify_category(
        self,
        *,
        system_prompt: str,
        user_payload: Mapping[str, Any],
        prompt_version: str,
        allowed_category_ids: Sequence[str],
    ) -> AIClientCallResult:
        self.calls += 1
        return self._responses.pop(0)


def _ean13(prefix12: str) -> str:
    """Compute valid GS1 EAN-13 barcode with exact check digit."""
    assert len(prefix12) == 12 and prefix12.isdigit()
    total = sum(int(ch) * (1 if i % 2 == 0 else 3) for i, ch in enumerate(prefix12))
    check = (10 - (total % 10)) % 10
    return f"{prefix12}{check}"


def _v36_inputs(
    *,
    code: str,
    product_name: str,
    ingredients_text: str,
    categories_tags: list[str] | None,
    nutrients: dict[str, dict[str, Any]],
):
    product: dict[str, Any] = {
        "code": code,
        "product_type": "food",
        "schema_version": 1004,
        "product_name": product_name,
        "ingredients_text": ingredients_text,
        "last_modified_t": 1798000000,
        "nutrition": {
            "per": "100g",
            "aggregated_set": {
                "per": "100g",
                "preparation": "as_sold",
                "nutrients": {
                    k: {"source": "packaging", "source_per": "100g", **v}
                    for k, v in nutrients.items()
                },
            },
            "input_sets": [
                {
                    "per": "100g",
                    "source": "packaging",
                    "preparation": "as_sold",
                    "nutrients": {
                        k: {"source": "packaging", "source_per": "100g", **v}
                        for k, v in nutrients.items()
                    },
                }
            ],
        },
    }
    if categories_tags is not None:
        product["categories_tags"] = categories_tags
    payload = {"code": code, "status": "success", "product": product}
    raw_bytes = json.dumps(payload).encode("utf-8")
    fetched = map_off_v36_product_response(
        raw_body=raw_bytes,
        http_status=200,
        expected_gtin14=str(code).zfill(14),
    )
    normalized = normalize_product(fetched)
    parsed = parse_bounded_json_text(
        raw_bytes.decode("utf-8"),
        parse_float="decimal",
        reject_duplicate_keys=True,
        require_object_root=True,
    )
    db_raw_payload = json.loads(raw_bytes.decode("utf-8"))
    return normalized, parsed, db_raw_payload


async def test_live_db_ai_evaluation_append_only_and_cache_hit() -> None:
    """Persist AI audit + ai_assisted scoring row without overwriting deterministic row, then cache-hit."""
    async for session in _get_ai_live_session():
        now = datetime.now(UTC)
        code = _ean13("890999888777")
        normalized, raw_payload, db_raw_payload = _v36_inputs(
            code=code,
            product_name="Durum Wheat Fusilli Pasta",
            ingredients_text="100% Durum Wheat Semolina",
            categories_tags=None,
            nutrients={
                "energy-kj": {"value": 1460, "unit": "kJ"},
                "energy-kcal": {"value": 349, "unit": "kcal"},
                "fat": {"value": 1.8, "unit": "g"},
                "saturated-fat": {"value": 0.4, "unit": "g"},
                "carbohydrates": {"value": 70.0, "unit": "g"},
                "sugars": {"value": 3.0, "unit": "g"},
                "fiber": {"value": 4.0, "unit": "g"},
                "proteins": {"value": 12.0, "unit": "g"},
                "sodium": {"value": 0.01, "unit": "g"},
            },
        )
        product = Product(
            gtin14=code.zfill(14),
            barcode=code,
            barcode_format="EAN_13",
            product_type="food",
        )
        session.add(product)
        await session.flush()

        source_rec = ProductSourceRecord(
            product_id=product.id,
            source_product_id=code.zfill(14),
            source_api_version="v3.6",
            retrieved_at=now,
            normalized_at=now,
            expires_at=now + timedelta(days=30),
            last_refresh_status="success",
            raw_payload=db_raw_payload,
        )
        session.add(source_rec)
        await session.flush()

        # Persist initial deterministic withholding record first
        det_eval = evaluate_v3_score(normalized, raw_payload=raw_payload)
        det_row = (
            await session.execute(
                pg_insert(ScoringResultRecord)
                .values(
                    product_id=product.id,
                    source_record_id=source_rec.id,
                    engine_version=det_eval.result.engine_version,
                    classification_domain=det_eval.result.classification_domain,
                    category_id=det_eval.result.category_id,
                    policy_status=det_eval.result.policy_status,
                    registry_hash=det_eval.registry_hash,
                    classifier_rule_hash=det_eval.classifier_rule_hash,
                    input_hash=det_eval.result.input_hash,
                    scoreable=False,
                    withholding_reason=det_eval.result.withholding_reason,
                    missing_inputs=list(det_eval.result.missing_inputs),
                    warnings=list(det_eval.result.warnings),
                    evaluation_pathway="deterministic",
                    input_snapshot=det_eval.input_snapshot,
                )
                .returning(ScoringResultRecord.id)
            )
        ).scalar_one()

        client = _CountingMockAIClient(
            [
                AIClientCallResult(
                    status="ok",
                    provider="gemini",
                    model_id="gemini-3.5-flash-lite",
                    prompt_version=AI_PROMPT_VERSION_V1,
                    proposal=AICategoryProposal(
                        decision="propose_category",
                        proposed_category_id="provisional_noodles_and_pasta_100g",
                        confidence=Decimal("0.93"),
                        citations=(
                            AICategoryEvidenceCitation(field="product_name", quote="Fusilli Pasta"),
                        ),
                        reasoning_summary="Pasta product evidenced by name and semolina.",
                    ),
                    telemetry=AIClientUsageTelemetry(
                        input_tokens=500,
                        output_tokens=50,
                        estimated_cost_usd=estimate_ai_cost_usd(
                            model_id="gemini-3.5-flash-lite",
                            input_tokens=500,
                            output_tokens=50,
                        ),
                        latency_ms=110,
                    ),
                )
            ]
        )

        first = await evaluate_and_persist_ai_fallback(
            session,
            product_id=product.id,
            source_record_id=source_rec.id,
            normalized_product=normalized,
            raw_payload=raw_payload,
            deterministic_scoring_result_id=det_row,
            ai_enabled=True,
            ai_client=client,
        )
        assert client.calls == 1
        assert first.outcome.ai_status == "recovered_scored"
        assert first.outcome.evaluation_pathway == "ai_assisted"
        assert first.reused_existing_ai_record is False
        assert first.ai_evaluation_id is not None
        assert first.scoring_result_id is not None
        assert first.scoring_result_id != det_row

        # Second call with identical inputs hits DB cache (0 additional AI calls)
        second = await evaluate_and_persist_ai_fallback(
            session,
            product_id=product.id,
            source_record_id=source_rec.id,
            normalized_product=normalized,
            raw_payload=raw_payload,
            deterministic_scoring_result_id=det_row,
            ai_enabled=True,
            ai_client=client,
        )
        assert client.calls == 1
        assert second.reused_existing_ai_record is True
        assert second.outcome.used_cache is True
        assert second.ai_evaluation_id == first.ai_evaluation_id
        assert second.scoring_result_id == first.scoring_result_id

        # Both deterministic and AI-assisted scoring rows coexist append-only
        rows = (
            await session.scalars(
                select(ScoringResultRecord).where(ScoringResultRecord.product_id == product.id)
            )
        ).all()
        assert len(rows) == 2
        by_pathway = {r.evaluation_pathway: r for r in rows}
        assert by_pathway["deterministic"].id == det_row
        assert by_pathway["deterministic"].scoreable is False
        assert by_pathway["ai_assisted"].ai_evaluation_id == first.ai_evaluation_id
        assert by_pathway["ai_assisted"].ai_methodology_version == AI_METHODOLOGY_VERSION_V1
        assert by_pathway["ai_assisted"].scoreable is True
        assert by_pathway["ai_assisted"].score <= Decimal("79.99")
        assert verify_persisted_scoring_snapshot(
            "v3.0.0",
            by_pathway["ai_assisted"].input_snapshot,
            by_pathway["ai_assisted"].input_hash,
        )

        ai_count = await session.scalar(
            select(func.count())
            .select_from(AiScoringEvaluation)
            .where(AiScoringEvaluation.product_id == product.id)
        )
        assert ai_count == 1


async def test_live_db_transient_ai_failure_not_cached_and_check_constraints_enforced() -> None:
    """Timeouts persist audit trace without poisoning cache; DB rejects inconsistent pathway rows."""
    async for session in _get_ai_live_session():
        now = datetime.now(UTC)
        code = _ean13("890999888778")
        normalized, raw_payload, db_raw_payload = _v36_inputs(
            code=code,
            product_name="Roasted Cashews",
            ingredients_text="Cashew nuts, salt",
            categories_tags=[],
            nutrients={
                "energy-kj": {"value": 2400, "unit": "kJ"},
                "energy-kcal": {"value": 574, "unit": "kcal"},
                "fat": {"value": 46.0, "unit": "g"},
                "saturated-fat": {"value": 9.0, "unit": "g"},
                "carbohydrates": {"value": 22.0, "unit": "g"},
                "sugars": {"value": 5.0, "unit": "g"},
                "proteins": {"value": 18.0, "unit": "g"},
                "sodium": {"value": 0.3, "unit": "g"},
            },
        )
        product = Product(
            gtin14=code.zfill(14),
            barcode=code,
            barcode_format="EAN_13",
            product_type="food",
        )
        session.add(product)
        await session.flush()

        source_rec = ProductSourceRecord(
            product_id=product.id,
            source_product_id=code.zfill(14),
            source_api_version="v3.6",
            retrieved_at=now,
            normalized_at=now,
            expires_at=now + timedelta(days=30),
            last_refresh_status="success",
            raw_payload=db_raw_payload,
        )
        session.add(source_rec)
        await session.flush()

        client = _CountingMockAIClient(
            [
                AIClientCallResult(
                    status="timeout",
                    provider="gemini",
                    model_id="gemini-3.5-flash-lite",
                    prompt_version=AI_PROMPT_VERSION_V1,
                    proposal=None,
                    telemetry=AIClientUsageTelemetry(None, None, None, 3505),
                    error_detail="gemini_request_timeout",
                ),
                AIClientCallResult(
                    status="ok",
                    provider="gemini",
                    model_id="gemini-3.5-flash-lite",
                    prompt_version=AI_PROMPT_VERSION_V1,
                    proposal=AICategoryProposal(
                        decision="propose_category",
                        proposed_category_id="provisional_nuts_seeds_and_butters_100g",
                        confidence=Decimal("0.91"),
                        citations=(
                            AICategoryEvidenceCitation(
                                field="product_name", quote="Roasted Cashews"
                            ),
                        ),
                        reasoning_summary="Roasted cashew nuts.",
                    ),
                    telemetry=AIClientUsageTelemetry(320, 48, Decimal("0.000216"), 95),
                ),
            ]
        )

        failed = await evaluate_and_persist_ai_fallback(
            session,
            product_id=product.id,
            source_record_id=source_rec.id,
            normalized_product=normalized,
            raw_payload=raw_payload,
            ai_enabled=True,
            ai_client=client,
        )
        assert failed.outcome.ai_status == "failed_timeout"
        assert failed.scoring_result_id is None

        # Retry succeeds (timeout row was NOT treated as cache hit)
        retried = await evaluate_and_persist_ai_fallback(
            session,
            product_id=product.id,
            source_record_id=source_rec.id,
            normalized_product=normalized,
            raw_payload=raw_payload,
            ai_enabled=True,
            ai_client=client,
        )
        assert client.calls == 2
        assert retried.outcome.ai_status == "recovered_scored"
        assert retried.scoring_result_id is not None

        # Constraint check: deterministic row cannot attach ai_evaluation_id
        with pytest.raises(IntegrityError):
            async with session.begin_nested():
                session.add(
                    ScoringResultRecord(
                        product_id=product.id,
                        source_record_id=source_rec.id,
                        engine_version="v3.0.0",
                        classification_domain="human_edible",
                        registry_hash="a" * 64,
                        classifier_rule_hash="b" * 64,
                        input_hash="f" * 64,
                        scoreable=False,
                        withholding_reason="missing_categories_tags",
                        evaluation_pathway="deterministic",
                        ai_evaluation_id=retried.ai_evaluation_id,
                        ai_methodology_version=None,
                        input_snapshot={},
                    )
                )
                await session.flush()


async def test_live_db_aloo_bhujia_persists_recovered_withheld_without_ai_score_row() -> None:
    """Aloo Bhujia category recovery persists recovered_withheld audit row and zero ai_assisted scores."""
    async for session in _get_ai_live_session():
        now = datetime.now(UTC)
        code = "8901414000056"
        normalized, raw_payload, db_raw_payload = _v36_inputs(
            code=code,
            product_name="Aloo Bhujia",
            ingredients_text="Edible Vegetable Oil, Tepary Beans Flour, Potatoes, Gram Pulse Flour",
            categories_tags=[],
            nutrients={
                "energy-kcal": {"value": 130, "unit": "kcal"},
                "fat": {"value": 47.1, "unit": "g"},
                "saturated-fat": {"value": 12.0, "unit": "g"},
                "carbohydrates": {"value": 41.4, "unit": "g"},
                "sugars": {"value": 0, "unit": "g"},
                "proteins": {"value": 8.7, "unit": "g"},
                "sodium": {"value": 0.8, "unit": "g"},
                "salt": {"value": 2.0, "unit": "g"},
            },
        )
        product = Product(
            gtin14=code.zfill(14),
            barcode=code,
            barcode_format="EAN_13",
            product_type="food",
        )
        session.add(product)
        await session.flush()

        source_rec = ProductSourceRecord(
            product_id=product.id,
            source_product_id=code.zfill(14),
            source_api_version="v3.6",
            retrieved_at=now,
            normalized_at=now,
            expires_at=now + timedelta(days=30),
            last_refresh_status="success",
            raw_payload=db_raw_payload,
        )
        session.add(source_rec)
        await session.flush()

        client = _CountingMockAIClient(
            [
                AIClientCallResult(
                    status="ok",
                    provider="gemini",
                    model_id="gemini-3.5-flash-lite",
                    prompt_version=AI_PROMPT_VERSION_V1,
                    proposal=AICategoryProposal(
                        decision="propose_category",
                        proposed_category_id="provisional_savory_snacks_100g",
                        confidence=Decimal("0.92"),
                        citations=(
                            AICategoryEvidenceCitation(field="product_name", quote="Aloo Bhujia"),
                        ),
                        reasoning_summary="Indian savoury snack.",
                    ),
                    telemetry=AIClientUsageTelemetry(400, 45, Decimal("0.000233"), 80),
                )
            ]
        )

        result = await evaluate_and_persist_ai_fallback(
            session,
            product_id=product.id,
            source_record_id=source_rec.id,
            normalized_product=normalized,
            raw_payload=raw_payload,
            ai_enabled=True,
            ai_client=client,
        )
        assert result.outcome.ai_status == "recovered_withheld"
        assert result.ai_evaluation_id is not None
        assert result.scoring_result_id is None

        ai_row = await session.get(AiScoringEvaluation, result.ai_evaluation_id)
        assert ai_row is not None
        assert ai_row.status == "recovered_withheld"
        assert ai_row.recovered_category_id == "provisional_savory_snacks_100g"
        assert ai_row.rejection_reason == "conflicting_nutrition_data"

        score_cnt = await session.scalar(
            select(func.count())
            .select_from(ScoringResultRecord)
            .where(ScoringResultRecord.product_id == product.id)
        )
        assert score_cnt == 0


async def test_live_db_audit_immutability_triggers_restrict_fk_and_cache_invalidation() -> None:
    """Verify PG update-immutability triggers, ON DELETE RESTRICT FK, and evidence cache invalidation."""
    async for session in _get_ai_live_session():
        now = datetime.now(UTC)
        code = _ean13("890999888779")
        norm_v1, raw_v1, db_raw_v1 = _v36_inputs(
            code=code,
            product_name="Semolina Spaghetti Pasta",
            ingredients_text="100% Durum Wheat Semolina",
            categories_tags=[],
            nutrients={
                "energy-kj": {"value": 1460, "unit": "kJ"},
                "saturated-fat": {"value": 0.4, "unit": "g"},
                "sugars": {"value": 3.0, "unit": "g"},
                "sodium": {"value": 0.01, "unit": "g"},
                "fiber": {"value": 4.0, "unit": "g"},
                "proteins": {"value": 12.0, "unit": "g"},
            },
        )
        product = Product(
            gtin14=code.zfill(14),
            barcode=code,
            barcode_format="EAN_13",
            product_type="food",
        )
        session.add(product)
        await session.flush()

        source_rec = ProductSourceRecord(
            product_id=product.id,
            source_product_id=code.zfill(14),
            source_api_version="v3.6",
            retrieved_at=now,
            normalized_at=now,
            expires_at=now + timedelta(days=30),
            last_refresh_status="success",
            raw_payload=db_raw_v1,
        )
        session.add(source_rec)
        await session.flush()

        client = _CountingMockAIClient(
            [
                AIClientCallResult(
                    status="ok",
                    provider="gemini",
                    model_id="gemini-3.5-flash-lite",
                    prompt_version=AI_PROMPT_VERSION_V1,
                    proposal=AICategoryProposal(
                        decision="propose_category",
                        proposed_category_id="provisional_noodles_and_pasta_100g",
                        confidence=Decimal("0.93"),
                        citations=(
                            AICategoryEvidenceCitation(
                                field="product_name", quote="Spaghetti Pasta"
                            ),
                        ),
                        reasoning_summary="Spaghetti pasta.",
                    ),
                    telemetry=AIClientUsageTelemetry(450, 120, Decimal("0.000435"), 90, 40),
                )
                for _ in range(3)
            ]
        )

        res1 = await evaluate_and_persist_ai_fallback(
            session,
            product_id=product.id,
            source_record_id=source_rec.id,
            normalized_product=norm_v1,
            raw_payload=raw_v1,
            ai_enabled=True,
            ai_client=client,
        )
        assert res1.ai_evaluation_id is not None and res1.scoring_result_id is not None
        assert client.calls == 1

        # Mutate nutrition value on same source_record_id -> cache invalidates cleanly (call #2)
        norm_v2, raw_v2, _ = _v36_inputs(
            code=code,
            product_name="Semolina Spaghetti Pasta",
            ingredients_text="100% Durum Wheat Semolina",
            categories_tags=[],
            nutrients={
                "energy-kj": {"value": 1460, "unit": "kJ"},
                "saturated-fat": {"value": 0.4, "unit": "g"},
                "sugars": {"value": 3.0, "unit": "g"},
                "sodium": {"value": 0.85, "unit": "g"},
                "fiber": {"value": 4.0, "unit": "g"},
                "proteins": {"value": 12.0, "unit": "g"},
            },
        )
        res2 = await evaluate_and_persist_ai_fallback(
            session,
            product_id=product.id,
            source_record_id=source_rec.id,
            normalized_product=norm_v2,
            raw_payload=raw_v2,
            ai_enabled=True,
            ai_client=client,
        )
        assert client.calls == 2
        assert res2.outcome.used_cache is False
        assert res2.ai_evaluation_id != res1.ai_evaluation_id

        # Bump methodology version -> cache invalidates cleanly (call #3)
        res3 = await evaluate_and_persist_ai_fallback(
            session,
            product_id=product.id,
            source_record_id=source_rec.id,
            normalized_product=norm_v2,
            raw_payload=raw_v2,
            ai_enabled=True,
            ai_client=client,
            ai_methodology_version="ai-fallback-v1.0.1",
        )
        assert client.calls == 3
        assert res3.outcome.used_cache is False

        # Trigger immutability check: UPDATE on ai_scoring_evaluations must fail
        with pytest.raises(DBAPIError, match="forbids UPDATE"):
            async with session.begin_nested():
                await session.execute(
                    text("UPDATE ai_scoring_evaluations SET status = 'disabled' WHERE id = :aid"),
                    {"aid": res1.ai_evaluation_id},
                )

        # Trigger immutability check: UPDATE on ai_assisted scoring_results must fail
        with pytest.raises(DBAPIError, match="forbids UPDATE"):
            async with session.begin_nested():
                await session.execute(
                    text("UPDATE scoring_results SET score = 99.00 WHERE id = :sid"),
                    {"sid": res1.scoring_result_id},
                )

        # Trigger immutability check: DELETE on ai_scoring_evaluations (even unreferenced) must fail
        with pytest.raises(DBAPIError, match="forbids DELETE"):
            async with session.begin_nested():
                await session.execute(
                    text("DELETE FROM ai_scoring_evaluations WHERE id = :aid"),
                    {"aid": res2.ai_evaluation_id},
                )

        # Trigger immutability check: DELETE on ai_assisted scoring_results must fail
        with pytest.raises(DBAPIError, match="forbids DELETE"):
            async with session.begin_nested():
                await session.execute(
                    text("DELETE FROM scoring_results WHERE id = :sid"),
                    {"sid": res1.scoring_result_id},
                )

        # Even with transaction-scoped purge opt-in, FK ON DELETE RESTRICT still blocks deleting referenced AI audit row
        with pytest.raises(IntegrityError):
            async with session.begin_nested():
                await session.execute(text("SET LOCAL owls.allow_ai_audit_purge = 'on'"))
                await session.execute(
                    text("DELETE FROM ai_scoring_evaluations WHERE id = :aid"),
                    {"aid": res1.ai_evaluation_id},
                )

        # Deterministic scoring_results row preserves normal deletion without purge opt-in
        det_sid = (
            await session.execute(
                pg_insert(ScoringResultRecord)
                .values(
                    product_id=product.id,
                    source_record_id=source_rec.id,
                    engine_version="v3.0.0",
                    classification_domain="human_edible",
                    registry_hash="a" * 64,
                    classifier_rule_hash="b" * 64,
                    input_hash="9" * 64,
                    scoreable=False,
                    withholding_reason="missing_categories_tags",
                    evaluation_pathway="deterministic",
                    input_snapshot={},
                )
                .returning(ScoringResultRecord.id)
            )
        ).scalar_one()
        await session.execute(
            text("DELETE FROM scoring_results WHERE id = :sid"),
            {"sid": det_sid},
        )

        # Product deletion fails closed without purge opt-in when AI records exist...
        with pytest.raises(DBAPIError, match="Cannot delete product"):
            async with session.begin_nested():
                await session.execute(
                    text("DELETE FROM products WHERE id = :pid"),
                    {"pid": product.id},
                )

        # ...and succeeds cleanly with transaction-scoped purge opt-in even when
        # products.current_scoring_result_id points directly to the ai_assisted row
        await session.execute(
            text("UPDATE products SET current_scoring_result_id = :sid WHERE id = :pid"),
            {"sid": res1.scoring_result_id, "pid": product.id},
        )
        async with session.begin_nested():
            await session.execute(text("SET LOCAL owls.allow_ai_audit_purge = 'on'"))
            await session.execute(
                text("DELETE FROM products WHERE id = :pid"),
                {"pid": product.id},
            )
        assert (
            await session.scalar(
                select(func.count()).select_from(Product).where(Product.id == product.id)
            )
            == 0
        )
        assert (
            await session.scalar(
                select(func.count())
                .select_from(AiScoringEvaluation)
                .where(AiScoringEvaluation.product_id == product.id)
            )
            == 0
        )
        assert (
            await session.scalar(
                select(func.count())
                .select_from(ScoringResultRecord)
                .where(ScoringResultRecord.product_id == product.id)
            )
            == 0
        )


async def test_live_db_product_deletion_matrix_and_immutability_guarantees() -> None:
    """Verify PG-safe product deletion matrix alongside intact AI audit immutability guards."""
    # 1. Product with no AI records (and deterministic current_scoring_result_id set) deletes without opt-in
    async for session in _get_ai_live_session():
        det_code = _ean13("890999888781")
        det_prod = Product(
            gtin14=det_code.zfill(14),
            barcode=det_code,
            barcode_format="EAN_13",
            product_type="food",
        )
        session.add(det_prod)
        await session.flush()
        det_sid = (
            await session.execute(
                pg_insert(ScoringResultRecord)
                .values(
                    product_id=det_prod.id,
                    engine_version="v3.0.0",
                    classification_domain="human_edible",
                    registry_hash="a" * 64,
                    classifier_rule_hash="b" * 64,
                    input_hash="8" * 64,
                    scoreable=False,
                    withholding_reason="missing_categories_tags",
                    evaluation_pathway="deterministic",
                    input_snapshot={},
                )
                .returning(ScoringResultRecord.id)
            )
        ).scalar_one()
        await session.execute(
            text("UPDATE products SET current_scoring_result_id = :sid WHERE id = :pid"),
            {"sid": det_sid, "pid": det_prod.id},
        )
        await session.execute(
            text("DELETE FROM products WHERE id = :pid"),
            {"pid": det_prod.id},
        )
        assert (
            await session.scalar(
                select(func.count()).select_from(Product).where(Product.id == det_prod.id)
            )
            == 0
        )

    # 2. Product with AI audit records (current_scoring_result_id=NULL) rejects without opt-in,
    #    still forbids UPDATE even under opt-in, and deletes cleanly with opt-in.
    async for session in _get_ai_live_session():
        audit_code = _ean13("890999888782")
        audit_prod = Product(
            gtin14=audit_code.zfill(14),
            barcode=audit_code,
            barcode_format="EAN_13",
            product_type="food",
        )
        session.add(audit_prod)
        await session.flush()
        audit_ev = AiScoringEvaluation(
            product_id=audit_prod.id,
            ai_methodology_version=AI_METHODOLOGY_VERSION_V1,
            prompt_version=AI_PROMPT_VERSION_V1,
            provider="gemini",
            model_id="gemini-3.5-flash-lite",
            input_payload_hash="7" * 64,
            deterministic_withholding_reason="missing_categories_tags",
            status="abstained_insufficient",
            sanitized_input_snapshot={},
            evidence_citations=[],
            guardrail_checks={"guardrail_passed": True},
        )
        session.add(audit_ev)
        await session.flush()

        with pytest.raises(DBAPIError, match="Cannot delete product"):
            async with session.begin_nested():
                await session.execute(
                    text("DELETE FROM products WHERE id = :pid"),
                    {"pid": audit_prod.id},
                )

        # Even with purge opt-in active, UPDATE on ai_scoring_evaluations MUST remain forbidden
        with pytest.raises(DBAPIError, match="forbids UPDATE"):
            async with session.begin_nested():
                await session.execute(text("SET LOCAL owls.allow_ai_audit_purge = 'on'"))
                await session.execute(
                    text("UPDATE ai_scoring_evaluations SET status = 'disabled' WHERE id = :aid"),
                    {"aid": audit_ev.id},
                )

        async with session.begin_nested():
            await session.execute(text("SET LOCAL owls.allow_ai_audit_purge = 'on'"))
            await session.execute(
                text("DELETE FROM products WHERE id = :pid"),
                {"pid": audit_prod.id},
            )
        assert (
            await session.scalar(
                select(func.count()).select_from(Product).where(Product.id == audit_prod.id)
            )
            == 0
        )

    # 3. Product whose current_scoring_result_id points to an ai_assisted row:
    #    rejects without opt-in, forbids UPDATE/orphan delete even with opt-in, deletes cleanly with opt-in.
    async for session in _get_ai_live_session():
        ai_code = _ean13("890999888783")
        ai_prod = Product(
            gtin14=ai_code.zfill(14),
            barcode=ai_code,
            barcode_format="EAN_13",
            product_type="food",
        )
        session.add(ai_prod)
        await session.flush()
        ai_ev = AiScoringEvaluation(
            product_id=ai_prod.id,
            ai_methodology_version=AI_METHODOLOGY_VERSION_V1,
            prompt_version=AI_PROMPT_VERSION_V1,
            provider="gemini",
            model_id="gemini-3.5-flash-lite",
            input_payload_hash="6" * 64,
            deterministic_withholding_reason="missing_categories_tags",
            status="recovered_scored",
            recovered_category_id="provisional_noodles_and_pasta_100g",
            sanitized_input_snapshot={},
            evidence_citations=[{"field": "product_name", "quote": "Pasta"}],
            guardrail_checks={"guardrail_passed": True},
        )
        session.add(ai_ev)
        await session.flush()
        ai_sid = (
            await session.execute(
                pg_insert(ScoringResultRecord)
                .values(
                    product_id=ai_prod.id,
                    engine_version="v3.0.0",
                    classification_domain="human_edible",
                    category_id="provisional_noodles_and_pasta_100g",
                    policy_status="provisional_launch",
                    registry_hash="a" * 64,
                    classifier_rule_hash="b" * 64,
                    input_hash="5" * 64,
                    profile="general_solid_foods_100g",
                    engine_family="solid_core",
                    scoreability_tier="partial",
                    basis="100g",
                    sugar_basis="total_sugars_fallback",
                    scoreable=True,
                    is_interval=False,
                    score=Decimal("78.00"),
                    grade="B",
                    evaluation_pathway="ai_assisted",
                    ai_evaluation_id=ai_ev.id,
                    ai_methodology_version=AI_METHODOLOGY_VERSION_V1,
                    input_snapshot={},
                )
                .returning(ScoringResultRecord.id)
            )
        ).scalar_one()
        await session.execute(
            text("UPDATE products SET current_scoring_result_id = :sid WHERE id = :pid"),
            {"sid": ai_sid, "pid": ai_prod.id},
        )

        with pytest.raises(DBAPIError, match="Cannot delete product"):
            async with session.begin_nested():
                await session.execute(
                    text("DELETE FROM products WHERE id = :pid"),
                    {"pid": ai_prod.id},
                )

        # Even with opt-in, UPDATE on ai_assisted scoring_results remains forbidden
        with pytest.raises(DBAPIError, match="forbids UPDATE"):
            async with session.begin_nested():
                await session.execute(text("SET LOCAL owls.allow_ai_audit_purge = 'on'"))
                await session.execute(
                    text("UPDATE scoring_results SET score = 95.00 WHERE id = :sid"),
                    {"sid": ai_sid},
                )

        # Deleting product clears ai_assisted scoring_results & ai_scoring_evaluations with ZERO
        # TriggeredDataChangeViolationError
        async with session.begin_nested():
            await session.execute(text("SET LOCAL owls.allow_ai_audit_purge = 'on'"))
            await session.execute(
                text("DELETE FROM products WHERE id = :pid"),
                {"pid": ai_prod.id},
            )
        assert (
            await session.scalar(
                select(func.count()).select_from(Product).where(Product.id == ai_prod.id)
            )
            == 0
        )
        assert (
            await session.scalar(
                select(func.count())
                .select_from(AiScoringEvaluation)
                .where(AiScoringEvaluation.product_id == ai_prod.id)
            )
            == 0
        )
        assert (
            await session.scalar(
                select(func.count())
                .select_from(ScoringResultRecord)
                .where(ScoringResultRecord.product_id == ai_prod.id)
            )
            == 0
        )


async def test_live_db_postgres_budget_guard_concurrency_and_restart_persistence() -> None:
    """Verify atomic PostgreSQL RPM concurrency & UTC daily cap persistence across restarts."""
    engine = create_async_engine(settings.database_url, poolclass=NullPool)
    test_provider = f"test_gemini_{uuid.uuid4().hex[:8]}"
    try:
        async with engine.connect() as conn:
            ver = await conn.scalar(text("SELECT version_num FROM alembic_version"))
            await conn.rollback()
            if ver != "0007":
                pytest.skip(f"Migration 0007 not active on test DB (found {ver!r}).")

        session_factory = async_sessionmaker(engine, expire_on_commit=False)
        guard_worker_a = PostgresAIBudgetGuard(
            session_factory=session_factory,
            provider=test_provider,
            max_per_minute=3,
            max_per_day=5,
        )

        # Launch 6 concurrent independent-session reservations; exactly 3 must succeed under RPM=3
        results = await asyncio.gather(*(guard_worker_a.try_reserve() for _ in range(6)))
        allowed_cnt = sum(1 for ok, _ in results if ok)
        denied_reasons = [reason for ok, reason in results if not ok]
        assert allowed_cnt == 3
        assert len(denied_reasons) == 3
        assert all(r == "shared_rpm_budget_exceeded" for r in denied_reasons)

        # Simulate process restart with new guard instance & higher RPM (daily cap=5, 3 already used)
        guard_restarted_worker_b = PostgresAIBudgetGuard(
            session_factory=session_factory,
            provider=test_provider,
            max_per_minute=10,
            max_per_day=5,
        )
        ok_4 = await guard_restarted_worker_b.try_reserve()
        ok_5 = await guard_restarted_worker_b.try_reserve()
        deny_6 = await guard_restarted_worker_b.try_reserve()
        assert ok_4 == (True, None)
        assert ok_5 == (True, None)
        assert deny_6 == (False, "shared_daily_budget_exceeded")

        # Database unavailability in PostgresAIBudgetGuard fails closed cleanly via GeminiAIFallbackClient
        import httpx

        dead_engine = create_async_engine(
            "postgresql+asyncpg://owl:owl@127.0.0.1:1/nonexistent_db",
            poolclass=NullPool,
        )
        try:
            dead_factory = async_sessionmaker(dead_engine, expire_on_commit=False)
            dead_client = GeminiAIFallbackClient(
                api_key="test-key",
                session_factory=dead_factory,
                require_persistent_budget_guard=True,
                transport=httpx.MockTransport(lambda req: httpx.Response(200, json={})),
            )
            fail_out = await dead_client.classify_category(
                system_prompt="System",
                user_payload={"product_name": "Item"},
                prompt_version=AI_PROMPT_VERSION_V1,
                allowed_category_ids=["provisional_noodles_and_pasta_100g"],
            )
            assert fail_out.status == "provider_error"
            assert fail_out.error_detail is not None
            assert fail_out.error_detail.startswith("budget_store_unavailable:")
            await dead_client.aclose()
        finally:
            await dead_engine.dispose()
    finally:
        async with engine.begin() as conn:
            await conn.execute(
                delete(AiBudgetCounter).where(AiBudgetCounter.provider == test_provider)
            )
        await engine.dispose()
