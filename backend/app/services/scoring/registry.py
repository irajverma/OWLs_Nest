"""Central scoring engine registry and unified dispatch helpers."""

from __future__ import annotations

from typing import Protocol

from app.services.scoring.types import ENGINE_VERSION_V1, ScoringInput, ScoringResult
from app.services.scoring.v1 import ScoreEngineV1


class ScoringEngine(Protocol):
    """Protocol implemented by every registered scoring engine version."""

    engine_version: str

    def serialize_scoring_input(self, scoring_input: ScoringInput) -> str: ...

    def compute_input_hash(self, scoring_input: ScoringInput) -> str: ...

    def evaluate_score(self, scoring_input: ScoringInput) -> ScoringResult: ...


_ENGINES: dict[str, ScoringEngine] = {
    ENGINE_VERSION_V1: ScoreEngineV1(),
}


def get_scoring_engine(engine_version: str = ENGINE_VERSION_V1) -> ScoringEngine:
    """Return the registered scoring engine for engine_version."""
    engine = _ENGINES.get(engine_version)
    if engine is None:
        raise ValueError(f"Unsupported scoring engine version: {engine_version!r}")
    return engine


def serialize_scoring_input(
    scoring_input: ScoringInput, *, engine_version: str | None = None
) -> str:
    """Serialize ScoringInput through the registered engine for engine_version."""
    version = scoring_input.engine_version if engine_version is None else engine_version
    return get_scoring_engine(version).serialize_scoring_input(scoring_input)


def compute_input_hash(scoring_input: ScoringInput, *, engine_version: str | None = None) -> str:
    """Compute SHA-256 input_hash through the registered engine for engine_version."""
    version = scoring_input.engine_version if engine_version is None else engine_version
    return get_scoring_engine(version).compute_input_hash(scoring_input)


def evaluate_score(
    scoring_input: ScoringInput, *, engine_version: str | None = None
) -> ScoringResult:
    """Evaluate ScoringInput through the registered engine for engine_version."""
    version = scoring_input.engine_version if engine_version is None else engine_version
    return get_scoring_engine(version).evaluate_score(scoring_input)
