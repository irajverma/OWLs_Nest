"""Beverage engine family strategy (sodas, juices/coconut water, NNS gate, plain water)."""

from __future__ import annotations

from decimal import ROUND_HALF_UP, Decimal

from app.services.scoring.engines_v3.base import (
    _USABLE_STATUSES,
    DIM_TO_DISPLAY_NAME,
    ScoringEvaluationContextV3,
    build_score_explanation,
    compute_decimal_score,
    resolve_coverage_tier,
    resolve_scoreability_tier,
)
from app.services.scoring.types import SCORED_DIMENSION_KEYS_V3, ScoringResultV3
from app.services.scoring.v1 import _is_valid_decimal, _score_tiers


class BeverageEngineStrategy:
    """Evaluates plain drinking waters, 100% juices/coconut waters, and soft drinks per 100ml."""

    family_id: str = "beverage"

    def evaluate(self, ctx: ScoringEvaluationContextV3) -> ScoringResultV3:
        if ctx.profile_spec.requires_strict_zero_energy_macros:
            return self._evaluate_water(ctx)

        profile_spec = ctx.profile_spec
        by_key = ctx.by_key
        breakdown = ctx.breakdown
        s_in = ctx.scoring_input

        neg_dim_keys = ("energy", "saturated_fat", "sugars_metric", "sodium")
        mandatory_dim_map = {
            "energy_kj": "energy",
            "saturated_fat": "saturated_fat",
            "sugars_metric": "sugars_metric",
            "sodium": "sodium",
        }
        missing_mandatory = [
            DIM_TO_DISPLAY_NAME[mandatory_dim_map[req]]
            for req in ctx.mandatory_negative_keys
            if breakdown.get(mandatory_dim_map[req]) not in _USABLE_STATUSES
        ]
        avail_neg_dims = [k for k in neg_dim_keys if breakdown.get(k) in _USABLE_STATUSES]

        if missing_mandatory:
            return ctx.withhold(
                "missing_mandatory_category_nutrient",
                missing_inputs=ctx.missing_inputs,
                direct_cov=ctx.direct_cov,
                eff_cov=ctx.eff_cov,
                avail_count=ctx.effective_count,
                total_count=ctx.total_dims,
                explanation=(
                    f"Missing key category nutrient(s): {', '.join(missing_mandatory)}. "
                    f"Found {ctx.effective_count} of {ctx.total_dims} metrics."
                ),
            )

        if (
            len(avail_neg_dims) < profile_spec.min_negative_dimensions
            or ctx.effective_count < profile_spec.min_total_dimensions
        ):
            missing_names = [
                DIM_TO_DISPLAY_NAME[k]
                for k in SCORED_DIMENSION_KEYS_V3
                if breakdown.get(k) not in _USABLE_STATUSES
            ]
            return ctx.withhold(
                "insufficient_available_nutrients",
                missing_inputs=ctx.missing_inputs,
                direct_cov=ctx.direct_cov,
                eff_cov=ctx.eff_cov,
                avail_count=ctx.effective_count,
                total_count=ctx.total_dims,
                explanation=(
                    f"Only {ctx.effective_count} of {ctx.total_dims} label nutrients are verified "
                    f"(missing: {', '.join(missing_names)})."
                ),
            )

        warnings: list[str] = []
        if s_in.source_api_version == "v3":
            warnings.append("legacy_off_v3_source")
        if s_in.sugar_basis == "total_sugars_fallback":
            warnings.append("total_sugars_proxy_substituted")
        if s_in.sugar_basis == "total_sugars_free_sugars":
            warnings.append("fruit_juice_free_sugars_basis")

        n_avail = Decimal("0")
        w_avail = Decimal("0")
        if breakdown.get("energy") in _USABLE_STATUSES:
            n_avail += _score_tiers(by_key["energy_kj"].value, profile_spec.energy_kj_tiers)
            w_avail += Decimal("10")
        if breakdown.get("saturated_fat") in _USABLE_STATUSES:
            n_avail += _score_tiers(by_key["saturated_fat"].value, profile_spec.saturated_fat_tiers)
            w_avail += Decimal("10")
        if breakdown.get("sugars_metric") in _USABLE_STATUSES:
            sug_key = "added_sugars" if s_in.sugar_basis == "added_sugars" else "sugars"
            n_avail += _score_tiers(by_key[sug_key].value, profile_spec.sugars_tiers)
            w_avail += Decimal("10")
        if breakdown.get("sodium") in _USABLE_STATUSES:
            n_avail += _score_tiers(
                by_key["sodium"].value * Decimal("1000"), profile_spec.sodium_mg_tiers
            )
            w_avail += Decimal("10")

        r_avail = n_avail / w_avail
        w_miss = Decimal("40") - w_avail
        r_miss = (
            profile_spec.shrinkage_alpha * r_avail
            + (Decimal("1") - profile_spec.shrinkage_alpha) * profile_spec.shrinkage_anchor
        )
        n_eff = n_avail + w_miss * r_miss
        n_worst = n_avail + w_miss
        n_best = n_avail

        p_fiber = (
            Decimal(_score_tiers(by_key["fiber"].value, profile_spec.fiber_tiers))
            if breakdown.get("fiber") in _USABLE_STATUSES
            else Decimal("0")
        )
        p_prot_raw = (
            Decimal(_score_tiers(by_key["proteins"].value, profile_spec.proteins_tiers))
            if breakdown.get("proteins") in _USABLE_STATUSES
            else Decimal("0")
        )

        cap_cutoff = profile_spec.protein_cap_min_negative_points
        if cap_cutoff is not None:
            if profile_spec.cap_on_observed:
                protein_capped = r_avail >= (Decimal(cap_cutoff) / Decimal("40"))
            else:
                protein_capped = n_eff >= Decimal(cap_cutoff)
        else:
            protein_capped = False

        p_eff = p_fiber + (Decimal("0") if protein_capped else p_prot_raw)
        # Underlying mathematical point score and raw mathematical bounds
        # [raw_score_floor, raw_score_ceiling] prior to partial-coverage Grade-A cap.
        raw_score = compute_decimal_score(profile_spec, n_eff, p_eff)

        incomplete_neg = w_avail < Decimal("40")
        policy_ceiling_applies = (
            profile_spec.forbid_grade_a_when_partial_negative and incomplete_neg
        )
        policy_cap = profile_spec.partial_negative_max_score

        partial_capped = False
        score = raw_score
        if policy_ceiling_applies and score > policy_cap:
            score = policy_cap
            partial_capped = True
            warnings.append("grade_capped_to_b_partial_negative_coverage")

        grade = profile_spec.scale_spec.map_grade(score)

        p_floor_max = p_fiber + (
            Decimal("0") if (cap_cutoff is not None and n_worst >= cap_cutoff) else p_prot_raw
        )
        p_ceil = (p_fiber if breakdown.get("fiber") in _USABLE_STATUSES else Decimal("5")) + (
            Decimal("0")
            if (cap_cutoff is not None and n_best >= cap_cutoff)
            else (p_prot_raw if breakdown.get("proteins") in _USABLE_STATUSES else Decimal("5"))
        )
        raw_score_floor = compute_decimal_score(profile_spec, n_worst, p_floor_max)
        raw_score_ceiling = compute_decimal_score(profile_spec, n_best, p_ceil)
        # Apply policy_cap uniformly across score_floor, score, and score_ceiling so the
        # displayed policy-constrained interval preserves score_floor <= score <= score_ceiling.
        if policy_ceiling_applies:
            score_floor = min(raw_score_floor, policy_cap)
            score_ceiling = min(raw_score_ceiling, policy_cap)
        else:
            score_floor = raw_score_floor
            score_ceiling = raw_score_ceiling

        neg_direct_count = sum(
            1 for dk in neg_dim_keys if breakdown.get(dk) in ("direct_label", "derived_from_label")
        )
        uses_proxy = s_in.sugar_basis == "total_sugars_fallback" or any(
            st == "proxy_substituted" for st in breakdown.values()
        )
        coverage_tier = resolve_coverage_tier(
            direct_count=ctx.direct_count,
            effective_count=ctx.effective_count,
            total_count=ctx.total_dims,
            neg_avail_count=len(avail_neg_dims),
        )
        scoreability_tier = resolve_scoreability_tier(
            scoreable=True,
            source_api_version=s_in.source_api_version,
            direct_count=ctx.direct_count,
            total_count=ctx.total_dims,
            neg_direct_count=neg_direct_count,
            expected_neg_count=4,
            uses_proxy=uses_proxy,
            partial_grade_capped=partial_capped,
        )
        explanation = build_score_explanation(
            effective_count=ctx.effective_count,
            direct_count=ctx.direct_count,
            total_count=ctx.total_dims,
            sugar_basis=s_in.sugar_basis,
            breakdown=breakdown,
            is_v3=s_in.source_api_version == "v3",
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
            sugar_basis=s_in.sugar_basis,
            is_interval=False,
            score=score,
            score_min=None,
            score_max=None,
            grade=grade,
            grade_min=None,
            grade_max=None,
            withholding_reason=None,
            missing_inputs=ctx.missing_inputs,
            warnings=tuple(warnings),
            negative_points=int(n_eff.quantize(Decimal("1"), rounding=ROUND_HALF_UP)),
            positive_points_min=int(p_eff),
            positive_points_max=int(p_ceil),
            protein_capped=protein_capped,
            policy_status=cat_entry.status if cat_entry is not None else None,
            direct_coverage_percent=ctx.direct_cov,
            effective_coverage_percent=ctx.eff_cov,
            coverage_tier=coverage_tier,
            available_dimensions_count=ctx.effective_count,
            total_dimensions_count=ctx.total_dims,
            dimension_breakdown=breakdown,
            score_floor=score_floor,
            score_ceiling=score_ceiling,
            explanation_summary=explanation,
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
            dimension_breakdown=breakdown,
            score_floor=water_score,
            score_ceiling=water_score,
            explanation_summary="Evaluated under OWL's plain drinking water reference profile.",
        )
