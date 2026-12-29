"""Pluggable category-specific scoring engine strategies for OWL's Nest v3.0.0."""

from __future__ import annotations

from app.services.scoring.engines_v3.base import EngineFamilyStrategy, ScoringEvaluationContextV3
from app.services.scoring.engines_v3.beverage import BeverageEngineStrategy
from app.services.scoring.engines_v3.solid import SolidCoreEngineStrategy

__all__ = [
    "BeverageEngineStrategy",
    "EngineFamilyStrategy",
    "ScoringEvaluationContextV3",
    "SolidCoreEngineStrategy",
]
