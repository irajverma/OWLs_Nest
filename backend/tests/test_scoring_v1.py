"""Tests for ScoreEngineV1, registry dispatch, Gates 1-5, worked examples, and benchmark."""

from __future__ import annotations

import ast
import pathlib
import time
from dataclasses import replace
from decimal import Decimal
from enum import IntEnum
from typing import Any

import pytest

from app.services.normalization_types import NormalizedNutritionItem, NormalizedProduct
from app.services.scoring import (
    ENGINE_VERSION_V1,
    build_scoring_input,
    compute_input_hash,
    evaluate_score,
    get_scoring_engine,
    serialize_scoring_input,
)
from app.services.scoring.types import ScoringInput
from app.services.scoring.v1 import _finalize_score


def _prod(
    items: tuple[NormalizedNutritionItem, ...],
    *,
    source_schema_version: int | None = 1004,
) -> NormalizedProduct:
    return NormalizedProduct(
        gtin14="03017620422003",
        barcode="3017620422003",
        barcode_format="EAN_13",
        source_product_id="3017620422003",
        source_api_version="v3.6",
        source_schema_version=source_schema_version,
        nutrition_facts=items,
    )


def _raw(tag: str = "en:crackers") -> dict[str, Any]:
    return {
        "product": {
            "product_type": "food",
            "schema_version": 1004,
            "categories_tags": [tag],
            "tags_sources": {"categories": {"user": {"tags": [tag]}}},
            "nutriments": {},
        }
    }


def _item(
    key: str,
    basis: str = "100g",
    val: Any = None,
    unit: str | None = "g",
    state: str = "known",
    origin: str = "inferred",
    notes: str | None = None,
) -> NormalizedNutritionItem:
    return NormalizedNutritionItem(
        nutrient_key=key,
        basis=basis,  # type: ignore[arg-type]
        value_numeric=val,
        unit=unit,
        data_state=state,  # type: ignore[arg-type]
        value_origin=origin,  # type: ignore[arg-type]
        notes=notes,
    )


def test_acyclic_dag_and_registry_dispatch() -> None:
    scoring_dir = pathlib.Path(__file__).resolve().parents[1] / "app" / "services" / "scoring"

    def _scoring_imports(filename: str) -> tuple[set[str], set[str]]:
        tree = ast.parse((scoring_dir / filename).read_text(encoding="utf-8"))
        sibling: set[str] = set()
        external: set[str] = set()
        for node in ast.walk(tree):
            if isinstance(node, ast.ImportFrom) and node.module is not None:
                if node.module.startswith("app.services.scoring"):
                    sibling.add(node.module)
                else:
                    external.add(node.module)
            elif isinstance(node, ast.Import):
                for alias in node.names:
                    if alias.name.startswith("app.services.scoring"):
                        sibling.add(alias.name)
                    else:
                        external.add(alias.name)
        return sibling, external

    expected_dag: dict[str, set[str]] = {
        "types.py": set(),
        "hashing.py": {"app.services.scoring.types"},
        "taxonomy.py": {"app.services.scoring.hashing", "app.services.scoring.types"},
        "adapter.py": {
            "app.services.scoring.hashing",
            "app.services.scoring.taxonomy",
            "app.services.scoring.types",
        },
        "v1.py": {
            "app.services.scoring.hashing",
            "app.services.scoring.taxonomy",
            "app.services.scoring.types",
        },
        "registry.py": {
            "app.services.scoring.types",
            "app.services.scoring.v1",
        },
        "__init__.py": {
            "app.services.scoring.adapter",
            "app.services.scoring.registry",
            "app.services.scoring.types",
        },
    }
    for filename, expected_siblings in expected_dag.items():
        sibling_imports, external_imports = _scoring_imports(filename)
        assert sibling_imports == expected_siblings, filename
        if filename == "types.py":
            assert "app.services.nutrition_processor" not in external_imports

    engine = get_scoring_engine(ENGINE_VERSION_V1)
    assert engine.engine_version == "v1.0.0"
    with pytest.raises(ValueError, match="Unsupported scoring engine version"):
        get_scoring_engine("v9.9.9")


def test_finalize_score_clamping_and_rounding_helper() -> None:
    assert _finalize_score(Decimal("79.995")) == Decimal("80.00")
    assert _finalize_score(Decimal("79.994")) == Decimal("79.99")
    assert _finalize_score(Decimal("-5")) == Decimal("0.00")
    assert _finalize_score(Decimal("105")) == Decimal("100.00")


def test_worked_example_2_missing_fiber_grade_interval_b_to_a() -> None:
    items = (
        _item("energy_kj", "100g", Decimal("1000"), "kJ"),
        _item("saturated_fat", "100g", Decimal("1.5"), "g"),
        _item("added_sugars", "100g", Decimal("3.0"), "g"),
        _item("sugars", "100g", Decimal("4.0"), "g"),
        _item("sodium", "100g", Decimal("0.300"), "g"),
        _item("fiber", "100g", None, "g", "unknown", "none"),
        _item("proteins", "100g", Decimal("8.5"), "g"),
    )
    si = build_scoring_input(_prod(items), raw_payload=_raw("en:breads"))
    res = evaluate_score(si)
    assert res.scoreable is True
    assert res.is_interval is True
    assert res.score is None
    assert res.score_min == Decimal("76.00")
    assert res.score_max == Decimal("86.00")
    assert res.grade is None
    assert res.grade_min == "B"
    assert res.grade_max == "A"
    assert res.missing_inputs == ("100g:fiber",)
    assert res.sugar_basis == "added_sugars"


def test_worked_example_3_beverage_zero_width_collapse_and_protein_cap() -> None:
    items = (
        _item("energy_kj", "100ml", Decimal("180"), "kJ"),
        _item("saturated_fat", "100ml", Decimal("0"), "g"),
        _item("added_sugars", "100ml", Decimal("9.5"), "g"),
        _item("sugars", "serving", Decimal("10.6"), "g"),
        _item("sodium", "100ml", Decimal("0.010"), "g"),
        _item("fiber", "100ml", Decimal("0"), "g"),
        _item("proteins", "100ml", None, "g", "unknown", "none"),
    )
    si = build_scoring_input(_prod(items), raw_payload=_raw("en:sodas"))
    res = evaluate_score(si)
    assert res.scoreable is True
    assert res.profile == "non_dairy_beverages_100ml"
    assert res.protein_capped is True
    assert res.is_interval is False
    assert res.score == Decimal("50.00")
    assert res.grade == "C"
    assert res.missing_inputs == ("100ml:proteins",)
    assert "total_sugars_unavailable_for_added_sugars_crosscheck" in res.warnings


def test_worked_example_7_withheld_insufficient_positive_data_preserves_sugar_basis() -> None:
    items = (
        _item("energy_kj", "100g", Decimal("1000"), "kJ"),
        _item("saturated_fat", "100g", Decimal("1.5"), "g"),
        _item("added_sugars", "100g", Decimal("3.0"), "g"),
        _item("sugars", "100g", Decimal("4.0"), "g"),
        _item("sodium", "100g", Decimal("0.300"), "g"),
        _item("fiber", "100g", None, "g", "unknown", "none"),
    )
    si = build_scoring_input(_prod(items), raw_payload=_raw("en:breads"))
    res = evaluate_score(si)
    assert res.scoreable is False
    assert res.withholding_reason == "withheld_insufficient_positive_data"
    assert res.sugar_basis == "added_sugars"
    assert res.missing_inputs == ("100g:fiber", "100g:proteins")


def test_worked_example_8_absent_added_sugars_vs_exceeds_total_sugars() -> None:
    base = (
        _item("energy_kj", "100ml", Decimal("180"), "kJ"),
        _item("saturated_fat", "100ml", Decimal("0"), "g"),
        _item("sodium", "100ml", Decimal("0.010"), "g"),
        _item("sugars", "100ml", Decimal("3.0"), "g"),
        _item("fiber", "100ml", Decimal("0"), "g"),
        _item("proteins", "100ml", Decimal("0"), "g"),
    )
    res_absent = evaluate_score(build_scoring_input(_prod(base), raw_payload=_raw("en:sodas")))
    assert res_absent.withholding_reason == "missing_or_ineligible_added_sugars"
    assert "100ml:added_sugars" in res_absent.missing_inputs

    exceeds = base + (_item("added_sugars", "100ml", Decimal("5.0"), "g"),)
    res_exceeds = evaluate_score(build_scoring_input(_prod(exceeds), raw_payload=_raw("en:sodas")))
    assert res_exceeds.withholding_reason == "added_sugars_exceeds_total_sugars"
    assert res_exceeds.sugar_basis is None


def test_gate_4a_4b_4c_4d_withholding_precedence() -> None:
    # Gate 4a conflicting & not_applicable
    for st, expected in (
        ("conflicting", "invalid_or_conflicting_required_nutrient"),
        ("not_applicable", "not_applicable_required_nutrient"),
    ):
        si = build_scoring_input(
            _prod((_item("energy_kj", "100g", Decimal("100"), "kJ", st),)),
            raw_payload=_raw(),
        )
        assert evaluate_score(si).withholding_reason == expected

    # Gate 4b pre-unit malformed known sugars never falls through to Step 3
    bad_sugars = (
        _item("energy_kj", "100g", Decimal("100"), "kJ"),
        _item("saturated_fat", "100g", Decimal("1"), "g"),
        _item("added_sugars", "100g", Decimal("1"), "g"),
        _item("sodium", "100g", Decimal("0.1"), "g"),
        _item("sugars", "100g", Decimal("-1"), None, "known", "inferred"),
    )
    assert (
        evaluate_score(
            build_scoring_input(_prod(bad_sugars), raw_payload=_raw())
        ).withholding_reason
        == "conflicting_or_invalid_total_sugars"
    )

    # Gate 4c positive not_applicable & conflicting
    for st, expected in (
        ("conflicting", "invalid_or_conflicting_positive_nutrient"),
        ("not_applicable", "not_applicable_positive_nutrient"),
    ):
        items = (
            _item("energy_kj", "100g", Decimal("100"), "kJ"),
            _item("saturated_fat", "100g", Decimal("1"), "g"),
            _item("added_sugars", "100g", Decimal("1"), "g"),
            _item("sodium", "100g", Decimal("0.1"), "g"),
            _item("fiber", "100g", Decimal("1"), "g", st),
        )
        assert (
            evaluate_score(build_scoring_input(_prod(items), raw_payload=_raw())).withholding_reason
            == expected
        )

    # Gate 4d origin, unit, and derived salt equation mismatch
    wrong_unit = (_item("energy_kj", "100g", Decimal("100"), "kcal"),)
    assert (
        evaluate_score(
            build_scoring_input(_prod(wrong_unit), raw_payload=_raw())
        ).withholding_reason
        == "unsupported_nutrient_unit"
    )

    bad_origin = (_item("energy_kj", "100g", Decimal("100"), "kJ", "known", "none"),)
    assert (
        evaluate_score(
            build_scoring_input(_prod(bad_origin), raw_payload=_raw())
        ).withholding_reason
        == "ineligible_value_origin"
    )

    bad_salt_derived = (
        _item("energy_kj", "100g", Decimal("100"), "kJ"),
        _item("saturated_fat", "100g", Decimal("1"), "g"),
        _item("added_sugars", "100g", Decimal("1"), "g"),
        _item("sodium", "100g", Decimal("0.9999"), "g", "known", "derived", "derived_from_salt"),
        _item("salt", "100g", Decimal("1.0000"), "g", "known", "inferred"),
    )
    assert (
        evaluate_score(
            build_scoring_input(_prod(bad_salt_derived), raw_payload=_raw())
        ).withholding_reason
        == "ineligible_derived_nutrient"
    )

    good_salt_derived = (
        _item("energy_kj", "100g", Decimal("100"), "kJ"),
        _item("saturated_fat", "100g", Decimal("1"), "g"),
        _item("added_sugars", "100g", Decimal("1"), "g"),
        _item("sodium", "100g", Decimal("0.4000"), "g", "known", "derived", "derived_from_salt"),
        _item("salt", "100g", Decimal("1.0000"), "g", "known", "inferred"),
        _item("fiber", "100g", Decimal("5.0"), "g"),
        _item("proteins", "100g", Decimal("9.0"), "g"),
    )
    assert (
        evaluate_score(build_scoring_input(_prod(good_salt_derived), raw_payload=_raw())).scoreable
        is True
    )

    wrong_basis_item = (_item("energy_kj", "100g", Decimal("100"), "kJ"),)
    si_ok = build_scoring_input(_prod(wrong_basis_item), raw_payload=_raw())
    assert evaluate_score(si_ok).withholding_reason == "missing_required_negative_nutrient"


def test_synthetic_36_product_engineering_benchmark_informational() -> None:
    """Informational 36-product synthetic benchmark (software correctness only; not scientific)."""
    start = time.perf_counter()
    results = []
    for i in range(36):
        energy = Decimal(150 + i * 95)
        sat = Decimal("0.5") + Decimal(i % 10)
        sug = Decimal("1.0") + Decimal(i % 12)
        sod = Decimal("0.05") + Decimal(i % 8) * Decimal("0.1")
        items = (
            _item("energy_kj", "100g", energy, "kJ"),
            _item("saturated_fat", "100g", sat, "g"),
            _item("added_sugars", "100g", sug, "g"),
            _item("sodium", "100g", sod, "g"),
            _item("fiber", "100g", Decimal("3.0"), "g"),
            _item("proteins", "100g", Decimal("5.0"), "g"),
        )
        si = build_scoring_input(_prod(items), raw_payload=_raw("en:crackers"))
        _ = serialize_scoring_input(si)
        _ = compute_input_hash(si)
        results.append(evaluate_score(si))
    elapsed = time.perf_counter() - start
    assert len(results) == 36
    assert all(r.scoreable for r in results)
    assert elapsed >= 0.0


class _CustomInt(int):
    pass


class _SampleIntEnum(IntEnum):
    V1004 = 1004


@pytest.mark.parametrize(
    ("bad_schema", "expected_type"),
    [
        (1004.0, float),
        (_CustomInt(1004), _CustomInt),
        (_SampleIntEnum.V1004, _SampleIntEnum),
        (True, bool),
    ],
)
def test_v1_direct_scoring_input_rejects_non_builtin_source_schema_version(
    bad_schema: Any,
    expected_type: type[Any],
) -> None:
    from app.services.scoring import ScoringSerializationError

    items = (
        _item("energy_kj", "100g", Decimal("100"), "kJ"),
        _item("saturated_fat", "100g", Decimal("1"), "g"),
        _item("added_sugars", "100g", Decimal("1"), "g"),
        _item("sodium", "100g", Decimal("0.1"), "g"),
    )
    valid_si = build_scoring_input(_prod(items), raw_payload=_raw())
    bad_si = replace(valid_si, source_schema_version=bad_schema)
    assert isinstance(bad_si, ScoringInput)
    assert type(bad_si.source_schema_version) is expected_type
    if expected_type is float:
        with pytest.raises(ScoringSerializationError):
            evaluate_score(bad_si)
    else:
        res = evaluate_score(bad_si)
        assert res.scoreable is False
        assert res.withholding_reason == "unsupported_source_schema_version"


@pytest.mark.parametrize("bad_sugar_basis", [None, "total_sugars_proxy"])
def test_v1_rejects_non_added_sugars_sugar_basis(bad_sugar_basis: Any) -> None:
    items = (
        _item("energy_kj", "100g", Decimal("100"), "kJ"),
        _item("saturated_fat", "100g", Decimal("1"), "g"),
        _item("added_sugars", "100g", Decimal("1"), "g"),
        _item("sodium", "100g", Decimal("0.1"), "g"),
        _item("fiber", "100g", Decimal("5.0"), "g"),
        _item("proteins", "100g", Decimal("9.0"), "g"),
    )
    valid_si = build_scoring_input(_prod(items), raw_payload=_raw())
    bad_si = replace(valid_si, sugar_basis=bad_sugar_basis)
    res = evaluate_score(bad_si)
    assert res.scoreable is False
    assert res.withholding_reason == "missing_or_ineligible_added_sugars"
    assert res.sugar_basis is None
