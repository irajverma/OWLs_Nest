"""Pure, deterministic Stage 1 nutrition processor enforcing D-M1-02 and D-M1-06."""

from __future__ import annotations

from decimal import ROUND_HALF_UP, Decimal, InvalidOperation
from typing import Any

from app.integrations.open_food_facts.schemas import OFFFetchedProduct, OFFProductRaw
from app.services.normalization_types import (
    NormalizedNutritionItem,
    NutritionBasis,
    NutritionProcessingResult,
)

SOURCE_NAME = "open_food_facts"

CORE_NUTRIENT_KEYS: tuple[str, ...] = (
    "energy_kcal",
    "energy_kj",
    "fat",
    "saturated_fat",
    "carbohydrates",
    "sugars",
    "fiber",
    "proteins",
    "salt",
    "sodium",
)

_CORE_NUTRIENT_DEFAULT_UNITS: dict[str, str] = {
    "energy_kcal": "kcal",
    "energy_kj": "kJ",
    "fat": "g",
    "saturated_fat": "g",
    "carbohydrates": "g",
    "sugars": "g",
    "fiber": "g",
    "proteins": "g",
    "salt": "g",
    "sodium": "g",
}

_OFF_KEY_TO_CANONICAL: dict[str, str] = {
    "energy-kcal": "energy_kcal",
    "energy-kj": "energy_kj",
    "fat": "fat",
    "saturated-fat": "saturated_fat",
    "carbohydrates": "carbohydrates",
    "sugars": "sugars",
    "fiber": "fiber",
    "proteins": "proteins",
    "salt": "salt",
    "sodium": "sodium",
}

_SUPPORTED_MASS_MICRONUTRIENTS: frozenset[str] = frozenset(
    {
        "added_sugars",
        "alpha_linolenic_acid",
        "arachidonic_acid",
        "beta_carotene",
        "bicarbonate",
        "biotin",
        "butyric_acid",
        "caffeine",
        "calcium",
        "capric_acid",
        "caproic_acid",
        "caprylic_acid",
        "carnitine",
        "chloride",
        "cholesterol",
        "choline",
        "chromium",
        "collagen",
        "copper",
        "creatine",
        "docosahexaenoic_acid",
        "eicosapentaenoic_acid",
        "erythritol",
        "fluoride",
        "folate",
        "folic_acid",
        "fructose",
        "glucose",
        "insoluble_fiber",
        "iodine",
        "iron",
        "lactose",
        "lauric_acid",
        "linoleic_acid",
        "magnesium",
        "maltodextrins",
        "maltose",
        "manganese",
        "molybdenum",
        "monounsaturated_fat",
        "myristic_acid",
        "nitrate",
        "nucleotides",
        "oleic_acid",
        "omega_3_fat",
        "omega_6_fat",
        "omega_9_fat",
        "palmitic_acid",
        "pantothenic_acid",
        "phosphorus",
        "phytosterols",
        "polyols",
        "polyunsaturated_fat",
        "potassium",
        "selenium",
        "silica",
        "soluble_fiber",
        "starch",
        "stearic_acid",
        "sucrose",
        "sulphate",
        "taurine",
        "trans_fat",
        "vitamin_a",
        "vitamin_b1",
        "vitamin_b12",
        "vitamin_b2",
        "vitamin_b6",
        "vitamin_b9",
        "vitamin_c",
        "vitamin_d",
        "vitamin_e",
        "vitamin_k",
        "vitamin_pp",
        "zinc",
    }
)

_NON_MASS_OFF_NUTRIENTS: frozenset[str] = frozenset(
    {
        "alcohol",
        "cocoa",
        "collagen_meat_protein_ratio",
        "fruits_vegetables_legumes_estimate",
        "fruits_vegetables_nuts_estimate",
        "glycemic_index",
        "ph",
    }
)

_SKIPPED_OFF_PREFIXES: tuple[str, ...] = (
    "nutrition-score-",
    "nova-group",
    "carbon-footprint-",
    "fruits-vegetables-",
    "energy-from-fat",
)

# Legacy OFF v3 `nutriments` carries `<stem>_unit` as label display metadata paired
# with unread `<stem>_value`, whereas `<stem>_100g` and `<stem>_serving` are already
# supplied in canonical mass (`g`) or energy (`kcal`/`kJ`) units.
# Support both U+00B5 (MICRO SIGN) and U+03BC (GREEK SMALL LETTER MU).
_MASS_DISPLAY_UNITS = frozenset({"g", "mg", "mcg", "\u00b5g", "\u03bcg", "ug"})
_SUBGRAM_MASS_TO_G: dict[str, Decimal] = {
    "mg": Decimal("0.001"),
    "mcg": Decimal("0.000001"),
    "\u00b5g": Decimal("0.000001"),
    "\u03bcg": Decimal("0.000001"),
    "ug": Decimal("0.000001"),
}
_SUBGRAM_MATCH_TOLERANCE = Decimal("0.05")
_SUBGRAM_MATCH_FLOOR_G = Decimal("1e-7")
_ENERGY_KCAL_UNITS = frozenset({"kcal"})
_ENERGY_KJ_UNITS = frozenset({"kj"})

_BASIS_ORDER: tuple[NutritionBasis, ...] = ("100g", "100ml", "serving")

_NUMERIC_QUANTIZER = Decimal("0.0001")
_ZERO_QUANTIZED = Decimal("0.0000")
_NUMERIC_12_4_LIMIT = Decimal("100000000")
_MAX_INTEGER_DIGITS = 8
_MAX_FRACTIONAL_DIGITS = 24
_MASS_100G_LIMIT = Decimal("100")
_ENERGY_KCAL_100G_WARNING_LIMIT = Decimal("1000")
_ENERGY_KJ_100G_WARNING_LIMIT = Decimal("4184")

_KJ_PER_KCAL = Decimal("4.184")
_ENERGY_TOLERANCE_FLOOR_KJ = Decimal("41.84")
_SALT_PER_SODIUM = Decimal("2.5")
_SALT_TOLERANCE_FLOOR_G = Decimal("0.05")
_RELATIVE_TOLERANCE = Decimal("0.15")
_MACRO_TOLERANCE_G = Decimal("0.5")

_MAX_NUTRIENT_KEY_LEN = 64
_MAX_WARNING_RAW_LEN = 64


def _add_unique(items: list[str], value: str) -> None:
    if value not in items:
        items.append(value)


def _canonicalize_zero(value: Decimal) -> Decimal:
    return _ZERO_QUANTIZED if value == Decimal("0") else value


def _normalize_nutrition_decimal(parsed: Decimal) -> tuple[Decimal | None, str | None]:
    """Validate magnitude (<10^8) and precision (<=24 sig frac digits) via as_tuple()."""
    tup = parsed.as_tuple()
    exp = tup.exponent
    if not isinstance(exp, int):
        return None, "non_numeric_value"

    if all(d == 0 for d in tup.digits):
        return _ZERO_QUANTIZED, None

    if tup.sign != 0:
        return None, "negative_value"

    digits = tup.digits
    n = len(digits)
    tz = 0
    while tz < n and digits[n - 1 - tz] == 0:
        tz += 1
    trimmed = digits[: n - tz]
    eff_exp = exp + tz

    if len(trimmed) + eff_exp - 1 >= _MAX_INTEGER_DIGITS:
        return None, "numeric_overflow"

    coeff_str = "".join(str(d) for d in trimmed)
    if eff_exp >= 0:
        int_part = coeff_str + ("0" * eff_exp)
        if len(int_part) > _MAX_INTEGER_DIGITS:
            return None, "numeric_overflow"
        return Decimal(f"{int_part}.0000"), None

    sig_frac = -eff_exp
    if sig_frac > _MAX_FRACTIONAL_DIGITS:
        return None, "excessive_decimal_precision"

    if len(coeff_str) <= sig_frac:
        int_part = "0"
        frac_part = coeff_str.rjust(sig_frac, "0")
    else:
        split = len(coeff_str) - sig_frac
        int_part = coeff_str[:split]
        frac_part = coeff_str[split:]

    if int_part != "0" and len(int_part) > _MAX_INTEGER_DIGITS:
        return None, "numeric_overflow"

    if len(frac_part) < 4:
        frac_part = frac_part.ljust(4, "0")
    return Decimal(f"{int_part}.{frac_part}"), None


def _format_raw_preview(raw_val: Any) -> str:
    cleaned = " ".join(str(raw_val).split())
    if len(cleaned) > _MAX_WARNING_RAW_LEN:
        return f"{cleaned[: _MAX_WARNING_RAW_LEN - 3]}..."
    return cleaned


def _is_prepared_stem(off_stem: str) -> bool:
    lowered = off_stem.lower()
    return (
        lowered.endswith("_prepared")
        or lowered.endswith("-prepared")
        or "_prepared_" in lowered
        or "-prepared-" in lowered
    )


def _canonicalize_nutrient_key(off_stem: str) -> str | None:
    if off_stem in _OFF_KEY_TO_CANONICAL:
        return _OFF_KEY_TO_CANONICAL[off_stem]
    lowered = off_stem.lower()
    for prefix in _SKIPPED_OFF_PREFIXES:
        if lowered.startswith(prefix):
            return None
    if lowered == "energy":
        return None
    normalized = lowered.replace("-", "_").strip()
    if not normalized or len(normalized) > _MAX_NUTRIENT_KEY_LEN:
        return None
    return normalized


def _extract_raw_unit(nutriments: dict[str, Any], off_stem: str) -> str | None:
    raw = nutriments.get(f"{off_stem}_unit")
    if raw is None:
        return None
    text = str(raw).strip()
    return text or None


def _expected_unit_and_is_supported(canonical_key: str, raw_unit: str | None) -> tuple[str, bool]:
    if canonical_key == "energy_kcal":
        if raw_unit is None:
            return "kcal", True
        return "kcal", raw_unit.lower() in _ENERGY_KCAL_UNITS
    if canonical_key == "energy_kj":
        if raw_unit is None:
            return "kJ", True
        return "kJ", raw_unit.lower() in _ENERGY_KJ_UNITS

    if raw_unit is None:
        return "g", True
    return "g", raw_unit.lower() in _MASS_DISPLAY_UNITS


def _parse_decimal(raw_val: Any) -> Decimal | None:
    if raw_val is None or isinstance(raw_val, bool):
        return None
    if isinstance(raw_val, Decimal):
        return raw_val if raw_val.is_finite() else None
    if isinstance(raw_val, (int, float)):
        try:
            dec = Decimal(str(raw_val))
        except InvalidOperation:
            return None
        return dec if dec.is_finite() else None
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


def _is_empty_raw_value(raw_val: Any) -> bool:
    if raw_val is None:
        return True
    return isinstance(raw_val, str) and not raw_val.strip()


def _make_unknown_item(nutrient_key: str, basis: NutritionBasis) -> NormalizedNutritionItem:
    return NormalizedNutritionItem(
        nutrient_key=nutrient_key,
        basis=basis,
        value_numeric=None,
        unit=None,
        data_state="unknown",
        value_origin="none",
        source_name=SOURCE_NAME,
    )


def _make_invalid_item(
    *,
    nutrient_key: str,
    basis: NutritionBasis,
    raw_value: Any,
    raw_unit: str | None,
    notes: str,
) -> NormalizedNutritionItem:
    return NormalizedNutritionItem(
        nutrient_key=nutrient_key,
        basis=basis,
        value_numeric=None,
        unit=None,
        data_state="invalid",
        value_origin="inferred",
        source_name=SOURCE_NAME,
        raw_value_text=str(raw_value),
        raw_unit=raw_unit,
        notes=notes,
    )


def _resolve_raw_value_text(
    *,
    nutriments: dict[str, Any] | None,
    stem: str | None,
    basis: NutritionBasis,
    label_basis: NutritionBasis | None,
    raw_value: Any,
    parsed_suffix: Decimal | None,
    canonical_unit: str,
    raw_unit: str | None,
    is_valid_canonical: bool,
) -> str:
    """Resolve raw_value_text without conflating canonical _100g/_serving grams with sub-gram _unit."""
    raw_val_text = str(raw_value)
    if raw_unit is None:
        return raw_val_text

    unit_lower = raw_unit.lower()
    subgram_factor = _SUBGRAM_MASS_TO_G.get(unit_lower)
    if subgram_factor is None:
        return raw_val_text

    label_val: Any = None
    parsed_label: Decimal | None = None
    if (
        nutriments is not None
        and stem is not None
        and label_basis is not None
        and basis == label_basis
    ):
        candidate_label = nutriments.get(f"{stem}_value")
        if not _is_empty_raw_value(candidate_label):
            label_val = candidate_label
            parsed_label = _parse_decimal(candidate_label)

    if (
        is_valid_canonical
        and parsed_suffix is not None
        and parsed_label is not None
        and parsed_label >= Decimal("0")
    ):
        converted_g = parsed_label * subgram_factor
        tolerance_g = max(abs(parsed_suffix) * _SUBGRAM_MATCH_TOLERANCE, _SUBGRAM_MATCH_FLOOR_G)
        if abs(converted_g - parsed_suffix) <= tolerance_g:
            return str(label_val)

    if label_val is not None:
        return f"{raw_val_text} {canonical_unit} (_value: {str(label_val)} {raw_unit})"
    return f"{raw_val_text} {canonical_unit}"


def _parse_source_nutrient(
    *,
    canonical_key: str,
    basis: NutritionBasis,
    raw_value: Any,
    raw_unit: str | None,
    warnings: list[str],
    nutriments: dict[str, Any] | None = None,
    stem: str | None = None,
    label_basis: NutritionBasis | None = None,
) -> NormalizedNutritionItem:
    canonical_unit, unit_supported = _expected_unit_and_is_supported(canonical_key, raw_unit)
    if not unit_supported:
        _add_unique(warnings, f"unsupported_nutrient_unit:{basis}:{canonical_key}:{raw_unit}")
        return _make_invalid_item(
            nutrient_key=canonical_key,
            basis=basis,
            raw_value=raw_value,
            raw_unit=raw_unit,
            notes="unsupported_unit",
        )

    parsed = _parse_decimal(raw_value)
    if parsed is None:
        return _make_invalid_item(
            nutrient_key=canonical_key,
            basis=basis,
            raw_value=raw_value,
            raw_unit=raw_unit,
            notes="non_numeric_value",
        )

    def _raw_text(*, parsed_suffix: Decimal | None, is_valid_canonical: bool) -> str:
        return _resolve_raw_value_text(
            nutriments=nutriments,
            stem=stem,
            basis=basis,
            label_basis=label_basis,
            raw_value=raw_value,
            parsed_suffix=parsed_suffix,
            canonical_unit=canonical_unit,
            raw_unit=raw_unit,
            is_valid_canonical=is_valid_canonical,
        )

    quantized, err_note = _normalize_nutrition_decimal(parsed)
    if quantized is None:
        return _make_invalid_item(
            nutrient_key=canonical_key,
            basis=basis,
            raw_value=_raw_text(parsed_suffix=None, is_valid_canonical=False),
            raw_unit=raw_unit,
            notes=err_note or "numeric_overflow",
        )

    # Apply the 100g mass-nutrient physical bound strictly to the 100g basis.
    if (
        basis == "100g"
        and canonical_key not in ("energy_kcal", "energy_kj")
        and quantized > _MASS_100G_LIMIT
    ):
        return _make_invalid_item(
            nutrient_key=canonical_key,
            basis=basis,
            raw_value=_raw_text(parsed_suffix=quantized, is_valid_canonical=False),
            raw_unit=raw_unit,
            notes="exceeds_100g_physical_limit",
        )

    # Per-100g energy > 1,000 kcal / 4,184 kJ is preserved with a quality warning.
    if basis == "100g":
        if canonical_key == "energy_kcal" and quantized > _ENERGY_KCAL_100G_WARNING_LIMIT:
            _add_unique(warnings, "suspicious_energy_per_100g:energy_kcal")
        elif canonical_key == "energy_kj" and quantized > _ENERGY_KJ_100G_WARNING_LIMIT:
            _add_unique(warnings, "suspicious_energy_per_100g:energy_kj")

    return NormalizedNutritionItem(
        nutrient_key=canonical_key,
        basis=basis,
        value_numeric=quantized,
        unit=canonical_unit,
        data_state="known",
        value_origin="inferred",
        source_name=SOURCE_NAME,
        raw_value_text=_raw_text(parsed_suffix=quantized, is_valid_canonical=True),
        raw_unit=raw_unit,
    )


def _with_conflict(item: NormalizedNutritionItem, note: str) -> NormalizedNutritionItem:
    merged_note = note if not item.notes else f"{item.notes};{note}"
    return NormalizedNutritionItem(
        nutrient_key=item.nutrient_key,
        basis=item.basis,
        value_numeric=item.value_numeric,
        unit=item.unit,
        data_state="conflicting",
        value_origin=item.value_origin,
        source_name=item.source_name,
        raw_value_text=item.raw_value_text,
        raw_unit=item.raw_unit,
        notes=merged_note,
    )


def _merge_colliding_items(
    *,
    first_stem: str,
    first_item: NormalizedNutritionItem,
    second_stem: str,
    second_item: NormalizedNutritionItem,
) -> NormalizedNutritionItem:
    combined_raw_text = (
        f"{first_stem}={first_item.raw_value_text}; {second_stem}={second_item.raw_value_text}"
    )
    combined_raw_unit = (
        first_item.raw_unit
        if first_item.raw_unit == second_item.raw_unit
        else f"{first_stem}={first_item.raw_unit}; {second_stem}={second_item.raw_unit}"
    )

    if (
        first_item.data_state == "known"
        and second_item.data_state == "known"
        and first_item.value_numeric == second_item.value_numeric
        and first_item.unit == second_item.unit
    ):
        return NormalizedNutritionItem(
            nutrient_key=first_item.nutrient_key,
            basis=first_item.basis,
            value_numeric=first_item.value_numeric,
            unit=first_item.unit,
            data_state="known",
            value_origin="inferred",
            source_name=SOURCE_NAME,
            raw_value_text=combined_raw_text,
            raw_unit=combined_raw_unit,
            notes="duplicate_canonical_key_consistent",
        )

    known_candidate = (
        first_item
        if first_item.value_numeric is not None
        else (second_item if second_item.value_numeric is not None else None)
    )
    if known_candidate is not None:
        return NormalizedNutritionItem(
            nutrient_key=known_candidate.nutrient_key,
            basis=known_candidate.basis,
            value_numeric=known_candidate.value_numeric,
            unit=known_candidate.unit,
            data_state="conflicting",
            value_origin="inferred",
            source_name=SOURCE_NAME,
            raw_value_text=combined_raw_text,
            raw_unit=combined_raw_unit,
            notes="duplicate_canonical_key_collision",
        )

    return NormalizedNutritionItem(
        nutrient_key=first_item.nutrient_key,
        basis=first_item.basis,
        value_numeric=None,
        unit=None,
        data_state="invalid",
        value_origin="inferred",
        source_name=SOURCE_NAME,
        raw_value_text=combined_raw_text,
        raw_unit=combined_raw_unit,
        notes="duplicate_canonical_key_collision",
    )


def _is_energy_pair_consistent(kcal_val: Decimal, kj_val: Decimal) -> bool:
    kcal_as_kj = kcal_val * _KJ_PER_KCAL
    diff_kj = abs(kj_val - kcal_as_kj)
    tolerance_kj = max(
        _ENERGY_TOLERANCE_FLOOR_KJ,
        max(kj_val, kcal_as_kj) * _RELATIVE_TOLERANCE,
    )
    return diff_kj <= tolerance_kj


def _reconcile_energy(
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
            items["energy_kcal"] = _with_conflict(kcal_item, "energy_kcal_kj_mismatch")
            items["energy_kj"] = _with_conflict(kj_item, "energy_kcal_kj_mismatch")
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


def _reconcile_salt_sodium(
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
        tolerance_g = max(
            _SALT_TOLERANCE_FLOOR_G,
            max(salt_item.value_numeric, sodium_as_salt) * _RELATIVE_TOLERANCE,
        )
        if diff_g > tolerance_g:
            items["salt"] = _with_conflict(salt_item, "salt_sodium_mismatch")
            items["sodium"] = _with_conflict(sodium_item, "salt_sodium_mismatch")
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


def _reconcile_macro_pair(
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
        items[part_key] = _with_conflict(part_item, note)
        items[whole_key] = _with_conflict(whole_item, note)


def _collect_suffix_entries(
    nutriments: dict[str, Any],
    suffix: str,
) -> dict[str, tuple[Any, str | None]]:
    entries: dict[str, tuple[Any, str | None]] = {}
    for key in sorted(nutriments):
        if not key.endswith(suffix):
            continue
        stem = key[: -len(suffix)]
        if not stem:
            continue
        val = nutriments[key]
        if _is_empty_raw_value(val):
            continue
        entries[stem] = (val, _extract_raw_unit(nutriments, stem))
    return entries


def _is_unsuffixed_energy_consistent(
    *,
    unit_lower: str,
    raw_val: Any,
    items: dict[str, NormalizedNutritionItem],
) -> bool:
    parsed = _parse_decimal(raw_val)
    if parsed is None:
        return False
    quantized, _ = _normalize_nutrition_decimal(parsed)
    if quantized is None:
        return False

    kcal_item = items["energy_kcal"]
    kj_item = items["energy_kj"]

    if unit_lower == "kcal":
        if kcal_item.data_state == "known" and kcal_item.value_numeric is not None:
            diff_kj = abs(quantized - kcal_item.value_numeric) * _KJ_PER_KCAL
            tol_kj = max(
                _ENERGY_TOLERANCE_FLOOR_KJ,
                max(quantized, kcal_item.value_numeric) * _KJ_PER_KCAL * _RELATIVE_TOLERANCE,
            )
            if diff_kj <= tol_kj:
                return True
        # Real-world OFF often populates energy_100g in kJ even when energy_unit is "kcal".
        if kj_item.data_state == "known" and kj_item.value_numeric is not None:
            diff_kj = abs(quantized - kj_item.value_numeric)
            tol_kj = max(
                _ENERGY_TOLERANCE_FLOOR_KJ,
                max(quantized, kj_item.value_numeric) * _RELATIVE_TOLERANCE,
            )
            if diff_kj <= tol_kj:
                return True
        return False

    if kj_item.data_state == "known" and kj_item.value_numeric is not None:
        diff_kj = abs(quantized - kj_item.value_numeric)
        tol_kj = max(
            _ENERGY_TOLERANCE_FLOOR_KJ,
            max(quantized, kj_item.value_numeric) * _RELATIVE_TOLERANCE,
        )
        return diff_kj <= tol_kj
    return False


def _apply_unsuffixed_energy(
    *,
    basis: NutritionBasis,
    raw_entries: dict[str, tuple[Any, str | None]],
    items: dict[str, NormalizedNutritionItem],
    warnings: list[str],
) -> None:
    energy_entry = raw_entries.get("energy")
    if energy_entry is None:
        return
    raw_val, raw_unit = energy_entry
    unit_lower = raw_unit.lower() if raw_unit else ""

    if unit_lower == "kcal":
        target_key = "energy_kcal"
    elif unit_lower == "kj":
        target_key = "energy_kj"
    else:
        _add_unique(warnings, f"ambiguous_unsuffixed_energy:{basis}")
        return

    if items[target_key].data_state == "unknown":
        items[target_key] = _parse_source_nutrient(
            canonical_key=target_key,
            basis=basis,
            raw_value=raw_val,
            raw_unit=raw_unit,
            warnings=warnings,
        )
        return

    if not _is_unsuffixed_energy_consistent(
        unit_lower=unit_lower,
        raw_val=raw_val,
        items=items,
    ):
        _add_unique(warnings, f"unsuffixed_energy_superseded:{basis}")


def _is_optional_nutrient_supported(
    *,
    stem: str,
    canonical_key: str,
    basis: NutritionBasis,
    raw_val: Any,
    raw_unit: str | None,
    warnings: list[str],
) -> bool:
    if _is_prepared_stem(stem):
        _add_unique(
            warnings,
            f"unsupported_prepared_nutrient:{basis}:{canonical_key}:"
            f"raw={_format_raw_preview(raw_val)}:unit={raw_unit or 'none'}",
        )
        return False

    if canonical_key in _NON_MASS_OFF_NUTRIENTS:
        _add_unique(
            warnings,
            f"unsupported_non_mass_nutrient:{basis}:{canonical_key}:"
            f"raw={_format_raw_preview(raw_val)}:unit={raw_unit or 'none'}",
        )
        return False

    if canonical_key in _CORE_NUTRIENT_DEFAULT_UNITS:
        return True

    if canonical_key in _SUPPORTED_MASS_MICRONUTRIENTS:
        return True

    # Unknown optional nutrients require an explicit mass unit; never assume "g" when unitless.
    if raw_unit is not None and raw_unit.lower() in _MASS_DISPLAY_UNITS:
        return True

    _add_unique(
        warnings,
        f"ambiguous_or_unsupported_nutrient:{basis}:{canonical_key}:"
        f"raw={_format_raw_preview(raw_val)}:unit={raw_unit or 'none'}",
    )
    return False


def _build_basis_items(
    *,
    basis: NutritionBasis,
    raw_entries: dict[str, tuple[Any, str | None]],
    warnings: list[str],
    nutriments: dict[str, Any] | None = None,
    label_basis: NutritionBasis | None = None,
) -> list[NormalizedNutritionItem]:
    items: dict[str, NormalizedNutritionItem] = {
        key: _make_unknown_item(key, basis) for key in CORE_NUTRIENT_KEYS
    }
    optional_items: dict[str, NormalizedNutritionItem] = {}
    seen_sources: dict[str, tuple[str, NormalizedNutritionItem]] = {}

    for stem in sorted(raw_entries):
        raw_val, raw_unit = raw_entries[stem]
        canonical_key = _canonicalize_nutrient_key(stem)
        if canonical_key is None:
            continue
        if not _is_optional_nutrient_supported(
            stem=stem,
            canonical_key=canonical_key,
            basis=basis,
            raw_val=raw_val,
            raw_unit=raw_unit,
            warnings=warnings,
        ):
            continue

        parsed_item = _parse_source_nutrient(
            canonical_key=canonical_key,
            basis=basis,
            raw_value=raw_val,
            raw_unit=raw_unit,
            warnings=warnings,
            nutriments=nutriments,
            stem=stem,
            label_basis=label_basis,
        )

        if canonical_key in seen_sources:
            first_stem, first_item = seen_sources[canonical_key]
            _add_unique(
                warnings,
                f"duplicate_canonical_nutrient_collision:{basis}:{canonical_key}",
            )
            merged_item = _merge_colliding_items(
                first_stem=first_stem,
                first_item=first_item,
                second_stem=stem,
                second_item=parsed_item,
            )
            seen_sources[canonical_key] = (first_stem, merged_item)
            if canonical_key in items:
                items[canonical_key] = merged_item
            else:
                optional_items[canonical_key] = merged_item
            continue

        seen_sources[canonical_key] = (stem, parsed_item)
        if canonical_key in items:
            items[canonical_key] = parsed_item
        else:
            optional_items[canonical_key] = parsed_item

    _apply_unsuffixed_energy(
        basis=basis,
        raw_entries=raw_entries,
        items=items,
        warnings=warnings,
    )
    _reconcile_energy(items, basis, warnings)
    _reconcile_salt_sodium(items, basis, warnings)
    _reconcile_macro_pair(
        items,
        part_key="sugars",
        whole_key="carbohydrates",
        note="sugars_exceeds_carbohydrates",
    )
    _reconcile_macro_pair(
        items,
        part_key="saturated_fat",
        whole_key="fat",
        note="saturated_fat_exceeds_fat",
    )

    ordered = [items[key] for key in CORE_NUTRIENT_KEYS]
    for opt_key in sorted(optional_items):
        ordered.append(optional_items[opt_key])
    return ordered


def _has_real_nutrient_entries(raw_entries: dict[str, tuple[Any, str | None]]) -> bool:
    for stem in sorted(raw_entries):
        if stem == "energy":
            return True
        if _canonicalize_nutrient_key(stem) is not None:
            return True
    return False


def _resolve_per100_basis(
    raw_nutrition_data_per: str | None,
    has_per100_entries: bool,
    warnings: list[str],
) -> NutritionBasis | None:
    if raw_nutrition_data_per is None or not raw_nutrition_data_per.strip():
        _add_unique(warnings, "missing_nutrition_data_per")
        return "100g"

    normalized = raw_nutrition_data_per.strip().lower()
    if normalized == "100g":
        return "100g"
    if normalized == "100ml":
        return "100ml"
    if normalized == "serving":
        if has_per100_entries:
            _add_unique(warnings, "ambiguous_per_100_nutrients_with_serving_basis")
        return None

    _add_unique(warnings, f"unrecognized_nutrition_data_per:{raw_nutrition_data_per.strip()}")
    return None


def _collect_state_tag_warnings(product: OFFProductRaw, warnings: list[str]) -> None:
    for tag in product.states_tags or ():
        if not isinstance(tag, str):
            continue
        cleaned = tag.strip()
        if not cleaned:
            continue
        if "nutrition" in cleaned.lower():
            _add_unique(warnings, f"off_state:{cleaned}")


def normalize_nutrition(source: OFFFetchedProduct | OFFProductRaw) -> NutritionProcessingResult:
    """Normalize OFF API v3 nutrition facts into immutable ProductNutrition-compatible items."""
    product = source.product if isinstance(source, OFFFetchedProduct) else source
    warnings: list[str] = []
    errors: list[str] = []

    _collect_state_tag_warnings(product, warnings)

    nutriments = product.nutriments if isinstance(product.nutriments, dict) else {}
    per100_entries = _collect_suffix_entries(nutriments, "_100g")
    serving_entries = _collect_suffix_entries(nutriments, "_serving")

    per100_basis = _resolve_per100_basis(
        product.nutrition_data_per,
        _has_real_nutrient_entries(per100_entries),
        warnings,
    )

    raw_per = (product.nutrition_data_per or "").strip().lower()
    label_basis: NutritionBasis | None = (
        "serving"
        if raw_per == "serving"
        else ("100ml" if raw_per == "100ml" else ("100g" if raw_per in ("", "100g") else None))
    )

    basis_map: dict[NutritionBasis, list[NormalizedNutritionItem]] = {}
    if per100_basis is not None:
        basis_map[per100_basis] = _build_basis_items(
            basis=per100_basis,
            raw_entries=per100_entries,
            warnings=warnings,
            nutriments=nutriments,
            label_basis=label_basis,
        )

    if _has_real_nutrient_entries(serving_entries):
        basis_map["serving"] = _build_basis_items(
            basis="serving",
            raw_entries=serving_entries,
            warnings=warnings,
            nutriments=nutriments,
            label_basis=label_basis,
        )
    elif (product.nutrition_data_per or "").strip().lower() == "serving":
        _add_unique(warnings, "missing_serving_nutrients_with_serving_basis")

    all_items: list[NormalizedNutritionItem] = []
    for basis in _BASIS_ORDER:
        if basis in basis_map:
            all_items.extend(basis_map[basis])

    return NutritionProcessingResult(
        items=tuple(all_items),
        warnings=tuple(warnings),
        errors=tuple(errors),
    )
