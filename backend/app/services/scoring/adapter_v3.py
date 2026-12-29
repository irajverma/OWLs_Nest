"""Adapter building canonical ScoringInputV3 for available-data v3.0.0 scoring."""

from __future__ import annotations

import re
from collections.abc import Mapping
from decimal import ROUND_HALF_UP, Decimal
from typing import TYPE_CHECKING, Any, Literal

from app.services.nutrition_processor import _KJ_PER_KCAL
from app.services.scoring.adapter import _build_upstream_snapshot, _extract_categories_tags
from app.services.scoring.adapter_v1_1 import (
    _encode_raw_categories_snapshot,
    _inspect_v36_container_and_prep,
    verify_v36_observation_integrity,
)
from app.services.scoring.adapter_v2 import (
    _ENERGY_TOLERANCE_FLOOR_KJ,
    _MACRO_TOLERANCE_G,
    _NUMERIC_12_4_LIMIT,
    _SALT_PER_SODIUM,
    _SALT_TOLERANCE_FLOOR_G,
    _V36_MASS_UNIT_FACTORS,
    _canonicalize_zero,
    _cross_check_scaled_against_agg,
    _derived_pairs_consistent,
    _extract_agg_canonical_values,
    _extract_tags_sources_v2,
    _pairs_consistent,
    _parse_finite_decimal,
    _parse_positive_decimal,
)
from app.services.scoring.hashing import _encode_raw_product_type, _encode_raw_schema_version
from app.services.scoring.registry_v3 import (
    DEFAULT_CATEGORY_REGISTRY_V3,
    CategoryRegistrySnapshotV3,
    ProfileThresholdSpecV3,
)
from app.services.scoring.taxonomy_v3 import classify_product_v3
from app.services.scoring.types import (
    CATEGORY_ROUTING_RULE_VERSION_V3,
    CLASSIFIER_RULE_VERSION_V3,
    DERIVATION_RULE_VERSION_M1C_V1,
    ENGINE_VERSION_V3,
    INPUT_SCHEMA_VERSION_V3,
    TAG_SOURCE_CLASSIFICATION_RULE_VERSION_V2,
    TRACKED_NUTRIENT_KEYS_V3,
    ActiveBasis,
    DimensionEvidenceSnapshot,
    EngineFamilyV3,
    Gate1SubstageStopped,
    InputCompletenessStageV2,
    RegistryEntryStatus,
    ScoringInputV3,
    ScoringNutrientSnapshot,
    ServingScalingStatusV2,
    SugarBasisV3,
    UnsupportedScoringSourceError,
    UpstreamDerivationSnapshot,
)

if TYPE_CHECKING:
    from collections.abc import Sequence

    from app.services.normalization_types import NormalizedNutritionItem, NormalizedProduct

_ATWATER_MIN_MACRO_KCAL = Decimal("50")
_ATWATER_LOWER_RATIO = Decimal("0.50")
_ATWATER_UPPER_RATIO = Decimal("1.80")
_MAX_PHYSICAL_KCAL_PER_100 = Decimal("950")
_HUNDRED = Decimal("100")
_QUANTIZER_4 = Decimal("0.0001")

_SERVING_UNIT_FACTORS_BY_BASIS: dict[ActiveBasis, dict[str, Decimal]] = {
    "100g": {
        "g": Decimal("1"),
        "kg": Decimal("1000"),
        "mg": Decimal("0.001"),
        "oz": Decimal("28.3495"),
    },
    "100ml": {
        "ml": Decimal("1"),
        "l": Decimal("1000"),
        "dl": Decimal("100"),
        "cl": Decimal("10"),
        "fl oz": Decimal("29.5735"),
        "fl. oz": Decimal("29.5735"),
    },
}

_ELIGIBLE_V36_SOURCES = ("packaging", "manufacturer")
_CANONICAL_OFF_MAP_V3: dict[str, str] = {
    "energy-kj": "energy_kj",
    "energy-kcal": "energy_kcal",
    "fat": "fat",
    "saturated-fat": "saturated_fat",
    "monounsaturated-fat": "monounsaturated_fat",
    "polyunsaturated-fat": "polyunsaturated_fat",
    "trans-fat": "trans_fat",
    "carbohydrates": "carbohydrates",
    "added-sugars": "added_sugars",
    "sugars": "sugars",
    "lactose": "lactose",
    "erythritol": "erythritol",
    "polyols": "polyols",
    "sodium": "sodium",
    "salt": "salt",
    "fiber": "fiber",
    "proteins": "proteins",
    "calcium": "calcium",
}

_OFF_KEY_TO_DIM_V3: dict[str, str] = {
    "energy-kj": "energy",
    "energy-kcal": "energy",
    "saturated-fat": "saturated_fat",
    "added-sugars": "sugars_metric",
    "sugars": "sugars_metric",
    "sodium": "sodium",
    "salt": "sodium",
    "fiber": "fiber",
    "proteins": "proteins",
}

_LOW_MACRO_BOUND_TOL_G = Decimal("0.5")
_MACRO_CONTAINMENT_MIN_TOL_G = Decimal("0.5")
_MACRO_CONTAINMENT_REL_TOL = Decimal("0.05")

_OFF_KEYS_BY_CANONICAL: dict[str, tuple[str, ...]] = {
    "energy": ("energy-kj", "energy-kcal", "energy"),
    "saturated_fat": ("saturated-fat",),
    "sugars_metric": ("added-sugars", "sugars"),
    "sodium": ("sodium", "salt"),
    "fiber": ("fiber",),
    "proteins": ("proteins",),
}


def _extract_input_set_scaled_canonical(
    iset: Mapping[str, Any],
    *,
    required_basis: ActiveBasis,
) -> tuple[str, dict[str, Decimal]]:
    """Convert a single verified packaging/manufacturer input_set onto `required_basis`."""
    per_mode = str(iset.get("per") or "").strip().lower()
    factor_to_100: Decimal | None = None
    if per_mode == required_basis:
        factor_to_100 = Decimal("1")
    elif per_mode == "serving":
        raw_unit = str(iset.get("per_unit") or "").strip().lower()
        unit_factor = _SERVING_UNIT_FACTORS_BY_BASIS[required_basis].get(raw_unit)
        if unit_factor is None:
            return "unit_mismatch", {}
        per_qty = _parse_positive_decimal(iset.get("per_quantity"))
        if per_qty is None:
            return "unit_mismatch", {}
        normalized_per_qty = per_qty * unit_factor
        if normalized_per_qty <= Decimal("0"):
            return "unit_mismatch", {}
        factor_to_100 = _HUNDRED / normalized_per_qty
    else:
        return "basis_mismatch", {}

    raw_nutrients = iset.get("nutrients")
    if not isinstance(raw_nutrients, Mapping) or len(raw_nutrients) == 0:
        return "empty", {}

    scaled: dict[str, Decimal] = {}
    for off_key, canonical_key in _CANONICAL_OFF_MAP_V3.items():
        if off_key not in raw_nutrients:
            continue
        entry = raw_nutrients[off_key]
        if entry is None:
            continue
        if not isinstance(entry, Mapping):
            return "conflict", {}
        raw_value_obj = entry.get("value")
        if raw_value_obj is None:
            continue
        raw_val = _parse_finite_decimal(raw_value_obj)
        if raw_val is None or raw_val < Decimal("0"):
            return "conflict", {}
        if entry.get("modifier") is not None:
            continue
        unit = entry.get("unit")
        if canonical_key == "energy_kj":
            if unit != "kJ":
                return "unit_mismatch", {}
            scaled_val = _canonicalize_zero(
                (raw_val * factor_to_100).quantize(_QUANTIZER_4, rounding=ROUND_HALF_UP)
            )
            if scaled_val >= _NUMERIC_12_4_LIMIT:
                return "conflict", {}
            scaled["energy_kj"] = scaled_val
        elif canonical_key == "energy_kcal":
            if unit != "kcal":
                return "unit_mismatch", {}
            scaled_val = _canonicalize_zero(
                (raw_val * factor_to_100).quantize(_QUANTIZER_4, rounding=ROUND_HALF_UP)
            )
            if scaled_val >= _NUMERIC_12_4_LIMIT:
                return "conflict", {}
            scaled["energy_kcal"] = scaled_val
        else:
            mass_factor = _V36_MASS_UNIT_FACTORS.get(str(unit)) if unit is not None else None
            if mass_factor is None:
                return "unit_mismatch", {}
            grams = raw_val * mass_factor
            scaled_val = _canonicalize_zero(
                (grams * factor_to_100).quantize(_QUANTIZER_4, rounding=ROUND_HALF_UP)
            )
            if scaled_val >= _NUMERIC_12_4_LIMIT:
                return "conflict", {}
            scaled[canonical_key] = scaled_val

    if not scaled:
        return "empty", {}
    if not _derived_pairs_consistent(scaled, scaled):
        return "conflict", {}
    return "ok", scaled


def _detect_multi_input_set_conflicts_v3(
    product_mapping: Mapping[str, Any],
    *,
    required_basis: ActiveBasis,
    prepared_only: bool = False,
) -> dict[str, str]:
    """Cross-check multiple verified packaging/manufacturer input_sets for contradictory declarations."""
    nutrition = product_mapping.get("nutrition")
    if not isinstance(nutrition, Mapping):
        return {}
    input_sets = nutrition.get("input_sets")
    if not isinstance(input_sets, (list, tuple)):
        return {}

    allowed_preps = ("as_prepared", "prepared") if prepared_only else (None, "as_sold")
    extracted_sets: list[dict[str, Decimal]] = []
    for iset in input_sets:
        if not isinstance(iset, Mapping):
            continue
        if iset.get("preparation") not in allowed_preps:
            continue
        if str(iset.get("source") or "").strip().lower() not in _ELIGIBLE_V36_SOURCES:
            continue
        status, vals = _extract_input_set_scaled_canonical(iset, required_basis=required_basis)
        if status == "ok" and vals:
            extracted_sets.append(vals)

    if len(extracted_sets) < 2:
        return {}

    conflicts: dict[str, str] = {}
    for canonical_key in set().union(*extracted_sets):
        vals = [s[canonical_key] for s in extracted_sets if canonical_key in s]
        if len(vals) < 2:
            continue
        floor_tol = (
            _ENERGY_TOLERANCE_FLOOR_KJ
            if canonical_key == "energy_kj"
            else Decimal("10")
            if canonical_key == "energy_kcal"
            else _SALT_TOLERANCE_FLOOR_G
            if canonical_key in ("salt", "sodium")
            else _MACRO_TOLERANCE_G
        )
        lo, hi = min(vals), max(vals)
        if not _pairs_consistent(lo, hi, floor=floor_tol):
            dim_key = next(
                (
                    _OFF_KEY_TO_DIM_V3[off_k]
                    for off_k, c_key in _CANONICAL_OFF_MAP_V3.items()
                    if c_key == canonical_key and off_k in _OFF_KEY_TO_DIM_V3
                ),
                None,
            )
            if dim_key is not None:
                conflicts[dim_key] = f"multi_input_set_conflict:{canonical_key}={lo}vs{hi}"
    return conflicts


def _build_snapshots_from_scaled_canonical(
    scaled: Mapping[str, Decimal],
    *,
    required_basis: ActiveBasis,
    origin: str,
    source_note: str,
    nutrition: Mapping[str, Any] | None = None,
    allowed_agg_preps: tuple[Any, ...] = (None, "as_sold"),
) -> tuple[ServingScalingStatusV2, dict[str, ScoringNutrientSnapshot]]:
    """Build ScoringNutrientSnapshot map + derived energy/sodium from canonical values."""
    derived_energy_kj: Decimal | None = None
    if "energy_kj" not in scaled and "energy_kcal" in scaled:
        derived_energy_kj = _canonicalize_zero(
            (scaled["energy_kcal"] * _KJ_PER_KCAL).quantize(_QUANTIZER_4, rounding=ROUND_HALF_UP)
        )
        if derived_energy_kj >= _NUMERIC_12_4_LIMIT:
            return "blocked_conflict", {}

    derived_sodium: Decimal | None = None
    if "sodium" not in scaled and "salt" in scaled:
        derived_sodium = _canonicalize_zero(
            (scaled["salt"] / _SALT_PER_SODIUM).quantize(_QUANTIZER_4, rounding=ROUND_HALF_UP)
        )

    scaled_for_agg = dict(scaled)
    if derived_energy_kj is not None:
        scaled_for_agg["energy_kj"] = derived_energy_kj
    if derived_sodium is not None:
        scaled_for_agg["sodium"] = derived_sodium

    agg = nutrition.get("aggregated_set") if isinstance(nutrition, Mapping) else None
    if (
        isinstance(agg, Mapping)
        and agg.get("per") == required_basis
        and agg.get("preparation") in allowed_agg_preps
    ):
        agg_nutrients = agg.get("nutrients")
        if isinstance(agg_nutrients, Mapping):
            agg_ok, agg_canon = _extract_agg_canonical_values(agg_nutrients, _CANONICAL_OFF_MAP_V3)
            if not agg_ok or not _cross_check_scaled_against_agg(scaled_for_agg, agg_canon):
                return "blocked_conflict", {}

    snapshots: dict[str, ScoringNutrientSnapshot] = {}
    for key in TRACKED_NUTRIENT_KEYS_V3:
        if key == "energy_kj" and derived_energy_kj is not None:
            snapshots[key] = ScoringNutrientSnapshot(
                nutrient_key=key,
                row_present=True,
                value=derived_energy_kj,
                unit="kJ",
                basis=required_basis,
                data_state="known",
                value_origin="derived",
                derivation_note="derived_from_energy_kcal",
                derivation_rule_version=DERIVATION_RULE_VERSION_M1C_V1,
                upstream=UpstreamDerivationSnapshot(
                    upstream_present=True,
                    upstream_nutrient_key="energy_kcal",
                    upstream_value=scaled["energy_kcal"],
                    upstream_unit="kcal",
                    upstream_basis=required_basis,
                    upstream_data_state="known",
                    upstream_value_origin=origin,
                    upstream_derivation_note=source_note,
                    upstream_derivation_rule_version=None,
                ),
            )
        elif key == "sodium" and derived_sodium is not None:
            snapshots[key] = ScoringNutrientSnapshot(
                nutrient_key=key,
                row_present=True,
                value=derived_sodium,
                unit="g",
                basis=required_basis,
                data_state="known",
                value_origin="derived",
                derivation_note="derived_from_salt",
                derivation_rule_version=DERIVATION_RULE_VERSION_M1C_V1,
                upstream=UpstreamDerivationSnapshot(
                    upstream_present=True,
                    upstream_nutrient_key="salt",
                    upstream_value=scaled["salt"],
                    upstream_unit="g",
                    upstream_basis=required_basis,
                    upstream_data_state="known",
                    upstream_value_origin=origin,
                    upstream_derivation_note=source_note,
                    upstream_derivation_rule_version=None,
                ),
            )
        elif key in scaled:
            unit_str = "kJ" if key == "energy_kj" else ("kcal" if key == "energy_kcal" else "g")
            snapshots[key] = ScoringNutrientSnapshot(
                nutrient_key=key,
                row_present=True,
                value=scaled[key],
                unit=unit_str,
                basis=required_basis,
                data_state="known",
                value_origin=origin,
                derivation_note=source_note,
                derivation_rule_version=None,
                upstream=None,
            )
        else:
            snapshots[key] = ScoringNutrientSnapshot(
                nutrient_key=key,
                row_present=False,
                value=None,
                unit=None,
                basis=required_basis,
                data_state=None,
                value_origin=None,
                derivation_note=None,
                derivation_rule_version=None,
                upstream=None,
            )
    return "scaled_from_input_set", snapshots


def resolve_unit_safe_serving_nutrients_v3(
    raw_product: Mapping[str, Any],
    *,
    required_basis: ActiveBasis,
) -> tuple[ServingScalingStatusV2, dict[str, ScoringNutrientSnapshot]]:
    """Scale verified packaging/manufacturer serving input_sets using physical SI/oz conversion."""
    nutrition = raw_product.get("nutrition")
    if not isinstance(nutrition, Mapping):
        return "blocked_no_eligible_input_set", {}
    input_sets = nutrition.get("input_sets")
    if not isinstance(input_sets, (list, tuple)):
        return "blocked_no_eligible_input_set", {}

    saw_unit_mismatch = False
    candidate_sets: list[tuple[Mapping[str, Any], dict[str, Decimal]]] = []

    for iset in sorted(
        (s for s in input_sets if isinstance(s, Mapping)),
        key=lambda s: 0 if s.get("source") == "packaging" else 1,
    ):
        if iset.get("preparation") != "as_sold":
            continue
        if str(iset.get("source") or "").strip().lower() not in _ELIGIBLE_V36_SOURCES:
            continue
        if str(iset.get("per") or "").strip().lower() != "serving":
            continue
        status, vals = _extract_input_set_scaled_canonical(iset, required_basis=required_basis)
        if status == "unit_mismatch":
            saw_unit_mismatch = True
        elif status == "conflict":
            return "blocked_conflict", {}
        elif status == "ok" and vals:
            candidate_sets.append((iset, vals))

    if not candidate_sets:
        if saw_unit_mismatch:
            return "blocked_unit_mismatch", {}
        return "blocked_no_eligible_input_set", {}

    chosen_set, scaled = candidate_sets[0]
    source_cls = str(chosen_set["source"])
    origin = "declared" if source_cls == "packaging" else "inferred"
    return _build_snapshots_from_scaled_canonical(
        scaled,
        required_basis=required_basis,
        origin=origin,
        source_note="scaled_from_serving_input_set",
        nutrition=nutrition,
        allowed_agg_preps=(None, "as_sold"),
    )


def resolve_as_prepared_nutrients_v3(
    raw_product: Mapping[str, Any],
    *,
    required_basis: ActiveBasis,
) -> tuple[bool, ServingScalingStatusV2, dict[str, ScoringNutrientSnapshot]]:
    """Extract verified packaging/manufacturer v3.6 `as_prepared` nutrients without inventing values."""
    nutrition = raw_product.get("nutrition")
    if not isinstance(nutrition, Mapping):
        return False, "not_needed", {}
    input_sets = nutrition.get("input_sets")
    if not isinstance(input_sets, (list, tuple)):
        return False, "not_needed", {}

    saw_unit_mismatch = False
    candidate_sets: list[tuple[Mapping[str, Any], dict[str, Decimal]]] = []

    for iset in sorted(
        (s for s in input_sets if isinstance(s, Mapping)),
        key=lambda s: (
            0 if str(s.get("per") or "").strip().lower() == required_basis else 1,
            0 if s.get("source") == "packaging" else 1,
        ),
    ):
        if iset.get("preparation") not in ("as_prepared", "prepared"):
            continue
        if str(iset.get("source") or "").strip().lower() not in _ELIGIBLE_V36_SOURCES:
            continue
        per_mode = str(iset.get("per") or "").strip().lower()
        if per_mode not in (required_basis, "serving"):
            continue
        status, vals = _extract_input_set_scaled_canonical(iset, required_basis=required_basis)
        if status == "unit_mismatch":
            saw_unit_mismatch = True
        elif status == "conflict":
            return True, "blocked_conflict", {}
        elif status == "ok" and vals:
            candidate_sets.append((iset, vals))

    if not candidate_sets:
        if saw_unit_mismatch:
            return False, "blocked_unit_mismatch", {}
        return False, "blocked_no_eligible_input_set", {}

    chosen_set, scaled = candidate_sets[0]
    source_cls = str(chosen_set["source"])
    origin = "declared" if source_cls == "packaging" else "inferred"
    note = (
        "as_prepared_label"
        if str(chosen_set.get("per") or "").strip().lower() == required_basis
        else "scaled_from_serving_input_set"
    )
    build_status, snapshots = _build_snapshots_from_scaled_canonical(
        scaled,
        required_basis=required_basis,
        origin=origin,
        source_note=note,
        nutrition=nutrition,
        allowed_agg_preps=("as_prepared", "prepared"),
    )
    return (build_status == "scaled_from_input_set"), build_status, snapshots


def _detect_declared_bases_v3(
    normalized_product: NormalizedProduct,
    product_mapping: Mapping[str, Any],
    *,
    source_api: str,
) -> tuple[tuple[ActiveBasis, ...], tuple[ActiveBasis, ...]]:
    """Return `(as_sold_bases, as_prepared_bases)` directly declared on product nutrition."""
    as_sold: list[ActiveBasis] = []
    for basis_cand in ("100ml", "100g"):
        if any(
            row.basis == basis_cand
            and type(row.nutrient_key) is str
            and row.data_state not in ("unknown", "not_declared")
            for row in normalized_product.nutrition_facts
        ):
            as_sold.append(basis_cand)  # type: ignore[arg-type]

    as_prepared: list[ActiveBasis] = []
    if source_api == "v3.6":
        nutrition = product_mapping.get("nutrition")
        input_sets = nutrition.get("input_sets") if isinstance(nutrition, Mapping) else None
        if isinstance(input_sets, (list, tuple)):
            for basis_cand in ("100ml", "100g"):
                if basis_cand not in as_sold:
                    for iset in input_sets:
                        if not isinstance(iset, Mapping):
                            continue
                        if iset.get("preparation") != "as_sold":
                            continue
                        if (
                            str(iset.get("source") or "").strip().lower()
                            not in _ELIGIBLE_V36_SOURCES
                        ):
                            continue
                        status, vals = _extract_input_set_scaled_canonical(
                            iset,
                            required_basis=basis_cand,  # type: ignore[arg-type]
                        )
                        if status == "ok" and vals:
                            as_sold.append(basis_cand)  # type: ignore[arg-type]
                            break
                for iset in input_sets:
                    if not isinstance(iset, Mapping):
                        continue
                    if iset.get("preparation") not in ("as_prepared", "prepared"):
                        continue
                    if str(iset.get("source") or "").strip().lower() not in _ELIGIBLE_V36_SOURCES:
                        continue
                    status, vals = _extract_input_set_scaled_canonical(
                        iset,
                        required_basis=basis_cand,  # type: ignore[arg-type]
                    )
                    if status == "ok" and vals:
                        as_prepared.append(basis_cand)  # type: ignore[arg-type]
                        break
    return tuple(as_sold), tuple(as_prepared)


def _inspect_v3_nutriments_container(product_mapping: Mapping[str, Any]) -> tuple[bool, str]:
    nutriments = product_mapping.get("nutriments")
    if "nutriments" not in product_mapping:
        return False, "absent"
    if nutriments is None:
        return False, "null"
    if not isinstance(nutriments, dict):
        return False, "malformed"
    return True, "mapping"


def _scan_unreliable_input_set_keys(
    product_mapping: Mapping[str, Any],
    *,
    allowed_preps: tuple[Any, ...] = (None, "as_sold"),
) -> tuple[set[str], bool, bool]:
    """Identify OFF v3.6 keys present only via estimate/rules/ml or ~/< /> modifiers."""
    nutrition = product_mapping.get("nutrition")
    if not isinstance(nutrition, dict):
        return set(), False, False
    input_sets = nutrition.get("input_sets")
    if not isinstance(input_sets, (list, tuple)):
        return set(), False, False

    reliable_off_keys: set[str] = set()
    unreliable_off_keys: set[str] = set()
    has_reliable_entries = False
    has_unreliable_entries = False

    for iset in input_sets:
        if not isinstance(iset, dict):
            continue
        if iset.get("preparation") not in allowed_preps:
            continue
        nutrients = iset.get("nutrients")
        if not isinstance(nutrients, dict):
            continue
        set_src = str(iset.get("source") or "").strip().lower()
        for off_key, entry in nutrients.items():
            if not isinstance(entry, dict) or entry.get("value") is None:
                continue
            entry_src = str(entry.get("source") or set_src).strip().lower()
            has_modifier = entry.get("modifier") is not None
            if entry_src in ("packaging", "manufacturer") and not has_modifier:
                reliable_off_keys.add(off_key)
                has_reliable_entries = True
            elif entry_src in ("estimate", "rules", "ml") or has_modifier:
                unreliable_off_keys.add(off_key)
                has_unreliable_entries = True

    return unreliable_off_keys - reliable_off_keys, has_reliable_entries, has_unreliable_entries


def _extract_raw_extra_macro_grams(
    product_mapping: Mapping[str, Any],
    active_basis: ActiveBasis,
    off_key: str,
    *,
    prepared_only: bool = False,
) -> Decimal:
    """Safely read optional polyols/erythritol/alcohol grams from v3.6 input sets or v3 nutriments."""
    allowed_preps: tuple[Any, ...] = (
        ("as_prepared", "prepared") if prepared_only else (None, "as_sold")
    )
    nutrition = product_mapping.get("nutrition")
    if isinstance(nutrition, Mapping):
        agg = nutrition.get("aggregated_set")
        if (
            isinstance(agg, Mapping)
            and agg.get("per") == active_basis
            and agg.get("preparation") in allowed_preps
            and isinstance(agg.get("nutrients"), Mapping)
        ):
            entry = agg["nutrients"].get(off_key)
            if isinstance(entry, Mapping) and entry.get("modifier") is None:
                val = _parse_finite_decimal(entry.get("value"))
                factor = _V36_MASS_UNIT_FACTORS.get(str(entry.get("unit") or ""))
                if val is not None and val >= Decimal("0") and factor is not None:
                    return val * factor
        if prepared_only and isinstance(nutrition.get("input_sets"), (list, tuple)):
            for iset in nutrition["input_sets"]:
                if (
                    isinstance(iset, Mapping)
                    and iset.get("preparation") in allowed_preps
                    and str(iset.get("source") or "").strip().lower() in _ELIGIBLE_V36_SOURCES
                    and str(iset.get("per") or "").strip().lower() == active_basis
                    and isinstance(iset.get("nutrients"), Mapping)
                ):
                    entry = iset["nutrients"].get(off_key)
                    if isinstance(entry, Mapping) and entry.get("modifier") is None:
                        val = _parse_finite_decimal(entry.get("value"))
                        factor = _V36_MASS_UNIT_FACTORS.get(str(entry.get("unit") or ""))
                        if val is not None and val >= Decimal("0") and factor is not None:
                            return val * factor
    if not prepared_only:
        nutriments = product_mapping.get("nutriments")
        if isinstance(nutriments, Mapping):
            suffix = f"_{active_basis}"
            raw_val = _parse_finite_decimal(nutriments.get(f"{off_key}{suffix}"))
            if raw_val is not None and raw_val >= Decimal("0"):
                return raw_val
    return Decimal("0")


def _check_macro_energy_conflict(
    by_key_basis: Mapping[tuple[str, str], NormalizedNutritionItem],
    active_basis: ActiveBasis,
    *,
    product_mapping: Mapping[str, Any] | None = None,
    snapshots_override: Mapping[str, ScoringNutrientSnapshot] | None = None,
    prepared_only: bool = False,
) -> str | None:
    """Check Atwater macro-energy consistency tolerating high fiber, erythritol, polyols, and alcohol."""

    def _read_known(key: str) -> Decimal | None:
        if snapshots_override is not None:
            snap = snapshots_override.get(key)
            if snap is not None and snap.row_present and snap.data_state == "known":
                return snap.value
            return None
        row = by_key_basis.get((key, active_basis))
        if row is not None and row.data_state == "known":
            return row.value_numeric
        return None

    declared_kcal = _read_known("energy_kcal")
    if declared_kcal is None:
        kj_val = _read_known("energy_kj")
        if kj_val is not None:
            declared_kcal = kj_val / _KJ_PER_KCAL
    if declared_kcal is None:
        return None

    if declared_kcal > _MAX_PHYSICAL_KCAL_PER_100:
        return f"energy_physically_impossible:declared={declared_kcal:.1f}kcal"

    fat_val = _read_known("fat")
    carbs_val = _read_known("carbohydrates")
    prot_val = _read_known("proteins")

    if fat_val is None or carbs_val is None or prot_val is None:
        return None

    fiber_g = _read_known("fiber") or Decimal("0")
    polyols_g = (
        _extract_raw_extra_macro_grams(
            product_mapping, active_basis, "polyols", prepared_only=prepared_only
        )
        if product_mapping is not None
        else Decimal("0")
    )
    erythritol_g = (
        _extract_raw_extra_macro_grams(
            product_mapping, active_basis, "erythritol", prepared_only=prepared_only
        )
        if product_mapping is not None
        else Decimal("0")
    )
    alcohol_g = (
        _extract_raw_extra_macro_grams(
            product_mapping, active_basis, "alcohol", prepared_only=prepared_only
        )
        if product_mapping is not None
        else Decimal("0")
    )

    non_digestible_polyol_g = max(polyols_g, erythritol_g)
    effective_erythritol_g = min(non_digestible_polyol_g, erythritol_g)
    other_polyols_g = max(Decimal("0"), non_digestible_polyol_g - effective_erythritol_g)

    min_avail_carbs = max(Decimal("0"), carbs_val - fiber_g - non_digestible_polyol_g)
    expected_lower_kcal = (
        fat_val * Decimal("9")
        + min_avail_carbs * Decimal("4")
        + other_polyols_g * Decimal("2.4")
        + effective_erythritol_g * Decimal("0.2")
        + prot_val * Decimal("4")
        + alcohol_g * Decimal("7")
    )
    if (
        expected_lower_kcal > _ATWATER_MIN_MACRO_KCAL
        and declared_kcal < _ATWATER_LOWER_RATIO * expected_lower_kcal
    ):
        return (
            f"energy_macro_mismatch:declared={declared_kcal:.1f}kcal,"
            f"atwater_expected={expected_lower_kcal:.1f}kcal"
        )

    expected_upper_kcal = (
        fat_val * Decimal("9")
        + carbs_val * Decimal("4")
        + fiber_g * Decimal("2")
        + prot_val * Decimal("4")
        + alcohol_g * Decimal("7")
    )
    if expected_upper_kcal >= Decimal("10") and declared_kcal > max(
        Decimal("120"), expected_upper_kcal * _ATWATER_UPPER_RATIO
    ):
        return (
            f"energy_macro_overreported:declared={declared_kcal:.1f}kcal,"
            f"atwater_upper={expected_upper_kcal:.1f}kcal"
        )
    return None


def _macro_upper_bound_tolerance(parent_val: Decimal) -> Decimal:
    return max(_MACRO_CONTAINMENT_MIN_TOL_G, parent_val * _MACRO_CONTAINMENT_REL_TOL)


def _apply_physical_macro_upper_bounds_v3(
    nutrient_snapshots: dict[str, ScoringNutrientSnapshot],
    *,
    active_basis: ActiveBasis,
    profile_spec: ProfileThresholdSpecV3,
    source_api_version: str,
) -> tuple[str | None, str | None]:
    """Validate sat_fat <= fat and sugars <= carbs and derive zero/low-macro bounds safely.

    Returns `(sat_fat_conflict_detail, sugars_conflict_detail)` if physically contradictory.
    Only infers `saturated_fat <= fat` when `fat` is direct reliable <= 0.5 g, and
    `sugars == 0` when `carbohydrates == 0` (or `<= 0.5 g` for solid profiles where < 2.5g = 0 pts).
    """
    sat_conflict: str | None = None
    sug_conflict: str | None = None

    fat_row = nutrient_snapshots.get("fat")
    sat_row = nutrient_snapshots.get("saturated_fat")
    if (
        fat_row is not None
        and fat_row.row_present
        and fat_row.data_state == "known"
        and fat_row.value is not None
    ):
        tol = _macro_upper_bound_tolerance(fat_row.value)
        if (
            sat_row is not None
            and sat_row.row_present
            and sat_row.data_state == "known"
            and sat_row.value is not None
        ):
            if sat_row.value > fat_row.value + tol:
                sat_conflict = (
                    f"saturated_fat_exceeds_total_fat:sat={sat_row.value},fat={fat_row.value}"
                )
        elif (
            profile_spec.allows_zero_macro_upper_bound
            and source_api_version == "v3.6"
            and fat_row.value <= _LOW_MACRO_BOUND_TOL_G
            and fat_row.value_origin in ("declared", "inferred", "derived")
            and (sat_row is None or not sat_row.row_present or sat_row.data_state == "unknown")
        ):
            bounded_val = _canonicalize_zero(fat_row.value)
            nutrient_snapshots["saturated_fat"] = ScoringNutrientSnapshot(
                nutrient_key="saturated_fat",
                row_present=True,
                value=bounded_val,
                unit="g",
                basis=active_basis,
                data_state="known",
                value_origin="derived",
                derivation_note="bounded_by_declared_low_total_fat",
                derivation_rule_version=DERIVATION_RULE_VERSION_M1C_V1,
                upstream=UpstreamDerivationSnapshot(
                    upstream_present=True,
                    upstream_nutrient_key="fat",
                    upstream_value=fat_row.value,
                    upstream_unit="g",
                    upstream_basis=active_basis,
                    upstream_data_state="known",
                    upstream_value_origin=fat_row.value_origin,
                    upstream_derivation_note=fat_row.derivation_note,
                    upstream_derivation_rule_version=fat_row.derivation_rule_version,
                ),
            )

    carb_row = nutrient_snapshots.get("carbohydrates")
    sug_row = nutrient_snapshots.get("sugars")
    added_row = nutrient_snapshots.get("added_sugars")
    if (
        carb_row is not None
        and carb_row.row_present
        and carb_row.data_state == "known"
        and carb_row.value is not None
    ):
        tol = _macro_upper_bound_tolerance(carb_row.value)
        if (
            sug_row is not None
            and sug_row.row_present
            and sug_row.data_state == "known"
            and sug_row.value is not None
            and sug_row.value > carb_row.value + tol
        ):
            sug_conflict = (
                f"sugars_exceeds_carbohydrates:sugars={sug_row.value},carbs={carb_row.value}"
            )
        elif (
            added_row is not None
            and added_row.row_present
            and added_row.data_state == "known"
            and added_row.value is not None
            and added_row.value > carb_row.value + tol
        ):
            sug_conflict = (
                f"added_sugars_exceeds_carbohydrates:added={added_row.value},carbs={carb_row.value}"
            )
        elif (
            profile_spec.allows_zero_macro_upper_bound
            and source_api_version == "v3.6"
            and carb_row.value_origin in ("declared", "inferred", "derived")
            and not profile_spec.distinguishes_intrinsic_fruit_sugars
            and (sug_row is None or not sug_row.row_present or sug_row.data_state == "unknown")
            and (
                added_row is None or not added_row.row_present or added_row.data_state == "unknown"
            )
            and (
                carb_row.value == Decimal("0")
                or (profile_spec.basis == "100g" and carb_row.value <= _LOW_MACRO_BOUND_TOL_G)
            )
        ):
            bounded_sug = _canonicalize_zero(carb_row.value)
            note = (
                "bounded_by_zero_carbohydrates"
                if carb_row.value == Decimal("0")
                else "bounded_by_declared_low_carbohydrates"
            )
            nutrient_snapshots["sugars"] = ScoringNutrientSnapshot(
                nutrient_key="sugars",
                row_present=True,
                value=bounded_sug,
                unit="g",
                basis=active_basis,
                data_state="known",
                value_origin="derived",
                derivation_note=note,
                derivation_rule_version=DERIVATION_RULE_VERSION_M1C_V1,
                upstream=UpstreamDerivationSnapshot(
                    upstream_present=True,
                    upstream_nutrient_key="carbohydrates",
                    upstream_value=carb_row.value,
                    upstream_unit="g",
                    upstream_basis=active_basis,
                    upstream_data_state="known",
                    upstream_value_origin=carb_row.value_origin,
                    upstream_derivation_note=carb_row.derivation_note,
                    upstream_derivation_rule_version=carb_row.derivation_rule_version,
                ),
            )

    return sat_conflict, sug_conflict


def _resolve_dimension_evidence(
    *,
    by_key: Mapping[str, ScoringNutrientSnapshot],
    profile_spec: ProfileThresholdSpecV3,
    sugar_basis: SugarBasisV3 | None,
    source_api_version: str,
    unreliable_off_keys: set[str],
    macro_energy_conflict_detail: str | None,
    multi_set_conflicts: Mapping[str, str] = (),  # type: ignore[assignment]
    sat_fat_bound_conflict: str | None = None,
    sugars_bound_conflict: str | None = None,
) -> tuple[DimensionEvidenceSnapshot, ...]:
    is_v3_legacy = source_api_version == "v3"
    conflicts_map = dict(multi_set_conflicts) if isinstance(multi_set_conflicts, Mapping) else {}
    if sat_fat_bound_conflict is not None:
        conflicts_map.setdefault("saturated_fat", sat_fat_bound_conflict)
    if sugars_bound_conflict is not None:
        conflicts_map.setdefault("sugars_metric", sugars_bound_conflict)

    def _classify_row(
        dim_key: str,
        row: ScoringNutrientSnapshot | None,
        *,
        force_proxy: bool = False,
    ) -> DimensionEvidenceSnapshot:
        if dim_key in conflicts_map:
            return DimensionEvidenceSnapshot(
                dimension_key=dim_key,
                status="rejected_conflicting",
                source_nutrient_key=row.nutrient_key if row is not None else dim_key,
                detail=conflicts_map[dim_key],
            )
        if row is not None and row.row_present:
            if row.data_state in ("conflicting", "invalid"):
                return DimensionEvidenceSnapshot(
                    dimension_key=dim_key,
                    status="rejected_conflicting",
                    source_nutrient_key=row.nutrient_key,
                    detail=row.derivation_note or row.data_state,
                )
            if row.data_state == "known" and row.value is not None:
                if is_v3_legacy:
                    return DimensionEvidenceSnapshot(
                        dimension_key=dim_key,
                        status="proxy_substituted",
                        source_nutrient_key=row.nutrient_key,
                        detail="inferred_v3_fallback",
                    )
                if force_proxy:
                    return DimensionEvidenceSnapshot(
                        dimension_key=dim_key,
                        status="proxy_substituted",
                        source_nutrient_key=row.nutrient_key,
                        detail=sugar_basis or "proxy_substituted",
                    )
                if (
                    row.value_origin == "derived"
                    or row.derivation_note == "scaled_from_serving_input_set"
                ):
                    return DimensionEvidenceSnapshot(
                        dimension_key=dim_key,
                        status="derived_from_label",
                        source_nutrient_key=row.nutrient_key,
                        detail=row.derivation_note or "derived_from_label",
                    )
                if row.value_origin in ("declared", "inferred"):
                    return DimensionEvidenceSnapshot(
                        dimension_key=dim_key,
                        status="direct_label",
                        source_nutrient_key=row.nutrient_key,
                        detail=row.value_origin,
                    )
                return DimensionEvidenceSnapshot(
                    dimension_key=dim_key,
                    status="excluded_unreliable",
                    source_nutrient_key=row.nutrient_key,
                    detail=f"origin:{row.value_origin}",
                )

        if any(k in unreliable_off_keys for k in _OFF_KEYS_BY_CANONICAL[dim_key]):
            return DimensionEvidenceSnapshot(
                dimension_key=dim_key,
                status="excluded_unreliable",
                source_nutrient_key=None,
                detail="estimate_or_modifier_excluded",
            )
        return DimensionEvidenceSnapshot(
            dimension_key=dim_key,
            status="missing",
            source_nutrient_key=None,
            detail="not_declared",
        )

    evidence: list[DimensionEvidenceSnapshot] = []
    # Energy
    if macro_energy_conflict_detail is not None:
        evidence.append(
            DimensionEvidenceSnapshot(
                dimension_key="energy",
                status="rejected_conflicting",
                source_nutrient_key="energy_kj",
                detail=macro_energy_conflict_detail,
            )
        )
    else:
        evidence.append(_classify_row("energy", by_key.get("energy_kj")))

    # Saturated fat
    evidence.append(_classify_row("saturated_fat", by_key.get("saturated_fat")))

    # Sugars metric (added_sugars preferred; total_sugars for juices or fallback)
    added_row = by_key.get("added_sugars")
    total_row = by_key.get("sugars")
    if profile_spec.requires_total_sugars_metric:
        # 100% fruit juices always evaluate free/total sugars directly.
        if (
            total_row is not None
            and total_row.row_present
            and total_row.data_state in ("conflicting", "invalid")
        ):
            evidence.append(_classify_row("sugars_metric", total_row))
        else:
            evidence.append(_classify_row("sugars_metric", total_row))
    elif (
        added_row is not None
        and added_row.row_present
        and added_row.data_state in ("known", "conflicting", "invalid")
    ):
        # Cross-check added > total conflict
        if (
            added_row.data_state == "known"
            and total_row is not None
            and total_row.row_present
            and total_row.data_state == "known"
            and added_row.value is not None
            and total_row.value is not None
            and added_row.value > total_row.value + Decimal("0.5")
        ):
            evidence.append(
                DimensionEvidenceSnapshot(
                    dimension_key="sugars_metric",
                    status="rejected_conflicting",
                    source_nutrient_key="added_sugars",
                    detail="added_sugars_exceeds_total_sugars",
                )
            )
        else:
            evidence.append(_classify_row("sugars_metric", added_row))
    elif (
        total_row is not None
        and total_row.row_present
        and total_row.data_state in ("known", "conflicting", "invalid")
    ):
        if (
            profile_spec.distinguishes_intrinsic_fruit_sugars
            and total_row.data_state == "known"
            and "sugars_metric" not in conflicts_map
        ):
            evidence.append(
                DimensionEvidenceSnapshot(
                    dimension_key="sugars_metric",
                    status="missing",
                    source_nutrient_key=None,
                    detail="intrinsic_fruit_sugars_not_treated_as_added",
                )
            )
        else:
            evidence.append(
                _classify_row(
                    "sugars_metric",
                    total_row,
                    force_proxy=profile_spec.allows_total_sugars_fallback,
                )
            )
    else:
        evidence.append(_classify_row("sugars_metric", None))

    # Sodium, Fiber, Proteins
    evidence.append(_classify_row("sodium", by_key.get("sodium")))
    evidence.append(_classify_row("fiber", by_key.get("fiber")))
    evidence.append(_classify_row("proteins", by_key.get("proteins")))

    return tuple(evidence)


def build_scoring_input_v3(
    normalized_product: NormalizedProduct,
    *,
    raw_payload: Mapping[str, Any],
    db_observations: Sequence[Any] | None = None,
    source_host: str | None = None,
    registry: CategoryRegistrySnapshotV3 = DEFAULT_CATEGORY_REGISTRY_V3,
) -> ScoringInputV3:
    """Build canonical ScoringInputV3 supporting OFF v3.6 primary and guarded OFF v3 fallback."""
    source_api = normalized_product.source_api_version
    if source_api not in ("v3.6", "v3"):
        raise UnsupportedScoringSourceError(
            f"v3.0.0 supports source_api_version 'v3.6' or 'v3', got {source_api!r}."
        )

    verified_hash_version: Literal["obs-v2"] | None = None
    verified_obs_hash: str | None = None
    if source_api == "v3.6":
        observations = (
            normalized_product.nutrition_observations
            if db_observations is None
            else db_observations
        )
        verify_v36_observation_integrity(
            source_api_version=source_api,
            observation_hash_version=normalized_product.observation_hash_version,
            observation_set_hash=normalized_product.observation_set_hash,
            observations=observations,
        )
        verified_hash_version = "obs-v2"
        verified_obs_hash = normalized_product.observation_set_hash

    raw_product_type = _encode_raw_product_type(raw_payload)
    raw_schema_version = _encode_raw_schema_version(raw_payload)
    source_schema_version = normalized_product.source_schema_version

    product_slice = raw_payload.get("product") if isinstance(raw_payload, Mapping) else None
    product_mapping: Mapping[str, Any] = product_slice if isinstance(product_slice, Mapping) else {}

    cats_state, norm_cats = _extract_categories_tags(product_mapping)
    raw_categories_snapshot = _encode_raw_categories_snapshot(product_mapping, cats_state)
    raw_cat_strings = (
        [c for c in product_mapping["categories_tags"] if type(c) is str and c.strip()]
        if isinstance(product_mapping.get("categories_tags"), (list, tuple))
        else []
    )

    ts_state, ts_canonical, ts_provenance, readable_ts_tags, ts_err = _extract_tags_sources_v2(
        product_mapping
    )
    classification = classify_product_v3(
        raw_product_type=raw_product_type,
        categories_tags_state=cats_state,
        raw_category_tags=raw_cat_strings,
        tags_sources_tags=readable_ts_tags,
        product_name=product_mapping.get("product_name"),
        generic_name=product_mapping.get("generic_name"),
        ingredients_text=product_mapping.get("ingredients_text"),
        source_host=source_host,
    )

    raw_additives = product_mapping.get("additives_tags")
    normalized_additives_tags: tuple[str, ...] = ()
    if isinstance(raw_additives, (list, tuple)):
        normalized_additives_tags = tuple(
            sorted(
                {
                    item.strip().casefold()
                    for item in raw_additives
                    if type(item) is str and item.strip()
                }
            )
        )

    unreliable_off_keys, has_reliable_v36, has_unreliable_v36 = (
        _scan_unreliable_input_set_keys(product_mapping)
        if source_api == "v3.6"
        else (set(), False, False)
    )
    any_v36_entries = has_reliable_v36 or has_unreliable_v36

    completeness_stage: InputCompletenessStageV2 = "withheld_gate0"
    gate1_stop: Gate1SubstageStopped = "none"
    raw_container_state = "not_evaluated"
    raw_aggregated_preparation: Mapping[str, Any] | str = "not_evaluated"
    category_id: str | None = None
    category_status: RegistryEntryStatus | None = None
    profile_id: str | None = None
    engine_family: EngineFamilyV3 | None = None
    active_basis: ActiveBasis | None = None
    sugar_basis: SugarBasisV3 | None = None
    serving_scaling_status: ServingScalingStatusV2 = "not_needed"
    nutrients: tuple[ScoringNutrientSnapshot, ...] = ()
    dimension_evidence: tuple[DimensionEvidenceSnapshot, ...] = ()
    macro_energy_conflict_detail: str | None = None
    has_unreliable_estimate_only = False

    expected_schema_ver = 1004 if source_api == "v3.6" else 999

    if classification.domain == "human_edible":
        completeness_stage = "withheld_gate1"
        if raw_product_type != {"present": True, "type": "str", "value": "food"}:
            gate1_stop = "product_type"
        elif source_api == "v3.6" and (
            raw_schema_version != {"present": True, "type": "int", "value": expected_schema_ver}
            or type(source_schema_version) is not int
            or source_schema_version != expected_schema_ver
        ):
            gate1_stop = "schema_version"
        elif cats_state == "malformed":
            gate1_stop = "categories_tags_malformed"
        elif cats_state != "valid":
            gate1_stop = "categories_tags_missing"
        else:
            if source_api == "v3.6":
                cont_ok, nutr_state, prep_val, stop_substage = _inspect_v36_container_and_prep(
                    product_mapping
                )
            else:
                cont_ok, nutr_state = _inspect_v3_nutriments_container(product_mapping)
                prep_val = {"source_api": "v3"}
                stop_substage = "nutrition_container" if not cont_ok else "none"
            raw_container_state = nutr_state
            raw_aggregated_preparation = prep_val
            as_sold_bases, as_prepared_bases = _detect_declared_bases_v3(
                normalized_product,
                product_mapping,
                source_api=source_api,
            )
            allow_as_prepared_override = False
            if not cont_ok and stop_substage == "nutrition_preparation" and source_api == "v3.6":
                probe_res = registry.resolve(
                    normalized_categories_tags=norm_cats,
                    tags_sources_canonical=ts_canonical,
                    source_api_version=source_api,
                    available_bases=as_prepared_bases,
                )
                probe_spec = (
                    registry.profile_registry.get(probe_res.profile_id)
                    if probe_res.matched and probe_res.profile_id is not None
                    else None
                )
                if (
                    probe_spec is not None
                    and probe_spec.requires_as_prepared_input_set
                    and as_prepared_bases
                ):
                    allow_as_prepared_override = True

            if not cont_ok and not allow_as_prepared_override:
                assert stop_substage in ("nutrition_container", "nutrition_preparation")
                gate1_stop = stop_substage  # type: ignore[assignment]
            else:
                completeness_stage = "withheld_gate3"
                res = registry.resolve(
                    normalized_categories_tags=norm_cats,
                    tags_sources_canonical=ts_canonical,
                    source_api_version=source_api,
                    available_bases=as_prepared_bases
                    if allow_as_prepared_override
                    else as_sold_bases,
                )
                if (
                    res.matched
                    and res.profile_id is not None
                    and (
                        (spec_probe := registry.profile_registry.get(res.profile_id)) is not None
                        and spec_probe.requires_as_prepared_input_set
                    )
                ):
                    if source_api != "v3.6" or not as_prepared_bases:
                        completeness_stage = "withheld_gate1"
                        gate1_stop = "nutrition_preparation"
                    else:
                        res = registry.resolve(
                            normalized_categories_tags=norm_cats,
                            tags_sources_canonical=ts_canonical,
                            source_api_version=source_api,
                            available_bases=as_prepared_bases,
                        )

                if completeness_stage != "withheld_gate1":
                    category_id = res.category_id
                    category_status = res.category_status
                    if res.category_status == "policy_excluded":
                        completeness_stage = "withheld_gate2"
                    elif res.matched and res.withholding_reason is None:
                        assert res.profile_id is not None and res.required_basis is not None
                        active_basis = res.required_basis
                        profile_spec = registry.profile_registry.get(res.profile_id)
                        assert profile_spec is not None

                        by_key_basis: dict[tuple[str, str], NormalizedNutritionItem] = {
                            (row.nutrient_key, row.basis): row
                            for row in normalized_product.nutrition_facts
                        }
                        nutrient_snapshots: dict[str, ScoringNutrientSnapshot] = {}

                        if profile_spec.requires_as_prepared_input_set:
                            unreliable_off_keys, has_reliable_v36, has_unreliable_v36 = (
                                _scan_unreliable_input_set_keys(
                                    product_mapping,
                                    allowed_preps=("as_prepared", "prepared"),
                                )
                            )
                            any_v36_entries = has_reliable_v36 or has_unreliable_v36
                            prep_found, prep_status, prep_snaps = resolve_as_prepared_nutrients_v3(
                                product_mapping,
                                required_basis=active_basis,
                            )
                            serving_scaling_status = prep_status
                            if prep_found:
                                nutrient_snapshots = prep_snaps
                        else:
                            has_active_rows = any(
                                row.basis == active_basis
                                and type(row.nutrient_key) is str
                                and row.data_state not in ("unknown", "not_declared")
                                for row in normalized_product.nutrition_facts
                            )
                            if has_active_rows:
                                for key in TRACKED_NUTRIENT_KEYS_V3:
                                    row = by_key_basis.get((key, active_basis))
                                    if row is None:
                                        nutrient_snapshots[key] = ScoringNutrientSnapshot(
                                            nutrient_key=key,
                                            row_present=False,
                                            value=None,
                                            unit=None,
                                            basis=active_basis,
                                            data_state=None,
                                            value_origin=None,
                                            derivation_note=None,
                                            derivation_rule_version=None,
                                            upstream=None,
                                        )
                                        continue
                                    if row.value_origin == "derived":
                                        upstream_snap, rule_ver = _build_upstream_snapshot(
                                            key, row.notes, active_basis, by_key_basis
                                        )
                                    else:
                                        upstream_snap = None
                                        rule_ver = None
                                    nutrient_snapshots[key] = ScoringNutrientSnapshot(
                                        nutrient_key=key,
                                        row_present=True,
                                        value=row.value_numeric,
                                        unit=row.unit,
                                        basis=row.basis,
                                        data_state=row.data_state,
                                        value_origin=row.value_origin,
                                        derivation_note=row.notes,
                                        derivation_rule_version=rule_ver,
                                        upstream=upstream_snap,
                                    )
                            elif source_api == "v3.6":
                                scale_status, scaled_snaps = resolve_unit_safe_serving_nutrients_v3(
                                    product_mapping,
                                    required_basis=active_basis,
                                )
                                serving_scaling_status = scale_status
                                if scale_status == "scaled_from_input_set":
                                    nutrient_snapshots = scaled_snaps

                        macro_energy_conflict_detail = _check_macro_energy_conflict(
                            by_key_basis,
                            active_basis,
                            product_mapping=product_mapping,
                            snapshots_override=(
                                nutrient_snapshots
                                if (
                                    profile_spec.requires_as_prepared_input_set
                                    or serving_scaling_status == "scaled_from_input_set"
                                )
                                else None
                            ),
                            prepared_only=profile_spec.requires_as_prepared_input_set,
                        )
                        multi_set_conflicts = (
                            _detect_multi_input_set_conflicts_v3(
                                product_mapping,
                                required_basis=active_basis,
                                prepared_only=profile_spec.requires_as_prepared_input_set,
                            )
                            if source_api == "v3.6"
                            else {}
                        )
                        completeness_stage = "evaluated_gate4_or_5"
                        profile_id = res.profile_id
                        engine_family = res.engine_family or profile_spec.engine_family
                        if nutrient_snapshots:
                            sat_bound_conflict, sug_bound_conflict = (
                                _apply_physical_macro_upper_bounds_v3(
                                    nutrient_snapshots,
                                    active_basis=active_basis,
                                    profile_spec=profile_spec,
                                    source_api_version=source_api,
                                )
                            )
                            sugar_basis = _compute_sugar_basis_v3(
                                nutrient_snapshots,
                                profile_spec=profile_spec,
                            )
                            nutrients = tuple(
                                nutrient_snapshots[k] for k in TRACKED_NUTRIENT_KEYS_V3
                            )
                        else:
                            sat_bound_conflict, sug_bound_conflict = None, None
                            nutrients = tuple(
                                ScoringNutrientSnapshot(
                                    nutrient_key=k,
                                    row_present=False,
                                    value=None,
                                    unit=None,
                                    basis=active_basis,
                                    data_state=None,
                                    value_origin=None,
                                    derivation_note=None,
                                    derivation_rule_version=None,
                                    upstream=None,
                                )
                                for k in TRACKED_NUTRIENT_KEYS_V3
                            )
                            nutrient_snapshots = {n.nutrient_key: n for n in nutrients}

                        dimension_evidence = _resolve_dimension_evidence(
                            by_key=nutrient_snapshots,
                            profile_spec=profile_spec,
                            sugar_basis=sugar_basis,
                            source_api_version=source_api,
                            unreliable_off_keys=unreliable_off_keys,
                            macro_energy_conflict_detail=macro_energy_conflict_detail,
                            multi_set_conflicts=multi_set_conflicts,
                            sat_fat_bound_conflict=sat_bound_conflict,
                            sugars_bound_conflict=sug_bound_conflict,
                        )
                        has_usable_dim = any(
                            d.status in ("direct_label", "derived_from_label", "proxy_substituted")
                            for d in dimension_evidence
                        )
                        has_unreliable_dim = any(
                            d.status == "excluded_unreliable" for d in dimension_evidence
                        )
                        has_unreliable_estimate_only = (
                            (not has_usable_dim)
                            and (not has_reliable_v36)
                            and (has_unreliable_dim or has_unreliable_v36)
                        )

    return ScoringInputV3(
        input_schema_version=INPUT_SCHEMA_VERSION_V3,
        engine_version=ENGINE_VERSION_V3,
        source_api_version=source_api,
        derivation_rule_version=DERIVATION_RULE_VERSION_M1C_V1,
        category_routing_rule_version=CATEGORY_ROUTING_RULE_VERSION_V3,
        classifier_rule_version=CLASSIFIER_RULE_VERSION_V3,
        classifier_rule_hash=classification.classifier_rule_hash,
        registry_version=registry.registry_version,
        registry_hash=registry.registry_hash,
        profile_registry_hash=registry.profile_registry.profile_registry_hash,
        tag_source_classification_rule_version=TAG_SOURCE_CLASSIFICATION_RULE_VERSION_V2,
        input_completeness_stage=completeness_stage,
        gate1_substage_stopped=gate1_stop,
        classification=classification,
        raw_product_type=raw_product_type,
        raw_schema_version=raw_schema_version,
        source_schema_version=source_schema_version,
        categories_tags_state=cats_state,
        raw_categories_tags_snapshot=raw_categories_snapshot,
        normalized_categories_tags=norm_cats,
        raw_nutrition_container_state=raw_container_state,
        raw_aggregated_preparation=raw_aggregated_preparation,
        observation_hash_version=verified_hash_version,
        observation_set_hash=verified_obs_hash,
        tags_sources_state=ts_state,
        tags_sources_canonical=ts_canonical,
        tags_sources_error_detail=ts_err,
        category_provenance=ts_provenance,
        category_id=category_id,
        category_status=category_status,
        profile=profile_id,
        engine_family=engine_family,
        basis=active_basis,
        sugar_basis=sugar_basis,
        serving_scaling_status=serving_scaling_status,
        nutrients=nutrients,
        dimension_evidence=dimension_evidence,
        normalized_additives_tags=normalized_additives_tags,
        macro_energy_conflict_detail=macro_energy_conflict_detail,
        has_unreliable_estimate_only_nutrition=has_unreliable_estimate_only,
        has_any_v36_nutrition_entries=any_v36_entries,
        has_verified_plain_dairy_ingredients=_has_verified_plain_dairy_ingredients_v3(
            product_mapping, normalized_product
        ),
        has_disqualifying_sweetened_dairy_ingredients=_has_disqualifying_sweetened_dairy_ingredients_v3(
            product_mapping, normalized_product
        ),
    )


_PLAIN_DAIRY_POSITIVE_INGREDIENT_RE = re.compile(
    r"\b(?:milk|whole milk|skimmed milk|semi-skimmed milk|skim milk|yogurt|yoghurt|curd|dahi|kefir|buttermilk|cream|lait|milch|leche|yaourt)\b",
    re.IGNORECASE,
)
_PLAIN_DAIRY_DISQUALIFYING_INGREDIENT_RE = re.compile(
    r"\b(?:sugar|sugars|cane sugar|brown sugar|sucrose|glucose|fructose|dextrose|maltose|syrup|honey|jaggery|molasses|maltodextrin|starch|modified starch|sweetener|sweeteners|aspartame|sucralose|acesulfame|stevia|steviol|saccharin|cyclamate|erythritol|xylitol|sorbitol|flavour|flavor|flavouring|flavoring|aroma|vanilla|chocolate|cocoa|caramel|strawberry|mango|blueberry|raspberry|peach|banana|pineapple|apple|berry|fruit|puree|concentrate|juice|sucre|zucker|azucar)\b",
    re.IGNORECASE,
)


def _collect_ingredient_text_v3(
    product_mapping: Mapping[str, Any],
    normalized_product: Any,
) -> str | None:
    candidates: list[str] = []
    raw_text = product_mapping.get("ingredients_text")
    if isinstance(raw_text, str) and raw_text.strip():
        candidates.append(raw_text.strip())
    for stmt in getattr(normalized_product, "ingredients", ()) or ():
        stmt_text = getattr(stmt, "raw_text", None)
        if isinstance(stmt_text, str) and stmt_text.strip():
            candidates.append(stmt_text.strip())
    return " ".join(candidates) if candidates else None


def _has_verified_plain_dairy_ingredients_v3(
    product_mapping: Mapping[str, Any],
    normalized_product: Any,
) -> bool:
    """Confirm non-empty ingredient text describes plain unflavored dairy without sweeteners/flavorings."""
    combined = _collect_ingredient_text_v3(product_mapping, normalized_product)
    if not combined:
        return False
    if not _PLAIN_DAIRY_POSITIVE_INGREDIENT_RE.search(combined):
        return False
    return not _PLAIN_DAIRY_DISQUALIFYING_INGREDIENT_RE.search(combined)


def _has_disqualifying_sweetened_dairy_ingredients_v3(
    product_mapping: Mapping[str, Any],
    normalized_product: Any,
) -> bool:
    """Detect explicit sweeteners, added sugars, fruit, or flavorings in ingredient declarations."""
    combined = _collect_ingredient_text_v3(product_mapping, normalized_product)
    if not combined:
        return False
    return bool(_PLAIN_DAIRY_DISQUALIFYING_INGREDIENT_RE.search(combined))


def _compute_sugar_basis_v3(
    by_key: Mapping[str, ScoringNutrientSnapshot],
    *,
    profile_spec: ProfileThresholdSpecV3,
) -> SugarBasisV3 | None:
    if profile_spec.requires_strict_zero_energy_macros:
        return "water_zero_declared"
    sugars = by_key.get("sugars")
    added = by_key.get("added_sugars")
    if profile_spec.requires_total_sugars_metric:
        if sugars is not None and sugars.row_present and sugars.data_state == "known":
            return "total_sugars_free_sugars"
        return None
    if added is not None and added.row_present and added.data_state == "known":
        return "added_sugars"
    if (
        profile_spec.distinguishes_intrinsic_fruit_sugars
        and sugars is not None
        and sugars.row_present
        and sugars.data_state == "known"
    ):
        return "intrinsic_fruit_sugars"
    if (
        profile_spec.allows_total_sugars_fallback
        and sugars is not None
        and sugars.row_present
        and sugars.data_state == "known"
    ):
        return "total_sugars_fallback"
    return None
