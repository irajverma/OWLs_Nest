"""M1-D Stage 1 concurrency primitives, service contracts, and pure lookup helpers."""

from __future__ import annotations

import json
import time
import uuid
from asyncio import Lock
from collections import OrderedDict
from contextlib import asynccontextmanager
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from typing import TYPE_CHECKING, Any, Literal, Protocol

import httpx
from sqlalchemy import delete, select, update
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.orm import selectinload

from app.config import settings
from app.integrations.open_food_facts.exceptions import (
    OFFIntegrationError,
    OFFInvalidBarcodeError,
    OFFMalformedResponseError,
    OFFNonFoodProductError,
    OFFNotFoundError,
    OFFRateLimitError,
    OFFUpstreamError,
)
from app.models import (
    DataProvenanceLog,
    Product,
    ProductAllergen,
    ProductIngredient,
    ProductNutrition,
    ProductSourceRecord,
)
from app.services.barcode import (
    BarcodeValidationError,
    ValidatedBarcode,
    select_off_lookup_barcode,
    validate_barcode,
)
from app.services.normalisation import NormalizationError, normalize_product
from app.services.normalization_types import (
    AllergenConflict,
    AllergenSource,
    AllergenStatus,
    NormalizedAllergenItem,
    NormalizedIngredientItem,
    NormalizedIngredientNode,
    NormalizedNutritionItem,
    NormalizedProduct,
)

if TYPE_CHECKING:
    from collections.abc import AsyncIterator, Callable, Sequence

    from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

    from app.integrations.open_food_facts.client import OFFClient
    from app.integrations.open_food_facts.schemas import OFFFetchedProduct
    from app.services.barcode import BarcodeFormat

LookupCacheStatus = Literal[
    "fresh_hit",
    "cache_miss_fetched",
    "refreshed",
    "stale_fallback",
]
NotFoundReason = Literal["not_found", "non_food"]
SourceRefreshStatus = Literal[
    "in_progress",
    "success",
    "failed_timeout",
    "failed_rate_limit",
    "failed_upstream",
    "failed_malformed",
    "not_found",
    "non_food",
]
SourceRecordStatus = Literal[
    "active",
    "invalidated_not_found",
    "invalidated_non_food",
]
ProvenanceOutcome = Literal[
    "found",
    "found_with_warnings",
    "not_found",
    "non_food",
    "timeout",
    "rate_limited",
    "upstream_error",
    "malformed",
]

_ALLERGEN_STATUS_SORT_ORDER: dict[AllergenStatus, int] = {
    "contains": 0,
    "may_contain": 1,
    "free_from": 2,
    "unknown": 3,
}
_ALLOWED_ALLERGEN_SOURCES = frozenset({"declared", "inferred", "off_tag"})
_MAX_ERROR_DETAIL_LEN = 1000


class _AllergenRecordLike(Protocol):
    allergen_tag: str
    allergen_name: str
    status: str
    source: str


@dataclass(slots=True)
class _LockEntry:
    """Internal waiter-tracked per-key lock entry."""

    lock: Lock
    waiters: int = 0
    last_used: float = 0.0


class KeyedLockRegistry:
    """Bounded process-local asyncio lock registry with safe LRU idle eviction.

    Never evicts keys currently locked or awaited by queued tasks, avoiding
    split-lock races while pruning excess idle entries back toward ``max_entries``.
    """

    def __init__(
        self,
        *,
        max_entries: int = 1024,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        if max_entries <= 0:
            raise ValueError("max_entries must be positive.")
        self._max_entries = max_entries
        self._clock = clock
        self._entries: OrderedDict[str, _LockEntry] = OrderedDict()

    @property
    def max_entries(self) -> int:
        return self._max_entries

    @property
    def entry_count(self) -> int:
        return len(self._entries)

    @property
    def active_count(self) -> int:
        return sum(
            1 for entry in self._entries.values() if entry.waiters > 0 or entry.lock.locked()
        )

    def is_locked(self, key: str) -> bool:
        entry = self._entries.get(key)
        return bool(entry is not None and entry.lock.locked())

    def waiter_count(self, key: str) -> int:
        entry = self._entries.get(key)
        return 0 if entry is None else entry.waiters

    def _evict_idle_entries(self) -> None:
        if len(self._entries) <= self._max_entries:
            return
        for key, entry in list(self._entries.items()):
            if len(self._entries) <= self._max_entries:
                break
            if entry.waiters > 0 or entry.lock.locked():
                continue
            del self._entries[key]

    @asynccontextmanager
    async def acquire(self, key: str) -> AsyncIterator[None]:
        """Acquire the lock for ``key``, tracking waiters safely across cancellation."""
        if not isinstance(key, str) or not key.strip():
            raise ValueError("Lock key must be a non-empty string.")

        self._evict_idle_entries()
        entry = self._entries.get(key)
        if entry is None:
            entry = _LockEntry(lock=Lock(), last_used=self._clock())
            self._entries[key] = entry
        else:
            self._entries.move_to_end(key)

        entry.waiters += 1
        acquired = False
        try:
            await entry.lock.acquire()
            acquired = True
            entry.waiters -= 1
            entry.last_used = self._clock()
            self._entries.move_to_end(key)
            yield
        finally:
            if not acquired:
                entry.waiters -= 1
            else:
                entry.lock.release()
                entry.last_used = self._clock()
            if key in self._entries:
                self._entries.move_to_end(key)
            self._evict_idle_entries()


class ProductLookupError(Exception):
    """Base domain error for M1-D product lookup orchestration."""


class LookupInvalidBarcodeError(ProductLookupError):
    """Raised when the requested barcode fails GS1 validation (`422` in M1-E)."""

    def __init__(self, message: str, *, code: str = "INVALID_BARCODE") -> None:
        super().__init__(message)
        self.code = code


class ProductNotFoundError(ProductLookupError):
    """Raised when no product exists or a cached record was invalidated (`404` in M1-E)."""

    def __init__(
        self,
        message: str,
        *,
        gtin14: str,
        submitted_barcode: str,
        reason: NotFoundReason = "not_found",
    ) -> None:
        super().__init__(message)
        self.gtin14 = gtin14
        self.submitted_barcode = submitted_barcode
        self.reason: NotFoundReason = reason


class ProductUpstreamUnavailableError(ProductLookupError):
    """Raised when OFF fails/rate-limits on miss or invalidated recheck without usable cache."""

    def __init__(
        self,
        message: str,
        *,
        gtin14: str,
        submitted_barcode: str,
        outcome: ProvenanceOutcome,
        retry_after_seconds: int | None = None,
        http_status: int | None = None,
    ) -> None:
        super().__init__(message)
        self.gtin14 = gtin14
        self.submitted_barcode = submitted_barcode
        self.outcome: ProvenanceOutcome = outcome
        self.retry_after_seconds = retry_after_seconds
        self.http_status = http_status


@dataclass(frozen=True, slots=True)
class FailureClassification:
    """Mapped database refresh status, cooldown policy, and provenance outcome."""

    last_refresh_status: SourceRefreshStatus
    provenance_outcome: ProvenanceOutcome
    source_status_override: SourceRecordStatus | None
    sets_cooldown: bool
    retry_after_seconds: int | None = None
    http_status: int | None = None
    error_detail: str = ""
    is_not_found: bool = False
    not_found_reason: NotFoundReason | None = None


@dataclass(frozen=True, slots=True)
class ProductLookupResult:
    """Immutable product snapshot returned by M1-D lookup orchestration to M1-E."""

    gtin14: str
    barcode: str
    barcode_format: BarcodeFormat | None
    product_type: Literal["food"]
    source_name: str
    source_api_version: str
    name: str | None
    brand: str | None
    generic_name: str | None
    quantity_text: str | None
    serving_size_text: str | None
    serving_quantity: Decimal | None
    serving_quantity_unit: str | None
    image_url: str | None
    image_thumb_url: str | None
    primary_lang: str | None
    countries_tags: tuple[str, ...]
    languages_tags: tuple[str, ...]
    source_completeness_score: Decimal | None
    source_completeness_origin: str | None
    nutrition_facts: tuple[NormalizedNutritionItem, ...]
    ingredients: tuple[NormalizedIngredientItem, ...]
    allergens: tuple[NormalizedAllergenItem, ...]
    allergen_conflicts: tuple[AllergenConflict, ...]
    data_quality_errors: tuple[str, ...]
    data_quality_warnings: tuple[str, ...]
    field_states: tuple[tuple[str, str], ...]
    source_product_id: str
    source_schema_version: int | None
    source_language: str | None
    source_last_modified_at: datetime | None
    source_warnings_json: str
    retrieved_at: datetime
    normalized_at: datetime
    expires_at: datetime
    source_status: SourceRecordStatus
    last_refresh_status: SourceRefreshStatus
    freshness_warning: bool
    cache_status: LookupCacheStatus
    stale_reason: str | None = None

    def field_states_dict(self) -> dict[str, str]:
        """Return a fresh mutable dictionary copy of normalized product field states."""
        return dict(self.field_states)

    def source_warnings_list(self) -> list[dict[str, Any]]:
        """Return a fresh mutable list copy of stored source envelope warnings."""
        return json.loads(self.source_warnings_json)


def validate_lookup_barcode(raw_barcode: str) -> ValidatedBarcode:
    """Validate an incoming lookup barcode per D-M1-03 without touching DB or OFF."""
    try:
        return validate_barcode(raw_barcode)
    except BarcodeValidationError as exc:
        raise LookupInvalidBarcodeError(str(exc), code=exc.code) from exc


def reconstruct_allergen_conflicts(
    allergens: Sequence[_AllergenRecordLike],
) -> tuple[AllergenConflict, ...]:
    """Deterministically rebuild AllergenConflict disclosures from allergen records."""
    grouped: dict[str, dict[AllergenStatus, _AllergenRecordLike]] = {}
    for item in allergens:
        status = item.status
        if status not in _ALLERGEN_STATUS_SORT_ORDER:
            raise ValueError(f"Unsupported allergen status {status!r}.")
        typed_status: AllergenStatus = status  # type: ignore[assignment]
        per_status = grouped.setdefault(item.allergen_tag, {})
        if typed_status not in per_status:
            per_status[typed_status] = item

    conflicts: list[AllergenConflict] = []
    for tag in sorted(grouped):
        per_status = grouped[tag]
        if len(per_status) <= 1:
            continue
        ordered_statuses = tuple(
            sorted(per_status.keys(), key=lambda st: _ALLERGEN_STATUS_SORT_ORDER[st])
        )
        ordered_items = [per_status[st] for st in ordered_statuses]
        ordered_sources: list[AllergenSource] = []
        for entry in ordered_items:
            if entry.source not in _ALLOWED_ALLERGEN_SOURCES:
                raise ValueError(f"Unsupported allergen source {entry.source!r}.")
            src: AllergenSource = entry.source  # type: ignore[assignment]
            if src not in ordered_sources:
                ordered_sources.append(src)
        conflicts.append(
            AllergenConflict(
                allergen_tag=tag,
                allergen_name=ordered_items[0].allergen_name,
                statuses=ordered_statuses,
                sources=tuple(ordered_sources),
            )
        )
    return tuple(conflicts)


def classify_provenance_success_outcome(
    fetched: OFFFetchedProduct,
    normalized: NormalizedProduct,
) -> Literal["found", "found_with_warnings"]:
    """Determine append-only DataProvenanceLog outcome for a usable food fetch."""
    if (
        fetched.envelope_status in ("success_with_warnings", "success_with_errors")
        or bool(fetched.source_warnings)
        or bool(normalized.data_quality_warnings)
        or bool(normalized.data_quality_errors)
    ):
        return "found_with_warnings"
    return "found"


def _has_timeout_cause(exc: BaseException) -> bool:
    seen: set[int] = set()
    current: BaseException | None = exc
    while current is not None and id(current) not in seen:
        seen.add(id(current))
        if isinstance(current, (TimeoutError, httpx.TimeoutException)):
            return True
        current = current.__cause__ or current.__context__
    return False


def _truncate_detail(detail: str) -> str:
    cleaned = detail.strip()
    if len(cleaned) <= _MAX_ERROR_DETAIL_LEN:
        return cleaned
    return f"{cleaned[: _MAX_ERROR_DETAIL_LEN - 3]}..."


def classify_off_failure(exc: Exception) -> FailureClassification:
    """Map an expected OFF or normalization exception into DB/provenance semantics."""
    if isinstance(exc, OFFNotFoundError):
        return FailureClassification(
            last_refresh_status="not_found",
            provenance_outcome="not_found",
            source_status_override="invalidated_not_found",
            sets_cooldown=True,
            http_status=exc.http_status,
            error_detail=_truncate_detail(exc.detail),
            is_not_found=True,
            not_found_reason="not_found",
        )

    if isinstance(exc, OFFNonFoodProductError):
        return FailureClassification(
            last_refresh_status="non_food",
            provenance_outcome="non_food",
            source_status_override="invalidated_non_food",
            sets_cooldown=True,
            http_status=exc.http_status,
            error_detail=_truncate_detail(exc.detail),
            is_not_found=True,
            not_found_reason="non_food",
        )

    if isinstance(exc, OFFRateLimitError):
        if exc.is_local_limit:
            detail = (
                f"local_rate_limit (retry_after={exc.retry_after_seconds}s): {exc.detail}"
                if exc.retry_after_seconds is not None
                else f"local_rate_limit: {exc.detail}"
            )
            return FailureClassification(
                last_refresh_status="failed_rate_limit",
                provenance_outcome="rate_limited",
                source_status_override=None,
                sets_cooldown=False,
                retry_after_seconds=exc.retry_after_seconds,
                http_status=exc.http_status,
                error_detail=_truncate_detail(detail),
            )
        return FailureClassification(
            last_refresh_status="failed_rate_limit",
            provenance_outcome="rate_limited",
            source_status_override=None,
            sets_cooldown=True,
            retry_after_seconds=exc.retry_after_seconds,
            http_status=exc.http_status,
            error_detail=_truncate_detail(exc.detail),
        )

    if isinstance(exc, (OFFInvalidBarcodeError, OFFMalformedResponseError)):
        return FailureClassification(
            last_refresh_status="failed_malformed",
            provenance_outcome="malformed",
            source_status_override=None,
            sets_cooldown=True,
            http_status=exc.http_status,
            error_detail=_truncate_detail(exc.detail),
        )

    if isinstance(exc, NormalizationError):
        return FailureClassification(
            last_refresh_status="failed_malformed",
            provenance_outcome="malformed",
            source_status_override=None,
            sets_cooldown=True,
            http_status=None,
            error_detail=_truncate_detail(str(exc)),
        )

    if isinstance(exc, OFFUpstreamError):
        if _has_timeout_cause(exc):
            return FailureClassification(
                last_refresh_status="failed_timeout",
                provenance_outcome="timeout",
                source_status_override=None,
                sets_cooldown=True,
                http_status=exc.http_status,
                error_detail=_truncate_detail(exc.detail),
            )
        return FailureClassification(
            last_refresh_status="failed_upstream",
            provenance_outcome="upstream_error",
            source_status_override=None,
            sets_cooldown=True,
            http_status=exc.http_status,
            error_detail=_truncate_detail(exc.detail),
        )

    raise exc


def build_lookup_result_from_normalized(
    normalized: NormalizedProduct,
    *,
    retrieved_at: datetime,
    normalized_at: datetime,
    expires_at: datetime,
    source_status: SourceRecordStatus,
    last_refresh_status: SourceRefreshStatus,
    freshness_warning: bool,
    cache_status: LookupCacheStatus,
    stale_reason: str | None = None,
) -> ProductLookupResult:
    """Build an immutable ProductLookupResult from a Stage 3 NormalizedProduct bundle."""
    return ProductLookupResult(
        gtin14=normalized.gtin14,
        barcode=normalized.barcode,
        barcode_format=normalized.barcode_format,
        product_type=normalized.product_type,
        source_name=normalized.source_name,
        source_api_version=normalized.source_api_version,
        name=normalized.name,
        brand=normalized.brand,
        generic_name=normalized.generic_name,
        quantity_text=normalized.quantity_text,
        serving_size_text=normalized.serving_size_text,
        serving_quantity=normalized.serving_quantity,
        serving_quantity_unit=normalized.serving_quantity_unit,
        image_url=normalized.image_url,
        image_thumb_url=normalized.image_thumb_url,
        primary_lang=normalized.primary_lang,
        countries_tags=normalized.countries_tags,
        languages_tags=normalized.languages_tags,
        source_completeness_score=normalized.source_completeness_score,
        source_completeness_origin=normalized.source_completeness_origin,
        nutrition_facts=normalized.nutrition_facts,
        ingredients=normalized.ingredients,
        allergens=normalized.allergens,
        allergen_conflicts=normalized.allergen_conflicts,
        data_quality_errors=normalized.data_quality_errors,
        data_quality_warnings=normalized.data_quality_warnings,
        field_states=normalized.field_states,
        source_product_id=normalized.source_product_id,
        source_schema_version=normalized.source_schema_version,
        source_language=normalized.source_language,
        source_last_modified_at=normalized.source_last_modified_at,
        source_warnings_json=normalized.source_warnings_json,
        retrieved_at=retrieved_at,
        normalized_at=normalized_at,
        expires_at=expires_at,
        source_status=source_status,
        last_refresh_status=last_refresh_status,
        freshness_warning=freshness_warning,
        cache_status=cache_status,
        stale_reason=stale_reason,
    )


_SOURCE_NAME = "open_food_facts"
_BARCODE_FORMATS = frozenset({"EAN_8", "UPC_A", "EAN_13", "GTIN_14"})
_STALE_REASON_MAP: dict[str, str] = {
    "in_progress": "refresh_in_progress",
    "failed_timeout": "upstream_timeout",
    "failed_rate_limit": "rate_limited",
    "failed_upstream": "upstream_error",
    "failed_malformed": "malformed_response",
}


def _ensure_utc(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        return dt.replace(tzinfo=UTC)
    return dt.astimezone(UTC)


def _format_stale_reason(last_refresh_status: str) -> str:
    return _STALE_REASON_MAP.get(last_refresh_status, last_refresh_status)


def _deserialize_decimal_opt(raw_val: Any) -> Decimal | None:
    if raw_val is None:
        return None
    return Decimal(str(raw_val))


def _deserialize_ingredient_nodes(
    raw_items: list[dict[str, Any]] | None,
) -> tuple[NormalizedIngredientNode, ...] | None:
    if raw_items is None:
        return None
    nodes: list[NormalizedIngredientNode] = []
    for raw_node in raw_items:
        raw_pct = raw_node.get("raw_percentages")
        raw_percentages: tuple[tuple[str, str], ...] = ()
        if isinstance(raw_pct, dict):
            raw_percentages = tuple(sorted((str(k), str(v)) for k, v in raw_pct.items()))
        sub_raw = raw_node.get("sub_ingredients")
        sub_nodes = _deserialize_ingredient_nodes(sub_raw) if isinstance(sub_raw, list) else ()
        nodes.append(
            NormalizedIngredientNode(
                position=int(raw_node["position"]),
                id=raw_node.get("id"),
                text=raw_node.get("text"),
                percent=_deserialize_decimal_opt(raw_node.get("percent")),
                percent_estimate=_deserialize_decimal_opt(raw_node.get("percent_estimate")),
                percent_min=_deserialize_decimal_opt(raw_node.get("percent_min")),
                percent_max=_deserialize_decimal_opt(raw_node.get("percent_max")),
                raw_percentages=raw_percentages,
                vegan=raw_node.get("vegan"),
                vegetarian=raw_node.get("vegetarian"),
                from_palm_oil=raw_node.get("from_palm_oil"),
                sub_ingredients=() if sub_nodes is None else sub_nodes,
            )
        )
    return tuple(nodes)


def build_lookup_result_from_models(
    product: Product,
    source_record: ProductSourceRecord,
    *,
    freshness_warning: bool,
    cache_status: LookupCacheStatus,
    stale_reason: str | None = None,
) -> ProductLookupResult:
    """Reconstruct an immutable ProductLookupResult from persisted PostgreSQL ORM entities."""
    barcode_format: BarcodeFormat | None = None
    if product.barcode_format in _BARCODE_FORMATS:
        barcode_format = product.barcode_format  # type: ignore[assignment]

    sorted_nutrition = sorted(
        product.nutrition_facts,
        key=lambda row: (row.basis, row.nutrient_key),
    )
    nutrition_items = tuple(
        NormalizedNutritionItem(
            nutrient_key=row.nutrient_key,
            basis=row.basis,  # type: ignore[arg-type]
            value_numeric=row.value_numeric,
            unit=row.unit,
            data_state=row.data_state,  # type: ignore[arg-type]
            value_origin=row.value_origin,  # type: ignore[arg-type]
            source_name=row.source_name,
            raw_value_text=row.raw_value_text,
            raw_unit=row.raw_unit,
            notes=row.notes,
        )
        for row in sorted_nutrition
    )

    sorted_ingredients = sorted(product.ingredients, key=lambda row: row.language)
    ingredient_items = tuple(
        NormalizedIngredientItem(
            language=row.language,
            raw_text=row.raw_text,
            parsed_items=_deserialize_ingredient_nodes(row.parsed_items),
            parse_status=row.parse_status,  # type: ignore[arg-type]
            source_name=row.source_name,
        )
        for row in sorted_ingredients
    )

    sorted_allergens = sorted(
        product.allergens,
        key=lambda row: (
            row.allergen_tag,
            _ALLERGEN_STATUS_SORT_ORDER.get(row.status, 99),  # type: ignore[arg-type]
        ),
    )
    allergen_items = tuple(
        NormalizedAllergenItem(
            allergen_tag=row.allergen_tag,
            allergen_name=row.allergen_name,
            status=row.status,  # type: ignore[arg-type]
            source=row.source,  # type: ignore[arg-type]
            raw_tag=row.raw_tag,
        )
        for row in sorted_allergens
    )
    conflicts = reconstruct_allergen_conflicts(allergen_items)

    source_warnings_json = json.dumps(
        source_record.source_warnings,
        sort_keys=True,
        separators=(",", ":"),
        allow_nan=False,
    )
    field_states = tuple(sorted((str(k), str(v)) for k, v in product.field_states.items()))

    return ProductLookupResult(
        gtin14=product.gtin14,
        barcode=product.barcode,
        barcode_format=barcode_format,
        product_type="food",
        source_name=source_record.source_name,
        source_api_version=source_record.source_api_version,
        name=product.name,
        brand=product.brand,
        generic_name=product.generic_name,
        quantity_text=product.quantity_text,
        serving_size_text=product.serving_size_text,
        serving_quantity=product.serving_quantity,
        serving_quantity_unit=product.serving_quantity_unit,
        image_url=product.image_url,
        image_thumb_url=product.image_thumb_url,
        primary_lang=product.primary_lang,
        countries_tags=tuple(product.countries_tags),
        languages_tags=tuple(product.languages_tags),
        source_completeness_score=product.source_completeness_score,
        source_completeness_origin=product.source_completeness_origin,
        nutrition_facts=nutrition_items,
        ingredients=ingredient_items,
        allergens=allergen_items,
        allergen_conflicts=conflicts,
        data_quality_errors=tuple(product.data_quality_errors),
        data_quality_warnings=tuple(product.data_quality_warnings),
        field_states=field_states,
        source_product_id=source_record.source_product_id,
        source_schema_version=source_record.source_schema_version,
        source_language=source_record.source_language,
        source_last_modified_at=source_record.source_last_modified_at,
        source_warnings_json=source_warnings_json,
        retrieved_at=_ensure_utc(source_record.retrieved_at),
        normalized_at=_ensure_utc(source_record.normalized_at),
        expires_at=_ensure_utc(source_record.expires_at),
        source_status=source_record.source_status,  # type: ignore[arg-type]
        last_refresh_status=source_record.last_refresh_status,  # type: ignore[arg-type]
        freshness_warning=freshness_warning,
        cache_status=cache_status,
        stale_reason=stale_reason,
    )


@dataclass(frozen=True, slots=True)
class _ClaimedRefresh:
    record_id: uuid.UUID
    product_id: uuid.UUID
    source_product_id: str
    prior_source_status: SourceRecordStatus


class ProductLookupService:
    """Cache-first, single-process concurrency-safe product lookup orchestrator."""

    def __init__(
        self,
        *,
        session_factory: async_sessionmaker[AsyncSession],
        off_client: OFFClient,
        lock_registry: KeyedLockRegistry | None = None,
        cache_ttl: timedelta | None = None,
        refresh_lease: timedelta | None = None,
        failure_cooldown: timedelta | None = None,
        now_fn: Callable[[], datetime] | None = None,
    ) -> None:
        self._session_factory = session_factory
        self._off_client = off_client
        self._lock_registry = lock_registry or KeyedLockRegistry(
            max_entries=settings.lookup_lock_max_entries
        )
        self._cache_ttl = (
            timedelta(days=settings.product_cache_ttl_days) if cache_ttl is None else cache_ttl
        )
        self._refresh_lease = (
            timedelta(seconds=settings.refresh_lease_seconds)
            if refresh_lease is None
            else refresh_lease
        )
        self._failure_cooldown = (
            timedelta(minutes=settings.refresh_failure_cooldown_minutes)
            if failure_cooldown is None
            else failure_cooldown
        )
        if self._cache_ttl <= timedelta(0):
            raise ValueError("cache_ttl must be positive.")
        if self._refresh_lease <= timedelta(0):
            raise ValueError("refresh_lease must be positive.")
        if self._failure_cooldown <= timedelta(0):
            raise ValueError("failure_cooldown must be positive.")
        self._now_fn = now_fn or (lambda: datetime.now(UTC))

    def _current_time(self) -> datetime:
        return _ensure_utc(self._now_fn())

    async def _load_product_with_source(
        self,
        session: AsyncSession,
        gtin14: str,
        *,
        include_children: bool,
    ) -> tuple[Product | None, ProductSourceRecord | None]:
        stmt = (
            select(Product)
            .where(Product.gtin14 == gtin14)
            .execution_options(populate_existing=True)
        )
        if include_children:
            stmt = stmt.options(
                selectinload(Product.nutrition_facts),
                selectinload(Product.ingredients),
                selectinload(Product.allergens),
            )
        product = await session.scalar(stmt)
        if product is None:
            return None, None
        source_record = await session.scalar(
            select(ProductSourceRecord)
            .where(
                ProductSourceRecord.product_id == product.id,
                ProductSourceRecord.source_name == _SOURCE_NAME,
            )
            .execution_options(populate_existing=True)
        )
        return product, source_record

    async def _attempt_refresh_claim(
        self,
        session: AsyncSession,
        *,
        product_id: uuid.UUID,
        claim_id: uuid.UUID,
        now: datetime,
    ) -> _ClaimedRefresh | None:
        lease_cutoff = now - self._refresh_lease
        cooldown_cutoff = now - self._failure_cooldown
        claim_stmt = (
            update(ProductSourceRecord)
            .where(
                ProductSourceRecord.product_id == product_id,
                ProductSourceRecord.source_name == _SOURCE_NAME,
                (ProductSourceRecord.source_status != "active")
                | (ProductSourceRecord.expires_at <= now),
                (ProductSourceRecord.last_refresh_status != "in_progress")
                | (ProductSourceRecord.last_refresh_attempt_at.is_(None))
                | (ProductSourceRecord.last_refresh_attempt_at <= lease_cutoff),
                ProductSourceRecord.last_refresh_status.in_(("success", "in_progress"))
                | (ProductSourceRecord.last_refresh_attempt_at.is_(None))
                | (ProductSourceRecord.last_refresh_attempt_at <= cooldown_cutoff),
            )
            .values(
                last_refresh_status="in_progress",
                last_refresh_attempt_at=now,
                refresh_claim_id=claim_id,
                updated_at=now,
            )
            .returning(
                ProductSourceRecord.id,
                ProductSourceRecord.product_id,
                ProductSourceRecord.source_product_id,
                ProductSourceRecord.source_status,
            )
        )
        row = (await session.execute(claim_stmt)).first()
        if row is None:
            return None
        return _ClaimedRefresh(
            record_id=row.id,
            product_id=row.product_id,
            source_product_id=row.source_product_id,
            prior_source_status=row.source_status,
        )

    async def _replace_product_children(
        self,
        session: AsyncSession,
        *,
        product_id: uuid.UUID,
        normalized: NormalizedProduct,
        now: datetime,
    ) -> None:
        # Strict delete-before-insert order prevents transient unique collisions on uq_product_*.
        await session.execute(
            delete(ProductNutrition).where(ProductNutrition.product_id == product_id)
        )
        await session.execute(
            delete(ProductIngredient).where(ProductIngredient.product_id == product_id)
        )
        await session.execute(
            delete(ProductAllergen).where(ProductAllergen.product_id == product_id)
        )
        await session.flush()

        session.add_all(
            [
                ProductNutrition(
                    product_id=product_id,
                    nutrient_key=item.nutrient_key,
                    basis=item.basis,
                    value_numeric=item.value_numeric,
                    unit=item.unit,
                    data_state=item.data_state,
                    value_origin=item.value_origin,
                    source_name=item.source_name,
                    raw_value_text=item.raw_value_text,
                    raw_unit=item.raw_unit,
                    notes=item.notes,
                    created_at=now,
                    updated_at=now,
                )
                for item in normalized.nutrition_facts
            ]
        )
        session.add_all(
            [
                ProductIngredient(
                    product_id=product_id,
                    language=item.language,
                    raw_text=item.raw_text,
                    parsed_items=item.parsed_items_to_json(),
                    parse_status=item.parse_status,
                    source_name=item.source_name,
                    created_at=now,
                    updated_at=now,
                )
                for item in normalized.ingredients
            ]
        )
        session.add_all(
            [
                ProductAllergen(
                    product_id=product_id,
                    allergen_tag=item.allergen_tag,
                    allergen_name=item.allergen_name,
                    status=item.status,
                    source=item.source,
                    raw_tag=item.raw_tag,
                    created_at=now,
                    updated_at=now,
                )
                for item in normalized.allergens
            ]
        )

    async def _append_provenance_log(
        self,
        session: AsyncSession,
        *,
        product_id: uuid.UUID | None,
        submitted_barcode: str,
        gtin14: str,
        outcome: ProvenanceOutcome,
        http_status: int | None,
        response_ms: int | None,
        error_detail: str | None,
        fetched_at: datetime,
    ) -> None:
        session.add(
            DataProvenanceLog(
                product_id=product_id,
                barcode=submitted_barcode,
                gtin14=gtin14,
                source_name=_SOURCE_NAME,
                outcome=outcome,
                http_status=http_status,
                response_ms=response_ms,
                error_detail=error_detail,
                fetched_at=fetched_at,
            )
        )

    async def _record_isolated_provenance_log(
        self,
        *,
        product_id: uuid.UUID | None,
        submitted_barcode: str,
        gtin14: str,
        outcome: ProvenanceOutcome,
        http_status: int | None,
        response_ms: int | None,
        error_detail: str | None,
        fetched_at: datetime,
    ) -> None:
        async with self._session_factory() as session, session.begin():
            await self._append_provenance_log(
                session,
                product_id=product_id,
                submitted_barcode=submitted_barcode,
                gtin14=gtin14,
                outcome=outcome,
                http_status=http_status,
                response_ms=response_ms,
                error_detail=error_detail,
                fetched_at=fetched_at,
            )

    async def _fetch_and_normalize(
        self,
        *,
        lookup_barcode: str,
        validated: ValidatedBarcode,
    ) -> tuple[OFFFetchedProduct, NormalizedProduct, Literal["found", "found_with_warnings"]]:
        fetched = await self._off_client.fetch_product(
            lookup_barcode=lookup_barcode,
            expected_gtin14=validated.gtin14,
        )
        normalized = normalize_product(fetched, validated_barcode=validated)
        outcome = classify_provenance_success_outcome(fetched, normalized)
        return fetched, normalized, outcome

    def _result_from_loaded_bundle(
        self,
        *,
        product: Product,
        source_record: ProductSourceRecord,
        validated: ValidatedBarcode,
        now: datetime,
    ) -> ProductLookupResult:
        if source_record.source_status == "active":
            is_fresh = now < _ensure_utc(source_record.expires_at)
            if is_fresh:
                return build_lookup_result_from_models(
                    product,
                    source_record,
                    freshness_warning=False,
                    cache_status="fresh_hit",
                    stale_reason=None,
                )
            return build_lookup_result_from_models(
                product,
                source_record,
                freshness_warning=True,
                cache_status="stale_fallback",
                stale_reason=_format_stale_reason(source_record.last_refresh_status),
            )
        reason: NotFoundReason = (
            "non_food" if source_record.source_status == "invalidated_non_food" else "not_found"
        )
        raise ProductNotFoundError(
            f"Cached product for GTIN-14 {validated.gtin14} is {source_record.source_status}.",
            gtin14=validated.gtin14,
            submitted_barcode=validated.submitted,
            reason=reason,
        )

    async def _persist_cache_miss_success(
        self,
        *,
        fetched: OFFFetchedProduct,
        normalized: NormalizedProduct,
        outcome: Literal["found", "found_with_warnings"],
        validated: ValidatedBarcode,
        now: datetime,
    ) -> ProductLookupResult:
        expires_at = now + self._cache_ttl
        field_states_dict = normalized.field_states_dict()
        source_warnings_list = normalized.source_warnings_list()
        raw_payload_dict = normalized.raw_payload_dict()

        async with self._session_factory() as session, session.begin():
            product_stmt = (
                pg_insert(Product)
                .values(
                    gtin14=normalized.gtin14,
                    barcode=normalized.barcode,
                    barcode_format=normalized.barcode_format,
                    product_type=normalized.product_type,
                    name=normalized.name,
                    brand=normalized.brand,
                    generic_name=normalized.generic_name,
                    quantity_text=normalized.quantity_text,
                    serving_size_text=normalized.serving_size_text,
                    serving_quantity=normalized.serving_quantity,
                    serving_quantity_unit=normalized.serving_quantity_unit,
                    image_url=normalized.image_url,
                    image_thumb_url=normalized.image_thumb_url,
                    primary_lang=normalized.primary_lang,
                    countries_tags=list(normalized.countries_tags),
                    languages_tags=list(normalized.languages_tags),
                    source_completeness_score=normalized.source_completeness_score,
                    source_completeness_origin=normalized.source_completeness_origin,
                    data_quality_errors=list(normalized.data_quality_errors),
                    data_quality_warnings=list(normalized.data_quality_warnings),
                    field_states=field_states_dict,
                    created_at=now,
                    updated_at=now,
                )
                .on_conflict_do_update(
                    constraint="uq_products_gtin14",
                    set_={
                        "barcode": normalized.barcode,
                        "barcode_format": normalized.barcode_format,
                        "product_type": normalized.product_type,
                        "name": normalized.name,
                        "brand": normalized.brand,
                        "generic_name": normalized.generic_name,
                        "quantity_text": normalized.quantity_text,
                        "serving_size_text": normalized.serving_size_text,
                        "serving_quantity": normalized.serving_quantity,
                        "serving_quantity_unit": normalized.serving_quantity_unit,
                        "image_url": normalized.image_url,
                        "image_thumb_url": normalized.image_thumb_url,
                        "primary_lang": normalized.primary_lang,
                        "countries_tags": list(normalized.countries_tags),
                        "languages_tags": list(normalized.languages_tags),
                        "source_completeness_score": normalized.source_completeness_score,
                        "source_completeness_origin": normalized.source_completeness_origin,
                        "data_quality_errors": list(normalized.data_quality_errors),
                        "data_quality_warnings": list(normalized.data_quality_warnings),
                        "field_states": field_states_dict,
                        "updated_at": now,
                    },
                )
                .returning(Product.id)
            )
            product_id = (await session.execute(product_stmt)).scalar_one()

            await self._replace_product_children(
                session,
                product_id=product_id,
                normalized=normalized,
                now=now,
            )

            source_stmt = (
                pg_insert(ProductSourceRecord)
                .values(
                    product_id=product_id,
                    source_name=normalized.source_name,
                    source_product_id=normalized.source_product_id,
                    source_api_version=normalized.source_api_version,
                    source_schema_version=normalized.source_schema_version,
                    source_language=normalized.source_language,
                    source_last_modified_at=normalized.source_last_modified_at,
                    source_status="active",
                    source_warnings=source_warnings_list,
                    retrieved_at=now,
                    normalized_at=now,
                    expires_at=expires_at,
                    last_refresh_attempt_at=now,
                    last_refresh_status="success",
                    refresh_claim_id=None,
                    raw_payload=raw_payload_dict,
                    created_at=now,
                    updated_at=now,
                )
                .on_conflict_do_update(
                    constraint="uq_source_record_product_source",
                    set_={
                        "source_product_id": normalized.source_product_id,
                        "source_api_version": normalized.source_api_version,
                        "source_schema_version": normalized.source_schema_version,
                        "source_language": normalized.source_language,
                        "source_last_modified_at": normalized.source_last_modified_at,
                        "source_status": "active",
                        "source_warnings": source_warnings_list,
                        "retrieved_at": now,
                        "normalized_at": now,
                        "expires_at": expires_at,
                        "last_refresh_attempt_at": now,
                        "last_refresh_status": "success",
                        "refresh_claim_id": None,
                        "raw_payload": raw_payload_dict,
                        "updated_at": now,
                    },
                )
            )
            await session.execute(source_stmt)

            await self._append_provenance_log(
                session,
                product_id=product_id,
                submitted_barcode=validated.submitted,
                gtin14=validated.gtin14,
                outcome=outcome,
                http_status=fetched.http_status,
                response_ms=fetched.elapsed_ms,
                error_detail=None,
                fetched_at=now,
            )

        return build_lookup_result_from_normalized(
            normalized,
            retrieved_at=now,
            normalized_at=now,
            expires_at=expires_at,
            source_status="active",
            last_refresh_status="success",
            freshness_warning=False,
            cache_status="cache_miss_fetched",
        )

    async def _persist_fenced_refresh_success(
        self,
        *,
        claim: _ClaimedRefresh,
        claim_id: uuid.UUID,
        fetched: OFFFetchedProduct,
        normalized: NormalizedProduct,
        outcome: Literal["found", "found_with_warnings"],
        validated: ValidatedBarcode,
        now: datetime,
    ) -> ProductLookupResult:
        expires_at = now + self._cache_ttl
        field_states_dict = normalized.field_states_dict()
        source_warnings_list = normalized.source_warnings_list()
        raw_payload_dict = normalized.raw_payload_dict()
        fenced_out = False

        async with self._session_factory() as session, session.begin():
            fenced_source_stmt = (
                update(ProductSourceRecord)
                .where(
                    ProductSourceRecord.id == claim.record_id,
                    ProductSourceRecord.refresh_claim_id == claim_id,
                )
                .values(
                    source_product_id=normalized.source_product_id,
                    source_api_version=normalized.source_api_version,
                    source_schema_version=normalized.source_schema_version,
                    source_language=normalized.source_language,
                    source_last_modified_at=normalized.source_last_modified_at,
                    source_status="active",
                    source_warnings=source_warnings_list,
                    retrieved_at=now,
                    normalized_at=now,
                    expires_at=expires_at,
                    last_refresh_attempt_at=now,
                    last_refresh_status="success",
                    refresh_claim_id=None,
                    raw_payload=raw_payload_dict,
                    updated_at=now,
                )
                .returning(ProductSourceRecord.product_id)
            )
            matched_product_id = (await session.execute(fenced_source_stmt)).scalar_one_or_none()
            if matched_product_id is None:
                fenced_out = True
            else:
                await session.execute(
                    update(Product)
                    .where(Product.id == matched_product_id)
                    .values(
                        barcode=normalized.barcode,
                        barcode_format=normalized.barcode_format,
                        product_type=normalized.product_type,
                        name=normalized.name,
                        brand=normalized.brand,
                        generic_name=normalized.generic_name,
                        quantity_text=normalized.quantity_text,
                        serving_size_text=normalized.serving_size_text,
                        serving_quantity=normalized.serving_quantity,
                        serving_quantity_unit=normalized.serving_quantity_unit,
                        image_url=normalized.image_url,
                        image_thumb_url=normalized.image_thumb_url,
                        primary_lang=normalized.primary_lang,
                        countries_tags=list(normalized.countries_tags),
                        languages_tags=list(normalized.languages_tags),
                        source_completeness_score=normalized.source_completeness_score,
                        source_completeness_origin=normalized.source_completeness_origin,
                        data_quality_errors=list(normalized.data_quality_errors),
                        data_quality_warnings=list(normalized.data_quality_warnings),
                        field_states=field_states_dict,
                        updated_at=now,
                    )
                )
                await self._replace_product_children(
                    session,
                    product_id=matched_product_id,
                    normalized=normalized,
                    now=now,
                )
                await self._append_provenance_log(
                    session,
                    product_id=matched_product_id,
                    submitted_barcode=validated.submitted,
                    gtin14=validated.gtin14,
                    outcome=outcome,
                    http_status=fetched.http_status,
                    response_ms=fetched.elapsed_ms,
                    error_detail=None,
                    fetched_at=now,
                )

        if not fenced_out:
            return build_lookup_result_from_normalized(
                normalized,
                retrieved_at=now,
                normalized_at=now,
                expires_at=expires_at,
                source_status="active",
                last_refresh_status="success",
                freshness_warning=False,
                cache_status="refreshed",
            )

        await self._record_isolated_provenance_log(
            product_id=claim.product_id,
            submitted_barcode=validated.submitted,
            gtin14=validated.gtin14,
            outcome=outcome,
            http_status=fetched.http_status,
            response_ms=fetched.elapsed_ms,
            error_detail=None,
            fetched_at=now,
        )
        return await self._serve_after_fenced_loss(validated=validated, now=now)

    async def _persist_fenced_refresh_failure(
        self,
        *,
        claim: _ClaimedRefresh,
        claim_id: uuid.UUID,
        classification: FailureClassification,
        validated: ValidatedBarcode,
        response_ms: int,
        now: datetime,
    ) -> ProductLookupResult:
        new_source_status = classification.source_status_override or claim.prior_source_status
        new_attempt_at = now if classification.sets_cooldown else None
        fenced_out = False
        loaded_result: ProductLookupResult | None = None

        async with self._session_factory() as session, session.begin():
            fenced_stmt = (
                update(ProductSourceRecord)
                .where(
                    ProductSourceRecord.id == claim.record_id,
                    ProductSourceRecord.refresh_claim_id == claim_id,
                )
                .values(
                    source_status=new_source_status,
                    last_refresh_status=classification.last_refresh_status,
                    refresh_claim_id=None,
                    last_refresh_attempt_at=new_attempt_at,
                    updated_at=now,
                )
                .returning(ProductSourceRecord.product_id)
            )
            matched_product_id = (await session.execute(fenced_stmt)).scalar_one_or_none()
            if matched_product_id is None:
                fenced_out = True
            else:
                await self._append_provenance_log(
                    session,
                    product_id=matched_product_id,
                    submitted_barcode=validated.submitted,
                    gtin14=validated.gtin14,
                    outcome=classification.provenance_outcome,
                    http_status=classification.http_status,
                    response_ms=response_ms,
                    error_detail=classification.error_detail,
                    fetched_at=now,
                )
                if not classification.is_not_found and claim.prior_source_status == "active":
                    product, source_record = await self._load_product_with_source(
                        session,
                        validated.gtin14,
                        include_children=True,
                    )
                    if product is not None and source_record is not None:
                        loaded_result = build_lookup_result_from_models(
                            product,
                            source_record,
                            freshness_warning=True,
                            cache_status="stale_fallback",
                            stale_reason=_format_stale_reason(classification.last_refresh_status),
                        )

        if fenced_out:
            await self._record_isolated_provenance_log(
                product_id=claim.product_id,
                submitted_barcode=validated.submitted,
                gtin14=validated.gtin14,
                outcome=classification.provenance_outcome,
                http_status=classification.http_status,
                response_ms=response_ms,
                error_detail=classification.error_detail,
                fetched_at=now,
            )
            return await self._serve_after_fenced_loss(validated=validated, now=now)

        if classification.is_not_found:
            assert classification.not_found_reason is not None
            raise ProductNotFoundError(
                f"Open Food Facts confirmed {classification.not_found_reason} for "
                f"GTIN-14 {validated.gtin14}.",
                gtin14=validated.gtin14,
                submitted_barcode=validated.submitted,
                reason=classification.not_found_reason,
            )

        if loaded_result is not None:
            return loaded_result

        raise ProductUpstreamUnavailableError(
            f"Unable to reverify previously invalidated product GTIN-14 {validated.gtin14}: "
            f"{classification.error_detail}",
            gtin14=validated.gtin14,
            submitted_barcode=validated.submitted,
            outcome=classification.provenance_outcome,
            retry_after_seconds=classification.retry_after_seconds,
            http_status=classification.http_status,
        )

    async def _serve_after_fenced_loss(
        self,
        *,
        validated: ValidatedBarcode,
        now: datetime,
    ) -> ProductLookupResult:
        async with self._session_factory() as session:
            product, source_record = await self._load_product_with_source(
                session,
                validated.gtin14,
                include_children=True,
            )
        if product is None or source_record is None:
            raise ProductNotFoundError(
                f"Product GTIN-14 {validated.gtin14} is unavailable after claim supersession.",
                gtin14=validated.gtin14,
                submitted_barcode=validated.submitted,
                reason="not_found",
            )
        return self._result_from_loaded_bundle(
            product=product,
            source_record=source_record,
            validated=validated,
            now=now,
        )

    async def lookup(self, raw_barcode: str) -> ProductLookupResult:
        """Look up a food product by raw barcode with cache-first, fenced OFF orchestration."""
        validated = validate_lookup_barcode(raw_barcode)
        now = self._current_time()

        async with self._session_factory() as session:
            product, source_record = await self._load_product_with_source(
                session,
                validated.gtin14,
                include_children=False,
            )
            if (
                product is not None
                and source_record is not None
                and source_record.source_status == "active"
                and now < _ensure_utc(source_record.expires_at)
            ):
                loaded_product, loaded_source = await self._load_product_with_source(
                    session,
                    validated.gtin14,
                    include_children=True,
                )
                assert loaded_product is not None and loaded_source is not None
                return build_lookup_result_from_models(
                    loaded_product,
                    loaded_source,
                    freshness_warning=False,
                    cache_status="fresh_hit",
                )

        claim: _ClaimedRefresh | None = None
        claim_id: uuid.UUID | None = None

        async with self._lock_registry.acquire(validated.gtin14):
            now = self._current_time()
            async with self._session_factory() as session, session.begin():
                product, source_record = await self._load_product_with_source(
                    session,
                    validated.gtin14,
                    include_children=False,
                )
                if product is not None and source_record is not None:
                    if source_record.source_status == "active" and now < _ensure_utc(
                        source_record.expires_at
                    ):
                        loaded_product, loaded_source = await self._load_product_with_source(
                            session,
                            validated.gtin14,
                            include_children=True,
                        )
                        assert loaded_product is not None and loaded_source is not None
                        return build_lookup_result_from_models(
                            loaded_product,
                            loaded_source,
                            freshness_warning=False,
                            cache_status="fresh_hit",
                        )

                    claim_id = uuid.uuid4()
                    claim = await self._attempt_refresh_claim(
                        session,
                        product_id=product.id,
                        claim_id=claim_id,
                        now=now,
                    )
                    if claim is None:
                        loaded_product, loaded_source = await self._load_product_with_source(
                            session,
                            validated.gtin14,
                            include_children=True,
                        )
                        assert loaded_product is not None and loaded_source is not None
                        return self._result_from_loaded_bundle(
                            product=loaded_product,
                            source_record=loaded_source,
                            validated=validated,
                            now=now,
                        )
                    existing_product_id: uuid.UUID | None = product.id
                else:
                    existing_product_id = None if product is None else product.id

            if claim is None:
                # Pure cache miss (or product without source_record): hold per-GTIN lock across
                # OFF fetch and persistence to coalesce concurrent cache misses.
                lookup_barcode = select_off_lookup_barcode(validated, None)
                started = time.monotonic()
                try:
                    fetched, normalized, outcome = await self._fetch_and_normalize(
                        lookup_barcode=lookup_barcode,
                        validated=validated,
                    )
                except (OFFIntegrationError, NormalizationError) as exc:
                    classification = classify_off_failure(exc)
                    elapsed_ms = max(0, round((time.monotonic() - started) * 1000))
                    attempt_at = self._current_time()
                    await self._record_isolated_provenance_log(
                        product_id=existing_product_id,
                        submitted_barcode=validated.submitted,
                        gtin14=validated.gtin14,
                        outcome=classification.provenance_outcome,
                        http_status=classification.http_status,
                        response_ms=elapsed_ms,
                        error_detail=classification.error_detail,
                        fetched_at=attempt_at,
                    )
                    if classification.is_not_found:
                        assert classification.not_found_reason is not None
                        raise ProductNotFoundError(
                            f"Open Food Facts returned {classification.not_found_reason} for "
                            f"GTIN-14 {validated.gtin14}.",
                            gtin14=validated.gtin14,
                            submitted_barcode=validated.submitted,
                            reason=classification.not_found_reason,
                        ) from exc
                    raise ProductUpstreamUnavailableError(
                        f"Open Food Facts lookup failed for GTIN-14 {validated.gtin14}: "
                        f"{classification.error_detail}",
                        gtin14=validated.gtin14,
                        submitted_barcode=validated.submitted,
                        outcome=classification.provenance_outcome,
                        retry_after_seconds=classification.retry_after_seconds,
                        http_status=classification.http_status,
                    ) from exc

                completed_at = self._current_time()
                return await self._persist_cache_miss_success(
                    fetched=fetched,
                    normalized=normalized,
                    outcome=outcome,
                    validated=validated,
                    now=completed_at,
                )

        # Option B: lock released before OFF HTTP call for stale / invalidated refresh claims.
        assert claim is not None and claim_id is not None
        lookup_barcode = select_off_lookup_barcode(validated, claim.source_product_id)
        started = time.monotonic()
        try:
            fetched, normalized, outcome = await self._fetch_and_normalize(
                lookup_barcode=lookup_barcode,
                validated=validated,
            )
        except (OFFIntegrationError, NormalizationError) as exc:
            classification = classify_off_failure(exc)
            elapsed_ms = max(0, round((time.monotonic() - started) * 1000))
            completed_at = self._current_time()
            return await self._persist_fenced_refresh_failure(
                claim=claim,
                claim_id=claim_id,
                classification=classification,
                validated=validated,
                response_ms=elapsed_ms,
                now=completed_at,
            )

        completed_at = self._current_time()
        return await self._persist_fenced_refresh_success(
            claim=claim,
            claim_id=claim_id,
            fetched=fetched,
            normalized=normalized,
            outcome=outcome,
            validated=validated,
            now=completed_at,
        )
