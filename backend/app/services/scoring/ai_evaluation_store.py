"""Database cache lookup & immutable audit persistence for Phase A AI scoring fallback."""

from __future__ import annotations

import json
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any

from sqlalchemy import desc, select
from sqlalchemy.dialects.postgresql import insert as pg_insert

from app.models.ai_scoring_evaluation import AiScoringEvaluation
from app.models.scoring_result import ScoringResultRecord
from app.services.scoring.ai_client import (
    AICategoryProposal,
    AIFallbackClient,
    parse_ai_proposal_json,
)
from app.services.scoring.ai_fallback import (
    AI_METHODOLOGY_VERSION_V1,
    AI_PROMPT_VERSION_V1,
    AIEvaluationOutcomeStatus,
    AIFallbackEvaluationOutcome,
    AISanitizedProductInput,
    check_pre_ai_eligibility,
    evaluate_with_ai_fallback,
    sanitize_product_input_for_ai,
)
from app.services.scoring.dispatcher import evaluate_v3_score, verify_persisted_scoring_snapshot
from app.services.scoring.registry_v3 import (
    DEFAULT_CATEGORY_REGISTRY_V3,
    CategoryRegistrySnapshotV3,
)

if TYPE_CHECKING:
    import uuid
    from collections.abc import Mapping, Sequence

    from sqlalchemy.ext.asyncio import AsyncSession

    from app.services.normalization_types import NormalizedProduct

CACHEABLE_TERMINAL_AI_STATUSES: frozenset[str] = frozenset(
    {
        "recovered_scored",
        "recovered_withheld",
        "abstained_insufficient",
        "rejected_guardrail",
    }
)

_OUTCOME_TO_DB_STATUS: dict[AIEvaluationOutcomeStatus, str] = {
    "recovered_scored": "recovered_scored",
    "recovered_withheld": "recovered_withheld",
    "abstained_insufficient": "abstained_insufficient",
    "rejected_guardrail": "rejected_guardrail",
    "failed_timeout": "failed_timeout",
    "failed_rate_limited": "failed_rate_limit",
    "failed_provider_error": "failed_error",
    "failed_malformed_response": "failed_error",
    "skipped_disabled": "disabled",
}


@dataclass(frozen=True, slots=True)
class PersistedAIFallbackResult:
    """Result returned after evaluating and storing Phase A AI fallback records."""

    outcome: AIFallbackEvaluationOutcome
    ai_evaluation_id: uuid.UUID | None
    scoring_result_id: uuid.UUID | None
    reused_existing_ai_record: bool


def _proposal_to_jsonb(outcome: AIFallbackEvaluationOutcome) -> dict[str, Any] | None:
    """Serialize structured AI proposal state for reproducible DB caching & audit."""
    if not outcome.ai_attempted and not outcome.used_cache:
        return None
    if outcome.ai_status in (
        "failed_timeout",
        "failed_rate_limited",
        "failed_provider_error",
        "failed_malformed_response",
        "skipped_disabled",
    ):
        return None
    if outcome.ai_status in ("recovered_scored", "recovered_withheld"):
        decision = "propose_category"
    elif outcome.ai_status == "abstained_insufficient":
        decision = "abstain_insufficient_evidence"
    else:
        decision = (
            "propose_category"
            if outcome.citations or outcome.guardrail_rejection_reasons
            else "abstain_insufficient_evidence"
        )
    return {
        "decision": decision,
        "proposed_category_id": (
            outcome.raw_proposed_category_id
            if outcome.raw_proposed_category_id is not None
            else outcome.resolved_category_id
        ),
        "confidence": str(outcome.confidence) if outcome.confidence is not None else "0.000",
        "citations": [{"field": c.field, "quote": c.quote} for c in outcome.citations],
        "reasoning_summary": outcome.reasoning_summary or "",
        "abstain_reason": outcome.error_detail if decision != "propose_category" else None,
    }


def _extract_cached_proposal(row: AiScoringEvaluation) -> AICategoryProposal | None:
    """Reconstruct AICategoryProposal from cached immutable DB audit row."""
    if row.raw_structured_output is None:
        return None
    try:
        return parse_ai_proposal_json(json.dumps(row.raw_structured_output))
    except Exception:
        return None


async def lookup_cached_ai_evaluation(
    session: AsyncSession,
    *,
    source_record_id: uuid.UUID | None,
    input_payload_hash: str,
    ai_methodology_version: str,
    provider: str,
    model_id: str,
) -> AiScoringEvaluation | None:
    """Fetch most recent terminal cached AI evaluation for identical payload & model."""
    if source_record_id is None:
        return None
    stmt = (
        select(AiScoringEvaluation)
        .where(
            AiScoringEvaluation.source_record_id == source_record_id,
            AiScoringEvaluation.input_payload_hash == input_payload_hash,
            AiScoringEvaluation.ai_methodology_version == ai_methodology_version,
            AiScoringEvaluation.provider == provider,
            AiScoringEvaluation.model_id == model_id,
            AiScoringEvaluation.status.in_(tuple(sorted(CACHEABLE_TERMINAL_AI_STATUSES))),
        )
        .order_by(desc(AiScoringEvaluation.created_at))
        .limit(1)
    )
    return await session.scalar(stmt)


async def persist_ai_fallback_outcome(
    session: AsyncSession,
    *,
    product_id: uuid.UUID,
    source_record_id: uuid.UUID | None,
    deterministic_scoring_result_id: uuid.UUID | None,
    sanitized_input: AISanitizedProductInput,
    outcome: AIFallbackEvaluationOutcome,
    cached_row: AiScoringEvaluation | None = None,
    eff_provider: str = "gemini",
    eff_model: str = "gemini-3.5-flash-lite",
    now_expr: Any | None = None,
) -> PersistedAIFallbackResult:
    """Persist immutable AI audit trace and append-only AI-assisted scoring row in an active tx."""
    ai_eval_id: uuid.UUID | None = None
    reused_ai = False
    db_status = _OUTCOME_TO_DB_STATUS.get(outcome.ai_status)
    if (
        cached_row is not None
        and outcome.used_cache
        and db_status is not None
        and cached_row.status == db_status
    ):
        ai_eval_id = cached_row.id
        reused_ai = True
    elif db_status is not None:
        ai_row = AiScoringEvaluation(
            product_id=product_id,
            source_record_id=source_record_id,
            deterministic_scoring_result_id=deterministic_scoring_result_id,
            ai_methodology_version=outcome.ai_methodology_version,
            prompt_version=outcome.prompt_version,
            provider=outcome.provider or eff_provider,
            model_id=outcome.model_id or eff_model,
            input_payload_hash=outcome.input_payload_hash,
            deterministic_withholding_reason=(
                outcome.deterministic_withholding_reason or "unknown"
            ),
            status=db_status,
            recovered_category_id=(
                outcome.resolved_category_id
                if db_status in ("recovered_scored", "recovered_withheld")
                else None
            ),
            rejection_reason=(outcome.error_detail[:128] if outcome.error_detail else None),
            sanitized_input_snapshot=sanitized_input.to_prompt_payload(),
            raw_structured_output=_proposal_to_jsonb(outcome),
            evidence_citations=[{"field": c.field, "quote": c.quote} for c in outcome.citations],
            guardrail_checks={
                "guardrail_passed": outcome.guardrail_passed,
                "rejection_reasons": list(outcome.guardrail_rejection_reasons),
                "confidence": (str(outcome.confidence) if outcome.confidence is not None else None),
                "thoughts_tokens": outcome.telemetry.thoughts_tokens,
            },
            latency_ms=outcome.telemetry.latency_ms,
            input_tokens=outcome.telemetry.input_tokens,
            output_tokens=outcome.telemetry.output_tokens,
            estimated_cost_usd=outcome.telemetry.estimated_cost_usd,
        )
        session.add(ai_row)
        await session.flush()
        ai_eval_id = ai_row.id

    scoring_result_id: uuid.UUID | None = None
    if outcome.evaluation_pathway == "ai_assisted" and ai_eval_id is not None:
        final_eval = outcome.final_evaluation
        res = final_eval.result
        breakdown_dict = (
            {str(k): str(v) for k, v in res.dimension_breakdown.items()}
            if res.dimension_breakdown
            else None
        )
        insert_values: dict[str, Any] = {
            "product_id": product_id,
            "source_record_id": source_record_id,
            "engine_version": res.engine_version,
            "taxonomy_hash": None,
            "tag_source_rule_hash": None,
            "classification_domain": res.classification_domain,
            "category_id": res.category_id,
            "policy_status": res.policy_status,
            "registry_hash": final_eval.registry_hash,
            "classifier_rule_hash": final_eval.classifier_rule_hash,
            "input_hash": res.input_hash,
            "profile": res.profile,
            "engine_family": res.engine_family,
            "scoreability_tier": res.scoreability_tier,
            "basis": res.basis,
            "sugar_basis": res.sugar_basis,
            "scoreable": res.scoreable,
            "is_interval": res.is_interval,
            "score": res.score,
            "score_min": res.score_min,
            "score_max": res.score_max,
            "grade": res.grade,
            "grade_min": res.grade_min,
            "grade_max": res.grade_max,
            "withholding_reason": res.withholding_reason,
            "missing_inputs": list(res.missing_inputs),
            "warnings": list(res.warnings),
            "negative_points": res.negative_points,
            "positive_points_min": res.positive_points_min,
            "positive_points_max": res.positive_points_max,
            "protein_capped": res.protein_capped,
            "direct_coverage_percent": res.direct_coverage_percent,
            "effective_coverage_percent": res.effective_coverage_percent,
            "coverage_tier": res.coverage_tier,
            "available_dimensions_count": res.available_dimensions_count,
            "total_dimensions_count": res.total_dimensions_count,
            "dimension_breakdown": breakdown_dict,
            "score_floor": res.score_floor,
            "score_ceiling": res.score_ceiling,
            "explanation_summary": res.explanation_summary or None,
            "evaluation_pathway": "ai_assisted",
            "ai_evaluation_id": ai_eval_id,
            "ai_methodology_version": outcome.ai_methodology_version,
            "input_snapshot": final_eval.input_snapshot,
        }
        if now_expr is not None:
            insert_values["computed_at"] = now_expr

        inserted = (
            await session.execute(
                pg_insert(ScoringResultRecord)
                .values(**insert_values)
                .on_conflict_do_nothing(constraint="uq_scoring_results_product_engine_hash")
                .returning(ScoringResultRecord.id, ScoringResultRecord.input_snapshot)
            )
        ).first()
        if inserted is not None:
            scoring_result_id = inserted.id
            persisted_snapshot = inserted.input_snapshot
        else:
            existing_row = (
                await session.execute(
                    select(ScoringResultRecord.id, ScoringResultRecord.input_snapshot).where(
                        ScoringResultRecord.product_id == product_id,
                        ScoringResultRecord.engine_version == res.engine_version,
                        ScoringResultRecord.input_hash == res.input_hash,
                    )
                )
            ).first()
            if existing_row is None:
                raise RuntimeError(
                    f"Missing conflicted AI-assisted scoring_results row for product {product_id}."
                )
            scoring_result_id = existing_row.id
            persisted_snapshot = existing_row.input_snapshot

        if not verify_persisted_scoring_snapshot(
            res.engine_version, persisted_snapshot, res.input_hash
        ):
            raise RuntimeError(
                f"Persisted AI scoring_results JSONB snapshot hash mismatch for row {scoring_result_id}."
            )

    return PersistedAIFallbackResult(
        outcome=outcome,
        ai_evaluation_id=ai_eval_id,
        scoring_result_id=scoring_result_id,
        reused_existing_ai_record=reused_ai,
    )


async def evaluate_and_persist_ai_fallback(
    session: AsyncSession,
    *,
    product_id: uuid.UUID,
    source_record_id: uuid.UUID | None,
    normalized_product: NormalizedProduct,
    raw_payload: Mapping[str, Any],
    db_observations: Sequence[Any] | None = None,
    deterministic_scoring_result_id: uuid.UUID | None = None,
    source_host: str | None = None,
    registry: CategoryRegistrySnapshotV3 = DEFAULT_CATEGORY_REGISTRY_V3,
    ai_enabled: bool = False,
    ai_client: AIFallbackClient | None = None,
    provider_override: str | None = None,
    model_id_override: str | None = None,
    prompt_version: str = AI_PROMPT_VERSION_V1,
    ai_methodology_version: str = AI_METHODOLOGY_VERSION_V1,
) -> PersistedAIFallbackResult:
    """Execute cache-aware AI category fallback and append immutable audit/scoring records."""
    det_eval = evaluate_v3_score(
        normalized_product,
        raw_payload=raw_payload,
        db_observations=db_observations,
        source_host=source_host,
        registry=registry,
    )
    sanitized_input = sanitize_product_input_for_ai(
        normalized_product,
        raw_payload=raw_payload,
        registry=registry,
        deterministic_result_hash=det_eval.result.input_hash,
        prompt_version=prompt_version,
        ai_methodology_version=ai_methodology_version,
    )

    eligible, _, _ = check_pre_ai_eligibility(
        deterministic_result=det_eval.result,
        sanitized_input=sanitized_input,
        registry=registry,
    )
    if not eligible:
        outcome = await evaluate_with_ai_fallback(
            normalized_product,
            raw_payload=raw_payload,
            db_observations=db_observations,
            source_host=source_host,
            registry=registry,
            ai_enabled=ai_enabled,
            ai_client=ai_client,
            deterministic_eval=det_eval,
            prompt_version=prompt_version,
            ai_methodology_version=ai_methodology_version,
        )
        return PersistedAIFallbackResult(
            outcome=outcome,
            ai_evaluation_id=None,
            scoring_result_id=None,
            reused_existing_ai_record=False,
        )

    eff_provider = (
        ai_client.provider_name if ai_client is not None else (provider_override or "gemini")
    )
    eff_model = (
        ai_client.model_id
        if ai_client is not None
        else (model_id_override or "gemini-3.5-flash-lite")
    )

    cached_row = await lookup_cached_ai_evaluation(
        session,
        source_record_id=source_record_id,
        input_payload_hash=sanitized_input.input_payload_hash,
        ai_methodology_version=ai_methodology_version,
        provider=eff_provider,
        model_id=eff_model,
    )
    cached_proposal = _extract_cached_proposal(cached_row) if cached_row is not None else None

    outcome = await evaluate_with_ai_fallback(
        normalized_product,
        raw_payload=raw_payload,
        db_observations=db_observations,
        source_host=source_host,
        registry=registry,
        ai_enabled=ai_enabled,
        ai_client=ai_client,
        cached_proposal=cached_proposal,
        cached_provider=cached_row.provider if cached_row is not None else None,
        cached_model_id=cached_row.model_id if cached_row is not None else None,
        deterministic_eval=det_eval,
        prompt_version=prompt_version,
        ai_methodology_version=ai_methodology_version,
    )

    return await persist_ai_fallback_outcome(
        session,
        product_id=product_id,
        source_record_id=source_record_id,
        deterministic_scoring_result_id=deterministic_scoring_result_id,
        sanitized_input=sanitized_input,
        outcome=outcome,
        cached_row=(cached_row if cached_proposal is not None else None),
        eff_provider=eff_provider,
        eff_model=eff_model,
    )
