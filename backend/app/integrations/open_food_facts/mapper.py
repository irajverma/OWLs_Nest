"""Open Food Facts API v3 envelope mapper and product code verification."""

from __future__ import annotations

import json
from typing import Any

from pydantic import ValidationError

from app.integrations.open_food_facts.exceptions import (
    OFFInvalidBarcodeError,
    OFFMalformedResponseError,
    OFFNonFoodProductError,
    OFFNotFoundError,
)
from app.integrations.open_food_facts.schemas import OFFApiV3Response, OFFFetchedProduct
from app.services.barcode import BarcodeValidationError, to_gtin14

_USABLE_ENVELOPE_STATUSES = frozenset({"success", "success_with_warnings", "success_with_errors"})


def _extract_diagnostic_ids(envelope: OFFApiV3Response) -> set[str]:
    """Collect normalized result/error message IDs from an OFF v3 envelope."""
    ids: set[str] = set()
    if envelope.result is not None:
        result_id = (
            envelope.result.id if hasattr(envelope.result, "id") else envelope.result.get("id")
        )
        if isinstance(result_id, str) and result_id:
            ids.add(result_id.lower())

    for entry in (*envelope.errors, *envelope.warnings):
        if isinstance(entry, dict):
            msg = entry.get("message")
            if isinstance(msg, dict) and isinstance(msg.get("id"), str):
                ids.add(msg["id"].lower())
            if isinstance(entry.get("id"), str):
                ids.add(entry["id"].lower())
    return ids


def _collect_source_warnings(envelope: OFFApiV3Response) -> list[dict[str, Any]]:
    """Combine non-fatal envelope warnings and errors into structured warning objects."""
    items: list[dict[str, Any]] = []
    for level, entries in (("warning", envelope.warnings), ("error", envelope.errors)):
        for entry in entries:
            if isinstance(entry, dict):
                items.append({"level": level, **entry})
            else:
                items.append({"level": level, "message": str(entry)})
    return items


def _parse_json_object(raw_body: bytes, http_status: int) -> dict[str, Any]:
    try:
        decoded = raw_body.decode("utf-8")
        payload = json.loads(decoded)
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise OFFMalformedResponseError(
            "Open Food Facts response is not valid UTF-8 JSON.",
            http_status=http_status,
        ) from exc

    if not isinstance(payload, dict):
        raise OFFMalformedResponseError(
            "Open Food Facts response JSON root must be an object.",
            http_status=http_status,
        )
    return payload


def map_off_product_response(
    *,
    raw_body: bytes,
    http_status: int,
    expected_gtin14: str,
    elapsed_ms: int = 0,
) -> OFFFetchedProduct:
    """Validate an OFF API v3 payload and return a strictly verified food product DTO."""
    if http_status == 400:
        raise OFFInvalidBarcodeError(
            "Open Food Facts rejected the barcode (HTTP 400).",
            http_status=http_status,
        )

    if http_status == 404:
        if raw_body.strip():
            try:
                payload = _parse_json_object(raw_body, http_status)
                envelope = OFFApiV3Response.model_validate(payload)
                diag_ids = _extract_diagnostic_ids(envelope)
                if "invalid_code" in diag_ids:
                    raise OFFInvalidBarcodeError(
                        "Open Food Facts reported an invalid barcode.",
                        http_status=http_status,
                    )
            except (OFFMalformedResponseError, ValidationError):
                pass
        raise OFFNotFoundError(
            "Product not found in Open Food Facts (HTTP 404).",
            http_status=http_status,
        )

    payload = _parse_json_object(raw_body, http_status)
    try:
        envelope = OFFApiV3Response.model_validate(payload)
    except ValidationError as exc:
        raise OFFMalformedResponseError(
            f"Open Food Facts v3 envelope failed schema validation: {exc}",
            http_status=http_status,
        ) from exc

    diag_ids = _extract_diagnostic_ids(envelope)

    if envelope.status == "failure":
        if "invalid_code" in diag_ids:
            raise OFFInvalidBarcodeError(
                "Open Food Facts envelope reported invalid_code.",
                http_status=http_status,
            )
        if "product_not_found" in diag_ids:
            raise OFFNotFoundError(
                "Open Food Facts envelope reported product_not_found.",
                http_status=http_status,
            )
        raise OFFMalformedResponseError(
            "Open Food Facts returned failure status without usable product data.",
            http_status=http_status,
        )

    if envelope.status not in _USABLE_ENVELOPE_STATUSES:
        raise OFFMalformedResponseError(
            f"Unexpected Open Food Facts v3 envelope status: {envelope.status!r}.",
            http_status=http_status,
        )

    product = envelope.product
    if product is None:
        if "product_not_found" in diag_ids:
            raise OFFNotFoundError(
                "Open Food Facts response omitted product due to product_not_found.",
                http_status=http_status,
            )
        raise OFFMalformedResponseError(
            "Open Food Facts response omitted the product object.",
            http_status=http_status,
        )

    if not product.code or not product.code.strip():
        raise OFFMalformedResponseError(
            "Open Food Facts product object is missing product.code.",
            http_status=http_status,
        )

    source_product_id = product.code.strip()
    try:
        actual_gtin14 = to_gtin14(source_product_id)
    except BarcodeValidationError as exc:
        raise OFFMalformedResponseError(
            f"Open Food Facts product.code {source_product_id!r} is not a valid GS1 barcode.",
            http_status=http_status,
        ) from exc

    if actual_gtin14 != expected_gtin14:
        raise OFFMalformedResponseError(
            "Open Food Facts returned a mismatched product barcode "
            f"(expected GTIN-14 {expected_gtin14}, got {actual_gtin14}).",
            http_status=http_status,
        )

    if product.product_type is None or not product.product_type.strip():
        raise OFFMalformedResponseError(
            "Open Food Facts response is missing product_type.",
            http_status=http_status,
        )

    if product.product_type != "food":
        raise OFFNonFoodProductError(
            f"Open Food Facts product_type {product.product_type!r} is not food.",
            http_status=http_status,
        )

    return OFFFetchedProduct(
        source_product_id=source_product_id,
        gtin14=actual_gtin14,
        product=product,
        envelope_status=envelope.status,
        source_warnings=_collect_source_warnings(envelope),
        raw_payload=payload,
        http_status=http_status,
        elapsed_ms=elapsed_ms,
    )
