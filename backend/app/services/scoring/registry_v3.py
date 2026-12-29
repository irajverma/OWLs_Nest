"""Controlled Category Registry and ProfileThresholdSpec for OWL's Nest v3.0.0.

Implements approved provisional engineering parameters for Wave-1 available-data scoring:
- alpha = 0.30, r_anchor = 0.90 (conservative shrinkage on missing negative weight)
- cap_on_observed = True (protein cap triggered by observed negative risk density >= 11/40)
- Minimum evidence floor: >= 2/4 negative dimensions AND >= 3/6 core dimensions + mandatory category anchors
- No Grade A (>= 80.00) permitted when negative nutrient coverage is incomplete (< 4/4)
- Deferred categories (dairy milk beverages, cheeses, oils/nuts/seeds, dry spices/bouillons, sauces/condiments)
  stay non-scoreable (`policy_excluded` or `scientific_review`).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from decimal import Decimal
from types import MappingProxyType
from typing import TYPE_CHECKING, Literal, get_args

from app.services.scoring.categories_v3_hierarchy import (
    CATEGORIES_GOVERNED_ANCESTORS_V3,
    CATEGORIES_HIERARCHY_HASH_V3,
)
from app.services.scoring.hashing import sha256_canonical
from app.services.scoring.registry_v2 import (
    _OWL_PROVISIONAL_SCALE_V2,
    _PROVISIONAL_ALLOWED_SOURCES_V2,
    _PROVISIONAL_DERIVED_SPECS_V2,
    MAX_REGISTRY_IDENTIFIER_LEN,
    DerivedTargetSpec,
    ScoreScaleSpec,
)
from app.services.scoring.taxonomy_v3 import (
    IGNORED_BROAD_PARENTS_V3,
    LEAF_TO_CANONICAL_PARENT_TAGS_V3,
)
from app.services.scoring.types import (
    CATEGORY_REGISTRY_VERSION_V3,
    PROFILE_IDENTIFIER_REGEX_V3,
    PROFILE_REGISTRY_VERSION_V3,
    ActiveBasis,
    EngineFamilyV3,
    RegistryEntryStatus,
    SugarBasisV3,
    WithholdingReasonV3,
)

if TYPE_CHECKING:
    from collections.abc import Iterable, Mapping


@dataclass(frozen=True, slots=True)
class ProfileThresholdSpecV3:
    """Immutable scoring thresholds and available-data parameters for one profile."""

    profile_id: str
    profile_version: str
    basis: ActiveBasis
    calibration_status: RegistryEntryStatus
    scientific_approval_ref: str | None
    scale_spec: ScoreScaleSpec
    energy_kj_tiers: tuple[Decimal, ...]
    saturated_fat_tiers: tuple[Decimal, ...]
    sodium_mg_tiers: tuple[Decimal, ...]
    sugars_tiers: tuple[Decimal, ...]
    fiber_tiers: tuple[Decimal, ...]
    proteins_tiers: tuple[Decimal, ...]
    protein_cap_min_negative_points: int | None
    engine_family: EngineFamilyV3 = "solid_core"
    profile_display_label: str = "Packaged food"
    shrinkage_alpha: Decimal = Decimal("0.30")
    shrinkage_anchor: Decimal = Decimal("0.90")
    cap_on_observed: bool = True
    min_negative_dimensions: int = 2
    min_total_dimensions: int = 3
    forbid_grade_a_when_partial_negative: bool = True
    partial_negative_max_score: Decimal = Decimal("79.99")
    expected_units: Mapping[str, str] = field(default_factory=dict)
    derived_target_specs: Mapping[str, DerivedTargetSpec] = field(default_factory=dict)
    requires_strict_zero_energy_macros: bool = False
    allows_total_sugars_fallback: bool = True
    requires_total_sugars_metric: bool = False
    distinguishes_intrinsic_fruit_sugars: bool = False
    allows_zero_macro_upper_bound: bool = True
    excludes_nns_beverages: bool = False
    non_applicable_fiber: bool = False
    nns_penalty_points: Decimal | None = None
    policy_max_score_override: Decimal | None = None
    policy_cap_warning: str | None = None
    applies_plain_dairy_lactose_attenuation: bool = False
    max_lactose_attenuation_g: Decimal = Decimal("4.8")
    requires_as_prepared_input_set: bool = False
    zero_positive_points: bool = False
    excludes_protein_bonus: bool = False
    saturated_fat_ratio_tiers: tuple[Decimal, ...] = ()
    saturated_fat_energy_kj_tiers: tuple[Decimal, ...] = ()
    provisional_policy_ref: str | None = None

    def __post_init__(self) -> None:
        if len(self.profile_id) == 0 or len(self.profile_id) > MAX_REGISTRY_IDENTIFIER_LEN:
            raise ValueError(f"Invalid profile_id length: {self.profile_id!r}")
        if not PROFILE_IDENTIFIER_REGEX_V3.fullmatch(self.profile_id):
            raise ValueError(f"Invalid governed profile_id format: {self.profile_id!r}")
        if self.calibration_status == "approved" and (
            self.scientific_approval_ref is None or not self.scientific_approval_ref.strip()
        ):
            raise ValueError(
                f"Approved profile {self.profile_id!r} requires scientific_approval_ref."
            )
        if self.calibration_status == "provisional_launch":
            if self.scientific_approval_ref is not None:
                raise ValueError(
                    f"Provisional profile {self.profile_id!r} cannot set scientific_approval_ref."
                )
            if self.provisional_policy_ref is None or not self.provisional_policy_ref.strip():
                raise ValueError(
                    f"Provisional profile {self.profile_id!r} requires provisional_policy_ref."
                )
        object.__setattr__(self, "expected_units", MappingProxyType(dict(self.expected_units)))
        object.__setattr__(
            self, "derived_target_specs", MappingProxyType(dict(self.derived_target_specs))
        )

    def to_hash_payload(self) -> dict[str, object]:
        """Serialize profile rules canonically for profile_registry_hash."""
        return {
            "allows_total_sugars_fallback": self.allows_total_sugars_fallback,
            "allows_zero_macro_upper_bound": self.allows_zero_macro_upper_bound,
            "applies_plain_dairy_lactose_attenuation": self.applies_plain_dairy_lactose_attenuation,
            "basis": self.basis,
            "calibration_status": self.calibration_status,
            "cap_on_observed": self.cap_on_observed,
            "derived_target_specs": {
                k: v.to_hash_payload() for k, v in sorted(self.derived_target_specs.items())
            },
            "distinguishes_intrinsic_fruit_sugars": self.distinguishes_intrinsic_fruit_sugars,
            "energy_kj_tiers": [str(x) for x in self.energy_kj_tiers],
            "engine_family": self.engine_family,
            "excludes_nns_beverages": self.excludes_nns_beverages,
            "excludes_protein_bonus": self.excludes_protein_bonus,
            "expected_units": {k: self.expected_units[k] for k in sorted(self.expected_units)},
            "fiber_tiers": [str(x) for x in self.fiber_tiers],
            "forbid_grade_a_when_partial_negative": self.forbid_grade_a_when_partial_negative,
            "max_lactose_attenuation_g": str(self.max_lactose_attenuation_g),
            "min_negative_dimensions": self.min_negative_dimensions,
            "min_total_dimensions": self.min_total_dimensions,
            "nns_penalty_points": (
                str(self.nns_penalty_points) if self.nns_penalty_points is not None else None
            ),
            "non_applicable_fiber": self.non_applicable_fiber,
            "partial_negative_max_score": str(self.partial_negative_max_score),
            "policy_cap_warning": self.policy_cap_warning,
            "policy_max_score_override": (
                str(self.policy_max_score_override)
                if self.policy_max_score_override is not None
                else None
            ),
            "profile_display_label": self.profile_display_label,
            "profile_id": self.profile_id,
            "profile_version": self.profile_version,
            "protein_cap_min_negative_points": self.protein_cap_min_negative_points,
            "proteins_tiers": [str(x) for x in self.proteins_tiers],
            "provisional_policy_ref": self.provisional_policy_ref,
            "requires_as_prepared_input_set": self.requires_as_prepared_input_set,
            "requires_strict_zero_energy_macros": self.requires_strict_zero_energy_macros,
            "requires_total_sugars_metric": self.requires_total_sugars_metric,
            "saturated_fat_energy_kj_tiers": [str(x) for x in self.saturated_fat_energy_kj_tiers],
            "saturated_fat_ratio_tiers": [str(x) for x in self.saturated_fat_ratio_tiers],
            "saturated_fat_tiers": [str(x) for x in self.saturated_fat_tiers],
            "scale_spec": self.scale_spec.to_hash_payload(),
            "scientific_approval_ref": self.scientific_approval_ref,
            "shrinkage_alpha": str(self.shrinkage_alpha),
            "shrinkage_anchor": str(self.shrinkage_anchor),
            "sodium_mg_tiers": [str(x) for x in self.sodium_mg_tiers],
            "sugars_tiers": [str(x) for x in self.sugars_tiers],
            "zero_positive_points": self.zero_positive_points,
        }


@dataclass(frozen=True, slots=True)
class ProfileRegistrySnapshotV3:
    """Immutable snapshot of parameterized v3.0.0 scoring profiles."""

    registry_version: str
    profiles: tuple[ProfileThresholdSpecV3, ...]
    by_id: Mapping[str, ProfileThresholdSpecV3] = field(init=False)
    profile_registry_hash: str = field(init=False)

    def __post_init__(self) -> None:
        seen: dict[str, ProfileThresholdSpecV3] = {}
        for spec in self.profiles:
            if spec.profile_id in seen:
                raise ValueError(f"Duplicate profile_id in v3 registry: {spec.profile_id!r}")
            seen[spec.profile_id] = spec
        object.__setattr__(self, "by_id", MappingProxyType(seen))
        payload = {
            "profiles": [seen[k].to_hash_payload() for k in sorted(seen.keys())],
            "registry_version": self.registry_version,
        }
        object.__setattr__(self, "profile_registry_hash", sha256_canonical(payload))

    def get(self, profile_id: str) -> ProfileThresholdSpecV3 | None:
        """Look up a v3 profile specification by identifier."""
        return self.by_id.get(profile_id)


@dataclass(frozen=True, slots=True)
class CategoryDefinitionV3:
    """Controlled registry entry with mandatory risk anchors for v3.0.0 routing."""

    category_id: str
    domain: Literal["human_edible"]
    status: RegistryEntryStatus
    profile_id: str | None
    required_basis: ActiveBasis | None
    included_canonical_tags: frozenset[str]
    mandatory_negative_keys: tuple[str, ...] = ()
    excluded_child_tags: frozenset[str] = field(default_factory=frozenset)
    allowed_tag_sources: frozenset[str] = field(default_factory=frozenset)
    allows_v3_legacy_categories: bool = True
    specificity_priority: int = 10
    alternate_basis_profile_ids: Mapping[ActiveBasis, str] = field(default_factory=dict)
    policy_exclusion_reason: str | None = None
    scientific_approval_ref: str | None = None
    provisional_policy_ref: str | None = None
    rationale: str = ""

    def __post_init__(self) -> None:
        object.__setattr__(
            self,
            "alternate_basis_profile_ids",
            MappingProxyType(dict(self.alternate_basis_profile_ids)),
        )
        if len(self.category_id) == 0 or len(self.category_id) > MAX_REGISTRY_IDENTIFIER_LEN:
            raise ValueError(f"Invalid category_id length: {self.category_id!r}")
        if self.domain != "human_edible":
            raise ValueError("CategoryRegistryV3 holds human_edible categories only.")
        for tag in self.included_canonical_tags:
            if tag in IGNORED_BROAD_PARENTS_V3:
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
        """Serialize v3 category definition canonically."""
        return {
            "allowed_tag_sources": sorted(self.allowed_tag_sources),
            "allows_v3_legacy_categories": self.allows_v3_legacy_categories,
            "alternate_basis_profile_ids": {
                k: self.alternate_basis_profile_ids[k]
                for k in sorted(self.alternate_basis_profile_ids.keys())
            },
            "category_id": self.category_id,
            "domain": self.domain,
            "excluded_child_tags": sorted(self.excluded_child_tags),
            "included_canonical_tags": sorted(self.included_canonical_tags),
            "mandatory_negative_keys": list(self.mandatory_negative_keys),
            "policy_exclusion_reason": self.policy_exclusion_reason,
            "profile_id": self.profile_id,
            "provisional_policy_ref": self.provisional_policy_ref,
            "rationale": self.rationale,
            "required_basis": self.required_basis,
            "scientific_approval_ref": self.scientific_approval_ref,
            "specificity_priority": self.specificity_priority,
            "status": self.status,
        }


@dataclass(frozen=True, slots=True)
class CategoryResolutionV3:
    """Deterministic Gate 3 routing decision from CategoryRegistrySnapshotV3."""

    matched: bool
    category_id: str | None
    category_status: RegistryEntryStatus | None
    profile_id: str | None
    engine_family: EngineFamilyV3 | None
    required_basis: ActiveBasis | None
    mandatory_negative_keys: tuple[str, ...]
    withholding_reason: WithholdingReasonV3 | None
    matched_tags: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class CategoryRegistrySnapshotV3:
    """Immutable controlled category registry governing v3.0.0 profile routing."""

    registry_version: str
    profile_registry: ProfileRegistrySnapshotV3
    categories: tuple[CategoryDefinitionV3, ...]
    leaf_to_parent_map: Mapping[str, tuple[str, ...]] = field(
        default_factory=lambda: LEAF_TO_CANONICAL_PARENT_TAGS_V3
    )
    hierarchy_ancestors: Mapping[str, tuple[str, ...]] = field(
        default_factory=lambda: CATEGORIES_GOVERNED_ANCESTORS_V3
    )
    hierarchy_hash: str = CATEGORIES_HIERARCHY_HASH_V3
    by_id: Mapping[str, CategoryDefinitionV3] = field(init=False)
    registry_hash: str = field(init=False)

    def __post_init__(self) -> None:
        seen: dict[str, CategoryDefinitionV3] = {}
        for cat in self.categories:
            if cat.category_id in seen:
                raise ValueError(f"Duplicate category_id in v3 registry: {cat.category_id!r}")
            if cat.profile_id is not None and self.profile_registry.get(cat.profile_id) is None:
                raise ValueError(
                    f"Category {cat.category_id!r} references missing profile {cat.profile_id!r}."
                )
            seen[cat.category_id] = cat
        object.__setattr__(self, "by_id", MappingProxyType(seen))
        object.__setattr__(
            self,
            "leaf_to_parent_map",
            MappingProxyType({k: tuple(v) for k, v in self.leaf_to_parent_map.items()}),
        )
        object.__setattr__(
            self,
            "hierarchy_ancestors",
            MappingProxyType(self.hierarchy_ancestors),
        )
        payload = {
            "categories": [seen[k].to_hash_payload() for k in sorted(seen.keys())],
            "hierarchy_hash": self.hierarchy_hash,
            "leaf_to_parent_map": {
                k: list(self.leaf_to_parent_map[k]) for k in sorted(self.leaf_to_parent_map.keys())
            },
            "profile_registry_hash": self.profile_registry.profile_registry_hash,
            "registry_version": self.registry_version,
        }
        object.__setattr__(self, "registry_hash", sha256_canonical(payload))

    def get(self, category_id: str) -> CategoryDefinitionV3 | None:
        """Look up a category entry by ID."""
        return self.by_id.get(category_id)

    def approved_categories(self) -> tuple[CategoryDefinitionV3, ...]:
        """Return categories bearing independent nutrition-expert sign-off."""
        return tuple(cat for cat in self.categories if cat.status == "approved")

    def resolve(
        self,
        *,
        normalized_categories_tags: tuple[str, ...],
        tags_sources_canonical: Mapping[str, tuple[str, ...]],
        source_api_version: str = "v3.6",
        available_bases: Iterable[ActiveBasis] = (),
    ) -> CategoryResolutionV3:
        """Resolve canonical product tags against registry entries fail-closed."""
        direct_candidates = [
            tag for tag in normalized_categories_tags if tag not in IGNORED_BROAD_PARENTS_V3
        ]
        # Expand every non-broad tag deterministically through compiled OFF hierarchy + synonym overrides
        expanded_pairs: list[tuple[str, str]] = []
        seen_expanded: set[tuple[str, str]] = set()
        for raw_tag in direct_candidates:
            expanded = (
                raw_tag,
                *self.hierarchy_ancestors.get(raw_tag, ()),
                *self.leaf_to_parent_map.get(raw_tag, ()),
            )
            for resolved_tag in expanded:
                if resolved_tag in IGNORED_BROAD_PARENTS_V3:
                    continue
                pair = (raw_tag, resolved_tag)
                if pair not in seen_expanded:
                    seen_expanded.add(pair)
                    expanded_pairs.append(pair)

        # 1. Fail-closed human-edible policy exclusions & deferred categories always win if explicitly matched
        resolved_tags_only = {resolved for _, resolved in expanded_pairs}
        raw_tags_set = set(direct_candidates)

        excluded_matches: list[CategoryDefinitionV3] = []
        review_matches: list[CategoryDefinitionV3] = []
        for cat in self.categories:
            if not (cat.included_canonical_tags & resolved_tags_only):
                continue
            if cat.excluded_child_tags & (raw_tags_set | resolved_tags_only):
                continue
            if cat.status == "policy_excluded":
                excluded_matches.append(cat)
            elif cat.status in ("scientific_review", "draft", "deprecated"):
                review_matches.append(cat)

        if excluded_matches:
            chosen_exc = sorted(excluded_matches, key=lambda c: c.category_id)[0]
            return CategoryResolutionV3(
                matched=True,
                category_id=chosen_exc.category_id,
                category_status=chosen_exc.status,
                profile_id=None,
                engine_family=None,
                required_basis=None,
                mandatory_negative_keys=(),
                withholding_reason="excluded_human_category",
                matched_tags=tuple(sorted(chosen_exc.included_canonical_tags & resolved_tags_only)),
            )

        # Collect active category matches
        active_matches: list[tuple[CategoryDefinitionV3, set[str]]] = []
        has_unknown_provenance = False
        has_blocked_provenance = False

        for cat in self.categories:
            if cat.status not in ("approved", "provisional_launch"):
                continue
            if cat.excluded_child_tags & (raw_tags_set | resolved_tags_only):
                continue
            matching_pairs = [
                (orig, res) for orig, res in expanded_pairs if res in cat.included_canonical_tags
            ]
            if not matching_pairs:
                continue

            attributed_sources: set[str] = set()
            if source_api_version == "v3" and not tags_sources_canonical:
                if cat.allows_v3_legacy_categories:
                    attributed_sources.add("v3_legacy_categories")
            else:
                for orig_tag, res_tag in matching_pairs:
                    for key in (orig_tag, res_tag):
                        for cls in tags_sources_canonical.get(key, ()):
                            if cls in cat.allowed_tag_sources:
                                attributed_sources.add(cls)
                            elif cls == "unknown_source":
                                has_unknown_provenance = True
                            elif cls in ("inferred_rules", "inferred_ml"):
                                has_blocked_provenance = True

            if attributed_sources:
                active_matches.append((cat, {res for _, res in matching_pairs}))

        avail_bases_set = set(available_bases)

        def _finalize_active(
            chosen_cat: CategoryDefinitionV3,
            matched_tags: tuple[str, ...],
            mandatory_keys: tuple[str, ...],
        ) -> CategoryResolutionV3:
            chosen_basis = chosen_cat.required_basis
            chosen_profile_id = chosen_cat.profile_id
            if avail_bases_set and chosen_basis is not None and chosen_basis not in avail_bases_set:
                for alt_basis in ("100ml", "100g"):
                    alt_prof = chosen_cat.alternate_basis_profile_ids.get(alt_basis)  # type: ignore[arg-type]
                    if alt_basis in avail_bases_set and alt_prof is not None:
                        chosen_basis = alt_basis  # type: ignore[assignment]
                        chosen_profile_id = alt_prof
                        break
            prof = (
                self.profile_registry.get(chosen_profile_id)
                if chosen_profile_id is not None
                else None
            )
            return CategoryResolutionV3(
                matched=True,
                category_id=chosen_cat.category_id,
                category_status=chosen_cat.status,
                profile_id=chosen_profile_id,
                engine_family=prof.engine_family if prof is not None else None,
                required_basis=chosen_basis,
                mandatory_negative_keys=mandatory_keys,
                withholding_reason=None,
                matched_tags=matched_tags,
            )

        # If both a specific deferred category and an active parent matched, fail closed
        if review_matches and not active_matches:
            chosen_rev = sorted(review_matches, key=lambda c: c.category_id)[0]
            return CategoryResolutionV3(
                matched=True,
                category_id=chosen_rev.category_id,
                category_status=chosen_rev.status,
                profile_id=None,
                engine_family=None,
                required_basis=None,
                mandatory_negative_keys=(),
                withholding_reason="category_pending_scientific_review",
                matched_tags=tuple(sorted(chosen_rev.included_canonical_tags & resolved_tags_only)),
            )

        if len(active_matches) == 1 and not review_matches:
            chosen_cat, matched_res = active_matches[0]
            return _finalize_active(
                chosen_cat,
                tuple(sorted(matched_res)),
                chosen_cat.mandatory_negative_keys,
            )

        if len(active_matches) > 1:
            # Specificity hierarchy cleanly disambiguates narrow categories (e.g. bouillons vs soups,
            # sweeteners vs spreads, processed meats vs fresh meats, yogurt vs general dairy)
            # while equal-specificity conflicting categories (e.g. waters + fruit-juices) stay ambiguous.
            max_prio = max(c.specificity_priority for c, _ in active_matches)
            top_matches = [(c, m) for c, m in active_matches if c.specificity_priority == max_prio]
            if len(top_matches) == 1 and not review_matches:
                chosen_cat, matched_res = top_matches[0]
                return _finalize_active(
                    chosen_cat,
                    tuple(sorted(matched_res)),
                    chosen_cat.mandatory_negative_keys,
                )

            # Prefer non-generic snack/staple category when a specific solid category also matched
            specific_active = [
                (c, m) for c, m in top_matches if c.category_id != "provisional_savory_snacks_100g"
            ]
            if (
                len(specific_active) == 1
                and "en:snacks" in resolved_tags_only
                and not review_matches
            ):
                chosen_cat, matched_res = specific_active[0]
                return _finalize_active(
                    chosen_cat,
                    tuple(sorted(matched_res)),
                    chosen_cat.mandatory_negative_keys,
                )
            profiles = {c.profile_id for c, _ in top_matches}
            bases = {c.required_basis for c, _ in top_matches}
            if len(profiles) > 1 or len(bases) > 1 or review_matches:
                return CategoryResolutionV3(
                    matched=False,
                    category_id=None,
                    category_status=None,
                    profile_id=None,
                    engine_family=None,
                    required_basis=None,
                    mandatory_negative_keys=(),
                    withholding_reason="ambiguous_category",
                    matched_tags=tuple(sorted(resolved_tags_only)),
                )
            ordered = sorted(top_matches, key=lambda pair: pair[0].category_id)
            chosen_cat = ordered[0][0]
            union_mandatory = tuple(
                sorted({k for c, _ in ordered for k in c.mandatory_negative_keys})
            )
            return _finalize_active(
                chosen_cat,
                tuple(sorted({t for _, tags in ordered for t in tags})),
                union_mandatory,
            )

        if review_matches:
            chosen_rev = sorted(review_matches, key=lambda c: c.category_id)[0]
            return CategoryResolutionV3(
                matched=True,
                category_id=chosen_rev.category_id,
                category_status=chosen_rev.status,
                profile_id=None,
                engine_family=None,
                required_basis=None,
                mandatory_negative_keys=(),
                withholding_reason="category_pending_scientific_review",
                matched_tags=tuple(sorted(chosen_rev.included_canonical_tags & resolved_tags_only)),
            )

        if has_unknown_provenance:
            return CategoryResolutionV3(
                matched=False,
                category_id=None,
                category_status=None,
                profile_id=None,
                engine_family=None,
                required_basis=None,
                mandatory_negative_keys=(),
                withholding_reason="unknown_category_provenance_source",
                matched_tags=tuple(sorted(resolved_tags_only)),
            )
        if has_blocked_provenance:
            return CategoryResolutionV3(
                matched=False,
                category_id=None,
                category_status=None,
                profile_id=None,
                engine_family=None,
                required_basis=None,
                mandatory_negative_keys=(),
                withholding_reason="out_of_profile_coverage",
                matched_tags=tuple(sorted(resolved_tags_only)),
            )
        return CategoryResolutionV3(
            matched=False,
            category_id=None,
            category_status=None,
            profile_id=None,
            engine_family=None,
            required_basis=None,
            mandatory_negative_keys=(),
            withholding_reason="unsupported_category",
            matched_tags=tuple(sorted(resolved_tags_only)),
        )


_SOLID_ENERGY_TIERS = tuple(Decimal(335 * i) for i in range(1, 11))
_BEV_ENERGY_TIERS = tuple(Decimal(30 * i) for i in range(1, 11))
_SAT_FAT_TIERS = tuple(Decimal(str(i)) for i in range(1, 11))
_SODIUM_MG_TIERS = tuple(Decimal(90 * i) for i in range(1, 11))
_SOLID_SUGARS_TIERS = tuple(Decimal("2.5") * i for i in range(1, 11))
_BEV_SUGARS_TIERS = tuple(Decimal(str(i)) for i in range(0, 10))
_FIBER_TIERS = (
    Decimal("0.9"),
    Decimal("1.8"),
    Decimal("2.7"),
    Decimal("3.6"),
    Decimal("4.5"),
)
_SOLID_PROTEINS_TIERS = (
    Decimal("1.6"),
    Decimal("3.2"),
    Decimal("4.8"),
    Decimal("6.4"),
    Decimal("8.0"),
)
_BEV_PROTEINS_TIERS = (
    Decimal("1.2"),
    Decimal("1.6"),
    Decimal("2.0"),
    Decimal("2.4"),
    Decimal("2.8"),
)
_CORE_EXPECTED_UNITS = {
    "energy_kj": "kJ",
    "saturated_fat": "g",
    "added_sugars": "g",
    "sugars": "g",
    "sodium": "g",
    "fiber": "g",
    "proteins": "g",
}
_OIL_EXPECTED_UNITS = {
    **_CORE_EXPECTED_UNITS,
    "fat": "g",
}

# Lipid-only scale for pure oils & fats (0..24 negative points across energy/sat-fat +
# optional sugar/sodium, keeping OWL's 4/5 = 80.00 Grade A boundary and 20-point grade bands).
_OWL_FATS_OILS_SCALE_V3 = ScoreScaleSpec(
    scale_id="owl_fats_oils_v3",
    n_max=24,
    p_max=0,
    span=Decimal("30"),
    min_score=Decimal("0"),
    max_score=Decimal("100"),
    quantize_step=Decimal("0.01"),
    grade_bands=_OWL_PROVISIONAL_SCALE_V2.grade_bands,
)


DEFAULT_PROFILE_REGISTRY_V3 = ProfileRegistrySnapshotV3(
    registry_version=PROFILE_REGISTRY_VERSION_V3,
    profiles=(
        ProfileThresholdSpecV3(
            profile_id="general_solid_foods_100g",
            profile_version="v3.0.0-provisional-launch",
            basis="100g",
            calibration_status="provisional_launch",
            scientific_approval_ref=None,
            provisional_policy_ref="OWL-LAUNCH-2026-V3-PROVISIONAL",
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
            engine_family="solid_core",
            profile_display_label="Packaged food (per 100 g)",
            allows_total_sugars_fallback=True,
            requires_total_sugars_metric=False,
        ),
        ProfileThresholdSpecV3(
            profile_id="produce_fruit_solids_100g",
            profile_version="v3.0.0-provisional-launch",
            basis="100g",
            calibration_status="provisional_launch",
            scientific_approval_ref=None,
            provisional_policy_ref="OWL-LAUNCH-2026-V3-STAGE1",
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
            engine_family="solid_core",
            profile_display_label="Fruit & fruit prep (per 100 g)",
            allows_total_sugars_fallback=False,
            requires_total_sugars_metric=False,
            distinguishes_intrinsic_fruit_sugars=True,
        ),
        ProfileThresholdSpecV3(
            profile_id="non_dairy_beverages_100ml",
            profile_version="v3.0.0-provisional-launch",
            basis="100ml",
            calibration_status="provisional_launch",
            scientific_approval_ref=None,
            provisional_policy_ref="OWL-LAUNCH-2026-V3-PROVISIONAL",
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
            engine_family="beverage",
            profile_display_label="Drink (per 100 ml)",
            allows_total_sugars_fallback=True,
            requires_total_sugars_metric=False,
            excludes_nns_beverages=False,
            nns_penalty_points=Decimal("12"),
            policy_cap_warning="nns_penalty_applied",
        ),
        ProfileThresholdSpecV3(
            profile_id="non_dairy_beverages_100g",
            profile_version="v3.0.0-provisional-launch",
            basis="100g",
            calibration_status="provisional_launch",
            scientific_approval_ref=None,
            provisional_policy_ref="OWL-LAUNCH-2026-V3-PROVISIONAL",
            scale_spec=_OWL_PROVISIONAL_SCALE_V2,
            energy_kj_tiers=_BEV_ENERGY_TIERS,
            saturated_fat_tiers=_SAT_FAT_TIERS,
            sodium_mg_tiers=_SODIUM_MG_TIERS,
            sugars_tiers=_BEV_SUGARS_TIERS,
            fiber_tiers=_FIBER_TIERS,
            proteins_tiers=_BEV_PROTEINS_TIERS,
            protein_cap_min_negative_points=11,
            expected_units=_CORE_EXPECTED_UNITS,
            derived_target_specs=_PROVISIONAL_DERIVED_SPECS_V2,
            engine_family="beverage",
            profile_display_label="Drink (per 100 g declared)",
            allows_total_sugars_fallback=True,
            requires_total_sugars_metric=False,
            excludes_nns_beverages=False,
            nns_penalty_points=Decimal("12"),
            policy_cap_warning="nns_penalty_applied",
        ),
        ProfileThresholdSpecV3(
            profile_id="fruit_juices_100ml",
            profile_version="v3.0.0-provisional-launch",
            basis="100ml",
            calibration_status="provisional_launch",
            scientific_approval_ref=None,
            provisional_policy_ref="OWL-LAUNCH-2026-V3-PROVISIONAL",
            scale_spec=_OWL_PROVISIONAL_SCALE_V2,
            energy_kj_tiers=_BEV_ENERGY_TIERS,
            saturated_fat_tiers=_SAT_FAT_TIERS,
            sodium_mg_tiers=_SODIUM_MG_TIERS,
            sugars_tiers=_BEV_SUGARS_TIERS,
            fiber_tiers=_FIBER_TIERS,
            proteins_tiers=_BEV_PROTEINS_TIERS,
            protein_cap_min_negative_points=11,
            expected_units=_CORE_EXPECTED_UNITS,
            derived_target_specs=_PROVISIONAL_DERIVED_SPECS_V2,
            engine_family="beverage",
            profile_display_label="Juice (per 100 ml)",
            allows_total_sugars_fallback=False,
            requires_total_sugars_metric=True,
            excludes_nns_beverages=False,
            nns_penalty_points=Decimal("12"),
            policy_cap_warning="nns_penalty_applied",
        ),
        ProfileThresholdSpecV3(
            profile_id="fruit_juices_100g",
            profile_version="v3.0.0-provisional-launch",
            basis="100g",
            calibration_status="provisional_launch",
            scientific_approval_ref=None,
            provisional_policy_ref="OWL-LAUNCH-2026-V3-PROVISIONAL",
            scale_spec=_OWL_PROVISIONAL_SCALE_V2,
            energy_kj_tiers=_BEV_ENERGY_TIERS,
            saturated_fat_tiers=_SAT_FAT_TIERS,
            sodium_mg_tiers=_SODIUM_MG_TIERS,
            sugars_tiers=_BEV_SUGARS_TIERS,
            fiber_tiers=_FIBER_TIERS,
            proteins_tiers=_BEV_PROTEINS_TIERS,
            protein_cap_min_negative_points=11,
            expected_units=_CORE_EXPECTED_UNITS,
            derived_target_specs=_PROVISIONAL_DERIVED_SPECS_V2,
            engine_family="beverage",
            profile_display_label="Juice (per 100 g declared)",
            allows_total_sugars_fallback=False,
            requires_total_sugars_metric=True,
            excludes_nns_beverages=False,
            nns_penalty_points=Decimal("12"),
            policy_cap_warning="nns_penalty_applied",
        ),
        ProfileThresholdSpecV3(
            profile_id="plain_drinking_water_100ml",
            profile_version="v3.0.0-provisional-launch",
            basis="100ml",
            calibration_status="provisional_launch",
            scientific_approval_ref=None,
            provisional_policy_ref="OWL-LAUNCH-2026-V3-PROVISIONAL",
            scale_spec=_OWL_PROVISIONAL_SCALE_V2,
            energy_kj_tiers=(),
            saturated_fat_tiers=(),
            sodium_mg_tiers=_SODIUM_MG_TIERS,
            sugars_tiers=(),
            fiber_tiers=(),
            proteins_tiers=(),
            protein_cap_min_negative_points=None,
            min_negative_dimensions=1,
            min_total_dimensions=1,
            forbid_grade_a_when_partial_negative=False,
            expected_units={
                "energy_kj": "kJ",
                "saturated_fat": "g",
                "added_sugars": "g",
                "sugars": "g",
                "sodium": "g",
            },
            derived_target_specs=_PROVISIONAL_DERIVED_SPECS_V2,
            engine_family="beverage",
            profile_display_label="Plain drinking water",
            requires_strict_zero_energy_macros=True,
            allows_total_sugars_fallback=False,
            requires_total_sugars_metric=False,
        ),
        ProfileThresholdSpecV3(
            profile_id="plain_drinking_water_100g",
            profile_version="v3.0.0-provisional-launch",
            basis="100g",
            calibration_status="provisional_launch",
            scientific_approval_ref=None,
            provisional_policy_ref="OWL-LAUNCH-2026-V3-PROVISIONAL",
            scale_spec=_OWL_PROVISIONAL_SCALE_V2,
            energy_kj_tiers=(),
            saturated_fat_tiers=(),
            sodium_mg_tiers=_SODIUM_MG_TIERS,
            sugars_tiers=(),
            fiber_tiers=(),
            proteins_tiers=(),
            protein_cap_min_negative_points=None,
            min_negative_dimensions=1,
            min_total_dimensions=1,
            forbid_grade_a_when_partial_negative=False,
            expected_units={
                "energy_kj": "kJ",
                "saturated_fat": "g",
                "added_sugars": "g",
                "sugars": "g",
                "sodium": "g",
            },
            derived_target_specs=_PROVISIONAL_DERIVED_SPECS_V2,
            engine_family="beverage",
            profile_display_label="Plain drinking water (per 100 g declared)",
            requires_strict_zero_energy_macros=True,
            allows_total_sugars_fallback=False,
            requires_total_sugars_metric=False,
        ),
        ProfileThresholdSpecV3(
            profile_id="dairy_yogurts_100g",
            profile_version="v3.0.0-provisional-launch",
            basis="100g",
            calibration_status="provisional_launch",
            scientific_approval_ref=None,
            provisional_policy_ref="OWL-LAUNCH-2026-V3-PROVISIONAL",
            scale_spec=_OWL_PROVISIONAL_SCALE_V2,
            energy_kj_tiers=_SOLID_ENERGY_TIERS,
            saturated_fat_tiers=_SAT_FAT_TIERS,
            sodium_mg_tiers=_SODIUM_MG_TIERS,
            sugars_tiers=_SOLID_SUGARS_TIERS,
            fiber_tiers=_FIBER_TIERS,
            proteins_tiers=_SOLID_PROTEINS_TIERS,
            protein_cap_min_negative_points=11,
            expected_units=_CORE_EXPECTED_UNITS,
            derived_target_specs=_PROVISIONAL_DERIVED_SPECS_V2,
            engine_family="solid_core",
            profile_display_label="Dairy yogurt (per 100 g)",
            non_applicable_fiber=True,
            applies_plain_dairy_lactose_attenuation=True,
        ),
        ProfileThresholdSpecV3(
            profile_id="ice_cream_and_frozen_desserts_100g",
            profile_version="v3.0.0-provisional-launch",
            basis="100g",
            calibration_status="provisional_launch",
            scientific_approval_ref=None,
            provisional_policy_ref="OWL-LAUNCH-2026-V3-PROVISIONAL",
            scale_spec=_OWL_PROVISIONAL_SCALE_V2,
            energy_kj_tiers=_SOLID_ENERGY_TIERS,
            saturated_fat_tiers=_SAT_FAT_TIERS,
            sodium_mg_tiers=_SODIUM_MG_TIERS,
            sugars_tiers=_SOLID_SUGARS_TIERS,
            fiber_tiers=_FIBER_TIERS,
            proteins_tiers=_SOLID_PROTEINS_TIERS,
            protein_cap_min_negative_points=11,
            expected_units=_CORE_EXPECTED_UNITS,
            derived_target_specs=_PROVISIONAL_DERIVED_SPECS_V2,
            engine_family="solid_core",
            profile_display_label="Ice cream & frozen dessert (per 100 g)",
            non_applicable_fiber=True,
        ),
        ProfileThresholdSpecV3(
            profile_id="dairy_milk_100ml",
            profile_version="v3.0.0-provisional-launch",
            basis="100ml",
            calibration_status="provisional_launch",
            scientific_approval_ref=None,
            provisional_policy_ref="OWL-LAUNCH-2026-V3-PROVISIONAL",
            scale_spec=_OWL_PROVISIONAL_SCALE_V2,
            energy_kj_tiers=_BEV_ENERGY_TIERS,
            saturated_fat_tiers=_SAT_FAT_TIERS,
            sodium_mg_tiers=_SODIUM_MG_TIERS,
            sugars_tiers=_BEV_SUGARS_TIERS,
            fiber_tiers=_FIBER_TIERS,
            proteins_tiers=_BEV_PROTEINS_TIERS,
            protein_cap_min_negative_points=11,
            expected_units=_CORE_EXPECTED_UNITS,
            derived_target_specs=_PROVISIONAL_DERIVED_SPECS_V2,
            engine_family="dairy_plant_milk",
            profile_display_label="Dairy milk (per 100 ml)",
            non_applicable_fiber=True,
            applies_plain_dairy_lactose_attenuation=True,
            nns_penalty_points=Decimal("12"),
            policy_cap_warning="nns_penalty_applied",
        ),
        ProfileThresholdSpecV3(
            profile_id="dairy_milk_100g",
            profile_version="v3.0.0-provisional-launch",
            basis="100g",
            calibration_status="provisional_launch",
            scientific_approval_ref=None,
            provisional_policy_ref="OWL-LAUNCH-2026-V3-PROVISIONAL",
            scale_spec=_OWL_PROVISIONAL_SCALE_V2,
            energy_kj_tiers=_BEV_ENERGY_TIERS,
            saturated_fat_tiers=_SAT_FAT_TIERS,
            sodium_mg_tiers=_SODIUM_MG_TIERS,
            sugars_tiers=_BEV_SUGARS_TIERS,
            fiber_tiers=_FIBER_TIERS,
            proteins_tiers=_BEV_PROTEINS_TIERS,
            protein_cap_min_negative_points=11,
            expected_units=_CORE_EXPECTED_UNITS,
            derived_target_specs=_PROVISIONAL_DERIVED_SPECS_V2,
            engine_family="dairy_plant_milk",
            profile_display_label="Dairy milk (per 100 g declared)",
            non_applicable_fiber=True,
            applies_plain_dairy_lactose_attenuation=True,
            nns_penalty_points=Decimal("12"),
            policy_cap_warning="nns_penalty_applied",
        ),
        ProfileThresholdSpecV3(
            profile_id="plant_milk_100ml",
            profile_version="v3.0.0-provisional-launch",
            basis="100ml",
            calibration_status="provisional_launch",
            scientific_approval_ref=None,
            provisional_policy_ref="OWL-LAUNCH-2026-V3-PROVISIONAL",
            scale_spec=_OWL_PROVISIONAL_SCALE_V2,
            energy_kj_tiers=_BEV_ENERGY_TIERS,
            saturated_fat_tiers=_SAT_FAT_TIERS,
            sodium_mg_tiers=_SODIUM_MG_TIERS,
            sugars_tiers=_BEV_SUGARS_TIERS,
            fiber_tiers=_FIBER_TIERS,
            proteins_tiers=_BEV_PROTEINS_TIERS,
            protein_cap_min_negative_points=11,
            expected_units=_CORE_EXPECTED_UNITS,
            derived_target_specs=_PROVISIONAL_DERIVED_SPECS_V2,
            engine_family="dairy_plant_milk",
            profile_display_label="Plant-based milk (per 100 ml)",
            nns_penalty_points=Decimal("12"),
            policy_cap_warning="nns_penalty_applied",
        ),
        ProfileThresholdSpecV3(
            profile_id="plant_milk_100g",
            profile_version="v3.0.0-provisional-launch",
            basis="100g",
            calibration_status="provisional_launch",
            scientific_approval_ref=None,
            provisional_policy_ref="OWL-LAUNCH-2026-V3-PROVISIONAL",
            scale_spec=_OWL_PROVISIONAL_SCALE_V2,
            energy_kj_tiers=_BEV_ENERGY_TIERS,
            saturated_fat_tiers=_SAT_FAT_TIERS,
            sodium_mg_tiers=_SODIUM_MG_TIERS,
            sugars_tiers=_BEV_SUGARS_TIERS,
            fiber_tiers=_FIBER_TIERS,
            proteins_tiers=_BEV_PROTEINS_TIERS,
            protein_cap_min_negative_points=11,
            expected_units=_CORE_EXPECTED_UNITS,
            derived_target_specs=_PROVISIONAL_DERIVED_SPECS_V2,
            engine_family="dairy_plant_milk",
            profile_display_label="Plant-based milk (per 100 g declared)",
            nns_penalty_points=Decimal("12"),
            policy_cap_warning="nns_penalty_applied",
        ),
        ProfileThresholdSpecV3(
            profile_id="cheese_100g",
            profile_version="v3.0.0-provisional-launch",
            basis="100g",
            calibration_status="provisional_launch",
            scientific_approval_ref=None,
            provisional_policy_ref="OWL-LAUNCH-2026-V3-PROVISIONAL",
            scale_spec=_OWL_PROVISIONAL_SCALE_V2,
            energy_kj_tiers=_SOLID_ENERGY_TIERS,
            saturated_fat_tiers=_SAT_FAT_TIERS,
            sodium_mg_tiers=_SODIUM_MG_TIERS,
            sugars_tiers=_SOLID_SUGARS_TIERS,
            fiber_tiers=_FIBER_TIERS,
            proteins_tiers=_SOLID_PROTEINS_TIERS,
            protein_cap_min_negative_points=11,
            expected_units=_CORE_EXPECTED_UNITS,
            derived_target_specs=_PROVISIONAL_DERIVED_SPECS_V2,
            engine_family="cheese",
            profile_display_label="Cheese & fresh curd (per 100 g)",
            non_applicable_fiber=True,
        ),
        ProfileThresholdSpecV3(
            profile_id="oils_and_fats_100g",
            profile_version="v3.0.0-provisional-launch",
            basis="100g",
            calibration_status="provisional_launch",
            scientific_approval_ref=None,
            provisional_policy_ref="OWL-LAUNCH-2026-V3-PROVISIONAL",
            scale_spec=_OWL_FATS_OILS_SCALE_V3,
            energy_kj_tiers=_SOLID_ENERGY_TIERS,
            saturated_fat_tiers=tuple(Decimal(3 * i) for i in range(1, 11)),
            saturated_fat_energy_kj_tiers=tuple(Decimal(120 * i) for i in range(1, 11)),
            saturated_fat_ratio_tiers=(
                Decimal("0.10"),
                Decimal("0.16"),
                Decimal("0.22"),
                Decimal("0.28"),
                Decimal("0.34"),
                Decimal("0.40"),
                Decimal("0.48"),
                Decimal("0.56"),
                Decimal("0.64"),
                Decimal("0.72"),
            ),
            sodium_mg_tiers=_SODIUM_MG_TIERS,
            sugars_tiers=_SOLID_SUGARS_TIERS,
            fiber_tiers=_FIBER_TIERS,
            proteins_tiers=_SOLID_PROTEINS_TIERS,
            protein_cap_min_negative_points=None,
            min_negative_dimensions=2,
            min_total_dimensions=2,
            expected_units=_OIL_EXPECTED_UNITS,
            derived_target_specs=_PROVISIONAL_DERIVED_SPECS_V2,
            engine_family="fats_nuts_seeds",
            profile_display_label="Oils & solid fats (per 100 g)",
            non_applicable_fiber=True,
            excludes_protein_bonus=True,
        ),
        ProfileThresholdSpecV3(
            profile_id="nuts_seeds_and_butters_100g",
            profile_version="v3.0.0-provisional-launch",
            basis="100g",
            calibration_status="provisional_launch",
            scientific_approval_ref=None,
            provisional_policy_ref="OWL-LAUNCH-2026-V3-PROVISIONAL",
            scale_spec=_OWL_PROVISIONAL_SCALE_V2,
            energy_kj_tiers=_SOLID_ENERGY_TIERS,
            saturated_fat_tiers=_SAT_FAT_TIERS,
            sodium_mg_tiers=_SODIUM_MG_TIERS,
            sugars_tiers=_SOLID_SUGARS_TIERS,
            fiber_tiers=_FIBER_TIERS,
            proteins_tiers=_SOLID_PROTEINS_TIERS,
            protein_cap_min_negative_points=11,
            expected_units=_CORE_EXPECTED_UNITS,
            derived_target_specs=_PROVISIONAL_DERIVED_SPECS_V2,
            engine_family="fats_nuts_seeds",
            profile_display_label="Nuts, seeds & nut butters (per 100 g)",
        ),
        ProfileThresholdSpecV3(
            profile_id="animal_protein_mains_100g",
            profile_version="v3.0.0-provisional-launch",
            basis="100g",
            calibration_status="provisional_launch",
            scientific_approval_ref=None,
            provisional_policy_ref="OWL-LAUNCH-2026-V3-PROVISIONAL",
            scale_spec=_OWL_PROVISIONAL_SCALE_V2,
            energy_kj_tiers=_SOLID_ENERGY_TIERS,
            saturated_fat_tiers=_SAT_FAT_TIERS,
            sodium_mg_tiers=_SODIUM_MG_TIERS,
            sugars_tiers=_SOLID_SUGARS_TIERS,
            fiber_tiers=_FIBER_TIERS,
            proteins_tiers=_SOLID_PROTEINS_TIERS,
            protein_cap_min_negative_points=11,
            expected_units=_CORE_EXPECTED_UNITS,
            derived_target_specs=_PROVISIONAL_DERIVED_SPECS_V2,
            engine_family="protein_mains",
            profile_display_label="Meat, fish & eggs (per 100 g)",
            non_applicable_fiber=True,
        ),
        ProfileThresholdSpecV3(
            profile_id="processed_meat_100g",
            profile_version="v3.0.0-provisional-launch",
            basis="100g",
            calibration_status="provisional_launch",
            scientific_approval_ref=None,
            provisional_policy_ref="OWL-LAUNCH-2026-V3-PROVISIONAL",
            scale_spec=_OWL_PROVISIONAL_SCALE_V2,
            energy_kj_tiers=_SOLID_ENERGY_TIERS,
            saturated_fat_tiers=_SAT_FAT_TIERS,
            sodium_mg_tiers=_SODIUM_MG_TIERS,
            sugars_tiers=_SOLID_SUGARS_TIERS,
            fiber_tiers=_FIBER_TIERS,
            proteins_tiers=_SOLID_PROTEINS_TIERS,
            protein_cap_min_negative_points=None,
            expected_units=_CORE_EXPECTED_UNITS,
            derived_target_specs=_PROVISIONAL_DERIVED_SPECS_V2,
            engine_family="protein_mains",
            profile_display_label="Processed meat (per 100 g)",
            non_applicable_fiber=True,
            excludes_protein_bonus=True,
        ),
        ProfileThresholdSpecV3(
            profile_id="plant_protein_mains_100g",
            profile_version="v3.0.0-provisional-launch",
            basis="100g",
            calibration_status="provisional_launch",
            scientific_approval_ref=None,
            provisional_policy_ref="OWL-LAUNCH-2026-V3-PROVISIONAL",
            scale_spec=_OWL_PROVISIONAL_SCALE_V2,
            energy_kj_tiers=_SOLID_ENERGY_TIERS,
            saturated_fat_tiers=_SAT_FAT_TIERS,
            sodium_mg_tiers=_SODIUM_MG_TIERS,
            sugars_tiers=_SOLID_SUGARS_TIERS,
            fiber_tiers=_FIBER_TIERS,
            proteins_tiers=_SOLID_PROTEINS_TIERS,
            protein_cap_min_negative_points=11,
            expected_units=_CORE_EXPECTED_UNITS,
            derived_target_specs=_PROVISIONAL_DERIVED_SPECS_V2,
            engine_family="protein_mains",
            profile_display_label="Plant-based protein (per 100 g)",
        ),
        ProfileThresholdSpecV3(
            profile_id="prepared_meals_100g",
            profile_version="v3.0.0-provisional-launch",
            basis="100g",
            calibration_status="provisional_launch",
            scientific_approval_ref=None,
            provisional_policy_ref="OWL-LAUNCH-2026-V3-PROVISIONAL",
            scale_spec=_OWL_PROVISIONAL_SCALE_V2,
            energy_kj_tiers=_SOLID_ENERGY_TIERS,
            saturated_fat_tiers=_SAT_FAT_TIERS,
            sodium_mg_tiers=_SODIUM_MG_TIERS,
            sugars_tiers=_SOLID_SUGARS_TIERS,
            fiber_tiers=_FIBER_TIERS,
            proteins_tiers=_SOLID_PROTEINS_TIERS,
            protein_cap_min_negative_points=11,
            expected_units=_CORE_EXPECTED_UNITS,
            derived_target_specs=_PROVISIONAL_DERIVED_SPECS_V2,
            engine_family="prepared_composite",
            profile_display_label="Prepared meal (per 100 g)",
        ),
        ProfileThresholdSpecV3(
            profile_id="soups_sauces_condiments_100g",
            profile_version="v3.0.0-provisional-launch",
            basis="100g",
            calibration_status="provisional_launch",
            scientific_approval_ref=None,
            provisional_policy_ref="OWL-LAUNCH-2026-V3-PROVISIONAL",
            scale_spec=_OWL_PROVISIONAL_SCALE_V2,
            energy_kj_tiers=_SOLID_ENERGY_TIERS,
            saturated_fat_tiers=_SAT_FAT_TIERS,
            sodium_mg_tiers=_SODIUM_MG_TIERS,
            sugars_tiers=_SOLID_SUGARS_TIERS,
            fiber_tiers=_FIBER_TIERS,
            proteins_tiers=_SOLID_PROTEINS_TIERS,
            protein_cap_min_negative_points=11,
            expected_units=_CORE_EXPECTED_UNITS,
            derived_target_specs=_PROVISIONAL_DERIVED_SPECS_V2,
            engine_family="prepared_composite",
            profile_display_label="Soup, sauce & condiment (per 100 g)",
        ),
        ProfileThresholdSpecV3(
            profile_id="soups_sauces_condiments_100ml",
            profile_version="v3.0.0-provisional-launch",
            basis="100ml",
            calibration_status="provisional_launch",
            scientific_approval_ref=None,
            provisional_policy_ref="OWL-LAUNCH-2026-V3-PROVISIONAL",
            scale_spec=_OWL_PROVISIONAL_SCALE_V2,
            energy_kj_tiers=_SOLID_ENERGY_TIERS,
            saturated_fat_tiers=_SAT_FAT_TIERS,
            sodium_mg_tiers=_SODIUM_MG_TIERS,
            sugars_tiers=_SOLID_SUGARS_TIERS,
            fiber_tiers=_FIBER_TIERS,
            proteins_tiers=_SOLID_PROTEINS_TIERS,
            protein_cap_min_negative_points=11,
            expected_units=_CORE_EXPECTED_UNITS,
            derived_target_specs=_PROVISIONAL_DERIVED_SPECS_V2,
            engine_family="prepared_composite",
            profile_display_label="Soup, sauce & condiment (per 100 ml)",
        ),
        ProfileThresholdSpecV3(
            profile_id="rehydrated_mixes_100ml",
            profile_version="v3.0.0-provisional-launch",
            basis="100ml",
            calibration_status="provisional_launch",
            scientific_approval_ref=None,
            provisional_policy_ref="OWL-LAUNCH-2026-V3-PROVISIONAL",
            scale_spec=_OWL_PROVISIONAL_SCALE_V2,
            energy_kj_tiers=_SOLID_ENERGY_TIERS,
            saturated_fat_tiers=_SAT_FAT_TIERS,
            sodium_mg_tiers=_SODIUM_MG_TIERS,
            sugars_tiers=_SOLID_SUGARS_TIERS,
            fiber_tiers=_FIBER_TIERS,
            proteins_tiers=_SOLID_PROTEINS_TIERS,
            protein_cap_min_negative_points=11,
            expected_units=_CORE_EXPECTED_UNITS,
            derived_target_specs=_PROVISIONAL_DERIVED_SPECS_V2,
            engine_family="prepared_composite",
            profile_display_label="Prepared dry mix & broth (per 100 ml as prepared)",
            requires_as_prepared_input_set=True,
        ),
        ProfileThresholdSpecV3(
            profile_id="rehydrated_mixes_100g",
            profile_version="v3.0.0-provisional-launch",
            basis="100g",
            calibration_status="provisional_launch",
            scientific_approval_ref=None,
            provisional_policy_ref="OWL-LAUNCH-2026-V3-PROVISIONAL",
            scale_spec=_OWL_PROVISIONAL_SCALE_V2,
            energy_kj_tiers=_SOLID_ENERGY_TIERS,
            saturated_fat_tiers=_SAT_FAT_TIERS,
            sodium_mg_tiers=_SODIUM_MG_TIERS,
            sugars_tiers=_SOLID_SUGARS_TIERS,
            fiber_tiers=_FIBER_TIERS,
            proteins_tiers=_SOLID_PROTEINS_TIERS,
            protein_cap_min_negative_points=11,
            expected_units=_CORE_EXPECTED_UNITS,
            derived_target_specs=_PROVISIONAL_DERIVED_SPECS_V2,
            engine_family="prepared_composite",
            profile_display_label="Prepared dry mix & broth (per 100 g as prepared)",
            requires_as_prepared_input_set=True,
        ),
        ProfileThresholdSpecV3(
            profile_id="culinary_sweeteners_100g",
            profile_version="v3.0.0-provisional-launch",
            basis="100g",
            calibration_status="provisional_launch",
            scientific_approval_ref=None,
            provisional_policy_ref="OWL-LAUNCH-2026-V3-PROVISIONAL",
            scale_spec=_OWL_PROVISIONAL_SCALE_V2,
            energy_kj_tiers=_SOLID_ENERGY_TIERS,
            saturated_fat_tiers=_SAT_FAT_TIERS,
            sodium_mg_tiers=_SODIUM_MG_TIERS,
            sugars_tiers=_SOLID_SUGARS_TIERS,
            fiber_tiers=_FIBER_TIERS,
            proteins_tiers=_SOLID_PROTEINS_TIERS,
            protein_cap_min_negative_points=None,
            min_negative_dimensions=2,
            min_total_dimensions=2,
            expected_units=_CORE_EXPECTED_UNITS,
            derived_target_specs=_PROVISIONAL_DERIVED_SPECS_V2,
            engine_family="sweetener_ref",
            profile_display_label="Sugar, honey & syrups (per 100 g)",
            non_applicable_fiber=True,
            zero_positive_points=True,
            policy_max_score_override=Decimal("39.99"),
            policy_cap_warning="culinary_sweetener_reference_cap_d_e",
        ),
        ProfileThresholdSpecV3(
            profile_id="culinary_sweeteners_100ml",
            profile_version="v3.0.0-provisional-launch",
            basis="100ml",
            calibration_status="provisional_launch",
            scientific_approval_ref=None,
            provisional_policy_ref="OWL-LAUNCH-2026-V3-PROVISIONAL",
            scale_spec=_OWL_PROVISIONAL_SCALE_V2,
            energy_kj_tiers=_SOLID_ENERGY_TIERS,
            saturated_fat_tiers=_SAT_FAT_TIERS,
            sodium_mg_tiers=_SODIUM_MG_TIERS,
            sugars_tiers=_SOLID_SUGARS_TIERS,
            fiber_tiers=_FIBER_TIERS,
            proteins_tiers=_SOLID_PROTEINS_TIERS,
            protein_cap_min_negative_points=None,
            min_negative_dimensions=2,
            min_total_dimensions=2,
            expected_units=_CORE_EXPECTED_UNITS,
            derived_target_specs=_PROVISIONAL_DERIVED_SPECS_V2,
            engine_family="sweetener_ref",
            profile_display_label="Sugar, honey & syrups (per 100 ml)",
            non_applicable_fiber=True,
            zero_positive_points=True,
            policy_max_score_override=Decimal("39.99"),
            policy_cap_warning="culinary_sweetener_reference_cap_d_e",
        ),
    ),
)

_SOLIDS_EXCLUSIONS_V3: frozenset[str] = frozenset(
    {
        "en:meals",
        "en:prepared-meals",
        "en:pizzas-pies-and-quiches",
        "en:sandwiches",
        "en:soups",
        "en:meats-and-their-products",
        "en:meats",
        "en:prepared-meats",
        "en:meat-preparations",
        "en:seafood",
        "en:fishes",
        "en:eggs",
        "en:meat-alternatives",
        "en:sauces",
        "en:condiments",
        "en:salted-spreads",
        "en:pasta-sauces",
        "en:pasta-dishes",
        "en:cheeses",
        "en:fromages-blancs-petit-suisses-and-skyr",
        "en:milks",
        "en:milks-liquid-and-powder",
        "en:milk-powders",
        "en:condensed-milks",
        "en:evaporated-milks",
        "en:dairy-drinks",
        "en:creams",
        "en:milk-substitutes",
        "en:plant-based-milk-alternatives",
        "en:cheese-substitutes",
        "en:fats",
        "en:vegetable-oils",
        "en:butters",
        "en:margarines",
        "en:spreadable-fats",
        "en:nuts",
        "en:nuts-and-their-products",
        "en:nut-butters",
        "en:legume-butters",
        "en:oilseed-purees",
        "en:nut-based-snacks",
        "en:nut-bars",
        "en:cereal-bars-with-nuts",
        "en:frozen-bars",
        "en:ice-cream-candy-chocolate-bars",
        "en:coconut-milks",
        "en:ice-creams",
        "en:ice-creams-and-sorbets",
        "en:sweeteners",
        "en:honeys",
        "en:sugars",
        "en:syrups",
        "en:molasses",
        "en:cocoa-and-chocolate-powders",
        "en:beverage-preparations",
        "en:bouillons",
        "en:broths",
        "en:stocks",
        "en:coffees",
        "en:teas",
    }
)

DEFAULT_CATEGORY_REGISTRY_V3 = CategoryRegistrySnapshotV3(
    registry_version=CATEGORY_REGISTRY_VERSION_V3,
    profile_registry=DEFAULT_PROFILE_REGISTRY_V3,
    categories=(
        # Human-edible policy exclusions (NOT non_food in Gate 0).
        CategoryDefinitionV3(
            category_id="policy_excluded_infant_baby_foods",
            domain="human_edible",
            status="policy_excluded",
            profile_id=None,
            required_basis=None,
            included_canonical_tags=frozenset(
                {
                    "en:baby-foods",
                    "en:infant-formulas",
                    "en:plant-based-beverages-for-babies",
                }
            ),
            policy_exclusion_reason="infant_or_baby_nutrition_requires_specialized_clinical_rules",
            rationale="Infant/baby foods require dedicated clinical guidance.",
        ),
        CategoryDefinitionV3(
            category_id="policy_excluded_medical_foods",
            domain="human_edible",
            status="policy_excluded",
            profile_id=None,
            required_basis=None,
            included_canonical_tags=frozenset(
                {"en:medical-foods", "en:clinical-nutrition", "en:dietary-supplements"}
            ),
            policy_exclusion_reason="medical_foods_excluded_from_consumer_scoring",
            rationale="Medical nutrition and supplements require clinician supervision.",
        ),
        CategoryDefinitionV3(
            category_id="policy_excluded_alcoholic_beverages",
            domain="human_edible",
            status="policy_excluded",
            profile_id=None,
            required_basis=None,
            included_canonical_tags=frozenset({"en:alcoholic-beverages"}),
            policy_exclusion_reason="alcoholic_beverages_excluded_from_nutrition_scoring",
            rationale="Alcoholic beverages are outside general nutrition grading.",
        ),
        CategoryDefinitionV3(
            category_id="policy_excluded_spices_herbs",
            domain="human_edible",
            status="policy_excluded",
            profile_id=None,
            required_basis=None,
            included_canonical_tags=frozenset(
                {
                    "en:spices",
                    "en:herbs",
                    "en:herbs-and-spices",
                    "en:seasonings",
                    "en:salt",
                    "en:salts",
                    "en:food-additives",
                }
            ),
            policy_exclusion_reason="unprocessed_single_spices_herbs_salt_excluded",
            rationale="Single culinary spices, herbs, seasonings, salt, and food additives are outside per-100g grading.",
        ),
        CategoryDefinitionV3(
            category_id="policy_excluded_meal_kits",
            domain="human_edible",
            status="policy_excluded",
            profile_id=None,
            required_basis=None,
            included_canonical_tags=frozenset({"en:meal-kits"}),
            policy_exclusion_reason="multi_component_meal_kits_excluded",
            rationale="Composite multi-component kits lack single-matrix comparability.",
        ),
        # Wave-1 v3.0.0 provisional categories (hierarchical canonical anchors)
        CategoryDefinitionV3(
            category_id="provisional_noodles_and_pasta_100g",
            domain="human_edible",
            status="provisional_launch",
            profile_id="general_solid_foods_100g",
            required_basis="100g",
            included_canonical_tags=frozenset(
                {"en:pastas", "en:pastas-and-dumplings", "en:noodles", "en:instant-noodles"}
            ),
            mandatory_negative_keys=("energy_kj", "saturated_fat", "sodium"),
            excluded_child_tags=_SOLIDS_EXCLUSIONS_V3
            | frozenset(
                {
                    "en:extruded-crispbreads",
                    "en:crispbreads",
                    "en:dehydrated-soups",
                    "en:instant-noodle-soups",
                    "en:dried-meals",
                }
            ),
            allowed_tag_sources=_PROVISIONAL_ALLOWED_SOURCES_V2,
            provisional_policy_ref="OWL-LAUNCH-2026-V3-WAVE1",
            rationale="Noodles and pasta as-sold per 100g with mandatory sodium, energy, and saturated fat.",
        ),
        CategoryDefinitionV3(
            category_id="provisional_savory_snacks_100g",
            domain="human_edible",
            status="provisional_launch",
            profile_id="general_solid_foods_100g",
            required_basis="100g",
            included_canonical_tags=frozenset(
                {
                    "en:chips-and-fries",
                    "en:crisps",
                    "en:savory-snacks",
                    "en:salty-snacks",
                    "en:appetizers",
                    "en:crackers",
                    "en:crackers-appetizers",
                    "en:crackers-breakfast",
                    "en:popcorn",
                    "en:puffed-cereal-cakes",
                }
            ),
            mandatory_negative_keys=("energy_kj", "saturated_fat", "sodium"),
            excluded_child_tags=_SOLIDS_EXCLUSIONS_V3
            | frozenset({"en:extruded-crispbreads", "en:crispbreads"}),
            allowed_tag_sources=_PROVISIONAL_ALLOWED_SOURCES_V2,
            provisional_policy_ref="OWL-LAUNCH-2026-V3-WAVE1",
            specificity_priority=5,
            rationale="Chips, crisps, crackers, popcorn, and savoury snacks requiring energy, saturated fat, and sodium.",
        ),
        CategoryDefinitionV3(
            category_id="provisional_biscuits_and_cookies_100g",
            domain="human_edible",
            status="provisional_launch",
            profile_id="general_solid_foods_100g",
            required_basis="100g",
            included_canonical_tags=frozenset(
                {
                    "en:biscuits",
                    "en:biscuits-and-cakes",
                    "en:cakes",
                    "en:pastries",
                    "en:viennoiseries",
                    "en:sweet-pastries-and-pies",
                    "en:crepes-and-pancakes",
                    "en:sweet-pies",
                }
            ),
            mandatory_negative_keys=("energy_kj", "saturated_fat", "sugars_metric"),
            excluded_child_tags=_SOLIDS_EXCLUSIONS_V3,
            allowed_tag_sources=_PROVISIONAL_ALLOWED_SOURCES_V2,
            provisional_policy_ref="OWL-LAUNCH-2026-V3-WAVE1",
            rationale="Biscuits, cookies, cakes, pastries, viennoiseries, and crepes requiring energy, sat-fat, and sugars.",
        ),
        CategoryDefinitionV3(
            category_id="provisional_snack_bars_100g",
            domain="human_edible",
            status="provisional_launch",
            profile_id="general_solid_foods_100g",
            required_basis="100g",
            included_canonical_tags=frozenset(
                {
                    "en:bars",
                    "en:cereal-bars",
                    "en:energy-bars",
                    "en:protein-bars",
                    "en:seed-bars",
                    "en:candy-chocolate-bars",
                }
            ),
            mandatory_negative_keys=("energy_kj", "saturated_fat", "sugars_metric"),
            excluded_child_tags=_SOLIDS_EXCLUSIONS_V3
            | frozenset(
                {
                    "en:nut-bars",
                    "en:cereal-bars-with-nuts",
                    "en:curd-snacks",
                    "en:frozen-bars",
                    "en:ice-cream-candy-chocolate-bars",
                }
            ),
            allowed_tag_sources=_PROVISIONAL_ALLOWED_SOURCES_V2,
            provisional_policy_ref="OWL-LAUNCH-2026-V3-STAGE1",
            rationale="Cereal, energy, and protein bars (excluding nut-bars and dairy/frozen bars).",
        ),
        CategoryDefinitionV3(
            category_id="provisional_chocolates_and_confectionery_100g",
            domain="human_edible",
            status="provisional_launch",
            profile_id="general_solid_foods_100g",
            required_basis="100g",
            included_canonical_tags=frozenset(
                {
                    "en:chocolates",
                    "en:chocolate-candies",
                    "en:confectioneries",
                    "en:candies",
                    "en:candied-fruits",
                    "en:fruit-pastes",
                }
            ),
            mandatory_negative_keys=("energy_kj", "saturated_fat", "sugars_metric"),
            excluded_child_tags=_SOLIDS_EXCLUSIONS_V3,
            allowed_tag_sources=_PROVISIONAL_ALLOWED_SOURCES_V2,
            provisional_policy_ref="OWL-LAUNCH-2026-V3-WAVE1",
            rationale="Chocolates, candied fruits, fruit pastes, and sugar confectionery.",
        ),
        CategoryDefinitionV3(
            category_id="provisional_sweet_spreads_100g",
            domain="human_edible",
            status="provisional_launch",
            profile_id="general_solid_foods_100g",
            required_basis="100g",
            included_canonical_tags=frozenset(
                {
                    "en:sweet-spreads",
                    "en:chocolate-spreads",
                    "en:jams",
                    "en:fruit-and-vegetable-preserves",
                }
            ),
            mandatory_negative_keys=("energy_kj", "saturated_fat", "sugars_metric"),
            excluded_child_tags=_SOLIDS_EXCLUSIONS_V3,
            allowed_tag_sources=_PROVISIONAL_ALLOWED_SOURCES_V2,
            provisional_policy_ref="OWL-LAUNCH-2026-V3-WAVE1",
            rationale="Sweet spreads and jams requiring energy, saturated fat, and sugars.",
        ),
        CategoryDefinitionV3(
            category_id="provisional_cereals_100g",
            domain="human_edible",
            status="provisional_launch",
            profile_id="general_solid_foods_100g",
            required_basis="100g",
            included_canonical_tags=frozenset(
                {
                    "en:breakfast-cereals",
                    "en:cereal-grains",
                    "en:oats-and-their-products",
                    "en:cereal-flakes",
                }
            ),
            mandatory_negative_keys=("energy_kj", "sugars_metric"),
            excluded_child_tags=_SOLIDS_EXCLUSIONS_V3,
            allowed_tag_sources=_PROVISIONAL_ALLOWED_SOURCES_V2,
            provisional_policy_ref="OWL-LAUNCH-2026-V3-WAVE1",
            rationale="Breakfast cereals, oats, grains, and granola requiring energy and sugars.",
        ),
        CategoryDefinitionV3(
            category_id="provisional_yogurts_100g",
            domain="human_edible",
            status="provisional_launch",
            profile_id="general_solid_foods_100g",
            required_basis="100g",
            included_canonical_tags=frozenset({"en:non-dairy-yogurts"}),
            mandatory_negative_keys=("energy_kj", "saturated_fat", "sugars_metric"),
            excluded_child_tags=_SOLIDS_EXCLUSIONS_V3,
            allowed_tag_sources=_PROVISIONAL_ALLOWED_SOURCES_V2,
            specificity_priority=20,
            provisional_policy_ref="OWL-LAUNCH-2026-V3-WAVE1",
            rationale="Spoonable plant-based yogurts evaluated per 100g.",
        ),
        CategoryDefinitionV3(
            category_id="provisional_dairy_yogurts_100g",
            domain="human_edible",
            status="provisional_launch",
            profile_id="dairy_yogurts_100g",
            required_basis="100g",
            included_canonical_tags=frozenset(
                {"en:yogurts", "en:plain-yogurts", "en:flavored-yogurts", "en:fruit-yogurts"}
            ),
            mandatory_negative_keys=("energy_kj", "saturated_fat", "sugars_metric"),
            excluded_child_tags=_SOLIDS_EXCLUSIONS_V3 | frozenset({"en:non-dairy-yogurts"}),
            allowed_tag_sources=_PROVISIONAL_ALLOWED_SOURCES_V2,
            specificity_priority=20,
            provisional_policy_ref="OWL-LAUNCH-2026-V3-STAGE2B",
            rationale="Spoonable dairy yogurts with non-applicable fiber and plain-dairy lactose attenuation.",
        ),
        CategoryDefinitionV3(
            category_id="provisional_dairy_desserts_100g",
            domain="human_edible",
            status="provisional_launch",
            profile_id="general_solid_foods_100g",
            required_basis="100g",
            included_canonical_tags=frozenset(
                {"en:dairy-desserts", "en:curd-snacks", "en:dairies"}
            ),
            mandatory_negative_keys=("energy_kj", "saturated_fat", "sugars_metric"),
            excluded_child_tags=_SOLIDS_EXCLUSIONS_V3
            | frozenset({"en:yogurts", "en:non-dairy-yogurts"}),
            allowed_tag_sources=_PROVISIONAL_ALLOWED_SOURCES_V2,
            specificity_priority=5,
            provisional_policy_ref="OWL-LAUNCH-2026-V3-STAGE2B",
            rationale="Dairy desserts and chilled dairy snacks evaluated per 100g.",
        ),
        CategoryDefinitionV3(
            category_id="provisional_ice_cream_and_frozen_desserts_100g",
            domain="human_edible",
            status="provisional_launch",
            profile_id="ice_cream_and_frozen_desserts_100g",
            required_basis="100g",
            included_canonical_tags=frozenset(
                {
                    "en:ice-creams",
                    "en:ice-creams-and-sorbets",
                    "en:frozen-bars",
                    "en:ice-cream-candy-chocolate-bars",
                }
            ),
            mandatory_negative_keys=("energy_kj", "saturated_fat", "sugars_metric"),
            excluded_child_tags=frozenset(),
            allowed_tag_sources=_PROVISIONAL_ALLOWED_SOURCES_V2,
            specificity_priority=30,
            provisional_policy_ref="OWL-LAUNCH-2026-V3-STAGE2B",
            rationale="Ice creams and frozen desserts strictly evaluated per 100g without density conversion.",
        ),
        CategoryDefinitionV3(
            category_id="provisional_fruit_solids_100g",
            domain="human_edible",
            status="provisional_launch",
            profile_id="produce_fruit_solids_100g",
            required_basis="100g",
            included_canonical_tags=frozenset(
                {"en:fruits", "en:dried-fruits", "en:canned-fruits", "en:compotes"}
            ),
            mandatory_negative_keys=("energy_kj",),
            excluded_child_tags=_SOLIDS_EXCLUSIONS_V3
            | frozenset(
                {
                    "en:candied-fruits",
                    "en:fruit-pastes",
                    "en:fruit-chutneys",
                    "en:confectioneries",
                    "en:coconut-waters",
                    "en:plant-based-beverages",
                    "en:fruit-juices",
                    "en:vegetable-juices",
                    "en:juices-and-nectars",
                    "en:fruit-nectars",
                    "en:smoothies",
                }
            ),
            allowed_tag_sources=_PROVISIONAL_ALLOWED_SOURCES_V2,
            provisional_policy_ref="OWL-LAUNCH-2026-V3-STAGE1",
            rationale="Fresh, dried, and canned fruits and compotes distinguishing intrinsic fruit sugars from added sugars.",
        ),
        CategoryDefinitionV3(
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
                    "en:crispbreads",
                    "en:extruded-crispbreads",
                    "en:rusks",
                    "en:breadsticks",
                    "en:rices",
                    "en:flours",
                    "en:cereal-flours",
                    "en:canned-vegetables",
                    "en:frozen-vegetables",
                    "en:fresh-vegetables",
                    "en:vegetables",
                    "en:legumes",
                }
            ),
            mandatory_negative_keys=("energy_kj",),
            excluded_child_tags=_SOLIDS_EXCLUSIONS_V3,
            allowed_tag_sources=_PROVISIONAL_ALLOWED_SOURCES_V2,
            provisional_policy_ref="OWL-LAUNCH-2026-V3-WAVE1",
            rationale="Core breads, crispbreads, rice, flour, legumes, and fresh/canned/frozen vegetables.",
        ),
        CategoryDefinitionV3(
            category_id="provisional_non_dairy_beverages_100ml",
            domain="human_edible",
            status="provisional_launch",
            profile_id="non_dairy_beverages_100ml",
            required_basis="100ml",
            alternate_basis_profile_ids={"100g": "non_dairy_beverages_100g"},
            included_canonical_tags=frozenset(
                {
                    "en:sodas",
                    "en:soft-drinks",
                    "en:flavoured-soft-drinks",
                    "en:carbonated-soft-drinks-without-fruit-juice",
                    "en:carbonated-fruit-soft-drink",
                    "en:carbonated-soft-drinks-with-tea-extract",
                    "en:cola-drinks",
                    "en:energy-drinks",
                    "en:sports-drinks",
                    "en:iced-teas",
                    "en:tea-based-beverages",
                    "en:sweetened-beverages",
                    "en:flavored-waters",
                    "en:flavored-sparkling-waters",
                    "en:vitamin-waters",
                    "en:artificially-sweetened-beverages",
                    "en:diet-beverages",
                    "en:non-alcoholic-beverages",
                }
            ),
            mandatory_negative_keys=("energy_kj", "sugars_metric"),
            excluded_child_tags=_SOLIDS_EXCLUSIONS_V3
            | frozenset(
                {
                    "en:fruit-juices",
                    "en:juices-and-nectars",
                    "en:fruit-nectars",
                    "en:coconut-waters",
                }
            ),
            allowed_tag_sources=_PROVISIONAL_ALLOWED_SOURCES_V2,
            specificity_priority=10,
            provisional_policy_ref="OWL-LAUNCH-2026-V3-WAVE1",
            rationale="Soft drinks, iced teas, flavored/vitamin waters, and NNS beverages with penalty-based NNS scoring.",
        ),
        CategoryDefinitionV3(
            category_id="provisional_fruit_juices_100ml",
            domain="human_edible",
            status="provisional_launch",
            profile_id="fruit_juices_100ml",
            required_basis="100ml",
            alternate_basis_profile_ids={"100g": "fruit_juices_100g"},
            included_canonical_tags=frozenset(
                {
                    "en:fruit-juices",
                    "en:vegetable-juices",
                    "en:juices-and-nectars",
                    "en:fruit-nectars",
                    "en:smoothies",
                    "en:coconut-waters",
                }
            ),
            mandatory_negative_keys=("energy_kj", "sugars_metric"),
            excluded_child_tags=_SOLIDS_EXCLUSIONS_V3,
            allowed_tag_sources=_PROVISIONAL_ALLOWED_SOURCES_V2,
            specificity_priority=20,
            provisional_policy_ref="OWL-LAUNCH-2026-V3-WAVE1",
            rationale="Fruit/vegetable juices, nectars, smoothies, and coconut water scored on free/total sugars.",
        ),
        CategoryDefinitionV3(
            category_id="provisional_plain_drinking_waters_100ml",
            domain="human_edible",
            status="provisional_launch",
            profile_id="plain_drinking_water_100ml",
            required_basis="100ml",
            alternate_basis_profile_ids={"100g": "plain_drinking_water_100g"},
            included_canonical_tags=frozenset(
                {
                    "en:waters",
                    "en:drinking-water",
                    "en:table-waters",
                    "en:mineral-waters",
                    "en:low-mineral-bottled-waters",
                    "en:sparkling-waters",
                    "en:spring-waters",
                    "en:natural-mineral-waters",
                    "en:carbonated-waters",
                    "en:carbonated-mineral-waters",
                }
            ),
            mandatory_negative_keys=("sodium",),
            excluded_child_tags=frozenset(
                {
                    "en:flavored-waters",
                    "en:flavored-sparkling-waters",
                    "en:vitamin-waters",
                    "en:sweetened-beverages",
                    "en:artificially-sweetened-beverages",
                    "en:diet-beverages",
                }
            ),
            allowed_tag_sources=_PROVISIONAL_ALLOWED_SOURCES_V2,
            specificity_priority=20,
            provisional_policy_ref="OWL-LAUNCH-2026-V3-WAVE1",
            rationale="Plain still and carbonated mineral waters with sodium deduction above 90 mg/100ml.",
        ),
        # Stage 2B comprehensive human-edible category families
        CategoryDefinitionV3(
            category_id="provisional_dairy_milks_100ml",
            domain="human_edible",
            status="provisional_launch",
            profile_id="dairy_milk_100ml",
            required_basis="100ml",
            alternate_basis_profile_ids={"100g": "dairy_milk_100g"},
            included_canonical_tags=frozenset(
                {
                    "en:milks",
                    "en:milks-liquid-and-powder",
                    "en:dairy-drinks",
                    "en:condensed-milks",
                    "en:evaporated-milks",
                }
            ),
            mandatory_negative_keys=("energy_kj", "saturated_fat", "sugars_metric"),
            excluded_child_tags=frozenset(
                {
                    "en:milk-powders",
                    "en:milk-substitutes",
                    "en:plant-based-milk-alternatives",
                    "en:plant-based-milks",
                    "en:baby-foods",
                    "en:infant-formulas",
                    "en:plant-based-beverages-for-babies",
                }
            ),
            allowed_tag_sources=_PROVISIONAL_ALLOWED_SOURCES_V2,
            specificity_priority=20,
            provisional_policy_ref="OWL-LAUNCH-2026-V3-STAGE2B",
            rationale="Liquid dairy milks and dairy drinks with plain-dairy lactose attenuation on declared label basis.",
        ),
        CategoryDefinitionV3(
            category_id="provisional_plant_milks_100ml",
            domain="human_edible",
            status="provisional_launch",
            profile_id="plant_milk_100ml",
            required_basis="100ml",
            alternate_basis_profile_ids={"100g": "plant_milk_100g"},
            included_canonical_tags=frozenset(
                {
                    "en:plant-based-milks",
                    "en:milk-substitutes",
                    "en:plant-based-milk-alternatives",
                    "en:coconut-milks",
                }
            ),
            mandatory_negative_keys=("energy_kj", "saturated_fat", "sugars_metric"),
            excluded_child_tags=frozenset(
                {
                    "en:baby-foods",
                    "en:infant-formulas",
                    "en:plant-based-beverages-for-babies",
                }
            ),
            allowed_tag_sources=_PROVISIONAL_ALLOWED_SOURCES_V2,
            specificity_priority=25,
            provisional_policy_ref="OWL-LAUNCH-2026-V3-STAGE2B",
            rationale="Plant-based milk alternatives on declared label basis without dairy lactose attenuation.",
        ),
        CategoryDefinitionV3(
            category_id="provisional_cheeses_100g",
            domain="human_edible",
            status="provisional_launch",
            profile_id="cheese_100g",
            required_basis="100g",
            included_canonical_tags=frozenset(
                {
                    "en:cheeses",
                    "en:fromages-blancs-petit-suisses-and-skyr",
                    "en:cheese-substitutes",
                }
            ),
            mandatory_negative_keys=("energy_kj", "saturated_fat", "sodium"),
            excluded_child_tags=frozenset(),
            allowed_tag_sources=_PROVISIONAL_ALLOWED_SOURCES_V2,
            specificity_priority=20,
            provisional_policy_ref="OWL-LAUNCH-2026-V3-STAGE2B",
            rationale="Cheeses, cottage cheeses, quark, and skyr evaluated per 100g with non-applicable fiber.",
        ),
        CategoryDefinitionV3(
            category_id="provisional_oils_and_fats_100g",
            domain="human_edible",
            status="provisional_launch",
            profile_id="oils_and_fats_100g",
            required_basis="100g",
            included_canonical_tags=frozenset(
                {
                    "en:fats",
                    "en:vegetable-oils",
                    "en:olive-oils",
                    "en:butters",
                    "en:margarines",
                    "en:spreadable-fats",
                    "en:creams",
                }
            ),
            mandatory_negative_keys=("saturated_fat",),
            excluded_child_tags=frozenset({"en:nut-butters", "en:legume-butters"}),
            allowed_tag_sources=_PROVISIONAL_ALLOWED_SOURCES_V2,
            specificity_priority=25,
            provisional_policy_ref="OWL-LAUNCH-2026-V3-STAGE2B",
            rationale="Cooking oils, butter, creams, and spreading fats strictly per 100g using saturated-fat energy and ratio.",
        ),
        CategoryDefinitionV3(
            category_id="provisional_nuts_seeds_and_butters_100g",
            domain="human_edible",
            status="provisional_launch",
            profile_id="nuts_seeds_and_butters_100g",
            required_basis="100g",
            included_canonical_tags=frozenset(
                {
                    "en:nuts",
                    "en:nuts-and-their-products",
                    "en:peanuts",
                    "en:nut-butters",
                    "en:legume-butters",
                    "en:oilseed-purees",
                    "en:nut-based-snacks",
                    "en:nut-bars",
                    "en:cereal-bars-with-nuts",
                }
            ),
            mandatory_negative_keys=("energy_kj", "saturated_fat", "sodium"),
            excluded_child_tags=frozenset({"en:vegetable-oils", "en:olive-oils"}),
            allowed_tag_sources=_PROVISIONAL_ALLOWED_SOURCES_V2,
            specificity_priority=20,
            provisional_policy_ref="OWL-LAUNCH-2026-V3-STAGE2B",
            rationale="Whole nuts, peanuts, nut bars, and nut/seed butters per 100g.",
        ),
        CategoryDefinitionV3(
            category_id="provisional_seeds_100g",
            domain="human_edible",
            status="provisional_launch",
            profile_id="nuts_seeds_and_butters_100g",
            required_basis="100g",
            included_canonical_tags=frozenset({"en:seeds"}),
            mandatory_negative_keys=("energy_kj", "saturated_fat", "sodium"),
            excluded_child_tags=frozenset(
                {
                    "en:vegetable-oils",
                    "en:olive-oils",
                    "en:legumes",
                    "en:breads",
                    "en:cereals-and-their-products",
                    "en:pastries",
                    "en:biscuits",
                }
            ),
            allowed_tag_sources=_PROVISIONAL_ALLOWED_SOURCES_V2,
            specificity_priority=15,
            provisional_policy_ref="OWL-LAUNCH-2026-V3-STAGE2B",
            rationale="Standalone edible oilseeds (pumpkin, chia, sunflower, flax, sesame) per 100g.",
        ),
        CategoryDefinitionV3(
            category_id="provisional_processed_meats_100g",
            domain="human_edible",
            status="provisional_launch",
            profile_id="processed_meat_100g",
            required_basis="100g",
            included_canonical_tags=frozenset(
                {
                    "en:prepared-meats",
                    "en:sausages",
                    "en:hams",
                    "en:bacons",
                    "en:salamis",
                    "en:charcuteries",
                }
            ),
            mandatory_negative_keys=("energy_kj", "saturated_fat", "sodium"),
            excluded_child_tags=frozenset({"en:meat-alternatives"}),
            allowed_tag_sources=_PROVISIONAL_ALLOWED_SOURCES_V2,
            specificity_priority=30,
            provisional_policy_ref="OWL-LAUNCH-2026-V3-STAGE2B",
            rationale="Cured and processed meats per 100g with protein bonus excluded.",
        ),
        CategoryDefinitionV3(
            category_id="provisional_animal_protein_mains_100g",
            domain="human_edible",
            status="provisional_launch",
            profile_id="animal_protein_mains_100g",
            required_basis="100g",
            included_canonical_tags=frozenset(
                {
                    "en:meats-and-their-products",
                    "en:meats",
                    "en:meat-preparations",
                    "en:seafood",
                    "en:fishes",
                    "en:eggs",
                }
            ),
            mandatory_negative_keys=("energy_kj", "saturated_fat", "sodium"),
            excluded_child_tags=frozenset(
                {
                    "en:prepared-meats",
                    "en:sausages",
                    "en:hams",
                    "en:bacons",
                    "en:salamis",
                    "en:charcuteries",
                    "en:meat-alternatives",
                }
            ),
            allowed_tag_sources=_PROVISIONAL_ALLOWED_SOURCES_V2,
            specificity_priority=20,
            provisional_policy_ref="OWL-LAUNCH-2026-V3-STAGE2B",
            rationale="Unprocessed meats, poultry, seafood, fish, and eggs per 100g with non-applicable fiber.",
        ),
        CategoryDefinitionV3(
            category_id="provisional_plant_protein_mains_100g",
            domain="human_edible",
            status="provisional_launch",
            profile_id="plant_protein_mains_100g",
            required_basis="100g",
            included_canonical_tags=frozenset(
                {"en:meat-alternatives", "en:tofus", "en:tempehs", "en:seitans"}
            ),
            mandatory_negative_keys=("energy_kj", "saturated_fat", "sodium"),
            excluded_child_tags=frozenset(
                {"en:cheeses", "en:cheese-substitutes", "en:sliced-cheese-substitutes"}
            ),
            allowed_tag_sources=_PROVISIONAL_ALLOWED_SOURCES_V2,
            specificity_priority=20,
            provisional_policy_ref="OWL-LAUNCH-2026-V3-STAGE2B",
            rationale="Tofu, tempeh, and plant-based protein mains per 100g.",
        ),
        CategoryDefinitionV3(
            category_id="provisional_prepared_meals_100g",
            domain="human_edible",
            status="provisional_launch",
            profile_id="prepared_meals_100g",
            required_basis="100g",
            included_canonical_tags=frozenset(
                {
                    "en:meals",
                    "en:prepared-meals",
                    "en:pizzas-pies-and-quiches",
                    "en:sandwiches",
                    "en:pasta-dishes",
                }
            ),
            mandatory_negative_keys=("energy_kj", "saturated_fat", "sodium"),
            excluded_child_tags=frozenset({"en:dried-products-to-be-rehydrated"}),
            allowed_tag_sources=_PROVISIONAL_ALLOWED_SOURCES_V2,
            specificity_priority=15,
            provisional_policy_ref="OWL-LAUNCH-2026-V3-STAGE2B",
            rationale="Ready meals, sandwiches, pizzas, and composite dishes per 100g.",
        ),
        CategoryDefinitionV3(
            category_id="provisional_soups_sauces_condiments_100g",
            domain="human_edible",
            status="provisional_launch",
            profile_id="soups_sauces_condiments_100g",
            required_basis="100g",
            alternate_basis_profile_ids={"100ml": "soups_sauces_condiments_100ml"},
            included_canonical_tags=frozenset(
                {
                    "en:soups",
                    "en:sauces",
                    "en:condiments",
                    "en:salted-spreads",
                    "en:pasta-sauces",
                    "en:dressings",
                    "en:ketchups",
                    "en:mayonnaises",
                    "en:mustards",
                }
            ),
            mandatory_negative_keys=("energy_kj", "sodium"),
            excluded_child_tags=frozenset(
                {
                    "en:dried-products-to-be-rehydrated",
                    "en:dehydrated-soups",
                    "en:bouillons",
                    "en:bouillon-cubes",
                    "en:broths",
                    "en:stocks",
                    "en:spices",
                    "en:herbs",
                    "en:herbs-and-spices",
                    "en:salts",
                }
            ),
            allowed_tag_sources=_PROVISIONAL_ALLOWED_SOURCES_V2,
            specificity_priority=10,
            provisional_policy_ref="OWL-LAUNCH-2026-V3-STAGE2B",
            rationale="Ready-to-eat soups, sauces, dressings, and savory condiments on declared label basis.",
        ),
        CategoryDefinitionV3(
            category_id="provisional_rehydrated_mixes_100ml",
            domain="human_edible",
            status="provisional_launch",
            profile_id="rehydrated_mixes_100ml",
            required_basis="100ml",
            alternate_basis_profile_ids={"100g": "rehydrated_mixes_100g"},
            included_canonical_tags=frozenset(
                {
                    "en:dehydrated-soups",
                    "en:instant-noodle-soups",
                    "en:dried-meals",
                    "en:bouillons",
                    "en:bouillon-cubes",
                    "en:bouillon-pots",
                    "en:bouillon-powders",
                    "en:dehydrated-broths",
                    "en:broths",
                    "en:stocks",
                    "en:cocoa-and-chocolate-powders",
                    "en:beverage-preparations",
                    "en:milk-powders",
                    "en:coffees",
                    "en:teas",
                    "en:drink-powders",
                    "en:instant-beverages",
                    "en:dry-mixes",
                }
            ),
            mandatory_negative_keys=("energy_kj",),
            excluded_child_tags=frozenset(),
            allowed_tag_sources=_PROVISIONAL_ALLOWED_SOURCES_V2,
            specificity_priority=35,
            provisional_policy_ref="OWL-LAUNCH-2026-V3-STAGE2B",
            rationale="Dehydrated mixes, bouillons, and drink powders scored ONLY when verified OFF v3.6 as_prepared nutrition exists.",
        ),
        CategoryDefinitionV3(
            category_id="provisional_culinary_sweeteners_100g",
            domain="human_edible",
            status="provisional_launch",
            profile_id="culinary_sweeteners_100g",
            required_basis="100g",
            alternate_basis_profile_ids={"100ml": "culinary_sweeteners_100ml"},
            included_canonical_tags=frozenset(
                {
                    "en:sweeteners",
                    "en:honeys",
                    "en:sugars",
                    "en:syrups",
                    "en:molasses",
                }
            ),
            mandatory_negative_keys=("energy_kj", "sugars_metric"),
            excluded_child_tags=frozenset(
                {
                    "en:artificially-sweetened-beverages",
                    "en:diet-beverages",
                    "en:beverage-preparations",
                    "en:sodas",
                }
            ),
            allowed_tag_sources=_PROVISIONAL_ALLOWED_SOURCES_V2,
            specificity_priority=30,
            provisional_policy_ref="OWL-LAUNCH-2026-V3-STAGE2B",
            rationale="Pure sugars, honey, syrups, and molasses capped to Grade D/E culinary reference band.",
        ),
    ),
)

_ALLOWED_SUGAR_BASES_V3 = set(get_args(SugarBasisV3))
