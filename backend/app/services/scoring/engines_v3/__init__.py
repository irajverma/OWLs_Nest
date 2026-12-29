"""Pluggable category-specific scoring engine strategies for OWL's Nest v3.0.0."""

from __future__ import annotations

from app.services.scoring.engines_v3.base import EngineFamilyStrategy, ScoringEvaluationContextV3
from app.services.scoring.engines_v3.beverage import BeverageEngineStrategy
from app.services.scoring.engines_v3.cheese import CheeseEngineStrategy
from app.services.scoring.engines_v3.dairy_plant_milk import DairyPlantMilkEngineStrategy
from app.services.scoring.engines_v3.fats_nuts_seeds import FatsNutsSeedsEngineStrategy
from app.services.scoring.engines_v3.prepared_composite import PreparedCompositeEngineStrategy
from app.services.scoring.engines_v3.protein_mains import ProteinMainsEngineStrategy
from app.services.scoring.engines_v3.solid import SolidCoreEngineStrategy
from app.services.scoring.engines_v3.sweetener_ref import SweetenerRefEngineStrategy

__all__ = [
    "BeverageEngineStrategy",
    "CheeseEngineStrategy",
    "DairyPlantMilkEngineStrategy",
    "EngineFamilyStrategy",
    "FatsNutsSeedsEngineStrategy",
    "PreparedCompositeEngineStrategy",
    "ProteinMainsEngineStrategy",
    "ScoringEvaluationContextV3",
    "SolidCoreEngineStrategy",
    "SweetenerRefEngineStrategy",
]
