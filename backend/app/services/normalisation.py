"""Pure, deterministic Stage 3 product normalization composition layer."""

from __future__ import annotations

import json
import math
import re
from collections.abc import Mapping
from datetime import UTC, datetime, timedelta
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation
from enum import Enum
from typing import TYPE_CHECKING, Any

from pydantic import BaseModel

from app.integrations.open_food_facts.bounded_json import (
    CanonicalSerializationError,
    compute_source_snapshot_hash,
    dumps_exact_json,
)
from app.integrations.open_food_facts.schemas import (
    OFFFetchedProduct,
    OFFProductRaw,
    OFFProductV36Raw,
)
from app.services.allergen_processor import normalize_allergens
from app.services.barcode import (
    BarcodeValidationError,
    ValidatedBarcode,
    to_gtin14,
    validate_barcode,
)
from app.services.ingredient_processor import normalize_ingredients
from app.services.normalization_types import (
    CONTRACT_REGISTRY,
    CategoryTagsSourceSummary,
    NormalizedProduct,
)
from app.services.nutrition_processor import normalize_nutrition
from app.services.nutrition_v36 import normalize_v36_nutrition

if TYPE_CHECKING:
    from app.services.barcode import BarcodeFormat
    from app.services.normalization_types import (
        AllergenProcessingResult,
        IngredientProcessingResult,
        NutritionProcessingResult,
    )

SOURCE_NAME = "open_food_facts"
SOURCE_API_VERSION = "v3"
SOURCE_COMPLETENESS_ORIGIN = "open_food_facts_checklist"

_MAX_SOURCE_PRODUCT_ID_LEN = 64
_MAX_LANGUAGE_LEN = 10
_MAX_SERVING_UNIT_LEN = 16
_MAX_PG_INT = 2_147_483_647

_LANGUAGE_PATTERN = re.compile(r"^[a-z]{2,3}(?:-[a-z0-9]{2,6})?\Z")

_SERVING_QUANTIZER = Decimal("0.001")
_SERVING_LIMIT = Decimal("10000000")
_COMPLETENESS_QUANTIZER = Decimal("0.0001")
_COMPLETENESS_MIN = Decimal("0")
_COMPLETENESS_MAX = Decimal("1")
_EPOCH_MAX_SECONDS = Decimal("253402300799")


class NormalizationError(ValueError):
    """Raised when mandatory product identity or source serialization invariants fail."""


def _add_unique(items: list[str], value: str) -> None:
    if value not in items:
        items.append(value)


def _has_ascii_control_chars(value: str) -> bool:
    return any(ord(ch) < 0x20 or ord(ch) == 0x7F for ch in value)


def _clean_text(raw_val: Any) -> str | None:
    if not isinstance(raw_val, str):
        return None
    cleaned = raw_val.strip()
    return cleaned or None


def _resolve_image_url(
    primary: Any,
    fallback: Any,
    *,
    warning_code: str,
    warnings: list[str],
) -> str | None:
    selected: Any = None
    if isinstance(primary, str) and primary.strip():
        selected = primary
    elif isinstance(fallback, str) and fallback.strip():
        selected = fallback

    if selected is None:
        return None
    if _has_ascii_control_chars(selected):
        _add_unique(warnings, warning_code)
        return None
    return selected.strip() or None


def _parse_decimal(raw_val: Any) -> Decimal | None:
    if raw_val is None or isinstance(raw_val, bool):
        return None
    if isinstance(raw_val, Decimal):
        return raw_val if raw_val.is_finite() else None
    if isinstance(raw_val, (int, float)):
        try:
            dec = Decimal(str(raw_val))
        except InvalidOperation:
            return None
        return dec if dec.is_finite() else None
    if isinstance(raw_val, str):
        stripped = raw_val.strip()
        if not stripped or "_" in stripped:
            return None
        try:
            dec = Decimal(stripped)
        except InvalidOperation:
            return None
        return dec if dec.is_finite() else None
    return None


def _resolve_serving_quantity(raw_val: Any, warnings: list[str]) -> Decimal | None:
    if raw_val is None or (isinstance(raw_val, str) and not raw_val.strip()):
        return None
    parsed = _parse_decimal(raw_val)
    if parsed is None or parsed < Decimal("0") or parsed >= _SERVING_LIMIT:
        _add_unique(warnings, "invalid_serving_quantity")
        return None
    quantized = parsed.quantize(_SERVING_QUANTIZER, rounding=ROUND_HALF_UP)
    if quantized >= _SERVING_LIMIT:
        _add_unique(warnings, "invalid_serving_quantity")
        return None
    return Decimal("0.000") if quantized == Decimal("0") else quantized


def _resolve_serving_unit(raw_val: Any, warnings: list[str]) -> str | None:
    cleaned = _clean_text(raw_val)
    if cleaned is None:
        return None
    if len(cleaned) > _MAX_SERVING_UNIT_LEN:
        _add_unique(warnings, "overlength_serving_quantity_unit")
        return None
    return cleaned


def _resolve_completeness(raw_val: Any, warnings: list[str]) -> tuple[Decimal | None, str | None]:
    if raw_val is None or (isinstance(raw_val, str) and not raw_val.strip()):
        return None, None
    parsed = _parse_decimal(raw_val)
    if parsed is None or parsed < _COMPLETENESS_MIN or parsed > _COMPLETENESS_MAX:
        _add_unique(warnings, "invalid_source_completeness_score")
        return None, None
    quantized = parsed.quantize(_COMPLETENESS_QUANTIZER, rounding=ROUND_HALF_UP)
    if quantized == Decimal("0"):
        quantized = Decimal("0.0000")
    return quantized, SOURCE_COMPLETENESS_ORIGIN


def _resolve_primary_language(raw_val: Any, warnings: list[str]) -> str | None:
    if raw_val is None or (isinstance(raw_val, str) and not raw_val.strip()):
        return None
    if isinstance(raw_val, str):
        cleaned = raw_val.strip().lower()
        if len(cleaned) <= _MAX_LANGUAGE_LEN and _LANGUAGE_PATTERN.fullmatch(cleaned):
            return cleaned
    _add_unique(warnings, "invalid_primary_language")
    return None


def _resolve_schema_version(raw_val: Any, warnings: list[str]) -> int | None:
    if raw_val is None:
        return None
    if isinstance(raw_val, bool) or not isinstance(raw_val, int):
        _add_unique(warnings, "invalid_source_schema_version")
        return None
    if raw_val < 0 or raw_val > _MAX_PG_INT:
        _add_unique(warnings, "invalid_source_schema_version")
        return None
    return raw_val


def _resolve_last_modified_at(raw_val: Any, warnings: list[str]) -> datetime | None:
    if raw_val is None or (isinstance(raw_val, str) and not raw_val.strip()):
        return None
    parsed = _parse_decimal(raw_val)
    if parsed is None or parsed < Decimal("0") or parsed > _EPOCH_MAX_SECONDS:
        _add_unique(warnings, "invalid_source_last_modified_at")
        return None
    whole_seconds = int(parsed)
    fraction = parsed - whole_seconds
    microseconds = int(
        (fraction * Decimal("1000000")).quantize(Decimal("1"), rounding=ROUND_HALF_UP)
    )
    base = datetime.fromtimestamp(whole_seconds, tz=UTC)
    return base + timedelta(microseconds=microseconds) if microseconds else base


def _collect_sorted_tags(raw_tags: list[str] | None) -> tuple[str, ...]:
    unique: set[str] = set()
    for tag in raw_tags or ():
        if not isinstance(tag, str):
            continue
        cleaned = tag.strip()
        if cleaned:
            unique.add(cleaned)
    return tuple(sorted(unique))


_RECOGNIZED_CATEGORY_SOURCE_CLASSES: dict[str, str] = {
    "user": "user",
    "packager": "packager",
    "category_properties": "category_properties",
    "manufacturer": "manufacturer",
    "packaging": "packaging",
    "rules": "rules",
    "ml": "ml",
}


def extract_category_tags_source_summary(
    raw_tags_sources: Any,
    warnings: list[str],
) -> CategoryTagsSourceSummary:
    """Preserve ingestion-layer category provenance including manufacturer and unknown keys.

    Keeps 'manufacturer' distinct from 'packager' and retains unknown source keys
    without modifying frozen Stage 2 v1.0.0 scoring eligibility rules.
    """
    if raw_tags_sources is None:
        return CategoryTagsSourceSummary(raw_state="null")
    if not isinstance(raw_tags_sources, Mapping):
        if isinstance(raw_tags_sources, (list, tuple)) and not raw_tags_sources:
            return CategoryTagsSourceSummary(raw_state="absent")
        _add_unique(warnings, "category_provenance_malformed")
        return CategoryTagsSourceSummary(raw_state="malformed")
    if "categories" not in raw_tags_sources:
        return CategoryTagsSourceSummary(raw_state="absent")
    categories = raw_tags_sources["categories"]
    if categories is None:
        return CategoryTagsSourceSummary(raw_state="null")
    if not isinstance(categories, Mapping):
        _add_unique(warnings, "category_provenance_malformed")
        return CategoryTagsSourceSummary(raw_state="malformed")

    malformed = False
    recognized: set[str] = set()
    unknown_keys: set[str] = set()
    tag_classes: dict[str, set[str]] = {}
    has_manufacturer = False

    for raw_source_key, bucket in categories.items():
        if not isinstance(raw_source_key, str) or not raw_source_key.strip():
            malformed = True
            continue
        source_key = raw_source_key.strip()
        if not isinstance(bucket, Mapping):
            malformed = True
            continue
        raw_tags = bucket.get("tags")
        if not isinstance(raw_tags, (list, tuple)):
            malformed = True
            continue

        mapped_class = _RECOGNIZED_CATEGORY_SOURCE_CLASSES.get(source_key)
        if mapped_class is None:
            unknown_keys.add(source_key)
            _add_unique(warnings, f"category_provenance_unknown_source:{source_key}")
            class_label = f"unknown_source:{source_key}"
        else:
            recognized.add(mapped_class)
            if mapped_class == "manufacturer":
                has_manufacturer = True
                _add_unique(warnings, "category_provenance_manufacturer_non_allowlisted")
            class_label = mapped_class

        for elem in raw_tags:
            if not isinstance(elem, str) or not elem.strip():
                malformed = True
                continue
            tag = elem.strip().lower()
            tag_classes.setdefault(tag, set()).add(class_label)

    if malformed:
        _add_unique(warnings, "category_provenance_malformed")

    ordered_tag_sources = tuple(
        (tag, tuple(sorted(classes))) for tag, classes in sorted(tag_classes.items())
    )
    return CategoryTagsSourceSummary(
        raw_state="malformed" if malformed else "present",
        recognized_classes=tuple(sorted(recognized)),
        unknown_source_keys=tuple(sorted(unknown_keys)),
        tag_sources=ordered_tag_sources,
        has_manufacturer=has_manufacturer,
        has_unknown_sources=bool(unknown_keys),
    )


def _to_json_safe(value: Any) -> Any:
    """Convert supported Python values into deterministic, JSONB-safe primitives."""
    if value is None or isinstance(value, (bool, int, str)):
        return value
    if isinstance(value, float):
        if math.isfinite(value):
            return value
        if math.isnan(value):
            return "NaN"
        return "Infinity" if value > 0 else "-Infinity"
    if isinstance(value, Decimal):
        if value.is_finite():
            return str(value)
        if value.is_nan():
            return "NaN"
        return "Infinity" if value > 0 else "-Infinity"
    if isinstance(value, datetime):
        return value.astimezone(UTC).isoformat() if value.tzinfo is not None else value.isoformat()
    if isinstance(value, Enum):
        return _to_json_safe(value.value)
    if isinstance(value, BaseModel):
        return _to_json_safe(value.model_dump(mode="python"))
    if isinstance(value, Mapping):
        result: dict[str, Any] = {}
        for key, item_val in value.items():
            if not isinstance(key, str):
                raise NormalizationError(
                    f"JSON object keys must be strings, got {type(key).__name__}."
                )
            result[key] = _to_json_safe(item_val)
        return result
    if isinstance(value, (list, tuple)):
        return [_to_json_safe(item) for item in value]
    raise NormalizationError(
        f"Unsupported type for canonical JSON serialization: {type(value).__name__}."
    )


def _serialize_canonical_json(value: Any) -> str:
    safe_value = _to_json_safe(value)
    return json.dumps(safe_value, sort_keys=True, separators=(",", ":"), allow_nan=False)


def _resolve_identity(
    source: OFFFetchedProduct | OFFProductRaw,
    validated_barcode: ValidatedBarcode | None,
) -> tuple[OFFProductRaw, str, str, BarcodeFormat, str]:
    if validated_barcode is not None and not isinstance(validated_barcode, ValidatedBarcode):
        raise NormalizationError("validated_barcode must be a ValidatedBarcode instance or None.")

    if isinstance(source, OFFFetchedProduct):
        product = source.product
    elif isinstance(source, OFFProductRaw):
        product = source
    else:
        raise NormalizationError(
            f"source must be OFFFetchedProduct or OFFProductRaw, got {type(source).__name__}."
        )

    if not isinstance(product, OFFProductRaw):
        raise NormalizationError("source.product must be an OFFProductRaw instance.")

    if not isinstance(product.product_type, str) or product.product_type.strip() != "food":
        raise NormalizationError(
            f"Only food products are supported by normalization, got {product.product_type!r}."
        )

    if not isinstance(product.code, str) or not product.code.strip():
        raise NormalizationError("Product is missing mandatory product.code.")

    try:
        code_validated = validate_barcode(product.code)
    except BarcodeValidationError as exc:
        raise NormalizationError(f"Invalid product.code {product.code!r}: {exc}") from exc

    if isinstance(source, OFFFetchedProduct):
        if not isinstance(source.source_product_id, str) or not source.source_product_id.strip():
            raise NormalizationError("OFFFetchedProduct is missing source_product_id.")
        source_product_id = source.source_product_id.strip()
        if len(source_product_id) > _MAX_SOURCE_PRODUCT_ID_LEN:
            raise NormalizationError("OFFFetchedProduct.source_product_id exceeds 64 characters.")
        try:
            source_id_gtin14 = to_gtin14(source_product_id)
        except BarcodeValidationError as exc:
            raise NormalizationError(
                f"Invalid OFFFetchedProduct.source_product_id {source_product_id!r}: {exc}"
            ) from exc

        if source.gtin14 != code_validated.gtin14 or source_id_gtin14 != source.gtin14:
            raise NormalizationError(
                "Conflicting product identity between gtin14, source_product_id, and product.code."
            )
        canonical_gtin14 = source.gtin14
    else:
        canonical_gtin14 = code_validated.gtin14
        source_product_id = code_validated.submitted

    if validated_barcode is not None:
        if not isinstance(validated_barcode, ValidatedBarcode):
            raise NormalizationError(
                "validated_barcode must be a ValidatedBarcode instance or None."
            )
        try:
            rechecked = validate_barcode(validated_barcode.submitted)
        except BarcodeValidationError as exc:
            raise NormalizationError(
                f"Invalid supplied validated_barcode.submitted {validated_barcode.submitted!r}: {exc}"
            ) from exc

        if (
            rechecked.gtin14 != validated_barcode.gtin14
            or rechecked.submitted != validated_barcode.submitted
            or rechecked.barcode_format != validated_barcode.barcode_format
        ):
            raise NormalizationError("Supplied validated_barcode has inconsistent internal fields.")
        if rechecked.gtin14 != canonical_gtin14:
            raise NormalizationError(
                "Supplied validated_barcode.gtin14 does not match product canonical gtin14."
            )
        barcode = rechecked.submitted
        barcode_format: BarcodeFormat = rechecked.barcode_format
    else:
        barcode = code_validated.submitted
        barcode_format = code_validated.barcode_format

    return product, canonical_gtin14, barcode, barcode_format, source_product_id


def _compute_nutrition_field_state(nutrition_result: NutritionProcessingResult) -> str:
    if not nutrition_result.items:
        return "unknown"
    states = {item.data_state for item in nutrition_result.items}
    if states == {"unknown"}:
        return "unknown"
    if "conflicting" in states:
        return "conflicting"
    if "invalid" in states and "known" not in states:
        return "invalid"
    if "unknown" in states or "invalid" in states:
        return "partial"
    return "known"


def _compute_ingredients_field_state(ingredient_result: IngredientProcessingResult) -> str:
    if not ingredient_result.items:
        return "unknown"
    return ingredient_result.items[0].parse_status


def _compute_allergens_field_state(allergen_result: AllergenProcessingResult) -> str:
    if allergen_result.conflicts:
        return "conflicting"
    if not allergen_result.items or all(
        item.allergen_tag == "__all__" or item.status == "unknown" for item in allergen_result.items
    ):
        return "unknown"
    return "known"


def normalize_product(
    source: OFFFetchedProduct | OFFProductRaw,
    *,
    validated_barcode: ValidatedBarcode | None = None,
) -> NormalizedProduct:
    """Compose Stage 1 nutrition and Stage 2 ingredient/allergen processors into one product."""
    product, gtin14, barcode, barcode_format, source_product_id = _resolve_identity(
        source, validated_barcode
    )

    warnings: list[str] = []
    errors: list[str] = []

    name = _clean_text(product.product_name)
    brand = _clean_text(product.brands)
    generic_name = _clean_text(product.generic_name)
    quantity_text = _clean_text(product.quantity)
    serving_size_text = _clean_text(product.serving_size)
    serving_quantity = _resolve_serving_quantity(product.serving_quantity, warnings)
    serving_quantity_unit = _resolve_serving_unit(product.serving_quantity_unit, warnings)
    image_url = _resolve_image_url(
        product.image_url,
        product.image_front_url,
        warning_code="invalid_image_url_control_chars",
        warnings=warnings,
    )
    image_thumb_url = _resolve_image_url(
        product.image_thumb_url,
        None,
        warning_code="invalid_image_thumb_url_control_chars",
        warnings=warnings,
    )
    primary_lang = _resolve_primary_language(product.lang, warnings)
    countries_tags = _collect_sorted_tags(product.countries_tags)
    languages_tags = _collect_sorted_tags(product.languages_tags)
    completeness_score, completeness_origin = _resolve_completeness(product.completeness, warnings)
    schema_version = _resolve_schema_version(product.schema_version, warnings)
    last_modified_at = _resolve_last_modified_at(product.last_modified_t, warnings)

    is_v36 = (
        isinstance(source, OFFFetchedProduct) and source.source_api_version == "v3.6"
    ) or isinstance(product, OFFProductV36Raw)

    source_snapshot_hash: str | None = None
    source_envelope_hash: str | None = None
    if isinstance(source, OFFFetchedProduct):
        if not isinstance(source.raw_payload, Mapping):
            raise NormalizationError("OFFFetchedProduct.raw_payload must be a mapping.")
        if not isinstance(source.source_warnings, (list, tuple)):
            raise NormalizationError("OFFFetchedProduct.source_warnings must be a list or tuple.")
        for idx, warning_entry in enumerate(source.source_warnings):
            if not isinstance(warning_entry, Mapping):
                raise NormalizationError(
                    f"OFFFetchedProduct.source_warnings[{idx}] must be a mapping."
                )
        if is_v36:
            try:
                raw_payload_dict = dict(source.raw_payload)
                raw_payload_json = dumps_exact_json(raw_payload_dict)
                product_slice = raw_payload_dict.get("product")
                if source.source_snapshot_hash is not None:
                    source_snapshot_hash = source.source_snapshot_hash
                elif isinstance(product_slice, dict):
                    source_snapshot_hash = compute_source_snapshot_hash(product_slice)
                if source.source_envelope_hash is not None:
                    source_envelope_hash = source.source_envelope_hash
                else:
                    envelope_slice = {k: v for k, v in raw_payload_dict.items() if k != "product"}
                    source_envelope_hash = compute_source_snapshot_hash(envelope_slice)
            except CanonicalSerializationError as exc:
                raise NormalizationError(
                    f"Failed canonical exact-Decimal serialization for v3.6 raw_payload: {exc}"
                ) from exc
        else:
            raw_payload_json = _serialize_canonical_json(source.raw_payload)
        source_warnings_json = _serialize_canonical_json(source.source_warnings)
    else:
        raw_dumped = product.model_dump(mode="python")
        if is_v36:
            try:
                raw_payload_json = dumps_exact_json(raw_dumped)
                source_snapshot_hash = compute_source_snapshot_hash(raw_dumped)
            except CanonicalSerializationError as exc:
                raise NormalizationError(
                    f"Failed canonical exact-Decimal serialization for v3.6 product: {exc}"
                ) from exc
        else:
            raw_payload_json = _serialize_canonical_json(raw_dumped)
        source_warnings_json = "[]"

    categories_tags: tuple[str, ...] = ()
    category_tags_source_summary: CategoryTagsSourceSummary | None = None
    if is_v36:
        raw_nutrition = product.nutrition if isinstance(product, OFFProductV36Raw) else None
        raw_categories = product.categories_tags if isinstance(product, OFFProductV36Raw) else None
        nutrition_result = normalize_v36_nutrition(
            raw_nutrition,
            states_tags=product.states_tags,
        )
        category_tags_source_summary = extract_category_tags_source_summary(
            product.tags_sources, warnings
        )
        categories_tags = _collect_sorted_tags(raw_categories)
        effective_api_version = "v3.6"
        norm_contract_version = "norm-propb-v1"
        norm_generation = CONTRACT_REGISTRY[norm_contract_version]
    else:
        nutrition_result = normalize_nutrition(source)
        effective_api_version = SOURCE_API_VERSION
        norm_contract_version = "norm-m1-v1"
        norm_generation = CONTRACT_REGISTRY[norm_contract_version]

    ingredient_result = normalize_ingredients(source)
    allergen_result = normalize_allergens(source)

    for w in (
        *nutrition_result.warnings,
        *ingredient_result.warnings,
        *allergen_result.warnings,
    ):
        _add_unique(warnings, w)

    for tag in _collect_sorted_tags(product.data_quality_warnings_tags):
        _add_unique(warnings, f"off_dq_warning:{tag}")

    for raw_state in product.states_tags or ():
        if not isinstance(raw_state, str):
            continue
        cleaned_state = raw_state.strip()
        if cleaned_state:
            _add_unique(warnings, f"off_state:{cleaned_state}")

    for err in (
        *nutrition_result.errors,
        *ingredient_result.errors,
        *allergen_result.errors,
    ):
        _add_unique(errors, err)

    for tag in _collect_sorted_tags(product.data_quality_errors_tags):
        _add_unique(errors, f"off_dq_error:{tag}")

    field_states: tuple[tuple[str, str], ...] = (
        ("allergens", _compute_allergens_field_state(allergen_result)),
        ("brand", "known" if brand is not None else "unknown"),
        ("ingredients", _compute_ingredients_field_state(ingredient_result)),
        ("name", "known" if name is not None else "unknown"),
        ("nutrition", _compute_nutrition_field_state(nutrition_result)),
        ("quantity", "known" if quantity_text is not None else "unknown"),
        ("serving_size", "known" if serving_size_text is not None else "unknown"),
    )

    return NormalizedProduct(
        gtin14=gtin14,
        barcode=barcode,
        barcode_format=barcode_format,
        source_product_id=source_product_id,
        product_type="food",
        source_name=SOURCE_NAME,
        source_api_version=effective_api_version,
        name=name,
        brand=brand,
        generic_name=generic_name,
        quantity_text=quantity_text,
        serving_size_text=serving_size_text,
        serving_quantity=serving_quantity,
        serving_quantity_unit=serving_quantity_unit,
        image_url=image_url,
        image_thumb_url=image_thumb_url,
        primary_lang=primary_lang,
        countries_tags=countries_tags,
        languages_tags=languages_tags,
        source_completeness_score=completeness_score,
        source_completeness_origin=completeness_origin,
        nutrition_facts=nutrition_result.items,
        ingredients=ingredient_result.items,
        allergens=allergen_result.items,
        allergen_conflicts=allergen_result.conflicts,
        data_quality_errors=tuple(errors),
        data_quality_warnings=tuple(warnings),
        field_states=field_states,
        source_schema_version=schema_version,
        source_language=primary_lang,
        source_last_modified_at=last_modified_at,
        source_warnings_json=source_warnings_json,
        raw_payload_json=raw_payload_json,
        categories_tags=categories_tags,
        normalization_contract_version=norm_contract_version,
        normalization_generation=norm_generation,
        source_snapshot_hash=source_snapshot_hash,
        source_envelope_hash=source_envelope_hash,
        observation_hash_version=nutrition_result.observation_hash_version,
        observation_set_hash=nutrition_result.observation_set_hash,
        nutrition_observations=nutrition_result.observations,
        category_tags_source_summary=category_tags_source_summary,
    )
