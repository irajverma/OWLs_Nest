"""Isolated Open Food Facts API v3 boundary schemas and DTOs.

Strictly decoupled from SQLAlchemy ORM models and public FastAPI response schemas.
"""

from dataclasses import dataclass, field
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

OFF_PRODUCT_FIELDS: tuple[str, ...] = (
    "code",
    "product_type",
    "product_name",
    "brands",
    "generic_name",
    "quantity",
    "serving_size",
    "serving_quantity",
    "serving_quantity_unit",
    "nutrition_data_per",
    "nutriments",
    "ingredients_text",
    "ingredients",
    "lang",
    "languages_tags",
    "countries_tags",
    "allergens_tags",
    "traces_tags",
    "allergens_from_ingredients",
    "allergens_from_user",
    "tags_sources",
    "image_url",
    "image_front_url",
    "image_thumb_url",
    "completeness",
    "states_tags",
    "data_quality_errors_tags",
    "data_quality_warnings_tags",
    "last_modified_t",
    "schema_version",
)


class OFFResultInfo(BaseModel):
    """Result descriptor block inside an OFF API v3 envelope."""

    model_config = ConfigDict(extra="ignore")

    id: str | None = None
    name: str | None = None
    lc_name: str | None = None


class OFFProductRaw(BaseModel):
    """Raw OFF API v3 product representation preserving upstream source fields."""

    model_config = ConfigDict(extra="ignore")

    code: str | None = None
    product_type: str | None = None
    product_name: str | None = None
    brands: str | None = None
    generic_name: str | None = None
    quantity: str | None = None
    serving_size: str | None = None
    serving_quantity: float | int | str | None = None
    serving_quantity_unit: str | None = None
    nutrition_data_per: str | None = None
    nutriments: dict[str, Any] | None = None
    ingredients_text: str | None = None
    ingredients: list[dict[str, Any]] | None = None
    lang: str | None = None
    languages_tags: list[str] | None = None
    countries_tags: list[str] | None = None
    allergens_tags: list[str] | None = None
    traces_tags: list[str] | None = None
    allergens_from_ingredients: str | None = None
    allergens_from_user: str | None = None
    tags_sources: list[dict[str, Any]] | dict[str, Any] | None = None
    image_url: str | None = None
    image_front_url: str | None = None
    image_thumb_url: str | None = None
    completeness: float | int | str | None = None
    states_tags: list[str] | None = None
    data_quality_errors_tags: list[str] | None = None
    data_quality_warnings_tags: list[str] | None = None
    last_modified_t: int | float | str | None = None
    schema_version: int | None = None


class OFFApiV3Response(BaseModel):
    """Top-level Open Food Facts API v3 response envelope."""

    model_config = ConfigDict(extra="ignore")

    code: str | None = None
    status: str | None = None
    status_verbose: str | None = None
    result: OFFResultInfo | dict[str, Any] | None = None
    errors: list[dict[str, Any] | str] = Field(default_factory=list)
    warnings: list[dict[str, Any] | str] = Field(default_factory=list)
    product: OFFProductRaw | None = None


@dataclass(frozen=True, slots=True)
class OFFFetchedProduct:
    """Validated transport DTO returned by M1-B OFF client/mapper for M1-C/M1-D."""

    source_product_id: str
    gtin14: str
    product: OFFProductRaw
    envelope_status: str
    source_warnings: list[dict[str, Any]] = field(default_factory=list)
    raw_payload: dict[str, Any] = field(default_factory=dict)
    http_status: int = 200
    elapsed_ms: int = 0
