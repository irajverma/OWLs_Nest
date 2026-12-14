"""Tests for mandatory raw_payload adapter contract, provenance, and Gate 1(v-b) slots."""

from __future__ import annotations

from decimal import Decimal
from enum import IntEnum, StrEnum
from types import MappingProxyType
from typing import Any

import pytest

from app.services.normalization_types import (
    NormalizedNutritionItem,
    NormalizedProduct,
)
from app.services.scoring import (
    build_scoring_input,
    compute_input_hash,
    evaluate_score,
    resolve_derivation_rule_version,
)


class CustomStr(str):
    pass


class CustomInt(int):
    pass


class SampleIntEnum(IntEnum):
    V1004 = 1004


class RoleStrEnum(StrEnum):
    TARGET = "target"
    FOOD = "food"


class SchemaIntEnum(IntEnum):
    V1004 = 1004


def _make_product(
    nutrition_facts: tuple[NormalizedNutritionItem, ...] = (),
    *,
    source_schema_version: int | None = 1004,
    source_api_version: str = "v3.6",
    data_quality_warnings: tuple[str, ...] = (),
) -> NormalizedProduct:
    return NormalizedProduct(
        gtin14="03017620422003",
        barcode="3017620422003",
        barcode_format="EAN_13",
        source_product_id="3017620422003",
        product_type="food",
        source_api_version=source_api_version,
        source_schema_version=source_schema_version,
        nutrition_facts=nutrition_facts,
        data_quality_warnings=data_quality_warnings,
    )


def _valid_items() -> tuple[NormalizedNutritionItem, ...]:
    return (
        NormalizedNutritionItem(
            "energy_kj", "100g", Decimal("1750.0000"), "kJ", "known", "inferred"
        ),
        NormalizedNutritionItem(
            "saturated_fat", "100g", Decimal("1.5000"), "g", "known", "inferred"
        ),
        NormalizedNutritionItem(
            "added_sugars", "100g", Decimal("2.0000"), "g", "known", "inferred"
        ),
        NormalizedNutritionItem("sodium", "100g", Decimal("0.4000"), "g", "known", "inferred"),
        NormalizedNutritionItem("fiber", "100g", Decimal("6.0000"), "g", "known", "inferred"),
        NormalizedNutritionItem("proteins", "100g", Decimal("9.0000"), "g", "known", "inferred"),
    )


def _valid_raw(**overrides: Any) -> dict[str, Any]:
    product: dict[str, Any] = {
        "product_type": "food",
        "schema_version": 1004,
        "categories_tags": ["en:crackers"],
        "tags_sources": {"categories": {"user": {"tags": ["en:crackers"]}}},
        "nutriments": {},
    }
    product.update(overrides)
    return {"product": product}


def test_raw_payload_is_mandatory_keyword_only_with_zero_fallback() -> None:
    prod = _make_product(_valid_items())
    with pytest.raises(TypeError):
        build_scoring_input(prod)  # type: ignore[call-arg]

    si_none = build_scoring_input(prod, raw_payload=None)  # type: ignore[arg-type]
    assert si_none.raw_product_type == {
        "present": False,
        "type": "missing_or_invalid_envelope",
        "value": None,
    }
    assert evaluate_score(si_none).withholding_reason == "unsupported_product_type"


@pytest.mark.parametrize(
    "raw_pt",
    [CustomStr("food"), RoleStrEnum.FOOD, " food ", "beauty", None, 100],
)
def test_adversarial_raw_product_type_fails_gate_1_i(raw_pt: Any) -> None:
    prod = _make_product(_valid_items())
    si = build_scoring_input(prod, raw_payload=_valid_raw(product_type=raw_pt))
    res = evaluate_score(si)
    assert res.scoreable is False
    assert res.withholding_reason == "unsupported_product_type"


@pytest.mark.parametrize(
    "raw_sv",
    [CustomInt(1004), SchemaIntEnum.V1004, 1004.0, -0.0, "1004", True, False, None, 1003, 1005],
)
def test_adversarial_raw_schema_version_fails_gate_1_ii(raw_sv: Any) -> None:
    prod = _make_product(_valid_items(), source_schema_version=1004)
    si = build_scoring_input(prod, raw_payload=_valid_raw(schema_version=raw_sv))
    res = evaluate_score(si)
    assert res.scoreable is False
    assert res.withholding_reason == "unsupported_source_schema_version"


def test_mapping_proxy_parity_and_warning_independence() -> None:
    prod1 = _make_product(_valid_items(), data_quality_warnings=())
    prod2 = _make_product(_valid_items(), data_quality_warnings=("invalid_source_schema_version",))
    raw_dict = _valid_raw()
    raw_proxy = MappingProxyType(
        {
            "product": MappingProxyType(
                {
                    "product_type": "food",
                    "schema_version": 1004,
                    "categories_tags": ["en:crackers"],
                    "tags_sources": MappingProxyType(
                        {
                            "categories": MappingProxyType(
                                {"user": MappingProxyType({"tags": ["en:crackers"]})}
                            )
                        }
                    ),
                    "nutriments": MappingProxyType({}),
                }
            )
        }
    )
    si_dict = build_scoring_input(prod1, raw_payload=raw_dict)
    si_proxy = build_scoring_input(prod2, raw_payload=raw_proxy)
    assert compute_input_hash(si_dict) == compute_input_hash(si_proxy)
    assert evaluate_score(si_dict) == evaluate_score(si_proxy)


def test_source_api_version_preserved_verbatim() -> None:
    si_v3 = build_scoring_input(
        _make_product(_valid_items(), source_api_version="v3"),
        raw_payload=_valid_raw(),
    )
    si_v36 = build_scoring_input(
        _make_product(_valid_items(), source_api_version="v3.6"),
        raw_payload=_valid_raw(),
    )
    assert si_v3.source_api_version == "v3"
    assert si_v36.source_api_version == "v3.6"
    assert compute_input_hash(si_v3) != compute_input_hash(si_v36)


@pytest.mark.parametrize(
    ("bad_key", "bad_basis"),
    [
        (None, "100g"),
        ("", "100g"),
        ("unknown_nutrient", "100g"),
        (CustomStr("energy_kj"), "100g"),
        ("energy_kj", None),
        ("energy_kj", ""),
        ("energy_kj", "per_serve"),
        ("energy_kj", CustomStr("100g")),
    ],
)
def test_single_row_unsupported_slot_fails_closed_at_gate_1_vb(
    bad_key: Any, bad_basis: Any
) -> None:
    bad_row = NormalizedNutritionItem(
        nutrient_key=bad_key,  # type: ignore[arg-type]
        basis=bad_basis,  # type: ignore[arg-type]
        value_numeric=Decimal("100"),
        unit="kJ",
        data_state="known",
        value_origin="declared",
    )
    prod = _make_product((bad_row,))
    si = build_scoring_input(prod, raw_payload=_valid_raw())
    assert len(si.duplicate_nutrition_rows) == 1
    res = evaluate_score(si)
    assert res.scoreable is False
    assert res.withholding_reason == "missing_or_invalid_nutriments"


def test_resolve_derivation_rule_version_exact_str_checks() -> None:
    assert (
        resolve_derivation_rule_version(
            "target", "energy_kj", "derived", "derived_from_energy_kcal"
        )
        == "m1c-v1"
    )
    assert (
        resolve_derivation_rule_version("target", "sodium", "derived", "derived_from_salt")
        == "m1c-v1"
    )
    assert (
        resolve_derivation_rule_version(
            "upstream", "energy_kcal", "derived", "derived_from_energy_kj"
        )
        == "m1c-v1"
    )
    assert (
        resolve_derivation_rule_version(
            "upstream", "energy_kj", "derived", "derived_from_energy_kcal"
        )
        == "m1c-v1"
    )
    assert (
        resolve_derivation_rule_version(
            RoleStrEnum.TARGET, "energy_kj", "derived", "derived_from_energy_kcal"
        )
        is None
    )
    assert (
        resolve_derivation_rule_version(
            "target", CustomStr("energy_kj"), "derived", "derived_from_energy_kcal"
        )
        is None
    )
    assert (
        resolve_derivation_rule_version(
            "target", "energy_kj", "inferred", "derived_from_energy_kcal"
        )
        is None
    )
    assert (
        resolve_derivation_rule_version("other", "energy_kj", "derived", "derived_from_energy_kcal")
        is None
    )
    assert (
        resolve_derivation_rule_version("target", "fiber", "derived", "derived_from_energy_kcal")
        is None
    )
    assert resolve_derivation_rule_version("upstream", "fiber", "derived", "unknown") is None


def test_malformed_and_missing_nutrition_slots_preserved_without_coercion() -> None:
    items = (
        NormalizedNutritionItem("energy_kj", "100g", "bad", "kJ", "known", "declared"),  # type: ignore[arg-type]
        NormalizedNutritionItem("saturated_fat", "100g", b"raw", "g", "known", "declared"),  # type: ignore[arg-type]
    )
    si = build_scoring_input(_make_product(items), raw_payload=_valid_raw())
    assert si.sugar_basis is None
    res = evaluate_score(si)
    assert res.scoreable is False
    assert res.withholding_reason == "ineligible_numeric_value"
    by_k = {n.nutrient_key: n for n in si.nutrients}
    assert by_k["added_sugars"].row_present is False
    assert by_k["added_sugars"].value is None


@pytest.mark.parametrize(
    ("bad_schema", "expected_type"),
    [
        (1004.0, float),
        (CustomInt(1004), CustomInt),
        (SampleIntEnum.V1004, SampleIntEnum),
        (True, bool),
    ],
)
def test_strict_source_schema_version_rejects_non_builtin_int_without_coercion(
    bad_schema: Any,
    expected_type: type[Any],
) -> None:
    from app.services.scoring import ScoringSerializationError

    prod = NormalizedProduct(
        gtin14="03017620422003",
        barcode="3017620422003",
        barcode_format="EAN_13",
        source_product_id="3017620422003",
        source_api_version="v3.6",
        source_schema_version=bad_schema,
        product_type="food",
        nutrition_facts=(),
    )
    assert type(prod.source_schema_version) is expected_type
    si = build_scoring_input(prod, raw_payload=_valid_raw())
    if expected_type is float:
        with pytest.raises(ScoringSerializationError):
            evaluate_score(si)
    else:
        res = evaluate_score(si)
        assert res.scoreable is False
        assert res.withholding_reason == "unsupported_source_schema_version"


def test_adapter_caller_raw_payload_mutation_isolation_and_deep_freeze() -> None:
    raw_payload: dict[str, Any] = {
        "product": {
            "product_type": "food",
            "schema_version": 1004,
            "categories_tags": ["en:breads"],
            "tags_sources": {"categories": {"user": {"tags": ["en:breads"]}}},
            "nutriments": {"energy-kj_100g": 1000},
        }
    }
    si = build_scoring_input(_make_product(), raw_payload=raw_payload)
    hash_before = compute_input_hash(si)
    res_before = evaluate_score(si)

    # Mutate caller payload after adapter returns
    raw_payload["product"]["product_type"] = "beauty"
    raw_payload["product"]["schema_version"] = 9999
    raw_payload["product"]["categories_tags"].append("en:sodas")
    raw_payload["product"]["tags_sources"]["categories"]["user"]["tags"].append("en:sodas")

    assert compute_input_hash(si) == hash_before
    assert evaluate_score(si) == res_before
    assert isinstance(si.raw_product_type, MappingProxyType)
    assert isinstance(si.raw_schema_version, MappingProxyType)
    assert isinstance(si.tags_sources_canonical, MappingProxyType)
    with pytest.raises(TypeError):
        si.raw_product_type["value"] = "mutated"  # type: ignore[index]
    with pytest.raises(TypeError):
        si.tags_sources_canonical["user"] = ("mutated",)  # type: ignore[index]
