"""Generalization, hierarchical OFF taxonomy, unit normalization, and N=160 corpus tests for v3.0.0."""

from __future__ import annotations

import json
from dataclasses import replace
from decimal import Decimal
from pathlib import Path
from typing import TYPE_CHECKING, Any

from app.integrations.open_food_facts.bounded_json import parse_bounded_json_text
from app.integrations.open_food_facts.exceptions import OFFIntegrationError
from app.integrations.open_food_facts.mapper import (
    map_off_product_response,
    map_off_v36_product_response,
)
from app.services.barcode import BarcodeValidationError, to_gtin14
from app.services.normalisation import normalize_product
from app.services.scoring.adapter_v3 import build_scoring_input_v3
from app.services.scoring.dispatcher import evaluate_v3_score
from app.services.scoring.registry_v3 import DEFAULT_CATEGORY_REGISTRY_V3
from app.services.scoring.v3 import ScoreEngineV3

if TYPE_CHECKING:
    from app.services.scoring.types import ScoringOutcomeV3

CORPUS_FIXTURE_PATH = (
    Path(__file__).resolve().parent / "fixtures" / "off_catalogue_corpus_v3" / "corpus_160.json"
)

PRODUCTION_BENCHMARK_BARCODES: frozenset[str] = frozenset(
    {
        "8901058003017",
        "8901725121549",
        "8901491103046",
        "5000112637939",
        "3017620422003",
        "8901063093430",
        "8901063142121",
        "89080795",
        "8901058001150",
        "8901063010123",
        "8901058852498",
        "8901491502054",
        "8906010501207",
    }
)


def _ean13(seed: int) -> str:
    """Build a valid 13-digit GS1 EAN-13 barcode with correct check digit."""
    base = f"390{seed:09d}"[-12:]
    total = sum(int(d) * (3 if i % 2 else 1) for i, d in enumerate(base))
    check = (10 - (total % 10)) % 10
    return f"{base}{check}"


def _v36_payload(
    *,
    code: str | int = 1,
    product_name: str = "Test Product",
    categories_tags: list[str] | None = None,
    ts_cats: dict[str, dict[str, list[str]]] | None = None,
    additives_tags: list[str] | None = None,
    per: str = "100g",
    agg_nutrients: dict[str, dict[str, Any]] | None = None,
    input_sets: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    raw_code = str(code)
    try:
        to_gtin14(raw_code)
        barcode = raw_code
    except BarcodeValidationError:
        barcode = _ean13(int(raw_code[-9:]))
    product: dict[str, Any] = {
        "code": barcode,
        "product_name": product_name,
        "product_type": "food",
        "schema_version": 1004,
        "additives_tags": additives_tags or [],
        "last_modified_t": 1798000000,
    }
    if categories_tags is not None:
        product["categories_tags"] = categories_tags
    if ts_cats is not None:
        product["tags_sources"] = {"categories": ts_cats}
    if agg_nutrients is not None or input_sets is not None:
        normalized_agg = {
            k: {"source_per": per, **v} if "source_per" not in v else v
            for k, v in (agg_nutrients or {}).items()
        }
        product["nutrition"] = {
            "per": per,
            "aggregated_set": {
                "per": per,
                "preparation": "as_sold",
                "nutrients": normalized_agg,
            },
            "input_sets": input_sets or [],
        }
    return {"code": barcode, "status": "success", "product": product}


def _pack_set(
    nutrients: dict[str, tuple[str, str]],
    *,
    source: str = "packaging",
    per: str = "100g",
    per_quantity: str | None = None,
    per_unit: str | None = None,
    preparation: str = "as_sold",
) -> dict[str, Any]:
    iset: dict[str, Any] = {
        "source": source,
        "per": per,
        "preparation": preparation,
        "nutrients": {
            k: {"value": v, "unit": u, "source": source} for k, (v, u) in nutrients.items()
        },
    }
    if per_quantity is not None:
        iset["per_quantity"] = per_quantity
    if per_unit is not None:
        iset["per_unit"] = per_unit
    return iset


def _prepare_raw_for_mapper(raw_payload: dict[str, Any]) -> tuple[str, dict[str, Any]]:
    payload = dict(raw_payload)
    payload["status"] = "success"
    prod = dict(payload.get("product") or {})
    code = str(payload.get("code") or prod.get("code") or "")
    prod["code"] = code
    if not prod.get("product_type"):
        prod["product_type"] = "food"
    payload["product"] = prod
    payload["code"] = code
    return code, payload


def _eval_raw(raw_payload: dict[str, Any], *, api_ver: str = "v3.6") -> ScoringOutcomeV3:
    code, prepared = _prepare_raw_for_mapper(raw_payload)
    raw_bytes = json.dumps(prepared).encode("utf-8")
    expected_gtin14 = to_gtin14(code)
    if api_ver == "v3.6":
        fetched = map_off_v36_product_response(
            raw_body=raw_bytes,
            http_status=200,
            expected_gtin14=expected_gtin14,
        )
        parsed = parse_bounded_json_text(
            raw_bytes.decode("utf-8"),
            parse_float="decimal",
            reject_duplicate_keys=True,
            require_object_root=True,
        )
    else:
        fetched = map_off_product_response(
            raw_body=raw_bytes,
            http_status=200,
            expected_gtin14=expected_gtin14,
        )
        parsed = prepared
    normalized = normalize_product(fetched)
    return evaluate_v3_score(normalized, raw_payload=parsed)


def _to_scoring_input_and_eval(
    raw_payload: dict[str, Any], *, api_ver: str
) -> tuple[Any, ScoringOutcomeV3]:
    code, prepared = _prepare_raw_for_mapper(raw_payload)
    raw_bytes = json.dumps(prepared).encode("utf-8")
    expected_gtin14 = to_gtin14(code)
    if api_ver == "v3.6":
        fetched = map_off_v36_product_response(
            raw_body=raw_bytes,
            http_status=200,
            expected_gtin14=expected_gtin14,
        )
        parsed = parse_bounded_json_text(
            raw_bytes.decode("utf-8"),
            parse_float="decimal",
            reject_duplicate_keys=True,
            require_object_root=True,
        )
    else:
        fetched = map_off_product_response(
            raw_body=raw_bytes,
            http_status=200,
            expected_gtin14=expected_gtin14,
        )
        parsed = prepared
    normalized = normalize_product(fetched)
    s_in = build_scoring_input_v3(
        normalized,
        raw_payload=parsed,
        registry=DEFAULT_CATEGORY_REGISTRY_V3,
    )
    return s_in, ScoreEngineV3(registry=DEFAULT_CATEGORY_REGISTRY_V3).evaluate_score(s_in)


def test_hierarchical_off_taxonomy_generalization_and_precedence() -> None:
    """Arbitrary OFF leaf/foreign tags resolve via ancestor closure while honoring vetoes & deferrals."""
    # 1. Foreign-language / unenumerated bread child (fr:pains-de-tradition-francaise) resolves to breads!
    sourdough = _eval_raw(
        _v36_payload(
            code="3000000000001",
            categories_tags=["fr:pains-de-tradition-francaise"],
            ts_cats={"packaging": {"tags": ["fr:pains-de-tradition-francaise"]}},
            agg_nutrients={
                "energy-kj": {"value": "1050", "unit": "kJ", "source": "packaging"},
                "saturated-fat": {"value": "0.3", "unit": "g", "source": "packaging"},
                "sugars": {"value": "2.1", "unit": "g", "source": "packaging"},
                "sodium": {"value": "0.45", "unit": "g", "source": "packaging"},
                "fiber": {"value": "4.2", "unit": "g", "source": "packaging"},
                "proteins": {"value": "8.5", "unit": "g", "source": "packaging"},
            },
            input_sets=[
                _pack_set(
                    {
                        "energy-kj": ("1050", "kJ"),
                        "saturated-fat": ("0.3", "g"),
                        "sugars": ("2.1", "g"),
                        "sodium": ("0.45", "g"),
                        "fiber": ("4.2", "g"),
                        "proteins": ("8.5", "g"),
                    }
                )
            ],
        )
    )
    assert sourdough.result.scoreable is True
    assert sourdough.result.category_id == "provisional_staple_solids_100g"

    # 2. Legumes (en:cooked-lentils has BOTH en:legumes and en:seeds in OFF graph) stay in staples, NOT trapped by oilseeds!
    lentils = _eval_raw(
        _v36_payload(
            code="3000000000002",
            categories_tags=["en:cooked-lentils"],
            ts_cats={"packaging": {"tags": ["en:cooked-lentils"]}},
            agg_nutrients={
                "energy-kj": {"value": "460", "unit": "kJ", "source": "packaging"},
                "saturated-fat": {"value": "0.1", "unit": "g", "source": "packaging"},
                "sugars": {"value": "0.8", "unit": "g", "source": "packaging"},
                "sodium": {"value": "0.02", "unit": "g", "source": "packaging"},
                "fiber": {"value": "7.9", "unit": "g", "source": "packaging"},
                "proteins": {"value": "9.0", "unit": "g", "source": "packaging"},
            },
            input_sets=[
                _pack_set(
                    {
                        "energy-kj": ("460", "kJ"),
                        "saturated-fat": ("0.1", "g"),
                        "sugars": ("0.8", "g"),
                        "sodium": ("0.02", "g"),
                        "fiber": ("7.9", "g"),
                        "proteins": ("9.0", "g"),
                    }
                )
            ],
        )
    )
    assert lentils.result.scoreable is True
    assert lentils.result.category_id == "provisional_staple_solids_100g"

    # 3. Oat milk (en:oat-based-drinks inherits en:plant-based-milk-alternatives) routes to plant milk!
    oat_milk = _eval_raw(
        _v36_payload(
            code="3000000000003",
            categories_tags=["en:oat-based-drinks"],
            ts_cats={"packaging": {"tags": ["en:oat-based-drinks"]}},
            agg_nutrients={
                "energy-kj": {"value": "190", "unit": "kJ", "source": "packaging"},
                "saturated-fat": {"value": "0.2", "unit": "g", "source": "packaging"},
                "sugars": {"value": "3.2", "unit": "g", "source": "packaging"},
                "sodium": {"value": "0.04", "unit": "g", "source": "packaging"},
            },
            input_sets=[
                _pack_set(
                    {
                        "energy-kj": ("190", "kJ"),
                        "saturated-fat": ("0.2", "g"),
                        "sugars": ("3.2", "g"),
                        "sodium": ("0.04", "g"),
                    }
                )
            ],
        )
    )
    assert oat_milk.result.scoreable is True
    assert oat_milk.result.category_id == "provisional_plant_milks_100ml"
    assert oat_milk.result.engine_family == "dairy_plant_milk"

    # 4. Cheese spread routes to cheese_100g (withholds if missing mandatory saturated_fat & sodium)
    cheese_spread = _eval_raw(
        _v36_payload(
            code="3000000000004",
            categories_tags=["en:cheese-spreads"],
            ts_cats={"packaging": {"tags": ["en:cheese-spreads"]}},
            agg_nutrients={"energy-kj": {"value": "900", "unit": "kJ", "source": "packaging"}},
            input_sets=[_pack_set({"energy-kj": ("900", "kJ")})],
        )
    )
    assert cheese_spread.result.scoreable is False
    assert cheese_spread.result.category_id == "provisional_cheeses_100g"
    assert cheese_spread.result.withholding_reason == "missing_mandatory_category_nutrient"

    # 5. Peanut butter routes to nuts_seeds_and_butters_100g (withholds when mandatory fats/salt missing)
    pb = _eval_raw(
        _v36_payload(
            code="3000000000005",
            categories_tags=["en:peanut-butters"],
            ts_cats={"packaging": {"tags": ["en:peanut-butters"]}},
            agg_nutrients={"energy-kj": {"value": "2460", "unit": "kJ", "source": "packaging"}},
            input_sets=[_pack_set({"energy-kj": ("2460", "kJ")})],
        )
    )
    assert pb.result.scoreable is False
    assert pb.result.category_id == "provisional_nuts_seeds_and_butters_100g"
    assert pb.result.withholding_reason == "missing_mandatory_category_nutrient"

    # 6. Dry cocoa powder requires verified as_prepared data; sparse honey requires sugars too
    cocoa_dry = _eval_raw(
        _v36_payload(
            code="3000000000006",
            categories_tags=["en:cocoa-powders"],
            ts_cats={"packaging": {"tags": ["en:cocoa-powders"]}},
            agg_nutrients={"energy-kj": {"value": "1200", "unit": "kJ", "source": "packaging"}},
            input_sets=[_pack_set({"energy-kj": ("1200", "kJ")})],
        )
    )
    assert cocoa_dry.result.scoreable is False
    assert cocoa_dry.result.withholding_reason == "unsupported_nutrition_preparation"

    sparse_honey = _eval_raw(
        _v36_payload(
            code="3000000000007",
            categories_tags=["en:honeys"],
            ts_cats={"packaging": {"tags": ["en:honeys"]}},
            agg_nutrients={"energy-kj": {"value": "1200", "unit": "kJ", "source": "packaging"}},
            input_sets=[_pack_set({"energy-kj": ("1200", "kJ")})],
        )
    )
    assert sparse_honey.result.scoreable is False
    assert sparse_honey.result.category_id == "provisional_culinary_sweeteners_100g"
    assert sparse_honey.result.withholding_reason == "missing_mandatory_category_nutrient"

    # 7. Soy-milk yogurt (en:soy-milk-yogurts -> en:non-dairy-yogurts) scores under yogurts, never blocked by dairies!
    soy_yogurt = _eval_raw(
        _v36_payload(
            code="3000000000008",
            categories_tags=["en:soy-milk-yogurts"],
            ts_cats={"packaging": {"tags": ["en:soy-milk-yogurts"]}},
            agg_nutrients={
                "energy-kj": {"value": "210", "unit": "kJ", "source": "packaging"},
                "saturated-fat": {"value": "0.3", "unit": "g", "source": "packaging"},
                "sugars": {"value": "2.2", "unit": "g", "source": "packaging"},
                "sodium": {"value": "0.05", "unit": "g", "source": "packaging"},
                "proteins": {"value": "4.0", "unit": "g", "source": "packaging"},
            },
            input_sets=[
                _pack_set(
                    {
                        "energy-kj": ("210", "kJ"),
                        "saturated-fat": ("0.3", "g"),
                        "sugars": ("2.2", "g"),
                        "sodium": ("0.05", "g"),
                        "proteins": ("4.0", "g"),
                    }
                )
            ],
        )
    )
    assert soy_yogurt.result.scoreable is True
    assert soy_yogurt.result.category_id == "provisional_yogurts_100g"

    # 8. Diet soda child (en:diet-sodas) routes to beverage NNS scoring (or insufficient if < 3 dims)
    diet_soda = _eval_raw(
        _v36_payload(
            code="3000000000009",
            per="100ml",
            categories_tags=["en:diet-sodas"],
            ts_cats={"packaging": {"tags": ["en:diet-sodas"]}},
            agg_nutrients={
                "energy-kj": {"value": "2", "unit": "kJ", "source": "packaging"},
                "sugars": {"value": "0", "unit": "g", "source": "packaging"},
                "sodium": {"value": "0.01", "unit": "g", "source": "packaging"},
            },
            input_sets=[
                _pack_set(
                    {"energy-kj": ("2", "kJ"), "sugars": ("0", "g"), "sodium": ("0.01", "g")},
                    per="100ml",
                )
            ],
        )
    )
    assert diet_soda.result.scoreable is True
    assert "nns_penalty_applied" in diet_soda.result.warnings
    assert diet_soda.result.score is not None and diet_soda.result.score < Decimal("80.00")

    # 9. Product name NEVER induces food classification when categories_tags missing or broad-only (`en:food`, `en:snacks`)
    for code, cats in (
        ("3000000000010", None),
        ("3000000000011", ["en:food"]),
        ("3000000000012", ["en:snacks"]),
    ):
        unnamed = _eval_raw(
            _v36_payload(
                code=code,
                product_name="Healthy Wholegrain Oats Breakfast Cereal",
                categories_tags=cats,
                agg_nutrients={"energy-kj": {"value": "1500", "unit": "kJ", "source": "packaging"}},
                input_sets=[_pack_set({"energy-kj": ("1500", "kJ")})],
            )
        )
        assert unnamed.result.scoreable is False
        assert unnamed.result.withholding_reason == "insufficient_classification_evidence"

    # 10. Rules/ML category provenance cannot promote active Wave-1 tags
    rules_only = _eval_raw(
        _v36_payload(
            code="3000000000013",
            categories_tags=["en:pastas"],
            ts_cats={"rules": {"tags": ["en:pastas"]}},
            agg_nutrients={"energy-kj": {"value": "1400", "unit": "kJ", "source": "packaging"}},
            input_sets=[_pack_set({"energy-kj": ("1400", "kJ")})],
        )
    )
    assert rules_only.result.scoreable is False
    assert rules_only.result.withholding_reason == "out_of_profile_coverage"


def test_serving_unit_normalization_and_multi_set_conflict_protection() -> None:
    """Physical SI/oz servings convert accurately; household units and multi-set conflicts fail closed."""
    base_nutr_100g = {
        "energy-kcal": ("450", "kcal"),
        "saturated-fat": ("6.0", "g"),
        "added-sugars": ("18.0", "g"),
        "sodium": ("0.25", "g"),
        "fiber": ("3.0", "g"),
        "proteins": ("6.5", "g"),
    }
    direct_res = _eval_raw(
        _v36_payload(
            code="3100000000001",
            categories_tags=["en:biscuits"],
            ts_cats={"packaging": {"tags": ["en:biscuits"]}},
            agg_nutrients={
                k: {"value": v, "unit": u, "source": "packaging"}
                for k, (v, u) in base_nutr_100g.items()
            },
            input_sets=[_pack_set(base_nutr_100g, per="100g")],
        )
    )
    serving_50g_as_kg = _eval_raw(
        _v36_payload(
            code="3100000000002",
            categories_tags=["en:biscuits"],
            ts_cats={"packaging": {"tags": ["en:biscuits"]}},
            agg_nutrients={},
            input_sets=[
                _pack_set(
                    {
                        "energy-kcal": ("225", "kcal"),
                        "saturated-fat": ("3.0", "g"),
                        "added-sugars": ("9.0", "g"),
                        "sodium": ("0.125", "g"),
                        "fiber": ("1.5", "g"),
                        "proteins": ("3.25", "g"),
                    },
                    per="serving",
                    per_quantity="0.05",
                    per_unit="kg",
                )
            ],
        )
    )
    assert direct_res.result.scoreable is True
    assert serving_50g_as_kg.result.scoreable is True
    assert serving_50g_as_kg.result.score == direct_res.result.score

    # 33 cl canned soda -> 100ml beverage equivalent
    soda_cl = _eval_raw(
        _v36_payload(
            code="3100000000003",
            per="100ml",
            categories_tags=["en:sodas"],
            ts_cats={"packaging": {"tags": ["en:sodas"]}},
            agg_nutrients={},
            input_sets=[
                _pack_set(
                    {
                        "energy-kcal": ("138.6", "kcal"),
                        "saturated-fat": ("0", "g"),
                        "sugars": ("34.98", "g"),
                        "salt": ("0.0825", "g"),
                    },
                    per="serving",
                    per_quantity="33",
                    per_unit="cl",
                )
            ],
        )
    )
    assert soda_cl.result.scoreable is True
    assert soda_cl.result.basis == "100ml"

    # Household unit "slice" or cross-basis "ml" for solid bread fails closed
    for code, p_unit in (("3100000000004", "slice"), ("3100000000005", "ml")):
        bad_unit = _eval_raw(
            _v36_payload(
                code=code,
                categories_tags=["en:breads"],
                ts_cats={"packaging": {"tags": ["en:breads"]}},
                agg_nutrients={},
                input_sets=[
                    _pack_set(
                        {"energy-kcal": ("90", "kcal"), "sodium": ("0.15", "g")},
                        per="serving",
                        per_quantity="1",
                        per_unit=p_unit,
                    )
                ],
            )
        )
        assert bad_unit.result.scoreable is False
        assert bad_unit.result.withholding_reason == "mismatched_nutrient_basis"

    # Multi-input-set conflict (packaging vs manufacturer disagree materially on sodium) fails closed
    conflict_sets = _eval_raw(
        _v36_payload(
            code="3100000000006",
            categories_tags=["en:pastas"],
            ts_cats={"packaging": {"tags": ["en:pastas"]}},
            agg_nutrients={
                "energy-kj": {"value": "1450", "unit": "kJ", "source": "packaging"},
                "saturated-fat": {"value": "1.0", "unit": "g", "source": "packaging"},
                "sodium": {"value": "0.80", "unit": "g", "source": "packaging"},
            },
            input_sets=[
                _pack_set(
                    {
                        "energy-kj": ("1450", "kJ"),
                        "saturated-fat": ("1.0", "g"),
                        "sodium": ("0.80", "g"),
                    },
                    source="packaging",
                ),
                _pack_set(
                    {
                        "energy-kj": ("1450", "kJ"),
                        "saturated-fat": ("1.0", "g"),
                        "sodium": ("0.05", "g"),
                    },
                    source="manufacturer",
                ),
            ],
        )
    )
    assert conflict_sets.result.scoreable is False
    assert conflict_sets.result.withholding_reason == "conflicting_nutrition_data"


def test_refined_atwater_tolerates_high_fiber_and_polyols_while_catching_errors() -> None:
    """High-fiber / polyol bars score cleanly without false Atwater conflict; impossible labels fail."""
    high_fiber = _eval_raw(
        _v36_payload(
            code="3200000000001",
            categories_tags=["en:breakfast-cereals"],
            ts_cats={"packaging": {"tags": ["en:breakfast-cereals"]}},
            agg_nutrients={
                "energy-kcal": {"value": "240", "unit": "kcal", "source": "packaging"},
                "fat": {"value": "6.0", "unit": "g", "source": "packaging"},
                "carbohydrates": {"value": "48.0", "unit": "g", "source": "packaging"},
                "fiber": {"value": "28.0", "unit": "g", "source": "packaging"},
                "saturated-fat": {"value": "1.0", "unit": "g", "source": "packaging"},
                "sugars": {"value": "4.0", "unit": "g", "source": "packaging"},
                "sodium": {"value": "0.15", "unit": "g", "source": "packaging"},
                "proteins": {"value": "14.0", "unit": "g", "source": "packaging"},
            },
            input_sets=[
                _pack_set(
                    {
                        "energy-kcal": ("240", "kcal"),
                        "fat": ("6.0", "g"),
                        "carbohydrates": ("48.0", "g"),
                        "fiber": ("28.0", "g"),
                        "saturated-fat": ("1.0", "g"),
                        "sugars": ("4.0", "g"),
                        "sodium": ("0.15", "g"),
                        "proteins": ("14.0", "g"),
                    }
                )
            ],
        )
    )
    assert high_fiber.result.scoreable is True

    polyol_candy = _eval_raw(
        _v36_payload(
            code="3200000000002",
            categories_tags=["en:candies"],
            ts_cats={"packaging": {"tags": ["en:candies"]}},
            agg_nutrients={
                "energy-kcal": {"value": "230", "unit": "kcal", "source": "packaging"},
                "fat": {"value": "2.0", "unit": "g", "source": "packaging"},
                "carbohydrates": {"value": "70.0", "unit": "g", "source": "packaging"},
                "polyols": {"value": "60.0", "unit": "g", "source": "packaging"},
                "saturated-fat": {"value": "1.2", "unit": "g", "source": "packaging"},
                "sugars": {"value": "0.5", "unit": "g", "source": "packaging"},
                "sodium": {"value": "0.05", "unit": "g", "source": "packaging"},
                "proteins": {"value": "1.0", "unit": "g", "source": "packaging"},
            },
            input_sets=[
                _pack_set(
                    {
                        "energy-kcal": ("230", "kcal"),
                        "fat": ("2.0", "g"),
                        "carbohydrates": ("70.0", "g"),
                        "saturated-fat": ("1.2", "g"),
                        "sugars": ("0.5", "g"),
                        "sodium": ("0.05", "g"),
                        "proteins": ("1.0", "g"),
                    }
                )
            ],
        )
    )
    assert polyol_candy.result.scoreable is True

    over_kcal = _eval_raw(
        _v36_payload(
            code="3200000000003",
            categories_tags=["en:biscuits"],
            ts_cats={"packaging": {"tags": ["en:biscuits"]}},
            agg_nutrients={
                "energy-kcal": {"value": "1100", "unit": "kcal", "source": "packaging"},
                "saturated-fat": {"value": "5.0", "unit": "g", "source": "packaging"},
                "sugars": {"value": "10.0", "unit": "g", "source": "packaging"},
                "sodium": {"value": "0.2", "unit": "g", "source": "packaging"},
            },
            input_sets=[
                _pack_set(
                    {
                        "energy-kcal": ("1100", "kcal"),
                        "saturated-fat": ("5.0", "g"),
                        "sugars": ("10.0", "g"),
                        "sodium": ("0.2", "g"),
                    }
                )
            ],
        )
    )
    assert over_kcal.result.scoreable is False
    assert over_kcal.result.withholding_reason == "conflicting_nutrition_data"


def test_frozen_off_160_corpus_generalization_and_safety_invariants() -> None:
    """Validate N=160 stratified real OFF v3.6+v3 corpus deterministically without calibration leaks."""
    assert CORPUS_FIXTURE_PATH.exists(), f"Missing frozen OFF corpus: {CORPUS_FIXTURE_PATH}"
    corpus = json.loads(CORPUS_FIXTURE_PATH.read_text(encoding="utf-8"))
    assert len(corpus) == 160

    engine = ScoreEngineV3(registry=DEFAULT_CATEGORY_REGISTRY_V3)
    seen_codes: set[str] = set()
    scoreable_count = 0
    markets_seen: set[str] = set()

    for rec in corpus:
        code = str(rec["code"])
        assert code not in seen_codes
        assert code not in PRODUCTION_BENCHMARK_BARCODES
        seen_codes.add(code)

        raw_payload = rec["raw_payload"]
        api_ver = rec["source_api_version"]
        prod = raw_payload.get("product") or {}
        for c in prod.get("countries_tags") or []:
            markets_seen.add(c)

        try:
            s_in, res = _to_scoring_input_and_eval(raw_payload, api_ver=api_ver)
        except (OFFIntegrationError, BarcodeValidationError):
            # Real OFF catalogue items may use non-GS1 legacy codes or product_type != food
            continue

        assert engine.evaluate_score(s_in) == res

        if res.scoreable:
            scoreable_count += 1
            assert res.score is not None
            assert Decimal("0") <= res.score <= Decimal("100")
            assert res.score_floor is not None and res.score_ceiling is not None
            assert res.score_floor <= res.score <= res.score_ceiling
            if res.grade == "A" and res.category_id != "provisional_plain_drinking_waters_100ml":
                neg_usable = sum(
                    1
                    for dk in ("energy", "saturated_fat", "sugars_metric", "sodium")
                    if res.dimension_breakdown.get(dk)
                    in ("direct_label", "derived_from_label", "proxy_substituted")
                )
                assert neg_usable == 4
        else:
            assert res.score is None
            assert res.withholding_reason is not None

        if res.scoreable and res.dimension_breakdown.get("fiber") in (
            "direct_label",
            "derived_from_label",
            "proxy_substituted",
        ):
            masked_ev = tuple(
                replace(d, status="missing", source_nutrient_key=None, detail="test_mask")
                if d.dimension_key == "fiber"
                else d
                for d in s_in.dimension_evidence
            )
            masked_nutr = tuple(
                replace(n, row_present=False, value=None, data_state=None, unit=None)
                if n.nutrient_key == "fiber"
                else n
                for n in s_in.nutrients
            )
            masked_res = engine.evaluate_score(
                replace(s_in, nutrients=masked_nutr, dimension_evidence=masked_ev)
            )
            if masked_res.scoreable and masked_res.score is not None:
                assert masked_res.score <= res.score  # type: ignore[operator]

    assert scoreable_count >= 25
    assert any("united-states" in m for m in markets_seen)
    assert any("france" in m for m in markets_seen)


def test_stage1_expanded_categories_and_mineral_water_disambiguation() -> None:
    """Verify new Stage 1 siblings, nut-bar exclusion, and Perrier/San Pellegrino disambiguation."""
    # 1. Pastries, viennoiseries, cakes, crepes, cereal bars, fresh vegetables, crispbreads, coconut water
    solid_cases = [
        (
            "3300000000001",
            ["en:viennoiseries", "en:brioches"],
            "provisional_biscuits_and_cookies_100g",
        ),
        ("3300000000002", ["en:cakes"], "provisional_biscuits_and_cookies_100g"),
        ("3300000000003", ["en:crepes-and-pancakes"], "provisional_biscuits_and_cookies_100g"),
        ("3300000000004", ["en:cereal-bars"], "provisional_snack_bars_100g"),
        ("3300000000005", ["en:energy-bars"], "provisional_snack_bars_100g"),
        ("3300000000006", ["en:extruded-crispbreads"], "provisional_staple_solids_100g"),
        ("3300000000007", ["en:fresh-vegetables"], "provisional_staple_solids_100g"),
        ("3300000000008", ["en:candied-fruits"], "provisional_chocolates_and_confectionery_100g"),
    ]
    for code, tags, expected_cat in solid_cases:
        res = _eval_raw(
            _v36_payload(
                code=code,
                categories_tags=tags,
                ts_cats={"packaging": {"tags": tags}},
                agg_nutrients={
                    "energy-kj": {"value": "1200", "unit": "kJ", "source": "packaging"},
                    "saturated-fat": {"value": "2.0", "unit": "g", "source": "packaging"},
                    "added-sugars": {"value": "6.0", "unit": "g", "source": "packaging"},
                    "sodium": {"value": "0.20", "unit": "g", "source": "packaging"},
                    "fiber": {"value": "3.0", "unit": "g", "source": "packaging"},
                    "proteins": {"value": "6.0", "unit": "g", "source": "packaging"},
                },
                input_sets=[
                    _pack_set(
                        {
                            "energy-kj": ("1200", "kJ"),
                            "saturated-fat": ("2.0", "g"),
                            "added-sugars": ("6.0", "g"),
                            "sodium": ("0.20", "g"),
                            "fiber": ("3.0", "g"),
                            "proteins": ("6.0", "g"),
                        }
                    )
                ],
            )
        ).result
        assert res.scoreable is True, (tags, res.withholding_reason)
        assert res.category_id == expected_cat
        assert res.engine_family == "solid_core"
        assert res.scoreability_tier == "reliable"

    # 2. Coconut water routes to juices/fruit beverages (excluding coconut milk)
    coco_water = _eval_raw(
        _v36_payload(
            code="3300000000009",
            per="100ml",
            categories_tags=["en:coconut-waters"],
            ts_cats={"packaging": {"tags": ["en:coconut-waters"]}},
            agg_nutrients={
                "energy-kj": {"value": "80", "unit": "kJ", "source": "packaging"},
                "saturated-fat": {"value": "0", "unit": "g", "source": "packaging"},
                "sugars": {"value": "4.2", "unit": "g", "source": "packaging"},
                "sodium": {"value": "0.03", "unit": "g", "source": "packaging"},
            },
            input_sets=[
                _pack_set(
                    {
                        "energy-kj": ("80", "kJ"),
                        "saturated-fat": ("0", "g"),
                        "sugars": ("4.2", "g"),
                        "sodium": ("0.03", "g"),
                    },
                    per="100ml",
                )
            ],
        )
    ).result
    assert coco_water.scoreable is True
    assert coco_water.category_id == "provisional_fruit_juices_100ml"
    assert coco_water.engine_family == "beverage"

    # 3. Nut bars route cleanly under fats_nuts_seeds (`provisional_nuts_seeds_and_butters_100g`), NOT snack_bars
    for code, tags in (
        ("3300000000010", ["en:bars", "en:nut-bars"]),
        ("3300000000011", ["en:bars", "en:cereal-bars", "en:cereal-bars-with-nuts"]),
    ):
        nut_bar = _eval_raw(
            _v36_payload(
                code=code,
                categories_tags=tags,
                ts_cats={"packaging": {"tags": tags}},
                agg_nutrients={"energy-kj": {"value": "2100", "unit": "kJ", "source": "packaging"}},
                input_sets=[_pack_set({"energy-kj": ("2100", "kJ")})],
            )
        ).result
        assert nut_bar.scoreable is False
        assert nut_bar.category_id == "provisional_nuts_seeds_and_butters_100g"
        assert nut_bar.withholding_reason == "missing_mandatory_category_nutrient"

    # 4. Carbonated mineral waters (Perrier / San Pellegrino OFF tag combination) resolve as water, NOT soda or ambiguous
    perrier_tags = [
        "en:beverages-and-beverages-preparations",
        "en:beverages",
        "en:waters",
        "en:carbonated-drinks",
        "en:spring-waters",
        "en:mineral-waters",
        "en:carbonated-waters",
        "en:carbonated-mineral-waters",
    ]
    perrier = _eval_raw(
        _v36_payload(
            code="3300000000012",
            per="100ml",
            categories_tags=perrier_tags,
            ts_cats={"packaging": {"tags": perrier_tags}},
            agg_nutrients={"sodium": {"value": "0.001", "unit": "g", "source": "packaging"}},
            input_sets=[_pack_set({"sodium": ("0.001", "g")}, per="100ml")],
        )
    ).result
    assert perrier.scoreable is True
    assert perrier.category_id == "provisional_plain_drinking_waters_100ml"
    assert perrier.profile == "plain_drinking_water_100ml"
    assert perrier.score == Decimal("80.00")
    assert perrier.scoreability_tier == "reliable"

    # 5. Flavored sparkling water routes cleanly to beverages (excluded from plain water)
    flav_sparkling = _eval_raw(
        _v36_payload(
            code="3300000000013",
            per="100ml",
            categories_tags=["en:waters", "en:carbonated-waters", "en:flavored-sparkling-waters"],
            ts_cats={
                "packaging": {
                    "tags": ["en:waters", "en:carbonated-waters", "en:flavored-sparkling-waters"]
                }
            },
            agg_nutrients={
                "energy-kj": {"value": "85", "unit": "kJ", "source": "packaging"},
                "sugars": {"value": "4.5", "unit": "g", "source": "packaging"},
                "sodium": {"value": "0.01", "unit": "g", "source": "packaging"},
            },
            input_sets=[
                _pack_set(
                    {
                        "energy-kj": ("85", "kJ"),
                        "sugars": ("4.5", "g"),
                        "sodium": ("0.01", "g"),
                    },
                    per="100ml",
                )
            ],
        )
    ).result
    assert flav_sparkling.scoreable is True
    assert flav_sparkling.category_id == "provisional_non_dairy_beverages_100ml"


def test_physical_boundary_checks_and_zero_macro_bounds() -> None:
    """Enforce sat_fat <= fat and sugars <= carbs with rounding tolerance and safe zero bounds."""
    # 1. Violating sat_fat > fat + tol fails closed
    bad_sat = _eval_raw(
        _v36_payload(
            code="3400000000001",
            categories_tags=["en:biscuits"],
            ts_cats={"packaging": {"tags": ["en:biscuits"]}},
            agg_nutrients={
                "energy-kj": {"value": "1600", "unit": "kJ", "source": "packaging"},
                "fat": {"value": "2.0", "unit": "g", "source": "packaging"},
                "saturated-fat": {"value": "5.0", "unit": "g", "source": "packaging"},
                "sugars": {"value": "15.0", "unit": "g", "source": "packaging"},
                "sodium": {"value": "0.2", "unit": "g", "source": "packaging"},
            },
            input_sets=[
                _pack_set(
                    {
                        "energy-kj": ("1600", "kJ"),
                        "fat": ("2.0", "g"),
                        "saturated-fat": ("5.0", "g"),
                        "sugars": ("15.0", "g"),
                        "sodium": ("0.2", "g"),
                    }
                )
            ],
        )
    ).result
    assert bad_sat.scoreable is False
    assert bad_sat.withholding_reason == "conflicting_nutrition_data"

    # 2. Violating sugars > carbohydrates + tol fails closed
    bad_sug = _eval_raw(
        _v36_payload(
            code="3400000000002",
            categories_tags=["en:biscuits"],
            ts_cats={"packaging": {"tags": ["en:biscuits"]}},
            agg_nutrients={
                "energy-kj": {"value": "1600", "unit": "kJ", "source": "packaging"},
                "carbohydrates": {"value": "10.0", "unit": "g", "source": "packaging"},
                "saturated-fat": {"value": "3.0", "unit": "g", "source": "packaging"},
                "sugars": {"value": "15.0", "unit": "g", "source": "packaging"},
                "sodium": {"value": "0.2", "unit": "g", "source": "packaging"},
            },
            input_sets=[
                _pack_set(
                    {
                        "energy-kj": ("1600", "kJ"),
                        "carbohydrates": ("10.0", "g"),
                        "saturated-fat": ("3.0", "g"),
                        "sugars": ("15.0", "g"),
                        "sodium": ("0.2", "g"),
                    }
                )
            ],
        )
    ).result
    assert bad_sug.scoreable is False
    assert bad_sug.withholding_reason == "conflicting_nutrition_data"

    # 3. Within rounding tolerance (sat=1.2 vs fat=1.0; sug=10.3 vs carbs=10.0) passes cleanly
    tol_ok = _eval_raw(
        _v36_payload(
            code="3400000000003",
            categories_tags=["en:biscuits"],
            ts_cats={"packaging": {"tags": ["en:biscuits"]}},
            agg_nutrients={
                "energy-kj": {"value": "1600", "unit": "kJ", "source": "packaging"},
                "fat": {"value": "1.0", "unit": "g", "source": "packaging"},
                "saturated-fat": {"value": "1.2", "unit": "g", "source": "packaging"},
                "carbohydrates": {"value": "10.0", "unit": "g", "source": "packaging"},
                "sugars": {"value": "10.3", "unit": "g", "source": "packaging"},
                "sodium": {"value": "0.2", "unit": "g", "source": "packaging"},
            },
            input_sets=[
                _pack_set(
                    {
                        "energy-kj": ("1600", "kJ"),
                        "fat": ("1.0", "g"),
                        "saturated-fat": ("1.2", "g"),
                        "carbohydrates": ("10.0", "g"),
                        "sugars": ("10.3", "g"),
                        "sodium": ("0.2", "g"),
                    }
                )
            ],
        )
    ).result
    assert tol_ok.scoreable is True

    # 4. Undeclared saturated_fat with declared fat <= 0.5g safely bounds saturated_fat via derived_from_label
    zero_fat_bound = _eval_raw(
        _v36_payload(
            code="3400000000004",
            categories_tags=["en:pastas"],
            ts_cats={"packaging": {"tags": ["en:pastas"]}},
            agg_nutrients={
                "energy-kj": {"value": "1450", "unit": "kJ", "source": "packaging"},
                "fat": {"value": "0.3", "unit": "g", "source": "packaging"},
                "sodium": {"value": "0.02", "unit": "g", "source": "packaging"},
                "proteins": {"value": "11.0", "unit": "g", "source": "packaging"},
            },
            input_sets=[
                _pack_set(
                    {
                        "energy-kj": ("1450", "kJ"),
                        "fat": ("0.3", "g"),
                        "sodium": ("0.02", "g"),
                        "proteins": ("11.0", "g"),
                    }
                )
            ],
        )
    ).result
    assert zero_fat_bound.scoreable is True
    assert zero_fat_bound.dimension_breakdown["saturated_fat"] == "derived_from_label"


def test_intrinsic_fruit_sugars_and_three_state_scoreability() -> None:
    """Plain fruits/dried fruits exclude intrinsic sugars from added-sugar penalty; 3-state contract works."""
    # Plain raisins (en:dried-fruits): high intrinsic total sugars (59g), NO added_sugars declared
    raisins = _eval_raw(
        _v36_payload(
            code="3500000000001",
            categories_tags=["en:dried-fruits"],
            ts_cats={"packaging": {"tags": ["en:dried-fruits"]}},
            agg_nutrients={
                "energy-kj": {"value": "1250", "unit": "kJ", "source": "packaging"},
                "saturated-fat": {"value": "0.1", "unit": "g", "source": "packaging"},
                "carbohydrates": {"value": "79.0", "unit": "g", "source": "packaging"},
                "sugars": {"value": "59.0", "unit": "g", "source": "packaging"},
                "sodium": {"value": "0.01", "unit": "g", "source": "packaging"},
                "fiber": {"value": "3.7", "unit": "g", "source": "packaging"},
                "proteins": {"value": "3.1", "unit": "g", "source": "packaging"},
            },
            input_sets=[
                _pack_set(
                    {
                        "energy-kj": ("1250", "kJ"),
                        "saturated-fat": ("0.1", "g"),
                        "carbohydrates": ("79.0", "g"),
                        "sugars": ("59.0", "g"),
                        "sodium": ("0.01", "g"),
                        "fiber": ("3.7", "g"),
                        "proteins": ("3.1", "g"),
                    }
                )
            ],
        )
    ).result
    assert raisins.scoreable is True
    assert raisins.profile == "produce_fruit_solids_100g"
    assert raisins.engine_family == "solid_core"
    assert raisins.sugar_basis == "intrinsic_fruit_sugars"
    assert "sugars_metric" not in raisins.dimension_breakdown
    assert len(raisins.dimension_breakdown) == raisins.total_dimensions_count == 5
    assert raisins.scoreability_tier == "partial"
    assert "intrinsic_fruit_sugars_excluded" in raisins.warnings
    assert raisins.score >= Decimal("75.00")

    # Same fruit category WITH explicit added_sugars IS scored strictly as added_sugars
    sweetened_compote = _eval_raw(
        _v36_payload(
            code="3500000000002",
            categories_tags=["en:compotes"],
            ts_cats={"packaging": {"tags": ["en:compotes"]}},
            agg_nutrients={
                "energy-kj": {"value": "420", "unit": "kJ", "source": "packaging"},
                "saturated-fat": {"value": "0.1", "unit": "g", "source": "packaging"},
                "sugars": {"value": "22.0", "unit": "g", "source": "packaging"},
                "added-sugars": {"value": "12.0", "unit": "g", "source": "packaging"},
                "sodium": {"value": "0.01", "unit": "g", "source": "packaging"},
                "fiber": {"value": "1.5", "unit": "g", "source": "packaging"},
                "proteins": {"value": "0.4", "unit": "g", "source": "packaging"},
            },
            input_sets=[
                _pack_set(
                    {
                        "energy-kj": ("420", "kJ"),
                        "saturated-fat": ("0.1", "g"),
                        "sugars": ("22.0", "g"),
                        "added-sugars": ("12.0", "g"),
                        "sodium": ("0.01", "g"),
                        "fiber": ("1.5", "g"),
                        "proteins": ("0.4", "g"),
                    }
                )
            ],
        )
    ).result
    assert sweetened_compote.scoreable is True
    assert sweetened_compote.sugar_basis == "added_sugars"
    assert sweetened_compote.scoreability_tier == "reliable"

    # Extended nutrient projection check (fat, carbs, polyols, trans_fat, calcium preserved on ScoringInputV3)
    s_in, _ = _to_scoring_input_and_eval(
        _v36_payload(
            code="3500000000003",
            categories_tags=["en:cereal-bars"],
            ts_cats={"packaging": {"tags": ["en:cereal-bars"]}},
            agg_nutrients={
                "energy-kj": {"value": "1600", "unit": "kJ", "source": "packaging"},
                "fat": {"value": "9.0", "unit": "g", "source": "packaging"},
                "saturated-fat": {"value": "3.0", "unit": "g", "source": "packaging"},
                "carbohydrates": {"value": "60.0", "unit": "g", "source": "packaging"},
                "sugars": {"value": "18.0", "unit": "g", "source": "packaging"},
                "sodium": {"value": "0.2", "unit": "g", "source": "packaging"},
                "trans-fat": {"value": "0.0", "unit": "g", "source": "packaging"},
                "calcium": {"value": "0.12", "unit": "g", "source": "packaging"},
            },
            input_sets=[
                _pack_set(
                    {
                        "energy-kj": ("1600", "kJ"),
                        "fat": ("9.0", "g"),
                        "saturated-fat": ("3.0", "g"),
                        "carbohydrates": ("60.0", "g"),
                        "sugars": ("18.0", "g"),
                        "sodium": ("0.2", "g"),
                    }
                )
            ],
        ),
        api_ver="v3.6",
    )
    keys_projected = {n.nutrient_key for n in s_in.nutrients}
    assert {"fat", "carbohydrates", "trans_fat", "calcium", "lactose", "polyols"} <= keys_projected


def test_remediation_coconut_water_and_wasa_crispbread_routing() -> None:
    """Verify real OFF Coconut Water (0898999000503) and Wasa (7300400481588) fixes."""
    # 1. Coconut water carrying OFF en:fruits + en:coconut-waters resolves ONLY to fruit_juices_100ml
    coco_tags = [
        "en:beverages-and-beverages-preparations",
        "en:plant-based-foods-and-beverages",
        "en:beverages",
        "en:plant-based-foods",
        "en:fruit-based-foods-and-beverages",
        "en:fruits-and-vegetables-based-foods",
        "en:fruit-based-foods",
        "en:fruits",
        "en:plant-based-beverages",
        "en:fruit-based-beverages",
        "en:coconuts-and-their-products",
        "en:coconut-waters",
    ]
    coco = _eval_raw(
        _v36_payload(
            code="0898999000503",
            per="100ml",
            categories_tags=coco_tags,
            ts_cats={"packaging": {"tags": coco_tags}},
            agg_nutrients={
                "energy-kj": {"value": "80", "unit": "kJ", "source": "packaging"},
                "saturated-fat": {"value": "0", "unit": "g", "source": "packaging"},
                "sugars": {"value": "4.2", "unit": "g", "source": "packaging"},
                "sodium": {"value": "0.03", "unit": "g", "source": "packaging"},
            },
            input_sets=[
                _pack_set(
                    {
                        "energy-kj": ("80", "kJ"),
                        "saturated-fat": ("0", "g"),
                        "sugars": ("4.2", "g"),
                        "sodium": ("0.03", "g"),
                    },
                    per="100ml",
                )
            ],
        )
    ).result
    assert coco.scoreable is True
    assert coco.category_id == "provisional_fruit_juices_100ml"
    assert coco.engine_family == "beverage"

    # Genuinely ambiguous cross-basis/cross-profile combinations must stay fail-closed ambiguous
    mixed_bev = _eval_raw(
        _v36_payload(
            code="8850389100684",
            per="100ml",
            categories_tags=["en:waters", "en:fruit-juices"],
            ts_cats={"packaging": {"tags": ["en:waters", "en:fruit-juices"]}},
            agg_nutrients={"energy-kj": {"value": "180", "unit": "kJ", "source": "packaging"}},
            input_sets=[_pack_set({"energy-kj": ("180", "kJ")}, per="100ml")],
        )
    ).result
    assert mixed_bev.scoreable is False
    assert mixed_bev.withholding_reason == "ambiguous_category"

    # 2. Wasa Crispbread carrying extruded-crispbreads + salty-snacks/crisps resolves to staple solids
    wasa_tags = [
        "en:plant-based-foods-and-beverages",
        "en:plant-based-foods",
        "en:snacks",
        "en:cereals-and-potatoes",
        "en:cereals-and-their-products",
        "en:salty-snacks",
        "en:appetizers",
        "en:chips-and-fries",
        "en:breads",
        "en:crisps",
        "en:crispbreads",
        "en:crispbreads-wholemeal",
        "en:extruded-crispbreads",
        "en:rye-crispbreads",
    ]
    wasa = _eval_raw(
        _v36_payload(
            code="7300400481588",
            per="100g",
            categories_tags=wasa_tags,
            ts_cats={"packaging": {"tags": wasa_tags}},
            agg_nutrients={
                "energy-kj": {"value": "1420", "unit": "kJ", "source": "packaging"},
                "saturated-fat": {"value": "0.3", "unit": "g", "source": "packaging"},
                "added-sugars": {"value": "0", "unit": "g", "source": "packaging"},
                "sodium": {"value": "0.40", "unit": "g", "source": "packaging"},
                "fiber": {"value": "20.0", "unit": "g", "source": "packaging"},
                "proteins": {"value": "9.0", "unit": "g", "source": "packaging"},
            },
            input_sets=[
                _pack_set(
                    {
                        "energy-kj": ("1420", "kJ"),
                        "saturated-fat": ("0.3", "g"),
                        "added-sugars": ("0", "g"),
                        "sodium": ("0.40", "g"),
                        "fiber": ("20.0", "g"),
                        "proteins": ("9.0", "g"),
                    }
                )
            ],
        )
    ).result
    assert wasa.scoreable is True
    assert wasa.category_id == "provisional_staple_solids_100g"
    assert wasa.engine_family == "solid_core"

    # Ordinary savory snacks (crisps/chips without crispbread tags) remain savory snacks
    chips = _eval_raw(
        _v36_payload(
            code="3500000000099",
            per="100g",
            categories_tags=["en:snacks", "en:salty-snacks", "en:chips-and-fries", "en:crisps"],
            ts_cats={
                "packaging": {
                    "tags": ["en:snacks", "en:salty-snacks", "en:chips-and-fries", "en:crisps"]
                }
            },
            agg_nutrients={
                "energy-kj": {"value": "2200", "unit": "kJ", "source": "packaging"},
                "saturated-fat": {"value": "3.0", "unit": "g", "source": "packaging"},
                "sodium": {"value": "0.50", "unit": "g", "source": "packaging"},
            },
            input_sets=[
                _pack_set(
                    {
                        "energy-kj": ("2200", "kJ"),
                        "saturated-fat": ("3.0", "g"),
                        "sodium": ("0.50", "g"),
                    }
                )
            ],
        )
    ).result
    assert chips.scoreable is True
    assert chips.category_id == "provisional_savory_snacks_100g"
