"""Strict source-version scoring dispatcher (v3 -> v1.0.0, v3.6 -> v1.1.0)."""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING, Any, Protocol

from app.services.scoring.adapter import build_scoring_input
from app.services.scoring.adapter_v1_1 import (
    build_scoring_input_v1_1,
    normalized_from_persisted_models,
    verify_v36_observation_integrity,
)
from app.services.scoring.hashing import (
    _canonicalize_for_hash,
    canonicalize_scoring_input,
    hash_scoring_input,
    scoring_input_to_payload,
)
from app.services.scoring.registry import get_scoring_engine as get_v1_scoring_engine
from app.services.scoring.taxonomy import TAG_SOURCE_RULE_HASH, TAXONOMY_HASH
from app.services.scoring.taxonomy_v1_1 import TAG_SOURCE_RULE_HASH_V1_1, TAXONOMY_HASH_V1_1
from app.services.scoring.types import (
    ENGINE_VERSION_V1,
    ENGINE_VERSION_V1_1,
    ScoringInput,
    ScoringInputV1_1,
    ScoringResult,
    UnsupportedScoringSourceError,
)
from app.services.scoring.v1_1 import (
    ScoreEngineV1_1,
    scoring_input_v1_1_to_payload,
    verify_input_snapshot_hash,
)

if TYPE_CHECKING:
    from collections.abc import Mapping, Sequence

    from app.services.normalization_types import NormalizedProduct


class RegisteredScoringEngine(Protocol):
    """Protocol implemented by v1.0.0 and v1.1.0 scoring engines."""

    engine_version: str

    def serialize_scoring_input(self, scoring_input: Any) -> str: ...

    def compute_input_hash(self, scoring_input: Any) -> str: ...

    def evaluate_score(self, scoring_input: Any) -> ScoringResult: ...


@dataclass(frozen=True, slots=True)
class SourceScoringEvaluation:
    """Evaluated score/withholding paired with canonical snapshot and rule hashes."""

    result: ScoringResult
    taxonomy_hash: str
    tag_source_rule_hash: str
    input_snapshot: dict[str, Any]


_V1_1_ENGINE = ScoreEngineV1_1()


def get_engine(engine_version: str) -> RegisteredScoringEngine:
    """Return the registered scoring engine for v1.0.0 or v1.1.0."""
    if engine_version == ENGINE_VERSION_V1:
        return get_v1_scoring_engine(ENGINE_VERSION_V1)
    if engine_version == ENGINE_VERSION_V1_1:
        return _V1_1_ENGINE
    raise ValueError(f"Unsupported scoring engine version: {engine_version!r}")


def evaluate_score_for_source(
    normalized_product: NormalizedProduct,
    *,
    raw_payload: Mapping[str, Any],
    db_observations: Sequence[Any] | None = None,
) -> SourceScoringEvaluation:
    """Strictly route OFF v3 -> v1.0.0 and OFF v3.6 -> v1.1.0; fail closed otherwise."""
    source_api = normalized_product.source_api_version
    if source_api == "v3":
        scoring_input: ScoringInput = build_scoring_input(
            normalized_product,
            raw_payload=raw_payload,
            engine_version=ENGINE_VERSION_V1,
        )
        v1_engine = get_engine(ENGINE_VERSION_V1)
        result = v1_engine.evaluate_score(scoring_input)
        snapshot = _canonicalize_for_hash(scoring_input_to_payload(scoring_input))
        return SourceScoringEvaluation(
            result=result,
            taxonomy_hash=TAXONOMY_HASH,
            tag_source_rule_hash=TAG_SOURCE_RULE_HASH,
            input_snapshot=snapshot,
        )

    if source_api == "v3.6":
        scoring_input_v11: ScoringInputV1_1 = build_scoring_input_v1_1(
            normalized_product,
            raw_payload=raw_payload,
            db_observations=db_observations,
        )
        v11_engine = get_engine(ENGINE_VERSION_V1_1)
        result = v11_engine.evaluate_score(scoring_input_v11)
        snapshot = _canonicalize_for_hash(scoring_input_v1_1_to_payload(scoring_input_v11))
        return SourceScoringEvaluation(
            result=result,
            taxonomy_hash=TAXONOMY_HASH_V1_1,
            tag_source_rule_hash=TAG_SOURCE_RULE_HASH_V1_1,
            input_snapshot=snapshot,
        )

    raise UnsupportedScoringSourceError(
        f"Unsupported source_api_version for scoring dispatch: {source_api!r}."
    )


__all__ = [
    "SourceScoringEvaluation",
    "canonicalize_scoring_input",
    "evaluate_score_for_source",
    "get_engine",
    "hash_scoring_input",
    "normalized_from_persisted_models",
    "verify_input_snapshot_hash",
    "verify_v36_observation_integrity",
]
