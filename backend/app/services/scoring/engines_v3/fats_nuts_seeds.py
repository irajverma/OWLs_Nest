"""Oils, fats, nuts, seeds, and nut/seed butters engine family strategy (`fats_nuts_seeds`)."""

from __future__ import annotations

from decimal import Decimal
from typing import TYPE_CHECKING

from app.services.scoring.engines_v3.base import (
    _USABLE_STATUSES,
    ScoringEvaluationContextV3,
    evaluate_canonical_matrix,
)
from app.services.scoring.v1 import _score_tiers

if TYPE_CHECKING:
    from app.services.scoring.types import ScoringResultV3


class FatsNutsSeedsEngineStrategy:
    """Evaluates cooking oils/solid fats (saturates energy + ratio) and nuts/seeds/butters."""

    family_id: str = "fats_nuts_seeds"

    def evaluate(self, ctx: ScoringEvaluationContextV3) -> ScoringResultV3:
        profile_spec = ctx.profile_spec
        by_key = ctx.by_key
        breakdown = ctx.breakdown

        # Nuts, seeds, and nut/seed butters use the standard 6-dim solid matrix without
        # penalizing whole unsaturated nut lipids twice.
        if not profile_spec.saturated_fat_energy_kj_tiers:
            return evaluate_canonical_matrix(ctx)

        if breakdown.get("energy") == "rejected_conflicting":
            return ctx.withhold(
                "conflicting_nutrition_data",
                missing_inputs=ctx.missing_inputs,
                direct_cov=ctx.direct_cov,
                eff_cov=ctx.eff_cov,
                avail_count=ctx.effective_count,
                total_count=4,
            )

        custom_neg: dict[str, int] = {}
        extra_notes: list[str] = []
        if breakdown.get("saturated_fat") in _USABLE_STATUSES:
            sat_g = by_key["saturated_fat"].value
            assert sat_g is not None
            sat_energy_kj = sat_g * Decimal("37")
            custom_neg["energy"] = _score_tiers(
                sat_energy_kj, profile_spec.saturated_fat_energy_kj_tiers
            )
            fat_row = by_key.get("fat")
            if (
                fat_row is not None
                and fat_row.row_present
                and fat_row.data_state == "known"
                and fat_row.value is not None
                and fat_row.value > Decimal("0")
                and profile_spec.saturated_fat_ratio_tiers
            ):
                ratio = sat_g / fat_row.value
                custom_neg["saturated_fat"] = _score_tiers(
                    ratio, profile_spec.saturated_fat_ratio_tiers
                )
                extra_notes.append("scored using saturated-fat energy and saturates-to-fat ratio")
            else:
                custom_neg["saturated_fat"] = _score_tiers(sat_g, profile_spec.saturated_fat_tiers)
                extra_notes.append("scored using saturated-fat density per 100g")

        return evaluate_canonical_matrix(
            ctx,
            applicable_neg_keys=("energy", "saturated_fat", "sugars_metric", "sodium"),
            applicable_dim_keys=("energy", "saturated_fat", "sugars_metric", "sodium"),
            custom_neg_dim_points=custom_neg,
            extra_notes=extra_notes,
        )
