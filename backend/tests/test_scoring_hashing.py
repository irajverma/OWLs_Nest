"""Tests for canonical hashing, nested-subclass serialization, and all 23 reference vectors."""

from __future__ import annotations

import hashlib
import json
from collections import UserDict
from collections.abc import Iterator, Mapping
from dataclasses import dataclass, replace
from decimal import Decimal
from enum import Enum, IntEnum, StrEnum
from types import MappingProxyType
from typing import Any

import pytest

from app.services.normalization_types import (
    NormalizedNutritionItem,
    NormalizedProduct,
)
from app.services.scoring import (
    ScoringSerializationError,
    build_scoring_input,
    compute_input_hash,
    evaluate_score,
    serialize_scoring_input,
)
from app.services.scoring.hashing import (
    _canonicalize_for_hash,
    _encode_nutrient_slot_value,
    _encode_raw_nutriments_state,
    _encode_raw_product_field,
    _encode_snapshot_str_field,
    _sanitize_non_json_schema_value,
    _slot_group_key,
)
from app.services.scoring.taxonomy import TAG_SOURCE_RULE_HASH, TAXONOMY_HASH


class CustomStr(str):
    pass


class CustomInt(int):
    pass


class CustomFloat(float):
    pass


class CustomList(list):  # type: ignore[type-arg]
    pass


class CustomTuple(tuple):  # type: ignore[type-arg]
    pass


class CustomDict(dict):  # type: ignore[type-arg]
    pass


class CustomMapping(Mapping[str, Any]):
    def __init__(self, backing: dict[str, Any]) -> None:
        self._backing = backing

    def __getitem__(self, key: str) -> Any:
        return self._backing[key]

    def __iter__(self) -> Iterator[str]:
        return iter(self._backing)

    def __len__(self) -> int:
        return len(self._backing)


class SampleStrEnum(StrEnum):
    FOOD = "food"
    V = "v"


class SampleIntEnum(IntEnum):
    V1004 = 1004


class SamplePlainEnum(Enum):
    DEC = Decimal("2.50")


class DummyObj:
    pass


@dataclass(frozen=True)
class ReferenceVectorFixture:
    case_id: str
    normalized_product: NormalizedProduct
    raw_payload: dict[str, Any]
    expected_hash: str
    expected_scoreable: bool
    expected_withholding_reason: str | None
    expected_score: Decimal | None
    expected_score_min: Decimal | None
    expected_score_max: Decimal | None
    expected_grade: str | None
    expected_grade_min: str | None
    expected_grade_max: str | None
    expected_missing_inputs: tuple[str, ...]


def _make_product(
    nutrition_facts: tuple[NormalizedNutritionItem, ...] = (),
    *,
    source_schema_version: int | None = 1004,
    source_api_version: str = "v3.6",
) -> NormalizedProduct:
    return NormalizedProduct(
        gtin14="03017620422003",
        barcode="3017620422003",
        barcode_format="EAN_13",
        source_product_id="3017620422003",
        source_api_version=source_api_version,
        source_schema_version=source_schema_version,
        nutrition_facts=nutrition_facts,
    )


def _item(
    key: Any,
    basis: Any = "100g",
    val: Any = None,
    unit: Any = "g",
    data_state: Any = "known",
    value_origin: Any = "inferred",
    notes: Any = None,
) -> NormalizedNutritionItem:
    return NormalizedNutritionItem(
        nutrient_key=key,
        basis=basis,
        value_numeric=val,
        unit=unit,
        data_state=data_state,
        value_origin=value_origin,
        notes=notes,
    )


def _base_solid_items(
    energy_item: NormalizedNutritionItem | None = None,
) -> tuple[NormalizedNutritionItem, ...]:
    e_item = energy_item or _item("energy_kj", "100g", Decimal("1750.0000"), "kJ")
    return (
        e_item,
        _item("saturated_fat", "100g", Decimal("1.5000"), "g"),
        _item("added_sugars", "100g", Decimal("2.0000"), "g"),
        _item("sodium", "100g", Decimal("0.4000"), "g"),
        _item("fiber", "100g", Decimal("6.0000"), "g"),
        _item("proteins", "100g", Decimal("9.0000"), "g"),
        _item("sugars", "100g", Decimal("3.0000"), "g"),
    )


def _base_raw_product(**overrides: Any) -> dict[str, Any]:
    product: dict[str, Any] = {
        "product_type": "food",
        "schema_version": 1004,
        "categories_tags": ["en:crackers"],
        "tags_sources": {"categories": {"user": {"tags": ["en:crackers"]}}},
        "nutriments": {},
    }
    product.update(overrides)
    return {"product": product}


REFERENCE_VECTORS: tuple[ReferenceVectorFixture, ...] = (
    ReferenceVectorFixture(
        case_id="Case 1",
        normalized_product=_make_product(_base_solid_items()),
        raw_payload=_base_raw_product(),
        expected_hash="bb7bee45d7a6ae28efed5ec43a8ddffac559e72b7431874bfe8699896f90d631",
        expected_scoreable=True,
        expected_withholding_reason=None,
        expected_score=Decimal("80.00"),
        expected_score_min=None,
        expected_score_max=None,
        expected_grade="A",
        expected_grade_min=None,
        expected_grade_max=None,
        expected_missing_inputs=(),
    ),
    ReferenceVectorFixture(
        case_id="Case 2",
        normalized_product=_make_product(
            _base_solid_items(
                _item(
                    "energy_kj",
                    "100g",
                    Decimal("1673.6000"),
                    "kJ",
                    "known",
                    "derived",
                    "derived_from_energy_kcal",
                )
            )
            + (_item("energy_kcal", "100g", Decimal("400.0000"), "kcal", "known", "inferred"),)
        ),
        raw_payload=_base_raw_product(),
        expected_hash="ebd0d0b7ff83cee602c46b993522db148cc64952baa7294c4ec7ba9a20559595",
        expected_scoreable=True,
        expected_withholding_reason=None,
        expected_score=Decimal("82.00"),
        expected_score_min=None,
        expected_score_max=None,
        expected_grade="A",
        expected_grade_min=None,
        expected_grade_max=None,
        expected_missing_inputs=(),
    ),
    ReferenceVectorFixture(
        case_id="Case 3A",
        normalized_product=_make_product(
            _base_solid_items(
                _item(
                    "energy_kj",
                    "100g",
                    Decimal("1673.6000"),
                    "kJ",
                    "known",
                    "derived",
                    "derived_from_energy_kcal",
                )
            )
        ),
        raw_payload=_base_raw_product(),
        expected_hash="d59866796e34c143e427609ca8eaf269964a5fdacd74f34d7d2e119294be81d7",
        expected_scoreable=False,
        expected_withholding_reason="ineligible_derived_nutrient",
        expected_score=None,
        expected_score_min=None,
        expected_score_max=None,
        expected_grade=None,
        expected_grade_min=None,
        expected_grade_max=None,
        expected_missing_inputs=(),
    ),
    ReferenceVectorFixture(
        case_id="Case 3B",
        normalized_product=_make_product(
            _base_solid_items(
                _item(
                    "energy_kj",
                    "100g",
                    Decimal("1673.6000"),
                    "kJ",
                    "known",
                    "derived",
                    "manual_formula",
                )
            )
        ),
        raw_payload=_base_raw_product(),
        expected_hash="1199320a4879d80c7b36340c3033e487b97d5b4411e8bfe718de31625d71cc3a",
        expected_scoreable=False,
        expected_withholding_reason="ineligible_derived_nutrient",
        expected_score=None,
        expected_score_min=None,
        expected_score_max=None,
        expected_grade=None,
        expected_grade_min=None,
        expected_grade_max=None,
        expected_missing_inputs=(),
    ),
    ReferenceVectorFixture(
        case_id="Case 4",
        normalized_product=_make_product(
            _base_solid_items(
                _item(
                    "energy_kj",
                    "100g",
                    Decimal("1673.6000"),
                    "kJ",
                    "known",
                    "derived",
                    "derived_from_energy_kcal",
                )
            )
            + (
                _item(
                    "energy_kcal",
                    "100g",
                    Decimal("400.0000"),
                    "kcal",
                    "conflicting",
                    "inferred",
                    "energy_kcal_kj_mismatch",
                ),
            )
        ),
        raw_payload=_base_raw_product(),
        expected_hash="3f289b19ca10c3e8d1c80c2414c64e5018e9fa6ebc66c2f89d7d0ee811b7f15b",
        expected_scoreable=False,
        expected_withholding_reason="ineligible_derived_nutrient",
        expected_score=None,
        expected_score_min=None,
        expected_score_max=None,
        expected_grade=None,
        expected_grade_min=None,
        expected_grade_max=None,
        expected_missing_inputs=(),
    ),
    ReferenceVectorFixture(
        case_id="Case 5A",
        normalized_product=_make_product((), source_schema_version=1004),
        raw_payload=_base_raw_product(schema_version="1004"),
        expected_hash="a2de2c871f197420f28a796f3c6f7c5f2e01f5528955030ebf46e1cb41baaace",
        expected_scoreable=False,
        expected_withholding_reason="unsupported_source_schema_version",
        expected_score=None,
        expected_score_min=None,
        expected_score_max=None,
        expected_grade=None,
        expected_grade_min=None,
        expected_grade_max=None,
        expected_missing_inputs=(),
    ),
    ReferenceVectorFixture(
        case_id="Case 5B",
        normalized_product=_make_product((), source_schema_version=None),
        raw_payload=_base_raw_product(schema_version=None),
        expected_hash="05e273b6fbe3316285fe02e7b31077fed083f47f05417d85c4edd83bd0f86d7d",
        expected_scoreable=False,
        expected_withholding_reason="unsupported_source_schema_version",
        expected_score=None,
        expected_score_min=None,
        expected_score_max=None,
        expected_grade=None,
        expected_grade_min=None,
        expected_grade_max=None,
        expected_missing_inputs=(),
    ),
    ReferenceVectorFixture(
        case_id="Case 5C",
        normalized_product=_make_product((), source_schema_version=None),
        raw_payload={"product": {"product_type": "food", "categories_tags": ["en:crackers"]}},
        expected_hash="93ed53a337a2a1d51848bab004b2605e123c6622d631888704fe8c90a01d4be5",
        expected_scoreable=False,
        expected_withholding_reason="unsupported_source_schema_version",
        expected_score=None,
        expected_score_min=None,
        expected_score_max=None,
        expected_grade=None,
        expected_grade_min=None,
        expected_grade_max=None,
        expected_missing_inputs=(),
    ),
    ReferenceVectorFixture(
        case_id="Case 5D",
        normalized_product=_make_product((), source_schema_version=1004),
        raw_payload=_base_raw_product(schema_version=1004.0),
        expected_hash="d0a5fd1125a22648447ca174d5dbe1f25af802e1d84ca6ec2ee13cddbcd541b1",
        expected_scoreable=False,
        expected_withholding_reason="unsupported_source_schema_version",
        expected_score=None,
        expected_score_min=None,
        expected_score_max=None,
        expected_grade=None,
        expected_grade_min=None,
        expected_grade_max=None,
        expected_missing_inputs=(),
    ),
    ReferenceVectorFixture(
        case_id="Case 6A",
        normalized_product=_make_product(()),
        raw_payload=_base_raw_product(categories_tags=["en:breads", ""]),
        expected_hash="7186048668145ef48e086d835590ce941e1ca6d41ef13d3fd605fbe814f54672",
        expected_scoreable=False,
        expected_withholding_reason="malformed_categories_tags",
        expected_score=None,
        expected_score_min=None,
        expected_score_max=None,
        expected_grade=None,
        expected_grade_min=None,
        expected_grade_max=None,
        expected_missing_inputs=(),
    ),
    ReferenceVectorFixture(
        case_id="Case 6B",
        normalized_product=_make_product(()),
        raw_payload=_base_raw_product(categories_tags=[]),
        expected_hash="06efc4809570988b38880287e1caf8faebe5e3db8da24e6d4fc11263f5a9c527",
        expected_scoreable=False,
        expected_withholding_reason="missing_categories_tags",
        expected_score=None,
        expected_score_min=None,
        expected_score_max=None,
        expected_grade=None,
        expected_grade_min=None,
        expected_grade_max=None,
        expected_missing_inputs=(),
    ),
    ReferenceVectorFixture(
        case_id="Case 6C",
        normalized_product=_make_product(()),
        raw_payload={
            "product": {
                "product_type": "food",
                "schema_version": 1004,
                "categories_tags": ["en:crackers"],
            }
        },
        expected_hash="1f353cfef28a5d1df244cbe257e3421f9bc0148ab64db2bbd1d3f8bca381d451",
        expected_scoreable=False,
        expected_withholding_reason="missing_or_invalid_nutriments",
        expected_score=None,
        expected_score_min=None,
        expected_score_max=None,
        expected_grade=None,
        expected_grade_min=None,
        expected_grade_max=None,
        expected_missing_inputs=(),
    ),
    ReferenceVectorFixture(
        case_id="Case 6D",
        normalized_product=_make_product(()),
        raw_payload=_base_raw_product(
            categories_tags=["en:pastas"],
            tags_sources={
                "categories": {
                    "user": {"tags": ["en:pastas"]},
                    "manufacturer": {"tags": ["en:pastas"]},
                }
            },
        ),
        expected_hash="e2d198e59b69d7c5252e547c8d9c287ee09548453d91bc6f3048613b5fda87f6",
        expected_scoreable=False,
        expected_withholding_reason="ambiguous_category",
        expected_score=None,
        expected_score_min=None,
        expected_score_max=None,
        expected_grade=None,
        expected_grade_min=None,
        expected_grade_max=None,
        expected_missing_inputs=(),
    ),
    ReferenceVectorFixture(
        case_id="Case 6E",
        normalized_product=_make_product(()),
        raw_payload=_base_raw_product(
            tags_sources={"categories": {"user": {"tags": []}}},
        ),
        expected_hash="8033905830c8c3829dde35b3a3d0f2cb32430ce948f566c0c8f4d92f54b153d2",
        expected_scoreable=False,
        expected_withholding_reason="ambiguous_category",
        expected_score=None,
        expected_score_min=None,
        expected_score_max=None,
        expected_grade=None,
        expected_grade_min=None,
        expected_grade_max=None,
        expected_missing_inputs=(),
    ),
    ReferenceVectorFixture(
        case_id="Case 6F",
        normalized_product=_make_product(()),
        raw_payload=_base_raw_product(nutriments=None),
        expected_hash="5d975777f12f784d1b4efa75835353713c1f48ea6700fbb6bc98be051c0fe905",
        expected_scoreable=False,
        expected_withholding_reason="missing_or_invalid_nutriments",
        expected_score=None,
        expected_score_min=None,
        expected_score_max=None,
        expected_grade=None,
        expected_grade_min=None,
        expected_grade_max=None,
        expected_missing_inputs=(),
    ),
    ReferenceVectorFixture(
        case_id="Case 6G",
        normalized_product=_make_product(()),
        raw_payload=_base_raw_product(nutriments=[]),
        expected_hash="2c25030360515fd11ff0d5d2aa46b113c206089dcb0799d1415258a4152969cf",
        expected_scoreable=False,
        expected_withholding_reason="missing_or_invalid_nutriments",
        expected_score=None,
        expected_score_min=None,
        expected_score_max=None,
        expected_grade=None,
        expected_grade_min=None,
        expected_grade_max=None,
        expected_missing_inputs=(),
    ),
    ReferenceVectorFixture(
        case_id="Case 6H",
        normalized_product=_make_product(
            (
                _item("energy_kj", "100g", Decimal("100"), "kJ", "known", "declared"),
                _item("energy_kj", "100g", Decimal("200"), "kJ", "known", "inferred"),
            )
        ),
        raw_payload=_base_raw_product(),
        expected_hash="6b19aa11f7b8695a5f27b0380b58a7901a4edd5f7500d0c797984c3246714665",
        expected_scoreable=False,
        expected_withholding_reason="missing_or_invalid_nutriments",
        expected_score=None,
        expected_score_min=None,
        expected_score_max=None,
        expected_grade=None,
        expected_grade_min=None,
        expected_grade_max=None,
        expected_missing_inputs=(),
    ),
    ReferenceVectorFixture(
        case_id="Case 6H_alt",
        normalized_product=_make_product(
            (
                _item(
                    "energy_kj",
                    "100g",
                    Decimal("500"),
                    "kJ",
                    "conflicting",
                    "declared",
                    "energy_kcal_kj_mismatch",
                ),
                _item("energy_kj", "100g", Decimal("900"), "kJ", "known", "inferred"),
            )
        ),
        raw_payload=_base_raw_product(),
        expected_hash="1a75a34d2643526b34cf99db31271ecc92a14ccb41d83ec0f07cee21e0c0f300",
        expected_scoreable=False,
        expected_withholding_reason="missing_or_invalid_nutriments",
        expected_score=None,
        expected_score_min=None,
        expected_score_max=None,
        expected_grade=None,
        expected_grade_min=None,
        expected_grade_max=None,
        expected_missing_inputs=(),
    ),
    ReferenceVectorFixture(
        case_id="Case 6I",
        normalized_product=_make_product(
            (
                _item("energy_kj", "100g", Decimal("100"), "kJ", "known", "declared"),
                _item("energy_kj", "100g", Decimal("100"), "kJ", "known", "declared"),
            )
        ),
        raw_payload=_base_raw_product(),
        expected_hash="6b721f02a3fb7b931fbd7ae7047e808c62ea6f3ebd85d3f1a569da35def2fe65",
        expected_scoreable=False,
        expected_withholding_reason="missing_or_invalid_nutriments",
        expected_score=None,
        expected_score_min=None,
        expected_score_max=None,
        expected_grade=None,
        expected_grade_min=None,
        expected_grade_max=None,
        expected_missing_inputs=(),
    ),
    ReferenceVectorFixture(
        case_id="Case 6I_mult3",
        normalized_product=_make_product(
            (
                _item("energy_kj", "100g", Decimal("100"), "kJ", "known", "declared"),
                _item("energy_kj", "100g", Decimal("100"), "kJ", "known", "declared"),
                _item("energy_kj", "100g", Decimal("100"), "kJ", "known", "declared"),
            )
        ),
        raw_payload=_base_raw_product(),
        expected_hash="233aed8533aece2c0aed564a4684c67b30e51bbdf7fa9976bc2638cc45d698ab",
        expected_scoreable=False,
        expected_withholding_reason="missing_or_invalid_nutriments",
        expected_score=None,
        expected_score_min=None,
        expected_score_max=None,
        expected_grade=None,
        expected_grade_min=None,
        expected_grade_max=None,
        expected_missing_inputs=(),
    ),
    ReferenceVectorFixture(
        case_id="Case 6J",
        normalized_product=_make_product(
            (
                _item("energy_kj", "100g", Decimal("100"), "kJ", "known", "declared"),
                _item("energy_kj", "100g", Decimal("200"), "kJ", "known", "inferred"),
                _item(
                    "sodium",
                    "100ml",
                    Decimal("0.5"),
                    "g",
                    "conflicting",
                    "inferred",
                    "salt_sodium_mismatch",
                ),
                _item("sodium", "100ml", Decimal("0.6"), "g", "known", "declared"),
            )
        ),
        raw_payload=_base_raw_product(),
        expected_hash="290b80b32bdebc4d90c4255a96705e636877020b408ffb5a631bf3cc710b3d00",
        expected_scoreable=False,
        expected_withholding_reason="missing_or_invalid_nutriments",
        expected_score=None,
        expected_score_min=None,
        expected_score_max=None,
        expected_grade=None,
        expected_grade_min=None,
        expected_grade_max=None,
        expected_missing_inputs=(),
    ),
    ReferenceVectorFixture(
        case_id="Case 7A",
        normalized_product=_make_product((), source_schema_version=1004),
        raw_payload=_base_raw_product(product_type="beauty", schema_version="1004"),
        expected_hash="c849d89d7d1e47a020badb887d0e29822cd2de90a80abd98e1732db7b6b2104b",
        expected_scoreable=False,
        expected_withholding_reason="unsupported_product_type",
        expected_score=None,
        expected_score_min=None,
        expected_score_max=None,
        expected_grade=None,
        expected_grade_min=None,
        expected_grade_max=None,
        expected_missing_inputs=(),
    ),
    ReferenceVectorFixture(
        case_id="Case 7B",
        normalized_product=_make_product((), source_schema_version=1004),
        raw_payload=_base_raw_product(product_type="beauty", schema_version=1004),
        expected_hash="3090e188511a6ce28f8e75009e32caee4048b370fce6aa8c70feb963d10eb7a5",
        expected_scoreable=False,
        expected_withholding_reason="unsupported_product_type",
        expected_score=None,
        expected_score_min=None,
        expected_score_max=None,
        expected_grade=None,
        expected_grade_min=None,
        expected_grade_max=None,
        expected_missing_inputs=(),
    ),
)


@pytest.mark.parametrize("fixture", REFERENCE_VECTORS, ids=[v.case_id for v in REFERENCE_VECTORS])
def test_all_23_reference_vectors_end_to_end(fixture: ReferenceVectorFixture) -> None:
    scoring_input = build_scoring_input(
        fixture.normalized_product,
        raw_payload=fixture.raw_payload,
    )
    serialized = serialize_scoring_input(scoring_input)
    computed_hash = compute_input_hash(scoring_input)
    result = evaluate_score(scoring_input)

    assert computed_hash == hashlib.sha256(serialized.encode("utf-8")).hexdigest()
    assert computed_hash == fixture.expected_hash
    assert result.input_hash == fixture.expected_hash
    assert result.scoreable is fixture.expected_scoreable
    assert result.withholding_reason == fixture.expected_withholding_reason
    assert result.score == fixture.expected_score
    assert result.score_min == fixture.expected_score_min
    assert result.score_max == fixture.expected_score_max
    assert result.grade == fixture.expected_grade
    assert result.grade_min == fixture.expected_grade_min
    assert result.grade_max == fixture.expected_grade_max
    assert result.missing_inputs == fixture.expected_missing_inputs


def test_all_23_reference_hashes_are_pairwise_distinct_and_rule_hashes_pinned() -> None:
    hashes = {v.expected_hash for v in REFERENCE_VECTORS}
    assert len(REFERENCE_VECTORS) == 23
    assert len(hashes) == 23
    assert TAXONOMY_HASH == "7c2bc4e5a2324f03bfc3f316bc9a019db3b949d336d008d8ddce4132cdb2dd81"
    assert (
        TAG_SOURCE_RULE_HASH == "256b38ae05b644aaf063c8b8b4abcc0e2f19360755354587ddbfae5f6774ced4"
    )


def test_canonicalize_decimal_and_primitives() -> None:
    assert _canonicalize_for_hash(None) is None
    assert _canonicalize_for_hash(True) is True
    assert _canonicalize_for_hash(False) is False
    assert _canonicalize_for_hash(1) == 1
    assert _canonicalize_for_hash("abc") == "abc"
    assert _canonicalize_for_hash(SamplePlainEnum.DEC) == "2.5"
    assert _canonicalize_for_hash(SampleStrEnum.FOOD) == "food"
    assert _canonicalize_for_hash(SampleIntEnum.V1004) == 1004
    assert _canonicalize_for_hash(Decimal("2.50000")) == "2.5"
    assert _canonicalize_for_hash(Decimal("2.50001")) == "2.50001"
    assert _canonicalize_for_hash(Decimal("100.00")) == "100"
    assert _canonicalize_for_hash(Decimal("0.0001")) == "0.0001"
    assert _canonicalize_for_hash(Decimal("1E+3")) == "1000"
    assert _canonicalize_for_hash(Decimal("1E-5")) == "0.00001"
    for zero in (Decimal("-0"), Decimal("-0.0000"), Decimal("0.0000"), Decimal("0")):
        assert _canonicalize_for_hash(zero) == "0"
    assert _canonicalize_for_hash(Decimal("sNaN")) == "__nonfinite__:sNaN"
    assert _canonicalize_for_hash(Decimal("NaN")) == "__nonfinite__:NaN"
    assert _canonicalize_for_hash(Decimal("Infinity")) == "__nonfinite__:Infinity"
    assert _canonicalize_for_hash(Decimal("-Infinity")) == "__nonfinite__:-Infinity"


def test_canonicalize_containers_sets_and_rejections() -> None:
    assert _canonicalize_for_hash((1, Decimal("2.50"))) == [1, "2.5"]
    s1 = {Decimal("2.50"), "a", True, 2, None}
    s2 = {None, 2, True, "a", Decimal("2.5")}
    assert _canonicalize_for_hash(s1) == _canonicalize_for_hash(s2)
    assert _canonicalize_for_hash(frozenset([2, 1])) == [1, 2]

    for bad_key in (1, True, None, Decimal("1"), SampleStrEnum.V, CustomStr("a")):
        with pytest.raises(ScoringSerializationError):
            _canonicalize_for_hash({bad_key: "x"})

    for bad_val in (1.5, -0.0, float("nan"), float("inf"), b"bytes", DummyObj()):
        with pytest.raises(ScoringSerializationError):
            _canonicalize_for_hash(bad_val)

    with pytest.raises(ScoringSerializationError):
        _canonicalize_for_hash({1.5})


def test_nested_subclass_serialization_clarifications_and_depth_limit() -> None:
    # Nested float vs float-subclass
    plain_f = _sanitize_non_json_schema_value([1.5])
    sub_f = _sanitize_non_json_schema_value([CustomFloat(1.5)])
    assert plain_f == [{"__float__": "1.5"}]
    assert "__float_subclass__" in sub_f[0]
    assert sub_f[0]["value"] == "1.5"
    assert plain_f != sub_f

    # Nested list vs CustomList
    plain_l = _sanitize_non_json_schema_value([["x"]])
    sub_l = _sanitize_non_json_schema_value([CustomList(["x"])])
    assert plain_l == [["x"]]
    assert "__list_subclass__" in sub_l[0]
    assert plain_l != sub_l

    # Nested dict vs CustomDict vs MappingProxyType
    plain_d = _sanitize_non_json_schema_value([{"k": 1}])
    sub_d = _sanitize_non_json_schema_value([CustomDict({"k": 1})])
    proxy_d = _sanitize_non_json_schema_value([MappingProxyType({"k": 1})])
    assert "__mapping_entries__" in plain_d[0] and "__mapping_subclass__" not in plain_d[0]
    assert "__mapping_subclass__" in sub_d[0]
    assert "__mapping_subclass__" in proxy_d[0]
    assert plain_d != sub_d

    # Other sanitized types and depth > 4
    sanitized = _sanitize_non_json_schema_value(
        (
            None,
            True,
            SampleIntEnum.V1004,
            CustomInt(7),
            CustomStr("hi"),
            Decimal("3.10"),
            {1, 2},
            frozenset([3]),
            float("nan"),
            float("inf"),
            float("-inf"),
            b"raw",
        )
    )
    json.dumps(sanitized, allow_nan=False)

    deep = [[[[[["too_deep"]]]]]]
    res_deep = _sanitize_non_json_schema_value(deep)
    assert res_deep[0][0][0][0][0].startswith("__max_depth_exceeded__:")


def test_raw_field_encoders_and_nutrient_slot_value_encoders() -> None:
    assert _encode_raw_product_field("bad", "product_type")["type"] == "missing_or_invalid_envelope"
    assert _encode_raw_product_field({}, "product_type")["type"] == "missing_or_invalid_product"
    assert _encode_raw_product_field({"product": {}}, "product_type") == {
        "present": False,
        "type": None,
        "value": None,
    }
    assert (
        _encode_raw_product_field({"product": {"schema_version": True}}, "schema_version")["type"]
        == "bool"
    )
    assert _encode_raw_product_field(
        {"product": {"schema_version": SampleIntEnum.V1004}}, "schema_version"
    )["value"]["__enum__"].endswith("SampleIntEnum")
    assert (
        "__int_subclass__"
        in _encode_raw_product_field(
            {"product": {"schema_version": CustomInt(1004)}}, "schema_version"
        )["value"]
    )
    assert (
        "__str_subclass__"
        in _encode_raw_product_field(
            {"product": {"product_type": CustomStr("food")}}, "product_type"
        )["value"]
    )
    assert _encode_raw_product_field(
        {"product": {"schema_version": CustomFloat(1.5)}}, "schema_version"
    )["type"].endswith("CustomFloat")
    assert (
        _encode_raw_product_field({"product": {"schema_version": float("nan")}}, "schema_version")[
            "value"
        ]
        == "__nonfinite__:NaN"
    )
    assert (
        _encode_raw_product_field({"product": {"schema_version": float("-inf")}}, "schema_version")[
            "value"
        ]
        == "__nonfinite__:-Infinity"
    )
    assert (
        _encode_raw_product_field({"product": {"schema_version": [1]}}, "schema_version")["type"]
        == "list"
    )
    assert (
        _encode_raw_product_field({"product": {"schema_version": {"a": 1}}}, "schema_version")[
            "type"
        ]
        == "dict"
    )
    assert (
        _encode_raw_product_field({"product": {"schema_version": (1,)}}, "schema_version")["type"]
        == "builtins.tuple"
    )

    assert _encode_nutrient_slot_value(None) is None
    assert _encode_nutrient_slot_value(True) == "__invalid_scalar__:bool:true"
    assert _encode_nutrient_slot_value(False) == "__invalid_scalar__:bool:false"
    assert _encode_nutrient_slot_value(SampleIntEnum.V1004).startswith("__invalid_scalar__:enum:")
    assert _encode_nutrient_slot_value(Decimal("-1.50")) == "-1.5"
    assert _encode_nutrient_slot_value(-1) == "__invalid_scalar__:int:-1"
    assert _encode_nutrient_slot_value(CustomInt(2)).startswith("__invalid_scalar__:int_subclass:")
    assert _encode_nutrient_slot_value(1.5) == "__invalid_scalar__:float:1.5"
    assert _encode_nutrient_slot_value(CustomFloat(1.5)).startswith(
        "__invalid_scalar__:float_subclass:"
    )
    assert _encode_nutrient_slot_value("1.5") == '__invalid_scalar__:str:"1.5"'
    assert _encode_nutrient_slot_value(CustomStr("1.5")).startswith(
        "__invalid_scalar__:str_subclass:"
    )
    assert _encode_nutrient_slot_value(b"x") == "__invalid_type__:builtins.bytes"

    assert _encode_snapshot_str_field(None) is None
    assert _encode_snapshot_str_field("100g") == "100g"
    assert _encode_snapshot_str_field(CustomStr("100g")).startswith(
        "__invalid_scalar__:str_subclass:"
    )

    assert _encode_raw_nutriments_state("bad") == "not_evaluated"
    assert _encode_raw_nutriments_state({}) == "not_evaluated"
    assert _encode_raw_nutriments_state({"product": {"nutriments": {}}}) == "present_mapping"

    assert _slot_group_key(None, row_index=0) == ("none", None)
    assert _slot_group_key("energy_kj", row_index=1) == ("str", "energy_kj")
    assert _slot_group_key(CustomStr("energy_kj"), row_index=2) == ("unsupported", 2)


def test_scoring_input_deep_immutability_and_hash_preservation() -> None:
    base_kwargs: dict[str, Any] = {
        "engine_version": "v1.0.0",
        "derivation_rule_version": "m1c-v1",
        "category_routing_rule_version": "v1",
        "taxonomy_hash": "a" * 64,
        "tag_source_classification_rule_version": "v1",
        "tag_source_rule_hash": "b" * 64,
        "basis": "100g",
        "categories_tags_state": "valid",
        "category_provenance": "attributed_accepted",
        "duplicate_nutrition_rows": (),
        "normalized_categories_tags": ("en:breads",),
        "profile": "general_solid_foods_100g",
        "raw_nutriments_state": "present_mapping",
        "raw_product_type": {"present": True, "type": "list", "items": [{"k": [1, 2]}]},
        "raw_schema_version": {"present": True, "type": "int", "value": 1004},
        "source_api_version": "v3.6",
        "source_schema_version": 1004,
        "sugar_basis": "added_sugars",
        "tags_sources_canonical": {"user": ("en:breads",)},
        "tags_sources_state": "present",
        "nutrients": (),
    }
    si_from_mutable = build_scoring_input(
        NormalizedProduct(
            gtin14="03017620422003",
            barcode="3017620422003",
            barcode_format="EAN_13",
            source_product_id="3017620422003",
            source_api_version="v3.6",
            source_schema_version=1004,
            product_type="food",
            nutrition_facts=(),
        ),
        raw_payload={
            "product": {
                "product_type": "food",
                "schema_version": 1004,
                "categories_tags": ["en:breads"],
                "tags_sources": {"categories": {"user": {"tags": ["en:breads"]}}},
            }
        },
    )
    assert isinstance(si_from_mutable.raw_product_type, MappingProxyType)
    assert isinstance(si_from_mutable.raw_schema_version, MappingProxyType)
    assert isinstance(si_from_mutable.tags_sources_canonical, MappingProxyType)

    from app.services.scoring.types import ScoringInput

    si_direct = ScoringInput(**base_kwargs)
    assert isinstance(si_direct.raw_product_type, MappingProxyType)
    assert isinstance(si_direct.raw_product_type["items"], tuple)
    assert isinstance(si_direct.raw_product_type["items"][0], MappingProxyType)
    assert isinstance(si_direct.raw_product_type["items"][0]["k"], tuple)
    with pytest.raises(TypeError):
        si_direct.raw_product_type["items"][0]["k"] = ()  # type: ignore[index]

    # Mutating caller base_kwargs after ScoringInput construction cannot affect hash
    h_before = compute_input_hash(si_direct)
    base_kwargs["raw_product_type"]["items"][0]["k"].append(3)
    assert compute_input_hash(si_direct) == h_before

    # dataclasses.replace preserves deep immutability and hash stability
    si_replaced = replace(si_direct, source_api_version="v3")
    assert isinstance(si_replaced.raw_product_type, MappingProxyType)
    assert compute_input_hash(si_replaced) != h_before
    h_replaced = compute_input_hash(si_replaced)
    with pytest.raises(TypeError):
        si_replaced.raw_product_type["items"][0]["k"] = ()  # type: ignore[index]
    assert compute_input_hash(si_replaced) == h_replaced


def test_frozen_mapping_fields_reject_unsupported_and_detach_custom_mappings() -> None:
    from app.services.scoring.types import ScoringInput

    valid_kwargs: dict[str, Any] = {
        "engine_version": "v1.0.0",
        "derivation_rule_version": "m1c-v1",
        "category_routing_rule_version": "v1",
        "taxonomy_hash": "a" * 64,
        "tag_source_classification_rule_version": "v1",
        "tag_source_rule_hash": "b" * 64,
        "basis": "100g",
        "categories_tags_state": "valid",
        "category_provenance": "attributed_accepted",
        "duplicate_nutrition_rows": (),
        "normalized_categories_tags": ("en:breads",),
        "profile": "general_solid_foods_100g",
        "raw_nutriments_state": "present_mapping",
        "raw_product_type": {"present": True, "type": "str", "value": "food"},
        "raw_schema_version": {"present": True, "type": "int", "value": 1004},
        "source_api_version": "v3.6",
        "source_schema_version": 1004,
        "sugar_basis": "added_sugars",
        "tags_sources_canonical": {"en:breads": ("accepted_user",)},
        "tags_sources_state": "present",
        "nutrients": (),
    }
    base_si = ScoringInput(**valid_kwargs)

    # Reject non-Mapping top-level fields on direct construction and dataclasses.replace
    for field_name, bad_top in (
        ("raw_product_type", "not_a_mapping"),
        ("raw_schema_version", [1, 2]),
        ("tags_sources_canonical", None),
    ):
        bad_kw = dict(valid_kwargs)
        bad_kw[field_name] = bad_top
        with pytest.raises(ScoringSerializationError):
            ScoringInput(**bad_kw)
        with pytest.raises(ScoringSerializationError):
            replace(base_si, **{field_name: bad_top})

    # Reject non-built-in str mapping keys (top-level and nested inside custom Mapping)
    bad_key_maps: list[Any] = [
        {CustomStr("k"): "v"},
        {SampleStrEnum.V: "v"},
        {1: "v"},
        CustomMapping({"outer": CustomMapping({CustomStr("nested_bad"): "v"})}),
        {"outer": UserDict({SampleStrEnum.V: "v"})},
    ]
    for field_name in ("raw_product_type", "raw_schema_version", "tags_sources_canonical"):
        for bad_map in bad_key_maps:
            with pytest.raises(ScoringSerializationError):
                ScoringInput(**{**valid_kwargs, field_name: bad_map})
            with pytest.raises(ScoringSerializationError):
                replace(base_si, **{field_name: bad_map})

    # Reject nested mutable sets, frozensets, list/tuple subclasses, and unsupported objects
    unsupported_nested: list[Any] = [
        {"nested_set": {"a"}},
        {"nested_frozenset": frozenset({"a"})},
        {"nested_custom_list": CustomList([1, 2])},
        {"nested_custom_tuple": CustomTuple((1, 2))},
        {"nested_list_with_set": [{"x"}]},
        {"nested_bytearray": bytearray(b"x")},
        {"nested_dummy": DummyObj()},
        {"nested_custom_str": CustomStr("food")},
        {"nested_custom_int": CustomInt(1004)},
        {"nested_float": 1.5},
        {"nested_decimal": Decimal("1.5")},
        {"nested_enum": SamplePlainEnum.DEC},
    ]
    for field_name in ("raw_product_type", "raw_schema_version", "tags_sources_canonical"):
        for bad_payload in unsupported_nested:
            with pytest.raises(ScoringSerializationError):
                ScoringInput(**{**valid_kwargs, field_name: bad_payload})
            with pytest.raises(ScoringSerializationError):
                replace(base_si, **{field_name: bad_payload})

    # Accept UserDict and custom Mapping implementations, detach backing containers & preserve hash
    backing_inner: dict[str, Any] = {"tags": ["en:breads"]}
    custom_map = CustomMapping(backing_inner)
    user_dict = UserDict({"present": True, "nested": custom_map})
    si_custom = ScoringInput(**{**valid_kwargs, "raw_schema_version": user_dict})
    assert isinstance(si_custom.raw_schema_version, MappingProxyType)
    assert isinstance(si_custom.raw_schema_version["nested"], MappingProxyType)
    assert isinstance(si_custom.raw_schema_version["nested"]["tags"], tuple)
    h_custom = compute_input_hash(si_custom)

    # Attempted mutation on frozen proxy fails; mutating caller backing containers does not leak
    with pytest.raises(TypeError):
        si_custom.raw_schema_version["nested"]["tags"] = ("mutated",)
    backing_inner["tags"].append("en:sodas")
    backing_inner["injected"] = "evil"
    user_dict["extra"] = 999
    assert compute_input_hash(si_custom) == h_custom

    # Same detachment and hash stability via dataclasses.replace
    fresh_backing: dict[str, Any] = {"sub": UserDict({"items": [1, 2]})}
    si_replaced_map = replace(base_si, raw_product_type=CustomMapping(fresh_backing))
    h_rep_map = compute_input_hash(si_replaced_map)
    fresh_backing["sub"]["items"].append(3)
    fresh_backing["mutated"] = True
    assert compute_input_hash(si_replaced_map) == h_rep_map

    # Raw-payload encoding contract still accepts raw sets, frozensets, custom lists/tuples/mappings
    raw_backing = {"k": CustomList([1])}
    raw_nested_payload: dict[str, Any] = {
        "product": {
            "product_type": "food",
            "schema_version": {
                "s": {"x"},
                "fs": frozenset({"y"}),
                "cl": CustomList([1, 2]),
                "ct": CustomTuple((3, 4)),
                "cm": CustomMapping(raw_backing),
                "ud": UserDict({"u": 5}),
            },
            "categories_tags": ["en:breads"],
            "tags_sources": {"categories": {"user": {"tags": ["en:breads"]}}},
        }
    }
    si_adapter = build_scoring_input(_make_product(), raw_payload=raw_nested_payload)
    h_adapter = compute_input_hash(si_adapter)
    raw_backing["k"].append(99)
    raw_nested_payload["product"]["schema_version"]["s"].add("z")
    assert compute_input_hash(si_adapter) == h_adapter
    assert isinstance(si_adapter.raw_schema_version, MappingProxyType)
