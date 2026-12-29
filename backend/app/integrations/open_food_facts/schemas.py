"""Isolated Open Food Facts API v3 boundary schemas and DTOs.

Strictly decoupled from SQLAlchemy ORM models and public FastAPI response schemas.
"""

from dataclasses import dataclass, field
from decimal import Decimal
from typing import Any, Literal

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
    "categories_tags",
    "ingredients_text",
    "ingredients",
    "lang",
    "languages_tags",
    "countries_tags",
    "allergens_tags",
    "traces_tags",
    "traces",
    "traces_from_ingredients",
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

OFF_V36_PRODUCT_FIELDS: tuple[str, ...] = (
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
    "nutrition",
    "categories_tags",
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
    categories_tags: list[str] | None = None
    ingredients_text: str | None = None
    ingredients: list[dict[str, Any]] | None = None
    lang: str | None = None
    languages_tags: list[str] | None = None
    countries_tags: list[str] | None = None
    allergens_tags: list[str] | None = None
    traces_tags: list[str] | None = None
    traces: str | None = None
    traces_from_ingredients: str | None = None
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


class OFFProductV36Raw(OFFProductRaw):
    """Raw OFF API v3.6 product representation preserving nutrition and category fields."""

    serving_quantity: Decimal | float | int | str | None = None
    completeness: Decimal | float | int | str | None = None
    last_modified_t: Decimal | int | float | str | None = None
    categories_tags: list[str] | None = None
    nutrition: dict[str, Any] | None = None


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


class OFFApiV36Response(OFFApiV3Response):
    """Top-level Open Food Facts API v3.6 response envelope."""

    product: OFFProductV36Raw | None = None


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
    source_api_version: Literal["v3", "v3.6"] = "v3"
    source_snapshot_hash: str | None = None
    source_envelope_hash: str | None = None
