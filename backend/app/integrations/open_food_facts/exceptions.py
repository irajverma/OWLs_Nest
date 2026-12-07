"""Explicit typed exceptions for Open Food Facts API v3 integration."""


class OFFIntegrationError(Exception):
    """Base exception for Open Food Facts client and mapping failures."""

    def __init__(
        self,
        message: str,
        *,
        http_status: int | None = None,
        detail: str | None = None,
    ) -> None:
        super().__init__(message)
        self.http_status = http_status
        self.detail = detail or message


class OFFInvalidBarcodeError(OFFIntegrationError):
    """Raised when OFF rejects the barcode as invalid (HTTP 400 or invalid_code)."""


class OFFNotFoundError(OFFIntegrationError):
    """Raised when OFF confirms no product exists (HTTP 404 or product_not_found)."""


class OFFNonFoodProductError(OFFIntegrationError):
    """Raised when OFF identifies a product as non-food or redirects to a non-food sister host."""


class OFFRateLimitError(OFFIntegrationError):
    """Raised when OFF returns HTTP 429 or the local read rate limit is exhausted."""

    def __init__(
        self,
        message: str,
        *,
        http_status: int | None = None,
        detail: str | None = None,
        retry_after_seconds: int | None = None,
        retry_after_raw: str | None = None,
        is_local_limit: bool = False,
    ) -> None:
        super().__init__(message, http_status=http_status, detail=detail)
        self.retry_after_seconds = retry_after_seconds
        self.retry_after_raw = retry_after_raw
        self.is_local_limit = is_local_limit


class OFFMalformedResponseError(OFFIntegrationError):
    """Raised on oversized payloads, corrupt JSON, unusable failure envelopes, or code mismatch."""


class OFFUpstreamError(OFFIntegrationError):
    """Raised on transient network/timeout/5xx errors or blocked redirect/DNS security checks."""
