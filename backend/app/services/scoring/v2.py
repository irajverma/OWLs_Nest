"""Generic, strictly decoupled ScoreEngineV2 for OWL's Nest v2.0.0 architecture.

Separates deterministic evaluation mechanics from category/profile governance:
- Zero hardcoded nutrient thresholds, protein caps, or grade cutoffs live here.
- Every scoring rule comes from an explicit ProfileThresholdSpec inside a
  CategoryRegistrySnapshot (`DEFAULT_CATEGORY_REGISTRY_V2`).
- `DEFAULT_CATEGORY_REGISTRY_V2.approved_categories()` remains EMPTY until
  independent nutrition-expert sign-off; Wave-1 launch activates three explicit
  `provisional_launch` categories (`provisional_staple_solids_100g`,
  `provisional_non_dairy_beverages_100ml`, `provisional_plain_drinking_waters_100ml`)
  disclosed as OWL's provisional launch metric, while keeping uncertain,
  conflicting, excluded, and unreviewed categories fail-closed.
"""

from __future__ import annotations

import re
from collections.abc import Mapping
from decimal import Decimal
from typing import Any

from app.services.scoring.hashing import (
    _nutrient_to_dict,
    canonicalize_payload,
    sha256_canonical,
)
from app.services.scoring.registry_v2 import (
    DEFAULT_CATEGORY_REGISTRY_V2,
    CategoryRegistrySnapshot,
    ProfileThresholdSpec,
)
from app.services.scoring.taxonomy_v2 import contains_nns_evidence
from app.services.scoring.types import (
    ENGINE_VERSION_V2,
    GATE_4D_NUTRIENT_ORDER,
    OPTIONAL_POSITIVE_KEYS_LEXICAL,
    REQUIRED_NEGATIVE_KEYS_LEXICAL,
    ActiveBasis,
    RegistryEntryStatus,
    ScoringInputV2,
    ScoringNutrientSnapshot,
    ScoringObservationIntegrityError,
    ScoringResultV2,
    SugarBasisV2,
    UnsupportedScoringSourceError,
    WithholdingReasonV2,
)
from app.services.scoring.v1 import _collect_missing_inputs, _is_valid_decimal, _score_tiers

_HEX64_RE = re.compile(r"^[0-9a-f]{64}$")
_GATE_4D_NUTRIENT_ORDER_V2: tuple[str, ...] = (*GATE_4D_NUTRIENT_ORDER, "sugars")


def scoring_input_v2_to_payload(scoring_input: ScoringInputV2) -> dict[str, Any]:
    """Convert ScoringInputV2 to its canonical JSON-safe input_snapshot / hash payload."""
    nutrients_dicts = [
        _nutrient_to_dict(n)
        for n in sorted(scoring_input.nutrients, key=lambda item: (item.nutrient_key, item.basis))
    ]
    tags_sources_dict = {
        tag: list(classes) for tag, classes in sorted(scoring_input.tags_sources_canonical.items())
    }
    raw_prep = (
        dict(scoring_input.raw_aggregated_preparation)
        if isinstance(scoring_input.raw_aggregated_preparation, Mapping)
        else scoring_input.raw_aggregated_preparation
    )
    cls = scoring_input.classification
    classification_dict = {
        "broad_only_tags": list(cls.broad_only_tags),
        "classifier_rule_hash": cls.classifier_rule_hash,
        "classifier_version": cls.classifier_version,
        "conflict_detected": cls.conflict_detected,
        "domain": cls.domain,
        "eligibility": cls.eligibility,
        "evidence_signals": [
            {
                "field": sig.field,
                "mapped_domain": sig.mapped_domain,
                "raw_value": sig.raw_value,
                "source_layer": sig.source_layer,
                "weight": sig.weight,
            }
            for sig in cls.evidence_signals
        ],
        "reason_code": cls.reason_code,
        "specific_food_tags": list(cls.specific_food_tags),
        "veto_tags": list(cls.veto_tags),
    }
    return {
        "basis": scoring_input.basis,
        "categories_tags_state": scoring_input.categories_tags_state,
        "category_id": scoring_input.category_id,
        "category_provenance": scoring_input.category_provenance,
        "category_routing_rule_version": scoring_input.category_routing_rule_version,
        "category_status": scoring_input.category_status,
        "classification": classification_dict,
        "classifier_rule_hash": scoring_input.classifier_rule_hash,
        "classifier_rule_version": scoring_input.classifier_rule_version,
        "derivation_rule_version": scoring_input.derivation_rule_version,
        "engine_version": scoring_input.engine_version,
        "gate1_substage_stopped": scoring_input.gate1_substage_stopped,
        "input_completeness_stage": scoring_input.input_completeness_stage,
        "input_schema_version": scoring_input.input_schema_version,
        "normalized_additives_tags": list(scoring_input.normalized_additives_tags),
        "normalized_categories_tags": list(scoring_input.normalized_categories_tags),
        "nutrients": nutrients_dicts,
        "observation_hash_version": scoring_input.observation_hash_version,
        "observation_set_hash": scoring_input.observation_set_hash,
        "profile": scoring_input.profile,
        "profile_registry_hash": scoring_input.profile_registry_hash,
        "raw_aggregated_preparation": raw_prep,
        "raw_categories_tags_snapshot": scoring_input.raw_categories_tags_snapshot,
        "raw_product_type": dict(scoring_input.raw_product_type),
        "raw_schema_version": dict(scoring_input.raw_schema_version),
        "raw_v36_nutrition_state": scoring_input.raw_v36_nutrition_state,
        "registry_hash": scoring_input.registry_hash,
        "registry_version": scoring_input.registry_version,
        "serving_scaling_status": scoring_input.serving_scaling_status,
        "source_api_version": scoring_input.source_api_version,
        "source_schema_version": scoring_input.source_schema_version,
        "sugar_basis": scoring_input.sugar_basis,
        "tag_source_classification_rule_version": (
            scoring_input.tag_source_classification_rule_version
        ),
        "tags_sources_canonical": tags_sources_dict,
        "tags_sources_error_detail": scoring_input.tags_sources_error_detail,
        "tags_sources_state": scoring_input.tags_sources_state,
    }


def verify_input_snapshot_hash_v2(
    input_snapshot: Mapping[str, Any],
    expected_input_hash: str,
) -> bool:
    """Re-serialize a hydrated JSONB v2 input_snapshot canonically before hash comparison."""
    return sha256_canonical(input_snapshot) == expected_input_hash


def _verify_derived_snapshot_for_profile(
    snap: ScoringNutrientSnapshot,
    active_basis: ActiveBasis,
    profile: ProfileThresholdSpec,
) -> bool:
    spec = profile.derived_target_specs.get(snap.nutrient_key)
    if spec is None:
        return False
    if snap.derivation_note != spec.expected_note or snap.derivation_rule_version != "m1c-v1":
        return False
    up = snap.upstream
    if up is None or not up.upstream_present:
        return False
    if up.upstream_nutrient_key != spec.expected_upstream_key:
        return False
    if up.upstream_basis != active_basis:
        return False
    if up.upstream_data_state != "known":
        return False
    if up.upstream_value_origin not in ("declared", "inferred"):
        return False
    if up.upstream_unit != spec.expected_upstream_unit:
        return False
    if not _is_valid_decimal(up.upstream_value):
        return False
    return snap.value == spec.expected_value(up.upstream_value)


class ScoreEngineV2:
    """Generic OWL's Nest v2.0.0 engine separating mechanics from scientific calibration."""

    engine_version: str = ENGINE_VERSION_V2

    def __init__(
        self,
        *,
        registry: CategoryRegistrySnapshot = DEFAULT_CATEGORY_REGISTRY_V2,
    ) -> None:
        self._registry = registry

    @property
    def registry(self) -> CategoryRegistrySnapshot:
        """Return the immutable CategoryRegistrySnapshot bound to this engine."""
        return self._registry

    def serialize_scoring_input(self, scoring_input: ScoringInputV2) -> str:
        """Serialize ScoringInputV2 into canonical compact ASCII JSON."""
        return canonicalize_payload(scoring_input_v2_to_payload(scoring_input))

    def compute_input_hash(self, scoring_input: ScoringInputV2) -> str:
        """Compute deterministic SHA-256 input_hash over canonical ScoringInputV2."""
        return sha256_canonical(scoring_input_v2_to_payload(scoring_input))

    def evaluate_score(self, scoring_input: ScoringInputV2) -> ScoringResultV2:
        """Evaluate Gate 0-5 deterministically without unapproved profile assumptions."""
        if scoring_input.source_api_version != "v3.6":
            raise UnsupportedScoringSourceError(
                f"v2.0.0 rejects non-v3.6 source_api_version={scoring_input.source_api_version!r}."
            )
        if (
            scoring_input.observation_hash_version is None
            or scoring_input.observation_set_hash is None
        ):
            raise ScoringObservationIntegrityError(
                "Missing observation hash metadata in ScoringInputV2."
            )
        if scoring_input.observation_hash_version != "obs-v2":
            raise ScoringObservationIntegrityError(
                f"Unsupported observation_hash_version={scoring_input.observation_hash_version!r}."
            )
        if type(scoring_input.observation_set_hash) is not str or not _HEX64_RE.fullmatch(
            scoring_input.observation_set_hash
        ):
            raise ScoringObservationIntegrityError(
                f"Invalid observation_set_hash format: {scoring_input.observation_set_hash!r}."
            )
        if scoring_input.registry_hash != self._registry.registry_hash:
            raise ValueError(
                "ScoringInputV2 registry_hash does not match engine CategoryRegistrySnapshot."
            )

        input_hash = self.compute_input_hash(scoring_input)
        cls = scoring_input.classification

        def _withhold(
            reason: WithholdingReasonV2,
            *,
            category_id: str | None = None,
            profile: str | None = None,
            basis: ActiveBasis | None = None,
            sugar_basis: SugarBasisV2 | None = None,
            missing_inputs: tuple[str, ...] = (),
            warnings: tuple[str, ...] = (),
            negative_points: int | None = None,
            protein_capped: bool = False,
            policy_status: RegistryEntryStatus | None = None,
        ) -> ScoringResultV2:
            return ScoringResultV2(
                engine_version=self.engine_version,
                input_hash=input_hash,
                classification_domain=cls.domain,
                category_id=category_id,
                registry_hash=self._registry.registry_hash,
                classifier_rule_hash=cls.classifier_rule_hash,
                scoreable=False,
                profile=profile,
                basis=basis,
                sugar_basis=sugar_basis,
                is_interval=False,
                score=None,
                score_min=None,
                score_max=None,
                grade=None,
                grade_min=None,
                grade_max=None,
                withholding_reason=reason,
                missing_inputs=missing_inputs,
                warnings=warnings,
                negative_points=negative_points,
                positive_points_min=None,
                positive_points_max=None,
                protein_capped=protein_capped,
                policy_status=policy_status,
            )

        # Gate 0: Product Domain Safety Classification
        if cls.domain == "animal_pet_food":
            return _withhold("animal_pet_food")
        if cls.domain == "non_food":
            return _withhold("non_food_product")
        if cls.domain != "human_edible":
            if cls.conflict_detected:
                return _withhold("conflicting_product_classification")
            return _withhold("insufficient_classification_evidence")

        # Gate 1: Envelope, schema, categories structure, v3.6 container & preparation
        if scoring_input.raw_product_type != {"present": True, "type": "str", "value": "food"}:
            return _withhold("unsupported_product_type")
        if (
            scoring_input.raw_schema_version != {"present": True, "type": "int", "value": 1004}
            or type(scoring_input.source_schema_version) is not int
            or scoring_input.source_schema_version != 1004
        ):
            return _withhold("unsupported_source_schema_version")
        if scoring_input.categories_tags_state == "malformed":
            return _withhold("malformed_categories_tags")
        if scoring_input.categories_tags_state != "valid":
            return _withhold("missing_categories_tags")
        if scoring_input.raw_v36_nutrition_state == "unsupported_preparation":
            return _withhold("unsupported_nutrition_preparation")
        if (
            scoring_input.raw_v36_nutrition_state != "present_as_sold"
            or scoring_input.raw_aggregated_preparation
            != {"present": True, "type": "str", "value": "as_sold"}
        ):
            return _withhold("missing_or_invalid_v36_nutrition")

        # Gate 2: Registry human_edible policy exclusions (not non_food)
        all_casefolded = set(cls.specific_food_tags) | set(cls.broad_only_tags)
        if self._registry.find_policy_exclusions(all_casefolded):
            return _withhold("excluded_human_category")

        # Gate 3: Provenance check & Controlled Category Registry resolution
        if scoring_input.category_provenance == "attributed_unknown_source":
            return _withhold("unknown_category_provenance_source")
        if scoring_input.tags_sources_state != "present":
            return _withhold("ambiguous_category")

        resolution = self._registry.resolve_category(scoring_input.tags_sources_canonical)
        if resolution.outcome == "pending_scientific_review":
            return _withhold(
                "category_pending_scientific_review",
                policy_status="scientific_review",
            )
        if resolution.outcome == "ambiguous_category":
            return _withhold("ambiguous_category")
        if (
            resolution.outcome not in ("resolved_approved", "resolved_provisional")
            or resolution.category is None
        ):
            return _withhold("unsupported_category")

        category = resolution.category
        if (
            category.status not in ("approved", "provisional_launch")
            or category.profile_id is None
            or category.required_basis is None
        ):
            return _withhold(
                "category_pending_scientific_review",
                policy_status="scientific_review",
            )

        profile_spec = self._registry.profile_registry.get(category.profile_id)
        if profile_spec is None or profile_spec.calibration_status not in (
            "approved",
            "provisional_launch",
        ):
            return _withhold(
                "category_pending_scientific_review",
                policy_status="scientific_review",
            )

        active_cat_id = category.category_id
        active_profile = profile_spec.profile_id
        active_basis = category.required_basis
        active_policy_status = category.status

        if profile_spec.excludes_nns_beverages and contains_nns_evidence(
            scoring_input.normalized_categories_tags,
            scoring_input.normalized_additives_tags,
        ):
            return _withhold(
                "non_nutritive_sweeteners_not_scored",
                category_id=active_cat_id,
                profile=active_profile,
                basis=active_basis,
                policy_status=active_policy_status,
            )

        if scoring_input.serving_scaling_status == "blocked_conflict":
            return _withhold(
                "invalid_or_conflicting_required_nutrient",
                category_id=active_cat_id,
                profile=active_profile,
                basis=active_basis,
            )
        if scoring_input.serving_scaling_status == "blocked_unit_mismatch":
            return _withhold(
                "mismatched_nutrient_basis",
                category_id=active_cat_id,
                profile=active_profile,
                basis=active_basis,
            )
        if len(scoring_input.nutrients) == 0:
            return _withhold(
                "missing_required_basis_nutrition",
                category_id=active_cat_id,
                profile=active_profile,
                basis=active_basis,
            )

        by_key = {n.nutrient_key: n for n in scoring_input.nutrients}
        missing_inputs = _collect_missing_inputs(by_key, active_basis)

        # Gate 4a-4c: explicit error / applicability states
        for key in REQUIRED_NEGATIVE_KEYS_LEXICAL:
            row = by_key.get(key)
            if row is not None and row.row_present:
                if row.data_state in ("invalid", "conflicting") or row.data_state not in (
                    "known",
                    "unknown",
                    "not_declared",
                    "not_applicable",
                ):
                    return _withhold(
                        "invalid_or_conflicting_required_nutrient",
                        category_id=active_cat_id,
                        profile=active_profile,
                        basis=active_basis,
                        missing_inputs=missing_inputs,
                    )
                if row.data_state == "not_applicable":
                    return _withhold(
                        "not_applicable_required_nutrient",
                        category_id=active_cat_id,
                        profile=active_profile,
                        basis=active_basis,
                        missing_inputs=missing_inputs,
                    )

        sugars = by_key.get("sugars")
        if sugars is not None and sugars.row_present:
            if sugars.data_state in ("invalid", "conflicting") or sugars.data_state not in (
                "known",
                "unknown",
                "not_declared",
                "not_applicable",
            ):
                return _withhold(
                    "conflicting_or_invalid_total_sugars",
                    category_id=active_cat_id,
                    profile=active_profile,
                    basis=active_basis,
                    missing_inputs=missing_inputs,
                )
            if sugars.data_state == "known" and (
                sugars.value_origin not in ("declared", "inferred")
                or not _is_valid_decimal(sugars.value)
            ):
                return _withhold(
                    "conflicting_or_invalid_total_sugars",
                    category_id=active_cat_id,
                    profile=active_profile,
                    basis=active_basis,
                    missing_inputs=missing_inputs,
                )

        for key in OPTIONAL_POSITIVE_KEYS_LEXICAL:
            row = by_key.get(key)
            if row is not None and row.row_present:
                if row.data_state in ("invalid", "conflicting") or row.data_state not in (
                    "known",
                    "unknown",
                    "not_declared",
                    "not_applicable",
                ):
                    return _withhold(
                        "invalid_or_conflicting_positive_nutrient",
                        category_id=active_cat_id,
                        profile=active_profile,
                        basis=active_basis,
                        missing_inputs=missing_inputs,
                    )
                if row.data_state == "not_applicable":
                    return _withhold(
                        "not_applicable_positive_nutrient",
                        category_id=active_cat_id,
                        profile=active_profile,
                        basis=active_basis,
                        missing_inputs=missing_inputs,
                    )

        # Gate 4d: structural, unit, numeric, and derived integrity via ProfileThresholdSpec
        for key in _GATE_4D_NUTRIENT_ORDER_V2:
            row = by_key.get(key)
            if row is None or not row.row_present or row.data_state != "known":
                continue
            if row.value_origin not in ("declared", "inferred", "derived"):
                return _withhold(
                    "ineligible_value_origin",
                    category_id=active_cat_id,
                    profile=active_profile,
                    basis=active_basis,
                    missing_inputs=missing_inputs,
                )
            if row.basis != active_basis:
                return _withhold(
                    "mismatched_nutrient_basis",
                    category_id=active_cat_id,
                    profile=active_profile,
                    basis=active_basis,
                    missing_inputs=missing_inputs,
                )
            expected_unit = profile_spec.expected_units.get(key)
            if expected_unit is not None and row.unit != expected_unit:
                return _withhold(
                    "unsupported_nutrient_unit",
                    category_id=active_cat_id,
                    profile=active_profile,
                    basis=active_basis,
                    missing_inputs=missing_inputs,
                )
            if not _is_valid_decimal(row.value):
                return _withhold(
                    "ineligible_numeric_value",
                    category_id=active_cat_id,
                    profile=active_profile,
                    basis=active_basis,
                    missing_inputs=missing_inputs,
                )
            if row.value_origin == "derived" and not _verify_derived_snapshot_for_profile(
                row, active_basis, profile_spec
            ):
                return _withhold(
                    "ineligible_derived_nutrient",
                    category_id=active_cat_id,
                    profile=active_profile,
                    basis=active_basis,
                    missing_inputs=missing_inputs,
                )

        # Special zero-energy profile mode (e.g., future approved plain drinking water).
        warnings: list[str] = []
        if profile_spec.requires_strict_zero_energy_macros:
            for key in ("energy_kj", "saturated_fat", "sugars", "added_sugars"):
                row = by_key.get(key)
                if (
                    row is not None
                    and row.row_present
                    and row.data_state == "known"
                    and _is_valid_decimal(row.value)
                    and row.value > Decimal("0")
                ):
                    return _withhold(
                        "invalid_or_conflicting_required_nutrient",
                        category_id=active_cat_id,
                        profile=active_profile,
                        basis=active_basis,
                        missing_inputs=missing_inputs,
                    )
            sodium_row = by_key.get("sodium")
            sodium_pts = (
                _score_tiers(sodium_row.value * Decimal("1000"), profile_spec.sodium_mg_tiers)
                if (
                    sodium_row is not None
                    and sodium_row.row_present
                    and sodium_row.data_state == "known"
                    and _is_valid_decimal(sodium_row.value)
                )
                else 0
            )
            water_score = profile_spec.scale_spec.compute_score(
                negative_points=sodium_pts,
                positive_points=0,
            )
            return ScoringResultV2(
                engine_version=self.engine_version,
                input_hash=input_hash,
                classification_domain=cls.domain,
                category_id=active_cat_id,
                registry_hash=self._registry.registry_hash,
                classifier_rule_hash=cls.classifier_rule_hash,
                scoreable=True,
                profile=active_profile,
                basis=active_basis,
                sugar_basis="water_zero_declared",
                is_interval=False,
                score=water_score,
                score_min=None,
                score_max=None,
                grade=profile_spec.scale_spec.map_grade(water_score),
                grade_min=None,
                grade_max=None,
                withholding_reason=None,
                missing_inputs=missing_inputs,
                warnings=("plain_water_reference_profile",),
                negative_points=sodium_pts,
                positive_points_min=0,
                positive_points_max=0,
                protein_capped=False,
                policy_status=active_policy_status,
            )

        # Gate 4e: mandatory required negative nutrients
        for key in ("energy_kj", "saturated_fat", "sodium"):
            row = by_key.get(key)
            if row is None or not row.row_present or row.data_state in ("unknown", "not_declared"):
                return _withhold(
                    "missing_required_negative_nutrient",
                    category_id=active_cat_id,
                    profile=active_profile,
                    basis=active_basis,
                    missing_inputs=missing_inputs,
                )

        added_sugars_row = by_key.get("added_sugars")
        has_added_sugars = (
            added_sugars_row is not None
            and added_sugars_row.row_present
            and added_sugars_row.data_state == "known"
        )
        has_total_sugars = (
            sugars is not None
            and sugars.row_present
            and sugars.data_state == "known"
            and sugars.unit == profile_spec.expected_units.get("sugars", "g")
        )

        sugar_points_candidates: tuple[int, ...]
        resolved_sugar_basis: SugarBasisV2
        if has_added_sugars:
            assert added_sugars_row is not None
            if has_total_sugars:
                assert sugars is not None
                if added_sugars_row.value > sugars.value + Decimal("0.5"):
                    return _withhold(
                        "added_sugars_exceeds_total_sugars",
                        category_id=active_cat_id,
                        profile=active_profile,
                        basis=active_basis,
                        missing_inputs=missing_inputs,
                    )
            else:
                warnings.append("total_sugars_unavailable_for_added_sugars_crosscheck")
            sugar_points_candidates = (
                _score_tiers(added_sugars_row.value, profile_spec.sugars_tiers),
            )
            resolved_sugar_basis = "added_sugars"
        elif profile_spec.allows_bounded_total_sugars_interval and has_total_sugars:
            assert sugars is not None
            max_sugar_pts = _score_tiers(sugars.value, profile_spec.sugars_tiers)
            sugar_points_candidates = tuple(range(0, max_sugar_pts + 1))
            resolved_sugar_basis = "bounded_total_sugars_interval"
            warnings.append("added_sugars_bounded_by_total_sugars")
        else:
            return _withhold(
                "missing_or_ineligible_added_sugars",
                category_id=active_cat_id,
                profile=active_profile,
                basis=active_basis,
                missing_inputs=missing_inputs,
            )

        # Gate 5: Generic parameterized point calculation & uncertainty bounds
        n_energy = _score_tiers(by_key["energy_kj"].value, profile_spec.energy_kj_tiers)
        n_sat_fat = _score_tiers(by_key["saturated_fat"].value, profile_spec.saturated_fat_tiers)
        n_sodium = _score_tiers(
            by_key["sodium"].value * Decimal("1000"), profile_spec.sodium_mg_tiers
        )

        fiber_row = by_key.get("fiber")
        s_fiber: tuple[int, ...] = (
            (_score_tiers(fiber_row.value, profile_spec.fiber_tiers),)
            if (fiber_row is not None and fiber_row.row_present and fiber_row.data_state == "known")
            else (0, len(profile_spec.fiber_tiers))
        )

        prot_row = by_key.get("proteins")
        s_prot: tuple[int, ...] = (
            (_score_tiers(prot_row.value, profile_spec.proteins_tiers),)
            if (prot_row is not None and prot_row.row_present and prot_row.data_state == "known")
            else (0, len(profile_spec.proteins_tiers))
        )

        candidate_scores: list[Decimal] = []
        negative_totals: list[int] = []
        positive_totals: list[int] = []
        any_protein_capped = False

        cap_cutoff = profile_spec.protein_cap_min_negative_points
        for n_sugars in sugar_points_candidates:
            total_n = n_energy + n_sat_fat + n_sodium + n_sugars
            negative_totals.append(total_n)
            capped = cap_cutoff is not None and total_n >= cap_cutoff
            if capped:
                any_protein_capped = True
            for f_pts in s_fiber:
                for p_pts in s_prot:
                    elig_p = 0 if capped else p_pts
                    total_p = f_pts + elig_p
                    positive_totals.append(total_p)
                    candidate_scores.append(
                        profile_spec.scale_spec.compute_score(
                            negative_points=total_n,
                            positive_points=total_p,
                        )
                    )

        raw_min = min(candidate_scores)
        raw_max = max(candidate_scores)
        n_rep = max(negative_totals)
        p_min = min(positive_totals)
        p_max = max(positive_totals)

        if raw_max - raw_min > profile_spec.max_score_interval_width:
            withholding_code: WithholdingReasonV2 = (
                "withheld_uncertainty_interval_too_wide"
                if resolved_sugar_basis == "bounded_total_sugars_interval"
                else "withheld_insufficient_positive_data"
            )
            return _withhold(
                withholding_code,
                category_id=active_cat_id,
                profile=active_profile,
                basis=active_basis,
                sugar_basis=resolved_sugar_basis,
                missing_inputs=missing_inputs,
                warnings=tuple(warnings),
                negative_points=n_rep,
                protein_capped=any_protein_capped,
                policy_status=active_policy_status,
            )

        if raw_min == raw_max:
            return ScoringResultV2(
                engine_version=self.engine_version,
                input_hash=input_hash,
                classification_domain=cls.domain,
                category_id=active_cat_id,
                registry_hash=self._registry.registry_hash,
                classifier_rule_hash=cls.classifier_rule_hash,
                scoreable=True,
                profile=active_profile,
                basis=active_basis,
                sugar_basis=resolved_sugar_basis,
                is_interval=False,
                score=raw_min,
                score_min=None,
                score_max=None,
                grade=profile_spec.scale_spec.map_grade(raw_min),
                grade_min=None,
                grade_max=None,
                withholding_reason=None,
                missing_inputs=missing_inputs,
                warnings=tuple(warnings),
                negative_points=n_rep,
                positive_points_min=p_min,
                positive_points_max=p_max,
                protein_capped=any_protein_capped,
                policy_status=active_policy_status,
            )

        g_min = profile_spec.scale_spec.map_grade(raw_min)
        g_max = profile_spec.scale_spec.map_grade(raw_max)
        return ScoringResultV2(
            engine_version=self.engine_version,
            input_hash=input_hash,
            classification_domain=cls.domain,
            category_id=active_cat_id,
            registry_hash=self._registry.registry_hash,
            classifier_rule_hash=cls.classifier_rule_hash,
            scoreable=True,
            profile=active_profile,
            basis=active_basis,
            sugar_basis=resolved_sugar_basis,
            is_interval=True,
            score=None,
            score_min=raw_min,
            score_max=raw_max,
            grade=g_min if g_min == g_max else None,
            grade_min=g_min,
            grade_max=g_max,
            withholding_reason=None,
            missing_inputs=missing_inputs,
            warnings=tuple(warnings),
            negative_points=n_rep,
            positive_points_min=p_min,
            positive_points_max=p_max,
            protein_capped=any_protein_capped,
            policy_status=active_policy_status,
        )
