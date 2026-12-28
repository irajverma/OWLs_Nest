"""Adapter building canonical ScoringInputV2 from v3.6 domain/DB state and raw_payload."""

from __future__ import annotations

import math
from collections.abc import Mapping, Sequence
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation
from typing import TYPE_CHECKING, Any, Literal

from app.services.nutrition_processor import (
    _ENERGY_TOLERANCE_FLOOR_KJ,
    _KJ_PER_KCAL,
    _MACRO_TOLERANCE_G,
    _NUMERIC_12_4_LIMIT,
    _RELATIVE_TOLERANCE,
    _SALT_PER_SODIUM,
    _SALT_TOLERANCE_FLOOR_G,
)
from app.services.nutrition_v36 import _ELIGIBLE_SOURCE_CLASSES, _V36_MASS_UNIT_FACTORS
from app.services.scoring.adapter import _build_upstream_snapshot, _extract_categories_tags
from app.services.scoring.adapter_v1_1 import (
    _encode_raw_categories_snapshot,
    _inspect_v36_container_and_prep,
    verify_v36_observation_integrity,
)
from app.services.scoring.classifier import classify_product, normalize_classification_tag
from app.services.scoring.hashing import _encode_raw_product_type, _encode_raw_schema_version
from app.services.scoring.registry_v2 import DEFAULT_CATEGORY_REGISTRY_V2, CategoryRegistrySnapshot
from app.services.scoring.taxonomy_v2 import TAG_SOURCE_KEY_MAP_V2
from app.services.scoring.types import (
    CATEGORY_ROUTING_RULE_VERSION_V2,
    CLASSIFIER_RULE_VERSION_V2,
    DERIVATION_RULE_VERSION_M1C_V1,
    ENGINE_VERSION_V2,
    INPUT_SCHEMA_VERSION_V2,
    TAG_SOURCE_CLASSIFICATION_RULE_VERSION_V2,
    TRACKED_NUTRIENT_KEYS,
    ActiveBasis,
    CategoryProvenanceV1_1,
    CategoryTagsState,
    Gate1SubstageStopped,
    InputCompletenessStageV2,
    RegistryEntryStatus,
    ScoringInputV2,
    ScoringNutrientSnapshot,
    ServingScalingStatusV2,
    SugarBasisV2,
    TagsSourcesStateV1_1,
    UpstreamDerivationSnapshot,
)

if TYPE_CHECKING:
    from app.services.normalization_types import NormalizedNutritionItem, NormalizedProduct

_QUANTIZER_4 = Decimal("0.0001")
_HUNDRED = Decimal("100")
_REQUIRED_SERVING_UNIT_FOR_BASIS: dict[ActiveBasis, str] = {
    "100g": "g",
    "100ml": "ml",
}


def _extract_tags_sources_v2(
    product: Mapping[str, Any],
) -> tuple[
    TagsSourcesStateV1_1,
    dict[str, tuple[str, ...]],
    CategoryProvenanceV1_1,
    set[str],
    str | None,
]:
    """Extract normalized category provenance preserving unknown keys & casefolded tags."""
    if "tags_sources" not in product:
        return "absent", {}, "unattributed_or_empty", set(), None
    tags_sources = product["tags_sources"]
    if tags_sources is None:
        return "null", {}, "unattributed_or_empty", set(), None
    if not isinstance(tags_sources, Mapping):
        tname = f"{type(tags_sources).__module__}.{type(tags_sources).__qualname__}"
        return "malformed", {}, "malformed", set(), f"tags_sources_type:{tname}"

    if "categories" not in tags_sources:
        return "absent", {}, "unattributed_or_empty", set(), None
    categories = tags_sources["categories"]
    if categories is None:
        return "null", {}, "unattributed_or_empty", set(), None
    if not isinstance(categories, Mapping):
        tname = f"{type(categories).__module__}.{type(categories).__qualname__}"
        return "malformed", {}, "malformed", set(), f"categories_type:{tname}"
    if len(categories) == 0:
        return "present", {}, "unattributed_or_empty", set(), None

    malformed_reasons: list[str] = []
    has_unknown_source = False
    tag_classes: dict[str, set[str]] = {}
    readable_tags: set[str] = set()

    for source_key, bucket in categories.items():
        if type(source_key) is not str or not source_key.strip():
            malformed_reasons.append("invalid_source_key")
            continue
        if not isinstance(bucket, Mapping):
            malformed_reasons.append(f"invalid_bucket:{source_key}")
            continue
        raw_tags = bucket.get("tags")
        if not isinstance(raw_tags, (list, tuple)):
            malformed_reasons.append(f"invalid_tags_container:{source_key}")
            continue

        mapped_class = TAG_SOURCE_KEY_MAP_V2.get(source_key)
        if mapped_class is None:
            has_unknown_source = True
            source_class = f"unknown_source:{source_key}"
        else:
            source_class = mapped_class

        for elem in raw_tags:
            if type(elem) is not str or not elem.strip():
                malformed_reasons.append(f"invalid_tag_element:{source_key}")
                continue
            tag = normalize_classification_tag(elem)
            readable_tags.add(tag)
            tag_classes.setdefault(tag, set()).add(source_class)

    canonical_map = {tag: tuple(sorted(classes)) for tag, classes in sorted(tag_classes.items())}

    if malformed_reasons:
        err_detail = ",".join(sorted(set(malformed_reasons)))
        return "malformed", canonical_map, "malformed", readable_tags, err_detail
    if has_unknown_source:
        return "present", canonical_map, "attributed_unknown_source", readable_tags, None
    if not canonical_map:
        return "present", {}, "unattributed_or_empty", readable_tags, None
    return "present", canonical_map, "attributed_accepted", readable_tags, None


def _parse_finite_decimal(raw_val: Any) -> Decimal | None:
    if isinstance(raw_val, bool):
        return None
    if isinstance(raw_val, Decimal):
        return raw_val if raw_val.is_finite() else None
    if isinstance(raw_val, int):
        return Decimal(raw_val)
    if isinstance(raw_val, float):
        return Decimal(str(raw_val)) if math.isfinite(raw_val) else None
    if isinstance(raw_val, str):
        cleaned = raw_val.strip()
        if not cleaned:
            return None
        try:
            dec = Decimal(cleaned)
        except InvalidOperation:
            return None
        return dec if dec.is_finite() else None
    return None


def _parse_positive_decimal(raw_val: Any) -> Decimal | None:
    dec = _parse_finite_decimal(raw_val)
    return dec if dec is not None and dec > Decimal("0") else None


def _canonicalize_zero(val: Decimal) -> Decimal:
    return Decimal("0.0000") if val == Decimal("0") else val


def _pairs_consistent(
    a: Decimal, b: Decimal, *, floor: Decimal, rel: Decimal = _RELATIVE_TOLERANCE
) -> bool:
    tol = max(floor, max(a, b) * rel)
    return abs(a - b) <= tol


def _extract_agg_canonical_values(
    agg_nutrients: Mapping[str, Any],
    off_key_map: Mapping[str, str],
) -> tuple[bool, dict[str, Decimal]]:
    out: dict[str, Decimal] = {}
    for off_key, canonical_key in off_key_map.items():
        agg_entry = agg_nutrients.get(off_key)
        if (
            not isinstance(agg_entry, Mapping)
            or agg_entry.get("modifier") is not None
            or agg_entry.get("source") == "estimate"
            or agg_entry.get("value") is None
        ):
            continue
        agg_raw = _parse_finite_decimal(agg_entry.get("value"))
        if agg_raw is None or agg_raw < Decimal("0"):
            return False, {}
        agg_unit = agg_entry.get("unit")
        if canonical_key == "energy_kj":
            if agg_unit != "kJ":
                return False, {}
            out[canonical_key] = agg_raw
        elif canonical_key == "energy_kcal":
            if agg_unit != "kcal":
                return False, {}
            out[canonical_key] = agg_raw
        else:
            agg_factor = _V36_MASS_UNIT_FACTORS.get(str(agg_unit)) if agg_unit is not None else None
            if agg_factor is None:
                return False, {}
            out[canonical_key] = agg_raw * agg_factor
    return True, out


def _derived_pairs_consistent(
    primary: Mapping[str, Decimal],
    reference: Mapping[str, Decimal],
) -> bool:
    symmetric_pairs = (
        ("salt", Decimal("1"), "sodium", _SALT_PER_SODIUM, _SALT_TOLERANCE_FLOOR_G),
        ("sodium", _SALT_PER_SODIUM, "salt", Decimal("1"), _SALT_TOLERANCE_FLOOR_G),
        ("energy_kj", Decimal("1"), "energy_kcal", _KJ_PER_KCAL, _ENERGY_TOLERANCE_FLOOR_KJ),
        ("energy_kcal", _KJ_PER_KCAL, "energy_kj", Decimal("1"), _ENERGY_TOLERANCE_FLOOR_KJ),
    )
    for k1, m1, k2, m2, floor in symmetric_pairs:
        if (
            k1 in primary
            and k2 in reference
            and not _pairs_consistent(primary[k1] * m1, reference[k2] * m2, floor=floor)
        ):
            return False
    return True


def _cross_check_scaled_against_agg(
    scaled: Mapping[str, Decimal],
    agg_map: Mapping[str, Decimal],
) -> bool:
    for canonical_key, scaled_val in scaled.items():
        if canonical_key not in agg_map:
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
        if not _pairs_consistent(scaled_val, agg_map[canonical_key], floor=floor_tol):
            return False
    return _derived_pairs_consistent(scaled, agg_map)


def resolve_unit_safe_input_set_nutrients(
    raw_product: Mapping[str, Any],
    *,
    required_basis: ActiveBasis,
) -> tuple[ServingScalingStatusV2, dict[str, ScoringNutrientSnapshot]]:
    """Scale verified packaging/manufacturer serving input_sets to active basis safely.

    Never multiplies already-aggregated `aggregated_set` values and strictly
    blocks cross-dimensional `g <-> ml` scaling. Rejects any set exhibiting
    internal salt/sodium or energy_kcal/energy_kj conflict against tolerances.
    """
    nutrition = raw_product.get("nutrition")
    if not isinstance(nutrition, Mapping):
        return "blocked_no_eligible_input_set", {}
    input_sets = nutrition.get("input_sets")
    if not isinstance(input_sets, (list, tuple)):
        return "blocked_no_eligible_input_set", {}

    expected_per_unit = _REQUIRED_SERVING_UNIT_FOR_BASIS[required_basis]
    saw_unit_mismatch = False
    candidate_sets: list[Mapping[str, Any]] = []

    for iset in input_sets:
        if not isinstance(iset, Mapping):
            continue
        if iset.get("preparation") != "as_sold":
            continue
        if iset.get("source") not in _ELIGIBLE_SOURCE_CLASSES:
            continue
        if iset.get("per") != "serving":
            continue
        per_unit = iset.get("per_unit")
        if per_unit != expected_per_unit:
            saw_unit_mismatch = True
            continue
        per_qty = _parse_positive_decimal(iset.get("per_quantity"))
        if per_qty is None:
            continue
        nutrients_map = iset.get("nutrients")
        if isinstance(nutrients_map, Mapping) and len(nutrients_map) > 0:
            candidate_sets.append(iset)

    if not candidate_sets:
        if saw_unit_mismatch:
            return "blocked_unit_mismatch", {}
        return "blocked_no_eligible_input_set", {}

    chosen = sorted(
        candidate_sets,
        key=lambda s: 0 if s.get("source") == "packaging" else 1,
    )[0]
    per_qty = _parse_positive_decimal(chosen["per_quantity"])
    assert per_qty is not None
    source_cls = str(chosen["source"])
    origin = "declared" if source_cls == "packaging" else "inferred"
    raw_nutrients: Mapping[str, Any] = chosen["nutrients"]

    # Inspect mass & energy keys from raw serving input_set safely.
    off_key_map: dict[str, str] = {
        "energy-kj": "energy_kj",
        "energy-kcal": "energy_kcal",
        "saturated-fat": "saturated_fat",
        "added-sugars": "added_sugars",
        "sugars": "sugars",
        "sodium": "sodium",
        "salt": "salt",
        "fiber": "fiber",
        "proteins": "proteins",
    }
    scaled: dict[str, Decimal] = {}
    for off_key, canonical_key in off_key_map.items():
        if off_key not in raw_nutrients:
            continue
        entry = raw_nutrients[off_key]
        if entry is None:
            continue
        if not isinstance(entry, Mapping):
            return "blocked_conflict", {}
        raw_value_obj = entry.get("value")
        if raw_value_obj is None:
            continue
        raw_val = _parse_finite_decimal(raw_value_obj)
        if raw_val is None or raw_val < Decimal("0"):
            return "blocked_conflict", {}
        if entry.get("modifier") is not None:
            continue
        unit = entry.get("unit")
        if canonical_key == "energy_kj":
            if unit != "kJ":
                return "blocked_unit_mismatch", {}
            scaled_val = _canonicalize_zero(
                ((raw_val * _HUNDRED) / per_qty).quantize(_QUANTIZER_4, rounding=ROUND_HALF_UP)
            )
            if scaled_val >= _NUMERIC_12_4_LIMIT:
                return "blocked_conflict", {}
            scaled["energy_kj"] = scaled_val
        elif canonical_key == "energy_kcal":
            if unit != "kcal":
                return "blocked_unit_mismatch", {}
            scaled_val = _canonicalize_zero(
                ((raw_val * _HUNDRED) / per_qty).quantize(_QUANTIZER_4, rounding=ROUND_HALF_UP)
            )
            if scaled_val >= _NUMERIC_12_4_LIMIT:
                return "blocked_conflict", {}
            scaled["energy_kcal"] = scaled_val
        else:
            factor = _V36_MASS_UNIT_FACTORS.get(str(unit)) if unit is not None else None
            if factor is None:
                return "blocked_unit_mismatch", {}
            grams = raw_val * factor
            scaled_val = _canonicalize_zero(
                ((grams * _HUNDRED) / per_qty).quantize(_QUANTIZER_4, rounding=ROUND_HALF_UP)
            )
            if scaled_val >= _NUMERIC_12_4_LIMIT:
                return "blocked_conflict", {}
            scaled[canonical_key] = scaled_val

    if not scaled:
        return "blocked_no_eligible_input_set", {}

    # Cross-check scaled salt/sodium & energy_kj/energy_kcal consistency.
    if not _derived_pairs_consistent(scaled, scaled):
        return "blocked_conflict", {}

    # Derive energy_kj from scaled energy_kcal ONLY when energy_kj has no raw value,
    # recording explicit UpstreamDerivationSnapshot for Gate 4d verification.
    derived_energy_kj: Decimal | None = None
    if "energy_kj" not in scaled and "energy_kcal" in scaled:
        derived_energy_kj = _canonicalize_zero(
            (scaled["energy_kcal"] * _KJ_PER_KCAL).quantize(_QUANTIZER_4, rounding=ROUND_HALF_UP)
        )
        if derived_energy_kj >= _NUMERIC_12_4_LIMIT:
            return "blocked_conflict", {}

    scaled_for_agg = (
        {**scaled, "energy_kj": derived_energy_kj} if derived_energy_kj is not None else scaled
    )

    # Cross-check comparable non-estimate nutrients against aggregated_set on required_basis.
    agg = nutrition.get("aggregated_set")
    if (
        isinstance(agg, Mapping)
        and agg.get("per") == required_basis
        and agg.get("preparation") in (None, "as_sold")
    ):
        agg_nutrients = agg.get("nutrients")
        if isinstance(agg_nutrients, Mapping):
            agg_ok, agg_canon = _extract_agg_canonical_values(agg_nutrients, off_key_map)
            if not agg_ok or not _cross_check_scaled_against_agg(scaled_for_agg, agg_canon):
                return "blocked_conflict", {}

    snapshots: dict[str, ScoringNutrientSnapshot] = {}
    for key in TRACKED_NUTRIENT_KEYS:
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
                    upstream_derivation_note="scaled_from_serving_input_set",
                    upstream_derivation_rule_version=None,
                ),
            )
        elif key in scaled:
            unit_str = "kJ" if key == "energy_kj" else "g"
            snapshots[key] = ScoringNutrientSnapshot(
                nutrient_key=key,
                row_present=True,
                value=scaled[key],
                unit=unit_str,
                basis=required_basis,
                data_state="known",
                value_origin=origin,
                derivation_note="scaled_from_serving_input_set",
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


def build_scoring_input_v2(
    normalized_product: NormalizedProduct,
    *,
    raw_payload: Mapping[str, Any],
    db_observations: Sequence[Any] | None = None,
    source_host: str | None = None,
    registry: CategoryRegistrySnapshot = DEFAULT_CATEGORY_REGISTRY_V2,
) -> ScoringInputV2:
    """Build canonical ScoringInputV2 enforcing Gate 0 classification & obs-v2 integrity."""
    observations = (
        normalized_product.nutrition_observations if db_observations is None else db_observations
    )
    verify_v36_observation_integrity(
        source_api_version=normalized_product.source_api_version,
        observation_hash_version=normalized_product.observation_hash_version,
        observation_set_hash=normalized_product.observation_set_hash,
        observations=observations,
    )
    verified_hash_version: Literal["obs-v2"] = "obs-v2"
    verified_obs_hash = normalized_product.observation_set_hash
    assert verified_obs_hash is not None

    raw_product_type = _encode_raw_product_type(raw_payload)
    raw_schema_version = _encode_raw_schema_version(raw_payload)
    source_schema_version = normalized_product.source_schema_version

    product_slice = raw_payload.get("product") if isinstance(raw_payload, Mapping) else None
    product_mapping: Mapping[str, Any] = product_slice if isinstance(product_slice, Mapping) else {}

    # Extract category tags & provenance safely upfront so Gate 0 can scan ALL buckets.
    cats_state, norm_cats = _extract_categories_tags(product_mapping)
    raw_categories_snapshot = _encode_raw_categories_snapshot(product_mapping, cats_state)
    raw_cat_strings: list[str] = []
    if isinstance(product_mapping.get("categories_tags"), (list, tuple)):
        raw_cat_strings = [
            c for c in product_mapping["categories_tags"] if type(c) is str and c.strip()
        ]
    ts_state, ts_canonical, ts_provenance, readable_ts_tags, ts_err = _extract_tags_sources_v2(
        product_mapping
    )

    classification = classify_product(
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

    completeness_stage: InputCompletenessStageV2 = "withheld_gate0"
    gate1_stop: Gate1SubstageStopped = "none"
    categories_tags_state: CategoryTagsState = cats_state
    normalized_categories_tags: tuple[str, ...] = norm_cats
    raw_v36_nutrition_state = "not_evaluated"
    raw_aggregated_preparation: Mapping[str, Any] | str = "not_evaluated"
    tags_sources_state: TagsSourcesStateV1_1 = ts_state
    tags_sources_canonical: dict[str, tuple[str, ...]] = ts_canonical
    tags_sources_error_detail: str | None = ts_err
    category_provenance: CategoryProvenanceV1_1 = ts_provenance
    category_id: str | None = None
    category_status: RegistryEntryStatus | None = None
    profile_id: str | None = None
    active_basis: ActiveBasis | None = None
    sugar_basis: SugarBasisV2 | None = None
    serving_scaling_status: ServingScalingStatusV2 = "not_needed"
    nutrients: tuple[ScoringNutrientSnapshot, ...] = ()

    if classification.domain == "human_edible":
        completeness_stage = "withheld_gate1"
        if raw_product_type != {"present": True, "type": "str", "value": "food"}:
            gate1_stop = "product_type"
        elif (
            raw_schema_version != {"present": True, "type": "int", "value": 1004}
            or type(source_schema_version) is not int
            or source_schema_version != 1004
        ):
            gate1_stop = "schema_version"
        elif cats_state == "malformed":
            gate1_stop = "categories_tags_malformed"
        elif cats_state != "valid":
            gate1_stop = "categories_tags_missing"
        else:
            cont_ok, nutr_state, prep_val, stop_substage = _inspect_v36_container_and_prep(
                product_mapping
            )
            raw_v36_nutrition_state = nutr_state
            raw_aggregated_preparation = prep_val
            if not cont_ok:
                assert stop_substage in ("nutrition_container", "nutrition_preparation")
                gate1_stop = stop_substage  # type: ignore[assignment]
            else:
                # Gate 2: Registry-defined human_edible policy exclusions (NOT non_food).
                all_casefolded = set(classification.specific_food_tags) | set(
                    classification.broad_only_tags
                )
                policy_hits = registry.find_policy_exclusions(all_casefolded)
                if policy_hits:
                    completeness_stage = "withheld_gate2"
                else:
                    # Gate 3: Unknown provenance check + Controlled Category Registry resolution.
                    completeness_stage = "withheld_gate3"
                    if ts_state == "present" and ts_provenance != "attributed_unknown_source":
                        resolution = registry.resolve_category(ts_canonical)
                        if resolution.outcome == "pending_scientific_review":
                            category_status = "scientific_review"
                        elif resolution.outcome in ("resolved_approved", "resolved_provisional"):
                            cat = resolution.category
                            assert cat is not None
                            assert cat.required_basis is not None
                            assert cat.profile_id is not None
                            category_id = cat.category_id
                            category_status = cat.status
                            active_basis = cat.required_basis
                            profile_spec = registry.profile_registry.get(cat.profile_id)

                            by_key_basis: dict[tuple[str, str], NormalizedNutritionItem] = {
                                (row.nutrient_key, row.basis): row
                                for row in normalized_product.nutrition_facts
                            }
                            has_active_rows = any(
                                row.basis == active_basis
                                and type(row.nutrient_key) is str
                                and row.data_state not in ("unknown", "not_declared")
                                for row in normalized_product.nutrition_facts
                            )

                            nutrient_snapshots: dict[str, ScoringNutrientSnapshot] = {}
                            if has_active_rows:
                                for key in TRACKED_NUTRIENT_KEYS:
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
                            else:
                                scale_status, scaled_snaps = resolve_unit_safe_input_set_nutrients(
                                    product_mapping,
                                    required_basis=active_basis,
                                )
                                serving_scaling_status = scale_status
                                if scale_status == "scaled_from_input_set":
                                    nutrient_snapshots = scaled_snaps

                            if nutrient_snapshots and profile_spec is not None:
                                completeness_stage = "evaluated_gate4_or_5"
                                profile_id = cat.profile_id
                                sugar_basis = _compute_sugar_basis_v2(
                                    nutrient_snapshots,
                                    requires_strict_zero_energy_macros=(
                                        profile_spec.requires_strict_zero_energy_macros
                                    ),
                                    allows_bounded_total_sugars=(
                                        profile_spec.allows_bounded_total_sugars_interval
                                    ),
                                )
                                nutrients = tuple(
                                    nutrient_snapshots[k] for k in TRACKED_NUTRIENT_KEYS
                                )

    return ScoringInputV2(
        input_schema_version=INPUT_SCHEMA_VERSION_V2,
        engine_version=ENGINE_VERSION_V2,
        source_api_version=normalized_product.source_api_version,
        derivation_rule_version=DERIVATION_RULE_VERSION_M1C_V1,
        category_routing_rule_version=CATEGORY_ROUTING_RULE_VERSION_V2,
        classifier_rule_version=CLASSIFIER_RULE_VERSION_V2,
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
        categories_tags_state=categories_tags_state,
        raw_categories_tags_snapshot=raw_categories_snapshot,
        normalized_categories_tags=normalized_categories_tags,
        raw_v36_nutrition_state=raw_v36_nutrition_state,
        raw_aggregated_preparation=raw_aggregated_preparation,
        observation_hash_version=verified_hash_version,
        observation_set_hash=verified_obs_hash,
        tags_sources_state=tags_sources_state,
        tags_sources_canonical=tags_sources_canonical,
        tags_sources_error_detail=tags_sources_error_detail,
        category_provenance=category_provenance,
        category_id=category_id,
        category_status=category_status,
        profile=profile_id,
        basis=active_basis,
        sugar_basis=sugar_basis,
        serving_scaling_status=serving_scaling_status,
        nutrients=nutrients,
        normalized_additives_tags=normalized_additives_tags,
    )


def _compute_sugar_basis_v2(
    by_key: Mapping[str, ScoringNutrientSnapshot],
    *,
    requires_strict_zero_energy_macros: bool,
    allows_bounded_total_sugars: bool,
) -> SugarBasisV2 | None:
    if requires_strict_zero_energy_macros:
        return "water_zero_declared"
    added = by_key.get("added_sugars")
    sugars = by_key.get("sugars")
    if added is not None and added.row_present and added.data_state == "known":
        return "added_sugars"
    if (
        allows_bounded_total_sugars
        and sugars is not None
        and sugars.row_present
        and sugars.data_state == "known"
    ):
        return "bounded_total_sugars_interval"
    return None
