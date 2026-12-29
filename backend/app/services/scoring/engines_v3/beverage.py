"""Beverage engine family strategy (sodas, juices/coconut water, NNS gate, plain water)."""

from __future__ import annotations

from decimal import Decimal

from app.services.scoring.engines_v3.base import (
    _USABLE_STATUSES,
    ScoringEvaluationContextV3,
    evaluate_canonical_matrix,
    resolve_nns_penalty,
    resolve_scoreability_tier,
)
from app.services.scoring.types import ScoringResultV3
from app.services.scoring.v1 import _is_valid_decimal, _score_tiers


class BeverageEngineStrategy:
    """Evaluates plain drinking waters, 100% juices/coconut waters, and soft drinks (including NNS)."""

    family_id: str = "beverage"

    def evaluate(self, ctx: ScoringEvaluationContextV3) -> ScoringResultV3:
        if ctx.profile_spec.requires_strict_zero_energy_macros:
            return self._evaluate_water(ctx)

        nns_penalty, nns_applied = resolve_nns_penalty(ctx)
        return evaluate_canonical_matrix(
            ctx,
            nns_penalty_pts=nns_penalty,
            nns_applied=nns_applied,
        )

    def _evaluate_water(self, ctx: ScoringEvaluationContextV3) -> ScoringResultV3:
        by_key = ctx.by_key
        breakdown = ctx.breakdown
        profile_spec = ctx.profile_spec
        s_in = ctx.scoring_input

        for zero_key in ("energy_kj", "saturated_fat", "added_sugars", "sugars"):
            row = by_key.get(zero_key)
            if (
                row is not None
                and row.row_present
                and row.data_state == "known"
                and _is_valid_decimal(row.value)
                and row.value > Decimal("0")
            ):
                return ctx.withhold("invalid_or_conflicting_required_nutrient")

        if breakdown.get("sodium") == "rejected_conflicting":
            return ctx.withhold("conflicting_nutrition_data")

        sodium_row = by_key.get("sodium")
        sodium_pts = (
            _score_tiers(sodium_row.value * Decimal("1000"), profile_spec.sodium_mg_tiers)
            if (
                sodium_row is not None
                and sodium_row.row_present
                and sodium_row.data_state == "known"
                and _is_valid_decimal(sodium_row.value)
            )
            else 0
        )
        water_score = profile_spec.scale_spec.compute_score(
            negative_points=sodium_pts, positive_points=0
        )
        cov = Decimal("100.00") if breakdown.get("sodium") in _USABLE_STATUSES else Decimal("0.00")
        sodium_usable = breakdown.get("sodium") in _USABLE_STATUSES
        sodium_direct = breakdown.get("sodium") in ("direct_label", "derived_from_label")
        scoreability_tier = resolve_scoreability_tier(
            scoreable=True,
            source_api_version=s_in.source_api_version,
            direct_count=1 if sodium_direct else 0,
            total_count=1,
            neg_direct_count=1 if sodium_direct else 0,
            expected_neg_count=1,
            uses_proxy=breakdown.get("sodium") == "proxy_substituted"
            or s_in.source_api_version == "v3",
            partial_grade_capped=False,
        )
        cat_entry = ctx.registry.get(ctx.active_cat_id)
        return ScoringResultV3(
            engine_version=s_in.engine_version,
            input_hash=ctx.input_hash,
            classification_domain=s_in.classification.domain,
            category_id=ctx.active_cat_id,
            registry_hash=ctx.registry.registry_hash,
            classifier_rule_hash=s_in.classification.classifier_rule_hash,
            scoreable=True,
            profile=profile_spec.profile_id,
            engine_family=profile_spec.engine_family,
            scoreability_tier=scoreability_tier,
            basis=ctx.active_basis,
            sugar_basis="water_zero_declared",
            is_interval=False,
            score=water_score,
            score_min=None,
            score_max=None,
            grade=profile_spec.scale_spec.map_grade(water_score),
            grade_min=None,
            grade_max=None,
            withholding_reason=None,
            missing_inputs=ctx.missing_inputs,
            warnings=("plain_water_reference_profile",),
            negative_points=sodium_pts,
            positive_points_min=0,
            positive_points_max=0,
            protein_capped=False,
            policy_status=cat_entry.status if cat_entry is not None else None,
            direct_coverage_percent=cov,
            effective_coverage_percent=cov,
            coverage_tier="complete_direct" if sodium_usable else "high_partial",
            available_dimensions_count=1 if sodium_usable else 0,
            total_dimensions_count=1,
            dimension_breakdown={"sodium": breakdown["sodium"]} if "sodium" in breakdown else {},
            score_floor=water_score,
            score_ceiling=water_score,
            explanation_summary="Evaluated under OWL's plain drinking water reference profile.",
        )
