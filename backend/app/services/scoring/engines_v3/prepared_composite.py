"""Prepared meals, soups, sauces, condiments, and prepared mixes (`prepared_composite`)."""

from __future__ import annotations

from typing import TYPE_CHECKING

from app.services.scoring.engines_v3.base import (
    ScoringEvaluationContextV3,
    evaluate_canonical_matrix,
)

if TYPE_CHECKING:
    from app.services.scoring.types import ScoringResultV3


class PreparedCompositeEngineStrategy:
    """Evaluates composite meals, sauces, condiments, and verified as_prepared mixes."""

    family_id: str = "prepared_composite"

    def evaluate(self, ctx: ScoringEvaluationContextV3) -> ScoringResultV3:
        return evaluate_canonical_matrix(ctx)
