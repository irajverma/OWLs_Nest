"""Cheese & fresh curd engine family strategy (`cheese`)."""

from __future__ import annotations

from typing import TYPE_CHECKING

from app.services.scoring.engines_v3.base import (
    ScoringEvaluationContextV3,
    evaluate_canonical_matrix,
)

if TYPE_CHECKING:
    from app.services.scoring.types import ScoringResultV3


class CheeseEngineStrategy:
    """Evaluates cheeses, cottage cheese, quark, and skyr per 100g (non-applicable fiber)."""

    family_id: str = "cheese"

    def evaluate(self, ctx: ScoringEvaluationContextV3) -> ScoringResultV3:
        return evaluate_canonical_matrix(ctx)
