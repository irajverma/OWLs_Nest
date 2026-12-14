"""Tests for taxonomy routing, exact matching, source attribution, and exclusion precedence."""

from __future__ import annotations

from decimal import Decimal
from typing import Any

from app.services.normalization_types import NormalizedNutritionItem, NormalizedProduct
from app.services.nutrition_processor import (
    _BASIS_ORDER,
    _NON_MASS_OFF_NUTRIENTS,
    _SUPPORTED_MASS_MICRONUTRIENTS,
    CORE_NUTRIENT_KEYS,
)
from app.services.scoring import build_scoring_input, evaluate_score
from app.services.scoring.types import (
    ALLOWED_NUTRITION_BASES,
    SUPPORTED_CANONICAL_NUTRIENT_KEYS,
)


def _solid_items() -> tuple[NormalizedNutritionItem, ...]:
    return (
        NormalizedNutritionItem("energy_kj", "100g", Decimal("1000"), "kJ", "known", "inferred"),
        NormalizedNutritionItem("saturated_fat", "100g", Decimal("1.0"), "g", "known", "inferred"),
        NormalizedNutritionItem("added_sugars", "100g", Decimal("2.0"), "g", "known", "inferred"),
        NormalizedNutritionItem("sodium", "100g", Decimal("0.1"), "g", "known", "inferred"),
        NormalizedNutritionItem("fiber", "100g", Decimal("5.0"), "g", "known", "inferred"),
        NormalizedNutritionItem("proteins", "100g", Decimal("9.0"), "g", "known", "inferred"),
    )


def _prod(items: tuple[NormalizedNutritionItem, ...] | None = None) -> NormalizedProduct:
    return NormalizedProduct(
        gtin14="03017620422003",
        barcode="3017620422003",
        barcode_format="EAN_13",
        source_product_id="3017620422003",
        source_api_version="v3.6",
        source_schema_version=1004,
        nutrition_facts=_solid_items() if items is None else items,
    )


def _raw(categories_tags: Any, tags_sources: Any) -> dict[str, Any]:
    return {
        "product": {
            "product_type": "food",
            "schema_version": 1004,
            "categories_tags": categories_tags,
            "tags_sources": tags_sources,
            "nutriments": {},
        }
    }


def test_exclusion_precedence_over_allowlist_and_malformed_sibling_buckets() -> None:
    raw = _raw(
        ["en:breads"],
        {"categories": {"user": {"tags": ["en:ice-creams", 123]}, "ml": "corrupt"}},
    )
    res = evaluate_score(build_scoring_input(_prod(), raw_payload=raw))
    assert res.scoreable is False
    assert res.withholding_reason == "out_of_profile_coverage"


def test_exclusion_trapped_in_unreadable_malformed_bucket_fails_as_ambiguous() -> None:
    raw = _raw(["en:breads"], {"categories": {"": {"tags": ["en:ice-creams"]}}})
    res = evaluate_score(build_scoring_input(_prod(), raw_payload=raw))
    assert res.scoreable is False
    assert res.withholding_reason == "ambiguous_category"


def test_broad_parents_and_unlisted_child_tags_fail_closed() -> None:
    for tags in (["en:foods", "en:snacks"], ["en:sourdough-breads"]):
        raw = _raw(tags, {"categories": {"user": {"tags": tags}}})
        res = evaluate_score(build_scoring_input(_prod(), raw_payload=raw))
        assert res.scoreable is False
        assert res.withholding_reason == "ambiguous_category"


def test_corroboration_vs_unknown_source_and_exact_lowercase_source_keys() -> None:
    # Accepted + inferred corroboration passes
    raw_ok = _raw(
        ["en:breads"],
        {"categories": {"user": {"tags": ["en:breads"]}, "rules": {"tags": ["en:breads"]}}},
    )
    si_ok = build_scoring_input(_prod(), raw_payload=raw_ok)
    assert si_ok.category_provenance == "attributed_accepted"
    assert evaluate_score(si_ok).scoreable is True

    # Whitespace-padded, case-variant, manufacturer, or packaging-only fail closed
    for bad_ts in (
        None,
        "not_a_mapping",
        {},
        {"categories": "not_a_mapping"},
        {"categories": {}},
        {"categories": {"user": "not_a_mapping"}},
        {"categories": {"user": {"tags": "not_a_list"}}},
        {"categories": {"user": {"tags": []}}},
        {"categories": {"packaging": {"tags": ["en:breads"]}}},
        {"categories": {"manufacturer": {"tags": ["en:breads"]}, "user": {"tags": ["en:breads"]}}},
        {"categories": {" user ": {"tags": ["en:breads"]}}},
        {"categories": {"User": {"tags": ["en:breads"]}}},
        {"categories": {"user": {"tags": ["en:breads"]}, "packager": {"tags": ["en:sodas"]}}},
    ):
        res = evaluate_score(build_scoring_input(_prod(), raw_payload=_raw(["en:breads"], bad_ts)))
        assert res.scoreable is False
        assert res.withholding_reason == "ambiguous_category"


def test_gate_3_step_5_zero_rows_on_active_basis_vs_gate_4e() -> None:
    # Beverage profile with 100g-only rows -> Gate 3 ambiguous_category
    raw_bev = _raw(["en:sodas"], {"categories": {"user": {"tags": ["en:sodas"]}}})
    res_g3 = evaluate_score(build_scoring_input(_prod(), raw_payload=raw_bev))
    assert res_g3.withholding_reason == "ambiguous_category"
    assert res_g3.missing_inputs == ()

    # Beverage profile with 1 row on 100ml and missing added_sugars -> Gate 4e
    bev_partial = (
        NormalizedNutritionItem("energy_kj", "100ml", Decimal("180"), "kJ", "known", "inferred"),
    )
    res_g4e = evaluate_score(build_scoring_input(_prod(bev_partial), raw_payload=raw_bev))
    assert res_g4e.withholding_reason == "missing_required_negative_nutrient"
    assert "100ml:saturated_fat" in res_g4e.missing_inputs


def test_m3_v1_pinned_constants_match_m1_parity() -> None:
    """Detect any drift between M1 nutrition_processor constants and pinned M3 v1 constants."""
    m1_keys = (
        frozenset(CORE_NUTRIENT_KEYS)
        | frozenset(_SUPPORTED_MASS_MICRONUTRIENTS)
        | frozenset(_NON_MASS_OFF_NUTRIENTS)
    )
    assert m1_keys == SUPPORTED_CANONICAL_NUTRIENT_KEYS
    assert frozenset(_BASIS_ORDER) == ALLOWED_NUTRITION_BASES
