"""Adapter building canonical 21-key ScoringInput from M1 domain types and raw_payload."""

from __future__ import annotations

from collections.abc import Mapping
from decimal import ROUND_HALF_UP, Decimal
from typing import TYPE_CHECKING, Any, Literal

from app.services.scoring.hashing import (
    _encode_raw_nutriments_state,
    _encode_raw_product_type,
    _encode_raw_schema_version,
    _slot_group_key,
)
from app.services.scoring.taxonomy import (
    ALLOWLIST_ELIGIBLE_CLASSES,
    BEVERAGE_ALLOWLIST_TAGS,
    EXCLUSION_TAGS,
    SOLID_ALLOWLIST_TAGS,
    TAG_SOURCE_KEY_MAP,
    TAG_SOURCE_RULE_HASH,
    TAXONOMY_HASH,
)
from app.services.scoring.types import (
    ALLOWED_NUTRITION_BASES,
    CATEGORY_ROUTING_RULE_VERSION_V1,
    DERIVATION_RULE_VERSION_M1C_V1,
    ENGINE_VERSION_V1,
    GATE_4D_NUTRIENT_ORDER,
    OPTIONAL_POSITIVE_KEYS_LEXICAL,
    REQUIRED_NEGATIVE_KEYS_LEXICAL,
    SUPPORTED_CANONICAL_NUTRIENT_KEYS,
    TAG_SOURCE_CLASSIFICATION_RULE_VERSION_V1,
    TRACKED_NUTRIENT_KEYS,
    ActiveBasis,
    CategoryProvenance,
    CategoryTagsState,
    ScoringDuplicateRowSnapshot,
    ScoringInput,
    ScoringNutrientSnapshot,
    ScoringProfile,
    SugarBasis,
    TagSourceClass,
    TagsSourcesState,
    UpstreamDerivationSnapshot,
)

if TYPE_CHECKING:
    from app.services.normalization_types import NormalizedNutritionItem, NormalizedProduct

_DERIVED_TARGET_SPEC: dict[str, tuple[str, str, str]] = {
    "energy_kj": ("derived_from_energy_kcal", "energy_kcal", "kcal"),
    "sodium": ("derived_from_salt", "salt", "g"),
}

_EXPECTED_UNITS: dict[str, str] = {
    "energy_kj": "kJ",
    "saturated_fat": "g",
    "added_sugars": "g",
    "sodium": "g",
    "fiber": "g",
    "proteins": "g",
}

_VALID_DERIVED_QUANTIZER = Decimal("0.0001")
_KJ_PER_KCAL = Decimal("4.184")
_SALT_TO_SODIUM_DIVISOR = Decimal("2.5")


def resolve_derivation_rule_version(
    role: Any,
    nutrient_key: Any,
    value_origin: Any,
    notes: Any,
) -> Literal["m1c-v1"] | None:
    """Resolve M1-C derivation rule version with exact built-in str type checks."""
    if (
        type(role) is not str
        or type(nutrient_key) is not str
        or type(value_origin) is not str
        or type(notes) is not str
    ):
        return None
    if value_origin != "derived":
        return None
    if role == "target":
        spec = _DERIVED_TARGET_SPEC.get(nutrient_key)
        if spec is not None and notes == spec[0]:
            return "m1c-v1"
        return None
    if role == "upstream":
        if (nutrient_key == "energy_kcal" and notes == "derived_from_energy_kj") or (
            nutrient_key == "salt" and notes == "derived_from_sodium"
        ):
            return "m1c-v1"
        spec = _DERIVED_TARGET_SPEC.get(nutrient_key)
        if spec is not None and notes == spec[0]:
            return "m1c-v1"
        return None
    return None


def _is_valid_canonical_slot(nutrient_key: Any, basis: Any) -> bool:
    return (
        type(nutrient_key) is str
        and nutrient_key in SUPPORTED_CANONICAL_NUTRIENT_KEYS
        and type(basis) is str
        and basis in ALLOWED_NUTRITION_BASES
    )


def _is_valid_finite_non_negative_decimal(value: Any) -> bool:
    return (
        not isinstance(value, bool)
        and isinstance(value, Decimal)
        and value.is_finite()
        and value >= Decimal("0")
    )


def _canonicalize_zero(val: Decimal) -> Decimal:
    return Decimal("0.0000") if val == Decimal("0") else val


def _extract_categories_tags(
    product: Mapping[str, Any],
) -> tuple[CategoryTagsState, tuple[str, ...]]:
    if "categories_tags" not in product or product["categories_tags"] is None:
        return "missing", ()
    raw_cats = product["categories_tags"]
    if not isinstance(raw_cats, (list, tuple)):
        return "malformed", ()
    cleaned: list[str] = []
    for item in raw_cats:
        if not isinstance(item, str) or not item.strip():
            return "malformed", ()
        cleaned.append(item.strip().lower())
    if not cleaned:
        return "missing", ()
    return "valid", tuple(sorted(set(cleaned)))


def _extract_tags_sources(
    product: Mapping[str, Any],
) -> tuple[TagsSourcesState, dict[str, tuple[str, ...]], CategoryProvenance, set[str]]:
    if "tags_sources" not in product or product["tags_sources"] is None:
        return "absent", {}, "unattributed", set()
    tags_sources = product["tags_sources"]
    if not isinstance(tags_sources, Mapping):
        return "malformed", {}, "malformed", set()
    if "categories" not in tags_sources or tags_sources["categories"] is None:
        return "absent", {}, "unattributed", set()
    categories = tags_sources["categories"]
    if not isinstance(categories, Mapping):
        return "malformed", {}, "malformed", set()
    if len(categories) == 0:
        return "absent", {}, "unattributed", set()

    malformed = False
    has_unknown_source = False
    tag_classes: dict[str, set[str]] = {}
    readable_tags: set[str] = set()

    for source_key, bucket in categories.items():
        if not isinstance(source_key, str) or not source_key.strip():
            malformed = True
            continue
        if not isinstance(bucket, Mapping):
            malformed = True
            continue
        raw_tags = bucket.get("tags")
        if not isinstance(raw_tags, (list, tuple)):
            malformed = True
            continue

        mapped_class = TAG_SOURCE_KEY_MAP.get(source_key)
        if mapped_class is None:
            has_unknown_source = True
            source_class = TagSourceClass.UNKNOWN_SOURCE.value
        else:
            source_class = mapped_class.value

        for elem in raw_tags:
            if not isinstance(elem, str) or not elem.strip():
                malformed = True
                continue
            tag = elem.strip().lower()
            readable_tags.add(tag)
            tag_classes.setdefault(tag, set()).add(source_class)

    canonical_map = {tag: tuple(sorted(classes)) for tag, classes in sorted(tag_classes.items())}

    if malformed:
        return "malformed", canonical_map, "malformed", readable_tags
    if has_unknown_source:
        return "present", canonical_map, "attributed_unknown_source", readable_tags
    if not canonical_map:
        return "present", {}, "unattributed", readable_tags
    accepted_values = {c.value for c in ALLOWLIST_ELIGIBLE_CLASSES}
    has_accepted = any(
        cls in accepted_values for classes in canonical_map.values() for cls in classes
    )
    if has_accepted:
        return "present", canonical_map, "attributed_accepted", readable_tags
    return "present", canonical_map, "attributed_inferred_only", readable_tags


def _resolve_profile_and_basis(
    tags_sources_canonical: dict[str, tuple[str, ...]],
) -> tuple[ScoringProfile | None, ActiveBasis | None]:
    accepted_values = {c.value for c in ALLOWLIST_ELIGIBLE_CLASSES}
    accepted_tags = {
        tag
        for tag, classes in tags_sources_canonical.items()
        if accepted_values.intersection(classes)
    }
    solid_hit = bool(accepted_tags & SOLID_ALLOWLIST_TAGS)
    beverage_hit = bool(accepted_tags & BEVERAGE_ALLOWLIST_TAGS)
    if solid_hit and beverage_hit:
        return None, None
    if solid_hit:
        return "general_solid_foods_100g", "100g"
    if beverage_hit:
        return "non_dairy_beverages_100ml", "100ml"
    return None, None


def _build_upstream_snapshot(
    target_key: str,
    target_notes: str | None,
    active_basis: ActiveBasis,
    by_key_basis: dict[tuple[str, str], NormalizedNutritionItem],
) -> tuple[UpstreamDerivationSnapshot, Literal["m1c-v1"] | None]:
    rule_ver = resolve_derivation_rule_version("target", target_key, "derived", target_notes)
    if rule_ver is None:
        return (
            UpstreamDerivationSnapshot(
                upstream_present=False,
                upstream_nutrient_key=None,
                upstream_value=None,
                upstream_unit=None,
                upstream_basis=None,
                upstream_data_state=None,
                upstream_value_origin=None,
                upstream_derivation_note=None,
                upstream_derivation_rule_version=None,
            ),
            None,
        )
    _, expected_upstream_key, _ = _DERIVED_TARGET_SPEC[target_key]
    upstream_row = by_key_basis.get((expected_upstream_key, active_basis))
    if upstream_row is None:
        return (
            UpstreamDerivationSnapshot(
                upstream_present=False,
                upstream_nutrient_key=expected_upstream_key,
                upstream_value=None,
                upstream_unit=None,
                upstream_basis=active_basis,
                upstream_data_state=None,
                upstream_value_origin=None,
                upstream_derivation_note=None,
                upstream_derivation_rule_version=None,
            ),
            rule_ver,
        )
    up_rule_ver = resolve_derivation_rule_version(
        "upstream",
        upstream_row.nutrient_key,
        upstream_row.value_origin,
        upstream_row.notes,
    )
    return (
        UpstreamDerivationSnapshot(
            upstream_present=True,
            upstream_nutrient_key=upstream_row.nutrient_key,
            upstream_value=upstream_row.value_numeric,
            upstream_unit=upstream_row.unit,
            upstream_basis=upstream_row.basis,
            upstream_data_state=upstream_row.data_state,
            upstream_value_origin=upstream_row.value_origin,
            upstream_derivation_note=upstream_row.notes,
            upstream_derivation_rule_version=up_rule_ver,
        ),
        rule_ver,
    )


def _passes_derived_check(snap: ScoringNutrientSnapshot, active_basis: ActiveBasis) -> bool:
    if snap.derivation_rule_version != "m1c-v1" or snap.upstream is None:
        return False
    up = snap.upstream
    if not up.upstream_present:
        return False
    spec = _DERIVED_TARGET_SPEC.get(snap.nutrient_key)
    if spec is None:
        return False
    _, expected_up_key, expected_up_unit = spec
    if up.upstream_nutrient_key != expected_up_key:
        return False
    if up.upstream_basis != active_basis:
        return False
    if up.upstream_data_state != "known":
        return False
    if up.upstream_value_origin not in ("declared", "inferred"):
        return False
    if up.upstream_unit != expected_up_unit:
        return False
    if not _is_valid_finite_non_negative_decimal(up.upstream_value):
        return False
    up_val: Decimal = up.upstream_value
    if snap.nutrient_key == "energy_kj":
        expected = _canonicalize_zero(
            (up_val * _KJ_PER_KCAL).quantize(_VALID_DERIVED_QUANTIZER, rounding=ROUND_HALF_UP)
        )
    else:
        expected = _canonicalize_zero(
            (up_val / _SALT_TO_SODIUM_DIVISOR).quantize(
                _VALID_DERIVED_QUANTIZER, rounding=ROUND_HALF_UP
            )
        )
    return snap.value == expected


def _compute_sugar_basis(
    nutrients_by_key: dict[str, ScoringNutrientSnapshot],
    active_basis: ActiveBasis,
) -> SugarBasis | None:
    for key in REQUIRED_NEGATIVE_KEYS_LEXICAL:
        row = nutrients_by_key[key]
        if row.row_present and row.data_state not in (
            "known",
            "unknown",
            "not_declared",
        ):
            return None

    sugars = nutrients_by_key["sugars"]
    if sugars.row_present:
        if sugars.data_state in ("invalid", "conflicting") or sugars.data_state not in (
            "known",
            "unknown",
            "not_declared",
            "not_applicable",
        ):
            return None
        if sugars.data_state == "known" and (
            sugars.value_origin not in ("declared", "inferred")
            or not _is_valid_finite_non_negative_decimal(sugars.value)
        ):
            return None

    for key in OPTIONAL_POSITIVE_KEYS_LEXICAL:
        row = nutrients_by_key[key]
        if row.row_present and row.data_state not in (
            "known",
            "unknown",
            "not_declared",
        ):
            return None

    for key in GATE_4D_NUTRIENT_ORDER:
        row = nutrients_by_key[key]
        if not (row.row_present and row.data_state == "known"):
            continue
        if row.value_origin not in ("declared", "inferred", "derived"):
            return None
        if row.basis != active_basis or row.unit != _EXPECTED_UNITS[key]:
            return None
        if not _is_valid_finite_non_negative_decimal(row.value):
            return None
        if row.value_origin == "derived" and not _passes_derived_check(row, active_basis):
            return None

    for key in REQUIRED_NEGATIVE_KEYS_LEXICAL:
        row = nutrients_by_key[key]
        if not row.row_present or row.data_state in ("unknown", "not_declared"):
            return None

    added = nutrients_by_key["added_sugars"]
    if (
        sugars.row_present
        and sugars.data_state == "known"
        and sugars.unit == "g"
        and added.value > sugars.value + Decimal("0.5")
    ):
        return None
    return "added_sugars"


def build_scoring_input(
    normalized_product: NormalizedProduct,
    *,
    raw_payload: Mapping[str, Any],
    engine_version: str = ENGINE_VERSION_V1,
) -> ScoringInput:
    """Build the canonical 21-key ScoringInput from NormalizedProduct and mandatory raw_payload."""
    raw_product_type = _encode_raw_product_type(raw_payload)
    raw_schema_version = _encode_raw_schema_version(raw_payload)
    source_api_version = normalized_product.source_api_version
    source_schema_version = normalized_product.source_schema_version

    categories_tags_state: CategoryTagsState = "not_evaluated"
    category_provenance: CategoryProvenance = "not_evaluated"
    normalized_categories_tags: tuple[str, ...] = ()
    raw_nutriments_state: str = "not_evaluated"
    duplicate_nutrition_rows: tuple[ScoringDuplicateRowSnapshot, ...] = ()
    tags_sources_state: TagsSourcesState = "not_evaluated"
    tags_sources_canonical: dict[str, tuple[str, ...]] = {}
    profile: ScoringProfile | None = None
    active_basis: ActiveBasis | None = None
    sugar_basis: SugarBasis | None = None
    nutrients: tuple[ScoringNutrientSnapshot, ...] = ()

    # Gate 1(i)-(ii): strict built-in int check prevents bool/float/subclass coercion
    gate1_header_ok = (
        raw_product_type == {"present": True, "type": "str", "value": "food"}
        and raw_schema_version == {"present": True, "type": "int", "value": 1004}
        and type(source_schema_version) is int
        and source_schema_version == 1004
    )

    if gate1_header_ok:
        product = raw_payload["product"]
        # Gate 1(iii)-(iv)
        cats_state, norm_cats = _extract_categories_tags(product)
        categories_tags_state = cats_state
        if cats_state == "valid":
            normalized_categories_tags = norm_cats
            # Gate 1(v-a)
            raw_nutr_state = _encode_raw_nutriments_state(raw_payload)
            raw_nutriments_state = raw_nutr_state
            if raw_nutr_state == "present_mapping":
                # Gate 1(v-b)
                grouped: dict[
                    tuple[tuple[Any, ...], tuple[Any, ...]], list[NormalizedNutritionItem]
                ] = {}
                invalid_slot_rows: list[NormalizedNutritionItem] = []
                for idx, item in enumerate(normalized_product.nutrition_facts):
                    nk_key = _slot_group_key(item.nutrient_key, row_index=idx)
                    b_key = _slot_group_key(item.basis, row_index=idx)
                    grouped.setdefault((nk_key, b_key), []).append(item)
                    if not _is_valid_canonical_slot(item.nutrient_key, item.basis):
                        invalid_slot_rows.append(item)

                flagged_rows: list[NormalizedNutritionItem] = []
                seen_ids: set[int] = set()
                for rows in grouped.values():
                    if len(rows) >= 2:
                        for r in rows:
                            if id(r) not in seen_ids:
                                seen_ids.add(id(r))
                                flagged_rows.append(r)
                for r in invalid_slot_rows:
                    if id(r) not in seen_ids:
                        seen_ids.add(id(r))
                        flagged_rows.append(r)

                if flagged_rows:
                    duplicate_nutrition_rows = tuple(
                        ScoringDuplicateRowSnapshot(
                            nutrient_key=r.nutrient_key,
                            basis=r.basis,
                            value=r.value_numeric,
                            unit=r.unit,
                            data_state=r.data_state,
                            value_origin=r.value_origin,
                            derivation_note=r.notes,
                            derivation_rule_version=resolve_derivation_rule_version(
                                "target", r.nutrient_key, r.value_origin, r.notes
                            ),
                        )
                        for r in flagged_rows
                    )
                else:
                    # Gate 2 & Gate 3
                    ts_state, ts_canonical, provenance, readable_tags = _extract_tags_sources(
                        product
                    )
                    tags_sources_state = ts_state
                    tags_sources_canonical = ts_canonical
                    category_provenance = provenance

                    has_exclusion = any(tag in EXCLUSION_TAGS for tag in norm_cats) or any(
                        tag in EXCLUSION_TAGS for tag in readable_tags
                    )
                    if not has_exclusion and provenance == "attributed_accepted":
                        resolved_profile, resolved_basis = _resolve_profile_and_basis(ts_canonical)
                        if (
                            resolved_profile is not None
                            and resolved_basis is not None
                            and any(
                                row.basis == resolved_basis
                                for row in normalized_product.nutrition_facts
                            )
                        ):
                            profile = resolved_profile
                            active_basis = resolved_basis
                            by_key_basis: dict[tuple[str, str], NormalizedNutritionItem] = {
                                (row.nutrient_key, row.basis): row
                                for row in normalized_product.nutrition_facts
                            }
                            nutrient_snapshots: dict[str, ScoringNutrientSnapshot] = {}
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

                            sugar_basis = _compute_sugar_basis(nutrient_snapshots, active_basis)
                            nutrients = tuple(nutrient_snapshots[k] for k in TRACKED_NUTRIENT_KEYS)

    return ScoringInput(
        engine_version=engine_version,
        derivation_rule_version=DERIVATION_RULE_VERSION_M1C_V1,
        category_routing_rule_version=CATEGORY_ROUTING_RULE_VERSION_V1,
        taxonomy_hash=TAXONOMY_HASH,
        tag_source_classification_rule_version=TAG_SOURCE_CLASSIFICATION_RULE_VERSION_V1,
        tag_source_rule_hash=TAG_SOURCE_RULE_HASH,
        basis=active_basis,
        categories_tags_state=categories_tags_state,
        category_provenance=category_provenance,
        duplicate_nutrition_rows=duplicate_nutrition_rows,
        normalized_categories_tags=normalized_categories_tags,
        profile=profile,
        raw_nutriments_state=raw_nutriments_state,
        raw_product_type=raw_product_type,
        raw_schema_version=raw_schema_version,
        source_api_version=source_api_version,
        source_schema_version=source_schema_version,
        sugar_basis=sugar_basis,
        tags_sources_canonical=tags_sources_canonical,
        tags_sources_state=tags_sources_state,
        nutrients=nutrients,
    )
