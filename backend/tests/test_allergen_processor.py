"""Offline unit tests for Stage 2 allergen normalization (D-016, D-M1-02, D-M1-06)."""

from __future__ import annotations

from dataclasses import FrozenInstanceError

import pytest

from app.integrations.open_food_facts.schemas import OFFFetchedProduct, OFFProductRaw
from app.services.allergen_processor import normalize_allergens
from app.services.normalization_types import (
    AllergenConflict,
    AllergenProcessingResult,
    NormalizedAllergenItem,
)


def _make_raw_product(
    *,
    allergens_tags: list[str] | None = None,
    traces_tags: list[str] | None = None,
    allergens_from_ingredients: str | None = None,
    allergens_from_user: str | None = None,
    states_tags: list[str] | None = None,
) -> OFFProductRaw:
    return OFFProductRaw(
        code="3017620422003",
        product_type="food",
        product_name="Test Food",
        allergens_tags=allergens_tags,
        traces_tags=traces_tags,
        allergens_from_ingredients=allergens_from_ingredients,
        allergens_from_user=allergens_from_user,
        states_tags=states_tags,
    )


def _assert_db_invariants(result: AllergenProcessingResult) -> None:
    """Assert every normalized allergen row and conflict respects ProductAllergen constraints."""
    assert len(result.items) >= 1
    seen_pairs: set[tuple[str, str]] = set()
    for item in result.items:
        assert isinstance(item, NormalizedAllergenItem)
        assert 1 <= len(item.allergen_tag) <= 100
        assert 1 <= len(item.allergen_name) <= 100
        assert item.status in ("contains", "may_contain", "free_from", "unknown")
        assert item.source in ("declared", "inferred", "off_tag")
        # OFF-only ingestion must never emit declared or free_from
        assert item.source != "declared"
        assert item.status != "free_from"
        pair = (item.allergen_tag, item.status)
        assert pair not in seen_pairs
        seen_pairs.add(pair)

    has_all = any(item.allergen_tag == "__all__" for item in result.items)
    if has_all:
        assert len(result.items) == 1
        assert result.items[0].status == "unknown"
        assert result.items[0].source == "off_tag"
        assert result.conflicts == ()

    for conflict in result.conflicts:
        assert isinstance(conflict, AllergenConflict)
        assert len(conflict.statuses) >= 2
        assert len(set(conflict.statuses)) == len(conflict.statuses)


def test_allergen_types_are_frozen_and_immutable() -> None:
    """AllergenProcessingResult, NormalizedAllergenItem, and AllergenConflict are immutable."""
    res = normalize_allergens(
        _make_raw_product(allergens_tags=["en:milk"], traces_tags=["en:milk"])
    )
    with pytest.raises(FrozenInstanceError):
        res.warnings = ("mutated",)  # type: ignore[misc]
    with pytest.raises(FrozenInstanceError):
        res.items[0].status = "free_from"  # type: ignore[misc]
    with pytest.raises(FrozenInstanceError):
        res.conflicts[0].statuses = ("unknown",)  # type: ignore[misc]
    _assert_db_invariants(res)


def test_absent_or_empty_allergens_emit_all_unknown_never_free_from() -> None:
    """Missing, empty, or none-marker tags emit ('__all__', 'unknown', 'off_tag') fallback."""
    for raw in (
        _make_raw_product(),
        _make_raw_product(allergens_tags=[], traces_tags=[], allergens_from_ingredients="   "),
        _make_raw_product(
            allergens_tags=["en:none", "none"],
            allergens_from_ingredients="none, free from milk, sans gluten, no allergens",
        ),
    ):
        result = normalize_allergens(raw)
        assert result.items == (
            NormalizedAllergenItem(
                allergen_tag="__all__",
                allergen_name="Allergens",
                status="unknown",
                source="off_tag",
                raw_tag=None,
            ),
        )
        assert result.conflicts == ()
        _assert_db_invariants(result)


def test_source_mappings_and_allergens_from_user_ignored_with_warning() -> None:
    """Map tags, traces, and ingredient-inferred claims while never generating rows from user."""
    fetched = OFFFetchedProduct(
        source_product_id="3017620422003",
        gtin14="03017620422003",
        envelope_status="success",
        product=_make_raw_product(
            allergens_tags=[" en:Soybeans "],
            traces_tags=["en:peanuts", "fr:sesame"],
            allergens_from_ingredients="en:wheat; Milk",
            allergens_from_user="(en) milk, hazelnuts",
        ),
    )
    result = normalize_allergens(fetched)
    assert "off_allergens_from_user_unverified" in result.warnings
    assert result.conflicts == ()

    by_key = {(item.allergen_tag, item.status): item for item in result.items}
    assert ("__all__", "unknown") not in by_key
    assert by_key[("en:soybeans", "contains")].source == "off_tag"
    assert by_key[("en:soybeans", "contains")].allergen_name == "Soybeans"
    assert by_key[("en:soybeans", "contains")].raw_tag == "en:Soybeans"

    assert by_key[("en:peanuts", "may_contain")].source == "off_tag"
    assert by_key[("en:peanuts", "may_contain")].allergen_name == "Peanuts"

    assert by_key[("fr:sesame", "may_contain")].source == "off_tag"
    assert by_key[("fr:sesame", "may_contain")].allergen_name == "Sesame"

    assert by_key[("en:wheat", "contains")].source == "inferred"
    assert by_key[("milk", "contains")].source == "inferred"
    assert by_key[("milk", "contains")].allergen_name == "Milk"
    _assert_db_invariants(result)

    # allergens_from_user alone still falls back to __all__ unknown + unverified warning
    user_only = normalize_allergens(_make_raw_product(allergens_from_user="(en) gluten, eggs"))
    assert user_only.warnings == ("off_allergens_from_user_unverified",)
    assert user_only.items[0].allergen_tag == "__all__"
    assert user_only.items[0].status == "unknown"
    _assert_db_invariants(user_only)


def test_duplicate_tag_status_deduplication_prefers_off_tag_over_inferred() -> None:
    """Confirmed decision #1: off_tag wins over inferred for same (tag, status) with warning."""
    result = normalize_allergens(
        _make_raw_product(
            allergens_tags=["en:milk", "EN:Milk"],
            allergens_from_ingredients="en:milk, en:gluten",
        )
    )
    assert result.conflicts == ()
    by_key = {(item.allergen_tag, item.status): item for item in result.items}
    assert by_key[("en:milk", "contains")].source == "off_tag"
    assert by_key[("en:gluten", "contains")].source == "inferred"
    assert (
        "duplicate_allergen_claim_merged:en:milk:contains:kept=off_tag:discarded=inferred"
        in result.warnings
    )
    _assert_db_invariants(result)


def test_contains_and_may_contain_conflict_preserved_and_disclosed() -> None:
    """Confirmed decision #2: distinct statuses on one allergen_tag stay preserved with AllergenConflict."""
    result = normalize_allergens(
        _make_raw_product(
            allergens_tags=["en:nuts"],
            traces_tags=["en:nuts", "en:peanuts"],
            allergens_from_ingredients="en:peanuts",
        )
    )
    by_key = {(item.allergen_tag, item.status): item for item in result.items}
    assert by_key[("en:nuts", "contains")].source == "off_tag"
    assert by_key[("en:nuts", "may_contain")].source == "off_tag"
    assert by_key[("en:peanuts", "contains")].source == "inferred"
    assert by_key[("en:peanuts", "may_contain")].source == "off_tag"

    assert result.conflicts == (
        AllergenConflict(
            allergen_tag="en:nuts",
            allergen_name="Tree Nuts",
            statuses=("contains", "may_contain"),
            sources=("off_tag",),
        ),
        AllergenConflict(
            allergen_tag="en:peanuts",
            allergen_name="Peanuts",
            statuses=("contains", "may_contain"),
            sources=("inferred", "off_tag"),
        ),
    )
    assert "allergen_conflict:en:nuts:contains+may_contain" in result.warnings
    assert "allergen_conflict:en:peanuts:contains+may_contain" in result.warnings
    _assert_db_invariants(result)


def test_overlength_tags_never_silently_truncated_or_merged() -> None:
    """Overlength tags (> 100 chars) are skipped with distinct digest warnings; 100 chars passes."""
    long_a = "en:" + ("a" * 120) + "_first"
    long_b = "en:" + ("a" * 120) + "_second"
    result = normalize_allergens(_make_raw_product(allergens_tags=[long_a, long_b]))
    assert result.items[0].allergen_tag == "__all__"
    assert result.items[0].status == "unknown"
    overlength_warnings = [
        w for w in result.warnings if w.startswith("overlength_allergen_tag_skipped:")
    ]
    assert len(overlength_warnings) == 2
    assert len(set(overlength_warnings)) == 2
    assert all(
        len(w) <= 105 and "_first" not in w and "_second" not in w for w in overlength_warnings
    )
    _assert_db_invariants(result)

    exact_100 = "en:" + ("a" * 97)
    over_101 = "en:" + ("b" * 98)
    boundary = normalize_allergens(_make_raw_product(allergens_tags=[exact_100, over_101]))
    assert [item.allergen_tag for item in boundary.items] == [exact_100]
    assert any(w.startswith("overlength_allergen_tag_skipped:") for w in boundary.warnings)
    _assert_db_invariants(boundary)


def test_negation_and_absence_phrases_not_treated_as_contains_with_positive_controls() -> None:
    """All six negation/absence phrases are skipped cleanly without blocking positive claims."""
    negated = normalize_allergens(
        _make_raw_product(
            allergens_from_ingredients=(
                "gluten-free, dairy free, free of milk, no milk, without nuts, sans arachides"
            )
        )
    )
    assert len(negated.items) == 1
    assert negated.items[0].allergen_tag == "__all__"
    assert negated.items[0].status == "unknown"
    for phrase in (
        "gluten-free",
        "dairy free",
        "free of milk",
        "no milk",
        "without nuts",
        "sans arachides",
    ):
        assert f"ignored_ambiguous_allergen_token:{phrase}" in negated.warnings
    _assert_db_invariants(negated)

    controls = normalize_allergens(
        _make_raw_product(
            allergens_from_ingredients=(
                "en:milk, en:gluten, coconut, quinoa, free-range eggs, gluten-free"
            )
        )
    )
    by_key = {(item.allergen_tag, item.status): item for item in controls.items}
    assert by_key[("en:milk", "contains")].source == "inferred"
    assert by_key[("en:gluten", "contains")].source == "inferred"
    assert by_key[("coconut", "contains")].source == "inferred"
    assert by_key[("quinoa", "contains")].source == "inferred"
    assert by_key[("free-range eggs", "contains")].source == "inferred"
    assert ("gluten-free", "contains") not in by_key
    assert "ignored_ambiguous_allergen_token:gluten-free" in controls.warnings
    _assert_db_invariants(controls)


def test_case_insensitive_duplicate_raw_tag_and_conflict_determinism() -> None:
    """Case duplicates and conflicts keep deterministic raw_tag, warning order, and statuses."""
    forward = _make_raw_product(
        allergens_tags=["en:soybeans", "en:milk", "EN:Milk", "en:nuts"],
        traces_tags=["en:peanuts", "en:nuts"],
        allergens_from_ingredients="en:peanuts, en:milk",
        states_tags=["en:Allergens-completed", "en:nutrition-completed", "   "],
    )
    reordered = _make_raw_product(
        allergens_tags=["en:nuts", "en:milk", "EN:Milk", "en:soybeans"],
        traces_tags=["en:nuts", "en:peanuts"],
        allergens_from_ingredients="en:milk, en:peanuts",
        states_tags=["en:Allergens-completed", "en:nutrition-completed", "   "],
    )
    swapped_milk_case = _make_raw_product(
        allergens_tags=["en:nuts", "EN:Milk", "en:milk", "en:soybeans"],
        traces_tags=["en:nuts", "en:peanuts"],
        allergens_from_ingredients="en:milk, en:peanuts",
        states_tags=["en:Allergens-completed", "en:nutrition-completed", "   "],
    )

    r1 = normalize_allergens(forward)
    r2 = normalize_allergens(reordered)
    r3 = normalize_allergens(swapped_milk_case)
    assert r1 == r2 == r3
    milk_item = next(i for i in r1.items if i.allergen_tag == "en:milk")
    assert milk_item.source == "off_tag"
    assert milk_item.raw_tag == "EN:Milk"
    assert r1.warnings == (
        "off_state:en:Allergens-completed",
        "duplicate_allergen_claim_merged:en:milk:contains:kept=off_tag:discarded=inferred",
        "allergen_conflict:en:nuts:contains+may_contain",
        "allergen_conflict:en:peanuts:contains+may_contain",
    )
    assert "off_state:en:nutrition-completed" not in r1.warnings
    _assert_db_invariants(r1)


def test_precautionary_traces_detected_from_ingredients_text_and_trace_fields() -> None:
    """Precautionary statements, traces, and traces_from_ingredients populate may_contain."""
    pazzta = OFFProductRaw(
        code="8901058003017",
        product_type="food",
        product_name="Pazzta Masala Penne",
        allergens_tags=["en:gluten", "en:milk"],
        traces_tags=[],
        ingredients_text=(
            "Semolina (Wheat) (100%). Contains Wheat & Milk. May contains Mustard & Soy."
        ),
    )
    res = normalize_allergens(pazzta)
    assert "precautionary_allergen_inferred_from_ingredients_text" in res.warnings
    assert "missing_trace_allergen_information" not in res.warnings
    by_key = {(item.allergen_tag, item.status): item for item in res.items}
    assert by_key[("en:gluten", "contains")].source == "off_tag"
    assert by_key[("en:milk", "contains")].source == "off_tag"
    assert by_key[("en:mustard", "may_contain")].source == "inferred"
    assert by_key[("en:soybeans", "may_contain")].source == "inferred"
    _assert_db_invariants(res)

    from_trace_fields = OFFProductRaw(
        code="3017620422003",
        product_type="food",
        traces_tags=["en:peanuts"],
        traces="en:peanuts, sesame",
        traces_from_ingredients="mustard, milk, gluten-free",
    )
    res_fields = normalize_allergens(from_trace_fields)
    by_key_fields = {(item.allergen_tag, item.status): item for item in res_fields.items}
    assert by_key_fields[("en:peanuts", "may_contain")].source == "off_tag"
    assert by_key_fields[("en:sesame-seeds", "may_contain")].source == "inferred"
    assert by_key_fields[("en:mustard", "may_contain")].source == "inferred"
    assert by_key_fields[("en:milk", "may_contain")].source == "inferred"
    assert ("gluten-free", "may_contain") not in by_key_fields
    _assert_db_invariants(res_fields)


def test_precautionary_negation_unparsed_and_missing_trace_warnings() -> None:
    """Negated clauses do not become traces; missing trace tags warn alongside contains."""
    missing_traces = _make_raw_product(allergens_tags=["en:milk"], traces_tags=[])
    res_missing = normalize_allergens(missing_traces)
    assert "missing_trace_allergen_information" in res_missing.warnings
    assert [(i.allergen_tag, i.status) for i in res_missing.items] == [("en:milk", "contains")]
    _assert_db_invariants(res_missing)

    negated_and_unparsed = OFFProductRaw(
        code="3017620422003",
        product_type="food",
        allergens_tags=["en:wheat"],
        ingredients_text=(
            "Wheat flour. Does not contain peanuts. May not contain sesame. May contain buckwheat."
        ),
    )
    res_neg = normalize_allergens(negated_and_unparsed)
    assert "unparsed_precautionary_allergen_text" in res_neg.warnings
    assert "missing_trace_allergen_information" in res_neg.warnings
    assert not any(i.status == "may_contain" for i in res_neg.items)
    _assert_db_invariants(res_neg)


def test_off_tag_traces_outrank_precautionary_text_for_maggi_masala_magic() -> None:
    """Confirmed off_tag traces win over identical precautionary text tokens cleanly."""
    maggi = OFFProductRaw(
        code="89080795",
        product_type="food",
        allergens_tags=[],
        traces_tags=["en:milk", "en:mustard", "en:soybeans"],
        ingredients_text="Spices. May contain Milk, Mustard & Soy.",
    )
    res = normalize_allergens(maggi)
    by_key = {(item.allergen_tag, item.status): item for item in res.items}
    assert by_key[("en:milk", "may_contain")].source == "off_tag"
    assert by_key[("en:mustard", "may_contain")].source == "off_tag"
    assert by_key[("en:soybeans", "may_contain")].source == "off_tag"
    _assert_db_invariants(res)
