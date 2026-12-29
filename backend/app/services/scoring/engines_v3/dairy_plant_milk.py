"""Dairy & plant-based milk engine family strategy (`dairy_plant_milk`)."""

from __future__ import annotations

from typing import TYPE_CHECKING

from app.services.scoring.engines_v3.base import (
    ScoringEvaluationContextV3,
    evaluate_canonical_matrix,
    resolve_nns_penalty,
)

if TYPE_CHECKING:
    from app.services.scoring.types import ScoringResultV3


class DairyPlantMilkEngineStrategy:
    """Evaluates dairy milks (with plain-dairy lactose attenuation) and plant milks."""

    family_id: str = "dairy_plant_milk"

    def evaluate(self, ctx: ScoringEvaluationContextV3) -> ScoringResultV3:
        nns_penalty, nns_applied = resolve_nns_penalty(ctx)
        return evaluate_canonical_matrix(
            ctx,
            nns_penalty_pts=nns_penalty,
            nns_applied=nns_applied,
        )
