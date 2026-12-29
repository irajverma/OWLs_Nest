"""Solid-food core engine family strategy (`solid_core`, including intrinsic fruit mode)."""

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
from app.services.scoring.v1 import _score_tiers


class SolidCoreEngineStrategy:
    """Evaluates core solid foods, bars, pastries, grains, staples, and fruit solids per 100g."""

    family_id: str = "solid_core"

    def evaluate(self, ctx: ScoringEvaluationContextV3) -> ScoringResultV3:
        profile_spec = ctx.profile_spec
        by_key = ctx.by_key
        breakdown = ctx.breakdown
        s_in = ctx.scoring_input

        intrinsic_fruit_mode = (
            profile_spec.distinguishes_intrinsic_fruit_sugars
            and s_in.sugar_basis == "intrinsic_fruit_sugars"
        )
        applicable_neg_keys = (
            ("energy", "saturated_fat", "sodium")
            if intrinsic_fruit_mode
            else ("energy", "saturated_fat", "sugars_metric", "sodium")
        )
        expected_neg_count = len(applicable_neg_keys)
        total_eval_dims = 5 if intrinsic_fruit_mode else ctx.total_dims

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
        avail_neg_dims = [k for k in applicable_neg_keys if breakdown.get(k) in _USABLE_STATUSES]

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
        if s_in.sugar_basis == "intrinsic_fruit_sugars":
            warnings.append("intrinsic_fruit_sugars_excluded")

        n_avail = Decimal("0")
        w_avail = Decimal("0")
        if breakdown.get("energy") in _USABLE_STATUSES:
            n_avail += _score_tiers(by_key["energy_kj"].value, profile_spec.energy_kj_tiers)
            w_avail += Decimal("10")
        if breakdown.get("saturated_fat") in _USABLE_STATUSES:
            n_avail += _score_tiers(by_key["saturated_fat"].value, profile_spec.saturated_fat_tiers)
            w_avail += Decimal("10")
        if not intrinsic_fruit_mode and breakdown.get("sugars_metric") in _USABLE_STATUSES:
            sug_key = "added_sugars" if s_in.sugar_basis == "added_sugars" else "sugars"
            n_avail += _score_tiers(by_key[sug_key].value, profile_spec.sugars_tiers)
            w_avail += Decimal("10")
        if breakdown.get("sodium") in _USABLE_STATUSES:
            n_avail += _score_tiers(
                by_key["sodium"].value * Decimal("1000"), profile_spec.sodium_mg_tiers
            )
            w_avail += Decimal("10")

        w_cat_max = Decimal("30") if intrinsic_fruit_mode else Decimal("40")
        r_avail = n_avail / w_avail
        w_miss = w_cat_max - w_avail
        r_miss = (
            profile_spec.shrinkage_alpha * r_avail
            + (Decimal("1") - profile_spec.shrinkage_alpha) * profile_spec.shrinkage_anchor
        )
        # Scale applicable 3-dim fruit category onto canonical 0..40 risk scale safely
        scale_factor = Decimal("40") / w_cat_max
        n_eff = (n_avail + w_miss * r_miss) * scale_factor
        n_worst = (n_avail + w_miss) * scale_factor
        n_best = n_avail * scale_factor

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

        incomplete_neg = w_avail < w_cat_max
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
            1
            for dk in applicable_neg_keys
            if breakdown.get(dk) in ("direct_label", "derived_from_label")
        )
        direct_for_eval = sum(
            1
            for dk in (*applicable_neg_keys, "fiber", "proteins")
            if breakdown.get(dk) in ("direct_label", "derived_from_label")
        )
        eff_for_eval = sum(
            1
            for dk in (*applicable_neg_keys, "fiber", "proteins")
            if breakdown.get(dk) in _USABLE_STATUSES
        )
        uses_proxy = (
            s_in.sugar_basis == "total_sugars_fallback"
            or any(
                breakdown.get(dk) == "proxy_substituted"
                for dk in (*applicable_neg_keys, "fiber", "proteins")
            )
            or intrinsic_fruit_mode
        )
        coverage_tier = resolve_coverage_tier(
            direct_count=direct_for_eval,
            effective_count=eff_for_eval,
            total_count=total_eval_dims,
            neg_avail_count=len(avail_neg_dims),
            expected_neg_count=expected_neg_count,
        )
        scoreability_tier = resolve_scoreability_tier(
            scoreable=True,
            source_api_version=s_in.source_api_version,
            direct_count=direct_for_eval,
            total_count=total_eval_dims,
            neg_direct_count=neg_direct_count,
            expected_neg_count=expected_neg_count,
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
