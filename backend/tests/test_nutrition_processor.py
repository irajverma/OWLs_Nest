"""Offline unit tests for Stage 1 nutrition normalization (D-M1-02 and D-M1-06)."""

from __future__ import annotations

from dataclasses import FrozenInstanceError
from decimal import Decimal
from typing import TYPE_CHECKING, Any

import pytest

from app.integrations.open_food_facts.schemas import OFFFetchedProduct, OFFProductRaw
from app.services.normalization_types import NutritionProcessingResult
from app.services.nutrition_processor import CORE_NUTRIENT_KEYS, normalize_nutrition

if TYPE_CHECKING:
    from app.services.normalization_types import NormalizedNutritionItem


def _make_raw_product(
    *,
    nutriments: dict[str, Any] | None = None,
    nutrition_data_per: str | None = "100g",
    states_tags: list[str] | None = None,
) -> OFFProductRaw:
    return OFFProductRaw(
        code="3017620422003",
        product_type="food",
        product_name="Test Food",
        nutrition_data_per=nutrition_data_per,
        nutriments=nutriments,
        states_tags=states_tags,
    )


def _by_key(
    items: tuple[NormalizedNutritionItem, ...],
    basis: str = "100g",
) -> dict[str, NormalizedNutritionItem]:
    return {item.nutrient_key: item for item in items if item.basis == basis}


def _assert_db_invariants(item: NormalizedNutritionItem) -> None:
    """Assert every normalized item satisfies ProductNutrition M1-A constraints and bounds."""
    assert len(item.nutrient_key) <= 64
    assert len(item.basis) <= 16
    assert len(item.source_name) <= 50
    assert item.unit is None or len(item.unit) <= 16

    assert item.basis in ("100g", "100ml", "serving")
    assert item.value_origin in ("declared", "inferred", "derived", "none")
    assert item.data_state in (
        "known",
        "unknown",
        "not_declared",
        "not_applicable",
        "invalid",
        "conflicting",
    )

    if item.value_numeric is not None:
        assert item.value_numeric >= Decimal("0")
        assert not item.value_numeric.is_signed()
        assert item.value_numeric < Decimal("100000000")
        exp = item.value_numeric.as_tuple().exponent
        assert isinstance(exp, int) and -24 <= exp <= -4

    if item.value_origin == "none":
        assert item.value_numeric is None
    if item.data_state in ("unknown", "not_declared", "not_applicable"):
        assert item.value_origin == "none"
        assert item.value_numeric is None
    elif item.data_state == "invalid":
        assert item.value_origin in ("declared", "inferred")
        assert item.value_numeric is None
    elif item.data_state == "conflicting":
        assert item.value_origin in ("declared", "inferred")
        assert item.value_numeric is not None
    elif item.data_state == "known":
        assert item.value_origin in ("declared", "inferred", "derived")
        assert item.value_numeric is not None


def _assert_all_invariants(result: NutritionProcessingResult) -> None:
    for item in result.items:
        _assert_db_invariants(item)


def test_domain_types_are_frozen_and_immutable() -> None:
    """NormalizedNutritionItem and NutritionProcessingResult reject attribute mutation."""
    result = normalize_nutrition(_make_raw_product(nutriments={"fat_100g": 5.0}))
    assert isinstance(result, NutritionProcessingResult)
    with pytest.raises(FrozenInstanceError):
        result.warnings = ("mutated",)  # type: ignore[misc]
    with pytest.raises(FrozenInstanceError):
        result.items[0].value_numeric = Decimal("1.0000")  # type: ignore[misc]
    _assert_all_invariants(result)


def test_unverified_off_values_default_to_inferred_and_missing_to_unknown() -> None:
    """Unverified OFF nutrients become inferred; missing core keys become unknown/none/None."""
    fetched = OFFFetchedProduct(
        source_product_id="3017620422003",
        gtin14="03017620422003",
        envelope_status="success",
        product=_make_raw_product(
            nutriments={
                "fat_100g": 12.5,
                "proteins_100g": Decimal("8.25"),
                "nutrition-score-fr_100g": 18,
                "nova-group_100g": 4,
            }
        ),
    )
    result = normalize_nutrition(fetched)
    assert result.errors == ()
    assert result.warnings == ()
    by_key = _by_key(result.items, "100g")
    assert set(by_key.keys()) == set(CORE_NUTRIENT_KEYS)
    assert "nutrition_score_fr" not in by_key
    assert "nova_group" not in by_key

    assert by_key["fat"].value_numeric == Decimal("12.5000")
    assert by_key["fat"].data_state == "known"
    assert by_key["fat"].value_origin == "inferred"
    assert by_key["fat"].unit == "g"

    assert by_key["proteins"].value_numeric == Decimal("8.2500")
    assert by_key["proteins"].value_origin == "inferred"

    for missing_key in (
        "energy_kcal",
        "energy_kj",
        "saturated_fat",
        "carbohydrates",
        "sugars",
        "fiber",
        "salt",
        "sodium",
    ):
        assert by_key[missing_key].data_state == "unknown"
        assert by_key[missing_key].value_origin == "none"
        assert by_key[missing_key].value_numeric is None
        assert by_key[missing_key].unit is None

    _assert_all_invariants(result)


def test_explicit_zero_and_negative_zero_canonicalization() -> None:
    """Zero variants canonicalize to unsigned Decimal('0.0000'); negative nonzero stays invalid."""
    raw = _make_raw_product(
        nutriments={
            "sugars_100g": 0,
            "trans-fat_100g": "0.0",
            "fat_100g": -0.0,
            "fiber_100g": "-0.0",
            "proteins_100g": Decimal("-0.0000"),
            "salt_100g": -0.00001,
            "carbohydrates_100g": "-0.00004",
        }
    )
    result = normalize_nutrition(raw)
    by_key = _by_key(result.items, "100g")

    for zero_key in ("sugars", "trans_fat", "fat", "fiber", "proteins"):
        assert by_key[zero_key].data_state == "known"
        assert by_key[zero_key].value_origin == "inferred"
        assert by_key[zero_key].value_numeric == Decimal("0.0000")
        assert not by_key[zero_key].value_numeric.is_signed()

    assert by_key["salt"].data_state == "invalid"
    assert by_key["salt"].notes == "negative_value"
    assert by_key["carbohydrates"].data_state == "invalid"
    assert by_key["carbohydrates"].notes == "negative_value"
    _assert_all_invariants(result)


@pytest.mark.parametrize(
    ("nutriments", "expected_note"),
    [
        ({"fat_100g": -1.5}, "negative_value"),
        ({"fat_100g": -0.00001}, "negative_value"),
        ({"fat_100g": "approx 5"}, "non_numeric_value"),
        ({"fat_100g": "1_0"}, "non_numeric_value"),
        ({"fat_100g": "1_000.5"}, "non_numeric_value"),
        ({"fat_100g": True}, "non_numeric_value"),
        ({"fat_100g": float("nan")}, "non_numeric_value"),
        ({"fat_100g": Decimal("sNaN")}, "non_numeric_value"),
        ({"sodium_100g": 5.0, "sodium_unit": "%"}, "unsupported_unit"),
        ({"sodium_100g": 120, "sodium_unit": "kg"}, "unsupported_unit"),
        ({"energy-kcal_100g": 200, "energy-kcal_unit": "kJ"}, "unsupported_unit"),
        ({"fat_100g": 100.0001}, "exceeds_100g_physical_limit"),
        ({"fat_100g": "100.00005"}, "exceeds_100g_physical_limit"),
        ({"fat_100g": "100.00004"}, "exceeds_100g_physical_limit"),
        ({"energy-kcal_100g": "100000000"}, "numeric_overflow"),
        ({"vitamin-d_100g": "1e-25"}, "excessive_decimal_precision"),
        ({"vitamin-d_100g": "0.1234567890123456789012345"}, "excessive_decimal_precision"),
    ],
)
def test_invalid_values_preserve_raw_text_and_unit_with_null_numeric(
    nutriments: dict[str, Any],
    expected_note: str,
) -> None:
    """Negative, underscore, non-numeric, bad-unit, physical-bound, and overflow stay invalid."""
    raw = _make_raw_product(nutriments=nutriments)
    result = normalize_nutrition(raw)
    by_key = _by_key(result.items, "100g")
    target_key = (
        "sodium"
        if "sodium_100g" in nutriments
        else (
            "energy_kcal"
            if "energy-kcal_100g" in nutriments
            else ("vitamin_d" if "vitamin-d_100g" in nutriments else "fat")
        )
    )
    item = by_key[target_key]
    assert item.data_state == "invalid"
    assert item.value_origin == "inferred"
    assert item.value_numeric is None
    assert item.notes == expected_note
    assert item.raw_value_text is not None
    _assert_all_invariants(result)


def test_empty_and_whitespace_strings_and_exact_100g_mass_bound() -> None:
    """Empty strings count as missing/unknown; exact 100.0000g mass and <10^8 energy are valid."""
    raw = _make_raw_product(
        nutriments={
            "fat_100g": "",
            "sugars_100g": "   ",
            "carbohydrates_100g": Decimal("100.0000"),
            "proteins_100g": "99.99995",
            "energy-kcal_100g": "99999999.99995",
        }
    )
    result = normalize_nutrition(raw)
    by_key = _by_key(result.items, "100g")
    assert by_key["fat"].data_state == "unknown"
    assert by_key["sugars"].data_state == "unknown"
    assert by_key["carbohydrates"].data_state == "known"
    assert by_key["carbohydrates"].value_numeric == Decimal("100.0000")
    assert by_key["proteins"].data_state == "known"
    assert by_key["proteins"].value_numeric == Decimal("99.99995")
    assert by_key["energy_kcal"].data_state == "known"
    assert by_key["energy_kcal"].value_numeric == Decimal("99999999.99995")
    _assert_all_invariants(result)


def test_microgram_unicode_variants_and_uppercase_units() -> None:
    """Both U+00B5 and U+03BC microgram symbols and uppercase units normalize cleanly."""
    raw = _make_raw_product(
        nutriments={
            "energy-kcal_100g": 200,
            "energy-kcal_unit": "KCAL",
            "energy-kj_100g": 836.8,
            "energy-kj_unit": "KJ",
            "fat_100g": 5.0,
            "fat_unit": "G",
            "sodium_100g": 0.2,
            "sodium_unit": "MG",
            "calcium_100g": 0.12,
            "vitamin-c_100g": 0.05,
            "vitamin-c_unit": "\u00b5g",
            "vitamin-b12_100g": 0.0002,
            "vitamin-b12_unit": "\u03bcg",
            "iron_100g": 0.004,
            "iron_unit": "MCG",
            "zinc_100g": 0.002,
            "zinc_unit": "UG",
        }
    )
    result = normalize_nutrition(raw)
    assert result.warnings == ()
    by_key = _by_key(result.items, "100g")
    assert by_key["energy_kcal"].unit == "kcal"
    assert by_key["energy_kj"].unit == "kJ"
    assert by_key["fat"].unit == "g"
    assert by_key["sodium"].unit == "g"
    assert by_key["calcium"].value_numeric == Decimal("0.1200")
    assert by_key["calcium"].unit == "g"
    assert by_key["vitamin_c"].data_state == "known"
    assert by_key["vitamin_c"].unit == "g"
    assert by_key["vitamin_c"].raw_unit == "\u00b5g"
    assert by_key["vitamin_b12"].data_state == "known"
    assert by_key["vitamin_b12"].unit == "g"
    assert by_key["vitamin_b12"].raw_unit == "\u03bcg"
    assert by_key["iron"].unit == "g"
    assert by_key["zinc"].unit == "g"
    _assert_all_invariants(result)


def test_prepared_and_non_mass_and_unknown_nutrients_not_coerced_to_grams() -> None:
    """Prepared, non-mass, IU, and untyped unknown keys emit warnings without bogus 'g' rows."""
    raw = _make_raw_product(
        nutriments={
            "energy-kcal_100g": 450,
            "energy-kcal_prepared_100g": 180,
            "energy-kcal_prepared_unit": "kcal",
            "fat_prepared_100g": 2.0,
            "alcohol_100g": 5.5,
            "alcohol_unit": "% vol",
            "ph_100g": 4.2,
            "cocoa_100g": 70,
            "glycemic-index_100g": 55,
            "vitamin-a_100g": 500,
            "vitamin-a_unit": "IU",
            "mystery-factor_100g": 12,
        }
    )
    result = normalize_nutrition(raw)
    by_key = _by_key(result.items, "100g")

    assert by_key["energy_kcal"].value_numeric == Decimal("450.0000")
    for omitted_key in (
        "energy_kcal_prepared",
        "fat_prepared",
        "alcohol",
        "ph",
        "cocoa",
        "glycemic_index",
        "mystery_factor",
    ):
        assert omitted_key not in by_key

    # IU on a registered micronutrient preserves raw text/unit as invalid rather than guessing grams.
    assert by_key["vitamin_a"].data_state == "invalid"
    assert by_key["vitamin_a"].notes == "unsupported_unit"
    assert by_key["vitamin_a"].raw_value_text == "500"
    assert by_key["vitamin_a"].raw_unit == "IU"

    assert any(
        "unsupported_prepared_nutrient:100g:energy_kcal_prepared" in w for w in result.warnings
    )
    assert any("unsupported_prepared_nutrient:100g:fat_prepared" in w for w in result.warnings)
    assert any("unsupported_non_mass_nutrient:100g:alcohol" in w for w in result.warnings)
    assert any("unsupported_non_mass_nutrient:100g:ph" in w for w in result.warnings)
    assert any("unsupported_non_mass_nutrient:100g:cocoa" in w for w in result.warnings)
    assert any("unsupported_non_mass_nutrient:100g:glycemic_index" in w for w in result.warnings)
    assert any(
        "ambiguous_or_unsupported_nutrient:100g:mystery_factor" in w for w in result.warnings
    )
    assert "unsupported_nutrient_unit:100g:vitamin_a:IU" in result.warnings
    _assert_all_invariants(result)

    # Prepared skipped computed score does not trigger serving basis; unregistered explicit mg works
    prepared_score_only = normalize_nutrition(
        _make_raw_product(
            nutrition_data_per="serving",
            nutriments={
                "nutrition-score-fr_prepared_serving": 5,
                "energy-kcal_prepared_100g": 180,
                "vanadium_serving": 0.005,
                "vanadium_unit": "mg",
            },
        )
    )
    assert "ambiguous_per_100_nutrients_with_serving_basis" in prepared_score_only.warnings
    srv_map = _by_key(prepared_score_only.items, "serving")
    assert "nutrition_score_fr_prepared" not in srv_map
    assert srv_map["vanadium"].data_state == "known"
    assert srv_map["vanadium"].value_numeric == Decimal("0.0050")
    assert srv_map["vanadium"].unit == "g"
    assert srv_map["vanadium"].raw_unit == "mg"
    assert srv_map["vanadium"].value_origin == "inferred"
    _assert_all_invariants(prepared_score_only)

    skipped_only = normalize_nutrition(
        _make_raw_product(
            nutrition_data_per="serving",
            nutriments={"nutrition-score-fr_prepared_serving": 5},
        )
    )
    assert skipped_only.items == ()
    assert skipped_only.warnings == ("missing_serving_nutrients_with_serving_basis",)


def test_basis_resolution_coexistence_and_whitespace_mixed_case_metadata() -> None:
    """Resolve _100g via nutrition_data_per cleanly across 100ml, serving, and mixed inputs."""
    # Mixed case + whitespace 100ml + coexisting _serving records -> zero warnings
    liquid_and_serving = _make_raw_product(
        nutrition_data_per="  100ML ",
        nutriments={
            "carbohydrates_100g": 105.0,
            "energy-kcal_100g": 1200,
            "sodium_100g": 50000000,
            "fat_serving": 4.0,
            "sodium_serving": 50,
        },
    )
    res_liq = normalize_nutrition(liquid_and_serving)
    assert {item.basis for item in res_liq.items} == {"100ml", "serving"}
    ml_map = _by_key(res_liq.items, "100ml")
    srv_map = _by_key(res_liq.items, "serving")
    assert ml_map["carbohydrates"].value_numeric == Decimal("105.0000")
    assert ml_map["energy_kcal"].data_state == "known"
    # Derived salt overflow on 100ml leaves salt unknown with warning instead of overflowing NUMERIC
    assert ml_map["salt"].data_state == "unknown"
    assert "derived_salt_overflow:100ml" in res_liq.warnings
    # 100g salt physical cap does NOT block sodium_serving=50 -> salt_serving=125
    assert srv_map["salt"].value_numeric == Decimal("125.0000")
    assert srv_map["salt"].value_origin == "derived"
    _assert_all_invariants(res_liq)

    # Whitespace blank nutrition_data_per defaults to 100g with warning
    blank_per = _make_raw_product(nutrition_data_per="   ", nutriments={"fat_100g": 5})
    res_blank = normalize_nutrition(blank_per)
    assert "missing_nutrition_data_per" in res_blank.warnings
    assert _by_key(res_blank.items, "100g")["fat"].value_numeric == Decimal("5.0000")
    _assert_all_invariants(res_blank)

    # Unrecognized nutrition_data_per does not guess 100g/100ml
    bad_per = _make_raw_product(nutrition_data_per="portion", nutriments={"fat_100g": 5})
    res_bad = normalize_nutrition(bad_per)
    assert res_bad.items == ()
    assert "unrecognized_nutrition_data_per:portion" in res_bad.warnings


def test_serving_basis_clean_mixed_and_absent_cases() -> None:
    """Serving basis keeps _100g unassumed, accepts clean serving-only, and warns on empty."""
    clean_serving = _make_raw_product(
        nutrition_data_per="  SeRvInG ",
        nutriments={"fat_serving": 4.5, "proteins_serving": 2.0},
    )
    res_clean = normalize_nutrition(clean_serving)
    assert res_clean.warnings == ()
    assert all(item.basis == "serving" for item in res_clean.items)
    assert _by_key(res_clean.items, "serving")["fat"].value_numeric == Decimal("4.5000")
    _assert_all_invariants(res_clean)

    mixed = _make_raw_product(
        nutrition_data_per="serving",
        nutriments={"fat_serving": 4.5, "fat_100g": 15.0},
    )
    res_mixed = normalize_nutrition(mixed)
    assert "ambiguous_per_100_nutrients_with_serving_basis" in res_mixed.warnings
    assert all(item.basis == "serving" for item in res_mixed.items)
    _assert_all_invariants(res_mixed)

    no_serving = _make_raw_product(
        nutrition_data_per="serving",
        nutriments={"fat_100g": 15.0},
    )
    res_none = normalize_nutrition(no_serving)
    assert res_none.items == ()
    assert "ambiguous_per_100_nutrients_with_serving_basis" in res_none.warnings
    assert "missing_serving_nutrients_with_serving_basis" in res_none.warnings


def test_energy_derivation_boundaries_overflow_and_conflicts() -> None:
    """Verify exact energy floor, 15% proportional boundaries, overflow guard, and conflicts."""
    # Derive kcal from kJ when kcal is missing and kJ from kcal when kJ is missing
    kj_only = normalize_nutrition(_make_raw_product(nutriments={"energy-kj_100g": 418.4}))
    assert _by_key(kj_only.items)["energy_kcal"].value_numeric == Decimal("100.0000")
    assert _by_key(kj_only.items)["energy_kcal"].value_origin == "derived"
    assert _by_key(kj_only.items)["energy_kj"].value_origin == "inferred"

    # Exact floor (diff = 41.84 kJ) accepted vs 41.85 kJ conflicting
    floor_ok = normalize_nutrition(
        _make_raw_product(nutriments={"energy-kcal_100g": 50, "energy-kj_100g": "251.04"})
    )
    assert _by_key(floor_ok.items)["energy_kcal"].data_state == "known"

    floor_bad = normalize_nutrition(
        _make_raw_product(nutriments={"energy-kcal_100g": 50, "energy-kj_100g": "251.05"})
    )
    assert _by_key(floor_bad.items)["energy_kcal"].data_state == "conflicting"
    assert _by_key(floor_bad.items)["energy_kj"].data_state == "conflicting"

    # Proportional 15% boundary when kcal is larger (4184 * 0.85 = 3556.4 kJ exact vs 3556.39)
    prop_low_ok = normalize_nutrition(
        _make_raw_product(nutriments={"energy-kcal_100g": 1000, "energy-kj_100g": "3556.4"})
    )
    assert _by_key(prop_low_ok.items)["energy_kcal"].data_state == "known"

    prop_low_bad = normalize_nutrition(
        _make_raw_product(nutriments={"energy-kcal_100g": 1000, "energy-kj_100g": "3556.39"})
    )
    assert _by_key(prop_low_bad.items)["energy_kcal"].data_state == "conflicting"

    # Proportional 15% boundary when kJ is larger: 4184 / 0.85 = 4922.35294... -> 4922.3529 ok vs 4922.36 bad
    prop_high_ok = normalize_nutrition(
        _make_raw_product(nutriments={"energy-kcal_100g": 1000, "energy-kj_100g": "4922.3529"})
    )
    assert _by_key(prop_high_ok.items)["energy_kj"].data_state == "known"

    prop_high_bad = normalize_nutrition(
        _make_raw_product(nutriments={"energy-kcal_100g": 1000, "energy-kj_100g": "4922.36"})
    )
    assert _by_key(prop_high_bad.items)["energy_kj"].data_state == "conflicting"

    # Derived energy kJ overflow guard (30,000,000 kcal * 4.184 >= 100,000,000)
    overflow = normalize_nutrition(
        _make_raw_product(
            nutrition_data_per="serving", nutriments={"energy-kcal_serving": 30000000}
        )
    )
    assert _by_key(overflow.items, "serving")["energy_kj"].data_state == "unknown"
    assert "derived_energy_kj_overflow:serving" in overflow.warnings

    for res in (
        kj_only,
        floor_ok,
        floor_bad,
        prop_low_ok,
        prop_low_bad,
        prop_high_ok,
        prop_high_bad,
        overflow,
    ):
        _assert_all_invariants(res)


def test_unsuffixed_energy_normal_payloads_and_genuine_discrepancies() -> None:
    """Consistent OFF payloads emit zero warnings; invalid/conflicting cases are disclosed."""
    # Normal OFF payload A (energy_unit="kJ") -> no warning
    normal_kj = normalize_nutrition(
        _make_raw_product(
            nutriments={
                "energy_100g": 2252,
                "energy-kj_100g": 2252,
                "energy-kcal_100g": 539,
                "energy_unit": "kJ",
            }
        )
    )
    assert normal_kj.warnings == ()
    m_normal_kj = _by_key(normal_kj.items)
    assert m_normal_kj["energy_kcal"].value_numeric == Decimal("539.0000")
    assert m_normal_kj["energy_kj"].value_numeric == Decimal("2252.0000")
    assert m_normal_kj["energy_kcal"].value_origin == "inferred"
    assert m_normal_kj["energy_kj"].value_origin == "inferred"

    # Normal OFF payload B (real-world OFF quirk: energy_100g in kJ while energy_unit="kcal") -> no warning
    normal_off_nutella = normalize_nutrition(
        _make_raw_product(
            nutriments={
                "energy_100g": 2252,
                "energy-kj_100g": 2252,
                "energy-kcal_100g": 539,
                "energy_unit": "kcal",
            }
        )
    )
    assert normal_off_nutella.warnings == ()
    m_nutella = _by_key(normal_off_nutella.items)
    assert m_nutella["energy_kcal"].value_numeric == Decimal("539.0000")
    assert m_nutella["energy_kj"].value_numeric == Decimal("2252.0000")
    assert m_nutella["energy_kcal"].value_origin == "inferred"
    assert m_nutella["energy_kj"].value_origin == "inferred"

    # Normal OFF payload C (energy_100g matches energy-kcal_100g with energy_unit="kcal") -> no warning
    normal_kcal_match = normalize_nutrition(
        _make_raw_product(
            nutriments={"energy_100g": 539, "energy-kcal_100g": 539, "energy_unit": "kcal"}
        )
    )
    assert normal_kcal_match.warnings == ()
    m_kcal_match = _by_key(normal_kcal_match.items)
    assert m_kcal_match["energy_kcal"].value_numeric == Decimal("539.0000")
    assert m_kcal_match["energy_kj"].value_numeric == Decimal("2255.1760")
    assert m_kcal_match["energy_kj"].value_origin == "derived"

    # Invalid unsuffixed energy with valid suffixed emits warning
    invalid_unsuffixed = normalize_nutrition(
        _make_raw_product(
            nutriments={"energy_100g": "bad", "energy-kcal_100g": 539, "energy_unit": "kcal"}
        )
    )
    assert "unsuffixed_energy_superseded:100g" in invalid_unsuffixed.warnings

    # Unsuffixed energy accepted with energy_unit="kcal" when energy-kcal missing
    kcal_accepted = normalize_nutrition(
        _make_raw_product(nutriments={"energy_100g": 250, "energy_unit": "kcal"})
    )
    assert kcal_accepted.warnings == ()
    assert _by_key(kcal_accepted.items)["energy_kcal"].value_numeric == Decimal("250.0000")
    assert _by_key(kcal_accepted.items)["energy_kj"].value_numeric == Decimal("1046.0000")

    # Genuine disagreement without matching kJ emits warning
    disagree = normalize_nutrition(
        _make_raw_product(
            nutriments={"energy-kcal_100g": 539, "energy_100g": 900, "energy_unit": "kcal"}
        )
    )
    assert "unsuffixed_energy_superseded:100g" in disagree.warnings
    assert _by_key(disagree.items)["energy_kcal"].value_numeric == Decimal("539.0000")

    # Invalid suffixed key is NOT overwritten by valid unsuffixed energy
    invalid_target = normalize_nutrition(
        _make_raw_product(
            nutriments={"energy-kcal_100g": "bad", "energy_100g": 250, "energy_unit": "kcal"}
        )
    )
    assert _by_key(invalid_target.items)["energy_kcal"].data_state == "invalid"
    assert "unsuffixed_energy_superseded:100g" in invalid_target.warnings

    # Missing energy_unit with standalone energy_100g emits ambiguity warning
    ambig = normalize_nutrition(_make_raw_product(nutriments={"energy_100g": 1500}))
    assert "ambiguous_unsuffixed_energy:100g" in ambig.warnings

    for res in (
        normal_kj,
        normal_off_nutella,
        normal_kcal_match,
        invalid_unsuffixed,
        kcal_accepted,
        disagree,
        invalid_target,
        ambig,
    ):
        _assert_all_invariants(res)


def test_salt_sodium_boundaries_overflow_and_conflicts() -> None:
    """Verify OFF salt/sodium conversions, exact tolerance bounds, overflow, and 100g cap."""
    # Derive salt from sodium (with mg display unit) and sodium from salt
    sodium_only = normalize_nutrition(
        _make_raw_product(nutriments={"sodium_100g": 0.24, "sodium_unit": "mg"})
    )
    assert _by_key(sodium_only.items)["salt"].value_numeric == Decimal("0.6000")
    assert _by_key(sodium_only.items)["salt"].value_origin == "derived"
    salt_only = normalize_nutrition(_make_raw_product(nutriments={"salt_100g": 1.25}))
    assert _by_key(salt_only.items)["sodium"].value_numeric == Decimal("0.5000")
    assert _by_key(salt_only.items)["sodium"].value_origin == "derived"

    # Floor boundary: sodium=0.04 (salt eq=0.10), salt=0.15 -> diff 0.05 ok vs 0.1501 conflict
    floor_ok = normalize_nutrition(
        _make_raw_product(nutriments={"sodium_100g": 0.04, "salt_100g": 0.15})
    )
    assert _by_key(floor_ok.items)["salt"].data_state == "known"

    floor_bad = normalize_nutrition(
        _make_raw_product(nutriments={"sodium_100g": 0.04, "salt_100g": "0.1501"})
    )
    assert _by_key(floor_bad.items)["salt"].data_state == "conflicting"

    # Proportional 15% boundary: sodium=1.0 (2.5 g eq), salt=2.125 (diff 0.375 == 15% of 2.5) ok vs 2.1249 bad
    prop_ok = normalize_nutrition(
        _make_raw_product(nutriments={"sodium_100g": 1.0, "salt_100g": "2.125"})
    )
    assert _by_key(prop_ok.items)["salt"].data_state == "known"

    prop_bad = normalize_nutrition(
        _make_raw_product(nutriments={"sodium_100g": 1.0, "salt_100g": "2.1249"})
    )
    assert _by_key(prop_bad.items)["salt"].data_state == "conflicting"

    # Derived salt > 100g blocked strictly on 100g basis
    over_100g = normalize_nutrition(_make_raw_product(nutriments={"sodium_100g": 50}))
    assert _by_key(over_100g.items)["salt"].data_state == "unknown"
    assert "derived_salt_exceeds_100g" in over_100g.warnings

    # Derived salt NUMERIC(12,4) overflow on serving
    over_serving = normalize_nutrition(
        _make_raw_product(nutrition_data_per="serving", nutriments={"sodium_serving": 50000000})
    )
    assert _by_key(over_serving.items, "serving")["salt"].data_state == "unknown"
    assert "derived_salt_overflow:serving" in over_serving.warnings

    for res in (
        sodium_only,
        salt_only,
        floor_ok,
        floor_bad,
        prop_ok,
        prop_bad,
        over_100g,
        over_serving,
    ):
        _assert_all_invariants(res)


def test_derivation_never_overwrites_invalid_target() -> None:
    """Guarded derivation skips target keys whose state is invalid."""
    res = normalize_nutrition(
        _make_raw_product(
            nutriments={
                "energy-kcal_100g": 200,
                "energy-kj_100g": "not-a-number",
                "salt_100g": 1.0,
                "sodium_100g": -0.2,
            }
        )
    )
    m = _by_key(res.items)
    assert m["energy_kj"].data_state == "invalid"
    assert m["energy_kj"].raw_value_text == "not-a-number"
    assert m["sodium"].data_state == "invalid"
    assert m["sodium"].raw_value_text == "-0.2"
    _assert_all_invariants(res)


def test_macro_consistency_and_suspicious_energy_thresholds() -> None:
    """Verify 0.5g macro tolerance and exact 1,000 kcal / 4,184 kJ suspicious thresholds."""
    exact_ok = normalize_nutrition(
        _make_raw_product(
            nutriments={
                "energy-kcal_100g": 1000,
                "energy-kj_100g": 4184,
                "carbohydrates_100g": 10.0,
                "sugars_100g": 10.5,
                "fat_100g": 5.0,
                "saturated-fat_100g": 5.5,
            }
        )
    )
    assert exact_ok.warnings == ()
    m_ok = _by_key(exact_ok.items)
    assert m_ok["sugars"].data_state == "known"
    assert m_ok["saturated_fat"].data_state == "known"

    just_over = normalize_nutrition(
        _make_raw_product(
            nutriments={
                "energy-kcal_100g": "1000.0001",
                "energy-kj_100g": "4184.0001",
                "carbohydrates_100g": 10.0,
                "sugars_100g": "10.5001",
                "fat_100g": 5.0,
                "saturated-fat_100g": "5.5001",
            }
        )
    )
    m_bad = _by_key(just_over.items)
    assert m_bad["sugars"].data_state == "conflicting"
    assert m_bad["carbohydrates"].data_state == "conflicting"
    assert m_bad["saturated_fat"].data_state == "conflicting"
    assert m_bad["fat"].data_state == "conflicting"
    assert m_bad["energy_kcal"].data_state == "known"
    assert m_bad["energy_kj"].data_state == "known"
    assert "suspicious_energy_per_100g:energy_kcal" in just_over.warnings
    assert "suspicious_energy_per_100g:energy_kj" in just_over.warnings
    _assert_all_invariants(exact_ok)
    _assert_all_invariants(just_over)


def test_determinism_across_dict_orders_collision_detection_and_state_tags() -> None:
    """Different input dict insertion orders produce identical output; collisions are preserved."""
    forward = _make_raw_product(
        nutriments={
            "energy-kcal_100g": 1050,
            "energy-kj_100g": 4393,
            "saturated-fat_100g": 2.0,
            "saturated_fat_100g": 7.0,
            "vitamin-c_100g": 0.05,
            "vitamin_c_100g": 0.05,
        },
        states_tags=["en:Nutrition-facts-to-be-completed", "en:ingredients-completed"],
    )
    reversed_dict = _make_raw_product(
        nutriments=dict(reversed(list(forward.nutriments.items()))),  # type: ignore[arg-type]
        states_tags=["en:Nutrition-facts-to-be-completed", "en:ingredients-completed"],
    )

    r1 = normalize_nutrition(forward)
    r2 = normalize_nutrition(reversed_dict)
    assert r1 == r2
    assert r1.warnings.count("off_state:en:Nutrition-facts-to-be-completed") == 1
    assert "duplicate_canonical_nutrient_collision:100g:saturated_fat" in r1.warnings
    assert "duplicate_canonical_nutrient_collision:100g:vitamin_c" in r1.warnings

    by_key = _by_key(r1.items)
    assert by_key["saturated_fat"].data_state == "conflicting"
    assert by_key["saturated_fat"].notes == "duplicate_canonical_key_collision"
    assert "saturated-fat=2.0" in (by_key["saturated_fat"].raw_value_text or "")
    assert "saturated_fat=7.0" in (by_key["saturated_fat"].raw_value_text or "")
    assert by_key["vitamin_c"].data_state == "known"
    assert by_key["vitamin_c"].value_numeric == Decimal("0.0500")
    _assert_all_invariants(r1)

    # Invalid + invalid collision remains invalid while preserving both source texts deterministically
    both_invalid = normalize_nutrition(
        _make_raw_product(nutriments={"saturated-fat_100g": -1.0, "saturated_fat_100g": "bad"})
    )
    assert "duplicate_canonical_nutrient_collision:100g:saturated_fat" in both_invalid.warnings
    sf = _by_key(both_invalid.items)["saturated_fat"]
    assert sf.data_state == "invalid"
    assert sf.value_numeric is None
    assert sf.unit is None
    assert sf.notes == "duplicate_canonical_key_collision"
    assert "saturated-fat=-1.0" in (sf.raw_value_text or "")
    assert "saturated_fat=bad" in (sf.raw_value_text or "")
    _assert_all_invariants(both_invalid)


def test_tuple_decimal_precision_helper_context_independence_and_boundaries() -> None:
    """Verify exact tuple-based precision validation under low Decimal context precision."""
    from decimal import localcontext

    from app.services.nutrition_processor import _normalize_nutrition_decimal

    with localcontext() as ctx:
        ctx.prec = 4
        # 25 significant fractional digits rejected even when ctx.prec=4
        res, err = _normalize_nutrition_decimal(Decimal("0.1234567890123456789012345"))
        assert res is None and err == "excessive_decimal_precision"

        # 1e-25 rejected
        res, err = _normalize_nutrition_decimal(Decimal("1e-25"))
        assert res is None and err == "excessive_decimal_precision"

        # 24 sig fractional digits with trailing zeros beyond 24 is ACCEPTED and exact
        res, err = _normalize_nutrition_decimal(Decimal("0.5000000000000000000000000"))
        assert err is None and res == Decimal("0.5000")

        # Exact 24-digit boundary
        res, err = _normalize_nutrition_decimal(Decimal("1e-24"))
        assert err is None and res == Decimal("1e-24")

        # Positive exponent
        res, err = _normalize_nutrition_decimal(Decimal("5e2"))
        assert err is None and res == Decimal("500.0000")

        # Below 10^8 magnitude limit, exact 5 fractional places preserved
        res, err = _normalize_nutrition_decimal(Decimal("99999999.99995"))
        assert err is None and res == Decimal("99999999.99995")

        # Many integer digits + insignificant trailing fractional zeros
        res, err = _normalize_nutrition_decimal(Decimal("12345678.1000000000000000000000000"))
        assert err is None and res == Decimal("12345678.1000")

        # Micro-scale trace nutrient preserved without rounding to zero
        res, err = _normalize_nutrition_decimal(Decimal("0.00000357"))
        assert err is None and res == Decimal("0.00000357")

        res, err = _normalize_nutrition_decimal(Decimal("3.57e-9"))
        assert err is None and res == Decimal("3.57E-9")

        # Declared zero normalized canonically
        res, err = _normalize_nutrition_decimal(Decimal("-0.0000000000"))
        assert err is None and res == Decimal("0.0000") and not res.is_signed()


def test_m1c_derivation_quantization_remains_compatible_with_scoring_v1() -> None:
    """Verify fine-precision inputs work while M1-C derived energy and salt remain 0.0001."""
    fine_res = normalize_nutrition(
        _make_raw_product(nutriments={"vitamin-d_100g": "0.00000357", "fat_100g": "0.00001"})
    )
    vit_d = _by_key(fine_res.items, "100g")["vitamin_d"]
    assert vit_d.data_state == "known"
    assert vit_d.value_numeric == Decimal("0.00000357")
    fat = _by_key(fine_res.items, "100g")["fat"]
    assert fat.value_numeric == Decimal("0.00001")

    # Derived energy kJ from kcal -> 0.0001
    derived_energy = normalize_nutrition(
        _make_raw_product(nutriments={"energy-kcal_100g": "10.12345"})
    )
    kj = _by_key(derived_energy.items, "100g")["energy_kj"]
    assert kj.data_state == "known"
    assert kj.value_origin == "derived"
    assert kj.value_numeric == Decimal("42.3565")

    # Derived salt from sodium -> 0.0001
    derived_salt = normalize_nutrition(_make_raw_product(nutriments={"sodium_100g": "0.12345"}))
    salt = _by_key(derived_salt.items, "100g")["salt"]
    assert salt.data_state == "known"
    assert salt.value_origin == "derived"
    assert salt.value_numeric == Decimal("0.3086")


def test_bingo_tedhe_medhe_payload_rejects_excessive_salt_and_sodium_without_guessing_mg() -> None:
    """Bingo Tedhe Medhe (8909081007163) explicitly declares 'g' >100g; stays invalid with raw preserved."""
    raw = _make_raw_product(
        nutrition_data_per="100g",
        nutriments={
            "carbohydrates": 55.9,
            "carbohydrates_100g": 55.9,
            "carbohydrates_unit": "g",
            "carbohydrates_value": 55.9,
            "energy": 2281.2,
            "energy-kcal": 541,
            "energy-kcal_100g": 541,
            "energy-kcal_unit": "kcal",
            "energy-kcal_value": 541,
            "energy-kj": 2281.2,
            "energy-kj_100g": 2281.2,
            "energy-kj_unit": "kJ",
            "energy-kj_value": 2281.2,
            "fat": 32.8,
            "fat_100g": 32.8,
            "fat_unit": "g",
            "fat_value": 32.8,
            "proteins": 6.9,
            "proteins_100g": 6.9,
            "proteins_unit": "g",
            "proteins_value": 6.9,
            "salt": 1831.5,
            "salt_100g": 1831.5,
            "salt_unit": "g",
            "salt_value": 1831.5,
            "saturated-fat": 7.7,
            "saturated-fat_100g": 7.7,
            "saturated-fat_unit": "g",
            "saturated-fat_value": 7.7,
            "sodium": 732.6,
            "sodium_100g": 732.6,
            "sodium_unit": "g",
            "sodium_value": 732.6,
            "sugars": 1.8,
            "sugars_100g": 1.8,
            "sugars_unit": "g",
            "sugars_value": 1.8,
        },
    )
    result = normalize_nutrition(raw)
    by_key = _by_key(result.items, "100g")

    assert by_key["salt"].data_state == "invalid"
    assert by_key["salt"].value_numeric is None
    assert by_key["salt"].unit is None
    assert by_key["salt"].raw_value_text == "1831.5"
    assert by_key["salt"].raw_unit == "g"
    assert by_key["salt"].notes == "exceeds_100g_physical_limit"

    assert by_key["sodium"].data_state == "invalid"
    assert by_key["sodium"].value_numeric is None
    assert by_key["sodium"].unit is None
    assert by_key["sodium"].raw_value_text == "732.6"
    assert by_key["sodium"].raw_unit == "g"
    assert by_key["sodium"].notes == "exceeds_100g_physical_limit"

    # Other nutrients on the same product remain valid and normalized.
    assert by_key["energy_kcal"].value_numeric == Decimal("541.0000")
    assert by_key["fat"].value_numeric == Decimal("32.8000")
    assert by_key["carbohydrates"].value_numeric == Decimal("55.9000")
    assert by_key["proteins"].value_numeric == Decimal("6.9000")
    _assert_all_invariants(result)


def test_off_v3_distinguishes_canonical_100g_from_subgram_value_and_unit() -> None:
    """Distinguish canonical _100g grams from _value/_unit (mg/ug) across basis combinations."""
    # Matching label_basis with consistent _value in mg and ug preserves label _value as raw_value_text
    # while canonical value_numeric stays in grams from _100g/_serving.
    consistent = _make_raw_product(
        nutrition_data_per="100g",
        nutriments={
            "sodium_100g": 0.7326,
            "sodium_value": 732.6,
            "sodium_unit": "mg",
            "vitamin-b12_100g": "0.000002",
            "vitamin-b12_value": "2",
            "vitamin-b12_unit": "\u00b5g",
            # Missing _value: raw_value_text must explicitly preserve canonical 'g' unit
            "vitamin-c_100g": 0.05,
            "vitamin-c_unit": "\u03bcg",
            # Inconsistent _value vs _100g preserves both without hiding discrepancy
            "calcium_100g": 0.12,
            "calcium_value": 500,
            "calcium_unit": "mg",
        },
    )
    res_100g = normalize_nutrition(consistent)
    m_100g = _by_key(res_100g.items, "100g")

    assert m_100g["sodium"].value_numeric == Decimal("0.7326")
    assert m_100g["sodium"].unit == "g"
    assert m_100g["sodium"].raw_value_text == "732.6"
    assert m_100g["sodium"].raw_unit == "mg"

    assert m_100g["vitamin_b12"].value_numeric == Decimal("0.000002")
    assert m_100g["vitamin_b12"].unit == "g"
    assert m_100g["vitamin_b12"].raw_value_text == "2"
    assert m_100g["vitamin_b12"].raw_unit == "\u00b5g"

    assert m_100g["vitamin_c"].value_numeric == Decimal("0.0500")
    assert m_100g["vitamin_c"].unit == "g"
    assert m_100g["vitamin_c"].raw_value_text == "0.05 g"
    assert m_100g["vitamin_c"].raw_unit == "\u03bcg"

    assert m_100g["calcium"].value_numeric == Decimal("0.1200")
    assert m_100g["calcium"].unit == "g"
    assert m_100g["calcium"].raw_value_text == "0.12 g (_value: 500 mg)"
    assert m_100g["calcium"].raw_unit == "mg"
    _assert_all_invariants(res_100g)

    # 100g + serving coexistence with nutrition_data_per="100g": _value applies only to 100g,
    # never bleeding onto the serving row.
    coexisting = _make_raw_product(
        nutrition_data_per="100g",
        nutriments={
            "sodium_100g": 0.7326,
            "sodium_serving": 0.2198,
            "sodium_value": 732.6,
            "sodium_unit": "mg",
            "vitamin-d_100g": "0.00001",
            "vitamin-d_value": "10",
            "vitamin-d_unit": "mcg",
            "selenium_100g": "0.000055",
            "selenium_value": "55",
            "selenium_unit": "ug",
            "iron_100g": "0.014",
            "iron_value": "14",
            "iron_unit": "MG",
        },
    )
    res_co = normalize_nutrition(coexisting)
    co_100g = _by_key(res_co.items, "100g")
    co_srv = _by_key(res_co.items, "serving")
    assert co_100g["sodium"].raw_value_text == "732.6"
    assert co_100g["sodium"].raw_unit == "mg"
    assert co_srv["sodium"].value_numeric == Decimal("0.2198")
    assert co_srv["sodium"].raw_value_text == "0.2198 g"
    assert co_srv["sodium"].raw_unit == "mg"
    assert co_100g["vitamin_d"].raw_value_text == "10"
    assert co_100g["vitamin_d"].raw_unit == "mcg"
    assert co_100g["selenium"].raw_value_text == "55"
    assert co_100g["selenium"].raw_unit == "ug"
    assert co_100g["iron"].raw_value_text == "14"
    assert co_100g["iron"].raw_unit == "MG"
    _assert_all_invariants(res_co)

    # Serving label_basis applies _value only to the serving row.
    serving_per = _make_raw_product(
        nutrition_data_per="serving",
        nutriments={
            "sodium_serving": 0.2198,
            "sodium_value": 219.8,
            "sodium_unit": "mg",
        },
    )
    res_srv = normalize_nutrition(serving_per)
    m_srv = _by_key(res_srv.items, "serving")
    assert m_srv["sodium"].value_numeric == Decimal("0.2198")
    assert m_srv["sodium"].unit == "g"
    assert m_srv["sodium"].raw_value_text == "219.8"
    assert m_srv["sodium"].raw_unit == "mg"

    # 100ml basis resolves label_basis="100ml" cleanly for sub-gram _value/_unit.
    per_100ml = _make_raw_product(
        nutrition_data_per="100ml",
        nutriments={
            "sodium_100g": 0.05,
            "sodium_value": 50,
            "sodium_unit": "mg",
        },
    )
    res_ml = normalize_nutrition(per_100ml)
    m_ml = _by_key(res_ml.items, "100ml")
    assert m_ml["sodium"].value_numeric == Decimal("0.0500")
    assert m_ml["sodium"].raw_value_text == "50"
    assert m_ml["sodium"].raw_unit == "mg"

    # Unrecognized nutrition_data_per leaves label_basis=None and preserves canonical unit on serving.
    unrecognized_per = _make_raw_product(
        nutrition_data_per="package",
        nutriments={
            "sodium_serving": 0.2198,
            "sodium_value": 219.8,
            "sodium_unit": "mg",
        },
    )
    res_unrec = normalize_nutrition(unrecognized_per)
    assert "unrecognized_nutrition_data_per:package" in res_unrec.warnings
    assert _by_key(res_unrec.items, "serving")["sodium"].raw_value_text == "0.2198 g"

    # Non-numeric invalid input with sub-gram _unit never gets canonical "g" appended.
    non_numeric_mg = _make_raw_product(
        nutrition_data_per="100g",
        nutriments={
            "sodium_100g": "N/A",
            "sodium_unit": "mg",
        },
    )
    res_na = normalize_nutrition(non_numeric_mg)
    na_sodium = _by_key(res_na.items, "100g")["sodium"]
    assert na_sodium.data_state == "invalid"
    assert na_sodium.notes == "non_numeric_value"
    assert na_sodium.raw_value_text == "N/A"
    assert na_sodium.raw_unit == "mg"

    # Invalid >100g sodium with _unit='mg' stays rejected and exposes canonical _100g grams.
    invalid_mg = _make_raw_product(
        nutrition_data_per="100g",
        nutriments={
            "sodium_100g": 732.6,
            "sodium_value": 732.6,
            "sodium_unit": "mg",
        },
    )
    res_inv = normalize_nutrition(invalid_mg)
    inv_sodium = _by_key(res_inv.items, "100g")["sodium"]
    assert inv_sodium.data_state == "invalid"
    assert inv_sodium.notes == "exceeds_100g_physical_limit"
    assert inv_sodium.value_numeric is None
    assert inv_sodium.raw_value_text == "732.6 g (_value: 732.6 mg)"
    assert inv_sodium.raw_unit == "mg"
    _assert_all_invariants(res_inv)
