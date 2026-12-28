"""Controlled Category Registry and parameterized ProfileThresholdSpec infrastructure (v2.0.0).

Maintains strict separation between generic scoring engine mechanics and governance status:
- DEFAULT_CATEGORY_REGISTRY_V2.approved_categories() remains EMPTY until independent
  external nutrition-expert sign-off.
- Wave-1 launch categories and profiles use explicit `status="provisional_launch"` /
  `calibration_status="provisional_launch"` with `provisional_policy_ref` (and
  `scientific_approval_ref=None`) so provisional OWL launch rules are never
  misrepresented as expert-approved.
- Unvalidated v1 defaults are never promoted silently without explicit versioned rules.
- Human-edible policy exclusions (infant formula, baby foods, medical foods,
  alcoholic beverages, single spices/herbs/salt, meal kits) reside here as explicit
  registry policy entries—never mislabeled as `non_food` in Gate 0.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from decimal import ROUND_HALF_UP, Decimal
from types import MappingProxyType
from typing import TYPE_CHECKING, Literal, get_args

from app.services.scoring.hashing import sha256_canonical
from app.services.scoring.taxonomy_v2 import (
    IGNORED_BROAD_PARENTS_V2,
    LEAF_TO_CANONICAL_PARENT_TAGS_V2,
)
from app.services.scoring.types import (
    CATEGORY_REGISTRY_VERSION_V2,
    PROFILE_REGISTRY_VERSION_V2,
    ActiveBasis,
    GradeBand,
    ProductDomain,
    RegistryEntryStatus,
    SugarBasisV2,
    WithholdingReasonV2,
)

if TYPE_CHECKING:
    from collections.abc import Mapping

MAX_REGISTRY_IDENTIFIER_LEN = 64


@dataclass(frozen=True, slots=True)
class DerivedTargetSpec:
    """Explicitly configured derived-nutrient verification rule inside a profile."""

    target_key: str
    expected_note: str
    expected_upstream_key: str
    expected_upstream_unit: str
    operation: Literal["multiply", "divide"]
    factor: Decimal
    quantizer: Decimal = Decimal("0.0001")

    def expected_value(self, upstream_value: Decimal) -> Decimal:
        """Compute canonical quantized expected derived value from upstream."""
        raw = (
            upstream_value * self.factor
            if self.operation == "multiply"
            else upstream_value / self.factor
        )
        quantized = raw.quantize(self.quantizer, rounding=ROUND_HALF_UP)
        return self.quantizer * Decimal("0") if quantized == Decimal("0") else quantized

    def to_hash_payload(self) -> dict[str, object]:
        """Serialize rule metadata canonically for profile_registry_hash."""
        return {
            "expected_note": self.expected_note,
            "expected_upstream_key": self.expected_upstream_key,
            "expected_upstream_unit": self.expected_upstream_unit,
            "factor": str(self.factor),
            "operation": self.operation,
            "quantizer": str(self.quantizer),
            "target_key": self.target_key,
        }


@dataclass(frozen=True, slots=True)
class ScoreScaleSpec:
    """Explicitly parameterized universal 0-100 normalization scale & grade bands."""

    scale_id: str
    n_max: int
    p_max: int
    span: Decimal
    min_score: Decimal
    max_score: Decimal
    quantize_step: Decimal
    grade_bands: tuple[tuple[GradeBand, Decimal], ...]

    def __post_init__(self) -> None:
        if len(self.scale_id) == 0 or len(self.scale_id) > MAX_REGISTRY_IDENTIFIER_LEN:
            raise ValueError(f"Invalid scale_id length: {self.scale_id!r}")
        if self.n_max < 0 or self.p_max < 0 or self.span <= Decimal("0"):
            raise ValueError("Scale N/P/span bounds must be positive.")
        if self.min_score >= self.max_score:
            raise ValueError("min_score must be < max_score.")
        if not self.grade_bands:
            raise ValueError("grade_bands must be non-empty.")
        thresholds = [bound for _, bound in self.grade_bands]
        if thresholds != sorted(thresholds, reverse=True):
            raise ValueError("grade_bands must be ordered from highest cutoff to lowest.")
        if self.grade_bands[-1][1] != self.min_score:
            raise ValueError("Lowest grade band threshold must equal min_score.")

    def compute_score(self, *, negative_points: int, positive_points: int) -> Decimal:
        """Compute bounded, quantized score from N and P points."""
        net = Decimal(negative_points - positive_points)
        raw = (self.max_score * (Decimal(self.n_max) - net)) / self.span
        clamped = min(self.max_score, max(self.min_score, raw))
        quantized = clamped.quantize(self.quantize_step, rounding=ROUND_HALF_UP)
        zero = Decimal("0").quantize(self.quantize_step)
        return zero if quantized == Decimal("0") else quantized

    def map_grade(self, score: Decimal) -> GradeBand:
        """Map finalized score onto explicit grade bands."""
        for band, lower_bound in self.grade_bands:
            if score >= lower_bound:
                return band
        return self.grade_bands[-1][0]

    def to_hash_payload(self) -> dict[str, object]:
        """Serialize scale configuration canonically."""
        return {
            "grade_bands": [[band, str(cutoff)] for band, cutoff in self.grade_bands],
            "max_score": str(self.max_score),
            "min_score": str(self.min_score),
            "n_max": self.n_max,
            "p_max": self.p_max,
            "quantize_step": str(self.quantize_step),
            "scale_id": self.scale_id,
            "span": str(self.span),
        }


@dataclass(frozen=True, slots=True)
class ProfileThresholdSpec:
    """Versioned, parameterized nutrient threshold configuration."""

    profile_id: str
    profile_version: str
    basis: ActiveBasis
    calibration_status: Literal["scientific_review", "provisional_launch", "approved"]
    scientific_approval_ref: str | None
    scale_spec: ScoreScaleSpec
    energy_kj_tiers: tuple[Decimal, ...]
    saturated_fat_tiers: tuple[Decimal, ...]
    sodium_mg_tiers: tuple[Decimal, ...]
    sugars_tiers: tuple[Decimal, ...]
    fiber_tiers: tuple[Decimal, ...]
    proteins_tiers: tuple[Decimal, ...]
    protein_cap_min_negative_points: int | None
    max_score_interval_width: Decimal
    expected_units: Mapping[str, str]
    derived_target_specs: Mapping[str, DerivedTargetSpec] = field(
        default_factory=lambda: MappingProxyType({})
    )
    requires_strict_zero_energy_macros: bool = False
    allows_bounded_total_sugars_interval: bool = False
    excludes_nns_beverages: bool = False
    provisional_policy_ref: str | None = None

    def __post_init__(self) -> None:
        if len(self.profile_id) == 0 or len(self.profile_id) > MAX_REGISTRY_IDENTIFIER_LEN:
            raise ValueError(f"Invalid profile_id length: {self.profile_id!r}")
        if self.calibration_status == "approved" and (
            self.scientific_approval_ref is None or not self.scientific_approval_ref.strip()
        ):
            raise ValueError(
                f"Approved profile {self.profile_id!r} requires non-empty scientific_approval_ref."
            )
        if self.calibration_status == "provisional_launch":
            if self.scientific_approval_ref is not None:
                raise ValueError(
                    f"Provisional profile {self.profile_id!r} cannot set scientific_approval_ref."
                )
            if self.provisional_policy_ref is None or not self.provisional_policy_ref.strip():
                raise ValueError(
                    f"Provisional profile {self.profile_id!r} requires non-empty provisional_policy_ref."
                )
        if self.max_score_interval_width < Decimal("0"):
            raise ValueError("max_score_interval_width must be non-negative.")
        object.__setattr__(
            self, "expected_units", MappingProxyType(dict(sorted(self.expected_units.items())))
        )
        object.__setattr__(
            self,
            "derived_target_specs",
            MappingProxyType(dict(sorted(self.derived_target_specs.items()))),
        )

    def to_hash_payload(self) -> dict[str, object]:
        """Serialize threshold specification canonically."""
        return {
            "allows_bounded_total_sugars_interval": self.allows_bounded_total_sugars_interval,
            "basis": self.basis,
            "calibration_status": self.calibration_status,
            "derived_target_specs": {
                k: v.to_hash_payload() for k, v in sorted(self.derived_target_specs.items())
            },
            "energy_kj_tiers": [str(x) for x in self.energy_kj_tiers],
            "excludes_nns_beverages": self.excludes_nns_beverages,
            "expected_units": dict(sorted(self.expected_units.items())),
            "fiber_tiers": [str(x) for x in self.fiber_tiers],
            "max_score_interval_width": str(self.max_score_interval_width),
            "profile_id": self.profile_id,
            "profile_version": self.profile_version,
            "protein_cap_min_negative_points": self.protein_cap_min_negative_points,
            "proteins_tiers": [str(x) for x in self.proteins_tiers],
            "provisional_policy_ref": self.provisional_policy_ref,
            "requires_strict_zero_energy_macros": self.requires_strict_zero_energy_macros,
            "saturated_fat_tiers": [str(x) for x in self.saturated_fat_tiers],
            "scale_spec": self.scale_spec.to_hash_payload(),
            "scientific_approval_ref": self.scientific_approval_ref,
            "sodium_mg_tiers": [str(x) for x in self.sodium_mg_tiers],
            "sugars_tiers": [str(x) for x in self.sugars_tiers],
        }


@dataclass(frozen=True, slots=True)
class ProfileRegistrySnapshot:
    """Immutable hash-pinned collection of ProfileThresholdSpec definitions."""

    registry_version: str
    profiles: tuple[ProfileThresholdSpec, ...]
    by_id: Mapping[str, ProfileThresholdSpec] = field(init=False)
    profile_registry_hash: str = field(init=False)

    def __post_init__(self) -> None:
        seen: dict[str, ProfileThresholdSpec] = {}
        for spec in self.profiles:
            if spec.profile_id in seen:
                raise ValueError(f"Duplicate profile_id in registry: {spec.profile_id!r}")
            seen[spec.profile_id] = spec
        object.__setattr__(self, "by_id", MappingProxyType(seen))
        payload = {
            "profiles": [seen[k].to_hash_payload() for k in sorted(seen.keys())],
            "registry_version": self.registry_version,
        }
        object.__setattr__(self, "profile_registry_hash", sha256_canonical(payload))

    def get(self, profile_id: str) -> ProfileThresholdSpec | None:
        """Look up a profile specification by identifier."""
        return self.by_id.get(profile_id)


@dataclass(frozen=True, slots=True)
class CategoryDefinition:
    """Controlled registry entry governing human-edible category routing and policy."""

    category_id: str
    domain: Literal["human_edible"]
    status: RegistryEntryStatus
    profile_id: str | None
    required_basis: ActiveBasis | None
    included_canonical_tags: frozenset[str]
    excluded_child_tags: frozenset[str] = field(default_factory=frozenset)
    allowed_tag_sources: frozenset[str] = field(default_factory=frozenset)
    policy_exclusion_reason: str | None = None
    scientific_approval_ref: str | None = None
    provisional_policy_ref: str | None = None
    rationale: str = ""

    def __post_init__(self) -> None:
        if len(self.category_id) == 0 or len(self.category_id) > MAX_REGISTRY_IDENTIFIER_LEN:
            raise ValueError(f"Invalid category_id length: {self.category_id!r}")
        if self.domain != "human_edible":
            raise ValueError("CategoryRegistry holds human_edible categories only.")
        for tag in self.included_canonical_tags:
            if tag in IGNORED_BROAD_PARENTS_V2:
                raise ValueError(
                    f"Broad root tag {tag!r} cannot be registered in {self.category_id!r}."
                )
        if not self.included_canonical_tags:
            raise ValueError(f"Category {self.category_id!r} must include at least one tag.")
        if self.status in ("approved", "provisional_launch"):
            if self.profile_id is None or self.required_basis is None:
                raise ValueError(
                    f"Active category {self.category_id!r} requires profile_id and required_basis."
                )
            if not self.allowed_tag_sources:
                raise ValueError(
                    f"Active category {self.category_id!r} requires allowed_tag_sources."
                )
        if self.status == "approved" and (
            self.scientific_approval_ref is None or not self.scientific_approval_ref.strip()
        ):
            raise ValueError(
                f"Approved category {self.category_id!r} requires scientific_approval_ref."
            )
        if self.status == "provisional_launch":
            if self.scientific_approval_ref is not None:
                raise ValueError(
                    f"Provisional category {self.category_id!r} cannot set scientific_approval_ref."
                )
            if self.provisional_policy_ref is None or not self.provisional_policy_ref.strip():
                raise ValueError(
                    f"Provisional category {self.category_id!r} requires provisional_policy_ref."
                )
        if self.status == "policy_excluded" and (
            self.policy_exclusion_reason is None or not self.policy_exclusion_reason.strip()
        ):
            raise ValueError(
                f"Policy-excluded category {self.category_id!r} requires policy_exclusion_reason."
            )

    def to_hash_payload(self) -> dict[str, object]:
        """Serialize category definition canonically."""
        return {
            "allowed_tag_sources": sorted(self.allowed_tag_sources),
            "category_id": self.category_id,
            "domain": self.domain,
            "excluded_child_tags": sorted(self.excluded_child_tags),
            "included_canonical_tags": sorted(self.included_canonical_tags),
            "policy_exclusion_reason": self.policy_exclusion_reason,
            "profile_id": self.profile_id,
            "provisional_policy_ref": self.provisional_policy_ref,
            "rationale": self.rationale,
            "required_basis": self.required_basis,
            "scientific_approval_ref": self.scientific_approval_ref,
            "status": self.status,
        }


@dataclass(frozen=True, slots=True)
class CategoryResolutionResult:
    """Deterministic Gate 3 category matching outcome."""

    outcome: Literal[
        "resolved_approved",
        "resolved_provisional",
        "pending_scientific_review",
        "unsupported_category",
        "ambiguous_category",
    ]
    category: CategoryDefinition | None
    matched_tags: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class CategoryRegistrySnapshot:
    """Immutable hash-pinned Controlled Category Registry governing v2.0.0 routing."""

    registry_version: str
    categories: tuple[CategoryDefinition, ...]
    profile_registry: ProfileRegistrySnapshot
    leaf_parent_map: Mapping[str, tuple[str, ...]] = field(
        default_factory=lambda: LEAF_TO_CANONICAL_PARENT_TAGS_V2
    )
    by_id: Mapping[str, CategoryDefinition] = field(init=False)
    policy_exclusion_tags: frozenset[str] = field(init=False)
    all_excluded_child_tags: frozenset[str] = field(init=False)
    registry_hash: str = field(init=False)

    def __post_init__(self) -> None:
        seen: dict[str, CategoryDefinition] = {}
        excluded_tags: set[str] = set()
        excluded_children: set[str] = set()
        for cat in self.categories:
            if cat.category_id in seen:
                raise ValueError(f"Duplicate category_id in registry: {cat.category_id!r}")
            if cat.status in ("approved", "provisional_launch"):
                if cat.profile_id is None:
                    raise ValueError(f"Active category {cat.category_id!r} missing profile_id.")
                prof = self.profile_registry.get(cat.profile_id)
                if prof is None:
                    raise ValueError(
                        f"Active category {cat.category_id!r} references missing "
                        f"profile {cat.profile_id!r}."
                    )
                if cat.status == "approved" and prof.calibration_status != "approved":
                    raise ValueError(
                        f"Approved category {cat.category_id!r} cannot reference unapproved "
                        f"profile {cat.profile_id!r}."
                    )
                if cat.status == "provisional_launch" and prof.calibration_status not in (
                    "provisional_launch",
                    "approved",
                ):
                    raise ValueError(
                        f"Provisional category {cat.category_id!r} cannot reference "
                        f"uncalibrated profile {cat.profile_id!r}."
                    )
                if prof.basis != cat.required_basis:
                    raise ValueError(
                        f"Category {cat.category_id!r} basis {cat.required_basis!r} mismatches "
                        f"profile basis {prof.basis!r}."
                    )
            if cat.status == "policy_excluded":
                excluded_tags.update(cat.included_canonical_tags)
            excluded_children.update(cat.excluded_child_tags)
            seen[cat.category_id] = cat

        frozen_leaf_map = MappingProxyType(
            {k: tuple(v) for k, v in sorted(self.leaf_parent_map.items())}
        )
        object.__setattr__(self, "leaf_parent_map", frozen_leaf_map)
        object.__setattr__(self, "by_id", MappingProxyType(seen))
        object.__setattr__(self, "policy_exclusion_tags", frozenset(excluded_tags))
        object.__setattr__(self, "all_excluded_child_tags", frozenset(excluded_children))
        payload = {
            "categories": [seen[k].to_hash_payload() for k in sorted(seen.keys())],
            "leaf_parent_map": {k: list(v) for k, v in frozen_leaf_map.items()},
            "profile_registry_hash": self.profile_registry.profile_registry_hash,
            "registry_version": self.registry_version,
        }
        object.__setattr__(self, "registry_hash", sha256_canonical(payload))

    def approved_categories(self) -> tuple[CategoryDefinition, ...]:
        """Return only independently expert-approved human-edible categories."""
        return tuple(c for c in self.categories if c.status == "approved")

    def provisional_categories(self) -> tuple[CategoryDefinition, ...]:
        """Return Wave-1 provisional launch categories active under OWL policy."""
        return tuple(c for c in self.categories if c.status == "provisional_launch")

    def active_categories(self) -> tuple[CategoryDefinition, ...]:
        """Return all categories currently eligible for scoring (approved or provisional)."""
        return tuple(c for c in self.categories if c.status in ("approved", "provisional_launch"))

    def find_policy_exclusions(
        self, normalized_tags: set[str] | tuple[str, ...]
    ) -> tuple[str, ...]:
        """Match tags against registry-defined policy_excluded entries (human-edible)."""
        hits = sorted(set(normalized_tags) & self.policy_exclusion_tags)
        return tuple(hits)

    def resolve_category(
        self,
        tags_sources_canonical: Mapping[str, tuple[str, ...]],
    ) -> CategoryResolutionResult:
        """Resolve an attributed tag map deterministically without guessing unsupported entries."""
        active_matches: list[tuple[CategoryDefinition, str]] = []
        pending_matches: list[tuple[CategoryDefinition, str]] = []
        # Check active entries against their own allowed_tag_sources; check
        # scientific_review / draft entries across recognized contributor/label buckets.
        pending_sources = frozenset(
            {
                "accepted_user",
                "accepted_packager",
                "accepted_property",
                "recognized_manufacturer",
                "inferred_packaging",
            }
        )

        raw_tags_all = set(tags_sources_canonical.keys())
        effective_tags: dict[str, set[str]] = {}
        for tag, sources in sorted(tags_sources_canonical.items()):
            if tag in IGNORED_BROAD_PARENTS_V2:
                continue
            effective_tags.setdefault(tag, set()).update(sources)
            if tag not in self.policy_exclusion_tags and tag not in self.all_excluded_child_tags:
                for parent in self.leaf_parent_map.get(tag, ()):
                    if parent not in IGNORED_BROAD_PARENTS_V2:
                        effective_tags.setdefault(parent, set()).update(sources)

        for cat in self.categories:
            if cat.status in ("policy_excluded", "deprecated"):
                continue
            if raw_tags_all & cat.excluded_child_tags:
                continue
            is_active = cat.status in ("approved", "provisional_launch")
            allowed = cat.allowed_tag_sources if is_active else pending_sources
            for tag, sources in sorted(effective_tags.items()):
                if tag in IGNORED_BROAD_PARENTS_V2 or tag in cat.excluded_child_tags:
                    continue
                if tag not in cat.included_canonical_tags:
                    continue
                if not any(src in allowed for src in sources):
                    continue
                if is_active:
                    active_matches.append((cat, tag))
                else:
                    pending_matches.append((cat, tag))

        if active_matches:
            distinct_profiles = {(cat.profile_id, cat.required_basis) for cat, _ in active_matches}
            matched_tags = tuple(sorted({tag for _, tag in active_matches}))
            if len(distinct_profiles) > 1:
                return CategoryResolutionResult(
                    outcome="ambiguous_category",
                    category=None,
                    matched_tags=matched_tags,
                )
            chosen = sorted((cat for cat, _ in active_matches), key=lambda c: c.category_id)[0]
            outcome: Literal["resolved_approved", "resolved_provisional"] = (
                "resolved_approved"
                if all(c.status == "approved" for c, _ in active_matches)
                else "resolved_provisional"
            )
            return CategoryResolutionResult(
                outcome=outcome,
                category=chosen,
                matched_tags=matched_tags,
            )

        if pending_matches:
            matched_tags = tuple(sorted({tag for _, tag in pending_matches}))
            distinct_cats = sorted(
                {cat.category_id: cat for cat, _ in pending_matches}.values(),
                key=lambda c: c.category_id,
            )
            return CategoryResolutionResult(
                outcome="pending_scientific_review",
                category=distinct_cats[0] if len(distinct_cats) == 1 else None,
                matched_tags=matched_tags,
            )

        return CategoryResolutionResult(
            outcome="unsupported_category",
            category=None,
            matched_tags=(),
        )


def validate_registry_identifier_limits(registry: CategoryRegistrySnapshot) -> None:
    """Enforce <= 64 character bounds matching planned schema column limits."""
    for reason in get_args(WithholdingReasonV2):
        if len(reason) > MAX_REGISTRY_IDENTIFIER_LEN:
            raise ValueError(f"WithholdingReasonV2 exceeds 64 chars: {reason!r}")
    for sugar_basis in get_args(SugarBasisV2):
        if len(sugar_basis) > MAX_REGISTRY_IDENTIFIER_LEN:
            raise ValueError(f"SugarBasisV2 exceeds 64 chars: {sugar_basis!r}")
    for domain in get_args(ProductDomain):
        if len(domain) > 32:
            raise ValueError(f"ProductDomain exceeds 32 chars: {domain!r}")
    for cat in registry.categories:
        if len(cat.category_id) > MAX_REGISTRY_IDENTIFIER_LEN:
            raise ValueError(f"category_id exceeds 64 chars: {cat.category_id!r}")
    for prof in registry.profile_registry.profiles:
        if len(prof.profile_id) > MAX_REGISTRY_IDENTIFIER_LEN:
            raise ValueError(f"profile_id exceeds 64 chars: {prof.profile_id!r}")


_OWL_PROVISIONAL_SCALE_V2 = ScoreScaleSpec(
    scale_id="owl_0_100_v2_provisional",
    n_max=40,
    p_max=10,
    span=Decimal("50"),
    min_score=Decimal("0.00"),
    max_score=Decimal("100.00"),
    quantize_step=Decimal("0.01"),
    grade_bands=(
        ("A", Decimal("80.00")),
        ("B", Decimal("60.00")),
        ("C", Decimal("40.00")),
        ("D", Decimal("20.00")),
        ("E", Decimal("0.00")),
    ),
)

_PROVISIONAL_DERIVED_SPECS_V2: dict[str, DerivedTargetSpec] = {
    "energy_kj": DerivedTargetSpec(
        target_key="energy_kj",
        expected_note="derived_from_energy_kcal",
        expected_upstream_key="energy_kcal",
        expected_upstream_unit="kcal",
        operation="multiply",
        factor=Decimal("4.184"),
    ),
    "sodium": DerivedTargetSpec(
        target_key="sodium",
        expected_note="derived_from_salt",
        expected_upstream_key="salt",
        expected_upstream_unit="g",
        operation="divide",
        factor=Decimal("2.5"),
    ),
}

_PROVISIONAL_ALLOWED_SOURCES_V2: frozenset[str] = frozenset(
    {
        "accepted_user",
        "accepted_packager",
        "accepted_property",
        "recognized_manufacturer",
        "inferred_packaging",
    }
)

# Production default registries contain ZERO independent-expert approved profiles (`approved_categories() == ()`),
# while activating Wave-1 `provisional_launch` categories governed under explicit OWL provisional policies.
DEFAULT_PROFILE_REGISTRY_V2 = ProfileRegistrySnapshot(
    registry_version=PROFILE_REGISTRY_VERSION_V2,
    profiles=(
        ProfileThresholdSpec(
            profile_id="general_solid_foods_100g",
            profile_version="v2.0.0-provisional-launch",
            basis="100g",
            calibration_status="provisional_launch",
            scientific_approval_ref=None,
            provisional_policy_ref="OWL-LAUNCH-2026-SCI-ABDF",
            scale_spec=_OWL_PROVISIONAL_SCALE_V2,
            energy_kj_tiers=tuple(Decimal(335 * i) for i in range(1, 11)),
            saturated_fat_tiers=tuple(Decimal(str(i)) for i in range(1, 11)),
            sodium_mg_tiers=tuple(Decimal(90 * i) for i in range(1, 11)),
            sugars_tiers=tuple(Decimal("2.5") * i for i in range(1, 11)),
            fiber_tiers=(
                Decimal("0.9"),
                Decimal("1.8"),
                Decimal("2.7"),
                Decimal("3.6"),
                Decimal("4.5"),
            ),
            proteins_tiers=(
                Decimal("1.6"),
                Decimal("3.2"),
                Decimal("4.8"),
                Decimal("6.4"),
                Decimal("8.0"),
            ),
            protein_cap_min_negative_points=11,
            max_score_interval_width=Decimal("10.00"),
            expected_units={
                "energy_kj": "kJ",
                "saturated_fat": "g",
                "added_sugars": "g",
                "sugars": "g",
                "sodium": "g",
                "fiber": "g",
                "proteins": "g",
            },
            derived_target_specs=_PROVISIONAL_DERIVED_SPECS_V2,
            requires_strict_zero_energy_macros=False,
            allows_bounded_total_sugars_interval=True,
            excludes_nns_beverages=False,
        ),
        ProfileThresholdSpec(
            profile_id="non_dairy_beverages_100ml",
            profile_version="v2.0.0-provisional-launch",
            basis="100ml",
            calibration_status="provisional_launch",
            scientific_approval_ref=None,
            provisional_policy_ref="OWL-LAUNCH-2026-SCI-ABDF",
            scale_spec=_OWL_PROVISIONAL_SCALE_V2,
            energy_kj_tiers=tuple(Decimal(30 * i) for i in range(1, 11)),
            saturated_fat_tiers=tuple(Decimal(str(i)) for i in range(1, 11)),
            sodium_mg_tiers=tuple(Decimal(90 * i) for i in range(1, 11)),
            sugars_tiers=tuple(Decimal(str(i)) for i in range(0, 10)),
            fiber_tiers=(
                Decimal("0.9"),
                Decimal("1.8"),
                Decimal("2.7"),
                Decimal("3.6"),
                Decimal("4.5"),
            ),
            proteins_tiers=(
                Decimal("1.2"),
                Decimal("1.6"),
                Decimal("2.0"),
                Decimal("2.4"),
                Decimal("2.8"),
            ),
            protein_cap_min_negative_points=11,
            max_score_interval_width=Decimal("10.00"),
            expected_units={
                "energy_kj": "kJ",
                "saturated_fat": "g",
                "added_sugars": "g",
                "sugars": "g",
                "sodium": "g",
                "fiber": "g",
                "proteins": "g",
            },
            derived_target_specs=_PROVISIONAL_DERIVED_SPECS_V2,
            requires_strict_zero_energy_macros=False,
            allows_bounded_total_sugars_interval=True,
            excludes_nns_beverages=True,
        ),
        ProfileThresholdSpec(
            profile_id="plain_drinking_water_100ml",
            profile_version="v2.0.0-provisional-launch",
            basis="100ml",
            calibration_status="provisional_launch",
            scientific_approval_ref=None,
            provisional_policy_ref="OWL-LAUNCH-2026-SCI-C",
            scale_spec=_OWL_PROVISIONAL_SCALE_V2,
            energy_kj_tiers=(),
            saturated_fat_tiers=(),
            sodium_mg_tiers=tuple(Decimal(90 * i) for i in range(1, 11)),
            sugars_tiers=(),
            fiber_tiers=(),
            proteins_tiers=(),
            protein_cap_min_negative_points=None,
            max_score_interval_width=Decimal("10.00"),
            expected_units={
                "energy_kj": "kJ",
                "saturated_fat": "g",
                "added_sugars": "g",
                "sugars": "g",
                "sodium": "g",
            },
            derived_target_specs=_PROVISIONAL_DERIVED_SPECS_V2,
            requires_strict_zero_energy_macros=True,
            allows_bounded_total_sugars_interval=False,
            excludes_nns_beverages=False,
        ),
    ),
)

DEFAULT_CATEGORY_REGISTRY_V2 = CategoryRegistrySnapshot(
    registry_version=CATEGORY_REGISTRY_VERSION_V2,
    profile_registry=DEFAULT_PROFILE_REGISTRY_V2,
    categories=(
        # Human-edible policy exclusions (NOT misclassified as non_food in Gate 0).
        CategoryDefinition(
            category_id="policy_excluded_infant_baby_foods",
            domain="human_edible",
            status="policy_excluded",
            profile_id=None,
            required_basis=None,
            included_canonical_tags=frozenset({"en:baby-foods", "en:infant-formulas"}),
            policy_exclusion_reason="infant_or_baby_nutrition_requires_specialized_clinical_rules",
            rationale="Infant/baby foods require dedicated clinical guidance.",
        ),
        CategoryDefinition(
            category_id="policy_excluded_medical_foods",
            domain="human_edible",
            status="policy_excluded",
            profile_id=None,
            required_basis=None,
            included_canonical_tags=frozenset({"en:medical-foods", "en:clinical-nutrition"}),
            policy_exclusion_reason="medical_foods_excluded_from_consumer_scoring",
            rationale="Medical nutrition requires clinician supervision.",
        ),
        CategoryDefinition(
            category_id="policy_excluded_alcoholic_beverages",
            domain="human_edible",
            status="policy_excluded",
            profile_id=None,
            required_basis=None,
            included_canonical_tags=frozenset({"en:alcoholic-beverages"}),
            policy_exclusion_reason="alcoholic_beverages_excluded_from_nutrition_scoring",
            rationale="Alcoholic beverages are outside general nutrition grading.",
        ),
        CategoryDefinition(
            category_id="policy_excluded_spices_herbs",
            domain="human_edible",
            status="policy_excluded",
            profile_id=None,
            required_basis=None,
            included_canonical_tags=frozenset({"en:spices", "en:herbs", "en:salt"}),
            policy_exclusion_reason="unprocessed_single_spices_herbs_salt_excluded",
            rationale="Single culinary spices, herbs, and salt are outside per-100g grading.",
        ),
        CategoryDefinition(
            category_id="policy_excluded_meal_kits",
            domain="human_edible",
            status="policy_excluded",
            profile_id=None,
            required_basis=None,
            included_canonical_tags=frozenset({"en:meal-kits"}),
            policy_exclusion_reason="multi_component_meal_kits_excluded",
            rationale="Composite multi-component kits lack single-matrix comparability.",
        ),
        # Wave-1 provisional launch categories (`status="provisional_launch"`).
        CategoryDefinition(
            category_id="provisional_staple_solids_100g",
            domain="human_edible",
            status="provisional_launch",
            profile_id="general_solid_foods_100g",
            required_basis="100g",
            included_canonical_tags=frozenset(
                {
                    "en:breads",
                    "en:sliced-breads",
                    "en:packaged-breads",
                    "en:toasted-bread-rolls",
                    "en:breakfast-cereals",
                    "en:pastas",
                    "en:rices",
                    "en:flours",
                    "en:crackers",
                    "en:savory-snacks",
                    "en:canned-vegetables",
                    "en:legumes",
                }
            ),
            excluded_child_tags=frozenset(
                {
                    "en:prepared-meals",
                    "en:soups",
                    "en:meats",
                    "en:seafood",
                    "en:meat-alternatives",
                    "en:sauces",
                    "en:condiments",
                    "en:pasta-sauces",
                    "en:pasta-dishes",
                }
            ),
            allowed_tag_sources=_PROVISIONAL_ALLOWED_SOURCES_V2,
            provisional_policy_ref="OWL-LAUNCH-2026-SCI-DE",
            rationale=(
                "Provisional launch staple solid categories (SCI-A/B/D/E) excluding "
                "high-risk meats, prepared meals, soups, sauces, and condiments."
            ),
        ),
        CategoryDefinition(
            category_id="provisional_non_dairy_beverages_100ml",
            domain="human_edible",
            status="provisional_launch",
            profile_id="non_dairy_beverages_100ml",
            required_basis="100ml",
            included_canonical_tags=frozenset(
                {
                    "en:sodas",
                    "en:cola-drinks",
                    "en:energy-drinks",
                    "en:sports-drinks",
                    "en:iced-teas",
                }
            ),
            allowed_tag_sources=_PROVISIONAL_ALLOWED_SOURCES_V2,
            provisional_policy_ref="OWL-LAUNCH-2026-SCI-DE",
            rationale=(
                "Provisional launch non-dairy sugar-sweetened beverage categories; "
                "diet/NNS beverages are explicitly withheld as non_nutritive_sweeteners_not_scored."
            ),
        ),
        CategoryDefinition(
            category_id="provisional_plain_drinking_waters_100ml",
            domain="human_edible",
            status="provisional_launch",
            profile_id="plain_drinking_water_100ml",
            required_basis="100ml",
            included_canonical_tags=frozenset(
                {
                    "en:waters",
                    "en:mineral-waters",
                    "en:sparkling-waters",
                    "en:spring-waters",
                    "en:natural-mineral-waters",
                    "en:carbonated-waters",
                    "en:carbonated-mineral-waters",
                }
            ),
            excluded_child_tags=frozenset(
                {
                    "en:flavored-waters",
                    "en:sweetened-beverages",
                    "en:artificially-sweetened-beverages",
                }
            ),
            allowed_tag_sources=_PROVISIONAL_ALLOWED_SOURCES_V2,
            provisional_policy_ref="OWL-LAUNCH-2026-SCI-C",
            rationale=(
                "Provisional launch plain drinking & mineral waters evaluated at OWL formula "
                "80.00/A anchor with sodium deduction above 90 mg/100ml."
            ),
        ),
        # Pending independent nutrition-expert scientific review (never scored in launch v2.0.0).
        CategoryDefinition(
            category_id="candidate_bouillons_and_compound_seasonings",
            domain="human_edible",
            status="scientific_review",
            profile_id=None,
            required_basis=None,
            included_canonical_tags=frozenset(
                {"en:seasonings", "en:bouillons", "en:broths", "en:stocks"}
            ),
            rationale=(
                "Composite seasoning mixes, bouillons, and stocks require expert review for "
                "reconstitution vs dry-basis comparability."
            ),
        ),
        CategoryDefinition(
            category_id="candidate_unapproved_solids_and_condiments",
            domain="human_edible",
            status="scientific_review",
            profile_id=None,
            required_basis="100g",
            included_canonical_tags=frozenset(
                {
                    "en:prepared-meals",
                    "en:soups",
                    "en:meats",
                    "en:seafood",
                    "en:meat-alternatives",
                    "en:sauces",
                    "en:condiments",
                    "en:pasta-sauces",
                    "en:pasta-dishes",
                }
            ),
            rationale=(
                "Red/processed meats, prepared meals, soups, sauces, and condiments remain "
                "withheld pending specialized expert calibration."
            ),
        ),
        CategoryDefinition(
            category_id="candidate_dairy_milks_and_yogurts",
            domain="human_edible",
            status="scientific_review",
            profile_id=None,
            required_basis=None,
            included_canonical_tags=frozenset(
                {
                    "en:dairies",
                    "en:milks",
                    "en:dairy-drinks",
                    "en:plant-based-milks",
                    "en:yogurts",
                    "en:cheeses",
                    "en:dairy-desserts",
                    "en:ice-creams",
                }
            ),
            rationale="Pending Phase 2B calcium/saturated-fat/protein-cap calibration.",
        ),
        CategoryDefinition(
            category_id="candidate_fats_oils_nuts_sweets_juices",
            domain="human_edible",
            status="scientific_review",
            profile_id=None,
            required_basis=None,
            included_canonical_tags=frozenset(
                {
                    "en:fats",
                    "en:vegetable-oils",
                    "en:butters",
                    "en:margarines",
                    "en:nuts",
                    "en:seeds",
                    "en:nut-butters",
                    "en:fruit-juices",
                    "en:vegetable-juices",
                    "en:fruit-nectars",
                    "en:smoothies",
                    "en:dried-fruits",
                    "en:compotes",
                    "en:jams",
                    "en:honeys",
                    "en:syrups",
                    "en:confectioneries",
                    "en:chocolates",
                    "en:candies",
                    "en:biscuits-and-cakes",
                    "en:pastries",
                }
            ),
            rationale="Excluded in v1.x; pending category-specific scientific calibration.",
        ),
    ),
)

validate_registry_identifier_limits(DEFAULT_CATEGORY_REGISTRY_V2)
