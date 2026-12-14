"""Pure canonical JSON serialization and SHA-256 hashing for scoring inputs."""

from __future__ import annotations

import hashlib
import json
import math
from collections.abc import Mapping
from decimal import Decimal
from enum import Enum
from typing import Any

from app.services.scoring.types import (
    MAX_RAW_SCHEMA_SANITIZE_DEPTH,
    ScoringDuplicateRowSnapshot,
    ScoringInput,
    ScoringNutrientSnapshot,
    ScoringSerializationError,
    UpstreamDerivationSnapshot,
)


def _canonicalize_decimal(obj: Decimal) -> str:
    """Serialize Decimal losslessly without scientific notation or float conversion."""
    if obj.is_finite():
        if obj == Decimal("0"):
            return "0"
        fixed = format(obj, "f")
        if "." in fixed:
            return fixed.rstrip("0").rstrip(".")
        return fixed
    if obj.is_snan():
        return "__nonfinite__:sNaN"
    if obj.is_nan():
        return "__nonfinite__:NaN"
    if obj > 0:
        return "__nonfinite__:Infinity"
    return "__nonfinite__:-Infinity"


def _canonical_json_dumps(obj: Any) -> str:
    return json.dumps(
        obj,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=True,
        allow_nan=False,
    )


def _canonicalize_for_hash(obj: Any) -> Any:
    """Recursively normalize Python values to strict canonical JSON primitives."""
    if obj is None:
        return None
    if isinstance(obj, bool):
        return obj
    if isinstance(obj, Enum):
        return _canonicalize_for_hash(obj.value)
    if isinstance(obj, int):
        return obj
    if isinstance(obj, str):
        return obj
    if isinstance(obj, Decimal):
        return _canonicalize_decimal(obj)
    if isinstance(obj, Mapping):
        for k in obj:
            if type(k) is not str:
                raise ScoringSerializationError(
                    f"Unsupported mapping key type for canonical hashing: {type(k).__qualname__}"
                )
        return {k: _canonicalize_for_hash(obj[k]) for k in sorted(obj.keys())}
    if isinstance(obj, (list, tuple)):
        return [_canonicalize_for_hash(item) for item in obj]
    if isinstance(obj, (set, frozenset)):
        canonical_items = [_canonicalize_for_hash(item) for item in obj]
        return sorted(canonical_items, key=_canonical_json_dumps)
    raise ScoringSerializationError(
        f"Unsupported value type for canonical hashing: {type(obj).__module__}.{type(obj).__qualname__}"
    )


def _float_token(v: float) -> str:
    if math.isnan(v):
        return "__nonfinite__:NaN"
    if math.isinf(v):
        return "__nonfinite__:Infinity" if v > 0 else "__nonfinite__:-Infinity"
    return float.__repr__(v)


def _sanitize_non_json_schema_value(v: Any, depth: int = 0) -> Any:
    """Encode raw non-JSON/nested values deterministically with bounded recursion."""
    if depth > MAX_RAW_SCHEMA_SANITIZE_DEPTH:
        return f"__max_depth_exceeded__:{type(v).__module__}.{type(v).__qualname__}"
    if v is None:
        return None
    if type(v) is bool:
        return v
    if isinstance(v, Enum):
        return {
            "__enum__": f"{type(v).__module__}.{type(v).__qualname__}",
            "value": _sanitize_non_json_schema_value(v.value, depth + 1),
        }
    if type(v) is int:
        return v
    if isinstance(v, int):
        return {
            "__int_subclass__": f"{type(v).__module__}.{type(v).__qualname__}",
            "value": int.__int__(v),
        }
    if type(v) is str:
        return v
    if isinstance(v, str):
        return {
            "__str_subclass__": f"{type(v).__module__}.{type(v).__qualname__}",
            "value": str.__str__(v),
        }
    if isinstance(v, float):
        tok = _float_token(v)
        if type(v) is float:
            return {"__float__": tok}
        return {
            "__float_subclass__": f"{type(v).__module__}.{type(v).__qualname__}",
            "value": tok,
        }
    if isinstance(v, Decimal):
        return {"__decimal__": _canonicalize_decimal(v)}
    if isinstance(v, list):
        items = [_sanitize_non_json_schema_value(item, depth + 1) for item in v]
        if type(v) is list:
            return items
        return {
            "__list_subclass__": f"{type(v).__module__}.{type(v).__qualname__}",
            "items": items,
        }
    if isinstance(v, tuple):
        return {"__tuple__": [_sanitize_non_json_schema_value(item, depth + 1) for item in v]}
    if isinstance(v, (set, frozenset)):
        tag = "__set__" if isinstance(v, set) else "__frozenset__"
        sanitized = [_sanitize_non_json_schema_value(item, depth + 1) for item in v]
        return {tag: sorted(sanitized, key=_canonical_json_dumps)}
    if isinstance(v, Mapping):
        entries = sorted(
            (
                [
                    _sanitize_non_json_schema_value(k, depth + 1),
                    _sanitize_non_json_schema_value(val, depth + 1),
                ]
                for k, val in v.items()
            ),
            key=_canonical_json_dumps,
        )
        if type(v) is dict:
            return {"__mapping_entries__": entries}
        return {
            "__mapping_subclass__": f"{type(v).__module__}.{type(v).__qualname__}",
            "__mapping_entries__": entries,
        }
    return f"__invalid_type__:{type(v).__module__}.{type(v).__qualname__}"


def _encode_raw_product_field(raw_payload: Any, field_name: str) -> dict[str, Any]:
    """Preserve exact un-coerced raw product field presence, runtime type, and value."""
    if not isinstance(raw_payload, Mapping):
        return {"present": False, "type": "missing_or_invalid_envelope", "value": None}
    product = raw_payload.get("product")
    if not isinstance(product, Mapping):
        return {"present": False, "type": "missing_or_invalid_product", "value": None}
    if field_name not in product:
        return {"present": False, "type": None, "value": None}

    raw_val = product[field_name]
    if raw_val is None:
        return {"present": True, "type": "null", "value": None}
    if type(raw_val) is bool:
        return {"present": True, "type": "bool", "value": raw_val}
    if isinstance(raw_val, Enum):
        return {
            "present": True,
            "type": f"{type(raw_val).__module__}.{type(raw_val).__qualname__}",
            "value": _sanitize_non_json_schema_value(raw_val, depth=0),
        }
    if type(raw_val) is int:
        return {"present": True, "type": "int", "value": raw_val}
    if isinstance(raw_val, int):
        type_name = f"{type(raw_val).__module__}.{type(raw_val).__qualname__}"
        return {
            "present": True,
            "type": type_name,
            "value": {"__int_subclass__": type_name, "value": int.__int__(raw_val)},
        }
    if type(raw_val) is str:
        return {"present": True, "type": "str", "value": raw_val}
    if isinstance(raw_val, str):
        type_name = f"{type(raw_val).__module__}.{type(raw_val).__qualname__}"
        return {
            "present": True,
            "type": type_name,
            "value": {"__str_subclass__": type_name, "value": str.__str__(raw_val)},
        }
    if isinstance(raw_val, float):
        type_label = (
            "float"
            if type(raw_val) is float
            else f"{type(raw_val).__module__}.{type(raw_val).__qualname__}"
        )
        return {"present": True, "type": type_label, "value": _float_token(raw_val)}

    if type(raw_val) is list:
        type_label = "list"
    elif type(raw_val) is dict:
        type_label = "dict"
    else:
        type_label = f"{type(raw_val).__module__}.{type(raw_val).__qualname__}"
    return {
        "present": True,
        "type": type_label,
        "value": _sanitize_non_json_schema_value(raw_val, depth=0),
    }


def _encode_raw_product_type(raw_payload: Any) -> dict[str, Any]:
    return _encode_raw_product_field(raw_payload, "product_type")


def _encode_raw_schema_version(raw_payload: Any) -> dict[str, Any]:
    return _encode_raw_product_field(raw_payload, "schema_version")


def _encode_raw_nutriments_state(raw_payload: Any) -> str:
    """Encode Gate 1(v-a) raw product.nutriments container state."""
    if not isinstance(raw_payload, Mapping):
        return "not_evaluated"
    product = raw_payload.get("product")
    if not isinstance(product, Mapping):
        return "not_evaluated"
    if "nutriments" not in product:
        return "missing"
    raw_nutr = product["nutriments"]
    if raw_nutr is None:
        return "null"
    if isinstance(raw_nutr, Mapping):
        return "present_mapping"
    return f"invalid_type:{type(raw_nutr).__module__}.{type(raw_nutr).__qualname__}"


def _encode_nutrient_slot_value(v: Any) -> Any:
    """Encode nutrient numeric/invalid slot values deterministically for input_hash."""
    if v is None:
        return None
    if type(v) is bool:
        return "__invalid_scalar__:bool:true" if v else "__invalid_scalar__:bool:false"
    if isinstance(v, Enum):
        enum_val = _canonical_json_dumps(_sanitize_non_json_schema_value(v.value, depth=0))
        return f"__invalid_scalar__:enum:{type(v).__module__}.{type(v).__qualname__}:{enum_val}"
    if isinstance(v, Decimal):
        return _canonicalize_decimal(v)
    if isinstance(v, int):
        if type(v) is int:
            return f"__invalid_scalar__:int:{int.__int__(v)}"
        return f"__invalid_scalar__:int_subclass:{type(v).__module__}.{type(v).__qualname__}:{int.__int__(v)}"
    if isinstance(v, float):
        tok = _float_token(v)
        if type(v) is float:
            return f"__invalid_scalar__:float:{tok}"
        return (
            f"__invalid_scalar__:float_subclass:{type(v).__module__}.{type(v).__qualname__}:{tok}"
        )
    if isinstance(v, str):
        if type(v) is str:
            return f"__invalid_scalar__:str:{json.dumps(v, ensure_ascii=True)}"
        return (
            f"__invalid_scalar__:str_subclass:{type(v).__module__}.{type(v).__qualname__}:"
            f"{json.dumps(str.__str__(v), ensure_ascii=True)}"
        )
    return f"__invalid_type__:{type(v).__module__}.{type(v).__qualname__}"


def _encode_snapshot_str_field(v: Any) -> Any:
    """Encode string-typed duplicate-row fields preserving malformed runtime types safely."""
    if v is None:
        return None
    if type(v) is str:
        return v
    return _encode_nutrient_slot_value(v)


def _slot_group_key(v: Any, *, row_index: int) -> tuple[Any, ...]:
    """Return a hashable, type-safe grouping key for exact built-in str or None only."""
    if v is None:
        return ("none", None)
    if type(v) is str:
        return ("str", v)
    return ("unsupported", row_index)


def _upstream_to_dict(upstream: UpstreamDerivationSnapshot | None) -> dict[str, Any] | None:
    if upstream is None:
        return None
    return {
        "upstream_basis": upstream.upstream_basis,
        "upstream_data_state": upstream.upstream_data_state,
        "upstream_derivation_note": upstream.upstream_derivation_note,
        "upstream_derivation_rule_version": upstream.upstream_derivation_rule_version,
        "upstream_nutrient_key": upstream.upstream_nutrient_key,
        "upstream_present": upstream.upstream_present,
        "upstream_unit": upstream.upstream_unit,
        "upstream_value": _encode_nutrient_slot_value(upstream.upstream_value),
        "upstream_value_origin": upstream.upstream_value_origin,
    }


def _nutrient_to_dict(item: ScoringNutrientSnapshot) -> dict[str, Any]:
    return {
        "basis": item.basis,
        "data_state": item.data_state,
        "derivation_note": item.derivation_note,
        "derivation_rule_version": item.derivation_rule_version,
        "nutrient_key": item.nutrient_key,
        "row_present": item.row_present,
        "unit": item.unit,
        "upstream": _upstream_to_dict(item.upstream),
        "value": _encode_nutrient_slot_value(item.value),
        "value_origin": item.value_origin,
    }


def _duplicate_row_to_dict(row: ScoringDuplicateRowSnapshot) -> dict[str, Any]:
    return {
        "basis": _encode_snapshot_str_field(row.basis),
        "data_state": _encode_snapshot_str_field(row.data_state),
        "derivation_note": _encode_snapshot_str_field(row.derivation_note),
        "derivation_rule_version": row.derivation_rule_version,
        "nutrient_key": _encode_snapshot_str_field(row.nutrient_key),
        "unit": _encode_snapshot_str_field(row.unit),
        "value": _encode_nutrient_slot_value(row.value),
        "value_origin": _encode_snapshot_str_field(row.value_origin),
    }


def scoring_input_to_payload(scoring_input: ScoringInput) -> dict[str, Any]:
    """Convert ScoringInput into the canonical 21-key dictionary."""
    dup_dicts = [_duplicate_row_to_dict(r) for r in scoring_input.duplicate_nutrition_rows]
    dup_sorted = sorted(
        dup_dicts,
        key=lambda d: _canonical_json_dumps(_canonicalize_for_hash(d)),
    )
    nutrients_dicts = [
        _nutrient_to_dict(n)
        for n in sorted(scoring_input.nutrients, key=lambda item: (item.nutrient_key, item.basis))
    ]
    tags_sources_dict = {
        tag: list(classes) for tag, classes in sorted(scoring_input.tags_sources_canonical.items())
    }
    return {
        "basis": scoring_input.basis,
        "categories_tags_state": scoring_input.categories_tags_state,
        "category_provenance": scoring_input.category_provenance,
        "category_routing_rule_version": scoring_input.category_routing_rule_version,
        "derivation_rule_version": scoring_input.derivation_rule_version,
        "duplicate_nutrition_rows": dup_sorted,
        "engine_version": scoring_input.engine_version,
        "normalized_categories_tags": list(scoring_input.normalized_categories_tags),
        "nutrients": nutrients_dicts,
        "profile": scoring_input.profile,
        "raw_nutriments_state": scoring_input.raw_nutriments_state,
        "raw_product_type": scoring_input.raw_product_type,
        "raw_schema_version": scoring_input.raw_schema_version,
        "source_api_version": scoring_input.source_api_version,
        "source_schema_version": scoring_input.source_schema_version,
        "sugar_basis": scoring_input.sugar_basis,
        "tag_source_classification_rule_version": (
            scoring_input.tag_source_classification_rule_version
        ),
        "tag_source_rule_hash": scoring_input.tag_source_rule_hash,
        "tags_sources_canonical": tags_sources_dict,
        "tags_sources_state": scoring_input.tags_sources_state,
        "taxonomy_hash": scoring_input.taxonomy_hash,
    }


def canonicalize_payload(payload: Any) -> str:
    """Serialize an arbitrary mapping/payload to canonical ASCII UTF-8 JSON."""
    return _canonical_json_dumps(_canonicalize_for_hash(payload))


def sha256_canonical(payload: Any) -> str:
    """Compute SHA-256 hex digest over canonical ASCII UTF-8 JSON bytes."""
    return hashlib.sha256(canonicalize_payload(payload).encode("utf-8")).hexdigest()


def canonicalize_scoring_input(scoring_input: ScoringInput) -> str:
    """Serialize ScoringInput into its canonical 21-key compact JSON string."""
    return canonicalize_payload(scoring_input_to_payload(scoring_input))


def hash_scoring_input(scoring_input: ScoringInput) -> str:
    """Compute the authoritative CHAR(64) SHA-256 input_hash for ScoringInput."""
    return hashlib.sha256(canonicalize_scoring_input(scoring_input).encode("utf-8")).hexdigest()
