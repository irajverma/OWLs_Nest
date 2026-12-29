"""Shared strategy base, decimal scoring helpers, and coverage/scoreability tier builders."""

from __future__ import annotations

from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal
from typing import TYPE_CHECKING, Protocol

from app.services.scoring.types import (
    SCORED_DIMENSION_KEYS_V3,
    ActiveBasis,
    CoverageTierV3,
    DimensionEvidenceStatus,
    ScoreabilityTierV3,
    ScoringInputV3,
    ScoringNutrientSnapshot,
    ScoringResultV3,
    SugarBasisV3,
    WithholdingReasonV3,
)

if TYPE_CHECKING:
    from collections.abc import Mapping

    from app.services.scoring.registry_v3 import (
        CategoryRegistrySnapshotV3,
        ProfileThresholdSpecV3,
    )

_QUANT2 = Decimal("0.01")
_USABLE_STATUSES = frozenset({"direct_label", "derived_from_label", "proxy_substituted"})

DIM_TO_DISPLAY_NAME: dict[str, str] = {
    "energy": "Energy",
    "saturated_fat": "Saturated fat",
    "sugars_metric": "Sugars",
    "sodium": "Sodium / salt",
    "fiber": "Fiber",
    "proteins": "Protein",
}


class WithholdFactory(Protocol):
    """Callable producing an insufficient-evidence ScoringResultV3."""

    def __call__(
        self,
        reason: WithholdingReasonV3,
        *,
        category_id: str | None = ...,
        profile: str | None = ...,
        basis: ActiveBasis | None = ...,
        sugar_basis: SugarBasisV3 | None = ...,
        missing_inputs: tuple[str, ...] = ...,
        warnings: tuple[str, ...] = ...,
        direct_cov: Decimal | None = ...,
        eff_cov: Decimal | None = ...,
        avail_count: int = ...,
        total_count: int = ...,
        explanation: str | None = ...,
    ) -> ScoringResultV3: ...


@dataclass(frozen=True, slots=True)
class ScoringEvaluationContextV3:
    """Validated context handed from ScoreEngineV3 Gates 0-4c into an EngineFamilyStrategy."""

    scoring_input: ScoringInputV3
    registry: CategoryRegistrySnapshotV3
    profile_spec: ProfileThresholdSpecV3
    active_cat_id: str
    active_basis: ActiveBasis
    mandatory_negative_keys: tuple[str, ...]
    input_hash: str
    by_key: Mapping[str, ScoringNutrientSnapshot]
    breakdown: Mapping[str, DimensionEvidenceStatus]
    missing_inputs: tuple[str, ...]
    direct_count: int
    effective_count: int
    total_dims: int
    direct_cov: Decimal
    eff_cov: Decimal
    withhold: WithholdFactory


class EngineFamilyStrategy(Protocol):
    """Contract implemented by each pluggable v3.0.0 category engine family."""

    family_id: str

    def evaluate(self, ctx: ScoringEvaluationContextV3) -> ScoringResultV3: ...


def compute_decimal_score(
    profile_spec: ProfileThresholdSpecV3,
    n_pts: Decimal,
    p_pts: Decimal,
) -> Decimal:
    """Compute bounded [0, 100] score from canonical N and P points."""
    scale = profile_spec.scale_spec
    raw = (scale.max_score * (Decimal(scale.n_max) - (n_pts - p_pts))) / scale.span
    clamped = max(scale.min_score, min(scale.max_score, raw))
    return clamped.quantize(scale.quantize_step, rounding=ROUND_HALF_UP)


def resolve_coverage_tier(
    *,
    direct_count: int,
    effective_count: int,
    total_count: int,
    neg_avail_count: int,
    expected_neg_count: int = 4,
) -> CoverageTierV3:
    """Classify label completeness independently of final scoreability tier."""
    if direct_count == total_count:
        return "complete_direct"
    if effective_count == total_count:
        return "proxy_complete"
    if effective_count >= total_count - 1 and neg_avail_count >= max(1, expected_neg_count - 1):
        return "high_partial"
    return "moderate_partial"


def resolve_scoreability_tier(
    *,
    scoreable: bool,
    source_api_version: str,
    direct_count: int,
    total_count: int,
    neg_direct_count: int,
    expected_neg_count: int,
    uses_proxy: bool,
    partial_grade_capped: bool,
) -> ScoreabilityTierV3:
    """Distinguish State A (reliable), State B (partial), and State C (insufficient)."""
    if not scoreable:
        return "insufficient"
    if (
        source_api_version == "v3.6"
        and not uses_proxy
        and not partial_grade_capped
        and neg_direct_count == expected_neg_count
        and direct_count >= max(1, total_count - 1)
    ):
        return "reliable"
    return "partial"


def build_score_explanation(
    *,
    effective_count: int,
    direct_count: int,
    total_count: int,
    sugar_basis: SugarBasisV3 | None,
    breakdown: Mapping[str, DimensionEvidenceStatus],
    is_v3: bool,
) -> str:
    """Generate consumer-clear summary distinguishing direct, proxy, intrinsic, and missing dims."""
    missing = [
        DIM_TO_DISPLAY_NAME[k]
        for k in SCORED_DIMENSION_KEYS_V3
        if breakdown.get(k) in ("missing", "excluded_unreliable")
        and not (sugar_basis == "intrinsic_fruit_sugars" and k == "sugars_metric")
    ]
    parts = [f"Calculated from {effective_count} of {total_count} core nutrients"]
    if direct_count < effective_count:
        parts.append(f"({direct_count} direct label, {effective_count - direct_count} proxy)")
    if sugar_basis == "total_sugars_fallback":
        parts.append("using total sugars in place of undeclared added sugars")
    elif sugar_basis == "total_sugars_free_sugars":
        parts.append("using total free sugars")
    elif sugar_basis == "intrinsic_fruit_sugars":
        parts.append("intrinsic fruit sugars were not penalized as added sugars")
    if is_v3:
        parts.append("from legacy Open Food Facts v3 nutrition records")
    if missing:
        parts.append(f"without assuming missing values are zero (missing: {', '.join(missing)})")
    return "; ".join(parts) + "."
