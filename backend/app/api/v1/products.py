"""FastAPI v1 product lookup endpoint delegating to M1-D ProductLookupService."""

import logging
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Response
from fastapi.responses import JSONResponse

from app.dependencies import get_product_lookup_service
from app.schemas import ErrorDetail, ErrorResponse, ProductResponse
from app.services.product_lookup import (
    LookupInvalidBarcodeError,
    ProductLookupService,
    ProductNotFoundError,
    ProductUpstreamUnavailableError,
)

logger = logging.getLogger(__name__)

router = APIRouter()


def _error_json_response(
    *,
    status_code: int,
    code: str,
    message: str,
    details: dict[str, Any] | None = None,
    headers: dict[str, str] | None = None,
) -> JSONResponse:
    payload = ErrorResponse(
        error=ErrorDetail(
            code=code,
            message=message,
            details=details,
        )
    ).model_dump(mode="json")
    return JSONResponse(status_code=status_code, content=payload, headers=headers)


def _safe_invalid_barcode_details(raw_barcode: str) -> dict[str, Any] | None:
    cleaned = raw_barcode.strip()
    if not cleaned or len(cleaned) > 64:
        return None
    if any(ord(ch) < 0x20 or ord(ch) == 0x7F for ch in cleaned):
        return None
    return {"submitted_barcode": cleaned}


def _map_upstream_unavailable(exc: ProductUpstreamUnavailableError) -> JSONResponse:
    details: dict[str, Any] = {
        "gtin14": exc.gtin14,
        "submitted_barcode": exc.submitted_barcode,
        "outcome": exc.outcome,
    }
    headers: dict[str, str] | None = None
    if exc.retry_after_seconds is not None and exc.retry_after_seconds >= 0:
        details["retry_after_seconds"] = exc.retry_after_seconds
        headers = {"Retry-After": str(exc.retry_after_seconds)}

    if exc.outcome == "rate_limited":
        if exc.http_status == 429:
            return _error_json_response(
                status_code=503,
                code="UPSTREAM_RATE_LIMITED",
                message="Open Food Facts upstream rate limit exceeded; please retry later.",
                details=details,
                headers=headers,
            )
        return _error_json_response(
            status_code=503,
            code="LOCAL_RATE_LIMITED",
            message="Open Food Facts lookup budget exhausted locally; please retry later.",
            details=details,
            headers=headers,
        )

    if exc.outcome == "malformed":
        return _error_json_response(
            status_code=502,
            code="UPSTREAM_MALFORMED_RESPONSE",
            message="Open Food Facts returned a malformed product response.",
            details=details,
            headers=headers,
        )

    if exc.outcome == "timeout":
        return _error_json_response(
            status_code=503,
            code="UPSTREAM_TIMEOUT",
            message="Open Food Facts request timed out; please retry later.",
            details=details,
            headers=headers,
        )

    return _error_json_response(
        status_code=503,
        code="UPSTREAM_UNAVAILABLE",
        message="Open Food Facts service is temporarily unavailable; please retry later.",
        details=details,
        headers=headers,
    )


@router.get(
    "/{barcode}",
    response_model=ProductResponse,
    summary="Look up a packaged food product by barcode",
    description=(
        "Validates an 8, 12, 13, or 14 digit GS1 barcode, resolves cache-first against "
        "PostgreSQL using canonical GTIN-14 while querying Open Food Facts API v3 with the "
        "unpadded external barcode when needed, and returns normalized nutrition, ingredients, "
        "allergens, data-quality warnings, and provenance metadata."
    ),
    responses={
        404: {"model": ErrorResponse, "description": "Product not found or non-food item"},
        422: {"model": ErrorResponse, "description": "Invalid GS1 barcode format or check digit"},
        429: {"model": ErrorResponse, "description": "HTTP client ingress rate limit exceeded"},
        500: {"model": ErrorResponse, "description": "Unexpected internal server error"},
        502: {"model": ErrorResponse, "description": "Malformed upstream Open Food Facts payload"},
        503: {
            "model": ErrorResponse,
            "description": "Upstream unavailable, timed out, or local/upstream rate limited",
        },
    },
)
async def get_product_by_barcode(
    barcode: str,
    service: Annotated[ProductLookupService, Depends(get_product_lookup_service)],
) -> ProductResponse | Response:
    """Resolve and normalize a food product by GTIN/barcode."""
    try:
        result = await service.lookup(barcode)
    except LookupInvalidBarcodeError as exc:
        return _error_json_response(
            status_code=422,
            code=exc.code,
            message=str(exc),
            details=_safe_invalid_barcode_details(barcode),
        )
    except ProductNotFoundError as exc:
        if exc.reason == "non_food":
            return _error_json_response(
                status_code=404,
                code="NON_FOOD_PRODUCT",
                message="Barcode belongs to a non-food product.",
                details={
                    "gtin14": exc.gtin14,
                    "submitted_barcode": exc.submitted_barcode,
                    "reason": exc.reason,
                },
            )
        return _error_json_response(
            status_code=404,
            code="PRODUCT_NOT_FOUND",
            message="Product not found.",
            details={
                "gtin14": exc.gtin14,
                "submitted_barcode": exc.submitted_barcode,
                "reason": exc.reason,
            },
        )
    except ProductUpstreamUnavailableError as exc:
        return _map_upstream_unavailable(exc)
    except Exception:
        logger.exception("Unexpected error during product lookup")
        return _error_json_response(
            status_code=500,
            code="INTERNAL_ERROR",
            message="An unexpected internal error occurred.",
        )

    return ProductResponse.from_lookup_result(result)
