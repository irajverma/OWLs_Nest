"""Solid-food core engine family strategy (`solid_core`, including intrinsic fruit & dairy yogurt)."""

from __future__ import annotations

from typing import TYPE_CHECKING

from app.services.scoring.engines_v3.base import (
    ScoringEvaluationContextV3,
    evaluate_canonical_matrix,
)

if TYPE_CHECKING:
    from app.services.scoring.types import ScoringResultV3


class SolidCoreEngineStrategy:
    """Evaluates core solid foods, bars, pastries, grains, yogurts, ice creams, and fruit solids."""

    family_id: str = "solid_core"

    def evaluate(self, ctx: ScoringEvaluationContextV3) -> ScoringResultV3:
        profile_spec = ctx.profile_spec
        intrinsic_fruit_mode = (
            profile_spec.distinguishes_intrinsic_fruit_sugars
            and ctx.scoring_input.sugar_basis == "intrinsic_fruit_sugars"
        )
        applicable_neg_keys = (
            ("energy", "saturated_fat", "sodium")
            if intrinsic_fruit_mode
            else ("energy", "saturated_fat", "sugars_metric", "sodium")
        )
        if profile_spec.non_applicable_fiber:
            applicable_dim_keys = (*applicable_neg_keys, "proteins")
        else:
            applicable_dim_keys = (*applicable_neg_keys, "fiber", "proteins")

        return evaluate_canonical_matrix(
            ctx,
            applicable_neg_keys=applicable_neg_keys,
            applicable_dim_keys=applicable_dim_keys,
        )
