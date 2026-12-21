"""Pure, deterministic OFF v3.6 nutrition & observation normalizer (Proposal B Phase 1B).

Implements the D-020 dual OFF v3.6 contract while leaving legacy v3 normalization
in ``nutrition_processor.py`` and frozen Stage 2 ``v1.0.0`` completely untouched.
"""

from __future__ import annotations

import decimal
from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation
from typing import Any

from app.integrations.open_food_facts.bounded_json import compute_observation_set_hash
from app.services.normalization_types import (
    NormalizedNutritionItem,
    NormalizedObservationItem,
    NutritionBasis,
    NutritionProcessingResult,
    ObservationBasis,
    ObservationEligibilityStatus,
    ObservationModifier,
    ObservationPreparation,
    ObservationSetKind,
    ObservationSourceClass,
)
from app.services.nutrition_processor import (
    _CORE_NUTRIENT_DEFAULT_UNITS,
    _KJ_PER_KCAL,
    _MACRO_TOLERANCE_G,
    _MASS_100G_LIMIT,
    _NON_MASS_OFF_NUTRIENTS,
    _NUMERIC_12_4_LIMIT,
    _NUMERIC_QUANTIZER,
    _RELATIVE_TOLERANCE,
    _SALT_PER_SODIUM,
    _SALT_TOLERANCE_FLOOR_G,
    _SKIPPED_OFF_PREFIXES,
    _SUPPORTED_MASS_MICRONUTRIENTS,
    CORE_NUTRIENT_KEYS,
    _add_unique,
    _canonicalize_zero,
    _is_energy_pair_consistent,
    _is_prepared_stem,
    _normalize_nutrition_decimal,
)

SOURCE_NAME = "open_food_facts"
OBSERVATION_HASH_VERSION_V2 = "obs-v2"

MAX_RAW_BASIS_CHARS = 256
_MAX_RAW_VALUE_PREVIEW_CHARS = 256
_MAX_OBSERVATION_DIGITS = 128

_BASIS_ORDER: tuple[NutritionBasis, ...] = ("100g", "100ml", "serving")
_ALLOWED_BASES = frozenset({"100g", "100ml", "serving"})
_KNOWN_SOURCE_CLASSES = frozenset({"packaging", "manufacturer", "estimate", "rules", "ml"})
_ELIGIBLE_SOURCE_CLASSES = frozenset({"packaging", "manufacturer"})
_ALLOWED_MODIFIERS = frozenset({"~", "<", ">"})

# D-020 deterministic mass conversions for OFF v3.6 explicit {value, unit} pairs.
_V36_MASS_UNIT_FACTORS: dict[str, Decimal] = {
    "kg": Decimal("1000"),
    "g": Decimal("1"),
    "mg": Decimal("0.001"),
    "\u00b5g": Decimal("0.000001"),  # U+00B5 MICRO SIGN
    "\u03bcg": Decimal("0.000001"),  # U+03BC GREEK SMALL LETTER MU
    "mcg": Decimal("0.000001"),
    "ug": Decimal("0.000001"),
}

_PROJECTABLE_MASS_KEYS: frozenset[str] = (
    frozenset(k for k in _CORE_NUTRIENT_DEFAULT_UNITS if k not in ("energy_kcal", "energy_kj"))
    | _SUPPORTED_MASS_MICRONUTRIENTS
)
_PINNED_CANONICAL_LOOKUP: dict[str, str] = {
    **{k.replace("_", "-"): k for k in _CORE_NUTRIENT_DEFAULT_UNITS},
    **{k: k for k in _CORE_NUTRIENT_DEFAULT_UNITS},
    **{k.replace("_", "-"): k for k in _SUPPORTED_MASS_MICRONUTRIENTS},
    **{k: k for k in _SUPPORTED_MASS_MICRONUTRIENTS},
}
_STD_OFF_KEY: dict[str, str] = {k: k.replace("_", "-") for k in _CORE_NUTRIENT_DEFAULT_UNITS}
_STD_OFF_KEY.update({k: k.replace("_", "-") for k in _SUPPORTED_MASS_MICRONUTRIENTS})


@dataclass(slots=True)
class _ObservationDraft:
    set_kind: ObservationSetKind
    set_ordinal: int
    observation_ordinal: int
    preparation: ObservationPreparation
    source_class: ObservationSourceClass
    basis: ObservationBasis
    raw_nutrient_key: str
    raw_basis: str | None
    raw_basis_truncated: bool
    raw_basis_value_type: str
    raw_value_text: str | None
    raw_value_numeric: Decimal | None
    raw_unit: str | None
    raw_modifier: str | None
    modifier: ObservationModifier | None
    value_computed_numeric: Decimal | None
    canonical_nutrient_key: str | None
    canonical_value_numeric: Decimal | None
    canonical_unit: str | None
    eligibility_status: ObservationEligibilityStatus
    notes: str | None = None
    exact_key_priority: int = 99


def _append_note(existing: str | None, note: str) -> str:
    if not existing:
        return note
    if note in existing.split(";"):
        return existing
    return f"{existing};{note}"


def _bounded_preview(raw_val: Any, *, limit: int = _MAX_RAW_VALUE_PREVIEW_CHARS) -> str:
    text = str(raw_val)
    if len(text) <= limit:
        return text
    return f"{text[: limit - 3]}..."


def _extract_raw_basis(entry: dict[str, Any]) -> tuple[ObservationBasis, str | None, bool, str]:
    if "source_per" not in entry:
        return "unsupported", None, False, "absent"
    val = entry["source_per"]
    if val is None:
        return "unsupported", None, False, "null"
    if type(val) is bool:
        return "unsupported", ("true" if val else "false"), False, "boolean"
    if isinstance(val, (int, Decimal, float)):
        raw_str = str(val)
        return (
            "unsupported",
            raw_str[:MAX_RAW_BASIS_CHARS],
            len(raw_str) > MAX_RAW_BASIS_CHARS,
            "number",
        )
    if isinstance(val, list):
        raw_str = str(val)
        return (
            "unsupported",
            raw_str[:MAX_RAW_BASIS_CHARS],
            len(raw_str) > MAX_RAW_BASIS_CHARS,
            "array",
        )
    if isinstance(val, dict):
        raw_str = str(val)
        return (
            "unsupported",
            raw_str[:MAX_RAW_BASIS_CHARS],
            len(raw_str) > MAX_RAW_BASIS_CHARS,
            "object",
        )
    if isinstance(val, str):
        truncated = len(val) > MAX_RAW_BASIS_CHARS
        raw_str = val[:MAX_RAW_BASIS_CHARS]
        cleaned = val.strip().lower()
        basis: ObservationBasis = cleaned if cleaned in _ALLOWED_BASES else "unsupported"  # type: ignore[assignment]
        return basis, raw_str, truncated, "string"
    raw_str = str(val)
    return (
        "unsupported",
        raw_str[:MAX_RAW_BASIS_CHARS],
        len(raw_str) > MAX_RAW_BASIS_CHARS,
        "string",
    )


def _extract_preparation(nutrition_set: dict[str, Any]) -> ObservationPreparation:
    if "preparation" not in nutrition_set or nutrition_set["preparation"] is None:
        return "as_sold"
    raw_prep = nutrition_set["preparation"]
    if not isinstance(raw_prep, str):
        return "unsupported"
    cleaned = raw_prep.strip().lower()
    if not cleaned:
        return "unknown"
    if cleaned in ("as_sold", "as-sold", "as sold"):
        return "as_sold"
    if cleaned == "prepared":
        return "prepared"
    return "unsupported"


def _extract_source_class(
    entry: dict[str, Any],
    set_default_source: str | None,
    warnings: list[str],
) -> ObservationSourceClass:
    if "source" in entry:
        raw_src = entry["source"]
    elif set_default_source is not None:
        raw_src = set_default_source
    else:
        return "absent"

    if raw_src is None or not isinstance(raw_src, str) or not raw_src.strip():
        return "malformed"
    cleaned = raw_src.strip().lower()
    if cleaned in _KNOWN_SOURCE_CLASSES:
        return cleaned  # type: ignore[return-value]
    _add_unique(warnings, f"v36_unknown_nutrient_source:{cleaned}")
    return "unknown"


def _extract_modifier(entry: dict[str, Any]) -> tuple[str | None, ObservationModifier | None, bool]:
    if "modifier" not in entry or entry["modifier"] is None:
        return None, None, True
    raw_mod = entry["modifier"]
    if not isinstance(raw_mod, str):
        return _bounded_preview(raw_mod), None, False
    cleaned = raw_mod.strip()
    if not cleaned:
        return raw_mod, None, True
    if cleaned in _ALLOWED_MODIFIERS:
        return raw_mod, cleaned, True  # type: ignore[return-value]
    return raw_mod, None, False


def _parse_v36_decimal(raw_val: Any) -> Decimal | None:
    if raw_val is None or isinstance(raw_val, bool):
        return None
    if isinstance(raw_val, Decimal):
        return raw_val if raw_val.is_finite() else None
    if isinstance(raw_val, int):
        return Decimal(raw_val)
    if isinstance(raw_val, str):
        stripped = raw_val.strip()
        if not stripped or "_" in stripped:
            return None
        try:
            dec = Decimal(stripped)
        except InvalidOperation:
            return None
        return dec if dec.is_finite() else None
    return None


def _validate_and_normalize_v36_decimal(
    raw_val: Any,
    *,
    prefix: str,
) -> tuple[Decimal | None, str | None]:
    parsed = _parse_v36_decimal(raw_val)
    if parsed is None:
        return None, f"{prefix}_non_numeric"
    tup = parsed.as_tuple()
    if len(tup.digits) > _MAX_OBSERVATION_DIGITS and not all(d == 0 for d in tup.digits):
        return None, f"{prefix}_excessive_digits"
    normalized, err = _normalize_nutrition_decimal(parsed)
    if normalized is None:
        return None, f"{prefix}_{err or 'invalid'}"
    return normalized, None


def _resolve_v36_key_and_priority(
    raw_key: str,
    raw_unit: str | None,
) -> tuple[str | None, int, bool]:
    """Return (canonical_key, exact_key_priority, is_unmapped_or_skipped)."""
    folded = raw_key.strip().lower()
    norm_key = folded.replace("-", "_")

    if not norm_key or _is_prepared_stem(folded):
        return None, 99, True
    for prefix in _SKIPPED_OFF_PREFIXES:
        if folded.startswith(prefix) or norm_key.startswith(prefix.replace("-", "_")):
            return None, 99, True

    if norm_key in _NON_MASS_OFF_NUTRIENTS:
        return norm_key, 99, True

    if folded == "energy":
        unit_lower = raw_unit.strip().lower() if raw_unit is not None else ""
        if unit_lower == "kj":
            return "energy_kj", 5, False
        if unit_lower == "kcal":
            return "energy_kcal", 5, False
        # Unrecognized/missing energy unit must fail closed as 'invalid', not skipped.
        return None, 5, False

    canonical_key = _PINNED_CANONICAL_LOOKUP.get(norm_key)
    if canonical_key is None:
        return None, 99, True

    std_off = _STD_OFF_KEY[canonical_key]
    if raw_key == std_off:
        prio = 0
    elif raw_key == canonical_key and canonical_key != std_off:
        prio = 1
    elif folded == std_off:
        prio = 2
    elif folded == canonical_key and canonical_key != std_off:
        prio = 3
    else:
        prio = 4
    return canonical_key, prio, False


def _scale_and_validate_canonical_value(
    *,
    canonical_key: str,
    basis: ObservationBasis,
    raw_numeric: Decimal,
    raw_unit: str | None,
) -> tuple[Decimal | None, str | None, str | None]:
    if raw_unit is None or not raw_unit.strip():
        return None, None, "missing_or_empty_unit"
    unit_lower = raw_unit.strip().lower()

    if canonical_key == "energy_kcal":
        if unit_lower != "kcal":
            return None, None, "unsupported_unit"
        return raw_numeric, "kcal", None

    if canonical_key == "energy_kj":
        if unit_lower != "kj":
            return None, None, "unsupported_unit"
        return raw_numeric, "kJ", None

    factor = _V36_MASS_UNIT_FACTORS.get(unit_lower)
    if factor is None:
        return None, None, "unsupported_unit"

    with decimal.localcontext() as ctx:
        ctx.prec = _MAX_OBSERVATION_DIGITS
        scaled = raw_numeric * factor

    canonical_norm, err = _normalize_nutrition_decimal(scaled)
    if canonical_norm is None:
        return None, None, f"canonical_conversion_{err or 'overflow'}"

    if (
        basis == "100g"
        and canonical_key in _PROJECTABLE_MASS_KEYS
        and canonical_norm > _MASS_100G_LIMIT
    ):
        return None, None, "exceeds_100g_mass_bound"

    return canonical_norm, "g", None


def _build_observation_draft(
    *,
    set_kind: ObservationSetKind,
    set_ordinal: int,
    observation_ordinal: int,
    preparation: ObservationPreparation,
    set_default_source: str | None,
    raw_nutrient_key: str,
    entry: Any,
    warnings: list[str],
) -> _ObservationDraft:
    if not isinstance(entry, dict):
        return _ObservationDraft(
            set_kind=set_kind,
            set_ordinal=set_ordinal,
            observation_ordinal=observation_ordinal,
            preparation=preparation,
            source_class="malformed",
            basis="unsupported",
            raw_nutrient_key=raw_nutrient_key,
            raw_basis=None,
            raw_basis_truncated=False,
            raw_basis_value_type="absent",
            raw_value_text=_bounded_preview(entry) if entry is not None else None,
            raw_value_numeric=None,
            raw_unit=None,
            raw_modifier=None,
            modifier=None,
            value_computed_numeric=None,
            canonical_nutrient_key=None,
            canonical_value_numeric=None,
            canonical_unit=None,
            eligibility_status="invalid",
            notes="malformed_nutrient_entry",
        )

    basis, raw_basis, raw_basis_truncated, raw_basis_value_type = _extract_raw_basis(entry)
    source_class = _extract_source_class(entry, set_default_source, warnings)

    raw_unit_obj = entry.get("unit")
    raw_unit = str(raw_unit_obj) if raw_unit_obj is not None else None

    raw_mod, modifier, modifier_valid = _extract_modifier(entry)
    raw_val_obj = entry.get("value")
    raw_value_text = _bounded_preview(raw_val_obj) if raw_val_obj is not None else None

    notes: str | None = None
    value_computed_numeric: Decimal | None = None
    if "value_computed" in entry and entry["value_computed"] is not None:
        vc_norm, vc_err = _validate_and_normalize_v36_decimal(
            entry["value_computed"], prefix="value_computed"
        )
        if vc_norm is not None:
            value_computed_numeric = vc_norm
        elif vc_err is not None:
            notes = _append_note(notes, vc_err)

    raw_numeric, raw_err = _validate_and_normalize_v36_decimal(raw_val_obj, prefix="raw_value")
    if raw_err is not None:
        notes = _append_note(notes, raw_err)

    canonical_key, exact_key_prio, is_unmapped_or_skipped = _resolve_v36_key_and_priority(
        raw_nutrient_key, raw_unit
    )

    # Precedence (a): Context / container exclusion
    if set_kind == "input_set" or preparation != "as_sold" or basis == "unsupported":
        return _ObservationDraft(
            set_kind=set_kind,
            set_ordinal=set_ordinal,
            observation_ordinal=observation_ordinal,
            preparation=preparation,
            source_class=source_class,
            basis=basis,
            raw_nutrient_key=raw_nutrient_key,
            raw_basis=raw_basis,
            raw_basis_truncated=raw_basis_truncated,
            raw_basis_value_type=raw_basis_value_type,
            raw_value_text=raw_value_text,
            raw_value_numeric=raw_numeric,
            raw_unit=raw_unit,
            raw_modifier=raw_mod,
            modifier=modifier,
            value_computed_numeric=value_computed_numeric,
            canonical_nutrient_key=canonical_key if not is_unmapped_or_skipped else None,
            canonical_value_numeric=None,
            canonical_unit=None,
            eligibility_status="unsupported_context",
            notes=notes,
            exact_key_priority=exact_key_prio,
        )

    # Precedence (b): Unmapped / skipped / non-mass keys
    if is_unmapped_or_skipped:
        return _ObservationDraft(
            set_kind=set_kind,
            set_ordinal=set_ordinal,
            observation_ordinal=observation_ordinal,
            preparation=preparation,
            source_class=source_class,
            basis=basis,
            raw_nutrient_key=raw_nutrient_key,
            raw_basis=raw_basis,
            raw_basis_truncated=raw_basis_truncated,
            raw_basis_value_type=raw_basis_value_type,
            raw_value_text=raw_value_text,
            raw_value_numeric=raw_numeric,
            raw_unit=raw_unit,
            raw_modifier=raw_mod,
            modifier=modifier,
            value_computed_numeric=value_computed_numeric,
            canonical_nutrient_key=canonical_key,
            canonical_value_numeric=None,
            canonical_unit=None,
            eligibility_status="unmapped_or_skipped",
            notes=notes,
            exact_key_priority=exact_key_prio,
        )

    # Precedence (c): Invalid modifier format, invalid energy unit, numeric failure, or unit failure
    if not modifier_valid:
        notes = _append_note(notes, "invalid_modifier")
        return _ObservationDraft(
            set_kind=set_kind,
            set_ordinal=set_ordinal,
            observation_ordinal=observation_ordinal,
            preparation=preparation,
            source_class=source_class,
            basis=basis,
            raw_nutrient_key=raw_nutrient_key,
            raw_basis=raw_basis,
            raw_basis_truncated=raw_basis_truncated,
            raw_basis_value_type=raw_basis_value_type,
            raw_value_text=raw_value_text,
            raw_value_numeric=raw_numeric,
            raw_unit=raw_unit,
            raw_modifier=raw_mod,
            modifier=None,
            value_computed_numeric=value_computed_numeric,
            canonical_nutrient_key=canonical_key,
            canonical_value_numeric=None,
            canonical_unit=None,
            eligibility_status="invalid",
            notes=notes,
            exact_key_priority=exact_key_prio,
        )

    if canonical_key is None:
        # Specifically unsuffixed 'energy' with invalid or missing unit
        notes = _append_note(notes, "energy_invalid_or_missing_unit")
        _add_unique(warnings, f"ambiguous_unsuffixed_energy:{basis}")
        return _ObservationDraft(
            set_kind=set_kind,
            set_ordinal=set_ordinal,
            observation_ordinal=observation_ordinal,
            preparation=preparation,
            source_class=source_class,
            basis=basis,
            raw_nutrient_key=raw_nutrient_key,
            raw_basis=raw_basis,
            raw_basis_truncated=raw_basis_truncated,
            raw_basis_value_type=raw_basis_value_type,
            raw_value_text=raw_value_text,
            raw_value_numeric=raw_numeric,
            raw_unit=raw_unit,
            raw_modifier=raw_mod,
            modifier=modifier,
            value_computed_numeric=value_computed_numeric,
            canonical_nutrient_key=None,
            canonical_value_numeric=None,
            canonical_unit=None,
            eligibility_status="invalid",
            notes=notes,
            exact_key_priority=exact_key_prio,
        )

    if raw_numeric is None:
        return _ObservationDraft(
            set_kind=set_kind,
            set_ordinal=set_ordinal,
            observation_ordinal=observation_ordinal,
            preparation=preparation,
            source_class=source_class,
            basis=basis,
            raw_nutrient_key=raw_nutrient_key,
            raw_basis=raw_basis,
            raw_basis_truncated=raw_basis_truncated,
            raw_basis_value_type=raw_basis_value_type,
            raw_value_text=raw_value_text,
            raw_value_numeric=None,
            raw_unit=raw_unit,
            raw_modifier=raw_mod,
            modifier=modifier,
            value_computed_numeric=value_computed_numeric,
            canonical_nutrient_key=canonical_key,
            canonical_value_numeric=None,
            canonical_unit=None,
            eligibility_status="invalid",
            notes=notes,
            exact_key_priority=exact_key_prio,
        )

    canonical_value, canonical_unit, conv_err = _scale_and_validate_canonical_value(
        canonical_key=canonical_key,
        basis=basis,
        raw_numeric=raw_numeric,
        raw_unit=raw_unit,
    )
    if canonical_value is None or canonical_unit is None:
        assert conv_err is not None
        notes = _append_note(notes, conv_err)
        if conv_err in ("unsupported_unit", "missing_or_empty_unit"):
            _add_unique(
                warnings,
                f"unsupported_nutrient_unit:{basis}:{canonical_key}:{raw_unit}",
            )
        return _ObservationDraft(
            set_kind=set_kind,
            set_ordinal=set_ordinal,
            observation_ordinal=observation_ordinal,
            preparation=preparation,
            source_class=source_class,
            basis=basis,
            raw_nutrient_key=raw_nutrient_key,
            raw_basis=raw_basis,
            raw_basis_truncated=raw_basis_truncated,
            raw_basis_value_type=raw_basis_value_type,
            raw_value_text=raw_value_text,
            raw_value_numeric=raw_numeric,
            raw_unit=raw_unit,
            raw_modifier=raw_mod,
            modifier=modifier,
            value_computed_numeric=value_computed_numeric,
            canonical_nutrient_key=canonical_key,
            canonical_value_numeric=None,
            canonical_unit=None,
            eligibility_status="invalid",
            notes=notes,
            exact_key_priority=exact_key_prio,
        )

    # Precedence (d): Policy exclusions (modifiers '~'/'<'/'>' or non-packaging/manufacturer sources)
    if modifier is not None or source_class not in _ELIGIBLE_SOURCE_CLASSES:
        if source_class == "estimate":
            _add_unique(warnings, f"v36_estimate_excluded:{basis}:{canonical_key}")
        elif modifier is not None:
            _add_unique(warnings, f"v36_modifier_excluded:{basis}:{canonical_key}:{modifier}")
        return _ObservationDraft(
            set_kind=set_kind,
            set_ordinal=set_ordinal,
            observation_ordinal=observation_ordinal,
            preparation=preparation,
            source_class=source_class,
            basis=basis,
            raw_nutrient_key=raw_nutrient_key,
            raw_basis=raw_basis,
            raw_basis_truncated=raw_basis_truncated,
            raw_basis_value_type=raw_basis_value_type,
            raw_value_text=raw_value_text,
            raw_value_numeric=raw_numeric,
            raw_unit=raw_unit,
            raw_modifier=raw_mod,
            modifier=modifier,
            value_computed_numeric=value_computed_numeric,
            canonical_nutrient_key=canonical_key,
            canonical_value_numeric=canonical_value,
            canonical_unit=canonical_unit,
            eligibility_status="excluded_policy",
            notes=notes,
            exact_key_priority=exact_key_prio,
        )

    # Precedence (e): Eligible candidate ready for deterministic selection
    return _ObservationDraft(
        set_kind=set_kind,
        set_ordinal=set_ordinal,
        observation_ordinal=observation_ordinal,
        preparation=preparation,
        source_class=source_class,
        basis=basis,
        raw_nutrient_key=raw_nutrient_key,
        raw_basis=raw_basis,
        raw_basis_truncated=raw_basis_truncated,
        raw_basis_value_type=raw_basis_value_type,
        raw_value_text=raw_value_text,
        raw_value_numeric=raw_numeric,
        raw_unit=raw_unit,
        raw_modifier=raw_mod,
        modifier=None,
        value_computed_numeric=value_computed_numeric,
        canonical_nutrient_key=canonical_key,
        canonical_value_numeric=canonical_value,
        canonical_unit=canonical_unit,
        eligibility_status="eligible_candidate",
        notes=notes,
        exact_key_priority=exact_key_prio,
    )


def _opt_str(val: str | None) -> tuple[int, str]:
    return (0, val) if val is not None else (1, "")


def _opt_dec(val: Decimal | None) -> tuple[int, Decimal]:
    return (0, val) if val is not None else (1, Decimal(0))


def _content_comparator_key(obs: _ObservationDraft) -> tuple[Any, ...]:
    source_priority = 0 if obs.source_class == "packaging" else 1
    return (
        source_priority,
        obs.exact_key_priority,
        obs.set_kind,
        obs.set_ordinal,
        obs.preparation,
        obs.source_class,
        obs.basis,
        obs.raw_nutrient_key,
        _opt_str(obs.canonical_nutrient_key),
        _opt_str(obs.canonical_unit),
        _opt_dec(obs.canonical_value_numeric),
        _opt_dec(obs.raw_value_numeric),
        _opt_str(obs.raw_value_text),
        _opt_str(obs.raw_unit),
        _opt_str(obs.raw_basis),
        1 if obs.raw_basis_truncated else 0,
        obs.raw_basis_value_type,
        _opt_str(obs.raw_modifier),
        _opt_str(obs.modifier),
        _opt_dec(obs.value_computed_numeric),
        _opt_str(obs.notes),
        obs.observation_ordinal,
    )


def _value_origin_for_source(source_class: ObservationSourceClass) -> str:
    return "declared" if source_class == "packaging" else "inferred"


def _reconcile_v36_energy_for_basis(
    items: dict[str, NormalizedNutritionItem],
    basis: NutritionBasis,
    warnings: list[str],
) -> None:
    kcal_item = items["energy_kcal"]
    kj_item = items["energy_kj"]

    if (
        kcal_item.data_state == "known"
        and kcal_item.value_numeric is not None
        and kj_item.data_state == "known"
        and kj_item.value_numeric is not None
    ):
        if not _is_energy_pair_consistent(kcal_item.value_numeric, kj_item.value_numeric):
            items["energy_kcal"] = NormalizedNutritionItem(
                nutrient_key=kcal_item.nutrient_key,
                basis=basis,
                value_numeric=kcal_item.value_numeric,
                unit=kcal_item.unit,
                data_state="conflicting",
                value_origin=kcal_item.value_origin,
                source_name=SOURCE_NAME,
                raw_value_text=kcal_item.raw_value_text,
                raw_unit=kcal_item.raw_unit,
                notes="energy_kcal_kj_mismatch",
            )
            items["energy_kj"] = NormalizedNutritionItem(
                nutrient_key=kj_item.nutrient_key,
                basis=basis,
                value_numeric=kj_item.value_numeric,
                unit=kj_item.unit,
                data_state="conflicting",
                value_origin=kj_item.value_origin,
                source_name=SOURCE_NAME,
                raw_value_text=kj_item.raw_value_text,
                raw_unit=kj_item.raw_unit,
                notes="energy_kcal_kj_mismatch",
            )
        return

    if (
        kcal_item.data_state == "known"
        and kcal_item.value_numeric is not None
        and kj_item.data_state == "unknown"
    ):
        raw_kj = kcal_item.value_numeric * _KJ_PER_KCAL
        if raw_kj >= _NUMERIC_12_4_LIMIT:
            _add_unique(warnings, f"derived_energy_kj_overflow:{basis}")
            return
        derived_kj = _canonicalize_zero(raw_kj.quantize(_NUMERIC_QUANTIZER, rounding=ROUND_HALF_UP))
        if derived_kj >= _NUMERIC_12_4_LIMIT:
            _add_unique(warnings, f"derived_energy_kj_overflow:{basis}")
            return
        items["energy_kj"] = NormalizedNutritionItem(
            nutrient_key="energy_kj",
            basis=basis,
            value_numeric=derived_kj,
            unit=_CORE_NUTRIENT_DEFAULT_UNITS["energy_kj"],
            data_state="known",
            value_origin="derived",
            source_name=SOURCE_NAME,
            notes="derived_from_energy_kcal",
        )
        return

    if (
        kj_item.data_state == "known"
        and kj_item.value_numeric is not None
        and kcal_item.data_state == "unknown"
    ):
        derived_kcal = _canonicalize_zero(
            (kj_item.value_numeric / _KJ_PER_KCAL).quantize(
                _NUMERIC_QUANTIZER, rounding=ROUND_HALF_UP
            )
        )
        items["energy_kcal"] = NormalizedNutritionItem(
            nutrient_key="energy_kcal",
            basis=basis,
            value_numeric=derived_kcal,
            unit=_CORE_NUTRIENT_DEFAULT_UNITS["energy_kcal"],
            data_state="known",
            value_origin="derived",
            source_name=SOURCE_NAME,
            notes="derived_from_energy_kj",
        )


def _reconcile_v36_salt_sodium_for_basis(
    items: dict[str, NormalizedNutritionItem],
    basis: NutritionBasis,
    warnings: list[str],
) -> None:
    salt_item = items["salt"]
    sodium_item = items["sodium"]

    if (
        salt_item.data_state == "known"
        and salt_item.value_numeric is not None
        and sodium_item.data_state == "known"
        and sodium_item.value_numeric is not None
    ):
        sodium_as_salt = sodium_item.value_numeric * _SALT_PER_SODIUM
        diff_g = abs(salt_item.value_numeric - sodium_as_salt)
        tol_g = max(
            _SALT_TOLERANCE_FLOOR_G,
            max(salt_item.value_numeric, sodium_as_salt) * _RELATIVE_TOLERANCE,
        )
        if diff_g > tol_g:
            items["salt"] = NormalizedNutritionItem(
                nutrient_key="salt",
                basis=basis,
                value_numeric=salt_item.value_numeric,
                unit=salt_item.unit,
                data_state="conflicting",
                value_origin=salt_item.value_origin,
                source_name=SOURCE_NAME,
                raw_value_text=salt_item.raw_value_text,
                raw_unit=salt_item.raw_unit,
                notes="salt_sodium_mismatch",
            )
            items["sodium"] = NormalizedNutritionItem(
                nutrient_key="sodium",
                basis=basis,
                value_numeric=sodium_item.value_numeric,
                unit=sodium_item.unit,
                data_state="conflicting",
                value_origin=sodium_item.value_origin,
                source_name=SOURCE_NAME,
                raw_value_text=sodium_item.raw_value_text,
                raw_unit=sodium_item.raw_unit,
                notes="salt_sodium_mismatch",
            )
        return

    if (
        salt_item.data_state == "known"
        and salt_item.value_numeric is not None
        and sodium_item.data_state == "unknown"
    ):
        derived_sodium = _canonicalize_zero(
            (salt_item.value_numeric / _SALT_PER_SODIUM).quantize(
                _NUMERIC_QUANTIZER, rounding=ROUND_HALF_UP
            )
        )
        items["sodium"] = NormalizedNutritionItem(
            nutrient_key="sodium",
            basis=basis,
            value_numeric=derived_sodium,
            unit=_CORE_NUTRIENT_DEFAULT_UNITS["sodium"],
            data_state="known",
            value_origin="derived",
            source_name=SOURCE_NAME,
            notes="derived_from_salt",
        )
        return

    if (
        sodium_item.data_state == "known"
        and sodium_item.value_numeric is not None
        and salt_item.data_state == "unknown"
    ):
        raw_salt = sodium_item.value_numeric * _SALT_PER_SODIUM
        if raw_salt >= _NUMERIC_12_4_LIMIT:
            _add_unique(warnings, f"derived_salt_overflow:{basis}")
            return
        derived_salt = _canonicalize_zero(
            raw_salt.quantize(_NUMERIC_QUANTIZER, rounding=ROUND_HALF_UP)
        )
        if derived_salt >= _NUMERIC_12_4_LIMIT:
            _add_unique(warnings, f"derived_salt_overflow:{basis}")
            return
        if basis == "100g" and derived_salt > _MASS_100G_LIMIT:
            _add_unique(warnings, "derived_salt_exceeds_100g")
            return
        items["salt"] = NormalizedNutritionItem(
            nutrient_key="salt",
            basis=basis,
            value_numeric=derived_salt,
            unit=_CORE_NUTRIENT_DEFAULT_UNITS["salt"],
            data_state="known",
            value_origin="derived",
            source_name=SOURCE_NAME,
            notes="derived_from_sodium",
        )


def _reconcile_v36_macro_pair(
    items: dict[str, NormalizedNutritionItem],
    *,
    part_key: str,
    whole_key: str,
    note: str,
) -> None:
    part_item = items[part_key]
    whole_item = items[whole_key]
    if (
        part_item.value_numeric is not None
        and whole_item.value_numeric is not None
        and part_item.value_numeric > whole_item.value_numeric + _MACRO_TOLERANCE_G
    ):
        items[part_key] = NormalizedNutritionItem(
            nutrient_key=part_item.nutrient_key,
            basis=part_item.basis,
            value_numeric=part_item.value_numeric,
            unit=part_item.unit,
            data_state="conflicting",
            value_origin=part_item.value_origin,
            source_name=SOURCE_NAME,
            raw_value_text=part_item.raw_value_text,
            raw_unit=part_item.raw_unit,
            notes=note,
        )
        items[whole_key] = NormalizedNutritionItem(
            nutrient_key=whole_item.nutrient_key,
            basis=whole_item.basis,
            value_numeric=whole_item.value_numeric,
            unit=whole_item.unit,
            data_state="conflicting",
            value_origin=whole_item.value_origin,
            source_name=SOURCE_NAME,
            raw_value_text=whole_item.raw_value_text,
            raw_unit=whole_item.raw_unit,
            notes=note,
        )


def _freeze_observation(draft: _ObservationDraft) -> NormalizedObservationItem:
    return NormalizedObservationItem(
        set_kind=draft.set_kind,
        set_ordinal=draft.set_ordinal,
        observation_ordinal=draft.observation_ordinal,
        preparation=draft.preparation,
        source_class=draft.source_class,
        basis=draft.basis,
        raw_nutrient_key=draft.raw_nutrient_key,
        raw_basis=draft.raw_basis,
        raw_basis_truncated=draft.raw_basis_truncated,
        raw_basis_value_type=draft.raw_basis_value_type,
        raw_value_text=draft.raw_value_text,
        raw_value_numeric=draft.raw_value_numeric,
        raw_unit=draft.raw_unit,
        raw_modifier=draft.raw_modifier,
        modifier=draft.modifier,
        value_computed_numeric=draft.value_computed_numeric,
        canonical_nutrient_key=draft.canonical_nutrient_key,
        canonical_value_numeric=draft.canonical_value_numeric,
        canonical_unit=draft.canonical_unit,
        eligibility_status=draft.eligibility_status,
        notes=draft.notes,
    )


def normalize_v36_nutrition(
    nutrition: dict[str, Any] | None,
    *,
    states_tags: list[str] | tuple[str, ...] | None = None,
) -> NutritionProcessingResult:
    """Normalize OFF v3.6 nutrition block into projected items, observations, and obs-v2 hash."""
    warnings: list[str] = []
    errors: list[str] = []

    for tag in states_tags or ():
        if isinstance(tag, str) and tag.strip() and "nutrition" in tag.lower():
            _add_unique(warnings, f"off_state:{tag.strip()}")

    drafts: list[_ObservationDraft] = []
    if nutrition is None:
        observations: tuple[NormalizedObservationItem, ...] = ()
        return NutritionProcessingResult(
            items=(),
            warnings=tuple(warnings),
            errors=tuple(errors),
            observations=observations,
            observation_hash_version=OBSERVATION_HASH_VERSION_V2,
            observation_set_hash=compute_observation_set_hash(observations),
        )

    # Extract aggregated_set observations (dict sorted by UTF-8 raw_nutrient_key)
    agg = nutrition.get("aggregated_set")
    agg_prep: ObservationPreparation = "unknown"
    if agg is not None and isinstance(agg, dict):
        agg_prep = _extract_preparation(agg)
        if agg_prep != "as_sold":
            _add_unique(warnings, f"v36_aggregated_set_unsupported_preparation:{agg_prep}")
        agg_default_source = agg.get("source") if isinstance(agg.get("source"), str) else None
        nutrients = agg.get("nutrients")
        if isinstance(nutrients, dict):
            for obs_idx, raw_key in enumerate(sorted(nutrients)):
                drafts.append(
                    _build_observation_draft(
                        set_kind="aggregated_set",
                        set_ordinal=0,
                        observation_ordinal=obs_idx,
                        preparation=agg_prep,
                        set_default_source=agg_default_source,
                        raw_nutrient_key=raw_key,
                        entry=nutrients[raw_key],
                        warnings=warnings,
                    )
                )
    else:
        _add_unique(warnings, "v36_aggregated_set_absent")

    # Extract input_sets audit observations (always unsupported_context)
    input_sets = nutrition.get("input_sets")
    if isinstance(input_sets, list):
        for set_idx, iset in enumerate(input_sets):
            if not isinstance(iset, dict):
                continue
            iset_prep = _extract_preparation(iset)
            iset_default_source = (
                iset.get("source") if isinstance(iset.get("source"), str) else None
            )
            iset_nutrients = iset.get("nutrients")
            if isinstance(iset_nutrients, dict):
                for obs_idx, raw_key in enumerate(sorted(iset_nutrients)):
                    drafts.append(
                        _build_observation_draft(
                            set_kind="input_set",
                            set_ordinal=set_idx,
                            observation_ordinal=obs_idx,
                            preparation=iset_prep,
                            set_default_source=iset_default_source,
                            raw_nutrient_key=raw_key,
                            entry=iset_nutrients[raw_key],
                            warnings=warnings,
                        )
                    )

    # Step 2 & 3: Deterministic grouping, candidate sorting, and final eligibility_status assignment
    agg_groups: dict[tuple[str, NutritionBasis], list[_ObservationDraft]] = {}
    for draft in drafts:
        if (
            draft.set_kind == "aggregated_set"
            and draft.set_ordinal == 0
            and draft.preparation == "as_sold"
            and draft.basis in _ALLOWED_BASES
            and draft.canonical_nutrient_key is not None
            and draft.eligibility_status in ("eligible_candidate", "invalid")
            and draft.source_class in _ELIGIBLE_SOURCE_CLASSES
            and draft.modifier is None
        ):
            agg_groups.setdefault(
                (draft.canonical_nutrient_key, draft.basis),  # type: ignore[arg-type]
                [],
            ).append(draft)

    selected_per_basis: dict[NutritionBasis, dict[str, NormalizedNutritionItem]] = {}

    bases_with_agg_per100 = {
        d.basis
        for d in drafts
        if d.set_kind == "aggregated_set"
        and d.basis in ("100g", "100ml")
        and d.preparation == "as_sold"
    }
    if "100g" in bases_with_agg_per100 and "100ml" in bases_with_agg_per100:
        _add_unique(warnings, "mixed_per100_bases_in_aggregated_set")

    for (canonical_key, basis), group_drafts in sorted(agg_groups.items()):
        candidates = [d for d in group_drafts if d.eligibility_status == "eligible_candidate"]
        invalids = [d for d in group_drafts if d.eligibility_status == "invalid"]

        if not candidates:
            # Invalid eligible-source observation(s) without valid candidates
            invalid_sorted = sorted(invalids, key=_content_comparator_key)
            first_inv = invalid_sorted[0]
            projected_item = NormalizedNutritionItem(
                nutrient_key=canonical_key,
                basis=basis,
                value_numeric=None,
                unit=None,
                data_state="invalid",
                value_origin=_value_origin_for_source(first_inv.source_class),  # type: ignore[arg-type]
                source_name=SOURCE_NAME,
                raw_value_text=first_inv.raw_value_text,
                raw_unit=first_inv.raw_unit,
                notes=first_inv.notes or "invalid_observation",
            )
            selected_per_basis.setdefault(basis, {})[canonical_key] = projected_item
            continue

        ranked = sorted(candidates, key=_content_comparator_key)
        winner = ranked[0]
        distinct_values = {c.canonical_value_numeric for c in ranked}
        has_conflict = len(distinct_values) > 1 or bool(invalids)

        if has_conflict:
            winner.eligibility_status = "selected_conflicting"
            conflict_note = (
                "alias_invalid_and_valid_collision"
                if invalids
                else "same_target_alias_or_source_conflict"
            )
            data_state = "conflicting"
            proj_note: str | None = conflict_note
            _add_unique(warnings, f"v36_nutrient_conflict:{basis}:{canonical_key}")
        else:
            winner.eligibility_status = "selected_known"
            data_state = "known"
            proj_note = "duplicate_canonical_key_consistent" if len(ranked) > 1 else None

        for loser in ranked[1:]:
            loser.eligibility_status = "superseded_duplicate"

        projected_item = NormalizedNutritionItem(
            nutrient_key=canonical_key,
            basis=basis,
            value_numeric=winner.canonical_value_numeric,
            unit=winner.canonical_unit,
            data_state=data_state,  # type: ignore[arg-type]
            value_origin=_value_origin_for_source(winner.source_class),  # type: ignore[arg-type]
            source_name=SOURCE_NAME,
            raw_value_text=winner.raw_value_text,
            raw_unit=winner.raw_unit,
            notes=proj_note,
        )
        selected_per_basis.setdefault(basis, {})[canonical_key] = projected_item

    # Step 4 & Step 5: Freeze final observations and compute initial in-memory hash
    observations = tuple(
        _freeze_observation(d)
        for d in sorted(drafts, key=lambda x: (x.set_kind, x.set_ordinal, x.observation_ordinal))
    )
    assert all(obs.eligibility_status != "eligible_candidate" for obs in observations)
    obs_hash = compute_observation_set_hash(observations)

    # Project CORE_10 + optional selected nutrients and reconcile per identical basis
    all_items: list[NormalizedNutritionItem] = []
    if agg is not None and agg_prep == "as_sold":
        # Determine which bases had any as_sold aggregated_set observation with supported basis
        active_bases = {
            d.basis
            for d in drafts
            if d.set_kind == "aggregated_set"
            and d.preparation == "as_sold"
            and d.basis in _ALLOWED_BASES
        }
        for basis in _BASIS_ORDER:
            if basis not in active_bases and basis not in selected_per_basis:
                continue
            basis_selected = selected_per_basis.get(basis, {})
            core_map: dict[str, NormalizedNutritionItem] = {}
            optional_map: dict[str, NormalizedNutritionItem] = {}
            for key in CORE_NUTRIENT_KEYS:
                core_map[key] = basis_selected.get(
                    key,
                    NormalizedNutritionItem(
                        nutrient_key=key,
                        basis=basis,
                        value_numeric=None,
                        unit=None,
                        data_state="unknown",
                        value_origin="none",
                        source_name=SOURCE_NAME,
                    ),
                )
            for key, item in basis_selected.items():
                if key not in core_map:
                    optional_map[key] = item

            _reconcile_v36_energy_for_basis(core_map, basis, warnings)
            _reconcile_v36_salt_sodium_for_basis(core_map, basis, warnings)
            _reconcile_v36_macro_pair(
                core_map,
                part_key="sugars",
                whole_key="carbohydrates",
                note="sugars_exceeds_carbohydrates",
            )
            _reconcile_v36_macro_pair(
                core_map,
                part_key="saturated_fat",
                whole_key="fat",
                note="saturated_fat_exceeds_fat",
            )

            for key in CORE_NUTRIENT_KEYS:
                all_items.append(core_map[key])
            for opt_key in sorted(optional_map):
                all_items.append(optional_map[opt_key])

    return NutritionProcessingResult(
        items=tuple(all_items),
        warnings=tuple(warnings),
        errors=tuple(errors),
        observations=observations,
        observation_hash_version=OBSERVATION_HASH_VERSION_V2,
        observation_set_hash=obs_hash,
    )
