"""Strict source-version scoring dispatcher (v3 -> v1.0.0, v3.6 -> v2.0.0 or v1.1.0)."""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING, Any, Literal, Protocol

from app.services.scoring.adapter import build_scoring_input
from app.services.scoring.adapter_v1_1 import (
    build_scoring_input_v1_1,
    normalized_from_persisted_models,
    verify_v36_observation_integrity,
)
from app.services.scoring.adapter_v2 import build_scoring_input_v2
from app.services.scoring.adapter_v3 import build_scoring_input_v3
from app.services.scoring.hashing import (
    _canonicalize_for_hash,
    canonicalize_scoring_input,
    hash_scoring_input,
    scoring_input_to_payload,
)
from app.services.scoring.registry import get_scoring_engine as get_v1_scoring_engine
from app.services.scoring.registry_v2 import (
    DEFAULT_CATEGORY_REGISTRY_V2,
    CategoryRegistrySnapshot,
)
from app.services.scoring.registry_v3 import (
    DEFAULT_CATEGORY_REGISTRY_V3,
    CategoryRegistrySnapshotV3,
)
from app.services.scoring.taxonomy import TAG_SOURCE_RULE_HASH, TAXONOMY_HASH
from app.services.scoring.taxonomy_v1_1 import TAG_SOURCE_RULE_HASH_V1_1, TAXONOMY_HASH_V1_1
from app.services.scoring.types import (
    ENGINE_VERSION_V1,
    ENGINE_VERSION_V1_1,
    ENGINE_VERSION_V2,
    ENGINE_VERSION_V3,
    ScoringInput,
    ScoringInputV1_1,
    ScoringResult,
    ScoringResultV2,
    ScoringResultV3,
    UnsupportedScoringSourceError,
)
from app.services.scoring.v1_1 import (
    ScoreEngineV1_1,
    scoring_input_v1_1_to_payload,
    verify_input_snapshot_hash,
)
from app.services.scoring.v2 import (
    ScoreEngineV2,
    scoring_input_v2_to_payload,
    verify_input_snapshot_hash_v2,
)
from app.services.scoring.v3 import (
    ScoreEngineV3,
    scoring_input_v3_to_payload,
    verify_input_snapshot_hash_v3,
)

if TYPE_CHECKING:
    from collections.abc import Mapping, Sequence

    from app.services.normalization_types import NormalizedProduct


class RegisteredScoringEngine(Protocol):
    """Protocol implemented by v1.0.0 and v1.1.0 scoring engines."""

    engine_version: str

    def serialize_scoring_input(self, scoring_input: Any) -> str: ...

    def compute_input_hash(self, scoring_input: Any) -> str: ...

    def evaluate_score(self, scoring_input: Any) -> ScoringResult | ScoringResultV2: ...


@dataclass(frozen=True, slots=True)
class SourceScoringEvaluation:
    """Evaluated score/withholding paired with canonical snapshot and rule hashes."""

    result: ScoringResult | ScoringResultV2 | ScoringResultV3
    taxonomy_hash: str | None
    tag_source_rule_hash: str | None
    input_snapshot: dict[str, Any]
    classification_domain: str | None = None
    category_id: str | None = None
    policy_status: str | None = None
    registry_hash: str | None = None
    classifier_rule_hash: str | None = None


@dataclass(frozen=True, slots=True)
class SourceScoringEvaluationV2:
    """Evaluated v2.0.0 result paired with classification, registry, and snapshot hashes."""

    result: ScoringResultV2
    registry_hash: str
    classifier_rule_hash: str
    input_snapshot: dict[str, Any]


@dataclass(frozen=True, slots=True)
class SourceScoringEvaluationV3:
    """Evaluated v3.0.0 result paired with classification, registry, and snapshot hashes."""

    result: ScoringResultV3
    registry_hash: str
    classifier_rule_hash: str
    input_snapshot: dict[str, Any]


_V1_1_ENGINE = ScoreEngineV1_1()
_V2_ENGINE = ScoreEngineV2()
_V3_ENGINE = ScoreEngineV3()


def get_engine(engine_version: str) -> RegisteredScoringEngine:
    """Return the registered scoring engine for v1.0.0, v1.1.0, v2.0.0, or v3.0.0."""
    if engine_version == ENGINE_VERSION_V1:
        return get_v1_scoring_engine(ENGINE_VERSION_V1)
    if engine_version == ENGINE_VERSION_V1_1:
        return _V1_1_ENGINE
    if engine_version == ENGINE_VERSION_V2:
        return _V2_ENGINE
    if engine_version == ENGINE_VERSION_V3:
        return _V3_ENGINE  # type: ignore[return-value]
    raise ValueError(f"Unsupported scoring engine version: {engine_version!r}")


def evaluate_score_for_source(
    normalized_product: NormalizedProduct,
    *,
    raw_payload: Mapping[str, Any],
    db_observations: Sequence[Any] | None = None,
    v36_engine_version: Literal["v1.1.0", "v2.0.0", "v3.0.0"] = ENGINE_VERSION_V1_1,
) -> SourceScoringEvaluation:
    """Route OFF v3 -> v1.0.0 (or v3.0.0 when selected) and OFF v3.6 -> v1.1.0/v2.0.0/v3.0.0."""
    source_api = normalized_product.source_api_version
    if v36_engine_version == ENGINE_VERSION_V3 and source_api in ("v3.6", "v3"):
        v3_eval = evaluate_v3_score(
            normalized_product,
            raw_payload=raw_payload,
            db_observations=db_observations,
        )
        return SourceScoringEvaluation(
            result=v3_eval.result,
            taxonomy_hash=None,
            tag_source_rule_hash=None,
            input_snapshot=v3_eval.input_snapshot,
            classification_domain=v3_eval.result.classification_domain,
            category_id=v3_eval.result.category_id,
            policy_status=v3_eval.result.policy_status,
            registry_hash=v3_eval.registry_hash,
            classifier_rule_hash=v3_eval.classifier_rule_hash,
        )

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
        if v36_engine_version == ENGINE_VERSION_V2:
            v2_eval = evaluate_v2_score(
                normalized_product,
                raw_payload=raw_payload,
                db_observations=db_observations,
            )
            return SourceScoringEvaluation(
                result=v2_eval.result,
                taxonomy_hash=None,
                tag_source_rule_hash=None,
                input_snapshot=v2_eval.input_snapshot,
                classification_domain=v2_eval.result.classification_domain,
                category_id=v2_eval.result.category_id,
                policy_status=v2_eval.result.policy_status,
                registry_hash=v2_eval.registry_hash,
                classifier_rule_hash=v2_eval.classifier_rule_hash,
            )
        if v36_engine_version == ENGINE_VERSION_V1_1:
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
        raise ValueError(f"Unsupported v3.6 scoring engine version: {v36_engine_version!r}")

    raise UnsupportedScoringSourceError(
        f"Unsupported source_api_version for scoring dispatch: {source_api!r}."
    )


def verify_persisted_scoring_snapshot(
    engine_version: str,
    input_snapshot: Mapping[str, Any],
    expected_input_hash: str,
) -> bool:
    """Verify persisted scoring_results JSONB snapshot hash across v1.x, v2.0.0, and v3.0.0."""
    if engine_version == ENGINE_VERSION_V2:
        return verify_input_snapshot_hash_v2(input_snapshot, expected_input_hash)
    if engine_version == ENGINE_VERSION_V3:
        return verify_input_snapshot_hash_v3(input_snapshot, expected_input_hash)
    return verify_input_snapshot_hash(input_snapshot, expected_input_hash)


def evaluate_v3_score(
    normalized_product: NormalizedProduct,
    *,
    raw_payload: Mapping[str, Any],
    db_observations: Sequence[Any] | None = None,
    source_host: str | None = None,
    registry: CategoryRegistrySnapshotV3 = DEFAULT_CATEGORY_REGISTRY_V3,
) -> SourceScoringEvaluationV3:
    """Evaluate available-data v3.0.0 scoring across OFF v3.6 and guarded OFF v3."""
    if normalized_product.source_api_version not in ("v3.6", "v3"):
        raise UnsupportedScoringSourceError(
            "v3.0.0 scoring dispatch requires source_api_version in ('v3.6', 'v3'), "
            f"got {normalized_product.source_api_version!r}."
        )
    scoring_input_v3 = build_scoring_input_v3(
        normalized_product,
        raw_payload=raw_payload,
        db_observations=db_observations,
        source_host=source_host,
        registry=registry,
    )
    engine = (
        _V3_ENGINE if registry is DEFAULT_CATEGORY_REGISTRY_V3 else ScoreEngineV3(registry=registry)
    )
    result = engine.evaluate_score(scoring_input_v3)
    snapshot = _canonicalize_for_hash(scoring_input_v3_to_payload(scoring_input_v3))
    return SourceScoringEvaluationV3(
        result=result,
        registry_hash=registry.registry_hash,
        classifier_rule_hash=scoring_input_v3.classifier_rule_hash,
        input_snapshot=snapshot,
    )


def evaluate_v2_score(
    normalized_product: NormalizedProduct,
    *,
    raw_payload: Mapping[str, Any],
    db_observations: Sequence[Any] | None = None,
    source_host: str | None = None,
    registry: CategoryRegistrySnapshot = DEFAULT_CATEGORY_REGISTRY_V2,
) -> SourceScoringEvaluationV2:
    """Explicit offline/test entrypoint for v2.0.0 infrastructure evaluation."""
    if normalized_product.source_api_version != "v3.6":
        raise UnsupportedScoringSourceError(
            "v2.0.0 scoring dispatch requires source_api_version='v3.6', "
            f"got {normalized_product.source_api_version!r}."
        )
    scoring_input_v2 = build_scoring_input_v2(
        normalized_product,
        raw_payload=raw_payload,
        db_observations=db_observations,
        source_host=source_host,
        registry=registry,
    )
    engine = (
        _V2_ENGINE if registry is DEFAULT_CATEGORY_REGISTRY_V2 else ScoreEngineV2(registry=registry)
    )
    result = engine.evaluate_score(scoring_input_v2)
    snapshot = _canonicalize_for_hash(scoring_input_v2_to_payload(scoring_input_v2))
    return SourceScoringEvaluationV2(
        result=result,
        registry_hash=registry.registry_hash,
        classifier_rule_hash=scoring_input_v2.classifier_rule_hash,
        input_snapshot=snapshot,
    )


__all__ = [
    "SourceScoringEvaluation",
    "SourceScoringEvaluationV2",
    "SourceScoringEvaluationV3",
    "canonicalize_scoring_input",
    "evaluate_score_for_source",
    "evaluate_v2_score",
    "evaluate_v3_score",
    "get_engine",
    "hash_scoring_input",
    "normalized_from_persisted_models",
    "verify_input_snapshot_hash",
    "verify_input_snapshot_hash_v2",
    "verify_persisted_scoring_snapshot",
    "verify_v36_observation_integrity",
]
