"""OWL's Nest Nutrition Scoring Engine package."""

from app.services.scoring.adapter import build_scoring_input, resolve_derivation_rule_version
from app.services.scoring.registry import (
    compute_input_hash,
    evaluate_score,
    get_scoring_engine,
    serialize_scoring_input,
)
from app.services.scoring.types import (
    ENGINE_VERSION_V1,
    ENGINE_VERSION_V2,
    ProductDomain,
    ScoringDuplicateRowSnapshot,
    ScoringInput,
    ScoringNutrientSnapshot,
    ScoringResult,
    ScoringResultV2,
    ScoringSerializationError,
    TagSourceClass,
    UpstreamDerivationSnapshot,
)

__all__ = [
    "ENGINE_VERSION_V1",
    "ENGINE_VERSION_V2",
    "ProductDomain",
    "ScoringDuplicateRowSnapshot",
    "ScoringInput",
    "ScoringNutrientSnapshot",
    "ScoringResult",
    "ScoringResultV2",
    "ScoringSerializationError",
    "TagSourceClass",
    "UpstreamDerivationSnapshot",
    "build_scoring_input",
    "compute_input_hash",
    "evaluate_score",
    "get_scoring_engine",
    "resolve_derivation_rule_version",
    "serialize_scoring_input",
]
