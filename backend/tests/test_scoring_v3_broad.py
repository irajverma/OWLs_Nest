"""Comprehensive Stage 2B policy, engine-family, Atwater erythritol, and coverage tests."""

from __future__ import annotations

import json
from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path
from typing import Any

from app.integrations.open_food_facts.bounded_json import parse_bounded_json_text
from app.integrations.open_food_facts.mapper import map_off_v36_product_response
from app.schemas.product import ProductResponse
from app.services.barcode import to_gtin14
from app.services.normalisation import normalize_product
from app.services.product_lookup import ProductLookupResult
from app.services.scoring.coverage_v3 import (
    evaluate_corpus_coverage_v3,
    evaluate_corpus_file_v3,
)
from app.services.scoring.dispatcher import evaluate_v3_score
from app.services.scoring.registry_v3 import DEFAULT_CATEGORY_REGISTRY_V3


def _valid_ean13(raw_code: str) -> str:
    base = f"380{raw_code.zfill(9)[-9:]}"
    total = sum(int(d) * (3 if i % 2 else 1) for i, d in enumerate(base))
    return f"{base}{(10 - (total % 10)) % 10}"


def _eval_v36(
    *,
    code: str,
    categories_tags: list[str],
    agg_nutrients: dict[str, dict[str, Any]],
    input_sets: list[dict[str, Any]],
    per: str = "100g",
    prep: str = "as_sold",
    additives_tags: list[str] | None = None,
    ingredients_text: str | None = None,
):
    valid_code = _valid_ean13(code)
    product_dict: dict[str, Any] = {
        "code": valid_code,
        "product_name": "Stage 2B Test Product",
        "product_type": "food",
        "schema_version": 1004,
        "categories_tags": categories_tags,
        "tags_sources": {"categories": {"packaging": {"tags": categories_tags}}},
        "additives_tags": additives_tags or [],
        "last_modified_t": 1798000000,
        "nutrition": {
            "per": per,
            "aggregated_set": {
                "per": per,
                "preparation": prep,
                "nutrients": {
                    k: {"source_per": per, **v} if "source_per" not in v else v
                    for k, v in agg_nutrients.items()
                },
            },
            "input_sets": input_sets,
        },
    }
    if ingredients_text is not None:
        product_dict["ingredients_text"] = ingredients_text
    payload = {
        "status": "success",
        "code": valid_code,
        "product": product_dict,
    }
    raw_bytes = json.dumps(payload).encode("utf-8")
    fetched = map_off_v36_product_response(
        raw_body=raw_bytes,
        http_status=200,
        expected_gtin14=to_gtin14(valid_code),
    )
    parsed = parse_bounded_json_text(
        raw_bytes.decode("utf-8"),
        parse_float="decimal",
        reject_duplicate_keys=True,
        require_object_root=True,
    )
    normalized = normalize_product(fetched)
    return evaluate_v3_score(normalized, raw_payload=parsed).result


def _pack_set(
    nutrients: dict[str, tuple[str, str]],
    *,
    per: str = "100g",
    preparation: str = "as_sold",
    source: str = "packaging",
) -> dict[str, Any]:
    return {
        "source": source,
        "per": per,
        "preparation": preparation,
        "nutrients": {
            k: {"value": v, "unit": u, "source": source} for k, (v, u) in nutrients.items()
        },
    }


def test_nns_beverage_penalty_and_hybrid_ordering() -> None:
    """NNS beverages score numerically strictly below water; hybrid sugar+NNS scores lower."""
    diet_soda = _eval_v36(
        code="3800000000010",
        per="100ml",
        categories_tags=["en:diet-sodas"],
        additives_tags=["en:e950", "en:e951"],
        agg_nutrients={
            "energy-kj": {"value": "0", "unit": "kJ", "source": "packaging"},
            "saturated-fat": {"value": "0", "unit": "g", "source": "packaging"},
            "sugars": {"value": "0", "unit": "g", "source": "packaging"},
            "sodium": {"value": "0.01", "unit": "g", "source": "packaging"},
            "fiber": {"value": "0", "unit": "g", "source": "packaging"},
            "proteins": {"value": "0", "unit": "g", "source": "packaging"},
        },
        input_sets=[
            _pack_set(
                {
                    "energy-kj": ("0", "kJ"),
                    "saturated-fat": ("0", "g"),
                    "sugars": ("0", "g"),
                    "sodium": ("0.01", "g"),
                    "fiber": ("0", "g"),
                    "proteins": ("0", "g"),
                },
                per="100ml",
            )
        ],
    )
    assert diet_soda.scoreable is True
    assert diet_soda.score == Decimal("56.00")
    assert diet_soda.grade == "C"
    assert "nns_penalty_applied" in diet_soda.warnings
    assert diet_soda.score_floor <= diet_soda.score <= diet_soda.score_ceiling

    hybrid_soda = _eval_v36(
        code="3800000000011",
        per="100ml",
        categories_tags=["en:sodas"],
        additives_tags=["en:e955"],
        agg_nutrients={
            "energy-kj": {"value": "120", "unit": "kJ", "source": "packaging"},
            "saturated-fat": {"value": "0", "unit": "g", "source": "packaging"},
            "sugars": {"value": "6.5", "unit": "g", "source": "packaging"},
            "sodium": {"value": "0.01", "unit": "g", "source": "packaging"},
            "fiber": {"value": "0", "unit": "g", "source": "packaging"},
            "proteins": {"value": "0", "unit": "g", "source": "packaging"},
        },
        input_sets=[
            _pack_set(
                {
                    "energy-kj": ("120", "kJ"),
                    "saturated-fat": ("0", "g"),
                    "sugars": ("6.5", "g"),
                    "sodium": ("0.01", "g"),
                    "fiber": ("0", "g"),
                    "proteins": ("0", "g"),
                },
                per="100ml",
            )
        ],
    )
    assert hybrid_soda.scoreable is True
    assert hybrid_soda.score is not None and hybrid_soda.score < diet_soda.score


def test_dairy_lactose_attenuation_strictly_plain_dairy_only() -> None:
    """5-case dairy lactose policy: measured lactose, carb+ingredient proxy (partial), no 4.8g guess, added_sugars/flavored veto, plant veto."""
    # Case A: Plain dairy milk WITH explicit measured lactose
    measured_lactose_milk = _eval_v36(
        code="3800000000020",
        per="100ml",
        categories_tags=["en:semi-skimmed-milks"],
        agg_nutrients={
            "energy-kj": {"value": "195", "unit": "kJ", "source": "packaging"},
            "saturated-fat": {"value": "1.0", "unit": "g", "source": "packaging"},
            "sugars": {"value": "4.8", "unit": "g", "source": "packaging"},
            "lactose": {"value": "4.8", "unit": "g", "source": "packaging"},
            "sodium": {"value": "0.045", "unit": "g", "source": "packaging"},
            "proteins": {"value": "3.4", "unit": "g", "source": "packaging"},
        },
        input_sets=[
            _pack_set(
                {
                    "energy-kj": ("195", "kJ"),
                    "saturated-fat": ("1.0", "g"),
                    "sugars": ("4.8", "g"),
                    "lactose": ("4.8", "g"),
                    "sodium": ("0.045", "g"),
                    "proteins": ("3.4", "g"),
                },
                per="100ml",
            )
        ],
    )
    assert measured_lactose_milk.scoreable is True
    assert measured_lactose_milk.engine_family == "dairy_plant_milk"
    assert measured_lactose_milk.total_dimensions_count == 5
    assert "plain_dairy_lactose_attenuation_applied" in measured_lactose_milk.warnings
    assert "plain_dairy_lactose_proxy_derived" not in measured_lactose_milk.warnings

    # Case B: Missing lactose WITH verified plain-dairy ingredients + low consistent carbs (<= 5.5g) -> proxy derived & forces partial
    proxy_milk = _eval_v36(
        code="3800000000120",
        per="100ml",
        categories_tags=["en:semi-skimmed-milks"],
        ingredients_text="Pasteurised semi-skimmed cow's milk",
        agg_nutrients={
            "energy-kj": {"value": "195", "unit": "kJ", "source": "packaging"},
            "saturated-fat": {"value": "1.0", "unit": "g", "source": "packaging"},
            "carbohydrates": {"value": "4.8", "unit": "g", "source": "packaging"},
            "sugars": {"value": "4.8", "unit": "g", "source": "packaging"},
            "sodium": {"value": "0.045", "unit": "g", "source": "packaging"},
            "proteins": {"value": "3.4", "unit": "g", "source": "packaging"},
        },
        input_sets=[
            _pack_set(
                {
                    "energy-kj": ("195", "kJ"),
                    "saturated-fat": ("1.0", "g"),
                    "carbohydrates": ("4.8", "g"),
                    "sugars": ("4.8", "g"),
                    "sodium": ("0.045", "g"),
                    "proteins": ("3.4", "g"),
                },
                per="100ml",
            )
        ],
    )
    assert proxy_milk.scoreable is True
    assert proxy_milk.scoreability_tier == "partial"
    assert "plain_dairy_lactose_proxy_derived" in proxy_milk.warnings
    assert "plain_dairy_lactose_attenuation_applied" not in proxy_milk.warnings
    assert proxy_milk.score == measured_lactose_milk.score

    # Case C: Missing lactose & NO ingredients/carb evidence -> NO 4.8g guess (zero subtraction)
    unverified_milk = _eval_v36(
        code="3800000000121",
        per="100ml",
        categories_tags=["en:semi-skimmed-milks"],
        agg_nutrients={
            "energy-kj": {"value": "195", "unit": "kJ", "source": "packaging"},
            "saturated-fat": {"value": "1.0", "unit": "g", "source": "packaging"},
            "sugars": {"value": "4.8", "unit": "g", "source": "packaging"},
            "sodium": {"value": "0.045", "unit": "g", "source": "packaging"},
            "proteins": {"value": "3.4", "unit": "g", "source": "packaging"},
        },
        input_sets=[
            _pack_set(
                {
                    "energy-kj": ("195", "kJ"),
                    "saturated-fat": ("1.0", "g"),
                    "sugars": ("4.8", "g"),
                    "sodium": ("0.045", "g"),
                    "proteins": ("3.4", "g"),
                },
                per="100ml",
            )
        ],
    )
    assert unverified_milk.scoreable is True
    assert "plain_dairy_lactose_attenuation_applied" not in unverified_milk.warnings
    assert "plain_dairy_lactose_proxy_derived" not in unverified_milk.warnings
    assert unverified_milk.score is not None and measured_lactose_milk.score is not None
    assert unverified_milk.score < measured_lactose_milk.score

    # Case D1: Sweetened ingredients / high carbs > 5.5g must NEVER apply lactose proxy
    sweetened_ingredients_yogurt = _eval_v36(
        code="3800000000122",
        per="100g",
        categories_tags=["en:plain-yogurts"],
        ingredients_text="Pasteurized milk, sugar, yogurt cultures",
        agg_nutrients={
            "energy-kj": {"value": "320", "unit": "kJ", "source": "packaging"},
            "saturated-fat": {"value": "1.5", "unit": "g", "source": "packaging"},
            "carbohydrates": {"value": "5.0", "unit": "g", "source": "packaging"},
            "sugars": {"value": "4.8", "unit": "g", "source": "packaging"},
            "sodium": {"value": "0.05", "unit": "g", "source": "packaging"},
            "proteins": {"value": "3.5", "unit": "g", "source": "packaging"},
        },
        input_sets=[
            _pack_set(
                {
                    "energy-kj": ("320", "kJ"),
                    "saturated-fat": ("1.5", "g"),
                    "carbohydrates": ("5.0", "g"),
                    "sugars": ("4.8", "g"),
                    "sodium": ("0.05", "g"),
                    "proteins": ("3.5", "g"),
                },
                per="100g",
            )
        ],
    )
    assert "plain_dairy_lactose_attenuation_applied" not in sweetened_ingredients_yogurt.warnings
    assert "plain_dairy_lactose_proxy_derived" not in sweetened_ingredients_yogurt.warnings

    # Case D2: Declared added_sugars is NEVER attenuated even if lactose is declared
    declared_added_dairy = _eval_v36(
        code="3800000000123",
        per="100ml",
        categories_tags=["en:semi-skimmed-milks"],
        ingredients_text="Semi-skimmed milk",
        agg_nutrients={
            "energy-kj": {"value": "195", "unit": "kJ", "source": "packaging"},
            "saturated-fat": {"value": "1.0", "unit": "g", "source": "packaging"},
            "sugars": {"value": "6.8", "unit": "g", "source": "packaging"},
            "added-sugars": {"value": "2.0", "unit": "g", "source": "packaging"},
            "lactose": {"value": "4.8", "unit": "g", "source": "packaging"},
            "sodium": {"value": "0.045", "unit": "g", "source": "packaging"},
            "proteins": {"value": "3.4", "unit": "g", "source": "packaging"},
        },
        input_sets=[
            _pack_set(
                {
                    "energy-kj": ("195", "kJ"),
                    "saturated-fat": ("1.0", "g"),
                    "sugars": ("6.8", "g"),
                    "added-sugars": ("2.0", "g"),
                    "lactose": ("4.8", "g"),
                    "sodium": ("0.045", "g"),
                    "proteins": ("3.4", "g"),
                },
                per="100ml",
            )
        ],
    )
    assert declared_added_dairy.sugar_basis == "added_sugars"
    assert "plain_dairy_lactose_attenuation_applied" not in declared_added_dairy.warnings
    assert "plain_dairy_lactose_proxy_derived" not in declared_added_dairy.warnings

    choc_milk = _eval_v36(
        code="3800000000021",
        per="100ml",
        categories_tags=["en:chocolate-milks"],
        agg_nutrients={
            "energy-kj": {"value": "290", "unit": "kJ", "source": "packaging"},
            "saturated-fat": {"value": "1.0", "unit": "g", "source": "packaging"},
            "sugars": {"value": "9.8", "unit": "g", "source": "packaging"},
            "sodium": {"value": "0.05", "unit": "g", "source": "packaging"},
            "proteins": {"value": "3.2", "unit": "g", "source": "packaging"},
        },
        input_sets=[
            _pack_set(
                {
                    "energy-kj": ("290", "kJ"),
                    "saturated-fat": ("1.0", "g"),
                    "sugars": ("9.8", "g"),
                    "sodium": ("0.05", "g"),
                    "proteins": ("3.2", "g"),
                },
                per="100ml",
            )
        ],
    )
    assert choc_milk.scoreable is True
    assert "plain_dairy_lactose_attenuation_applied" not in choc_milk.warnings
    assert choc_milk.score is not None and measured_lactose_milk.score is not None
    assert choc_milk.score < measured_lactose_milk.score

    # Case E: Plant milk declared per 100g uses 100g declared basis without conversion or lactose subtraction
    soy_100g = _eval_v36(
        code="3800000000022",
        per="100g",
        categories_tags=["en:soy-milk"],
        agg_nutrients={
            "energy-kj": {"value": "160", "unit": "kJ", "source": "packaging"},
            "saturated-fat": {"value": "0.3", "unit": "g", "source": "packaging"},
            "sugars": {"value": "2.5", "unit": "g", "source": "packaging"},
            "sodium": {"value": "0.04", "unit": "g", "source": "packaging"},
            "fiber": {"value": "0.5", "unit": "g", "source": "packaging"},
            "proteins": {"value": "3.3", "unit": "g", "source": "packaging"},
        },
        input_sets=[
            _pack_set(
                {
                    "energy-kj": ("160", "kJ"),
                    "saturated-fat": ("0.3", "g"),
                    "sugars": ("2.5", "g"),
                    "sodium": ("0.04", "g"),
                    "fiber": ("0.5", "g"),
                    "proteins": ("3.3", "g"),
                },
                per="100g",
            )
        ],
    )
    assert soy_100g.scoreable is True
    assert soy_100g.basis == "100g"
    assert soy_100g.profile == "plant_milk_100g"
    assert "plain_dairy_lactose_attenuation_applied" not in soy_100g.warnings
    assert "plain_dairy_lactose_proxy_derived" not in soy_100g.warnings
    assert "scored_on_declared_100g_basis" in soy_100g.warnings


def test_oils_hierarchy_and_strict_100g_policy() -> None:
    """Oils & solid fats span B/D/E on lipid scale (n_max=24, span=30), exclude non-applicable dims, and bound missing nutrients cleanly."""

    def _oil(
        code: str,
        fat: str,
        sat: str,
        per: str = "100g",
        sugars: str | None = "0",
        sodium: str | None = "0",
        cat: str = "en:olive-oils",
    ):
        agg: dict[str, dict[str, Any]] = {
            "energy-kj": {"value": "3700", "unit": "kJ", "source": "packaging"},
            "fat": {"value": fat, "unit": "g", "source": "packaging"},
            "saturated-fat": {"value": sat, "unit": "g", "source": "packaging"},
        }
        pack: dict[str, tuple[str, str]] = {
            "energy-kj": ("3700", "kJ"),
            "fat": (fat, "g"),
            "saturated-fat": (sat, "g"),
        }
        if sugars is not None:
            agg["sugars"] = {"value": sugars, "unit": "g", "source": "packaging"}
            pack["sugars"] = (sugars, "g")
        if sodium is not None:
            agg["sodium"] = {"value": sodium, "unit": "g", "source": "packaging"}
            pack["sodium"] = (sodium, "g")
        return _eval_v36(
            code=code,
            per=per,
            categories_tags=[cat],
            agg_nutrients=agg,
            input_sets=[_pack_set(pack, per=per)],
        )

    rapeseed = _oil("3800000000030", "100", "7", cat="en:rapeseed-oils")
    sunflower = _oil("3800000000130", "100", "11", cat="en:sunflower-oils")
    olive = _oil("3800000000031", "100", "14", cat="en:olive-oils")
    palm = _oil("3800000000032", "100", "49", cat="en:palm-oils")
    butter_unsalted = _oil(
        "3800000000131", "82", "52", sugars="0.6", sodium="0.01", cat="en:butters"
    )
    ghee = _oil("3800000000132", "99.5", "62", sugars="0", sodium="0", cat="en:ghee")
    coconut = _oil("3800000000033", "100", "86", cat="en:coconut-oils")
    butter_salted = _oil(
        "3800000000133", "80", "52", sugars="0.6", sodium="0.6", cat="en:salted-butters"
    )

    assert all(
        x.scoreable
        for x in (rapeseed, sunflower, olive, palm, butter_unsalted, ghee, coconut, butter_salted)
    )
    assert rapeseed.score == Decimal("73.33") and rapeseed.grade == "B"
    assert sunflower.score == Decimal("66.67") and sunflower.grade == "B"
    assert olive.score == Decimal("63.33") and olive.grade == "B"
    assert palm.score == Decimal("23.33") and palm.grade == "D"
    assert butter_unsalted.score == Decimal("20.00") and butter_unsalted.grade == "D"
    assert ghee.score == Decimal("20.00") and ghee.grade == "D"
    assert coconut.score == Decimal("13.33") and coconut.grade == "E"
    assert butter_salted.score == Decimal("0.00") and butter_salted.grade == "E"
    assert (
        rapeseed.score
        > sunflower.score
        > olive.score
        > palm.score
        > butter_unsalted.score
        >= coconut.score
        > butter_salted.score
    )
    assert set(olive.dimension_breakdown.keys()) == {
        "energy",
        "saturated_fat",
        "sugars_metric",
        "sodium",
    }

    # Missing optional sugars & sodium preserves monotonic bounds without inflation
    olive_partial = _oil("3800000000134", "100", "14", sugars=None, sodium=None)
    assert olive_partial.scoreable is True
    assert olive_partial.scoreability_tier == "partial"
    assert (
        olive_partial.score_floor is not None
        and olive_partial.score is not None
        and olive_partial.score_ceiling is not None
    )
    assert olive_partial.score_floor <= olive_partial.score <= olive_partial.score_ceiling
    assert olive_partial.score < olive.score

    coconut_partial = _oil(
        "3800000000135", "100", "86", sugars=None, sodium=None, cat="en:coconut-oils"
    )
    assert coconut_partial.scoreable is True
    assert coconut_partial.score == Decimal("0.00") and coconut_partial.grade == "E"

    oil_100ml_only = _oil("3800000000034", "100", "14", per="100ml")
    assert oil_100ml_only.scoreable is False
    assert oil_100ml_only.withholding_reason in (
        "no_verified_nutrition_facts",
        "missing_required_basis_nutrition",
    )


def test_culinary_sweeteners_ice_cream_processed_meat_and_dehydrated_mixes() -> None:
    """Verify sweeteners D/E cap, ice cream 100g strictness, processed meat cap, and as_prepared mixes."""
    honey = _eval_v36(
        code="3800000000040",
        categories_tags=["en:honeys"],
        agg_nutrients={
            "energy-kj": {"value": "1272", "unit": "kJ", "source": "packaging"},
            "saturated-fat": {"value": "0", "unit": "g", "source": "packaging"},
            "sugars": {"value": "82", "unit": "g", "source": "packaging"},
            "sodium": {"value": "0.004", "unit": "g", "source": "packaging"},
        },
        input_sets=[
            _pack_set(
                {
                    "energy-kj": ("1272", "kJ"),
                    "saturated-fat": ("0", "g"),
                    "sugars": ("82", "g"),
                    "sodium": ("0.004", "g"),
                }
            )
        ],
    )
    assert honey.scoreable is True
    assert honey.engine_family == "sweetener_ref"
    assert honey.score is not None and honey.score <= Decimal("39.99")
    assert honey.score_ceiling is not None and honey.score_ceiling <= Decimal("39.99")
    assert honey.grade in ("D", "E")
    assert "culinary_sweetener_reference_cap_d_e" in honey.warnings

    # Ice cream strictly 100g
    ice_100ml = _eval_v36(
        code="3800000000041",
        per="100ml",
        categories_tags=["en:ice-creams"],
        agg_nutrients={
            "energy-kj": {"value": "850", "unit": "kJ", "source": "packaging"},
            "saturated-fat": {"value": "6.5", "unit": "g", "source": "packaging"},
            "sugars": {"value": "21", "unit": "g", "source": "packaging"},
            "sodium": {"value": "0.06", "unit": "g", "source": "packaging"},
        },
        input_sets=[
            _pack_set(
                {
                    "energy-kj": ("850", "kJ"),
                    "saturated-fat": ("6.5", "g"),
                    "sugars": ("21", "g"),
                    "sodium": ("0.06", "g"),
                },
                per="100ml",
            )
        ],
    )
    assert ice_100ml.scoreable is False

    # Processed meat omits unearned protein bonus; fresh fish keeps it
    salami = _eval_v36(
        code="3800000000042",
        categories_tags=["en:salamis"],
        agg_nutrients={
            "energy-kj": {"value": "1650", "unit": "kJ", "source": "packaging"},
            "saturated-fat": {"value": "13.0", "unit": "g", "source": "packaging"},
            "sugars": {"value": "1.0", "unit": "g", "source": "packaging"},
            "sodium": {"value": "1.6", "unit": "g", "source": "packaging"},
            "proteins": {"value": "22.0", "unit": "g", "source": "packaging"},
        },
        input_sets=[
            _pack_set(
                {
                    "energy-kj": ("1650", "kJ"),
                    "saturated-fat": ("13.0", "g"),
                    "sugars": ("1.0", "g"),
                    "sodium": ("1.6", "g"),
                    "proteins": ("22.0", "g"),
                }
            )
        ],
    )
    assert salami.scoreable is True
    assert "processed_meat_protein_cap_applied" in salami.warnings
    assert salami.positive_points_min == 0

    # Dehydrated soup: dry-only stays withheld; as_prepared scores!
    dry_soup = _eval_v36(
        code="3800000000043",
        categories_tags=["en:dehydrated-soups"],
        agg_nutrients={
            "energy-kj": {"value": "1400", "unit": "kJ", "source": "packaging"},
            "saturated-fat": {"value": "2.0", "unit": "g", "source": "packaging"},
            "sugars": {"value": "6.0", "unit": "g", "source": "packaging"},
            "sodium": {"value": "4.0", "unit": "g", "source": "packaging"},
        },
        input_sets=[
            _pack_set(
                {
                    "energy-kj": ("1400", "kJ"),
                    "saturated-fat": ("2.0", "g"),
                    "sugars": ("6.0", "g"),
                    "sodium": ("4.0", "g"),
                }
            )
        ],
    )
    assert dry_soup.scoreable is False
    assert dry_soup.withholding_reason == "unsupported_nutrition_preparation"

    prepared_soup = _eval_v36(
        code="3800000000044",
        per="100ml",
        prep="as_prepared",
        categories_tags=["en:dehydrated-soups"],
        agg_nutrients={
            "energy-kj": {"value": "150", "unit": "kJ", "source": "packaging"},
            "saturated-fat": {"value": "0.3", "unit": "g", "source": "packaging"},
            "sugars": {"value": "1.2", "unit": "g", "source": "packaging"},
            "sodium": {"value": "0.32", "unit": "g", "source": "packaging"},
            "fiber": {"value": "0.6", "unit": "g", "source": "packaging"},
            "proteins": {"value": "1.1", "unit": "g", "source": "packaging"},
        },
        input_sets=[
            _pack_set(
                {
                    "energy-kj": ("150", "kJ"),
                    "saturated-fat": ("0.3", "g"),
                    "sugars": ("1.2", "g"),
                    "sodium": ("0.32", "g"),
                    "fiber": ("0.6", "g"),
                    "proteins": ("1.1", "g"),
                },
                per="100ml",
                preparation="as_prepared",
            )
        ],
    )
    assert prepared_soup.scoreable is True
    assert prepared_soup.profile == "rehydrated_mixes_100ml"
    assert "scored_as_prepared_per_label" in prepared_soup.warnings


def test_erythritol_atwater_consistency_and_identity_categories_schema() -> None:
    """Erythritol at 0.2 kcal/g avoids false Atwater conflicts; categories_tags projects safely."""
    erythritol_candy = _eval_v36(
        code="3800000000050",
        categories_tags=["en:candies"],
        agg_nutrients={
            "energy-kcal": {"value": "20", "unit": "kcal", "source": "packaging"},
            "fat": {"value": "0", "unit": "g", "source": "packaging"},
            "saturated-fat": {"value": "0", "unit": "g", "source": "packaging"},
            "carbohydrates": {"value": "99", "unit": "g", "source": "packaging"},
            "erythritol": {"value": "99", "unit": "g", "source": "packaging"},
            "polyols": {"value": "99", "unit": "g", "source": "packaging"},
            "sugars": {"value": "0", "unit": "g", "source": "packaging"},
            "sodium": {"value": "0", "unit": "g", "source": "packaging"},
            "proteins": {"value": "0", "unit": "g", "source": "packaging"},
        },
        input_sets=[
            _pack_set(
                {
                    "energy-kcal": ("20", "kcal"),
                    "fat": ("0", "g"),
                    "saturated-fat": ("0", "g"),
                    "carbohydrates": ("99", "g"),
                    "erythritol": ("99", "g"),
                    "polyols": ("99", "g"),
                    "sugars": ("0", "g"),
                    "sodium": ("0", "g"),
                    "proteins": ("0", "g"),
                }
            )
        ],
    )
    assert erythritol_candy.scoreable is True

    # Schema projection check for ProductIdentityResponse.categories_tags
    now = datetime.now(tz=UTC)
    lookup_res = ProductLookupResult(
        gtin14="08901058003017",
        barcode="8901058003017",
        barcode_format="EAN_13",
        product_type="food",
        source_name="open_food_facts",
        source_api_version="v3.6",
        name="Maggi Pazzta",
        brand="Maggi",
        generic_name=None,
        quantity_text="70 g",
        serving_size_text=None,
        serving_quantity=None,
        serving_quantity_unit=None,
        image_url=None,
        image_thumb_url=None,
        primary_lang="en",
        countries_tags=("en:india",),
        languages_tags=("en:english",),
        source_completeness_score=Decimal("0.8000"),
        source_completeness_origin="open_food_facts_checklist",
        nutrition_facts=(),
        ingredients=(),
        allergens=(),
        allergen_conflicts=(),
        data_quality_errors=(),
        data_quality_warnings=(),
        field_states=(),
        source_product_id="8901058003017",
        source_schema_version=1004,
        source_language="en",
        source_last_modified_at=now,
        source_warnings_json="[]",
        retrieved_at=now,
        normalized_at=now,
        expires_at=now,
        source_status="active",
        last_refresh_status="success",
        freshness_warning=False,
        cache_status="fresh_hit",
        categories_tags=("en:pastas", "en:instant-noodles"),
    )
    response = ProductResponse.from_lookup_result(lookup_res)
    assert response.identity.categories_tags == ["en:pastas", "en:instant-noodles"]


def test_stage2b_corpus_coverage_targets_met() -> None:
    """Confirm overall >= 70% and nutrition-eligible >= 95% on frozen 160-product OFF corpus."""
    corpus_path = (
        Path(__file__).resolve().parent / "fixtures" / "off_catalogue_corpus_v3" / "corpus_160.json"
    )
    report = evaluate_corpus_file_v3(corpus_path, registry=DEFAULT_CATEGORY_REGISTRY_V3)
    assert report.total_products == 160
    assert report.overall_coverage_percent >= Decimal("70.00")
    assert report.nutrition_eligible_coverage_percent >= Decimal("95.00")
    assert DEFAULT_CATEGORY_REGISTRY_V3.approved_categories() == ()


def test_all_remaining_engine_families_non_applicable_dims_and_coverage_product_type_fail_closed() -> (
    None
):
    """Verify animal/plant protein, cheese, nuts, prepared meals, sauces, water, NNS, non-applicable dims, and coverage_v3 fail-closed product_type."""
    # 1. Animal protein main (chicken breast -> 5 dims, fiber excluded cleanly)
    chicken = _eval_v36(
        code="3800000000201",
        categories_tags=["en:meats"],
        agg_nutrients={
            "energy-kj": {"value": "460", "unit": "kJ", "source": "packaging"},
            "saturated-fat": {"value": "0.5", "unit": "g", "source": "packaging"},
            "added-sugars": {"value": "0", "unit": "g", "source": "packaging"},
            "sugars": {"value": "0", "unit": "g", "source": "packaging"},
            "sodium": {"value": "0.06", "unit": "g", "source": "packaging"},
            "proteins": {"value": "23.0", "unit": "g", "source": "packaging"},
        },
        input_sets=[
            _pack_set(
                {
                    "energy-kj": ("460", "kJ"),
                    "saturated-fat": ("0.5", "g"),
                    "added-sugars": ("0", "g"),
                    "sugars": ("0", "g"),
                    "sodium": ("0.06", "g"),
                    "proteins": ("23.0", "g"),
                }
            )
        ],
    )
    assert chicken.scoreable is True
    assert chicken.engine_family == "protein_mains"
    assert chicken.profile == "animal_protein_mains_100g"
    assert chicken.total_dimensions_count == 5
    assert "fiber" not in chicken.dimension_breakdown
    assert len(chicken.dimension_breakdown) == 5
    assert chicken.score is not None and chicken.score >= Decimal("80.00")

    # 2. Plant protein main (tofu -> 6 dims including fiber + protein)
    tofu = _eval_v36(
        code="3800000000202",
        categories_tags=["en:tofus"],
        agg_nutrients={
            "energy-kj": {"value": "520", "unit": "kJ", "source": "packaging"},
            "saturated-fat": {"value": "1.1", "unit": "g", "source": "packaging"},
            "added-sugars": {"value": "0", "unit": "g", "source": "packaging"},
            "sugars": {"value": "0.6", "unit": "g", "source": "packaging"},
            "sodium": {"value": "0.01", "unit": "g", "source": "packaging"},
            "fiber": {"value": "1.8", "unit": "g", "source": "packaging"},
            "proteins": {"value": "12.0", "unit": "g", "source": "packaging"},
        },
        input_sets=[
            _pack_set(
                {
                    "energy-kj": ("520", "kJ"),
                    "saturated-fat": ("1.1", "g"),
                    "added-sugars": ("0", "g"),
                    "sugars": ("0.6", "g"),
                    "sodium": ("0.01", "g"),
                    "fiber": ("1.8", "g"),
                    "proteins": ("12.0", "g"),
                }
            )
        ],
    )
    assert tofu.scoreable is True
    assert tofu.profile == "plant_protein_mains_100g"
    assert len(tofu.dimension_breakdown) == tofu.total_dimensions_count == 6
    assert tofu.positive_points_min == 6

    # 3. Cheese (cheddar -> 5 dims, no fiber, protein cap triggered by high negative risk)
    cheddar = _eval_v36(
        code="3800000000203",
        categories_tags=["en:cheeses"],
        agg_nutrients={
            "energy-kj": {"value": "1720", "unit": "kJ", "source": "packaging"},
            "saturated-fat": {"value": "21.0", "unit": "g", "source": "packaging"},
            "added-sugars": {"value": "0", "unit": "g", "source": "packaging"},
            "sugars": {"value": "0.1", "unit": "g", "source": "packaging"},
            "sodium": {"value": "0.72", "unit": "g", "source": "packaging"},
            "proteins": {"value": "25.0", "unit": "g", "source": "packaging"},
        },
        input_sets=[
            _pack_set(
                {
                    "energy-kj": ("1720", "kJ"),
                    "saturated-fat": ("21.0", "g"),
                    "added-sugars": ("0", "g"),
                    "sugars": ("0.1", "g"),
                    "sodium": ("0.72", "g"),
                    "proteins": ("25.0", "g"),
                }
            )
        ],
    )
    assert cheddar.scoreable is True
    assert cheddar.engine_family == "cheese"
    assert cheddar.protein_capped is True
    assert "fiber" not in cheddar.dimension_breakdown
    assert len(cheddar.dimension_breakdown) == cheddar.total_dimensions_count == 5

    # 4. Nuts & seeds positive scoring (unsalted almonds -> 6 dims, fiber & protein rewarded)
    almonds = _eval_v36(
        code="3800000000204",
        categories_tags=["en:almonds"],
        agg_nutrients={
            "energy-kj": {"value": "2420", "unit": "kJ", "source": "packaging"},
            "fat": {"value": "50.0", "unit": "g", "source": "packaging"},
            "saturated-fat": {"value": "3.8", "unit": "g", "source": "packaging"},
            "added-sugars": {"value": "0", "unit": "g", "source": "packaging"},
            "sugars": {"value": "4.0", "unit": "g", "source": "packaging"},
            "sodium": {"value": "0.002", "unit": "g", "source": "packaging"},
            "fiber": {"value": "12.5", "unit": "g", "source": "packaging"},
            "proteins": {"value": "21.0", "unit": "g", "source": "packaging"},
        },
        input_sets=[
            _pack_set(
                {
                    "energy-kj": ("2420", "kJ"),
                    "fat": ("50.0", "g"),
                    "saturated-fat": ("3.8", "g"),
                    "added-sugars": ("0", "g"),
                    "sugars": ("4.0", "g"),
                    "sodium": ("0.002", "g"),
                    "fiber": ("12.5", "g"),
                    "proteins": ("21.0", "g"),
                }
            )
        ],
    )
    assert almonds.scoreable is True
    assert almonds.engine_family == "fats_nuts_seeds"
    assert almonds.profile == "nuts_seeds_and_butters_100g"
    assert almonds.score is not None and almonds.score >= Decimal("70.00")

    # 5. Prepared meals & soups/sauces (prepared_composite)
    meal_partial = _eval_v36(
        code="3800000000205",
        categories_tags=["en:prepared-meals"],
        agg_nutrients={
            "energy-kj": {"value": "620", "unit": "kJ", "source": "packaging"},
            "saturated-fat": {"value": "3.5", "unit": "g", "source": "packaging"},
            "sodium": {"value": "0.38", "unit": "g", "source": "packaging"},
        },
        input_sets=[
            _pack_set(
                {
                    "energy-kj": ("620", "kJ"),
                    "saturated-fat": ("3.5", "g"),
                    "sodium": ("0.38", "g"),
                }
            )
        ],
    )
    assert meal_partial.scoreable is True
    assert meal_partial.engine_family == "prepared_composite"
    assert meal_partial.scoreability_tier == "partial"
    assert (
        meal_partial.score_floor is not None
        and meal_partial.score is not None
        and meal_partial.score_ceiling is not None
    )
    assert meal_partial.score_floor <= meal_partial.score <= meal_partial.score_ceiling

    meal_missing_sodium = _eval_v36(
        code="3800000000211",
        categories_tags=["en:prepared-meals"],
        agg_nutrients={
            "energy-kj": {"value": "620", "unit": "kJ", "source": "packaging"},
            "saturated-fat": {"value": "3.5", "unit": "g", "source": "packaging"},
            "sugars": {"value": "3.0", "unit": "g", "source": "packaging"},
        },
        input_sets=[
            _pack_set(
                {
                    "energy-kj": ("620", "kJ"),
                    "saturated-fat": ("3.5", "g"),
                    "sugars": ("3.0", "g"),
                }
            )
        ],
    )
    assert meal_missing_sodium.scoreable is False
    assert meal_missing_sodium.withholding_reason == "missing_mandatory_category_nutrient"

    tomato_sauce = _eval_v36(
        code="3800000000206",
        categories_tags=["en:pasta-sauces"],
        agg_nutrients={
            "energy-kj": {"value": "210", "unit": "kJ", "source": "packaging"},
            "saturated-fat": {"value": "0.5", "unit": "g", "source": "packaging"},
            "sugars": {"value": "4.0", "unit": "g", "source": "packaging"},
            "sodium": {"value": "0.28", "unit": "g", "source": "packaging"},
            "fiber": {"value": "1.2", "unit": "g", "source": "packaging"},
            "proteins": {"value": "1.5", "unit": "g", "source": "packaging"},
        },
        input_sets=[
            _pack_set(
                {
                    "energy-kj": ("210", "kJ"),
                    "saturated-fat": ("0.5", "g"),
                    "sugars": ("4.0", "g"),
                    "sodium": ("0.28", "g"),
                    "fiber": ("1.2", "g"),
                    "proteins": ("1.5", "g"),
                }
            )
        ],
    )
    assert tomato_sauce.scoreable is True
    assert tomato_sauce.profile == "soups_sauces_condiments_100g"

    # 6. Plain drinking water excludes non-sodium dimensions
    water = _eval_v36(
        code="3800000000207",
        per="100ml",
        categories_tags=["en:spring-waters"],
        agg_nutrients={
            "energy-kj": {"value": "0", "unit": "kJ", "source": "packaging"},
            "saturated-fat": {"value": "0", "unit": "g", "source": "packaging"},
            "sugars": {"value": "0", "unit": "g", "source": "packaging"},
            "sodium": {"value": "0.002", "unit": "g", "source": "packaging"},
        },
        input_sets=[
            _pack_set(
                {
                    "energy-kj": ("0", "kJ"),
                    "saturated-fat": ("0", "g"),
                    "sugars": ("0", "g"),
                    "sodium": ("0.002", "g"),
                },
                per="100ml",
            )
        ],
    )
    assert water.scoreable is True
    assert water.score == Decimal("80.00")
    assert set(water.dimension_breakdown.keys()) == {"sodium"}
    assert water.total_dimensions_count == 1

    # 7. Beverage NNS penalty & Sweetener missing mandatory nutrient
    diet_soda = _eval_v36(
        code="3800000000208",
        per="100ml",
        categories_tags=["en:artificially-sweetened-beverages"],
        additives_tags=["en:e951", "en:e950"],
        agg_nutrients={
            "energy-kj": {"value": "0", "unit": "kJ", "source": "packaging"},
            "saturated-fat": {"value": "0", "unit": "g", "source": "packaging"},
            "added-sugars": {"value": "0", "unit": "g", "source": "packaging"},
            "sugars": {"value": "0", "unit": "g", "source": "packaging"},
            "sodium": {"value": "0.01", "unit": "g", "source": "packaging"},
            "proteins": {"value": "0", "unit": "g", "source": "packaging"},
        },
        input_sets=[
            _pack_set(
                {
                    "energy-kj": ("0", "kJ"),
                    "saturated-fat": ("0", "g"),
                    "added-sugars": ("0", "g"),
                    "sugars": ("0", "g"),
                    "sodium": ("0.01", "g"),
                    "proteins": ("0", "g"),
                },
                per="100ml",
            )
        ],
    )
    assert diet_soda.scoreable is True
    assert "nns_penalty_applied" in diet_soda.warnings
    assert diet_soda.score == Decimal("56.00") and diet_soda.score < water.score

    sugar_missing_energy = _eval_v36(
        code="3800000000209",
        categories_tags=["en:sugars"],
        agg_nutrients={
            "sugars": {"value": "100", "unit": "g", "source": "packaging"},
            "sodium": {"value": "0", "unit": "g", "source": "packaging"},
        },
        input_sets=[_pack_set({"sugars": ("100", "g"), "sodium": ("0", "g")})],
    )
    assert sugar_missing_energy.scoreable is False
    assert sugar_missing_energy.withholding_reason == "missing_mandatory_category_nutrient"

    # 8. Coverage evaluator fails closed on missing product_type (never defaults to "food")
    cov = evaluate_corpus_coverage_v3(
        [
            {
                "code": _valid_ean13("3800000000210"),
                "raw_payload": {
                    "status": "success",
                    "code": _valid_ean13("3800000000210"),
                    "product": {
                        "code": _valid_ean13("3800000000210"),
                        "schema_version": 1004,
                        "categories_tags": ["en:spring-waters"],
                        "nutrition": {"per": "100ml", "input_sets": []},
                    },
                },
            }
        ]
    )
    assert cov.scoreable_products == 0
    assert cov.skipped_or_unclassified_breakdown.get("missing_or_invalid_product_type") == 1
