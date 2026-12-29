"""Culinary sweeteners reference engine family (`sweetener_ref`)."""

from __future__ import annotations

from typing import TYPE_CHECKING

from app.services.scoring.engines_v3.base import (
    ScoringEvaluationContextV3,
    evaluate_canonical_matrix,
)

if TYPE_CHECKING:
    from app.services.scoring.types import ScoringResultV3


class SweetenerRefEngineStrategy:
    """Evaluates table sugars, syrups, honey, and molasses on a D/E culinary reference cap."""

    family_id: str = "sweetener_ref"

    def evaluate(self, ctx: ScoringEvaluationContextV3) -> ScoringResultV3:
        return evaluate_canonical_matrix(
            ctx,
            extra_notes=("culinary sweetener reference profile capped to D/E band",),
        )
