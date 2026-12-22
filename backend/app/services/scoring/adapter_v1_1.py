"""Adapter building canonical ScoringInputV1_1 from v3.6 domain/DB state and raw_payload."""

from __future__ import annotations

import re
from collections.abc import Mapping, Sequence
from typing import TYPE_CHECKING, Any, Literal

from app.integrations.open_food_facts.bounded_json import compute_observation_set_hash
from app.services.normalization_types import NormalizedNutritionItem, NormalizedProduct
from app.services.scoring.adapter import (
    _build_upstream_snapshot,
    _compute_sugar_basis,
    _extract_categories_tags,
    _resolve_profile_and_basis,
)
from app.services.scoring.hashing import (
    _encode_raw_product_type,
    _encode_raw_schema_version,
    _sanitize_non_json_schema_value,
)
from app.services.scoring.taxonomy import EXCLUSION_TAGS
from app.services.scoring.taxonomy_v1_1 import (
    ALLOWLIST_ELIGIBLE_CLASSES_V1_1,
    TAG_SOURCE_KEY_MAP_V1_1,
    TAG_SOURCE_RULE_HASH_V1_1,
    TAXONOMY_HASH_V1_1,
)
from app.services.scoring.types import (
    CATEGORY_ROUTING_RULE_VERSION_V1_1,
    DERIVATION_RULE_VERSION_M1C_V1,
    ENGINE_VERSION_V1_1,
    INPUT_SCHEMA_VERSION_V1_1,
    TAG_SOURCE_CLASSIFICATION_RULE_VERSION_V1_1,
    TRACKED_NUTRIENT_KEYS,
    ActiveBasis,
    CategoryProvenanceV1_1,
    CategoryTagsState,
    Gate1SubstageStopped,
    InputCompletenessStage,
    ScoringInputV1_1,
    ScoringNutrientSnapshot,
    ScoringObservationIntegrityError,
    ScoringProfile,
    SugarBasis,
    TagsSourcesStateV1_1,
    UnsupportedScoringSourceError,
)

if TYPE_CHECKING:
    from app.models.nutrition import ProductNutrition
    from app.models.nutrition_observation import ProductNutritionObservation
    from app.models.product import Product
    from app.models.source_record import ProductSourceRecord

_HEX64_RE = re.compile(r"^[0-9a-f]{64}$")


def verify_v36_observation_integrity(
    *,
    source_api_version: Any,
    observation_hash_version: Any,
    observation_set_hash: Any,
    observations: Sequence[Any],
) -> None:
    """Enforce pre-gate obs-v2 integrity invariants; raise before scoring persistence."""
    if source_api_version != "v3.6":
        raise UnsupportedScoringSourceError(
            f"v1.1.0 scoring requires source_api_version='v3.6', got {source_api_version!r}."
        )

    if observation_hash_version is None or observation_set_hash is None:
        raise ScoringObservationIntegrityError(
            "Missing v3.6 observation hash metadata "
            f"(version={observation_hash_version!r}, hash={observation_set_hash!r})."
        )

    if observation_hash_version != "obs-v2":
        raise ScoringObservationIntegrityError(
            f"Unsupported observation_hash_version for v1.1.0: {observation_hash_version!r}."
        )

    if type(observation_set_hash) is not str or not _HEX64_RE.fullmatch(observation_set_hash):
        raise ScoringObservationIntegrityError(
            f"Invalid observation_set_hash format: {observation_set_hash!r}."
        )

    recomputed = compute_observation_set_hash(observations)
    if recomputed != observation_set_hash:
        raise ScoringObservationIntegrityError(
            f"Observation-set hash mismatch: expected={observation_set_hash!r}, "
            f"recomputed={recomputed!r}."
        )


def _encode_raw_categories_snapshot(
    product: Mapping[str, Any],
    cats_state: CategoryTagsState,
) -> Any:
    if cats_state not in ("missing", "malformed"):
        return None
    if "categories_tags" not in product:
        return {"present": False, "value": None}
    return {
        "present": True,
        "value": _sanitize_non_json_schema_value(product["categories_tags"], depth=0),
    }


def _encode_raw_preparation(raw_agg: Mapping[str, Any]) -> dict[str, Any]:
    if "preparation" not in raw_agg:
        return {"present": False, "type": None, "value": None}
    prep_val = raw_agg["preparation"]
    if prep_val is None:
        return {"present": True, "type": "null", "value": None}
    if type(prep_val) is str:
        return {"present": True, "type": "str", "value": prep_val}
    return {
        "present": True,
        "type": f"{type(prep_val).__module__}.{type(prep_val).__qualname__}",
        "value": _sanitize_non_json_schema_value(prep_val, depth=0),
    }


def _inspect_v36_container_and_prep(
    product: Mapping[str, Any],
) -> tuple[bool, str, dict[str, Any] | Literal["not_evaluated"], str | None]:
    """Inspect v3.6 nutrition container structure and preparation without mutating inputs."""
    if "nutrition" not in product:
        return False, "missing_nutrition_container", "not_evaluated", "nutrition_container"
    nutrition = product["nutrition"]
    if nutrition is None:
        return False, "null_nutrition_container", "not_evaluated", "nutrition_container"
    if not isinstance(nutrition, Mapping):
        tname = f"{type(nutrition).__module__}.{type(nutrition).__qualname__}"
        return False, f"invalid_nutrition_type:{tname}", "not_evaluated", "nutrition_container"

    if "aggregated_set" not in nutrition:
        return False, "missing_aggregated_set", "not_evaluated", "nutrition_container"
    agg = nutrition["aggregated_set"]
    if agg is None:
        return False, "null_aggregated_set", "not_evaluated", "nutrition_container"
    if not isinstance(agg, Mapping):
        tname = f"{type(agg).__module__}.{type(agg).__qualname__}"
        return (
            False,
            f"invalid_aggregated_set_type:{tname}",
            "not_evaluated",
            "nutrition_container",
        )
    if len(agg) == 0:
        return False, "empty_aggregated_set", "not_evaluated", "nutrition_container"

    if (
        "nutrients" not in agg
        or agg["nutrients"] is None
        or not isinstance(agg["nutrients"], Mapping)
    ):
        nutr_val = agg.get("nutrients")
        tname = (
            "missing"
            if "nutrients" not in agg
            else (
                "null"
                if nutr_val is None
                else f"{type(nutr_val).__module__}.{type(nutr_val).__qualname__}"
            )
        )
        return (
            False,
            f"malformed_aggregated_nutrients:{tname}",
            "not_evaluated",
            "nutrition_container",
        )

    encoded_prep = _encode_raw_preparation(agg)
    if encoded_prep != {"present": True, "type": "str", "value": "as_sold"}:
        return False, "unsupported_preparation", encoded_prep, "nutrition_preparation"

    return True, "present_as_sold", encoded_prep, None


def _extract_tags_sources_v1_1(
    product: Mapping[str, Any],
) -> tuple[
    TagsSourcesStateV1_1,
    dict[str, tuple[str, ...]],
    CategoryProvenanceV1_1,
    set[str],
    str | None,
]:
    """Extract D-020 / v1.1.0 category provenance without discarding unknown source keys."""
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

        mapped_class = TAG_SOURCE_KEY_MAP_V1_1.get(source_key)
        if mapped_class is None:
            has_unknown_source = True
            source_class = f"unknown_source:{source_key}"
        else:
            source_class = mapped_class.value

        for elem in raw_tags:
            if type(elem) is not str or not elem.strip():
                malformed_reasons.append(f"invalid_tag_element:{source_key}")
                continue
            tag = elem.strip().lower()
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

    accepted_values = {c.value for c in ALLOWLIST_ELIGIBLE_CLASSES_V1_1}
    has_accepted = any(
        cls in accepted_values for classes in canonical_map.values() for cls in classes
    )
    provenance: CategoryProvenanceV1_1 = (
        "attributed_accepted" if has_accepted else "attributed_non_allowlisted"
    )
    return "present", canonical_map, provenance, readable_tags, None


def normalized_from_persisted_models(
    product: Product,
    source_record: ProductSourceRecord,
    *,
    nutrition_rows: Sequence[ProductNutrition] | None = None,
    observations: Sequence[ProductNutritionObservation] | None = None,
) -> NormalizedProduct:
    """Reconstruct a canonical NormalizedProduct view from ORM models for Stage 3B parity."""
    from app.services.barcode import validate_barcode

    validated = validate_barcode(product.barcode)
    raw_payload = source_record.raw_payload
    product_slice = raw_payload.get("product") if isinstance(raw_payload, Mapping) else None
    raw_cats = product_slice.get("categories_tags") if isinstance(product_slice, Mapping) else None
    cats_tuple = (
        tuple(c.strip().lower() for c in raw_cats if isinstance(c, str) and c.strip())
        if isinstance(raw_cats, list)
        else ()
    )

    source_nutrition = product.nutrition_facts if nutrition_rows is None else nutrition_rows
    source_observations = source_record.observations if observations is None else observations

    nutrition_items = tuple(
        NormalizedNutritionItem(
            nutrient_key=n.nutrient_key,
            basis=n.basis,  # type: ignore[arg-type]
            value_numeric=n.value_numeric,
            unit=n.unit,
            data_state=n.data_state,  # type: ignore[arg-type]
            value_origin=n.value_origin,  # type: ignore[arg-type]
            source_name=n.source_name,
            raw_value_text=n.raw_value_text,
            raw_unit=n.raw_unit,
            notes=n.notes,
        )
        for n in sorted(source_nutrition, key=lambda row: (row.nutrient_key, row.basis))
    )

    return NormalizedProduct(
        gtin14=product.gtin14,
        barcode=validated.submitted,
        barcode_format=validated.barcode_format,
        source_product_id=source_record.source_product_id,
        product_type="food",
        source_name=source_record.source_name,
        source_api_version=source_record.source_api_version,
        name=product.name,
        brand=product.brand,
        generic_name=product.generic_name,
        quantity_text=product.quantity_text,
        serving_size_text=product.serving_size_text,
        serving_quantity=product.serving_quantity,
        serving_quantity_unit=product.serving_quantity_unit,
        image_url=product.image_url,
        image_thumb_url=product.image_thumb_url,
        primary_lang=product.primary_lang,
        countries_tags=tuple(product.countries_tags),
        languages_tags=tuple(product.languages_tags),
        source_completeness_score=product.source_completeness_score,
        source_completeness_origin=product.source_completeness_origin,
        nutrition_facts=nutrition_items,
        data_quality_errors=tuple(product.data_quality_errors),
        data_quality_warnings=tuple(product.data_quality_warnings),
        source_schema_version=source_record.source_schema_version,
        source_language=source_record.source_language,
        source_last_modified_at=source_record.source_last_modified_at,
        categories_tags=cats_tuple,
        normalization_contract_version=source_record.normalization_contract_version,
        normalization_generation=source_record.normalization_generation,
        source_snapshot_hash=source_record.source_snapshot_hash,
        source_envelope_hash=source_record.source_envelope_hash,
        observation_hash_version=source_record.observation_hash_version,  # type: ignore[arg-type]
        observation_set_hash=source_record.observation_set_hash,
        nutrition_observations=tuple(
            sorted(
                source_observations,
                key=lambda obs: (obs.set_kind, obs.set_ordinal, obs.observation_ordinal),
            )
        ),  # type: ignore[arg-type]
    )


def build_scoring_input_v1_1(
    normalized_product: NormalizedProduct,
    *,
    raw_payload: Mapping[str, Any],
    db_observations: Sequence[Any] | None = None,
) -> ScoringInputV1_1:
    """Build canonical unified ScoringInputV1_1 from OFF v3.6 normalized data + raw_payload.

    Enforces pre-gate observation integrity strictly before snapshot assembly: missing
    hash metadata, unsupported observation_hash_version, or obs-v2 hash mismatches
    raise ScoringObservationIntegrityError and must never produce a withholding row.
    """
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

    completeness_stage: InputCompletenessStage = "withheld_gate1"
    gate1_stop: Gate1SubstageStopped = "none"
    categories_tags_state: CategoryTagsState = "not_evaluated"
    raw_categories_snapshot: Any = None
    normalized_categories_tags: tuple[str, ...] = ()
    raw_v36_nutrition_state = "not_evaluated"
    raw_aggregated_preparation: Mapping[str, Any] | str = "not_evaluated"
    tags_sources_state: TagsSourcesStateV1_1 = "not_evaluated"
    tags_sources_canonical: dict[str, tuple[str, ...]] = {}
    tags_sources_error_detail: str | None = None
    category_provenance: CategoryProvenanceV1_1 = "not_evaluated"
    profile: ScoringProfile | None = None
    active_basis: ActiveBasis | None = None
    sugar_basis: SugarBasis | None = None
    nutrients: tuple[ScoringNutrientSnapshot, ...] = ()

    # Gate 1(1a)-(1b): strict food product_type and built-in int == 1004 schema_version
    if raw_product_type != {"present": True, "type": "str", "value": "food"}:
        gate1_stop = "product_type"
    elif (
        raw_schema_version != {"present": True, "type": "int", "value": 1004}
        or type(source_schema_version) is not int
        or source_schema_version != 1004
    ):
        gate1_stop = "schema_version"
    else:
        product = raw_payload["product"]
        # Gate 1(1c): structural categories_tags check
        cats_state, norm_cats = _extract_categories_tags(product)
        categories_tags_state = cats_state
        raw_categories_snapshot = _encode_raw_categories_snapshot(product, cats_state)
        if cats_state == "malformed":
            gate1_stop = "categories_tags_malformed"
        elif cats_state != "valid":
            gate1_stop = "categories_tags_missing"
        else:
            normalized_categories_tags = norm_cats
            # Gate 1(1d)-(1e): v3.6 nutrition container structure & preparation == 'as_sold'
            cont_ok, nutr_state, prep_val, stop_substage = _inspect_v36_container_and_prep(product)
            raw_v36_nutrition_state = nutr_state
            raw_aggregated_preparation = prep_val
            if not cont_ok:
                assert stop_substage in ("nutrition_container", "nutrition_preparation")
                gate1_stop = stop_substage  # type: ignore[assignment]
            else:
                # Gate 2: universal exclusion checks ONLY across normalized_categories_tags
                # and every parseable tags_sources.categories bucket.
                ts_state, ts_canonical, provenance, readable_tags, ts_err = (
                    _extract_tags_sources_v1_1(product)
                )
                has_exclusion = any(tag in EXCLUSION_TAGS for tag in norm_cats) or any(
                    tag in EXCLUSION_TAGS for tag in readable_tags
                )
                if has_exclusion:
                    completeness_stage = "withheld_gate2"
                    tags_sources_state = (
                        "partial_for_exclusions" if ts_state == "malformed" else ts_state
                    )
                    tags_sources_canonical = ts_canonical
                    tags_sources_error_detail = ts_err
                    category_provenance = "not_evaluated"
                else:
                    # Gate 3: provenance classification, unknown-source rejection,
                    # allowlist & profile/basis resolution + >= 1 active-basis row check.
                    tags_sources_state = ts_state
                    tags_sources_canonical = ts_canonical
                    tags_sources_error_detail = ts_err
                    category_provenance = provenance

                    if provenance != "attributed_accepted":
                        completeness_stage = "withheld_gate3"
                    else:
                        resolved_profile, resolved_basis = _resolve_profile_and_basis(ts_canonical)
                        has_active_basis_rows = resolved_basis is not None and any(
                            row.basis == resolved_basis and type(row.nutrient_key) is str
                            for row in normalized_product.nutrition_facts
                        )
                        if (
                            resolved_profile is None
                            or resolved_basis is None
                            or not has_active_basis_rows
                        ):
                            completeness_stage = "withheld_gate3"
                        else:
                            # Gate 4 & Gate 5: build tracked nutrient snapshots
                            completeness_stage = "evaluated_gate4_or_5"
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

    return ScoringInputV1_1(
        input_schema_version=INPUT_SCHEMA_VERSION_V1_1,
        engine_version=ENGINE_VERSION_V1_1,
        source_api_version=normalized_product.source_api_version,
        derivation_rule_version=DERIVATION_RULE_VERSION_M1C_V1,
        category_routing_rule_version=CATEGORY_ROUTING_RULE_VERSION_V1_1,
        taxonomy_hash=TAXONOMY_HASH_V1_1,
        tag_source_classification_rule_version=TAG_SOURCE_CLASSIFICATION_RULE_VERSION_V1_1,
        tag_source_rule_hash=TAG_SOURCE_RULE_HASH_V1_1,
        input_completeness_stage=completeness_stage,
        gate1_substage_stopped=gate1_stop,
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
        profile=profile,
        basis=active_basis,
        sugar_basis=sugar_basis,
        nutrients=nutrients,
    )
