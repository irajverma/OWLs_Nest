"""Pure ScoreEngineV1_1 implementing OWL's Nest Stage 3B v1.1.0 Methodology Addendum."""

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
from app.services.scoring.taxonomy import EXCLUSION_TAGS
from app.services.scoring.types import (
    ENGINE_VERSION_V1_1,
    GATE_4D_NUTRIENT_ORDER,
    OPTIONAL_POSITIVE_KEYS_LEXICAL,
    REQUIRED_NEGATIVE_KEYS_LEXICAL,
    ActiveBasis,
    ScoringInputV1_1,
    ScoringObservationIntegrityError,
    ScoringProfile,
    ScoringResult,
    SugarBasis,
    UnsupportedScoringSourceError,
    WithholdingReasonV1_1,
)
from app.services.scoring.v1 import (
    _BEVERAGE_ADDED_SUGARS_TIERS,
    _BEVERAGE_ENERGY_TIERS,
    _BEVERAGE_PROTEIN_TIERS,
    _EXPECTED_UNITS,
    _FIBER_TIERS,
    _SAT_FAT_TIERS,
    _SODIUM_MG_TIERS,
    _SOLID_ADDED_SUGARS_TIERS,
    _SOLID_ENERGY_TIERS,
    _SOLID_PROTEIN_TIERS,
    _collect_missing_inputs,
    _finalize_score,
    _is_valid_decimal,
    _map_grade,
    _score_tiers,
    _verify_derived_snapshot,
)

_HEX64_RE = re.compile(r"^[0-9a-f]{64}$")


def scoring_input_v1_1_to_payload(scoring_input: ScoringInputV1_1) -> dict[str, Any]:
    """Convert ScoringInputV1_1 to its single canonical JSON dict / input_snapshot contract."""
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
    return {
        "basis": scoring_input.basis,
        "categories_tags_state": scoring_input.categories_tags_state,
        "category_provenance": scoring_input.category_provenance,
        "category_routing_rule_version": scoring_input.category_routing_rule_version,
        "derivation_rule_version": scoring_input.derivation_rule_version,
        "engine_version": scoring_input.engine_version,
        "gate1_substage_stopped": scoring_input.gate1_substage_stopped,
        "input_completeness_stage": scoring_input.input_completeness_stage,
        "input_schema_version": scoring_input.input_schema_version,
        "normalized_categories_tags": list(scoring_input.normalized_categories_tags),
        "nutrients": nutrients_dicts,
        "observation_hash_version": scoring_input.observation_hash_version,
        "observation_set_hash": scoring_input.observation_set_hash,
        "profile": scoring_input.profile,
        "raw_aggregated_preparation": raw_prep,
        "raw_categories_tags_snapshot": scoring_input.raw_categories_tags_snapshot,
        "raw_product_type": dict(scoring_input.raw_product_type),
        "raw_schema_version": dict(scoring_input.raw_schema_version),
        "raw_v36_nutrition_state": scoring_input.raw_v36_nutrition_state,
        "source_api_version": scoring_input.source_api_version,
        "source_schema_version": scoring_input.source_schema_version,
        "sugar_basis": scoring_input.sugar_basis,
        "tag_source_classification_rule_version": (
            scoring_input.tag_source_classification_rule_version
        ),
        "tag_source_rule_hash": scoring_input.tag_source_rule_hash,
        "tags_sources_canonical": tags_sources_dict,
        "tags_sources_error_detail": scoring_input.tags_sources_error_detail,
        "tags_sources_state": scoring_input.tags_sources_state,
        "taxonomy_hash": scoring_input.taxonomy_hash,
    }


def verify_input_snapshot_hash(
    input_snapshot: Mapping[str, Any],
    expected_input_hash: str,
) -> bool:
    """Re-serialize a hydrated JSONB input_snapshot canonically before hash comparison."""
    return sha256_canonical(input_snapshot) == expected_input_hash


class ScoreEngineV1_1:
    """OWL's Nest v1.1.0 scoring engine for OFF API v3.6 (D-021)."""

    engine_version: str = ENGINE_VERSION_V1_1

    def serialize_scoring_input(self, scoring_input: ScoringInputV1_1) -> str:
        """Serialize ScoringInputV1_1 into its canonical compact ASCII JSON string."""
        return canonicalize_payload(scoring_input_v1_1_to_payload(scoring_input))

    def compute_input_hash(self, scoring_input: ScoringInputV1_1) -> str:
        """Compute deterministic SHA-256 input_hash over canonical ScoringInputV1_1."""
        return sha256_canonical(scoring_input_v1_1_to_payload(scoring_input))

    def evaluate_score(self, scoring_input: ScoringInputV1_1) -> ScoringResult:
        """Evaluate Gate 1-5 strictly for OFF v3.6 inputs (no legacy v3 fallback)."""
        if scoring_input.source_api_version != "v3.6":
            raise UnsupportedScoringSourceError(
                f"v1.1.0 rejects non-v3.6 source_api_version={scoring_input.source_api_version!r}."
            )
        if (
            scoring_input.observation_hash_version is None
            or scoring_input.observation_set_hash is None
        ):
            raise ScoringObservationIntegrityError(
                "Missing observation hash metadata in ScoringInputV1_1."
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

        input_hash = self.compute_input_hash(scoring_input)

        def _withhold(
            reason: WithholdingReasonV1_1,
            *,
            profile: ScoringProfile | None = None,
            basis: ActiveBasis | None = None,
            sugar_basis: SugarBasis | None = None,
            missing_inputs: tuple[str, ...] = (),
            warnings: tuple[str, ...] = (),
            negative_points: int | None = None,
            protein_capped: bool = False,
        ) -> ScoringResult:
            return ScoringResult(
                engine_version=self.engine_version,
                input_hash=input_hash,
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
            )

        # Gate 1(1a)-(1e)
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

        # Gate 2: universal exclusion checks ONLY across normalized_categories_tags & tags_sources
        if any(tag in EXCLUSION_TAGS for tag in scoring_input.normalized_categories_tags) or any(
            tag in EXCLUSION_TAGS for tag in scoring_input.tags_sources_canonical
        ):
            return _withhold("out_of_profile_coverage")

        # Gate 3: provenance, unknown-source rejection, allowlist & profile/basis resolution
        if scoring_input.category_provenance == "attributed_unknown_source":
            return _withhold("unknown_category_provenance_source")

        if (
            scoring_input.tags_sources_state != "present"
            or scoring_input.category_provenance != "attributed_accepted"
            or scoring_input.profile is None
            or scoring_input.basis is None
            or len(scoring_input.nutrients) == 0
        ):
            return _withhold("ambiguous_category")

        active_profile = scoring_input.profile
        active_basis = scoring_input.basis
        by_key = {n.nutrient_key: n for n in scoring_input.nutrients}
        missing_inputs = _collect_missing_inputs(by_key, active_basis)

        # Gate 4a: explicit error/applicability states on required negative nutrients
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
                        profile=active_profile,
                        basis=active_basis,
                        missing_inputs=missing_inputs,
                    )
                if row.data_state == "not_applicable":
                    return _withhold(
                        "not_applicable_required_nutrient",
                        profile=active_profile,
                        basis=active_basis,
                        missing_inputs=missing_inputs,
                    )

        # Gate 4b: total-sugars validation strictly before unit/comparability decisions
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
                    profile=active_profile,
                    basis=active_basis,
                    missing_inputs=missing_inputs,
                )

        # Gate 4c: explicit error/applicability states on optional positive nutrients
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
                        profile=active_profile,
                        basis=active_basis,
                        missing_inputs=missing_inputs,
                    )
                if row.data_state == "not_applicable":
                    return _withhold(
                        "not_applicable_positive_nutrient",
                        profile=active_profile,
                        basis=active_basis,
                        missing_inputs=missing_inputs,
                    )

        # Gate 4d: origin (both packaging='declared' & manufacturer='inferred'), basis, unit, numeric
        for key in GATE_4D_NUTRIENT_ORDER:
            row = by_key.get(key)
            if row is None or not row.row_present or row.data_state != "known":
                continue
            if row.value_origin not in ("declared", "inferred", "derived"):
                return _withhold(
                    "ineligible_value_origin",
                    profile=active_profile,
                    basis=active_basis,
                    missing_inputs=missing_inputs,
                )
            if row.basis != active_basis:
                return _withhold(
                    "mismatched_nutrient_basis",
                    profile=active_profile,
                    basis=active_basis,
                    missing_inputs=missing_inputs,
                )
            if row.unit != _EXPECTED_UNITS[key]:
                return _withhold(
                    "unsupported_nutrient_unit",
                    profile=active_profile,
                    basis=active_basis,
                    missing_inputs=missing_inputs,
                )
            if not _is_valid_decimal(row.value):
                return _withhold(
                    "ineligible_numeric_value",
                    profile=active_profile,
                    basis=active_basis,
                    missing_inputs=missing_inputs,
                )
            if row.value_origin == "derived" and not _verify_derived_snapshot(row, active_basis):
                return _withhold(
                    "ineligible_derived_nutrient",
                    profile=active_profile,
                    basis=active_basis,
                    missing_inputs=missing_inputs,
                )

        # Gate 4e: missing required negative nutrients
        for key in ("energy_kj", "saturated_fat", "sodium"):
            row = by_key.get(key)
            if row is None or not row.row_present or row.data_state in ("unknown", "not_declared"):
                return _withhold(
                    "missing_required_negative_nutrient",
                    profile=active_profile,
                    basis=active_basis,
                    missing_inputs=missing_inputs,
                )

        added_sugars_row = by_key.get("added_sugars")
        if (
            added_sugars_row is None
            or not added_sugars_row.row_present
            or added_sugars_row.data_state in ("unknown", "not_declared")
        ):
            return _withhold(
                "missing_or_ineligible_added_sugars",
                profile=active_profile,
                basis=active_basis,
                missing_inputs=missing_inputs,
                warnings=("total_sugars_proxy_disabled:insufficient_ingredient_evidence",),
            )

        # Gate 4f: same-basis added_sugars <= sugars + 0.5g consistency check
        warnings: list[str] = []
        added_sugars_val: Decimal = added_sugars_row.value
        if (
            sugars is not None
            and sugars.row_present
            and sugars.data_state == "known"
            and sugars.unit == "g"
        ):
            if added_sugars_val > sugars.value + Decimal("0.5"):
                return _withhold(
                    "added_sugars_exceeds_total_sugars",
                    profile=active_profile,
                    basis=active_basis,
                    missing_inputs=missing_inputs,
                )
        else:
            warnings.append("total_sugars_unavailable_for_added_sugars_crosscheck")

        if scoring_input.sugar_basis != "added_sugars":
            return _withhold(
                "missing_or_ineligible_added_sugars",
                profile=active_profile,
                basis=active_basis,
                sugar_basis=None,
                missing_inputs=missing_inputs,
            )

        # Gate 5: point calculation & joint positive interval enumeration
        energy_val: Decimal = by_key["energy_kj"].value
        sat_fat_val: Decimal = by_key["saturated_fat"].value
        sodium_mg_val: Decimal = by_key["sodium"].value * Decimal("1000")

        if active_profile == "general_solid_foods_100g":
            n_energy = _score_tiers(energy_val, _SOLID_ENERGY_TIERS)
            n_sugars = _score_tiers(added_sugars_val, _SOLID_ADDED_SUGARS_TIERS)
            protein_tiers = _SOLID_PROTEIN_TIERS
        else:
            n_energy = _score_tiers(energy_val, _BEVERAGE_ENERGY_TIERS)
            n_sugars = _score_tiers(added_sugars_val, _BEVERAGE_ADDED_SUGARS_TIERS)
            protein_tiers = _BEVERAGE_PROTEIN_TIERS

        n_sat_fat = _score_tiers(sat_fat_val, _SAT_FAT_TIERS)
        n_sodium = _score_tiers(sodium_mg_val, _SODIUM_MG_TIERS)
        total_n = n_energy + n_sat_fat + n_sugars + n_sodium
        protein_capped = total_n >= 11

        fiber_row = by_key.get("fiber")
        if fiber_row is not None and fiber_row.row_present and fiber_row.data_state == "known":
            s_fiber: tuple[int, ...] = (_score_tiers(fiber_row.value, _FIBER_TIERS),)
        else:
            s_fiber = (0, 5)

        prot_row = by_key.get("proteins")
        if prot_row is not None and prot_row.row_present and prot_row.data_state == "known":
            s_prot: tuple[int, ...] = (_score_tiers(prot_row.value, protein_tiers),)
        else:
            s_prot = (0, 5)

        candidate_scores: list[Decimal] = []
        positive_totals: list[int] = []
        for f_pts in s_fiber:
            for p_pts in s_prot:
                elig_p = 0 if protein_capped else p_pts
                total_p = f_pts + elig_p
                positive_totals.append(total_p)
                net = total_n - total_p
                raw_score = (Decimal("100") * (Decimal("40") - Decimal(net))) / Decimal("50")
                candidate_scores.append(_finalize_score(raw_score))

        raw_min = min(candidate_scores)
        raw_max = max(candidate_scores)
        p_min = min(positive_totals)
        p_max = max(positive_totals)

        if raw_max - raw_min > Decimal("10.00"):
            return _withhold(
                "withheld_insufficient_positive_data",
                profile=active_profile,
                basis=active_basis,
                sugar_basis="added_sugars",
                missing_inputs=missing_inputs,
                warnings=tuple(warnings),
                negative_points=total_n,
                protein_capped=protein_capped,
            )

        if raw_min == raw_max:
            return ScoringResult(
                engine_version=self.engine_version,
                input_hash=input_hash,
                scoreable=True,
                profile=active_profile,
                basis=active_basis,
                sugar_basis="added_sugars",
                is_interval=False,
                score=raw_min,
                score_min=None,
                score_max=None,
                grade=_map_grade(raw_min),
                grade_min=None,
                grade_max=None,
                withholding_reason=None,
                missing_inputs=missing_inputs,
                warnings=tuple(warnings),
                negative_points=total_n,
                positive_points_min=p_min,
                positive_points_max=p_max,
                protein_capped=protein_capped,
            )

        g_min = _map_grade(raw_min)
        g_max = _map_grade(raw_max)
        return ScoringResult(
            engine_version=self.engine_version,
            input_hash=input_hash,
            scoreable=True,
            profile=active_profile,
            basis=active_basis,
            sugar_basis="added_sugars",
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
            negative_points=total_n,
            positive_points_min=p_min,
            positive_points_max=p_max,
            protein_capped=protein_capped,
        )
