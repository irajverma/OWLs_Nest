"""Open Food Facts API v3 integration package."""

from app.integrations.open_food_facts.client import (
    DNSResolver,
    OFFClient,
    SlidingWindowRateLimiter,
    default_dns_resolver,
    validate_off_url,
)
from app.integrations.open_food_facts.exceptions import (
    OFFIntegrationError,
    OFFInvalidBarcodeError,
    OFFMalformedResponseError,
    OFFNonFoodProductError,
    OFFNotFoundError,
    OFFRateLimitError,
    OFFUpstreamError,
)
from app.integrations.open_food_facts.mapper import map_off_product_response
from app.integrations.open_food_facts.schemas import (
    OFF_PRODUCT_FIELDS,
    OFFApiV3Response,
    OFFFetchedProduct,
    OFFProductRaw,
)

__all__ = [
    "DNSResolver",
    "OFFApiV3Response",
    "OFFClient",
    "OFFFetchedProduct",
    "OFFIntegrationError",
    "OFFInvalidBarcodeError",
    "OFFMalformedResponseError",
    "OFFNonFoodProductError",
    "OFFNotFoundError",
    "OFFProductRaw",
    "OFFRateLimitError",
    "OFFUpstreamError",
    "OFF_PRODUCT_FIELDS",
    "SlidingWindowRateLimiter",
    "default_dns_resolver",
    "map_off_product_response",
    "validate_off_url",
]
