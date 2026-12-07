"""Unit tests for Open Food Facts API v3 envelope and product mapper."""

from __future__ import annotations

import json
from typing import Any

import pytest

from app.integrations.open_food_facts.exceptions import (
    OFFInvalidBarcodeError,
    OFFMalformedResponseError,
    OFFNonFoodProductError,
    OFFNotFoundError,
)
from app.integrations.open_food_facts.mapper import map_off_product_response


def _encode(payload: dict[str, Any]) -> bytes:
    return json.dumps(payload).encode("utf-8")


@pytest.mark.parametrize(
    "envelope_status", ["success", "success_with_warnings", "success_with_errors"]
)
def test_mapper_accepts_usable_food_envelopes(envelope_status: str) -> None:
    """Usable v3 statuses with matching food product ingest cleanly and retain warnings."""
    payload: dict[str, Any] = {
        "code": "012345678905",
        "status": envelope_status,
        "warnings": [{"message": {"id": "nutrition_warning"}}],
        "errors": [{"message": {"id": "minor_image_warning"}}]
        if envelope_status == "success_with_errors"
        else [],
        "product": {
            "code": "012345678905",
            "product_type": "food",
            "product_name": "Test Oats",
            "nutriments": {"energy-kcal_100g": 380},
        },
    }
    mapped = map_off_product_response(
        raw_body=_encode(payload),
        http_status=200,
        expected_gtin14="00012345678905",
        elapsed_ms=42,
    )
    assert mapped.gtin14 == "00012345678905"
    assert mapped.source_product_id == "012345678905"
    assert mapped.envelope_status == envelope_status
    assert mapped.product.product_name == "Test Oats"
    assert mapped.raw_payload == payload
    assert len(mapped.source_warnings) >= 1
    assert mapped.elapsed_ms == 42


def test_mapper_accepts_gtin14_equivalent_product_code() -> None:
    """Equivalent UPC-A vs 0-prefixed EAN-13 product.code passes canonical GTIN-14 check."""
    payload = {
        "status": "success",
        "product": {
            "code": "012345678905",
            "product_type": "food",
            "product_name": "Canonical Match",
        },
    }
    mapped = map_off_product_response(
        raw_body=_encode(payload),
        http_status=200,
        expected_gtin14="00012345678905",
    )
    assert mapped.gtin14 == "00012345678905"
    assert mapped.source_product_id == "012345678905"


def test_mapper_rejects_mismatched_or_invalid_product_code() -> None:
    """Product code mismatching expected GTIN-14 or failing GS1 validation raises malformed."""
    mismatched = {
        "status": "success",
        "product": {"code": "3017620422003", "product_type": "food"},
    }
    with pytest.raises(OFFMalformedResponseError):
        map_off_product_response(
            raw_body=_encode(mismatched),
            http_status=200,
            expected_gtin14="00012345678905",
        )

    bad_gs1 = {
        "status": "success",
        "product": {"code": "123456789", "product_type": "food"},
    }
    with pytest.raises(OFFMalformedResponseError):
        map_off_product_response(
            raw_body=_encode(bad_gs1),
            http_status=200,
            expected_gtin14="00000123456789",
        )


@pytest.mark.parametrize("product_type", ["beauty", "petfood", "product"])
def test_mapper_separates_non_food_products(product_type: str) -> None:
    """Explicit non-'food' product_type raises OFFNonFoodProductError."""
    payload = {
        "status": "success",
        "product": {"code": "3017620422003", "product_type": product_type},
    }
    with pytest.raises(OFFNonFoodProductError):
        map_off_product_response(
            raw_body=_encode(payload),
            http_status=200,
            expected_gtin14="03017620422003",
        )


@pytest.mark.parametrize("missing_type", [None, "", "   "])
def test_mapper_rejects_missing_or_blank_product_type(missing_type: str | None) -> None:
    """Missing, null, empty, or whitespace product_type raises OFFMalformedResponseError."""
    payload = {
        "status": "success",
        "product": {"code": "3017620422003", "product_type": missing_type},
    }
    with pytest.raises(OFFMalformedResponseError):
        map_off_product_response(
            raw_body=_encode(payload),
            http_status=200,
            expected_gtin14="03017620422003",
        )


def test_mapper_ignores_unknown_fields_and_rejects_unexpected_status_or_missing_product() -> None:
    """Unknown fields pass through to raw_payload; bad status or omitted product fails."""
    rich_payload: dict[str, Any] = {
        "status": "success",
        "extra_top_field": "ignored_by_schema",
        "product": {
            "code": "3017620422003",
            "product_type": "food",
            "product_name": "Nutella",
            "ecoscore_grade": "d",
            "unknown_nested": {"x": 1},
        },
    }
    mapped = map_off_product_response(
        raw_body=_encode(rich_payload),
        http_status=200,
        expected_gtin14="03017620422003",
    )
    assert mapped.raw_payload == rich_payload

    for bad_payload in (
        {"status": "unknown_status", "product": {"code": "3017620422003", "product_type": "food"}},
        {"status": "success", "product": None},
        {"status": "success", "product": {"code": "   ", "product_type": "food"}},
    ):
        with pytest.raises(OFFMalformedResponseError):
            map_off_product_response(
                raw_body=_encode(bad_payload),
                http_status=200,
                expected_gtin14="03017620422003",
            )

    with pytest.raises(OFFInvalidBarcodeError):
        map_off_product_response(
            raw_body=_encode({"status": "failure", "errors": [{"id": "invalid_code"}]}),
            http_status=200,
            expected_gtin14="03017620422003",
        )

    with pytest.raises(OFFNotFoundError):
        map_off_product_response(
            raw_body=_encode({"status": "success", "result": {"id": "product_not_found"}}),
            http_status=200,
            expected_gtin14="03017620422003",
        )


def test_mapper_maps_400_404_failure_and_corrupt_json() -> None:
    """Envelope failure modes, HTTP 400/404, missing product, and corrupt JSON map explicitly."""
    with pytest.raises(OFFInvalidBarcodeError):
        map_off_product_response(raw_body=b"{}", http_status=400, expected_gtin14="03017620422003")

    with pytest.raises(OFFNotFoundError):
        map_off_product_response(raw_body=b"", http_status=404, expected_gtin14="03017620422003")

    with pytest.raises(OFFInvalidBarcodeError):
        map_off_product_response(
            raw_body=_encode({"status": "failure", "result": {"id": "invalid_code"}}),
            http_status=404,
            expected_gtin14="03017620422003",
        )

    with pytest.raises(OFFNotFoundError):
        map_off_product_response(
            raw_body=_encode({"status": "failure", "result": {"id": "product_not_found"}}),
            http_status=200,
            expected_gtin14="03017620422003",
        )

    with pytest.raises(OFFMalformedResponseError):
        map_off_product_response(
            raw_body=_encode({"status": "failure"}),
            http_status=200,
            expected_gtin14="03017620422003",
        )

    with pytest.raises(OFFMalformedResponseError):
        map_off_product_response(
            raw_body=b"not-json",
            http_status=200,
            expected_gtin14="03017620422003",
        )

    with pytest.raises(OFFMalformedResponseError):
        map_off_product_response(
            raw_body=b"[]",
            http_status=200,
            expected_gtin14="03017620422003",
        )
