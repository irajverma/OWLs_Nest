"""Offline unit tests for Stage 3 product normalization composition (D-M1-02, D-M1-03, D-M1-06)."""

from __future__ import annotations

import json
from dataclasses import FrozenInstanceError
from datetime import UTC, datetime, timedelta, timezone
from decimal import Decimal
from enum import Enum
from typing import Any

import pytest
from pydantic import BaseModel

from app.integrations.open_food_facts.schemas import (
    OFFFetchedProduct,
    OFFProductRaw,
    OFFProductV36Raw,
)
from app.services.barcode import ValidatedBarcode, validate_barcode
from app.services.normalisation import (
    NormalizationError,
    _to_json_safe,
    normalize_product,
)
from app.services.normalization_types import (
    AllergenProcessingResult,
    IngredientProcessingResult,
    NormalizedAllergenItem,
    NormalizedProduct,
    NutritionProcessingResult,
)


class _DummyEnum(Enum):
    EXAMPLE = "enum_val"


class _DummyModel(BaseModel):
    label: str
    count: int


def _make_raw_product(**overrides: Any) -> OFFProductRaw:
    base: dict[str, Any] = {
        "code": "3017620422003",
        "product_type": "food",
        "product_name": "Hazelnut Spread",
        "brands": "Ferrero",
        "generic_name": "Chocolate hazelnut spread",
        "quantity": "400 g",
        "serving_size": "15 g",
        "serving_quantity": 15,
        "serving_quantity_unit": "g",
        "nutrition_data_per": "100g",
        "nutriments": {
            "energy_100g": 2252,
            "energy-kj_100g": 2252,
            "energy-kcal_100g": 539,
            "energy_unit": "kcal",
            "fat_100g": 30.9,
            "saturated-fat_100g": 10.6,
            "carbohydrates_100g": 57.5,
            "sugars_100g": 56.3,
            "fiber_100g": 3.4,
            "proteins_100g": 6.3,
            "salt_100g": 0.107,
            "sodium_100g": 0.0428,
        },
        "ingredients_text": "Sugar, Palm Oil, Hazelnuts (13%)",
        "ingredients": [
            {"id": "en:sugar", "text": "Sugar"},
            {"id": "en:palm-oil", "text": "Palm Oil"},
            {"id": "en:hazelnuts", "text": "Hazelnuts", "percent": 13},
        ],
        "lang": "en",
        "languages_tags": ["en:english", "en:french"],
        "countries_tags": ["en:france", "en:germany"],
        "allergens_tags": ["en:milk", "en:nuts"],
        "traces_tags": ["en:nuts", "en:peanuts"],
        "allergens_from_ingredients": "en:milk",
        "allergens_from_user": "(en) nuts, milk",
        "image_url": "https://images.openfoodfacts.org/front.jpg",
        "image_thumb_url": "https://images.openfoodfacts.org/thumb.jpg",
        "completeness": "0.875",
        "states_tags": [
            "en:nutrition-facts-completed",
            "en:ingredients-completed",
            "en:allergens-completed",
            "en:photos-to-be-reviewed",
        ],
        "data_quality_warnings_tags": ["en:high-sugar"],
        "data_quality_errors_tags": ["en:check-packaging"],
        "last_modified_t": 1700000000,
        "schema_version": 1004,
    }
    base.update(overrides)
    return OFFProductRaw(**base)


def _assert_product_orm_invariants(prod: NormalizedProduct) -> None:
    """Assert normalized product outputs fit M1-A Product and ProductSourceRecord constraints."""
    assert len(prod.gtin14) == 14
    assert 8 <= len(prod.barcode) <= 14
    assert prod.barcode_format in ("EAN_8", "UPC_A", "EAN_13", "GTIN_14")
    assert prod.product_type == "food"
    assert len(prod.source_product_id) <= 64
    assert len(prod.source_name) <= 50
    assert len(prod.source_api_version) <= 16
    assert prod.primary_lang is None or len(prod.primary_lang) <= 10
    assert prod.source_language is None or len(prod.source_language) <= 10
    assert prod.serving_quantity_unit is None or len(prod.serving_quantity_unit) <= 16
    if prod.serving_quantity is not None:
        assert Decimal("0") <= prod.serving_quantity < Decimal("10000000")
        assert not prod.serving_quantity.is_signed()
    if prod.source_completeness_score is not None:
        assert Decimal("0") <= prod.source_completeness_score <= Decimal("1")
        assert prod.source_completeness_origin == "open_food_facts_checklist"
    else:
        assert prod.source_completeness_origin is None
    assert isinstance(json.loads(prod.raw_payload_json), dict)
    assert isinstance(json.loads(prod.source_warnings_json), list)


def test_full_fetched_product_composition_conflicts_and_immutability() -> None:
    """Compose all three processors, preserve conflicts/metadata, and enforce deep immutability."""
    fetched = OFFFetchedProduct(
        source_product_id="3017620422003",
        gtin14="03017620422003",
        envelope_status="success_with_warnings",
        source_warnings=[{"level": "warning", "message": "stale_image"}],
        raw_payload={"code": "3017620422003", "extra_unparsed": {"raw_flag": 1}},
        product=_make_raw_product(),
    )
    prod = normalize_product(fetched)

    assert isinstance(prod, NormalizedProduct)
    assert prod.gtin14 == "03017620422003"
    assert prod.barcode == "3017620422003"
    assert prod.barcode_format == "EAN_13"
    assert prod.source_product_id == "3017620422003"
    assert prod.name == "Hazelnut Spread"
    assert prod.brand == "Ferrero"
    assert prod.serving_quantity == Decimal("15.000")
    assert prod.source_completeness_score == Decimal("0.8750")
    assert prod.source_completeness_origin == "open_food_facts_checklist"
    assert prod.source_last_modified_at == datetime.fromtimestamp(1700000000, tz=UTC)
    assert prod.source_schema_version == 1004
    assert prod.countries_tags == ("en:france", "en:germany")
    assert prod.languages_tags == ("en:english", "en:french")

    # Allergen conflicts and duplicate rows remain preserved without silent winner selection
    assert len(prod.allergen_conflicts) == 1
    assert prod.allergen_conflicts[0].allergen_tag == "en:nuts"
    assert prod.allergen_conflicts[0].statuses == ("contains", "may_contain")
    assert any(i.allergen_tag == "en:nuts" and i.status == "contains" for i in prod.allergens)
    assert any(i.allergen_tag == "en:nuts" and i.status == "may_contain" for i in prod.allergens)

    # Raw payload preserves extra upstream fields verbatim instead of reconstructing from product
    raw_copy_1 = prod.raw_payload_dict()
    raw_copy_2 = prod.raw_payload_dict()
    raw_copy_1["extra_unparsed"]["raw_flag"] = 999
    assert raw_copy_2["extra_unparsed"]["raw_flag"] == 1

    # Accessors return fresh mutable copies
    fs = prod.field_states_dict()
    fs["name"] = "tampered"
    assert prod.field_states_dict()["name"] == "known"
    sw = prod.source_warnings_list()
    sw.append({"level": "error"})
    assert len(prod.source_warnings_list()) == 1

    assert prod.field_states_dict() == {
        "allergens": "conflicting",
        "brand": "known",
        "ingredients": "parsed",
        "name": "known",
        "nutrition": "known",
        "quantity": "known",
        "serving_size": "known",
    }
    assert "off_dq_warning:en:high-sugar" in prod.data_quality_warnings
    assert "off_dq_error:en:check-packaging" in prod.data_quality_errors
    assert "off_state:en:photos-to-be-reviewed" in prod.data_quality_warnings

    with pytest.raises(FrozenInstanceError):
        prod.name = "Changed"  # type: ignore[misc]
    with pytest.raises(FrozenInstanceError):
        prod.nutrition_facts[0].value_numeric = Decimal("1.0000")  # type: ignore[misc]
    with pytest.raises(FrozenInstanceError):
        prod.ingredients[0].parse_status = "unknown"  # type: ignore[misc]
    with pytest.raises(FrozenInstanceError):
        prod.allergens[0].status = "unknown"  # type: ignore[misc]
    with pytest.raises(FrozenInstanceError):
        prod.allergen_conflicts[0].allergen_name = "Changed"  # type: ignore[misc]
    _assert_product_orm_invariants(prod)


def test_upca_and_ean13_equivalent_gtin14_identities_preserved_separately() -> None:
    """UPC-A submission + zero-prefixed EAN-13 OFF response share gtin14 while keeping both keys."""
    validated_upca = validate_barcode("012345678905")
    fetched = OFFFetchedProduct(
        source_product_id="0012345678905",
        gtin14="00012345678905",
        envelope_status="success",
        raw_payload={"code": "0012345678905"},
        product=_make_raw_product(code="0012345678905"),
    )
    prod = normalize_product(fetched, validated_barcode=validated_upca)
    assert prod.gtin14 == "00012345678905"
    assert prod.barcode == "012345678905"
    assert prod.barcode_format == "UPC_A"
    assert prod.source_product_id == "0012345678905"
    _assert_product_orm_invariants(prod)


def test_identity_validation_errors_and_processor_exception_propagation(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Invalid input types, non-food, barcode mismatches raise NormalizationError; bugs propagate."""
    with pytest.raises(NormalizationError):
        normalize_product({"code": "3017620422003"})  # type: ignore[arg-type]

    with pytest.raises(NormalizationError):
        normalize_product(_make_raw_product(), validated_barcode="3017620422003")  # type: ignore[arg-type]

    for bad_type in (None, "", "beauty", "petfood"):
        with pytest.raises(NormalizationError):
            normalize_product(_make_raw_product(product_type=bad_type))

    for bad_code in (None, "", "1234567", "3017620422004"):
        with pytest.raises(NormalizationError):
            normalize_product(_make_raw_product(code=bad_code))

    # Fetched gtin14 vs product.code mismatch
    with pytest.raises(NormalizationError):
        normalize_product(
            OFFFetchedProduct(
                source_product_id="3017620422003",
                gtin14="00012345678905",
                envelope_status="success",
                product=_make_raw_product(code="3017620422003"),
            )
        )

    # Fetched source_product_id vs gtin14 mismatch
    with pytest.raises(NormalizationError):
        normalize_product(
            OFFFetchedProduct(
                source_product_id="012345678905",
                gtin14="03017620422003",
                envelope_status="success",
                product=_make_raw_product(code="3017620422003"),
            )
        )

    # Supplied validated_barcode mismatch
    with pytest.raises(NormalizationError):
        normalize_product(
            _make_raw_product(code="3017620422003"),
            validated_barcode=validate_barcode("012345678905"),
        )

    # Unexpected processor failure must NOT be swallowed (all three processors)
    def _boom(_src: Any) -> Any:
        raise RuntimeError("unexpected_bug")

    for target in (
        "app.services.normalisation.normalize_nutrition",
        "app.services.normalisation.normalize_ingredients",
        "app.services.normalisation.normalize_allergens",
    ):
        with monkeypatch.context() as m:
            m.setattr(target, _boom)
            with pytest.raises(RuntimeError, match="unexpected_bug"):
                normalize_product(_make_raw_product())

    # Empty, overlength, and non-GS1 source_product_id rejected
    for bad_source_id in ("", "   ", "0" * 65, "not-a-barcode"):
        with pytest.raises(NormalizationError):
            normalize_product(
                OFFFetchedProduct(
                    source_product_id=bad_source_id,
                    gtin14="03017620422003",
                    envelope_status="success",
                    product=_make_raw_product(code="3017620422003"),
                )
            )


def test_malformed_validated_barcode_cannot_bypass_identity_validation() -> None:
    """Manually constructed or inconsistent ValidatedBarcode instances must raise NormalizationError."""
    raw = _make_raw_product(code="3017620422003")

    for bad_vb in (
        ValidatedBarcode(
            raw_input="not-digits-123",
            submitted="not-digits-123",
            barcode_format="EAN_13",
            gtin14="03017620422003",
        ),
        ValidatedBarcode(
            raw_input="123456789012345",
            submitted="123456789012345",
            barcode_format="GTIN_14",
            gtin14="03017620422003",
        ),
        ValidatedBarcode(
            raw_input="3017620422004",
            submitted="3017620422004",
            barcode_format="EAN_13",
            gtin14="03017620422003",
        ),
        ValidatedBarcode(
            raw_input="3017620422003",
            submitted="3017620422003",
            barcode_format="INVALID_FORMAT",  # type: ignore[arg-type]
            gtin14="03017620422003",
        ),
        ValidatedBarcode(
            raw_input=" 3017620422003 ",
            submitted=" 3017620422003 ",
            barcode_format="EAN_13",
            gtin14="03017620422003",
        ),
    ):
        with pytest.raises(NormalizationError):
            normalize_product(raw, validated_barcode=bad_vb)


def test_source_warnings_validation_tuple_support_and_processor_errors(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Validate source_warnings container/elements, tuple support, and processor error aggregation."""
    for bad_sw in ({"level": "warning"}, "warning", ["not-a-mapping"], [123]):
        with pytest.raises(NormalizationError):
            normalize_product(
                OFFFetchedProduct(
                    source_product_id="3017620422003",
                    gtin14="03017620422003",
                    envelope_status="success",
                    source_warnings=bad_sw,  # type: ignore[arg-type]
                    raw_payload={"code": "3017620422003"},
                    product=_make_raw_product(),
                )
            )

    with pytest.raises(NormalizationError):
        normalize_product(
            OFFFetchedProduct(
                source_product_id="3017620422003",
                gtin14="03017620422003",
                envelope_status="success",
                raw_payload="not-a-mapping",  # type: ignore[arg-type]
                product=_make_raw_product(),
            )
        )

    # Tuple source_warnings accepted and returned as fresh mutable list of dicts
    tuple_prod = normalize_product(
        OFFFetchedProduct(
            source_product_id="3017620422003",
            gtin14="03017620422003",
            envelope_status="success_with_warnings",
            source_warnings=({"level": "warning", "code": "W1"},),  # type: ignore[arg-type]
            raw_payload={"code": "3017620422003"},
            product=_make_raw_product(),
        )
    )
    sw1 = tuple_prod.source_warnings_list()
    sw2 = tuple_prod.source_warnings_list()
    assert sw1 == [{"level": "warning", "code": "W1"}]
    sw1[0]["code"] = "mutated"
    assert sw2 == [{"level": "warning", "code": "W1"}]

    # Non-empty processor errors are aggregated cleanly alongside off_dq_error:*
    monkeypatch.setattr(
        "app.services.normalisation.normalize_nutrition",
        lambda _s: NutritionProcessingResult(items=(), warnings=(), errors=("nutr_err",)),
    )
    monkeypatch.setattr(
        "app.services.normalisation.normalize_ingredients",
        lambda _s: IngredientProcessingResult(items=(), warnings=(), errors=("ing_err",)),
    )
    monkeypatch.setattr(
        "app.services.normalisation.normalize_allergens",
        lambda _s: AllergenProcessingResult(
            items=(), conflicts=(), warnings=(), errors=("alg_err",)
        ),
    )
    with_errs = normalize_product(_make_raw_product())
    assert with_errs.data_quality_errors == (
        "nutr_err",
        "ing_err",
        "alg_err",
        "off_dq_error:en:check-packaging",
    )


def test_metadata_validation_image_fallback_and_negative_zero_canonicalization() -> None:
    """Invalid optional metadata nulls only the field with warning; image falls back cleanly."""
    # Valid fallback + -0.0 canonicalization
    clean_fallback = normalize_product(
        _make_raw_product(
            image_url="   ",
            image_front_url=" https://images.openfoodfacts.org/front_only.jpg ",
            serving_quantity=-0.0,
            completeness=-0.0,
            nutriments={},
        )
    )
    assert clean_fallback.image_url == "https://images.openfoodfacts.org/front_only.jpg"
    assert clean_fallback.serving_quantity == Decimal("0.000")
    assert (
        clean_fallback.serving_quantity is not None
        and not clean_fallback.serving_quantity.is_signed()
    )
    assert clean_fallback.source_completeness_score == Decimal("0.0000")
    _assert_product_orm_invariants(clean_fallback)

    # Invalid metadata fields produce warnings without crashing or inventing 0
    bad_meta = normalize_product(
        OFFProductRaw.model_construct(
            code="3017620422003",
            product_type="food",
            product_name="   ",
            brands=None,
            generic_name=None,
            quantity="",
            serving_size=None,
            serving_quantity="9999999.9999",
            serving_quantity_unit="grams_way_too_long_unit",
            image_url="https://images.openfoodfacts.org/bad\nurl.jpg",
            image_front_url="https://images.openfoodfacts.org/unused.jpg",
            image_thumb_url="https://images.openfoodfacts.org/thumb\x7f.jpg",
            lang="english-too-long",
            completeness=1.5,
            schema_version=-1,
            last_modified_t=-10,
            nutriments={},
        )
    )
    assert bad_meta.name is None
    assert bad_meta.serving_quantity is None
    assert bad_meta.serving_quantity_unit is None
    assert bad_meta.image_url is None
    assert bad_meta.image_thumb_url is None
    assert bad_meta.primary_lang is None
    assert bad_meta.source_completeness_score is None
    assert bad_meta.source_completeness_origin is None
    assert bad_meta.source_schema_version is None
    assert bad_meta.source_last_modified_at is None
    for expected_warn in (
        "invalid_serving_quantity",
        "overlength_serving_quantity_unit",
        "invalid_image_url_control_chars",
        "invalid_image_thumb_url_control_chars",
        "invalid_primary_language",
        "invalid_source_completeness_score",
        "invalid_source_schema_version",
        "invalid_source_last_modified_at",
    ):
        assert expected_warn in bad_meta.data_quality_warnings
    _assert_product_orm_invariants(bad_meta)


def test_field_states_for_empty_and_all_domain_variants(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Empty processor results stay 'unknown'; nutrition/ingredient/allergen states aggregate cleanly."""
    # Missing/empty everything naturally
    empty_prod = normalize_product(
        OFFProductRaw(
            code="3017620422003",
            product_type="food",
            nutrition_data_per="portion",
            nutriments={"fat_100g": 5},
        )
    )
    assert empty_prod.field_states_dict() == {
        "allergens": "unknown",
        "brand": "unknown",
        "ingredients": "unknown",
        "name": "unknown",
        "nutrition": "unknown",
        "quantity": "unknown",
        "serving_size": "unknown",
    }

    # All-invalid nutrition vs conflicting nutrition vs full known nutrition
    invalid_nutr = normalize_product(
        OFFProductRaw(code="3017620422003", product_type="food", nutriments={"fat_100g": -1})
    )
    assert invalid_nutr.field_states_dict()["nutrition"] == "invalid"

    conflicting_nutr = normalize_product(
        OFFProductRaw(
            code="3017620422003",
            product_type="food",
            nutriments={"carbohydrates_100g": 5, "sugars_100g": 9},
        )
    )
    assert conflicting_nutr.field_states_dict()["nutrition"] == "conflicting"

    partial_nutr = normalize_product(
        _make_raw_product(nutriments={"energy-kcal_100g": 539, "fat_100g": 30.9})
    )
    assert partial_nutr.field_states_dict()["nutrition"] == "partial"

    full_core = normalize_product(
        _make_raw_product(
            nutriments={
                "energy-kcal_100g": 539,
                "energy-kj_100g": 2252,
                "fat_100g": 30.9,
                "saturated-fat_100g": 10.6,
                "carbohydrates_100g": 57.5,
                "sugars_100g": 56.3,
                "fiber_100g": 3.4,
                "proteins_100g": 6.3,
                "salt_100g": 0.107,
                "sodium_100g": 0.0428,
            }
        )
    )
    assert full_core.field_states_dict()["nutrition"] == "known"

    # Defensive empty processor results (items=()) must stay "unknown" instead of "known"
    monkeypatch.setattr(
        "app.services.normalisation.normalize_nutrition",
        lambda _s: NutritionProcessingResult(items=(), warnings=(), errors=()),
    )
    monkeypatch.setattr(
        "app.services.normalisation.normalize_ingredients",
        lambda _s: IngredientProcessingResult(items=(), warnings=(), errors=()),
    )
    monkeypatch.setattr(
        "app.services.normalisation.normalize_allergens",
        lambda _s: AllergenProcessingResult(items=(), conflicts=(), warnings=(), errors=()),
    )
    patched = normalize_product(_make_raw_product())
    assert patched.field_states_dict()["nutrition"] == "unknown"
    assert patched.field_states_dict()["ingredients"] == "unknown"
    assert patched.field_states_dict()["allergens"] == "unknown"

    # Non-conflict usable allergens -> "known"
    monkeypatch.setattr(
        "app.services.normalisation.normalize_allergens",
        lambda _s: AllergenProcessingResult(
            items=(
                NormalizedAllergenItem(
                    allergen_tag="en:milk",
                    allergen_name="Milk",
                    status="contains",
                    source="off_tag",
                    raw_tag="en:milk",
                ),
            ),
            conflicts=(),
            warnings=(),
            errors=(),
        ),
    )
    known_allergen = normalize_product(_make_raw_product())
    assert known_allergen.field_states_dict()["allergens"] == "known"


def test_exact_off_state_warning_deduplication_and_json_safe_rules() -> None:
    """Exact state tags deduplicate without loose substring collisions; JSON whitelist enforces strictness."""
    raw = _make_raw_product(
        states_tags=[
            "en:nutrition-facts-completed",
            "en:nutrition-facts-completed",
            "en:nutrition-info-extra",
            "en:ingredients-completed",
            "en:allergens-completed",
            "en:photos-completed",
        ]
    )
    prod = normalize_product(raw)
    assert prod.data_quality_warnings.count("off_state:en:nutrition-facts-completed") == 1
    assert prod.data_quality_warnings.count("off_state:en:ingredients-completed") == 1
    assert prod.data_quality_warnings.count("off_state:en:allergens-completed") == 1
    # Exact tag matching preserves distinct tag sharing prefix substring
    assert prod.data_quality_warnings.count("off_state:en:nutrition-info-extra") == 1
    assert prod.data_quality_warnings.count("off_state:en:photos-completed") == 1

    # Direct _to_json_safe explicit type rules + bare OFFProductRaw non-finite payload preservation
    aware_dt = datetime(2026, 1, 2, 15, 4, 5, tzinfo=timezone(timedelta(hours=5)))
    naive_dt = datetime(2026, 1, 2, 10, 4, 5)
    safe = _to_json_safe(
        {
            "dec": Decimal("12.340"),
            "dec_nan": Decimal("NaN"),
            "dec_inf": Decimal("-Infinity"),
            "flt_nan": float("nan"),
            "flt_inf": float("inf"),
            "aware": aware_dt,
            "naive": naive_dt,
            "enum": _DummyEnum.EXAMPLE,
            "model": _DummyModel(label="x", count=2),
            "tup": (1, "two", True, None),
        }
    )
    assert safe == {
        "dec": "12.340",
        "dec_nan": "NaN",
        "dec_inf": "-Infinity",
        "flt_nan": "NaN",
        "flt_inf": "Infinity",
        "aware": "2026-01-02T10:04:05+00:00",
        "naive": "2026-01-02T10:04:05",
        "enum": "enum_val",
        "model": {"label": "x", "count": 2},
        "tup": [1, "two", True, None],
    }

    for bad_obj in ({1, 2}, b"bytes", object(), {1: "non-str-key"}):
        with pytest.raises(NormalizationError):
            _to_json_safe(bad_obj)

    # Unsupported object inside OFFFetchedProduct.raw_payload raises NormalizationError
    with pytest.raises(NormalizationError):
        normalize_product(
            OFFFetchedProduct(
                source_product_id="3017620422003",
                gtin14="03017620422003",
                envelope_status="success",
                raw_payload={"bad": {1, 2}},
                product=_make_raw_product(),
            )
        )


def test_bare_raw_payload_snapshot_and_determinism_across_reordered_inputs() -> None:
    """Bare OFFProductRaw preserves source snapshot; dict-key and tag-list reorderings stay deterministic."""
    raw_a = _make_raw_product(
        nutriments={"fat_100g": 30.9, "sugars_100g": 56.3, "energy-kcal_100g": 539},
        countries_tags=["en:germany", "en:france"],
        languages_tags=["en:french", "en:english"],
        allergens_tags=["en:nuts", "en:milk"],
        traces_tags=["en:peanuts", "en:nuts"],
        data_quality_warnings_tags=["en:b", "en:a"],
        data_quality_errors_tags=["en:z", "en:y"],
    )
    raw_reordered_dicts = _make_raw_product(
        nutriments={"energy-kcal_100g": 539, "sugars_100g": 56.3, "fat_100g": 30.9},
        countries_tags=["en:germany", "en:france"],
        languages_tags=["en:french", "en:english"],
        allergens_tags=["en:nuts", "en:milk"],
        traces_tags=["en:peanuts", "en:nuts"],
        data_quality_warnings_tags=["en:b", "en:a"],
        data_quality_errors_tags=["en:z", "en:y"],
    )
    raw_reordered_lists = _make_raw_product(
        nutriments={"energy-kcal_100g": 539, "sugars_100g": 56.3, "fat_100g": 30.9},
        countries_tags=["en:france", "en:germany"],
        languages_tags=["en:english", "en:french"],
        allergens_tags=["en:milk", "en:nuts"],
        traces_tags=["en:nuts", "en:peanuts"],
        data_quality_warnings_tags=["en:a", "en:b"],
        data_quality_errors_tags=["en:y", "en:z"],
    )

    p1 = normalize_product(raw_a)
    p2 = normalize_product(raw_reordered_dicts)
    p3 = normalize_product(raw_reordered_lists)
    assert p1 == p2
    assert p1.nutrition_facts == p3.nutrition_facts
    assert p1.ingredients == p3.ingredients
    assert p1.allergens == p3.allergens
    assert p1.allergen_conflicts == p3.allergen_conflicts
    assert p1.countries_tags == p3.countries_tags
    assert p1.languages_tags == p3.languages_tags
    assert p1.data_quality_warnings == p3.data_quality_warnings
    assert p1.data_quality_errors == p3.data_quality_errors
    assert p1.field_states == p3.field_states
    assert p1.raw_payload_dict()["product_name"] == "Hazelnut Spread"
    assert p1.source_warnings_list() == []
    _assert_product_orm_invariants(p1)


def test_metadata_exact_orm_boundaries() -> None:
    """Verify exact upper/lower ORM bounds and control-character fallback image rejection."""
    valid_bounds = normalize_product(
        _make_raw_product(
            serving_quantity="9999999.999",
            serving_quantity_unit="0123456789abcdef",
            completeness=Decimal("0.12345"),
            lang="eng-hans12",
            schema_version=2_147_483_647,
            last_modified_t="1700000000.125",
            nutriments={},
        )
    )
    assert valid_bounds.serving_quantity == Decimal("9999999.999")
    assert valid_bounds.serving_quantity_unit == "0123456789abcdef"
    assert valid_bounds.source_completeness_score == Decimal("0.1235")
    assert valid_bounds.primary_lang == "eng-hans12"
    assert valid_bounds.source_language == "eng-hans12"
    assert valid_bounds.source_schema_version == 2_147_483_647
    assert valid_bounds.source_last_modified_at == datetime.fromtimestamp(
        1700000000, tz=UTC
    ) + timedelta(microseconds=125000)
    _assert_product_orm_invariants(valid_bounds)

    # Just above bounds + bool/nan rejections + fallback image control chars
    over_bounds = normalize_product(
        OFFProductRaw.model_construct(
            code="3017620422003",
            product_type="food",
            serving_quantity=True,
            serving_quantity_unit="0123456789abcdefg",
            image_url=None,
            image_front_url="https://images.openfoodfacts.org/bad\x00front.jpg",
            lang="eng-hans123",
            completeness="-0.0001",
            schema_version=True,
            last_modified_t="253402300800",
            nutriments={},
        )
    )
    assert over_bounds.serving_quantity is None
    assert over_bounds.serving_quantity_unit is None
    assert over_bounds.image_url is None
    assert over_bounds.primary_lang is None
    assert over_bounds.source_completeness_score is None
    assert over_bounds.source_schema_version is None
    assert over_bounds.source_last_modified_at is None
    for expected_warn in (
        "invalid_serving_quantity",
        "overlength_serving_quantity_unit",
        "invalid_image_url_control_chars",
        "invalid_primary_language",
        "invalid_source_completeness_score",
        "invalid_source_schema_version",
        "invalid_source_last_modified_at",
    ):
        assert expected_warn in over_bounds.data_quality_warnings
    _assert_product_orm_invariants(over_bounds)


def test_normalize_product_dual_v3_and_v36_routing_preserves_provenance() -> None:
    """Legacy v3 keeps norm-m1-v1/gen=1 while v3.6 routes to norm-propb-v1/gen=2 with hashes."""
    legacy_norm = normalize_product(_make_raw_product())
    assert legacy_norm.source_api_version == "v3"
    assert legacy_norm.normalization_contract_version == "norm-m1-v1"
    assert legacy_norm.normalization_generation == 1
    assert legacy_norm.observation_hash_version is None
    assert legacy_norm.observation_set_hash is None
    assert legacy_norm.nutrition_observations == ()
    assert legacy_norm.category_tags_source_summary is None

    v36_raw_dict = {
        "status": "success",
        "product": {
            "code": "3017620422003",
            "product_type": "food",
            "product_name": "Hazelnut Spread v3.6",
            "categories_tags": ["en:spreads", "en:sweet-spreads"],
            "tags_sources": {
                "categories": {
                    "manufacturer": {"tags": ["en:spreads"]},
                    "unknown_source_tagger": {"tags": ["en:sweet-spreads"]},
                }
            },
            "nutrition": {
                "aggregated_set": {
                    "nutrients": {
                        "sugars": {
                            "value": Decimal("56.3"),
                            "unit": "g",
                            "source": "manufacturer",
                            "source_per": "100g",
                        },
                        "added-sugars": {
                            "value": 0,
                            "unit": "g",
                            "source": "estimate",
                            "source_per": "100g",
                        },
                    }
                }
            },
        },
    }
    v36_product = OFFProductV36Raw.model_validate(v36_raw_dict["product"])
    v36_fetched = OFFFetchedProduct(
        source_product_id="3017620422003",
        gtin14="03017620422003",
        product=v36_product,
        envelope_status="success",
        raw_payload=v36_raw_dict,
        source_api_version="v3.6",
    )
    v36_norm = normalize_product(v36_fetched)
    assert v36_norm.source_api_version == "v3.6"
    assert v36_norm.normalization_contract_version == "norm-propb-v1"
    assert v36_norm.normalization_generation == 2
    assert v36_norm.observation_hash_version == "obs-v2"
    assert v36_norm.observation_set_hash is not None
    assert v36_norm.source_snapshot_hash is not None
    assert v36_norm.source_envelope_hash is not None
    assert v36_norm.categories_tags == ("en:spreads", "en:sweet-spreads")
    assert v36_norm.category_tags_source_summary is not None
    assert v36_norm.category_tags_source_summary.has_manufacturer is True
    assert v36_norm.category_tags_source_summary.has_unknown_sources is True
    assert v36_norm.category_tags_source_summary.unknown_source_keys == ("unknown_source_tagger",)
    _assert_product_orm_invariants(v36_norm)
