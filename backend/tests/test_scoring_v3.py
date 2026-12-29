"""Comprehensive tests for OWL's Nest v3.0.0 available-data scoring engine & fallback."""

from __future__ import annotations

import json
from decimal import Decimal
from typing import Any

import httpx

from app.config import settings
from app.integrations.open_food_facts.bounded_json import parse_bounded_json_text
from app.integrations.open_food_facts.client import OFFClient
from app.integrations.open_food_facts.mapper import map_off_v36_product_response
from app.schemas.product import ProductScoringResponse
from app.services.normalisation import normalize_product
from app.services.scoring.dispatcher import (
    evaluate_score_for_source,
    evaluate_v3_score,
    get_engine,
    verify_persisted_scoring_snapshot,
)
from app.services.scoring.registry_v3 import DEFAULT_CATEGORY_REGISTRY_V3
from app.services.scoring.types import ENGINE_VERSION_V3
from app.services.scoring.v3 import verify_input_snapshot_hash_v3


def _v36_payload(
    *,
    code: str,
    categories_tags: list[str] | None,
    ts_cats: dict[str, dict[str, Any]] | None = None,
    input_sets: list[dict[str, Any]] | None = None,
    agg_nutrients: dict[str, dict[str, Any]] | None = None,
    per: str = "100g",
    additives_tags: list[str] | None = None,
    product_name: str = "Benchmark Item",
    product_type: str = "food",
    last_modified_t: int = 1798000000,
) -> dict[str, Any]:
    product: dict[str, Any] = {
        "code": code,
        "product_type": product_type,
        "schema_version": 1004,
        "product_name": product_name,
        "last_modified_t": last_modified_t,
    }
    if categories_tags is not None:
        product["categories_tags"] = categories_tags
    if ts_cats is not None:
        product["tags_sources"] = {"categories": ts_cats}
    if additives_tags is not None:
        product["additives_tags"] = additives_tags
    if input_sets is not None or agg_nutrients is not None:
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
    return {"code": code, "status": "success", "product": product}


def _eval_v3_raw(payload: dict[str, Any], *, source_host: str | None = None):
    raw_bytes = json.dumps(payload).encode("utf-8")
    code = str(payload["code"]).zfill(14)
    fetched = map_off_v36_product_response(
        raw_body=raw_bytes,
        http_status=200,
        expected_gtin14=code,
    )
    normalized = normalize_product(fetched)
    parsed_payload = parse_bounded_json_text(
        raw_bytes.decode("utf-8"),
        parse_float="decimal",
        reject_duplicate_keys=True,
        require_object_root=True,
    )
    return evaluate_v3_score(
        normalized,
        raw_payload=parsed_payload,
        source_host=source_host,
    )


def _pack_set(
    nutrients: dict[str, tuple[Any, str] | dict[str, Any]],
    *,
    per: str = "100g",
    source: str = "packaging",
    per_qty: Any = None,
    per_unit: str | None = None,
) -> dict[str, Any]:
    formatted: dict[str, dict[str, Any]] = {}
    for k, v in nutrients.items():
        if isinstance(v, dict):
            formatted[k] = {"source_per": per, **v} if "source_per" not in v else v
        else:
            formatted[k] = {"value": v[0], "unit": v[1], "source": source, "source_per": per}
    out: dict[str, Any] = {
        "source": source,
        "per": per,
        "preparation": "as_sold",
        "nutrients": formatted,
    }
    if per_qty is not None:
        out["per_quantity"] = per_qty
    if per_unit is not None:
        out["per_unit"] = per_unit
    return out


# ---------------------------------------------------------------------------
# 1. Production Defaults & Governance Invariants
# ---------------------------------------------------------------------------


def test_v3_preserves_production_defaults_and_zero_expert_approved_categories() -> None:
    """v3.0.0 integration must never silently switch production default from v2.0.0."""
    assert settings.scoring_v36_engine_version == "v2.0.0"
    assert DEFAULT_CATEGORY_REGISTRY_V3.approved_categories() == ()
    assert get_engine(ENGINE_VERSION_V3).engine_version == "v3.0.0"


# ---------------------------------------------------------------------------
# 2. All 13 Production Benchmark Products (v3.0.0 Verification)
# ---------------------------------------------------------------------------


def test_benchmark_all_13_production_products() -> None:
    """Verify exact v3.0.0 behavior across all 13 production benchmark scenarios."""
    # 1. Pazzta Masala Penne -> 60.00 (B), 100% direct coverage
    pazzta = _eval_v3_raw(
        _v36_payload(
            code="8901058003017",
            categories_tags=["en:pastas", "en:penne"],
            ts_cats={"packaging": {"tags": ["en:pastas", "en:penne"]}},
            agg_nutrients={
                "energy-kj": {"value": "1168", "unit": "kJ", "source": "packaging"},
                "saturated-fat": {"value": "1.5", "unit": "g", "source": "packaging"},
                "added-sugars": {"value": "3.1", "unit": "g", "source": "packaging"},
                "sodium": {"value": "0.803", "unit": "g", "source": "packaging"},
                "fiber": {"value": "3.5", "unit": "g", "source": "packaging"},
                "proteins": {"value": "8.9", "unit": "g", "source": "packaging"},
            },
            input_sets=[
                _pack_set(
                    {
                        "energy-kj": ("1168", "kJ"),
                        "saturated-fat": ("1.5", "g"),
                        "added-sugars": ("3.1", "g"),
                        "sodium": ("0.803", "g"),
                        "fiber": ("3.5", "g"),
                        "proteins": ("8.9", "g"),
                    }
                )
            ],
        )
    )
    assert pazzta.result.scoreable is True
    assert pazzta.result.score == Decimal("60.00")
    assert pazzta.result.grade == "B"
    assert pazzta.result.direct_coverage_percent == Decimal("100.00")
    assert pazzta.result.effective_coverage_percent == Decimal("100.00")
    assert pazzta.result.coverage_tier == "complete_direct"

    # 2. Lahori Zeera -> 46.00 (C) via total_sugars_fallback (83.33% direct / 100% effective)
    lahori = _eval_v3_raw(
        _v36_payload(
            code="8908013982646",
            per="100ml",
            categories_tags=["en:sodas", "en:carbonated-fruit-soft-drink"],
            ts_cats={"packaging": {"tags": ["en:sodas", "en:carbonated-fruit-soft-drink"]}},
            agg_nutrients={
                "energy-kj": {"value": "198", "unit": "kJ", "source": "packaging"},
                "saturated-fat": {"value": "0", "unit": "g", "source": "packaging"},
                "sugars": {"value": "11.8", "unit": "g", "source": "packaging"},
                "sodium": {"value": "0.1734", "unit": "g", "source": "packaging"},
                "fiber": {"value": "0", "unit": "g", "source": "packaging"},
                "proteins": {"value": "0.2", "unit": "g", "source": "packaging"},
            },
            input_sets=[
                _pack_set(
                    {
                        "energy-kj": ("198", "kJ"),
                        "saturated-fat": ("0", "g"),
                        "sugars": ("11.8", "g"),
                        "sodium": ("0.1734", "g"),
                        "fiber": ("0", "g"),
                        "proteins": ("0.2", "g"),
                    },
                    per="100ml",
                )
            ],
        )
    )
    assert lahori.result.scoreable is True
    assert lahori.result.score == Decimal("46.00")
    assert lahori.result.grade == "C"
    assert lahori.result.sugar_basis == "total_sugars_fallback"
    assert lahori.result.direct_coverage_percent == Decimal("83.33")
    assert lahori.result.effective_coverage_percent == Decimal("100.00")
    assert lahori.result.coverage_tier == "proxy_complete"
    assert lahori.result.dimension_breakdown["sugars_metric"] == "proxy_substituted"

    # 3. Little Hearts biscuits -> 26.00 (D), missing fiber, [26.00, 36.00]
    little_hearts = _eval_v3_raw(
        _v36_payload(
            code="8901063019249",
            categories_tags=["en:biscuits"],
            ts_cats={"packaging": {"tags": ["en:biscuits"]}},
            agg_nutrients={
                "energy-kcal": {"value": "486", "unit": "kcal", "source": "packaging"},
                "saturated-fat": {"value": "9.4", "unit": "g", "source": "packaging"},
                "sugars": {"value": "24.4", "unit": "g", "source": "packaging"},
                "added-sugars": {"value": "23", "unit": "g", "source": "packaging"},
                "sodium": {"value": "0.309", "unit": "g", "source": "packaging"},
                "proteins": {"value": "7.4", "unit": "g", "source": "packaging"},
            },
            input_sets=[
                _pack_set(
                    {
                        "energy-kcal": ("486", "kcal"),
                        "saturated-fat": ("9.4", "g"),
                        "sugars": ("24.4", "g"),
                        "added-sugars": ("23", "g"),
                        "sodium": ("0.309", "g"),
                        "proteins": ("7.4", "g"),
                    }
                )
            ],
        )
    )
    assert little_hearts.result.scoreable is True
    assert little_hearts.result.score == Decimal("26.00")
    assert little_hearts.result.grade == "D"
    assert little_hearts.result.score_floor == Decimal("26.00")
    assert little_hearts.result.score_ceiling == Decimal("36.00")
    assert little_hearts.result.coverage_tier == "high_partial"

    # 4. Nutella sweet spread -> 28.00 (D), full direct coverage via v3.6 input_sets
    nutella = _eval_v3_raw(
        _v36_payload(
            code="3017620422003",
            categories_tags=["en:chocolate-spreads", "en:confectionary-based-spreads"],
            ts_cats={"packaging": {"tags": ["en:confectionary-based-spreads"]}},
            agg_nutrients={
                "energy-kj": {"value": "2252", "unit": "kJ", "source": "manufacturer"},
                "saturated-fat": {"value": "10.6", "unit": "g", "source": "manufacturer"},
                "sugars": {"value": "56.3", "unit": "g", "source": "manufacturer"},
                "added-sugars": {"value": "52.13", "unit": "g", "source": "packaging"},
                "salt": {"value": "0.107", "unit": "g", "source": "manufacturer"},
                "fiber": {"value": "0", "unit": "g", "source": "packaging"},
                "proteins": {"value": "6.3", "unit": "g", "source": "manufacturer"},
            },
            input_sets=[
                _pack_set(
                    {
                        "energy-kj": ("2252", "kJ"),
                        "saturated-fat": ("10.6", "g"),
                        "sugars": ("56.3", "g"),
                        "added-sugars": ("52.13", "g"),
                        "salt": ("0.107", "g"),
                        "fiber": ("0", "g"),
                        "proteins": ("6.3", "g"),
                    }
                )
            ],
        )
    )
    assert nutella.result.scoreable is True
    assert nutella.result.score == Decimal("28.00")
    assert nutella.result.grade == "D"
    assert nutella.result.coverage_tier == "complete_direct"

    # 5. Melody Chocolate -> 19.00 (E), missing sodium & fiber, [16.00, 46.00]
    melody = _eval_v3_raw(
        _v36_payload(
            code="8901719130854",
            categories_tags=["en:chocolate-candies"],
            ts_cats={"packaging": {"tags": ["en:chocolate-candies"]}},
            agg_nutrients={
                "energy-kcal": {"value": "451", "unit": "kcal", "source": "packaging"},
                "saturated-fat": {"value": "7.2", "unit": "g", "source": "packaging"},
                "sugars": {"value": "54", "unit": "g", "source": "packaging"},
                "added-sugars": {"value": "43", "unit": "g", "source": "packaging"},
                "proteins": {"value": "2.5", "unit": "g", "source": "packaging"},
            },
            input_sets=[
                _pack_set(
                    {
                        "energy-kcal": ("451", "kcal"),
                        "saturated-fat": ("7.2", "g"),
                        "sugars": ("54", "g"),
                        "added-sugars": ("43", "g"),
                        "proteins": ("2.5", "g"),
                    }
                )
            ],
        )
    )
    assert melody.result.scoreable is True
    assert melody.result.score == Decimal("19.00")
    assert melody.result.grade == "E"
    assert melody.result.score_floor == Decimal("16.00")
    assert melody.result.score_ceiling == Decimal("46.00")
    assert melody.result.coverage_tier == "moderate_partial"

    # 6. Pazzta Cheese Macaroni -> withheld (only energy & protein valid; estimate added-sugars excluded)
    mac = _eval_v3_raw(
        _v36_payload(
            code="8901058003000",
            categories_tags=["en:pastas"],
            ts_cats={"packaging": {"tags": ["en:pastas"]}},
            agg_nutrients={
                "energy-kcal": {"value": "321.333", "unit": "kcal", "source": "packaging"},
                "energy-kj": {
                    "value": "1364.667",
                    "unit": "kJ",
                    "source": "packaging",
                    "modifier": "~",
                },
                "proteins": {"value": "10.667", "unit": "g", "source": "packaging"},
                "added-sugars": {"value": "5.55", "unit": "g", "source": "estimate"},
            },
            input_sets=[
                _pack_set({"energy-kcal": ("321.333", "kcal"), "proteins": ("10.667", "g")}),
                _pack_set({"added-sugars": ("5.55", "g")}, source="estimate"),
            ],
        )
    )
    assert mac.result.scoreable is False
    assert mac.result.withholding_reason == "missing_mandatory_category_nutrient"
    assert mac.result.dimension_breakdown["sugars_metric"] == "excluded_unreliable"

    # 7. Campa Cola -> withheld due to energy conflict (0 kJ vs 42 kcal)
    campa = _eval_v3_raw(
        _v36_payload(
            code="8904132975408",
            per="100ml",
            categories_tags=["en:sodas"],
            ts_cats={"packaging": {"tags": ["en:sodas"]}},
            agg_nutrients={
                "energy-kj": {"value": "0", "unit": "kJ", "source": "packaging"},
                "energy-kcal": {"value": "42", "unit": "kcal", "source": "packaging"},
                "saturated-fat": {"value": "0", "unit": "g", "source": "packaging"},
                "sugars": {"value": "10.6", "unit": "g", "source": "packaging"},
                "sodium": {"value": "0.01", "unit": "g", "source": "packaging"},
            },
            input_sets=[
                _pack_set(
                    {
                        "energy-kj": ("0", "kJ"),
                        "energy-kcal": ("42", "kcal"),
                        "saturated-fat": ("0", "g"),
                        "sugars": ("10.6", "g"),
                        "sodium": ("0.01", "g"),
                    },
                    per="100ml",
                )
            ],
        )
    )
    assert campa.result.scoreable is False
    assert campa.result.withholding_reason == "conflicting_nutrition_data"

    # 8. Maggi Masala Magic -> withheld (broad en:Food only in Gate 0)
    maggi_magic = _eval_v3_raw(
        _v36_payload(
            code="89080795",
            categories_tags=["en:Food"],
            ts_cats={"packaging": {"tags": ["en:Food"]}},
            agg_nutrients={
                "energy-kcal": {"value": "262", "unit": "kcal", "source": "packaging"},
                "salt": {"value": "0.6", "unit": "g", "source": "packaging"},
                "sodium": {"value": "10.916", "unit": "g", "source": "packaging"},
            },
            input_sets=[
                _pack_set(
                    {
                        "energy-kcal": ("262", "kcal"),
                        "salt": ("0.6", "g"),
                        "sodium": ("10.916", "g"),
                    }
                )
            ],
        )
    )
    assert maggi_magic.result.scoreable is False
    assert maggi_magic.result.withholding_reason == "insufficient_classification_evidence"

    # 9. Bingo Tedhe Medhe (en:snacks, en:salty-snacks) -> withheld on physically impossible sodium > 100g
    bingo = _eval_v3_raw(
        _v36_payload(
            code="8909081007163",
            categories_tags=["en:snacks", "en:salty-snacks"],
            ts_cats={"packaging": {"tags": ["en:snacks", "en:salty-snacks"]}},
            agg_nutrients={
                "energy-kcal": {"value": "541", "unit": "kcal", "source": "packaging"},
                "saturated-fat": {"value": "7.7", "unit": "g", "source": "packaging"},
                "sugars": {"value": "1.8", "unit": "g", "source": "packaging"},
                "sodium": {"value": "732.6", "unit": "g", "source": "packaging"},
                "proteins": {"value": "6.9", "unit": "g", "source": "packaging"},
            },
            input_sets=[
                _pack_set(
                    {
                        "energy-kcal": ("541", "kcal"),
                        "saturated-fat": ("7.7", "g"),
                        "sugars": ("1.8", "g"),
                        "sodium": ("732.6", "g"),
                        "proteins": ("6.9", "g"),
                    }
                )
            ],
        )
    )
    assert bingo.result.scoreable is False
    assert bingo.result.withholding_reason == "invalid_nutrient_value"

    # 10. Aloo Bhujia (cats=None -> Gate 0 withheld; AND Atwater sanity check catches 130 kcal vs 47.1g fat!)
    aloo_nocat = _eval_v3_raw(
        _v36_payload(
            code="8901414000056",
            categories_tags=None,
            agg_nutrients={
                "energy-kcal": {"value": "130", "unit": "kcal", "source": "packaging"},
                "fat": {"value": "47.1", "unit": "g", "source": "packaging"},
                "carbohydrates": {"value": "36", "unit": "g", "source": "packaging"},
                "saturated-fat": {"value": "12", "unit": "g", "source": "packaging"},
                "sodium": {"value": "0.8", "unit": "g", "source": "packaging"},
                "proteins": {"value": "8.7", "unit": "g", "source": "packaging"},
            },
            input_sets=[
                _pack_set(
                    {
                        "energy-kcal": ("130", "kcal"),
                        "fat": ("47.1", "g"),
                        "carbohydrates": ("36", "g"),
                        "saturated-fat": ("12", "g"),
                        "sodium": ("0.8", "g"),
                        "proteins": ("8.7", "g"),
                    }
                )
            ],
        )
    )
    assert aloo_nocat.result.scoreable is False
    assert aloo_nocat.result.withholding_reason == "insufficient_classification_evidence"

    aloo_atwater = _eval_v3_raw(
        _v36_payload(
            code="8901414000056",
            categories_tags=["en:savory-snacks"],
            ts_cats={"packaging": {"tags": ["en:savory-snacks"]}},
            agg_nutrients={
                "energy-kcal": {"value": "130", "unit": "kcal", "source": "packaging"},
                "fat": {"value": "47.1", "unit": "g", "source": "packaging"},
                "carbohydrates": {"value": "36", "unit": "g", "source": "packaging"},
                "saturated-fat": {"value": "12", "unit": "g", "source": "packaging"},
                "sodium": {"value": "0.8", "unit": "g", "source": "packaging"},
                "proteins": {"value": "8.7", "unit": "g", "source": "packaging"},
            },
            input_sets=[
                _pack_set(
                    {
                        "energy-kcal": ("130", "kcal"),
                        "fat": ("47.1", "g"),
                        "carbohydrates": ("36", "g"),
                        "saturated-fat": ("12", "g"),
                        "sodium": ("0.8", "g"),
                        "proteins": ("8.7", "g"),
                    }
                )
            ],
        )
    )
    assert aloo_atwater.result.scoreable is False
    assert aloo_atwater.result.withholding_reason == "conflicting_nutrition_data"

    # 11. Energy Sparkling (cats=None) -> withheld
    energy_drink = _eval_v3_raw(
        _v36_payload(
            code="8850228008423",
            categories_tags=None,
            agg_nutrients={"energy-kcal": {"value": "6", "unit": "kcal", "source": "packaging"}},
            input_sets=[_pack_set({"energy-kcal": ("6", "kcal")})],
        )
    )
    assert energy_drink.result.scoreable is False
    assert energy_drink.result.withholding_reason == "insufficient_classification_evidence"

    # 12. Pizza Chilli Flakes -> active condiments profile withholds estimate-only energy
    chilli_flakes = _eval_v3_raw(
        _v36_payload(
            code="8906066206191",
            categories_tags=["en:condiments"],
            ts_cats={"packaging": {"tags": ["en:condiments"]}},
            agg_nutrients={"energy-kj": {"value": "1200", "unit": "kJ", "source": "estimate"}},
            input_sets=[_pack_set({"energy-kj": ("1200", "kJ")}, source="estimate")],
        )
    )
    assert chilli_flakes.result.scoreable is False
    assert chilli_flakes.result.withholding_reason == "only_estimated_nutrition_available"

    # 13. Hershey's empty stub -> withheld
    hersheys = _eval_v3_raw(_v36_payload(code="8901071701938", categories_tags=None))
    assert hersheys.result.scoreable is False
    assert hersheys.result.withholding_reason == "insufficient_classification_evidence"


# ---------------------------------------------------------------------------
# 3. Newly Supported & Deferred Categories
# ---------------------------------------------------------------------------


def test_newly_supported_and_deferred_categories() -> None:
    """Verify noodles, snacks, cereals, yogurts, fruit juices, NNS, dairy milk, oils."""
    # Instant noodles (full) -> scored
    noodles = _eval_v3_raw(
        _v36_payload(
            code="8901058000009",
            categories_tags=["en:instant-noodles"],
            ts_cats={"packaging": {"tags": ["en:instant-noodles"]}},
            agg_nutrients={
                "energy-kj": {"value": "1850", "unit": "kJ", "source": "packaging"},
                "saturated-fat": {"value": "6.5", "unit": "g", "source": "packaging"},
                "sugars": {"value": "2.0", "unit": "g", "source": "packaging"},
                "sodium": {"value": "1.1", "unit": "g", "source": "packaging"},
                "fiber": {"value": "2.0", "unit": "g", "source": "packaging"},
                "proteins": {"value": "9.0", "unit": "g", "source": "packaging"},
            },
            input_sets=[
                _pack_set(
                    {
                        "energy-kj": ("1850", "kJ"),
                        "saturated-fat": ("6.5", "g"),
                        "sugars": ("2.0", "g"),
                        "sodium": ("1.1", "g"),
                        "fiber": ("2.0", "g"),
                        "proteins": ("9.0", "g"),
                    }
                )
            ],
        )
    )
    assert noodles.result.scoreable is True
    assert noodles.result.category_id == "provisional_noodles_and_pasta_100g"

    # 100% Fruit Juice MUST use total sugars even when added_sugars = 0
    orange_juice = _eval_v3_raw(
        _v36_payload(
            code="0012345678905",
            per="100ml",
            categories_tags=["en:orange-juices"],
            ts_cats={"packaging": {"tags": ["en:orange-juices"]}},
            agg_nutrients={
                "energy-kj": {"value": "180", "unit": "kJ", "source": "packaging"},
                "saturated-fat": {"value": "0", "unit": "g", "source": "packaging"},
                "sugars": {"value": "9.5", "unit": "g", "source": "packaging"},
                "added-sugars": {"value": "0", "unit": "g", "source": "packaging"},
                "sodium": {"value": "0.002", "unit": "g", "source": "packaging"},
                "proteins": {"value": "0.7", "unit": "g", "source": "packaging"},
            },
            input_sets=[
                _pack_set(
                    {
                        "energy-kj": ("180", "kJ"),
                        "saturated-fat": ("0", "g"),
                        "sugars": ("9.5", "g"),
                        "added-sugars": ("0", "g"),
                        "sodium": ("0.002", "g"),
                        "proteins": ("0.7", "g"),
                    },
                    per="100ml",
                )
            ],
        )
    )
    assert orange_juice.result.scoreable is True
    assert orange_juice.result.sugar_basis == "total_sugars_free_sugars"
    assert orange_juice.result.score is not None and orange_juice.result.score < Decimal("60.00")

    # Plain drinking water -> 80.00 (A)
    water = _eval_v3_raw(
        _v36_payload(
            code="0012345678912",
            per="100ml",
            categories_tags=["en:spring-natural-waters"],
            ts_cats={"packaging": {"tags": ["en:spring-natural-waters"]}},
            agg_nutrients={
                "energy-kj": {"value": "0", "unit": "kJ", "source": "packaging"},
                "saturated-fat": {"value": "0", "unit": "g", "source": "packaging"},
                "sugars": {"value": "0", "unit": "g", "source": "packaging"},
                "sodium": {"value": "0.005", "unit": "g", "source": "packaging"},
            },
            input_sets=[
                _pack_set(
                    {
                        "energy-kj": ("0", "kJ"),
                        "saturated-fat": ("0", "g"),
                        "sugars": ("0", "g"),
                        "sodium": ("0.005", "g"),
                    },
                    per="100ml",
                )
            ],
        )
    )
    assert water.result.scoreable is True
    assert water.result.score == Decimal("80.00")
    assert water.result.grade == "A"

    # NNS Diet Soda -> receives dedicated penalty-based score strictly below plain water
    diet_soda = _eval_v3_raw(
        _v36_payload(
            code="0012345678929",
            per="100ml",
            categories_tags=["en:sodas"],
            ts_cats={"packaging": {"tags": ["en:sodas"]}},
            additives_tags=["en:e950", "en:e951"],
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
    assert diet_soda.result.grade != "A"

    # Stage 2B active families (milk, cheese, oils) still withhold when mandatory facts are missing
    for cat_tag, expected_reason in (
        ("en:milks", "missing_mandatory_category_nutrient"),
        ("en:cheeses", "missing_mandatory_category_nutrient"),
        ("en:vegetable-oils", "missing_mandatory_category_nutrient"),
    ):
        sparse = _eval_v3_raw(
            _v36_payload(
                code="0012345678936",
                per="100g",
                categories_tags=[cat_tag],
                ts_cats={"packaging": {"tags": [cat_tag]}},
                agg_nutrients={"energy-kj": {"value": "250", "unit": "kJ", "source": "packaging"}},
                input_sets=[_pack_set({"energy-kj": ("250", "kJ")}, per="100g")],
            )
        )
        assert sparse.result.scoreable is False
        assert sparse.result.withholding_reason == expected_reason


# ---------------------------------------------------------------------------
# 4. Adversarial Gaming, Calibration & No-Grade-A Guard
# ---------------------------------------------------------------------------


def test_adversarial_gaming_and_no_grade_a_on_partial_negatives() -> None:
    """Omitting category-critical nutrients fails closed; partial negatives cannot earn Grade A."""
    # Healthy Oats missing sodium: cap_on_observed preserves protein bonus, scores 76.40 (B), NO Grade A
    oats_partial = _eval_v3_raw(
        _v36_payload(
            code="0012345678943",
            categories_tags=["en:rolled-oats"],
            ts_cats={"packaging": {"tags": ["en:rolled-oats"]}},
            agg_nutrients={
                "energy-kj": {"value": "1550", "unit": "kJ", "source": "packaging"},
                "saturated-fat": {"value": "1.2", "unit": "g", "source": "packaging"},
                "sugars": {"value": "1.1", "unit": "g", "source": "packaging"},
                "fiber": {"value": "10.0", "unit": "g", "source": "packaging"},
                "proteins": {"value": "13.0", "unit": "g", "source": "packaging"},
            },
            input_sets=[
                _pack_set(
                    {
                        "energy-kj": ("1550", "kJ"),
                        "saturated-fat": ("1.2", "g"),
                        "sugars": ("1.1", "g"),
                        "fiber": ("10.0", "g"),
                        "proteins": ("13.0", "g"),
                    }
                )
            ],
        )
    )
    assert oats_partial.result.scoreable is True
    assert oats_partial.result.score == Decimal("76.40")
    assert oats_partial.result.grade == "B"
    assert oats_partial.result.protein_capped is False

    # Partial legume/vegetable that would hit >=80 is strictly clamped to 79.99 (B)
    super_partial_bread = _eval_v3_raw(
        _v36_payload(
            code="0012345678950",
            categories_tags=["en:whole-wheat-breads"],
            ts_cats={"packaging": {"tags": ["en:whole-wheat-breads"]}},
            agg_nutrients={
                "energy-kj": {"value": "300", "unit": "kJ", "source": "packaging"},
                "saturated-fat": {"value": "0.2", "unit": "g", "source": "packaging"},
                "sugars": {"value": "0.5", "unit": "g", "source": "packaging"},
                "fiber": {"value": "6.0", "unit": "g", "source": "packaging"},
                "proteins": {"value": "10.0", "unit": "g", "source": "packaging"},
            },
            input_sets=[
                _pack_set(
                    {
                        "energy-kj": ("300", "kJ"),
                        "saturated-fat": ("0.2", "g"),
                        "sugars": ("0.5", "g"),
                        "fiber": ("6.0", "g"),
                        "proteins": ("10.0", "g"),
                    }
                )
            ],
        )
    )
    assert super_partial_bread.result.scoreable is True
    assert super_partial_bread.result.score == Decimal("79.99")
    assert super_partial_bread.result.grade == "B"
    assert "grade_capped_to_b_partial_negative_coverage" in super_partial_bread.result.warnings

    # Snack missing sodium fails mandatory category anchor even with 5/6 other metrics
    chips_hiding_sodium = _eval_v3_raw(
        _v36_payload(
            code="0012345678967",
            categories_tags=["en:potato-chips"],
            ts_cats={"packaging": {"tags": ["en:potato-chips"]}},
            agg_nutrients={
                "energy-kj": {"value": "2200", "unit": "kJ", "source": "packaging"},
                "saturated-fat": {"value": "3.0", "unit": "g", "source": "packaging"},
                "sugars": {"value": "1.0", "unit": "g", "source": "packaging"},
                "fiber": {"value": "3.0", "unit": "g", "source": "packaging"},
                "proteins": {"value": "6.0", "unit": "g", "source": "packaging"},
            },
            input_sets=[
                _pack_set(
                    {
                        "energy-kj": ("2200", "kJ"),
                        "saturated-fat": ("3.0", "g"),
                        "sugars": ("1.0", "g"),
                        "fiber": ("3.0", "g"),
                        "proteins": ("6.0", "g"),
                    }
                )
            ],
        )
    )
    assert chips_hiding_sodium.result.scoreable is False
    assert chips_hiding_sodium.result.withholding_reason == "missing_mandatory_category_nutrient"

    # Snapshot hash verification & Pydantic API response round-trip
    assert verify_input_snapshot_hash_v3(
        oats_partial.input_snapshot, oats_partial.result.input_hash
    )
    assert verify_persisted_scoring_snapshot(
        "v3.0.0", oats_partial.input_snapshot, oats_partial.result.input_hash
    )
    api_schema = ProductScoringResponse(
        engine_version=oats_partial.result.engine_version,  # type: ignore[arg-type]
        scoreable=oats_partial.result.scoreable,
        profile=oats_partial.result.profile,  # type: ignore[arg-type]
        basis=oats_partial.result.basis,
        sugar_basis=oats_partial.result.sugar_basis,
        is_interval=oats_partial.result.is_interval,
        score=oats_partial.result.score,
        score_min=oats_partial.result.score_min,
        score_max=oats_partial.result.score_max,
        grade=oats_partial.result.grade,
        grade_min=oats_partial.result.grade_min,
        grade_max=oats_partial.result.grade_max,
        withholding_reason=oats_partial.result.withholding_reason,
        missing_inputs=list(oats_partial.result.missing_inputs),
        warnings=list(oats_partial.result.warnings),
        negative_points=oats_partial.result.negative_points,
        positive_points_min=oats_partial.result.positive_points_min,
        positive_points_max=oats_partial.result.positive_points_max,
        protein_capped=oats_partial.result.protein_capped,
        classification_domain=oats_partial.result.classification_domain,
        category_id=oats_partial.result.category_id,
        policy_status=oats_partial.result.policy_status,
        direct_coverage_percent=oats_partial.result.direct_coverage_percent,
        effective_coverage_percent=oats_partial.result.effective_coverage_percent,
        coverage_tier=oats_partial.result.coverage_tier,
        available_dimensions_count=oats_partial.result.available_dimensions_count,
        total_dimensions_count=oats_partial.result.total_dimensions_count,
        dimension_breakdown=dict(oats_partial.result.dimension_breakdown),
        score_floor=oats_partial.result.score_floor,
        score_ceiling=oats_partial.result.score_ceiling,
        explanation_summary=oats_partial.result.explanation_summary,
        computed_at="2026-12-29T12:00:00Z",  # type: ignore[arg-type]
    )
    assert api_schema.score == Decimal("76.40")
    assert api_schema.coverage_tier == "high_partial"


# ---------------------------------------------------------------------------
# 5. Guarded OFF v3 Fallback Tests
# ---------------------------------------------------------------------------


async def test_off_v3_fallback_only_when_v36_empty_and_fresh() -> None:
    """v3.6 empty nutrition triggers guarded v3 fallback; estimate-only v3.6 & stale v3 do not."""
    import socket

    async def _dns(_h: str, port: int) -> list[Any]:
        return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("213.36.253.214", port))]

    def _handler(request: httpx.Request) -> httpx.Response:
        if "/api/v3.6/product/0012345678905" in str(request.url):
            return httpx.Response(
                200,
                content=json.dumps(
                    {
                        "code": "0012345678905",
                        "status": "success",
                        "product": {
                            "code": "0012345678905",
                            "product_type": "food",
                            "schema_version": 1004,
                            "last_modified_t": 1798000000,
                            "categories_tags": ["en:pastas"],
                            "nutrition": None,
                        },
                    }
                ).encode("utf-8"),
            )
        if "/api/v3/product/0012345678905" in str(request.url):
            return httpx.Response(
                200,
                content=json.dumps(
                    {
                        "code": "0012345678905",
                        "status": "success",
                        "product": {
                            "code": "0012345678905",
                            "product_type": "food",
                            "schema_version": 999,
                            "last_modified_t": 1798000000,
                            "categories_tags": ["en:pastas"],
                            "nutriments": {
                                "energy-kcal_100g": 280,
                                "saturated-fat_100g": 1.5,
                                "sugars_100g": 3.0,
                                "sodium_100g": 0.4,
                                "fiber_100g": 3.5,
                                "proteins_100g": 9.0,
                            },
                        },
                    }
                ).encode("utf-8"),
            )
        # Estimate-only v3.6 must NEVER fall back to v3
        if "/api/v3.6/product/8906066206191" in str(request.url):
            return httpx.Response(
                200,
                content=json.dumps(
                    _v36_payload(
                        code="8906066206191",
                        categories_tags=["en:condiments"],
                        agg_nutrients={
                            "energy-kj": {"value": "1200", "unit": "kJ", "source": "estimate"}
                        },
                        input_sets=[_pack_set({"energy-kj": ("1200", "kJ")}, source="estimate")],
                    )
                ).encode("utf-8"),
            )
        raise AssertionError(f"Unexpected OFF URL: {request.url}")

    async with httpx.AsyncClient(
        transport=httpx.MockTransport(_handler), follow_redirects=False
    ) as raw_http:
        client = OFFClient(
            http_client=raw_http,
            dns_resolver=_dns,
            retry_jitter_max_seconds=0.0,
            v36_enabled=True,
        )
        # Empty v3.6 falls back cleanly to v3, scored by v3.0.0 as proxy_substituted
        fetched_fb = await client.fetch_product(
            lookup_barcode="0012345678905",
            expected_gtin14="00012345678905",
            allow_v3_fallback=True,
        )
        assert fetched_fb.source_api_version == "v3"
        assert any(w.get("id") == "off_v3_fallback_used" for w in fetched_fb.source_warnings)
        norm_fb = normalize_product(fetched_fb)
        v3_res = evaluate_score_for_source(
            norm_fb,
            raw_payload=fetched_fb.raw_payload,
            v36_engine_version="v3.0.0",
        )
        assert v3_res.result.scoreable is True
        assert getattr(v3_res.result, "coverage_tier", None) == "proxy_complete"
        assert "legacy_off_v3_source" in v3_res.result.warnings

        # Non-empty estimate v3.6 stays on v3.6 (never touches /api/v3/)
        fetched_est = await client.fetch_product(
            lookup_barcode="8906066206191",
            expected_gtin14="08906066206191",
            allow_v3_fallback=True,
        )
        assert fetched_est.source_api_version == "v3.6"


# ---------------------------------------------------------------------------
# 6. Partial-Score Policy-Ceiling Invariant & Exact Boundary Tests (BLOCKER-1)
# ---------------------------------------------------------------------------


def _eval_v3_with_custom_registry(
    payload: dict[str, Any],
    *,
    profile_id: str,
    shrinkage_alpha: Decimal,
    shrinkage_anchor: Decimal,
):
    """Evaluate a v3.6 payload against a cloned registry with tuned shrinkage for boundary tests."""
    from dataclasses import replace

    from app.services.scoring.adapter_v3 import build_scoring_input_v3
    from app.services.scoring.registry_v3 import (
        CategoryRegistrySnapshotV3,
        ProfileRegistrySnapshotV3,
    )
    from app.services.scoring.v3 import ScoreEngineV3

    raw_bytes = json.dumps(payload).encode("utf-8")
    code = str(payload["code"]).zfill(14)
    fetched = map_off_v36_product_response(
        raw_body=raw_bytes,
        http_status=200,
        expected_gtin14=code,
    )
    normalized = normalize_product(fetched)
    parsed_payload = parse_bounded_json_text(
        raw_bytes.decode("utf-8"),
        parse_float="decimal",
        reject_duplicate_keys=True,
        require_object_root=True,
    )

    base_reg = DEFAULT_CATEGORY_REGISTRY_V3
    new_profiles = tuple(
        replace(
            p,
            shrinkage_alpha=shrinkage_alpha,
            shrinkage_anchor=shrinkage_anchor,
        )
        if p.profile_id == profile_id
        else p
        for p in base_reg.profile_registry.profiles
    )
    custom_reg = CategoryRegistrySnapshotV3(
        registry_version=base_reg.registry_version,
        profile_registry=ProfileRegistrySnapshotV3(
            registry_version=base_reg.profile_registry.registry_version,
            profiles=new_profiles,
        ),
        categories=base_reg.categories,
        leaf_to_parent_map=base_reg.leaf_to_parent_map,
        hierarchy_ancestors=base_reg.hierarchy_ancestors,
        hierarchy_hash=base_reg.hierarchy_hash,
    )
    s_in = build_scoring_input_v3(
        normalized,
        raw_payload=parsed_payload,
        registry=custom_reg,
    )
    return ScoreEngineV3(registry=custom_reg).evaluate_score(s_in)


def test_partial_policy_ceiling_preserves_interval_invariant_solid_and_beverage() -> None:
    """Verify score_floor <= score <= score_ceiling across reported failure modes & boundaries."""
    # 1. Solid profile reproducing the Stage 2A reported failure (floor=80.00 > score=79.99):
    #    3/4 negatives = 0 pts (sodium missing), fiber=5, proteins=10 -> raw_floor=80.00, raw_score=87.40
    solid_failure_repro = _eval_v3_raw(
        _v36_payload(
            code="0012345678905",
            categories_tags=["en:breakfast-cereals"],
            ts_cats={"packaging": {"tags": ["en:breakfast-cereals"]}},
            agg_nutrients={
                "energy-kj": {"value": "100", "unit": "kJ", "source": "packaging"},
                "saturated-fat": {"value": "0.1", "unit": "g", "source": "packaging"},
                "added-sugars": {"value": "0", "unit": "g", "source": "packaging"},
                "fiber": {"value": "5.0", "unit": "g", "source": "packaging"},
                "proteins": {"value": "10.0", "unit": "g", "source": "packaging"},
            },
            input_sets=[
                _pack_set(
                    {
                        "energy-kj": ("100", "kJ"),
                        "saturated-fat": ("0.1", "g"),
                        "added-sugars": ("0", "g"),
                        "fiber": ("5.0", "g"),
                        "proteins": ("10.0", "g"),
                    }
                )
            ],
        )
    ).result
    assert solid_failure_repro.scoreable is True
    assert solid_failure_repro.scoreability_tier == "partial"
    assert solid_failure_repro.score == Decimal("79.99")
    assert solid_failure_repro.grade == "B"
    assert solid_failure_repro.score_floor == Decimal("79.99")
    assert solid_failure_repro.score_ceiling == Decimal("79.99")
    assert (
        solid_failure_repro.score_floor
        <= solid_failure_repro.score
        <= solid_failure_repro.score_ceiling
    )
    assert "grade_capped_to_b_partial_negative_coverage" in solid_failure_repro.warnings

    # 2. Beverage profile reproducing the Stage 2A reported failure (floor=80.00 > score=79.99):
    #    100% juice with energy=1 kJ (0 pts), sat_fat=0.1g (0 pts), sugars=0g (0 pts), sodium missing
    bev_failure_repro = _eval_v3_raw(
        _v36_payload(
            code="0012345678912",
            per="100ml",
            categories_tags=["en:fruit-juices"],
            ts_cats={"packaging": {"tags": ["en:fruit-juices"]}},
            agg_nutrients={
                "energy-kj": {"value": "1", "unit": "kJ", "source": "packaging"},
                "saturated-fat": {"value": "0.1", "unit": "g", "source": "packaging"},
                "sugars": {"value": "0", "unit": "g", "source": "packaging"},
                "fiber": {"value": "5.0", "unit": "g", "source": "packaging"},
                "proteins": {"value": "10.0", "unit": "g", "source": "packaging"},
            },
            input_sets=[
                _pack_set(
                    {
                        "energy-kj": ("1", "kJ"),
                        "saturated-fat": ("0.1", "g"),
                        "sugars": ("0", "g"),
                        "fiber": ("5.0", "g"),
                        "proteins": ("10.0", "g"),
                    },
                    per="100ml",
                )
            ],
        )
    ).result
    assert bev_failure_repro.scoreable is True
    assert bev_failure_repro.scoreability_tier == "partial"
    assert bev_failure_repro.score == Decimal("79.99")
    assert bev_failure_repro.grade == "B"
    assert bev_failure_repro.score_floor == Decimal("79.99")
    assert bev_failure_repro.score_ceiling == Decimal("79.99")
    assert (
        bev_failure_repro.score_floor <= bev_failure_repro.score <= bev_failure_repro.score_ceiling
    )
    assert "grade_capped_to_b_partial_negative_coverage" in bev_failure_repro.warnings

    # Beverage partial with raw_score_floor below cap (100 kJ -> N_energy=3, N_worst=13 -> floor=64.00)
    bev_partial_below_floor_cap = _eval_v3_raw(
        _v36_payload(
            code="0012345678929",
            per="100ml",
            categories_tags=["en:fruit-juices"],
            ts_cats={"packaging": {"tags": ["en:fruit-juices"]}},
            agg_nutrients={
                "energy-kj": {"value": "100", "unit": "kJ", "source": "packaging"},
                "saturated-fat": {"value": "0.1", "unit": "g", "source": "packaging"},
                "sugars": {"value": "0", "unit": "g", "source": "packaging"},
                "fiber": {"value": "5.0", "unit": "g", "source": "packaging"},
                "proteins": {"value": "10.0", "unit": "g", "source": "packaging"},
            },
            input_sets=[
                _pack_set(
                    {
                        "energy-kj": ("100", "kJ"),
                        "saturated-fat": ("0.1", "g"),
                        "sugars": ("0", "g"),
                        "fiber": ("5.0", "g"),
                        "proteins": ("10.0", "g"),
                    },
                    per="100ml",
                )
            ],
        )
    ).result
    assert bev_partial_below_floor_cap.score == Decimal("79.99")
    assert bev_partial_below_floor_cap.score_floor == Decimal("64.00")
    assert bev_partial_below_floor_cap.score_ceiling == Decimal("79.99")
    assert (
        bev_partial_below_floor_cap.score_floor
        <= bev_partial_below_floor_cap.score
        <= bev_partial_below_floor_cap.score_ceiling
    )


def test_partial_policy_ceiling_exact_boundary_80_vs_79_99_and_uncapped_cases() -> None:
    """Verify exact 80.00 vs 79.99 boundary, reliable scores, and uncapped partial scores."""
    solid_payload = _v36_payload(
        code="0012345678936",
        categories_tags=["en:breakfast-cereals"],
        ts_cats={"packaging": {"tags": ["en:breakfast-cereals"]}},
        agg_nutrients={
            "energy-kj": {"value": "100", "unit": "kJ", "source": "packaging"},
            "saturated-fat": {"value": "0.1", "unit": "g", "source": "packaging"},
            "added-sugars": {"value": "0", "unit": "g", "source": "packaging"},
            "fiber": {"value": "5.0", "unit": "g", "source": "packaging"},
            "proteins": {"value": "4.9", "unit": "g", "source": "packaging"},  # p_prot=3 -> P=8
        },
        input_sets=[
            _pack_set(
                {
                    "energy-kj": ("100", "kJ"),
                    "saturated-fat": ("0.1", "g"),
                    "added-sugars": ("0", "g"),
                    "fiber": ("5.0", "g"),
                    "proteins": ("4.9", "g"),
                }
            )
        ],
    )
    bev_payload = _v36_payload(
        code="0012345678943",
        per="100ml",
        categories_tags=["en:fruit-juices"],
        ts_cats={"packaging": {"tags": ["en:fruit-juices"]}},
        agg_nutrients={
            "energy-kj": {"value": "1", "unit": "kJ", "source": "packaging"},
            "saturated-fat": {"value": "0.1", "unit": "g", "source": "packaging"},
            "sugars": {"value": "0", "unit": "g", "source": "packaging"},
            "fiber": {"value": "5.0", "unit": "g", "source": "packaging"},
            "proteins": {"value": "2.1", "unit": "g", "source": "packaging"},  # p_prot=3 -> P=8
        },
        input_sets=[
            _pack_set(
                {
                    "energy-kj": ("1", "kJ"),
                    "saturated-fat": ("0.1", "g"),
                    "sugars": ("0", "g"),
                    "fiber": ("5.0", "g"),
                    "proteins": ("2.1", "g"),
                },
                per="100ml",
            )
        ],
    )

    for profile_id, payload in (
        ("general_solid_foods_100g", solid_payload),
        ("fruit_juices_100ml", bev_payload),
    ):
        # 3a. Exact mathematical score == 80.00 (N_eff = 8.00, P = 8 -> 80.00): must cap to 79.99 / B
        at_80 = _eval_v3_with_custom_registry(
            payload,
            profile_id=profile_id,
            shrinkage_alpha=Decimal("0"),
            shrinkage_anchor=Decimal("0.80"),
        )
        assert at_80.score == Decimal("79.99")
        assert at_80.grade == "B"
        assert at_80.score_floor == Decimal("76.00")  # N_worst=10, P=8 -> (40 - 2)*2 = 76.00
        assert at_80.score_ceiling == Decimal("79.99")  # raw 100.00 policy-capped to 79.99
        assert at_80.score_floor <= at_80.score <= at_80.score_ceiling
        assert "grade_capped_to_b_partial_negative_coverage" in at_80.warnings

        # 3b. Exact mathematical score == 79.99 (N_eff = 8.005, P = 8 -> 79.99): stays 79.99 / B, NOT point-capped
        at_79_99 = _eval_v3_with_custom_registry(
            payload,
            profile_id=profile_id,
            shrinkage_alpha=Decimal("0"),
            shrinkage_anchor=Decimal("0.8005"),
        )
        assert at_79_99.score == Decimal("79.99")
        assert at_79_99.grade == "B"
        assert at_79_99.score_floor == Decimal("76.00")
        assert at_79_99.score_ceiling == Decimal("79.99")
        assert at_79_99.score_floor <= at_79_99.score <= at_79_99.score_ceiling
        assert "grade_capped_to_b_partial_negative_coverage" not in at_79_99.warnings

    # 4. Normal reliable complete-label scores (including exact 80.00 Grade A uncapped)
    reliable_solid = _eval_v3_raw(
        _v36_payload(
            code="0012345678950",
            categories_tags=["en:breakfast-cereals"],
            ts_cats={"packaging": {"tags": ["en:breakfast-cereals"]}},
            agg_nutrients={
                "energy-kj": {"value": "1000", "unit": "kJ", "source": "packaging"},  # 2 pts
                "saturated-fat": {"value": "1.5", "unit": "g", "source": "packaging"},  # 1 pt
                "added-sugars": {"value": "3.0", "unit": "g", "source": "packaging"},  # 1 pt
                "sodium": {"value": "0.10", "unit": "g", "source": "packaging"},  # 1 pt -> N=5
                "fiber": {"value": "5.0", "unit": "g", "source": "packaging"},  # 5 pts -> P=5
                "proteins": {"value": "1.0", "unit": "g", "source": "packaging"},  # 0 pts
            },
            input_sets=[
                _pack_set(
                    {
                        "energy-kj": ("1000", "kJ"),
                        "saturated-fat": ("1.5", "g"),
                        "added-sugars": ("3.0", "g"),
                        "sodium": ("0.10", "g"),
                        "fiber": ("5.0", "g"),
                        "proteins": ("1.0", "g"),
                    }
                )
            ],
        )
    ).result
    assert reliable_solid.scoreable is True
    assert reliable_solid.scoreability_tier == "reliable"
    assert reliable_solid.score == Decimal("80.00")
    assert reliable_solid.grade == "A"
    assert reliable_solid.score_floor == Decimal("80.00")
    assert reliable_solid.score_ceiling == Decimal("80.00")
    assert reliable_solid.score_floor <= reliable_solid.score <= reliable_solid.score_ceiling
    assert "grade_capped_to_b_partial_negative_coverage" not in reliable_solid.warnings

    # 5. Partial score where policy ceiling does NOT activate (raw_score_ceiling < 80.00)
    partial_uncapped = _eval_v3_raw(
        _v36_payload(
            code="0012345678974",
            categories_tags=["en:biscuits"],
            ts_cats={"packaging": {"tags": ["en:biscuits"]}},
            agg_nutrients={
                "energy-kj": {"value": "1700", "unit": "kJ", "source": "packaging"},  # 5 pts
                "saturated-fat": {"value": "6.5", "unit": "g", "source": "packaging"},  # 6 pts
                "added-sugars": {
                    "value": "16.0",
                    "unit": "g",
                    "source": "packaging",
                },  # 6 pts (N_avail=17)
                "fiber": {
                    "value": "2.0",
                    "unit": "g",
                    "source": "packaging",
                },  # 2 pts; sodium+protein missing
            },
            input_sets=[
                _pack_set(
                    {
                        "energy-kj": ("1700", "kJ"),
                        "saturated-fat": ("6.5", "g"),
                        "added-sugars": ("16.0", "g"),
                        "fiber": ("2.0", "g"),
                    }
                )
            ],
        )
    ).result
    assert partial_uncapped.scoreable is True
    assert partial_uncapped.scoreability_tier == "partial"
    assert partial_uncapped.score is not None and partial_uncapped.score < Decimal("79.99")
    assert partial_uncapped.score_ceiling is not None and partial_uncapped.score_ceiling < Decimal(
        "79.99"
    )
    assert partial_uncapped.score_floor <= partial_uncapped.score <= partial_uncapped.score_ceiling
    assert "grade_capped_to_b_partial_negative_coverage" not in partial_uncapped.warnings
