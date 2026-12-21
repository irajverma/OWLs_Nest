"""Open Food Facts API v3 and v3.6 envelope mappers and product code verification."""

from __future__ import annotations

import json
from typing import Any, Literal

from pydantic import ValidationError

from app.integrations.open_food_facts.bounded_json import (
    CanonicalSerializationError,
    compute_source_snapshot_hash,
    parse_bounded_json,
)
from app.integrations.open_food_facts.exceptions import (
    OFFInvalidBarcodeError,
    OFFMalformedResponseError,
    OFFNonFoodProductError,
    OFFNotFoundError,
)
from app.integrations.open_food_facts.schemas import (
    OFFApiV3Response,
    OFFApiV36Response,
    OFFFetchedProduct,
)
from app.services.barcode import BarcodeValidationError, to_gtin14

_USABLE_ENVELOPE_STATUSES = frozenset({"success", "success_with_warnings", "success_with_errors"})


def _extract_diagnostic_ids(envelope: OFFApiV3Response) -> set[str]:
    """Collect normalized result/error message IDs from an OFF response envelope."""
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


def _parse_json_object(
    raw_body: bytes,
    http_status: int,
    *,
    api_version: Literal["v3", "v3.6"],
) -> dict[str, Any]:
    if api_version == "v3.6":
        payload = parse_bounded_json(
            raw_body,
            parse_float="decimal",
            reject_duplicate_keys=True,
            require_object_root=False,
            http_status=http_status,
        )
    else:
        try:
            decoded = bytes(raw_body).decode("utf-8")
            payload = json.loads(decoded)
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise OFFMalformedResponseError(
                "Open Food Facts response is not valid UTF-8 JSON.",
                http_status=http_status,
            ) from exc

    if type(payload) is not dict:
        raise OFFMalformedResponseError(
            "Open Food Facts response JSON root must be an object.",
            http_status=http_status,
        )
    return payload


def _validate_v36_nutrition_containers(raw_product: Any, http_status: int) -> None:
    """Fail closed when present OFF v3.6 nutrition container shapes are malformed."""
    if type(raw_product) is not dict:
        raise OFFMalformedResponseError(
            "Open Food Facts v3.6 product field must be an object.",
            http_status=http_status,
        )
    if "nutrition" not in raw_product or raw_product["nutrition"] is None:
        return
    nutrition = raw_product["nutrition"]
    if type(nutrition) is not dict:
        raise OFFMalformedResponseError(
            "Open Food Facts v3.6 product.nutrition must be an object or null.",
            http_status=http_status,
        )
    if "aggregated_set" in nutrition:
        agg = nutrition["aggregated_set"]
        if type(agg) is not dict:
            raise OFFMalformedResponseError(
                "Present OFF v3.6 nutrition.aggregated_set must be an object (fail closed).",
                http_status=http_status,
            )
        if "nutrients" in agg and type(agg["nutrients"]) is not dict:
            raise OFFMalformedResponseError(
                "Present OFF v3.6 nutrition.aggregated_set.nutrients must be an object.",
                http_status=http_status,
            )
    if "input_sets" in nutrition and nutrition["input_sets"] is not None:
        input_sets = nutrition["input_sets"]
        if type(input_sets) is not list:
            raise OFFMalformedResponseError(
                "Present OFF v3.6 nutrition.input_sets must be an array or null.",
                http_status=http_status,
            )
        for idx, item in enumerate(input_sets):
            if type(item) is not dict:
                raise OFFMalformedResponseError(
                    f"OFF v3.6 nutrition.input_sets[{idx}] must be an object.",
                    http_status=http_status,
                )
            if "nutrients" in item and type(item["nutrients"]) is not dict:
                raise OFFMalformedResponseError(
                    f"OFF v3.6 nutrition.input_sets[{idx}].nutrients must be an object.",
                    http_status=http_status,
                )


def _map_response_with_contract(
    *,
    raw_body: bytes,
    http_status: int,
    expected_gtin14: str,
    elapsed_ms: int,
    api_version: Literal["v3", "v3.6"],
) -> OFFFetchedProduct:
    if http_status == 400:
        raise OFFInvalidBarcodeError(
            "Open Food Facts rejected the barcode (HTTP 400).",
            http_status=http_status,
        )

    response_cls = OFFApiV36Response if api_version == "v3.6" else OFFApiV3Response

    if http_status == 404:
        if raw_body.strip():
            try:
                payload = _parse_json_object(
                    raw_body,
                    http_status,
                    api_version=api_version,
                )
                envelope = response_cls.model_validate(payload)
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

    payload = _parse_json_object(
        raw_body,
        http_status,
        api_version=api_version,
    )
    if api_version == "v3.6" and payload.get("product") is not None:
        _validate_v36_nutrition_containers(payload["product"], http_status)

    try:
        envelope = response_cls.model_validate(payload)
    except ValidationError as exc:
        raise OFFMalformedResponseError(
            f"Open Food Facts {api_version} envelope failed schema validation: {exc}",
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
            f"Unexpected Open Food Facts {api_version} envelope status: {envelope.status!r}.",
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

    source_snapshot_hash: str | None = None
    source_envelope_hash: str | None = None
    if api_version == "v3.6":
        try:
            product_slice = payload["product"]
            envelope_slice = {k: v for k, v in payload.items() if k != "product"}
            source_snapshot_hash = compute_source_snapshot_hash(product_slice)
            source_envelope_hash = compute_source_snapshot_hash(envelope_slice)
        except CanonicalSerializationError as exc:
            raise OFFMalformedResponseError(
                f"Open Food Facts v3.6 payload failed canonical snapshot hashing: {exc}",
                http_status=http_status,
            ) from exc

    return OFFFetchedProduct(
        source_product_id=source_product_id,
        gtin14=actual_gtin14,
        product=product,
        envelope_status=envelope.status,
        source_warnings=_collect_source_warnings(envelope),
        raw_payload=payload,
        http_status=http_status,
        elapsed_ms=elapsed_ms,
        source_api_version=api_version,
        source_snapshot_hash=source_snapshot_hash,
        source_envelope_hash=source_envelope_hash,
    )


def map_off_product_response(
    *,
    raw_body: bytes,
    http_status: int,
    expected_gtin14: str,
    elapsed_ms: int = 0,
) -> OFFFetchedProduct:
    """Validate an OFF API v3 payload and return a strictly verified food product DTO."""
    return _map_response_with_contract(
        raw_body=raw_body,
        http_status=http_status,
        expected_gtin14=expected_gtin14,
        elapsed_ms=elapsed_ms,
        api_version="v3",
    )


def map_off_v36_product_response(
    *,
    raw_body: bytes,
    http_status: int,
    expected_gtin14: str,
    elapsed_ms: int = 0,
) -> OFFFetchedProduct:
    """Validate an OFF API v3.6 payload with exact Decimal decoding and duplicate-key rejection."""
    return _map_response_with_contract(
        raw_body=raw_body,
        http_status=http_status,
        expected_gtin14=expected_gtin14,
        elapsed_ms=elapsed_ms,
        api_version="v3.6",
    )
