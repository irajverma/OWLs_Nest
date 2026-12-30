"""Offline unit tests for M1-E Stage 1 public Pydantic v2 API schemas."""

from __future__ import annotations

import json
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from typing import Any

import pytest
from pydantic import ValidationError

from app.schemas import (
    DEFAULT_LEGAL_DISCLAIMER,
    DEFAULT_OFF_ATTRIBUTION,
    DEFAULT_SCORING_DISCLAIMER,
    AllergenConflictResponse,
    AllergenItemResponse,
    CategoryEvidenceCitationResponse,
    DataQualityResponse,
    ErrorDetail,
    ErrorResponse,
    IngredientNodeResponse,
    NutritionValueResponse,
    ProductAllergensResponse,
    ProductIdentityResponse,
    ProductIngredientResponse,
    ProductNutritionResponse,
    ProductResponse,
    ProductScoringResponse,
    ProvenanceResponse,
)
from app.services.normalization_types import (
    AllergenConflict,
    NormalizedAllergenItem,
    NormalizedIngredientItem,
    NormalizedIngredientNode,
    NormalizedNutritionItem,
)
from app.services.product_lookup import ProductLookupResult, ProductLookupScoring


def _build_lookup_result(**overrides: Any) -> ProductLookupResult:
    now = datetime(2026, 12, 10, 12, 0, 0, tzinfo=UTC)
    defaults: dict[str, Any] = {
        "gtin14": "03017620422003",
        "barcode": "3017620422003",
        "barcode_format": "EAN_13",
        "product_type": "food",
        "source_name": "open_food_facts",
        "source_api_version": "v3",
        "name": "Hazelnut Spread",
        "brand": "Ferrero",
        "generic_name": None,
        "quantity_text": "400 g",
        "serving_size_text": "15 g",
        "serving_quantity": Decimal("15.000"),
        "serving_quantity_unit": "g",
        "image_url": "https://images.openfoodfacts.org/product.jpg",
        "image_thumb_url": "https://images.openfoodfacts.org/thumb.jpg",
        "primary_lang": "en",
        "countries_tags": ("en:france",),
        "languages_tags": ("en:english",),
        "source_completeness_score": Decimal("0.8750"),
        "source_completeness_origin": "open_food_facts_checklist",
        "nutrition_facts": (
            NormalizedNutritionItem(
                nutrient_key="energy_kcal",
                basis="100g",
                value_numeric=Decimal("539.0000"),
                unit="kcal",
                data_state="known",
                value_origin="inferred",
                raw_value_text="539",
                raw_unit="kcal",
            ),
            NormalizedNutritionItem(
                nutrient_key="fiber",
                basis="100g",
                value_numeric=None,
                unit=None,
                data_state="unknown",
                value_origin="none",
            ),
            NormalizedNutritionItem(
                nutrient_key="salt",
                basis="100g",
                value_numeric=Decimal("0.0000"),
                unit="g",
                data_state="known",
                value_origin="inferred",
                raw_value_text="0",
                raw_unit="g",
            ),
            NormalizedNutritionItem(
                nutrient_key="sugars",
                basis="100g",
                value_numeric=Decimal("58.0000"),
                unit="g",
                data_state="conflicting",
                value_origin="inferred",
                raw_value_text="58",
                raw_unit="g",
                notes="sugars exceeds carbohydrates beyond 0.5 g tolerance",
            ),
            NormalizedNutritionItem(
                nutrient_key="proteins",
                basis="serving",
                value_numeric=None,
                unit=None,
                data_state="unknown",
                value_origin="none",
            ),
        ),
        "ingredients": (
            NormalizedIngredientItem(
                language="en",
                raw_text="Sugar, Hazelnuts (13%)",
                parsed_items=(
                    NormalizedIngredientNode(position=1, id="en:sugar", text="Sugar"),
                    NormalizedIngredientNode(
                        position=2,
                        id="en:hazelnuts",
                        text="Hazelnuts",
                        percent=Decimal("13"),
                        raw_percentages=(("percent", "13"),),
                        vegan="yes",
                        vegetarian="yes",
                        from_palm_oil="no",
                        sub_ingredients=(
                            NormalizedIngredientNode(
                                position=1,
                                id="en:roasted-hazelnuts",
                                text="Roasted Hazelnuts",
                            ),
                        ),
                    ),
                ),
                parse_status="parsed",
            ),
        ),
        "allergens": (
            NormalizedAllergenItem(
                allergen_tag="__all__",
                allergen_name="Allergen information unknown",
                status="unknown",
                source="off_tag",
                raw_tag=None,
            ),
        ),
        "allergen_conflicts": (),
        "data_quality_errors": (),
        "data_quality_warnings": ("conflicting_macros",),
        "field_states": (
            ("allergens", "unknown"),
            ("brand", "known"),
            ("ingredients", "parsed"),
            ("name", "known"),
            ("nutrition", "conflicting"),
        ),
        "source_product_id": "3017620422003",
        "source_schema_version": 1004,
        "source_language": "en",
        "source_last_modified_at": datetime(2026, 11, 1, 10, 30, 0, tzinfo=UTC),
        "source_warnings_json": json.dumps(
            [{"field": {"id": "energy-kcal_100g"}, "message": {"en": "raw off warning"}}]
        ),
        "retrieved_at": now,
        "normalized_at": now,
        "expires_at": now + timedelta(days=30),
        "source_status": "active",
        "last_refresh_status": "success",
        "freshness_warning": False,
        "cache_status": "cache_miss_fetched",
        "stale_reason": None,
    }
    defaults.update(overrides)
    return ProductLookupResult(**defaults)


def test_explicit_zero_vs_unknown_null_and_decimal_string_precision() -> None:
    """Explicit zero must remain '0.0000' while missing nutrients remain null."""
    result = _build_lookup_result()
    response = ProductResponse.from_lookup_result(result)
    payload = json.loads(response.model_dump_json())

    facts_by_key = {(f["basis"], f["nutrient_key"]): f for f in payload["nutrition"]["facts"]}

    salt = facts_by_key[("100g", "salt")]
    assert salt["value"] == "0.0000"
    assert isinstance(salt["value"], str)
    assert salt["reported_value"] is None
    assert salt["data_state"] == "known"
    assert salt["value_origin"] == "inferred"

    energy = facts_by_key[("100g", "energy_kcal")]
    assert energy["value"] == "539.0000"
    assert isinstance(energy["value"], str)

    fiber = facts_by_key[("100g", "fiber")]
    assert fiber["value"] is None
    assert fiber["reported_value"] is None
    assert fiber["data_state"] == "unknown"
    assert fiber["value_origin"] == "none"

    assert payload["identity"]["serving_quantity"] == "15.000"
    assert payload["data_quality"]["source_completeness_score"] == "0.8750"


def test_negative_zero_canonicalizes_to_positive_zero_string() -> None:
    """Direct construction with -0.0000 must serialize as '0.0000', never '-0.0000'."""
    entry = NutritionValueResponse(
        nutrient_key="sugars",
        basis="100g",
        value=Decimal("-0.0000"),
        unit="g",
        data_state="known",
        value_origin="inferred",
    )
    assert entry.model_dump(mode="json")["value"] == "0.0000"

    conflicting_zero = NutritionValueResponse(
        nutrient_key="salt",
        basis="100g",
        value=None,
        reported_value=Decimal("-0.0000"),
        unit="g",
        data_state="conflicting",
        value_origin="inferred",
    )
    assert conflicting_zero.model_dump(mode="json")["reported_value"] == "0.0000"


def test_conflicting_invalid_not_declared_and_not_applicable_states() -> None:
    """Conflicting sets value=null + reported_value; non-known states never leak into value."""
    result = _build_lookup_result(
        nutrition_facts=(
            NormalizedNutritionItem(
                nutrient_key="sugars",
                basis="100g",
                value_numeric=Decimal("58.0000"),
                unit="g",
                data_state="conflicting",
                value_origin="inferred",
                raw_value_text="58",
                raw_unit="g",
                notes="sugars > carbohydrates",
            ),
            NormalizedNutritionItem(
                nutrient_key="fat",
                basis="100g",
                value_numeric=None,
                unit=None,
                data_state="invalid",
                value_origin="inferred",
                raw_value_text="-2.5",
                raw_unit="g",
                notes="negative_value",
            ),
            NormalizedNutritionItem(
                nutrient_key="sodium",
                basis="100g",
                value_numeric=None,
                unit=None,
                data_state="not_declared",
                value_origin="none",
            ),
            NormalizedNutritionItem(
                nutrient_key="alcohol",
                basis="100g",
                value_numeric=None,
                unit=None,
                data_state="not_applicable",
                value_origin="none",
            ),
        )
    )
    response = ProductResponse.from_lookup_result(result)
    by_key = {f.nutrient_key: f for f in response.nutrition.facts}

    assert by_key["sugars"].value is None
    assert by_key["sugars"].reported_value == Decimal("58.0000")
    assert by_key["sugars"].issue == "sugars > carbohydrates"

    assert by_key["fat"].value is None
    assert by_key["fat"].reported_value is None
    assert by_key["fat"].raw_value_text == "-2.5"
    assert by_key["fat"].issue == "negative_value"

    assert by_key["sodium"].value is None
    assert by_key["sodium"].reported_value is None
    assert by_key["sodium"].value_origin == "none"

    assert by_key["alcohol"].value is None
    assert by_key["alcohol"].reported_value is None
    assert by_key["alcohol"].value_origin == "none"


def test_nutrition_state_invariant_rejections() -> None:
    """NutritionValueResponse rejects conflicting value!=null or invalid unknown values."""
    bad_cases: list[dict[str, Any]] = [
        {
            "nutrient_key": "x",
            "basis": "100g",
            "value": None,
            "data_state": "known",
            "value_origin": "inferred",
        },
        {
            "nutrient_key": "x",
            "basis": "100g",
            "value": Decimal("1"),
            "reported_value": Decimal("1"),
            "data_state": "known",
            "value_origin": "inferred",
        },
        {
            "nutrient_key": "x",
            "basis": "100g",
            "value": Decimal("1"),
            "data_state": "known",
            "value_origin": "none",
        },
        {
            "nutrient_key": "x",
            "basis": "100g",
            "value": Decimal("10"),
            "reported_value": Decimal("10"),
            "data_state": "conflicting",
            "value_origin": "inferred",
        },
        {
            "nutrient_key": "x",
            "basis": "100g",
            "value": None,
            "reported_value": None,
            "data_state": "conflicting",
            "value_origin": "inferred",
        },
        {
            "nutrient_key": "x",
            "basis": "100g",
            "value": None,
            "reported_value": Decimal("10"),
            "data_state": "conflicting",
            "value_origin": "derived",
        },
        {
            "nutrient_key": "x",
            "basis": "100g",
            "value": Decimal("1"),
            "data_state": "invalid",
            "value_origin": "inferred",
        },
        {
            "nutrient_key": "x",
            "basis": "100g",
            "value": None,
            "data_state": "invalid",
            "value_origin": "none",
        },
        {
            "nutrient_key": "x",
            "basis": "100g",
            "value": Decimal("0"),
            "data_state": "unknown",
            "value_origin": "none",
        },
        {
            "nutrient_key": "x",
            "basis": "100g",
            "value": None,
            "data_state": "unknown",
            "value_origin": "inferred",
        },
    ]
    for kwargs in bad_cases:
        with pytest.raises(ValidationError):
            NutritionValueResponse(**kwargs)

    with pytest.raises(TypeError):
        IngredientNodeResponse.from_domain({"position": 1})


def test_multiple_bases_and_qualified_missing_field_identifiers() -> None:
    """Missing nutrient fields must preserve basis qualification across 100g/100ml/serving."""
    result = _build_lookup_result(
        nutrition_facts=(
            NormalizedNutritionItem(
                nutrient_key="fiber",
                basis="100g",
                value_numeric=None,
                unit=None,
                data_state="unknown",
                value_origin="none",
            ),
            NormalizedNutritionItem(
                nutrient_key="calcium",
                basis="100ml",
                value_numeric=None,
                unit=None,
                data_state="unknown",
                value_origin="none",
            ),
            NormalizedNutritionItem(
                nutrient_key="protein",
                basis="serving",
                value_numeric=None,
                unit=None,
                data_state="unknown",
                value_origin="none",
            ),
        )
    )
    response = ProductResponse.from_lookup_result(result)
    assert response.nutrition.missing_fields == [
        "100g:fiber",
        "100ml:calcium",
        "serving:protein",
    ]

    with pytest.raises(ValidationError):
        ProductNutritionResponse(facts=[], missing_fields=["fiber"])


def test_nested_ingredient_hierarchy_and_raw_only_null_parsed_items() -> None:
    """Nested ingredient hierarchy, decimal precision, and unparsed null items are preserved."""
    parsed_result = _build_lookup_result()
    parsed_response = ProductResponse.from_lookup_result(parsed_result)
    hazelnut = parsed_response.ingredients[0].parsed_items[1]  # type: ignore[index]
    assert hazelnut.percent == Decimal("13")
    assert hazelnut.raw_percentages == {"percent": "13"}
    assert len(hazelnut.sub_ingredients) == 1
    assert hazelnut.sub_ingredients[0].text == "Roasted Hazelnuts"

    raw_only_result = _build_lookup_result(
        ingredients=(
            NormalizedIngredientItem(
                language="fr",
                raw_text="Sucre, noisettes",
                parsed_items=None,
                parse_status="raw_only",
            ),
        )
    )
    raw_only_response = ProductResponse.from_lookup_result(raw_only_result)
    assert raw_only_response.ingredients[0].raw_text == "Sucre, noisettes"
    assert raw_only_response.ingredients[0].parsed_items is None
    assert raw_only_response.ingredients[0].parse_status == "raw_only"


def test_allergen_unknown_fallback_conflicts_and_free_from_guard() -> None:
    """__all__ unknown fallback, conflict disclosures, and free_from/declared invariant work."""
    fallback_response = ProductResponse.from_lookup_result(_build_lookup_result())
    assert len(fallback_response.allergens.items) == 1
    assert fallback_response.allergens.items[0].allergen_tag == "__all__"
    assert fallback_response.allergens.items[0].status == "unknown"
    assert fallback_response.allergens.conflicts == []

    conflict_result = _build_lookup_result(
        allergens=(
            NormalizedAllergenItem(
                allergen_tag="en:milk",
                allergen_name="Milk",
                status="contains",
                source="inferred",
                raw_tag="milk",
            ),
            NormalizedAllergenItem(
                allergen_tag="en:milk",
                allergen_name="Milk",
                status="may_contain",
                source="off_tag",
                raw_tag="en:milk",
            ),
            NormalizedAllergenItem(
                allergen_tag="en:gluten",
                allergen_name="Gluten",
                status="free_from",
                source="declared",
                raw_tag="declared:gluten-free",
            ),
        ),
        allergen_conflicts=(
            AllergenConflict(
                allergen_tag="en:milk",
                allergen_name="Milk",
                statuses=("contains", "may_contain"),
                sources=("inferred", "off_tag"),
            ),
        ),
    )
    conflict_response = ProductResponse.from_lookup_result(conflict_result)
    assert len(conflict_response.allergens.conflicts) == 1
    assert conflict_response.allergens.conflicts[0].statuses == ["contains", "may_contain"]
    assert conflict_response.allergens.items[2].status == "free_from"
    assert conflict_response.allergens.items[2].source == "declared"

    with pytest.raises(ValidationError):
        AllergenItemResponse(
            allergen_tag="en:milk",
            allergen_name="Milk",
            status="free_from",
            source="off_tag",
        )


def test_data_quality_provenance_and_absence_of_raw_or_internal_fields() -> None:
    """Public JSON omits raw OFF payloads, raw source warnings, UUIDs, and refresh claims."""
    result = _build_lookup_result(
        freshness_warning=True,
        cache_status="stale_fallback",
        stale_reason="upstream_timeout",
        source_completeness_score=Decimal("0.6250"),
    )
    response = ProductResponse.from_lookup_result(result)
    dumped = response.model_dump(mode="json")

    assert dumped["data_quality"]["source_completeness_score"] == "0.6250"
    assert dumped["data_quality"]["source_completeness_origin"] == "open_food_facts_checklist"
    assert set(dumped["data_quality"].keys()) == {
        "source_completeness_score",
        "source_completeness_origin",
        "field_states",
        "warnings",
        "errors",
    }
    score_desc = DataQualityResponse.model_fields["source_completeness_score"].description or ""
    assert "not owl's nest trust or nutrition score" in score_desc.lower()
    assert dumped["provenance"]["freshness_warning"] is True
    assert dumped["provenance"]["stale_reason"] == "upstream_timeout"
    assert dumped["provenance"]["cache_status"] == "stale_fallback"
    assert dumped["provenance"]["attribution"] == DEFAULT_OFF_ATTRIBUTION
    assert dumped["provenance"]["disclaimer"] == DEFAULT_LEGAL_DISCLAIMER

    def _collect_json_keys(obj: Any) -> set[str]:
        keys: set[str] = set()
        if isinstance(obj, dict):
            for key, val in obj.items():
                keys.add(key)
                keys.update(_collect_json_keys(val))
        elif isinstance(obj, list):
            for item in obj:
                keys.update(_collect_json_keys(item))
        return keys

    all_keys = _collect_json_keys(dumped)
    for forbidden_key in (
        "raw_payload",
        "raw_payload_json",
        "source_warnings",
        "source_warnings_json",
        "refresh_claim_id",
        "product_id",
    ):
        assert forbidden_key not in all_keys
    assert "raw off warning" not in response.model_dump_json()
    assert "id" not in dumped
    assert "id" not in dumped["provenance"]


def test_unexpected_fields_rejected_across_public_schemas() -> None:
    """Every public schema enforces ConfigDict(extra='forbid')."""
    with pytest.raises(ValidationError):
        ErrorDetail(code="INVALID_BARCODE", message="Bad", unexpected="x")

    with pytest.raises(ValidationError):
        ErrorResponse(error=ErrorDetail(code="INVALID_BARCODE", message="Bad"), trace="leak")

    with pytest.raises(ValidationError):
        ProductIdentityResponse(name="Food", raw_payload={"secret": 1})

    with pytest.raises(ValidationError):
        DataQualityResponse(field_states={"name": "known"}, internal_confidence=0.99)

    with pytest.raises(ValidationError):
        ProvenanceResponse(
            source_name="open_food_facts",
            source_api_version="v3",
            source_product_id="3017620422003",
            retrieved_at=datetime.now(UTC),
            normalized_at=datetime.now(UTC),
            expires_at=datetime.now(UTC),
            source_status="active",
            last_refresh_status="success",
            cache_status="fresh_hit",
            freshness_warning=False,
            refresh_claim_id="1234",
        )

    with pytest.raises(ValidationError):
        IngredientNodeResponse(position=1, id="en:sugar", text="Sugar", db_uuid="123")

    with pytest.raises(ValidationError):
        ProductIngredientResponse(language="en", parse_status="unknown", internal_id="abc")

    with pytest.raises(ValidationError):
        AllergenConflictResponse(
            allergen_tag="en:milk",
            allergen_name="Milk",
            statuses=["contains", "may_contain"],
            hidden=True,
        )

    with pytest.raises(ValidationError):
        ProductAllergensResponse(items=[], conflicts=[], raw_tags=[])

    # Confirm valid ErrorResponse round-trips cleanly when extra fields are absent
    err = ErrorResponse(
        error=ErrorDetail(
            code="INVALID_BARCODE",
            message="Invalid GS1 check digit.",
            details={"submitted_barcode": "3017620422004"},
        )
    )
    assert err.model_dump(mode="json") == {
        "error": {
            "code": "INVALID_BARCODE",
            "message": "Invalid GS1 check digit.",
            "details": {"submitted_barcode": "3017620422004"},
        }
    }


@pytest.mark.parametrize(
    ("raw_val", "expected_json"),
    [
        (Decimal("0"), "0.0000"),
        (Decimal("0.0"), "0.0000"),
        (Decimal("-0.0000"), "0.0000"),
        (Decimal("0E-12"), "0.0000"),
        (Decimal("0E+99999999"), "0.0000"),
        (Decimal("0.0400"), "0.0400"),
        (Decimal("0.5000000000000000000000000"), "0.5"),
        (Decimal("0." + "5" + "0" * 1000), "0.5"),
        (Decimal("0.00000357"), "0.00000357"),
        (Decimal("3.57E-9"), "0.00000000357"),
        (Decimal("1E-24"), "0.000000000000000000000001"),
        (Decimal("99999999.99995"), "99999999.99995"),
        (Decimal("99999999." + "9" * 24), "99999999." + "9" * 24),
        (Decimal("5E+2"), "500"),
    ],
)
def test_proposal_a_fixed_point_serialization_valid_cases(
    raw_val: Decimal, expected_json: str
) -> None:
    """Verify valid Decimals serialize canonically without scientific notation or float drift."""
    from app.schemas.product import _serialize_bounded_fixed_point

    item = NutritionValueResponse(
        nutrient_key="vitamin_d",
        basis="100g",
        value=raw_val,
        unit="g",
        data_state="known",
        value_origin="inferred",
    )
    dumped = item.model_dump(mode="json")
    assert dumped["value"] == expected_json
    assert _serialize_bounded_fixed_point(raw_val) == expected_json


@pytest.mark.parametrize(
    "bad_val",
    [
        Decimal("100000000"),
        Decimal("1E+100000000"),
        Decimal("1E-100000000"),
        Decimal("1E-25"),
        Decimal("0.1234567890123456789012345"),
        Decimal("0." + "5" + "0" * 1000 + "1"),
        Decimal("NaN"),
        Decimal("Infinity"),
    ],
)
def test_proposal_a_bounded_serializer_rejects_out_of_policy_and_extreme_exponents(
    bad_val: Decimal,
) -> None:
    """Verify extreme exponents, excessive precision, and overflow fail validation before allocation."""
    from app.schemas.product import _serialize_bounded_fixed_point, _validate_bounded_decimal

    with pytest.raises(ValidationError):
        NutritionValueResponse(
            nutrient_key="vitamin_d",
            basis="100g",
            value=bad_val,
            unit="g",
            data_state="known",
            value_origin="inferred",
        )

    with pytest.raises(ValueError):
        _validate_bounded_decimal(bad_val)

    with pytest.raises(ValueError):
        _serialize_bounded_fixed_point(bad_val)


def test_proposal_a_negative_nonzero_behavior_for_non_negative_vs_finite_decimal() -> None:
    """Verify NonNegativeDecimal rejects negative nonzero while FiniteDecimal preserves signed fixed-point."""
    from app.schemas.product import _serialize_bounded_fixed_point

    with pytest.raises(ValidationError):
        NutritionValueResponse(
            nutrient_key="fat",
            basis="100g",
            value=Decimal("-0.0001"),
            unit="g",
            data_state="known",
            value_origin="declared",
        )

    node = IngredientNodeResponse(
        position=1,
        id="en:salt",
        text="Salt",
        percent=Decimal("-0.0001"),
    )
    assert node.model_dump(mode="json")["percent"] == "-0.0001"
    assert _serialize_bounded_fixed_point(Decimal("-0.0001")) == "-0.0001"
    with pytest.raises(ValueError):
        _serialize_bounded_fixed_point(Decimal("-1E+100000000"))
    with pytest.raises(ValueError):
        _serialize_bounded_fixed_point(Decimal("-1E-25"))


def test_scoring_response_point_interval_withheld_and_validation() -> None:
    """Verify ProductScoringResponse point, interval, withheld, and invariant validation."""
    computed_at = datetime(2026, 12, 22, 12, 30, 0, tzinfo=UTC)

    # Default unexposed ProductResponse serializes scoring=None
    base_res = ProductResponse.from_lookup_result(_build_lookup_result())
    assert base_res.scoring is None

    # Point score projection
    point_scoring = ProductLookupScoring(
        engine_version="v1.1.0",
        scoreable=True,
        profile="general_solid_foods_100g",
        basis="100g",
        sugar_basis="added_sugars",
        is_interval=False,
        score=Decimal("80.00"),
        score_min=None,
        score_max=None,
        grade="A",
        grade_min=None,
        grade_max=None,
        withholding_reason=None,
        missing_inputs=(),
        warnings=("sodium_derived_from_salt",),
        negative_points=5,
        positive_points_min=3,
        positive_points_max=3,
        protein_capped=False,
        computed_at=computed_at,
    )
    point_dumped = ProductResponse.from_lookup_result(
        _build_lookup_result(scoring=point_scoring)
    ).model_dump(mode="json")
    assert point_dumped["scoring"] == {
        "engine_version": "v1.1.0",
        "scoreable": True,
        "profile": "general_solid_foods_100g",
        "basis": "100g",
        "sugar_basis": "added_sugars",
        "is_interval": False,
        "score": "80.00",
        "score_min": None,
        "score_max": None,
        "grade": "A",
        "grade_min": None,
        "grade_max": None,
        "withholding_reason": None,
        "missing_inputs": [],
        "warnings": ["sodium_derived_from_salt"],
        "negative_points": 5,
        "positive_points_min": 3,
        "positive_points_max": 3,
        "protein_capped": False,
        "engine_family": None,
        "scoreability_tier": None,
        "profile_label": None,
        "classification_domain": None,
        "category_id": None,
        "policy_status": None,
        "direct_coverage_percent": None,
        "effective_coverage_percent": None,
        "coverage_tier": None,
        "available_dimensions_count": None,
        "total_dimensions_count": None,
        "dimension_breakdown": {},
        "score_floor": None,
        "score_ceiling": None,
        "explanation_summary": None,
        "evaluation_pathway": "deterministic",
        "ai_methodology_version": None,
        "category_resolution_explanation": None,
        "category_evidence_citations": [],
        "computed_at": "2026-12-22T12:30:00Z",
        "disclaimer": DEFAULT_SCORING_DISCLAIMER,
    }

    # v2.0.0 provisional launch point score with classification metadata
    v2_water_scoring = ProductLookupScoring(
        engine_version="v2.0.0",
        scoreable=True,
        profile="plain_drinking_water_100ml",
        basis="100ml",
        sugar_basis="water_zero_declared",
        is_interval=False,
        score=Decimal("80.00"),
        score_min=None,
        score_max=None,
        grade="A",
        grade_min=None,
        grade_max=None,
        withholding_reason=None,
        missing_inputs=(),
        warnings=("plain_water_reference_profile",),
        negative_points=0,
        positive_points_min=0,
        positive_points_max=0,
        protein_capped=False,
        classification_domain="human_edible",
        category_id="provisional_plain_drinking_waters_100ml",
        policy_status="provisional_launch",
        computed_at=computed_at,
    )
    v2_water_dumped = ProductResponse.from_lookup_result(
        _build_lookup_result(scoring=v2_water_scoring)
    ).model_dump(mode="json")
    assert v2_water_dumped["scoring"]["engine_version"] == "v2.0.0"
    assert v2_water_dumped["scoring"]["profile"] == "plain_drinking_water_100ml"
    assert v2_water_dumped["scoring"]["sugar_basis"] == "water_zero_declared"
    assert v2_water_dumped["scoring"]["policy_status"] == "provisional_launch"

    # Interval score projection
    interval_scoring = ProductLookupScoring(
        engine_version="v1.1.0",
        scoreable=True,
        profile="general_solid_foods_100g",
        basis="100g",
        sugar_basis="added_sugars",
        is_interval=True,
        score=None,
        score_min=Decimal("44.00"),
        score_max=Decimal("62.00"),
        grade=None,
        grade_min="C",
        grade_max="B",
        withholding_reason=None,
        missing_inputs=("fiber",),
        warnings=("protein_capped_high_negative_points",),
        negative_points=14,
        positive_points_min=2,
        positive_points_max=6,
        protein_capped=True,
        computed_at=computed_at,
    )
    interval_dumped = ProductResponse.from_lookup_result(
        _build_lookup_result(scoring=interval_scoring)
    ).model_dump(mode="json")
    assert interval_dumped["scoring"]["is_interval"] is True
    assert interval_dumped["scoring"]["score"] is None
    assert interval_dumped["scoring"]["score_min"] == "44.00"
    assert interval_dumped["scoring"]["score_max"] == "62.00"
    assert interval_dumped["scoring"]["grade_min"] == "C"
    assert interval_dumped["scoring"]["grade_max"] == "B"

    # Withheld score projection (0 score normalized cleanly when point)
    withheld_scoring = ProductLookupScoring(
        engine_version="v1.1.0",
        scoreable=False,
        profile=None,
        basis=None,
        sugar_basis="added_sugars",
        is_interval=False,
        score=None,
        score_min=None,
        score_max=None,
        grade=None,
        grade_min=None,
        grade_max=None,
        withholding_reason="unknown_category_provenance_source",
        missing_inputs=(),
        warnings=("unknown_category_provenance_source",),
        negative_points=None,
        positive_points_min=None,
        positive_points_max=None,
        protein_capped=False,
        computed_at=computed_at,
    )
    withheld_dumped = ProductResponse.from_lookup_result(
        _build_lookup_result(scoring=withheld_scoring)
    ).model_dump(mode="json")
    assert withheld_dumped["scoring"]["scoreable"] is False
    assert withheld_dumped["scoring"]["withholding_reason"] == "unknown_category_provenance_source"

    # Invariant enforcement mirrors DB check constraint
    with pytest.raises(ValidationError):
        ProductScoringResponse(
            engine_version="v1.1.0",
            scoreable=False,
            is_interval=False,
            score=Decimal("50.00"),
            withholding_reason="ambiguous_category",
            computed_at=computed_at,
        )
    with pytest.raises(ValidationError):
        ProductScoringResponse(
            engine_version="v1.1.0",
            scoreable=True,
            is_interval=True,
            score_min=Decimal("60.00"),
            score_max=Decimal("60.00"),
            grade_min="B",
            grade_max="B",
            computed_at=computed_at,
        )
    with pytest.raises(ValidationError):
        ProductScoringResponse(
            engine_version="v1.1.0",
            scoreable=True,
            is_interval=False,
            score=Decimal("101.00"),
            grade="A",
            computed_at=computed_at,
        )

    # Single-band interval (grade_min == grade_max with populated matching grade) is valid
    single_band_interval = ProductLookupScoring(
        engine_version="v1.1.0",
        scoreable=True,
        profile="general_solid_foods_100g",
        basis="100g",
        sugar_basis="added_sugars",
        is_interval=True,
        score=None,
        score_min=Decimal("64.00"),
        score_max=Decimal("74.00"),
        grade="B",
        grade_min="B",
        grade_max="B",
        withholding_reason=None,
        missing_inputs=("100g:fiber",),
        warnings=(),
        negative_points=10,
        positive_points_min=2,
        positive_points_max=7,
        protein_capped=False,
        computed_at=computed_at,
    )
    single_band_dumped = ProductResponse.from_lookup_result(
        _build_lookup_result(scoring=single_band_interval)
    ).model_dump(mode="json")
    assert single_band_dumped["scoring"]["is_interval"] is True
    assert single_band_dumped["scoring"]["score"] is None
    assert single_band_dumped["scoring"]["grade"] == "B"
    assert single_band_dumped["scoring"]["grade_min"] == "B"
    assert single_band_dumped["scoring"]["grade_max"] == "B"

    # Cross-band interval with populated grade or single-band interval with mismatched grade fails
    with pytest.raises(ValidationError):
        ProductScoringResponse(
            engine_version="v1.1.0",
            scoreable=True,
            is_interval=True,
            score_min=Decimal("64.00"),
            score_max=Decimal("74.00"),
            grade="A",
            grade_min="B",
            grade_max="B",
            computed_at=computed_at,
        )
    with pytest.raises(ValidationError):
        ProductScoringResponse(
            engine_version="v1.1.0",
            scoreable=True,
            is_interval=True,
            score_min=Decimal("70.00"),
            score_max=Decimal("80.00"),
            grade="B",
            grade_min="B",
            grade_max="A",
            computed_at=computed_at,
        )


def test_ingredient_node_preserves_quantity_and_taxonomy_flag_in_json() -> None:
    """IngredientNodeResponse exposes optional additive quantity and is_in_taxonomy metadata."""
    node = NormalizedIngredientNode(
        position=1,
        id="en:flavour-enhancer",
        text="Flavour enhancer",
        quantity="635",
        is_in_taxonomy=True,
    )
    unrecognized = NormalizedIngredientNode(
        position=2,
        id="en:Creative visualization",
        text="Creative visualization",
        is_in_taxonomy=False,
    )
    res = ProductResponse.from_lookup_result(
        _build_lookup_result(
            ingredients=(
                NormalizedIngredientItem(
                    language="en",
                    raw_text="Flavour enhancer (635), Creative visualization",
                    parsed_items=(node, unrecognized),
                    parse_status="parsed",
                ),
            )
        )
    ).model_dump(mode="json")
    assert res["ingredients"][0]["parsed_items"][0]["quantity"] == "635"
    assert res["ingredients"][0]["parsed_items"][0]["is_in_taxonomy"] is True
    assert res["ingredients"][0]["parsed_items"][1]["quantity"] is None
    assert res["ingredients"][0]["parsed_items"][1]["is_in_taxonomy"] is False


def test_dynamic_v3_governed_profile_and_three_state_contract() -> None:
    """v3.0.0 validates profile IDs against governed registry and exposes engine_family + scoreability_tier."""
    computed_at = datetime(2026, 12, 29, 12, 0, tzinfo=UTC)
    v3_fruit = ProductLookupScoring(
        engine_version="v3.0.0",
        scoreable=True,
        profile="produce_fruit_solids_100g",
        engine_family="solid_core",
        scoreability_tier="partial",
        profile_label="Fruit & fruit prep (per 100 g)",
        basis="100g",
        sugar_basis="intrinsic_fruit_sugars",
        is_interval=False,
        score=Decimal("82.00"),
        score_min=None,
        score_max=None,
        grade="A",
        grade_min=None,
        grade_max=None,
        withholding_reason=None,
        missing_inputs=("100g:added_sugars",),
        warnings=("intrinsic_fruit_sugars_excluded",),
        negative_points=7,
        positive_points_min=2,
        positive_points_max=2,
        protein_capped=False,
        direct_coverage_percent=Decimal("83.33"),
        effective_coverage_percent=Decimal("83.33"),
        coverage_tier="high_partial",
        available_dimensions_count=5,
        total_dimensions_count=6,
        dimension_breakdown=(
            ("energy", "direct_label"),
            ("fiber", "direct_label"),
            ("proteins", "direct_label"),
            ("saturated_fat", "direct_label"),
            ("sodium", "direct_label"),
            ("sugars_metric", "missing"),
        ),
        score_floor=Decimal("82.00"),
        score_ceiling=Decimal("82.00"),
        explanation_summary="Intrinsic fruit sugars were not penalized as added sugars.",
        computed_at=computed_at,
    )
    dumped = ProductResponse.from_lookup_result(_build_lookup_result(scoring=v3_fruit)).model_dump(
        mode="json"
    )
    assert dumped["scoring"]["profile"] == "produce_fruit_solids_100g"
    assert dumped["scoring"]["engine_family"] == "solid_core"
    assert dumped["scoring"]["scoreability_tier"] == "partial"
    assert dumped["scoring"]["profile_label"] == "Fruit & fruit prep (per 100 g)"

    # Arbitrary un-governed profile ID MUST be rejected even on v3.0.0
    with pytest.raises(ValidationError):
        ProductScoringResponse(
            engine_version="v3.0.0",
            scoreable=True,
            profile="arbitrary_unregistered_profile",
            basis="100g",
            is_interval=False,
            score=Decimal("70.00"),
            grade="B",
            computed_at=computed_at,
        )

    # New v3 profile ID MUST NOT sneak into legacy v2.0.0 responses
    with pytest.raises(ValidationError):
        ProductScoringResponse(
            engine_version="v2.0.0",
            scoreable=True,
            profile="produce_fruit_solids_100g",
            basis="100g",
            is_interval=False,
            score=Decimal("70.00"),
            grade="B",
            computed_at=computed_at,
        )


def test_unified_ai_assisted_scoring_schema_and_validation() -> None:
    """Unified ProductScoringResponse supports ai_assisted evidence without leaking internals."""
    computed_at = datetime(2026, 12, 30, 12, 0, tzinfo=UTC)
    ai_scoring = ProductLookupScoring(
        engine_version="v3.0.0",
        scoreable=True,
        profile="general_solid_foods_100g",
        engine_family="solid_core",
        scoreability_tier="partial",
        profile_label="General solid foods (per 100 g)",
        basis="100g",
        sugar_basis="total_sugars_fallback",
        is_interval=False,
        score=Decimal("79.99"),
        score_min=None,
        score_max=None,
        grade="B",
        grade_min=None,
        grade_max=None,
        withholding_reason=None,
        missing_inputs=("100g:added_sugars",),
        warnings=("category_resolved_via_ai_evidence", "grade_capped_to_b_ai_category_recovery"),
        negative_points=2,
        positive_points_min=4,
        positive_points_max=4,
        protein_capped=False,
        classification_domain="human_edible",
        category_id="provisional_noodles_and_pasta_100g",
        policy_status="provisional_launch",
        direct_coverage_percent=Decimal("83.33"),
        effective_coverage_percent=Decimal("100.00"),
        coverage_tier="proxy_complete",
        available_dimensions_count=6,
        total_dimensions_count=6,
        score_floor=Decimal("79.99"),
        score_ceiling=Decimal("79.99"),
        explanation_summary="Pasta profile evaluated cleanly.",
        evaluation_pathway="ai_assisted",
        ai_methodology_version="ai-fallback-v1.0.0",
        category_resolution_explanation=(
            "Category resolved from verified product metadata evidence because Open Food Facts "
            "category tags were incomplete; nutrition values and scoring limits were unchanged."
        ),
        category_evidence_citations=(("product_name", "Fusilli Pasta"),),
        computed_at=computed_at,
    )
    dumped = ProductResponse.from_lookup_result(
        _build_lookup_result(scoring=ai_scoring)
    ).model_dump(mode="json")
    scoring_out = dumped["scoring"]
    assert scoring_out["evaluation_pathway"] == "ai_assisted"
    assert scoring_out["ai_methodology_version"] == "ai-fallback-v1.0.0"
    assert "verified product metadata" in scoring_out["category_resolution_explanation"]
    assert scoring_out["category_evidence_citations"] == [
        {"field": "product_name", "quote": "Fusilli Pasta"}
    ]

    # Deterministic responses must reject AI methodology/explanation/citations metadata
    with pytest.raises(ValidationError):
        ProductScoringResponse(
            engine_version="v3.0.0",
            scoreable=True,
            profile="general_solid_foods_100g",
            basis="100g",
            is_interval=False,
            score=Decimal("75.00"),
            grade="B",
            evaluation_pathway="deterministic",
            ai_methodology_version="ai-fallback-v1.0.0",
            computed_at=computed_at,
        )

    with pytest.raises(ValidationError):
        ProductScoringResponse(
            engine_version="v3.0.0",
            scoreable=True,
            profile="general_solid_foods_100g",
            basis="100g",
            is_interval=False,
            score=Decimal("75.00"),
            grade="B",
            evaluation_pathway="deterministic",
            category_evidence_citations=[
                CategoryEvidenceCitationResponse(field="product_name", quote="Pasta")
            ],
            computed_at=computed_at,
        )

    # AI-assisted pathway cannot be withheld or lack methodology version
    with pytest.raises(ValidationError):
        ProductScoringResponse(
            engine_version="v3.0.0",
            scoreable=False,
            withholding_reason="missing_required_negative_nutrient",
            evaluation_pathway="ai_assisted",
            ai_methodology_version="ai-fallback-v1.0.0",
            computed_at=computed_at,
        )

    with pytest.raises(ValidationError):
        ProductScoringResponse(
            engine_version="v3.0.0",
            scoreable=True,
            profile="general_solid_foods_100g",
            basis="100g",
            is_interval=False,
            score=Decimal("75.00"),
            grade="B",
            evaluation_pathway="ai_assisted",
            computed_at=computed_at,
        )

    # Disallowed field or unexpected extra key on citation rejected strictly
    with pytest.raises(ValidationError):
        CategoryEvidenceCitationResponse(field="raw_prompt", quote="System")  # type: ignore[arg-type]

    with pytest.raises(ValidationError):
        CategoryEvidenceCitationResponse(
            field="product_name",
            quote="Fusilli Pasta",
            estimated_cost_usd="0.001",  # type: ignore[call-arg]
        )
