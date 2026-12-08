"""Offline unit tests for Stage 2 ingredient normalization (D-M1-02 and D-M1-06)."""

from __future__ import annotations

import json
from dataclasses import FrozenInstanceError
from decimal import Decimal
from typing import Any

import pytest

from app.integrations.open_food_facts.schemas import OFFFetchedProduct, OFFProductRaw
from app.services.ingredient_processor import normalize_ingredients
from app.services.normalization_types import (
    IngredientProcessingResult,
    NormalizedIngredientItem,
    NormalizedIngredientNode,
)


def _make_raw_product(
    *,
    lang: str | None = "en",
    ingredients_text: str | None = None,
    ingredients: list[dict[str, Any]] | None = None,
    states_tags: list[str] | None = None,
) -> OFFProductRaw:
    return OFFProductRaw(
        code="3017620422003",
        product_type="food",
        product_name="Test Food",
        lang=lang,
        ingredients_text=ingredients_text,
        ingredients=ingredients,
        states_tags=states_tags,
    )


def _assert_db_invariants(result: IngredientProcessingResult) -> None:
    """Assert every NormalizedIngredientItem matches ProductIngredient DB constraints."""
    assert len(result.items) == 1
    item = result.items[0]
    assert isinstance(item, NormalizedIngredientItem)
    assert 1 <= len(item.language) <= 10
    assert len(item.source_name) <= 50
    assert item.parse_status in ("parsed", "raw_only", "unknown", "not_declared", "unparseable")
    # Unverified OFF ingestion must never fabricate 'not_declared'
    assert item.parse_status != "not_declared"

    serialized = item.parsed_items_to_json()
    if serialized is not None:
        dumped = json.dumps(serialized)
        loaded = json.loads(dumped)
        assert isinstance(loaded, list)
        assert len(loaded) >= 1


def test_ingredient_types_are_deeply_immutable() -> None:
    """Ingredient result, item, and nested nodes reject attribute mutation."""
    result = normalize_ingredients(
        _make_raw_product(
            ingredients_text="Sugar, Cocoa",
            ingredients=[
                {
                    "id": "en:sugar",
                    "text": "Sugar",
                    "percent_estimate": Decimal("52.50"),
                    "ingredients": [{"id": "en:sucrose", "text": "Sucrose"}],
                }
            ],
        )
    )
    assert isinstance(result, IngredientProcessingResult)
    with pytest.raises(FrozenInstanceError):
        result.warnings = ("mutated",)  # type: ignore[misc]
    with pytest.raises(FrozenInstanceError):
        result.items[0].parse_status = "unknown"  # type: ignore[misc]
    assert result.items[0].parsed_items is not None
    node = result.items[0].parsed_items[0]
    assert isinstance(node, NormalizedIngredientNode)
    with pytest.raises(FrozenInstanceError):
        node.text = "Salt"  # type: ignore[misc]
    _assert_db_invariants(result)


def test_parsed_ingredients_preserve_order_hierarchy_and_jsonb_decimal_text() -> None:
    """Structured OFF ingredients preserve source order, hierarchy, and Decimal precision."""
    fetched = OFFFetchedProduct(
        source_product_id="3017620422003",
        gtin14="03017620422003",
        envelope_status="success",
        product=_make_raw_product(
            lang="FR",
            ingredients_text="Sucre, Huile de palme, Noisettes (cacao 13 %)",
            ingredients=[
                {
                    "id": "en:sugar",
                    "text": "Sucre",
                    "percent_estimate": "52.50",
                    "vegan": "yes",
                    "vegetarian": "yes",
                },
                {
                    "id": "en:palm-oil",
                    "text": "Huile de palme",
                    "percent_min": 10,
                    "percent_max": 25.5,
                    "from_palm_oil": "yes",
                },
                {
                    "id": "en:hazelnuts",
                    "text": "Noisettes",
                    "percent": 13,
                    "ingredients": [
                        {"id": "en:cocoa", "text": "cacao", "percent_estimate": Decimal("100.0")},
                        {"id": "en:lecithin", "text": "lecithine", "vegan": "MAYBE"},
                    ],
                },
            ],
        ),
    )

    result = normalize_ingredients(fetched)
    assert result.warnings == ()
    assert result.errors == ()
    item = result.items[0]
    assert item.language == "fr"
    assert item.raw_text == "Sucre, Huile de palme, Noisettes (cacao 13 %)"
    assert item.parse_status == "parsed"
    assert item.parsed_items is not None
    assert [n.position for n in item.parsed_items] == [1, 2, 3]
    assert [n.id for n in item.parsed_items] == ["en:sugar", "en:palm-oil", "en:hazelnuts"]
    assert item.parsed_items[0].percent_estimate == Decimal("52.50")
    assert item.parsed_items[2].sub_ingredients[0].position == 1
    assert item.parsed_items[2].sub_ingredients[1].position == 2
    assert item.parsed_items[2].sub_ingredients[1].vegan == "maybe"

    json_payload = item.parsed_items_to_json()
    assert json_payload is not None
    assert json_payload[0]["percent_estimate"] == "52.50"
    assert json_payload[1]["percent_min"] == "10"
    assert json_payload[1]["percent_max"] == "25.5"
    assert json_payload[2]["percent"] == "13"
    assert json_payload[2]["sub_ingredients"][0]["percent_estimate"] == "100.0"
    _assert_db_invariants(result)


def test_raw_only_never_fabricates_parsed_items_by_splitting_text() -> None:
    """When structured ingredients are missing or empty, keep raw_only with parsed_items=None."""
    for empty_struct in (None, []):
        result = normalize_ingredients(
            _make_raw_product(
                lang="en",
                ingredients_text="Sugar, Palm Oil, Hazelnuts 13%, Cocoa 7.4%",
                ingredients=empty_struct,
            )
        )
        assert result.warnings == ()
        item = result.items[0]
        assert item.parse_status == "raw_only"
        assert item.raw_text == "Sugar, Palm Oil, Hazelnuts 13%, Cocoa 7.4%"
        assert item.parsed_items is None
        assert item.parsed_items_to_json() is None
        _assert_db_invariants(result)


def test_missing_ingredients_emits_explicit_unknown_item() -> None:
    """Confirmed decision #4: missing text with None or [] emits one parse_status='unknown' item."""
    for raw_text, raw_struct in (("   ", None), (None, [])):
        result = normalize_ingredients(
            _make_raw_product(
                lang="en",
                ingredients_text=raw_text,
                ingredients=raw_struct,
            )
        )
        assert result.warnings == ()
        item = result.items[0]
        assert item.parse_status == "unknown"
        assert item.raw_text is None
        assert item.parsed_items is None
        _assert_db_invariants(result)


def test_structured_ingredients_without_raw_text_stay_parsed() -> None:
    """Valid structured ingredients produce parse_status='parsed' even when ingredients_text=None."""
    result = normalize_ingredients(
        _make_raw_product(
            lang="en",
            ingredients_text=None,
            ingredients=[{"id": "en:oats", "text": "Oats"}],
        )
    )
    assert result.warnings == ()
    assert result.items[0].parse_status == "parsed"
    assert result.items[0].raw_text is None
    assert result.items[0].parsed_items is not None
    assert result.items[0].parsed_items[0].id == "en:oats"
    _assert_db_invariants(result)


def test_malformed_and_partial_structured_ingredients() -> None:
    """Unusable structured lists become unparseable; partial lists preserve valid source order."""
    unparseable = normalize_ingredients(
        _make_raw_product(
            ingredients_text="Water, Salt",
            ingredients=[
                {},
                {"id": "   ", "text": ""},
                {"id": 123, "text": []},
                {"ingredients": [{}]},
            ],
        )
    )
    assert "unparseable_structured_ingredients" in unparseable.warnings
    assert unparseable.items[0].parse_status == "unparseable"
    assert unparseable.items[0].raw_text == "Water, Salt"
    assert unparseable.items[0].parsed_items is None
    _assert_db_invariants(unparseable)

    partial = normalize_ingredients(
        OFFProductRaw.model_construct(
            code="3017620422003",
            product_type="food",
            lang="en",
            ingredients_text="Water, Malt, Salt",
            ingredients=[
                {"id": "en:water", "text": "Water"},
                "corrupt-entry",
                {"id": "en:salt", "text": "Salt", "ingredients": ["bad-sub"]},
            ],
        )
    )
    assert "partially_parsed_ingredients" in partial.warnings
    assert partial.items[0].parse_status == "parsed"
    nodes = partial.items[0].parsed_items
    assert nodes is not None
    assert [n.position for n in nodes] == [1, 2]
    assert [n.id for n in nodes] == ["en:water", "en:salt"]
    assert nodes[1].sub_ingredients == ()
    _assert_db_invariants(partial)


def test_conservative_percentage_validation_and_raw_preservation() -> None:
    """Invalid percentages stay None with warnings while original raw strings are preserved."""
    result = normalize_ingredients(
        _make_raw_product(
            ingredients=[
                {
                    "id": "en:sugar",
                    "text": "Sugar",
                    "percent": -5,
                    "percent_estimate": "105.5",
                    "percent_min": "40",
                    "percent_max": "20",
                },
                {
                    "id": "en:water",
                    "text": "Water",
                    "percent": -0.0,
                    "percent_estimate": "1_0",
                    "percent_min": float("nan"),
                    "percent_max": True,
                },
            ]
        )
    )
    assert "invalid_ingredient_percentage:percent" in result.warnings
    assert "invalid_ingredient_percentage:percent_estimate" in result.warnings
    assert "invalid_ingredient_percentage:percent_min" in result.warnings
    assert "invalid_ingredient_percentage:percent_max" in result.warnings
    assert "invalid_ingredient_percent_range" in result.warnings

    nodes = result.items[0].parsed_items
    assert nodes is not None
    assert nodes[0].percent is None
    assert nodes[0].percent_estimate is None
    assert nodes[0].percent_min == Decimal("40")
    assert nodes[0].percent_max == Decimal("20")
    assert dict(nodes[0].raw_percentages) == {
        "percent": "-5",
        "percent_estimate": "105.5",
        "percent_min": "40",
        "percent_max": "20",
    }

    assert nodes[1].percent == Decimal("0")
    assert nodes[1].percent_estimate is None
    assert nodes[1].percent_min is None
    assert nodes[1].percent_max is None
    _assert_db_invariants(result)

    # Boundary percentages (0.000, 100, 1e-4, equal min/max) and nested raw_percentages serialization
    bounds = normalize_ingredients(
        _make_raw_product(
            ingredients=[
                {
                    "id": "en:water",
                    "text": "Water",
                    "percent": Decimal("0.000"),
                    "percent_estimate": "1e-4",
                    "percent_min": 25,
                    "percent_max": "25.0",
                    "ingredients": [
                        {
                            "id": "en:mineral",
                            "text": "Mineral",
                            "percent": "100",
                            "percent_estimate": -1,
                        }
                    ],
                }
            ]
        )
    )
    assert bounds.warnings == ("invalid_ingredient_percentage:percent_estimate",)
    b_node = bounds.items[0].parsed_items[0]  # type: ignore[index]
    assert b_node.percent == Decimal("0")
    assert b_node.percent_estimate == Decimal("0.0001")
    assert b_node.percent_min == Decimal("25")
    assert b_node.percent_max == Decimal("25.0")
    assert b_node.sub_ingredients[0].percent == Decimal("100")
    assert b_node.sub_ingredients[0].percent_estimate is None
    serialized = bounds.items[0].parsed_items_to_json()
    assert serialized is not None
    assert serialized[0]["raw_percentages"] == {
        "percent": "0.000",
        "percent_estimate": "1e-4",
        "percent_min": "25",
        "percent_max": "25.0",
    }
    assert serialized[0]["sub_ingredients"][0]["raw_percentages"] == {
        "percent": "100",
        "percent_estimate": "-1",
    }
    _assert_db_invariants(bounds)


def test_exact_10_char_language_accepted_and_11_char_falls_back_to_und() -> None:
    """Confirmed decision #5: 10-char tag is accepted while 11-char falls back to 'und'."""
    exact_10 = normalize_ingredients(
        _make_raw_product(lang="eng-hans12", ingredients_text="Flour, Water")
    )
    assert exact_10.items[0].language == "eng-hans12"
    assert exact_10.warnings == ()
    _assert_db_invariants(exact_10)

    over_11 = normalize_ingredients(
        _make_raw_product(lang="eng-hans123", ingredients_text="Flour, Water")
    )
    assert over_11.items[0].language == "und"
    assert "missing_or_invalid_ingredient_language" in over_11.warnings
    _assert_db_invariants(over_11)


@pytest.mark.parametrize("bad_lang", [None, "", "   ", "english-too-long", "en?12", "12345"])
def test_language_fallback_to_und_with_warning(bad_lang: str | None) -> None:
    """Confirmed decision #5: missing/invalid/overlength lang resolves to 'und' with warning."""
    result = normalize_ingredients(
        _make_raw_product(lang=bad_lang, ingredients_text="Flour, Water")
    )
    assert result.items[0].language == "und"
    assert "missing_or_invalid_ingredient_language" in result.warnings
    _assert_db_invariants(result)


def test_nesting_depth_guard_states_tags_and_determinism() -> None:
    """Deep nesting stops safely; states_tags surface info warnings; output is deterministic."""
    deep: dict[str, Any] = {"id": "en:leaf", "text": "Leaf"}
    for idx in range(20):
        deep = {"id": f"en:wrap-{idx}", "text": f"Wrap {idx}", "ingredients": [deep]}

    raw = _make_raw_product(
        lang="pt-br",
        ingredients_text="Wrap",
        ingredients=[deep],
        states_tags=[
            "en:Ingredients-to-be-completed",
            "en:nutrition-facts-completed",
            "   ",
        ],
    )
    r1 = normalize_ingredients(raw)
    r2 = normalize_ingredients(raw)
    assert r1 == r2
    assert r1.items[0].language == "pt-br"
    assert "max_ingredient_nesting_depth_exceeded" in r1.warnings
    assert "off_state:en:Ingredients-to-be-completed" in r1.warnings
    assert "off_state:en:nutrition-facts-completed" not in r1.warnings
    _assert_db_invariants(r1)
