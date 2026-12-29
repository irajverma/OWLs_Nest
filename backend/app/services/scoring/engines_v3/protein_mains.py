"""Meat, fish, eggs, processed meat, and plant protein engine family (`protein_mains`)."""

from __future__ import annotations

from typing import TYPE_CHECKING

from app.services.scoring.engines_v3.base import (
    ScoringEvaluationContextV3,
    evaluate_canonical_matrix,
)

if TYPE_CHECKING:
    from app.services.scoring.types import ScoringResultV3


class ProteinMainsEngineStrategy:
    """Evaluates animal proteins, processed meats (no protein bonus), and plant protein mains."""

    family_id: str = "protein_mains"

    def evaluate(self, ctx: ScoringEvaluationContextV3) -> ScoringResultV3:
        return evaluate_canonical_matrix(ctx)
