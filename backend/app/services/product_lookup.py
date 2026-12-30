"""M1-D Stage 1 concurrency primitives, service contracts, and pure lookup helpers."""

from __future__ import annotations

import json
import logging
import time
import uuid
from asyncio import Lock
from collections import OrderedDict
from collections.abc import Mapping
from contextlib import asynccontextmanager
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from typing import TYPE_CHECKING, Any, Literal, Protocol

import httpx
from sqlalchemy import DateTime, Text, and_, cast, delete, func, literal, select, update
from sqlalchemy import inspect as sa_inspect
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.exc import DBAPIError
from sqlalchemy.orm import defer, joinedload, selectinload

from app.config import settings
from app.integrations.open_food_facts.bounded_json import (
    CanonicalSerializationError,
    compute_observation_set_hash,
    compute_source_snapshot_hash,
    dumps_exact_json,
    parse_bounded_json_text,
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
from app.integrations.open_food_facts.mapper import (
    map_off_product_response,
    map_off_v36_product_response,
)
from app.models import (
    DataProvenanceLog,
    Product,
    ProductAllergen,
    ProductIngredient,
    ProductNutrition,
    ProductNutritionObservation,
    ProductSourceRecord,
    ScoringResultRecord,
)
from app.services.barcode import (
    BarcodeValidationError,
    ValidatedBarcode,
    select_off_lookup_barcode,
    validate_barcode,
)
from app.services.normalisation import NormalizationError, normalize_product
from app.services.normalization_types import (
    CONTRACT_REGISTRY,
    AllergenConflict,
    AllergenSource,
    AllergenStatus,
    NormalizedAllergenItem,
    NormalizedIngredientItem,
    NormalizedIngredientNode,
    NormalizedNutritionItem,
    NormalizedProduct,
    resolve_normalization_contract,
)
from app.services.observability import emit_operational_event
from app.services.scoring.ai_evaluation_store import (
    _extract_cached_proposal,
    lookup_cached_ai_evaluation,
    persist_ai_fallback_outcome,
)
from app.services.scoring.ai_fallback import (
    AI_CATEGORY_RESOLUTION_PUBLIC_EXPLANATION,
    AI_METHODOLOGY_VERSION_V1,
    AI_PROMPT_VERSION_V1,
    check_pre_ai_eligibility,
    evaluate_with_ai_fallback,
    sanitize_product_input_for_ai,
)
from app.services.scoring.dispatcher import (
    SourceScoringEvaluation,
    SourceScoringEvaluationV3,
    evaluate_score_for_source,
    normalized_from_persisted_models,
    verify_persisted_scoring_snapshot,
)
from app.services.scoring.types import (
    ScoringObservationIntegrityError,
    ScoringResultV3,
    ScoringSerializationError,
    UnsupportedScoringSourceError,
)

if TYPE_CHECKING:
    from collections.abc import AsyncIterator, Callable, Sequence

    from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

    from app.integrations.open_food_facts.client import OFFClient
    from app.integrations.open_food_facts.schemas import OFFFetchedProduct
    from app.services.barcode import BarcodeFormat
    from app.services.scoring.ai_client import AIFallbackClient

logger = logging.getLogger(__name__)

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
P2ConflictOutcome = Literal[
    "p2_malformed",
    "p2_b_replay_verified",
    "p2_c_cas_replace",
    "p2_d_blocked",
]
P3BranchOutcome = Literal[
    "a1_new_revision",
    "a2a_contract_upgrade",
    "a2b_observation_backfill",
    "a_renewal",
    "branch_c_fenced",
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


class MalformedClaimStateError(ProductLookupError):
    """Raised fail-closed when a source record violates claim-state or contract invariants."""

    def __init__(
        self,
        message: str,
        *,
        gtin14: str | None = None,
        record_id: uuid.UUID | None = None,
    ) -> None:
        super().__init__(message)
        self.gtin14 = gtin14
        self.record_id = record_id


class ObservationIntegrityError(ProductLookupError):
    """Raised when persisted observations fail the three-way SHA-256 integrity check."""


class ObservationDeterminismError(ProductLookupError):
    """Raised when normalized observation ordering or pre-persistence hashing disagrees."""


class NormalizationContractRegistryError(ProductLookupError):
    """Raised when a normalization contract version or generation is invalid."""


class OfflineRenormalizationError(ProductLookupError):
    """Base error for P4 offline source-record renormalization failures."""


class OfflineRenormalizationFencedError(OfflineRenormalizationError):
    """Raised when P4 offline renormalization loses a generation or CAS write fence."""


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
class ProductLookupScoring:
    """Public scoring summary projected onto ProductLookupResult when exposure is enabled."""

    engine_version: Literal["v1.0.0", "v1.1.0", "v2.0.0", "v3.0.0"]
    scoreable: bool
    profile: str | None
    basis: Literal["100g", "100ml"] | None
    sugar_basis: (
        Literal[
            "added_sugars",
            "total_sugars_fallback",
            "total_sugars_free_sugars",
            "intrinsic_fruit_sugars",
            "bounded_total_sugars_interval",
            "water_zero_declared",
        ]
        | None
    )
    is_interval: bool
    score: Decimal | None
    score_min: Decimal | None
    score_max: Decimal | None
    grade: Literal["A", "B", "C", "D", "E"] | None
    grade_min: Literal["A", "B", "C", "D", "E"] | None
    grade_max: Literal["A", "B", "C", "D", "E"] | None
    withholding_reason: str | None
    missing_inputs: tuple[str, ...]
    warnings: tuple[str, ...]
    negative_points: int | None
    positive_points_min: int | None
    positive_points_max: int | None
    protein_capped: bool
    computed_at: datetime
    classification_domain: (
        Literal[
            "human_edible",
            "animal_pet_food",
            "non_food",
            "uncertain_unclassified",
        ]
        | None
    ) = None
    category_id: str | None = None
    policy_status: (
        Literal[
            "draft",
            "scientific_review",
            "policy_excluded",
            "provisional_launch",
            "approved",
            "deprecated",
        ]
        | None
    ) = None
    engine_family: (
        Literal[
            "solid_core",
            "dairy_plant_milk",
            "cheese",
            "fats_nuts_seeds",
            "protein_mains",
            "beverage",
            "prepared_composite",
            "sweetener_ref",
        ]
        | None
    ) = None
    scoreability_tier: Literal["reliable", "partial", "insufficient"] | None = None
    profile_label: str | None = None
    direct_coverage_percent: Decimal | None = None
    effective_coverage_percent: Decimal | None = None
    coverage_tier: (
        Literal[
            "complete_direct",
            "proxy_complete",
            "high_partial",
            "moderate_partial",
            "insufficient",
        ]
        | None
    ) = None
    available_dimensions_count: int | None = None
    total_dimensions_count: int | None = None
    dimension_breakdown: tuple[tuple[str, str], ...] = ()
    score_floor: Decimal | None = None
    score_ceiling: Decimal | None = None
    explanation_summary: str | None = None
    evaluation_pathway: Literal["deterministic", "ai_assisted"] = "deterministic"
    ai_methodology_version: str | None = None
    category_resolution_explanation: str | None = None
    category_evidence_citations: tuple[tuple[str, str], ...] = ()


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
    scoring: ProductLookupScoring | None = None
    categories_tags: tuple[str, ...] = ()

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


def _resolve_profile_label(profile_id: str | None) -> str | None:
    if profile_id is None:
        return None
    from app.services.scoring.registry_v3 import DEFAULT_CATEGORY_REGISTRY_V3

    spec = DEFAULT_CATEGORY_REGISTRY_V3.profile_registry.get(profile_id)
    if spec is not None:
        return spec.profile_display_label
    return profile_id.replace("_", " ")


_ALLOWED_PUBLIC_CITATION_FIELDS: frozenset[str] = frozenset(
    {
        "product_name",
        "generic_name",
        "ingredients_text",
        "categories_tags",
        "tags_sources_tags",
    }
)


def _extract_safe_category_citations(raw_citations: Any) -> tuple[tuple[str, str], ...]:
    """Filter persisted AI citations to public metadata field/quote snippets only."""
    if not isinstance(raw_citations, (list, tuple)):
        return ()
    cleaned: list[tuple[str, str]] = []
    for item in raw_citations:
        if not isinstance(item, Mapping):
            continue
        field = item.get("field")
        quote = item.get("quote")
        if (
            isinstance(field, str)
            and field in _ALLOWED_PUBLIC_CITATION_FIELDS
            and isinstance(quote, str)
            and quote.strip()
        ):
            cleaned.append((field, quote.strip()[:300]))
    return tuple(cleaned)


def _scoring_summary_from_record(
    record: ScoringResultRecord | None,
    *,
    exposed: bool,
) -> ProductLookupScoring | None:
    if not exposed or record is None:
        return None
    pathway: Literal["deterministic", "ai_assisted"] = (
        "ai_assisted"
        if getattr(record, "evaluation_pathway", "deterministic") == "ai_assisted"
        else "deterministic"
    )
    ai_methodology_version: str | None = None
    category_resolution_explanation: str | None = None
    category_evidence_citations: tuple[tuple[str, str], ...] = ()
    if pathway == "ai_assisted":
        ai_methodology_version = getattr(record, "ai_methodology_version", None)
        category_resolution_explanation = AI_CATEGORY_RESOLUTION_PUBLIC_EXPLANATION
        ai_eval = None
        try:
            state = sa_inspect(record)
            if "ai_evaluation" not in state.unloaded:
                ai_eval = record.ai_evaluation
        except Exception:
            ai_eval = getattr(record, "ai_evaluation", None)
        if ai_eval is not None:
            category_evidence_citations = _extract_safe_category_citations(
                getattr(ai_eval, "evidence_citations", None)
            )
    return ProductLookupScoring(
        engine_version=record.engine_version,  # type: ignore[arg-type]
        scoreable=bool(record.scoreable),
        profile=record.profile,
        basis=record.basis,  # type: ignore[arg-type]
        sugar_basis=record.sugar_basis,  # type: ignore[arg-type]
        is_interval=bool(record.is_interval),
        score=record.score,
        score_min=record.score_min,
        score_max=record.score_max,
        grade=record.grade,  # type: ignore[arg-type]
        grade_min=record.grade_min,  # type: ignore[arg-type]
        grade_max=record.grade_max,  # type: ignore[arg-type]
        withholding_reason=record.withholding_reason,
        missing_inputs=tuple(str(item) for item in (record.missing_inputs or ())),
        warnings=tuple(str(item) for item in (record.warnings or ())),
        negative_points=record.negative_points,
        positive_points_min=record.positive_points_min,
        positive_points_max=record.positive_points_max,
        protein_capped=bool(record.protein_capped),
        computed_at=_ensure_utc(record.computed_at),
        classification_domain=record.classification_domain,  # type: ignore[arg-type]
        category_id=record.category_id,
        policy_status=record.policy_status,  # type: ignore[arg-type]
        engine_family=record.engine_family,  # type: ignore[arg-type]
        scoreability_tier=record.scoreability_tier,  # type: ignore[arg-type]
        profile_label=_resolve_profile_label(record.profile),
        direct_coverage_percent=record.direct_coverage_percent,
        effective_coverage_percent=record.effective_coverage_percent,
        coverage_tier=record.coverage_tier,  # type: ignore[arg-type]
        available_dimensions_count=record.available_dimensions_count,
        total_dimensions_count=record.total_dimensions_count,
        dimension_breakdown=(
            tuple(sorted((str(k), str(v)) for k, v in record.dimension_breakdown.items()))
            if isinstance(record.dimension_breakdown, dict)
            else ()
        ),
        score_floor=record.score_floor,
        score_ceiling=record.score_ceiling,
        explanation_summary=record.explanation_summary,
        evaluation_pathway=pathway,
        ai_methodology_version=ai_methodology_version,
        category_resolution_explanation=category_resolution_explanation,
        category_evidence_citations=category_evidence_citations,
    )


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
    scoring: ProductLookupScoring | None = None,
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
        scoring=scoring,
        categories_tags=normalized.categories_tags,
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
        raw_qty = raw_node.get("quantity")
        quantity = raw_qty if isinstance(raw_qty, str) and raw_qty else None
        raw_tax = raw_node.get("is_in_taxonomy")
        is_in_taxonomy: bool | None = None
        if isinstance(raw_tax, bool):
            is_in_taxonomy = raw_tax
        elif isinstance(raw_tax, int) and raw_tax in (0, 1):
            is_in_taxonomy = raw_tax == 1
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
                quantity=quantity,
                is_in_taxonomy=is_in_taxonomy,
            )
        )
    return tuple(nodes)


def _extract_categories_tags(raw_cats: Any) -> tuple[str, ...]:
    """Normalize raw JSON categories_tags list into a deduplicated sorted tuple."""
    if not isinstance(raw_cats, (list, tuple)):
        return ()
    return tuple(
        sorted({item.strip() for item in raw_cats if isinstance(item, str) and item.strip()})
    )


def build_lookup_result_from_models(
    product: Product,
    source_record: ProductSourceRecord,
    *,
    freshness_warning: bool,
    cache_status: LookupCacheStatus,
    stale_reason: str | None = None,
    scoring_exposed: bool = False,
    categories_tags_override: tuple[str, ...] | None = None,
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

    if categories_tags_override is not None:
        extracted_categories = categories_tags_override
    else:
        raw_payload_obj = (
            source_record.raw_payload if isinstance(source_record.raw_payload, Mapping) else {}
        )
        product_slice = (
            raw_payload_obj.get("product")
            if isinstance(raw_payload_obj.get("product"), Mapping)
            else {}
        )
        raw_cats = (
            product_slice.get("categories_tags") if isinstance(product_slice, Mapping) else None
        )
        extracted_categories = _extract_categories_tags(raw_cats)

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
        scoring=_scoring_summary_from_record(
            product.current_scoring_result if scoring_exposed else None,
            exposed=scoring_exposed,
        ),
        categories_tags=extracted_categories,
    )


@dataclass(frozen=True, slots=True)
class AttemptIdentity:
    """Immutable claim & prior-snapshot identity captured atomically at refresh claim acquisition."""

    attempt_token: uuid.UUID
    record_id: uuid.UUID
    product_id: uuid.UUID
    source_product_id: str
    prior_source_status: SourceRecordStatus
    prior_claim_id: uuid.UUID | None
    prior_refresh_attempt_at: datetime | None
    prior_refresh_lease_expires_at: datetime | None
    prior_last_refresh_status: str
    prior_cooldown_until: datetime | None
    prior_source_api_version: str
    prior_source_revision: int
    prior_source_snapshot_hash: str | None
    prior_source_envelope_hash: str | None
    prior_normalization_contract_version: str
    prior_normalization_generation: int
    prior_observation_hash_version: str | None
    prior_observation_set_hash: str | None
    expected_write_version: int
    claimed_attempt_at: datetime
    claimed_lease_expires_at: datetime


@dataclass(frozen=True, slots=True)
class FetchedSnapshotResult:
    """Immutable post-fetch OFF payload and deterministic normalization bundle."""

    fetched: OFFFetchedProduct
    normalized: NormalizedProduct
    outcome: Literal["found", "found_with_warnings"]
    validated: ValidatedBarcode


@dataclass(frozen=True, slots=True)
class CommittedObservationVerificationResult:
    """Read-only three-way observation integrity verification outcome (Branch B)."""

    source_record_id: uuid.UUID
    observation_hash_version: str | None
    observation_set_hash: str | None
    observation_count: int
    verified: bool


@dataclass(frozen=True, slots=True)
class OfflineRenormalizationResult:
    """Result summary from a P4 offline source-record renormalization transaction."""

    source_record_id: uuid.UUID
    product_id: uuid.UUID
    source_revision: int
    prior_normalization_generation: int
    new_normalization_generation: int
    normalization_contract_version: str
    observation_hash_version: str | None
    observation_set_hash: str | None
    observation_count: int
    rotated_claim_id: uuid.UUID | None
    write_version: int


_ClaimedRefresh = AttemptIdentity


def _nullable_col_eq(column: Any, value: Any) -> Any:
    """Return a clean SQL equality / IS NULL predicate safe for nullable columns."""
    if value is None:
        return column.is_(None)
    return column == value


def validate_claim_state_invariants(
    source_record: ProductSourceRecord,
    *,
    gtin14: str | None = None,
) -> None:
    """Verify source_record claim, lease, attempt, and contract invariants fail-closed."""
    status = source_record.last_refresh_status
    has_claim = source_record.refresh_claim_id is not None
    has_lease = source_record.refresh_lease_expires_at is not None
    has_attempt = source_record.last_refresh_attempt_at is not None

    if status == "in_progress":
        if not (has_claim and has_lease and has_attempt):
            raise MalformedClaimStateError(
                "Malformed active claim: 'in_progress' requires non-null claim ID, "
                "lease expiry, and attempt timestamp.",
                gtin14=gtin14,
                record_id=source_record.id,
            )
    elif has_claim or has_lease:
        raise MalformedClaimStateError(
            f"Malformed terminal claim: status {status!r} cannot retain claim ID or lease expiry.",
            gtin14=gtin14,
            record_id=source_record.id,
        )

    contract_version = source_record.normalization_contract_version
    expected_gen = CONTRACT_REGISTRY.get(contract_version)
    if expected_gen is None or source_record.normalization_generation != expected_gen:
        raise MalformedClaimStateError(
            f"Malformed normalization contract metadata on source record "
            f"(version={contract_version!r}, generation={source_record.normalization_generation!r}).",
            gtin14=gtin14,
            record_id=source_record.id,
        )


def classify_p2_conflict(
    existing: ProductSourceRecord,
    *,
    normalized: NormalizedProduct,
    now: datetime,
) -> P2ConflictOutcome:
    """Classify a locked P2 conflict row into one of 4 mutually exclusive conflict outcomes."""
    try:
        validate_claim_state_invariants(existing, gtin14=normalized.gtin14)
    except MalformedClaimStateError:
        return "p2_malformed"

    utc_now = _ensure_utc(now)
    is_fresh_active = existing.source_status == "active" and utc_now < _ensure_utc(
        existing.expires_at
    )
    has_live_claim = (
        existing.last_refresh_status == "in_progress"
        and existing.refresh_lease_expires_at is not None
        and utc_now < _ensure_utc(existing.refresh_lease_expires_at)
    )

    if has_live_claim:
        return "p2_d_blocked"

    if is_fresh_active:
        matches_identity = (
            existing.source_api_version == normalized.source_api_version
            and existing.source_snapshot_hash == normalized.source_snapshot_hash
            and existing.normalization_contract_version == normalized.normalization_contract_version
            and existing.normalization_generation == normalized.normalization_generation
            and existing.observation_hash_version == normalized.observation_hash_version
            and existing.observation_set_hash == normalized.observation_set_hash
        )
        if matches_identity:
            return "p2_b_replay_verified"
        return "p2_d_blocked"

    if existing.normalization_generation > normalized.normalization_generation:
        return "p2_d_blocked"

    cooldown_active = (
        existing.last_refresh_status not in ("success", "in_progress")
        and existing.cooldown_until is not None
        and utc_now < _ensure_utc(existing.cooldown_until)
    )
    if cooldown_active:
        return "p2_d_blocked"

    return "p2_c_cas_replace"


@dataclass(frozen=True, slots=True)
class _CommittedDeterministicContext:
    """In-memory snapshot carried from Tx 1 commit to optional post-commit AI fallback."""

    product_id: uuid.UUID
    source_record_id: uuid.UUID
    deterministic_scoring_result_id: uuid.UUID
    normalized_product: NormalizedProduct
    raw_payload: Mapping[str, Any]
    db_observations: Sequence[Any]
    eval_res: SourceScoringEvaluation
    scoring_summary: ProductLookupScoring | None


class ProductLookupService:
    """Cache-first, single-process and multi-worker concurrency-safe product lookup service."""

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
        worker_contract_version: str | None = None,
        scoring_compute_enabled: bool | None = None,
        scoring_public_exposure_enabled: bool | None = None,
        v36_scoring_engine_version: Literal["v1.1.0", "v2.0.0", "v3.0.0"] | None = None,
        ai_client: AIFallbackClient | None = None,
        ai_scoring_enabled: bool | None = None,
    ) -> None:
        self._session_factory = session_factory
        self._off_client = off_client
        self._lock_registry = lock_registry or KeyedLockRegistry(
            max_entries=settings.lookup_lock_max_entries
        )
        self._v36_scoring_engine_version: Literal["v1.1.0", "v2.0.0", "v3.0.0"] = (
            settings.scoring_v36_engine_version
            if v36_scoring_engine_version is None
            else v36_scoring_engine_version
        )
        self._scoring_compute_enabled = (
            settings.scoring_compute_enabled
            if scoring_compute_enabled is None
            else bool(scoring_compute_enabled)
        )
        requested_exposure = (
            settings.scoring_public_exposure_enabled
            if scoring_public_exposure_enabled is None
            else bool(scoring_public_exposure_enabled)
        )
        if requested_exposure and not self._scoring_compute_enabled:
            logger.warning(
                "scoring_public_exposure_enabled=True suppressed because "
                "scoring_compute_enabled=False (fail-closed)."
            )
            emit_operational_event(
                logger,
                event="scoring_exposure_suppressed_fail_closed",
                level=logging.WARNING,
                requested_exposure=True,
                scoring_compute_enabled=False,
            )
        self._scoring_public_exposure_enabled = bool(
            requested_exposure and self._scoring_compute_enabled
        )
        self._ai_client = ai_client
        requested_ai = (
            settings.ai_scoring_enabled if ai_scoring_enabled is None else bool(ai_scoring_enabled)
        )
        if requested_ai and ai_client is None:
            logger.warning(
                "ai_scoring_enabled=True suppressed because ai_client is None (fail-closed)."
            )
            emit_operational_event(
                logger,
                event="ai_scoring_suppressed_missing_client",
                level=logging.WARNING,
                requested_ai=True,
            )
        if requested_ai and not self._scoring_compute_enabled:
            logger.warning(
                "ai_scoring_enabled=True suppressed because scoring_compute_enabled=False (fail-closed)."
            )
        self._ai_scoring_enabled = bool(
            requested_ai and ai_client is not None and self._scoring_compute_enabled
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
        self._use_db_clock = now_fn is None
        self._now_fn = now_fn or (lambda: datetime.now(UTC))

        if worker_contract_version is None:
            v36_active = bool(
                getattr(
                    self._off_client,
                    "v36_enabled",
                    getattr(self._off_client, "_v36_enabled", settings.off_v36_enabled),
                )
            )
            self._worker_contract_version = "norm-propb-v1" if v36_active else "norm-m1-v1"
        else:
            if worker_contract_version not in CONTRACT_REGISTRY:
                raise NormalizationContractRegistryError(
                    f"Unregistered worker contract version: {worker_contract_version!r}."
                )
            self._worker_contract_version = worker_contract_version
        self._worker_normalization_generation = resolve_normalization_contract(
            self._worker_contract_version
        )

    def _current_time(self) -> datetime:
        return _ensure_utc(self._now_fn())

    def _sql_now(self, now_override: datetime | None = None) -> Any:
        """Return DB clock_timestamp() expression in production or bound timestamp in tests."""
        if self._use_db_clock and now_override is None:
            return func.clock_timestamp(type_=DateTime(timezone=True))
        return _ensure_utc(now_override) if now_override is not None else self._current_time()

    async def _effective_now(
        self,
        session: AsyncSession,
        now_override: datetime | None = None,
    ) -> datetime:
        """Read current DB clock_timestamp() in production or injected test clock."""
        if now_override is not None:
            return _ensure_utc(now_override)
        if not self._use_db_clock:
            return self._current_time()
        db_now = await session.scalar(select(func.clock_timestamp(type_=DateTime(timezone=True))))
        if db_now is None:
            return datetime.now(UTC)
        return _ensure_utc(db_now)

    def _raw_payload_sql_value(self, normalized: NormalizedProduct) -> Any:
        """Persist exact Decimal JSONB for v3.6 via CAST(:json AS JSONB), else legacy dict."""
        if normalized.source_api_version == "v3.6":
            return cast(literal(normalized.raw_payload_json, Text), JSONB)
        return normalized.raw_payload_dict()

    async def _load_fresh_hit_bundle(
        self,
        session: AsyncSession,
        gtin14: str,
    ) -> tuple[Product | None, ProductSourceRecord | None, tuple[str, ...], datetime]:
        """Single-pass unlocked read joining source metadata (without raw_payload JSONB) & DB clock."""
        categories_expr = func.jsonb_extract_path(
            ProductSourceRecord.raw_payload,
            "product",
            "categories_tags",
        )
        columns: list[Any] = [Product, ProductSourceRecord, categories_expr]
        if self._use_db_clock:
            columns.append(func.clock_timestamp(type_=DateTime(timezone=True)))

        stmt = (
            select(*columns)
            .outerjoin(
                ProductSourceRecord,
                and_(
                    ProductSourceRecord.product_id == Product.id,
                    ProductSourceRecord.source_name == _SOURCE_NAME,
                ),
            )
            .where(Product.gtin14 == gtin14)
            .options(
                defer(ProductSourceRecord.raw_payload),
                joinedload(Product.current_scoring_result).joinedload(
                    ScoringResultRecord.ai_evaluation
                ),
                selectinload(Product.nutrition_facts),
                selectinload(Product.ingredients),
                selectinload(Product.allergens),
            )
            .execution_options(populate_existing=True)
        )
        row = (await session.execute(stmt)).unique().first()
        if row is None:
            now = datetime.now(UTC) if self._use_db_clock else self._current_time()
            return None, None, (), now

        product = row[0]
        source_record = row[1]
        extracted_categories = _extract_categories_tags(row[2])
        if self._use_db_clock:
            db_now = row[3]
            current_now = datetime.now(UTC) if db_now is None else _ensure_utc(db_now)
        else:
            current_now = self._current_time()
        return product, source_record, extracted_categories, current_now

    async def _load_product_with_source(
        self,
        session: AsyncSession,
        gtin14: str,
        *,
        include_children: bool,
        lock_for_claim: bool = False,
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
                selectinload(Product.current_scoring_result).selectinload(
                    ScoringResultRecord.ai_evaluation
                ),
            )
        if lock_for_claim:
            stmt = stmt.with_for_update(key_share=True)
        product = await session.scalar(stmt)
        if product is None:
            return None, None
        src_stmt = (
            select(ProductSourceRecord)
            .where(
                ProductSourceRecord.product_id == product.id,
                ProductSourceRecord.source_name == _SOURCE_NAME,
            )
            .execution_options(populate_existing=True)
        )
        if lock_for_claim:
            src_stmt = src_stmt.with_for_update()
        source_record = await session.scalar(src_stmt)
        return product, source_record

    async def _evaluate_and_persist_scoring(
        self,
        session: AsyncSession,
        *,
        product_id: uuid.UUID,
        source_record_id: uuid.UUID,
        now_expr: Any,
        raw_payload_override: Mapping[str, Any] | None = None,
    ) -> ProductLookupScoring | None:
        """Evaluate scoring under held product->source locks, persist, and set pointer."""
        summary, _ = await self._evaluate_and_persist_scoring_with_context(
            session,
            product_id=product_id,
            source_record_id=source_record_id,
            now_expr=now_expr,
            raw_payload_override=raw_payload_override,
        )
        return summary

    async def _evaluate_and_persist_scoring_with_context(
        self,
        session: AsyncSession,
        *,
        product_id: uuid.UUID,
        source_record_id: uuid.UUID,
        now_expr: Any,
        raw_payload_override: Mapping[str, Any] | None = None,
    ) -> tuple[ProductLookupScoring | None, _CommittedDeterministicContext | None]:
        """Persist deterministic scoring in Tx 1 and capture context for post-commit AI fallback."""
        if not self._scoring_compute_enabled:
            return None, None

        await session.flush()

        loaded_product = await session.scalar(
            select(Product)
            .where(Product.id == product_id)
            .execution_options(populate_existing=True)
        )
        loaded_source = await session.scalar(
            select(ProductSourceRecord)
            .where(ProductSourceRecord.id == source_record_id)
            .execution_options(populate_existing=True)
        )
        if loaded_product is None or loaded_source is None:
            raise ObservationIntegrityError(
                f"Missing product ({product_id}) or source ({source_record_id}) during scoring."
            )

        nutrition_rows = list(
            (
                await session.scalars(
                    select(ProductNutrition)
                    .where(ProductNutrition.product_id == product_id)
                    .order_by(ProductNutrition.nutrient_key.asc(), ProductNutrition.basis.asc())
                    .execution_options(populate_existing=True)
                )
            ).all()
        )
        obs_rows = list(
            (
                await session.scalars(
                    select(ProductNutritionObservation)
                    .where(ProductNutritionObservation.source_record_id == source_record_id)
                    .order_by(
                        ProductNutritionObservation.set_kind.asc(),
                        ProductNutritionObservation.set_ordinal.asc(),
                        ProductNutritionObservation.observation_ordinal.asc(),
                    )
                    .execution_options(populate_existing=True)
                )
            ).all()
        )

        is_v36 = loaded_source.source_api_version == "v3.6"
        if is_v36:
            await self._verify_three_way_observation_hash(
                session,
                source_record_id=loaded_source.id,
                expected_hash_version=loaded_source.observation_hash_version,
                expected_hash=loaded_source.observation_set_hash,
            )

        if raw_payload_override is not None:
            effective_raw_payload = raw_payload_override
        else:
            raw_payload_text = await session.scalar(
                select(cast(ProductSourceRecord.raw_payload, Text)).where(
                    ProductSourceRecord.id == loaded_source.id
                )
            )
            if raw_payload_text is None:
                raise ObservationIntegrityError(
                    f"Missing raw_payload text on source record {loaded_source.id} during scoring."
                )
            effective_raw_payload = parse_bounded_json_text(
                raw_payload_text,
                parse_float="decimal" if is_v36 else "float",
                reject_duplicate_keys=is_v36,
                require_object_root=True,
            )

        hydrated_norm = normalized_from_persisted_models(
            loaded_product,
            loaded_source,
            nutrition_rows=nutrition_rows,
            observations=obs_rows,
        )
        try:
            eval_res = evaluate_score_for_source(
                hydrated_norm,
                raw_payload=effective_raw_payload,
                db_observations=obs_rows,
                v36_engine_version=self._v36_scoring_engine_version,
            )
        except (
            ScoringObservationIntegrityError,
            UnsupportedScoringSourceError,
            ScoringSerializationError,
            CanonicalSerializationError,
        ) as exc:
            raise ObservationIntegrityError(
                f"Scoring pre-persistence integrity failure for source record "
                f"{loaded_source.id}: {exc}"
            ) from exc

        res = eval_res.result
        engine_family = getattr(res, "engine_family", None)
        scoreability_tier = getattr(res, "scoreability_tier", None)
        direct_cov = getattr(res, "direct_coverage_percent", None)
        eff_cov = getattr(res, "effective_coverage_percent", None)
        cov_tier = getattr(res, "coverage_tier", None)
        avail_cnt = getattr(res, "available_dimensions_count", None)
        total_cnt = getattr(res, "total_dimensions_count", None)
        raw_breakdown = getattr(res, "dimension_breakdown", None)
        breakdown_dict = dict(raw_breakdown) if raw_breakdown is not None else None
        score_floor = getattr(res, "score_floor", None)
        score_ceiling = getattr(res, "score_ceiling", None)
        explanation_summary = getattr(res, "explanation_summary", None) or None

        inserted = (
            await session.execute(
                pg_insert(ScoringResultRecord)
                .values(
                    product_id=product_id,
                    source_record_id=source_record_id,
                    engine_version=res.engine_version,
                    taxonomy_hash=eval_res.taxonomy_hash,
                    tag_source_rule_hash=eval_res.tag_source_rule_hash,
                    classification_domain=eval_res.classification_domain,
                    category_id=eval_res.category_id,
                    policy_status=eval_res.policy_status,
                    registry_hash=eval_res.registry_hash,
                    classifier_rule_hash=eval_res.classifier_rule_hash,
                    input_hash=res.input_hash,
                    profile=res.profile,
                    engine_family=engine_family,
                    scoreability_tier=scoreability_tier,
                    basis=res.basis,
                    sugar_basis=res.sugar_basis,
                    scoreable=res.scoreable,
                    is_interval=res.is_interval,
                    score=res.score,
                    score_min=res.score_min,
                    score_max=res.score_max,
                    grade=res.grade,
                    grade_min=res.grade_min,
                    grade_max=res.grade_max,
                    withholding_reason=res.withholding_reason,
                    missing_inputs=list(res.missing_inputs),
                    warnings=list(res.warnings),
                    negative_points=res.negative_points,
                    positive_points_min=res.positive_points_min,
                    positive_points_max=res.positive_points_max,
                    protein_capped=res.protein_capped,
                    direct_coverage_percent=direct_cov,
                    effective_coverage_percent=eff_cov,
                    coverage_tier=cov_tier,
                    available_dimensions_count=avail_cnt,
                    total_dimensions_count=total_cnt,
                    dimension_breakdown=breakdown_dict,
                    score_floor=score_floor,
                    score_ceiling=score_ceiling,
                    explanation_summary=explanation_summary,
                    input_snapshot=eval_res.input_snapshot,
                    computed_at=now_expr,
                )
                .on_conflict_do_nothing(constraint="uq_scoring_results_product_engine_hash")
                .returning(
                    ScoringResultRecord.id,
                    ScoringResultRecord.input_snapshot,
                    ScoringResultRecord.computed_at,
                )
            )
        ).first()

        if inserted is not None:
            score_id = inserted.id
            persisted_snapshot = inserted.input_snapshot
            computed_at = _ensure_utc(inserted.computed_at)
            scoring_summary: ProductLookupScoring | None = (
                ProductLookupScoring(
                    engine_version=res.engine_version,  # type: ignore[arg-type]
                    scoreable=bool(res.scoreable),
                    profile=res.profile,
                    basis=res.basis,
                    sugar_basis=res.sugar_basis,
                    is_interval=bool(res.is_interval),
                    score=res.score,
                    score_min=res.score_min,
                    score_max=res.score_max,
                    grade=res.grade,
                    grade_min=res.grade_min,
                    grade_max=res.grade_max,
                    withholding_reason=res.withholding_reason,
                    missing_inputs=tuple(str(item) for item in res.missing_inputs),
                    warnings=tuple(str(item) for item in res.warnings),
                    negative_points=res.negative_points,
                    positive_points_min=res.positive_points_min,
                    positive_points_max=res.positive_points_max,
                    protein_capped=bool(res.protein_capped),
                    computed_at=computed_at,
                    classification_domain=eval_res.classification_domain,  # type: ignore[arg-type]
                    category_id=eval_res.category_id,
                    policy_status=eval_res.policy_status,  # type: ignore[arg-type]
                    engine_family=engine_family,
                    scoreability_tier=scoreability_tier,
                    profile_label=_resolve_profile_label(res.profile),
                    direct_coverage_percent=direct_cov,
                    effective_coverage_percent=eff_cov,
                    coverage_tier=cov_tier,
                    available_dimensions_count=avail_cnt,
                    total_dimensions_count=total_cnt,
                    dimension_breakdown=(
                        tuple(sorted((str(k), str(v)) for k, v in breakdown_dict.items()))
                        if breakdown_dict is not None
                        else ()
                    ),
                    score_floor=score_floor,
                    score_ceiling=score_ceiling,
                    explanation_summary=explanation_summary,
                )
                if self._scoring_public_exposure_enabled
                else None
            )
        else:
            existing_score = await session.scalar(
                select(ScoringResultRecord)
                .where(
                    ScoringResultRecord.product_id == product_id,
                    ScoringResultRecord.engine_version == res.engine_version,
                    ScoringResultRecord.input_hash == res.input_hash,
                )
                .options(selectinload(ScoringResultRecord.ai_evaluation))
                .execution_options(populate_existing=True)
            )
            if existing_score is None:
                raise ObservationIntegrityError(
                    f"Missing conflicted scoring_results row for product {product_id} "
                    f"({res.engine_version}, {res.input_hash})."
                )
            score_id = existing_score.id
            persisted_snapshot = existing_score.input_snapshot
            scoring_summary = _scoring_summary_from_record(
                existing_score,
                exposed=self._scoring_public_exposure_enabled,
            )

        if not verify_persisted_scoring_snapshot(
            res.engine_version, persisted_snapshot, res.input_hash
        ):
            raise ObservationIntegrityError(
                f"Persisted scoring_results JSONB snapshot hash mismatch for row {score_id} "
                f"(expected={res.input_hash!r})."
            )

        await session.execute(
            update(Product)
            .where(Product.id == product_id)
            .values(
                current_scoring_result_id=score_id,
                updated_at=now_expr,
            )
        )
        return scoring_summary, _CommittedDeterministicContext(
            product_id=product_id,
            source_record_id=source_record_id,
            deterministic_scoring_result_id=score_id,
            normalized_product=hydrated_norm,
            raw_payload=effective_raw_payload,
            db_observations=obs_rows,
            eval_res=eval_res,
            scoring_summary=scoring_summary,
        )

    async def _maybe_run_ai_fallback_after_tx1(
        self,
        *,
        ctx: _CommittedDeterministicContext | None,
        expected_source_write_version: int,
        validated: ValidatedBarcode,
        now_override: datetime | None = None,
    ) -> tuple[ProductLookupScoring | None, bool]:
        """Run lock-free AI category recovery after Tx 1 commit, then fenced Tx 2 persistence."""
        if ctx is None:
            return None, False
        if not self._ai_scoring_enabled or self._ai_client is None:
            return ctx.scoring_summary, False
        if self._v36_scoring_engine_version != "v3.0.0":
            return ctx.scoring_summary, False
        det_result = ctx.eval_res.result
        if not isinstance(det_result, ScoringResultV3) or det_result.scoreable:
            return ctx.scoring_summary, False
        if ctx.eval_res.registry_hash is None or ctx.eval_res.classifier_rule_hash is None:
            return ctx.scoring_summary, False

        det_v3_eval = SourceScoringEvaluationV3(
            result=det_result,
            registry_hash=ctx.eval_res.registry_hash,
            classifier_rule_hash=ctx.eval_res.classifier_rule_hash,
            input_snapshot=ctx.eval_res.input_snapshot,
        )
        sanitized_input = sanitize_product_input_for_ai(
            ctx.normalized_product,
            raw_payload=ctx.raw_payload,
            deterministic_result_hash=det_result.input_hash,
            prompt_version=AI_PROMPT_VERSION_V1,
            ai_methodology_version=AI_METHODOLOGY_VERSION_V1,
        )
        eligible, _, _ = check_pre_ai_eligibility(
            deterministic_result=det_result,
            sanitized_input=sanitized_input,
        )
        if not eligible:
            return ctx.scoring_summary, False

        # Step 1: Short read-only cache lookup outside product/source write locks.
        async with self._session_factory() as read_session:
            cached_row = await lookup_cached_ai_evaluation(
                read_session,
                source_record_id=ctx.source_record_id,
                input_payload_hash=sanitized_input.input_payload_hash,
                ai_methodology_version=AI_METHODOLOGY_VERSION_V1,
                provider=self._ai_client.provider_name,
                model_id=self._ai_client.model_id,
            )
        cached_proposal = _extract_cached_proposal(cached_row) if cached_row is not None else None

        # Step 2: External Gemini call + Python guardrails + re-evaluation with ZERO DB locks held.
        try:
            outcome = await evaluate_with_ai_fallback(
                ctx.normalized_product,
                raw_payload=ctx.raw_payload,
                db_observations=ctx.db_observations,
                ai_enabled=True,
                ai_client=self._ai_client,
                cached_proposal=cached_proposal,
                cached_provider=cached_row.provider if cached_row is not None else None,
                cached_model_id=cached_row.model_id if cached_row is not None else None,
                deterministic_eval=det_v3_eval,
                prompt_version=AI_PROMPT_VERSION_V1,
                ai_methodology_version=AI_METHODOLOGY_VERSION_V1,
            )
        except Exception as exc:
            emit_operational_event(
                logger,
                event="ai_fallback_execution_failed",
                level=logging.WARNING,
                gtin14=validated.gtin14,
                error_type=type(exc).__name__,
            )
            return ctx.scoring_summary, False

        # Step 3: Short fenced persistence transaction verifying state did not change mid-flight.
        now_expr = self._sql_now(now_override)
        async with self._session_factory() as session:
            tx = await session.begin()
            try:
                locked_product = await session.scalar(
                    select(Product)
                    .where(Product.id == ctx.product_id)
                    .with_for_update(key_share=True)
                    .execution_options(populate_existing=True)
                )
                locked_source = await session.scalar(
                    select(ProductSourceRecord)
                    .where(ProductSourceRecord.id == ctx.source_record_id)
                    .with_for_update()
                    .execution_options(populate_existing=True)
                )
                if (
                    locked_product is None
                    or locked_source is None
                    or locked_source.source_status != "active"
                    or locked_source.write_version != expected_source_write_version
                    or locked_product.current_scoring_result_id
                    != ctx.deterministic_scoring_result_id
                ):
                    actual_wv = None if locked_source is None else int(locked_source.write_version)
                    await tx.rollback()
                    emit_operational_event(
                        logger,
                        event="ai_fallback_fenced_stale_discarded",
                        level=logging.WARNING,
                        gtin14=validated.gtin14,
                        expected_write_version=expected_source_write_version,
                        actual_write_version=actual_wv,
                    )
                    return ctx.scoring_summary, True

                persisted = await persist_ai_fallback_outcome(
                    session,
                    product_id=ctx.product_id,
                    source_record_id=ctx.source_record_id,
                    deterministic_scoring_result_id=ctx.deterministic_scoring_result_id,
                    sanitized_input=sanitized_input,
                    outcome=outcome,
                    cached_row=(cached_row if cached_proposal is not None else None),
                    eff_provider=self._ai_client.provider_name,
                    eff_model=self._ai_client.model_id,
                    now_expr=now_expr,
                )
                final_summary = ctx.scoring_summary
                if (
                    outcome.evaluation_pathway == "ai_assisted"
                    and persisted.scoring_result_id is not None
                ):
                    await session.execute(
                        update(Product)
                        .where(Product.id == ctx.product_id)
                        .values(
                            current_scoring_result_id=persisted.scoring_result_id,
                            updated_at=now_expr,
                        )
                    )
                    persisted_record = await session.scalar(
                        select(ScoringResultRecord)
                        .where(ScoringResultRecord.id == persisted.scoring_result_id)
                        .options(selectinload(ScoringResultRecord.ai_evaluation))
                        .execution_options(populate_existing=True)
                    )
                    if persisted_record is None:
                        raise ObservationIntegrityError(
                            f"Missing persisted AI scoring row {persisted.scoring_result_id}."
                        )
                    final_summary = _scoring_summary_from_record(
                        persisted_record,
                        exposed=self._scoring_public_exposure_enabled,
                    )

                await tx.commit()
                emit_operational_event(
                    logger,
                    event="ai_fallback_evaluated",
                    gtin14=validated.gtin14,
                    ai_status=outcome.ai_status,
                    evaluation_pathway=outcome.evaluation_pathway,
                    used_cache=outcome.used_cache,
                )
                return final_summary, False
            except Exception:
                if tx.is_active:
                    await tx.rollback()
                raise

    async def _finalize_after_tx1_commit(
        self,
        *,
        normalized: NormalizedProduct,
        validated: ValidatedBarcode,
        retrieved_at: datetime,
        normalized_at: datetime,
        expires_at: datetime,
        expected_source_write_version: int,
        det_ctx: _CommittedDeterministicContext | None,
        cache_status: Literal["cache_miss_fetched", "refreshed"],
        event_name: Literal["product_lookup_cache_miss_fetched", "product_lookup_refreshed"],
        cas_replace: bool = False,
        now_override: datetime | None = None,
    ) -> ProductLookupResult:
        """Execute post-commit AI fallback outside DB locks and build final ProductLookupResult."""
        scoring_summary, ai_fenced_loss = await self._maybe_run_ai_fallback_after_tx1(
            ctx=det_ctx,
            expected_source_write_version=expected_source_write_version,
            validated=validated,
            now_override=now_override,
        )
        if ai_fenced_loss:
            fence_ts = await self._standalone_effective_now(now_override)
            return await self._serve_after_fenced_loss(validated=validated, now=fence_ts)

        event_kwargs: dict[str, Any] = {
            "gtin14": validated.gtin14,
            "source_api_version": normalized.source_api_version,
            "score_band": scoring_summary.grade if scoring_summary else None,
        }
        if cas_replace:
            event_kwargs["cas_replace"] = True
        emit_operational_event(logger, event=event_name, **event_kwargs)
        return build_lookup_result_from_normalized(
            normalized,
            retrieved_at=retrieved_at,
            normalized_at=normalized_at,
            expires_at=expires_at,
            source_status="active",
            last_refresh_status="success",
            freshness_warning=False,
            cache_status=cache_status,
            scoring=scoring_summary,
        )

    async def evaluate_persisted_product(self, gtin14: str) -> SourceScoringEvaluation:
        """Hydrate persisted models + JSONB snapshot and evaluate strictly without writes."""
        async with self._session_factory() as session:
            product = await session.scalar(
                select(Product)
                .where(Product.gtin14 == gtin14)
                .execution_options(populate_existing=True)
            )
            if product is None:
                raise ProductNotFoundError(
                    f"Product {gtin14} not found for scoring hydration.",
                    gtin14=gtin14,
                    submitted_barcode=gtin14,
                    reason="not_found",
                )
            source_record = await session.scalar(
                select(ProductSourceRecord)
                .where(
                    ProductSourceRecord.product_id == product.id,
                    ProductSourceRecord.source_name == _SOURCE_NAME,
                )
                .execution_options(populate_existing=True)
            )
            if source_record is None:
                raise ObservationIntegrityError(
                    f"Source record missing on product {gtin14} during scoring hydration."
                )

            nutrition_rows = list(
                (
                    await session.scalars(
                        select(ProductNutrition)
                        .where(ProductNutrition.product_id == product.id)
                        .order_by(ProductNutrition.nutrient_key.asc(), ProductNutrition.basis.asc())
                        .execution_options(populate_existing=True)
                    )
                ).all()
            )
            obs_rows = list(
                (
                    await session.scalars(
                        select(ProductNutritionObservation)
                        .where(ProductNutritionObservation.source_record_id == source_record.id)
                        .order_by(
                            ProductNutritionObservation.set_kind.asc(),
                            ProductNutritionObservation.set_ordinal.asc(),
                            ProductNutritionObservation.observation_ordinal.asc(),
                        )
                        .execution_options(populate_existing=True)
                    )
                ).all()
            )

            is_v36 = source_record.source_api_version == "v3.6"
            if is_v36:
                await self._verify_three_way_observation_hash(
                    session,
                    source_record_id=source_record.id,
                    expected_hash_version=source_record.observation_hash_version,
                    expected_hash=source_record.observation_set_hash,
                )

            raw_payload_text = await session.scalar(
                select(cast(ProductSourceRecord.raw_payload, Text)).where(
                    ProductSourceRecord.id == source_record.id
                )
            )
            if raw_payload_text is None:
                raise ObservationIntegrityError(
                    f"Missing raw_payload text on source record {source_record.id}."
                )
            raw_payload = parse_bounded_json_text(
                raw_payload_text,
                parse_float="decimal" if is_v36 else "float",
                reject_duplicate_keys=is_v36,
                require_object_root=True,
            )
            hydrated = normalized_from_persisted_models(
                product,
                source_record,
                nutrition_rows=nutrition_rows,
                observations=obs_rows,
            )
            try:
                return evaluate_score_for_source(
                    hydrated,
                    raw_payload=raw_payload,
                    db_observations=obs_rows,
                    v36_engine_version=self._v36_scoring_engine_version,
                )
            except (
                ScoringObservationIntegrityError,
                UnsupportedScoringSourceError,
                ScoringSerializationError,
                CanonicalSerializationError,
            ) as exc:
                raise ObservationIntegrityError(
                    f"Persisted scoring evaluation integrity error on {gtin14}: {exc}"
                ) from exc

    async def verify_current_scoring_snapshot(
        self, gtin14: str
    ) -> tuple[ScoringResultRecord, bool]:
        """Verify stored current_scoring_result JSONB input_snapshot via canonical re-serialization."""
        async with self._session_factory() as session:
            product = await session.scalar(
                select(Product)
                .where(Product.gtin14 == gtin14)
                .execution_options(populate_existing=True)
            )
            if product is None or product.current_scoring_result_id is None:
                raise ObservationIntegrityError(
                    f"Product {gtin14} lacks current_scoring_result_id."
                )
            record = await session.scalar(
                select(ScoringResultRecord)
                .where(ScoringResultRecord.id == product.current_scoring_result_id)
                .execution_options(populate_existing=True)
            )
            if record is None:
                raise ObservationIntegrityError(
                    f"Referenced scoring_results row {product.current_scoring_result_id} missing."
                )
            return record, verify_persisted_scoring_snapshot(
                record.engine_version, record.input_snapshot, record.input_hash
            )

    async def _attempt_refresh_claim(
        self,
        session: AsyncSession,
        *,
        source_record: ProductSourceRecord,
        claim_id: uuid.UUID,
        worker_normalization_generation: int | None = None,
        now_override: datetime | None = None,
    ) -> AttemptIdentity | None:
        """Atomically acquire Path A (clean) or Path B (expired-lease) refresh claim."""
        worker_gen = (
            self._worker_normalization_generation
            if worker_normalization_generation is None
            else worker_normalization_generation
        )
        if source_record.normalization_generation > worker_gen:
            return None

        now_expr = self._sql_now(now_override)
        lease_expires_expr = now_expr + self._refresh_lease

        prior_claim_id = source_record.refresh_claim_id
        prior_attempt_at = source_record.last_refresh_attempt_at
        prior_lease_expires_at = source_record.refresh_lease_expires_at
        prior_last_refresh_status = source_record.last_refresh_status
        prior_cooldown_until = source_record.cooldown_until
        prior_source_status: SourceRecordStatus = source_record.source_status  # type: ignore[assignment]
        prior_api_version = source_record.source_api_version
        prior_source_revision = source_record.source_revision
        prior_snapshot_hash = source_record.source_snapshot_hash
        prior_envelope_hash = source_record.source_envelope_hash
        prior_contract_version = source_record.normalization_contract_version
        prior_norm_generation = source_record.normalization_generation
        prior_obs_hash_version = source_record.observation_hash_version
        prior_obs_set_hash = source_record.observation_set_hash
        prior_write_version = source_record.write_version

        if prior_claim_id is None:
            # Path A: clean un-claimed acquisition
            claim_path_predicate = (
                ProductSourceRecord.refresh_claim_id.is_(None)
                & ProductSourceRecord.refresh_lease_expires_at.is_(None)
                & (ProductSourceRecord.last_refresh_status != "in_progress")
                & (
                    ProductSourceRecord.last_refresh_status.in_(("success",))
                    | ProductSourceRecord.cooldown_until.is_(None)
                    | (ProductSourceRecord.cooldown_until <= now_expr)
                )
            )
        else:
            # Path B: expired-claim takeover
            claim_path_predicate = (
                (ProductSourceRecord.refresh_claim_id == prior_claim_id)
                & (ProductSourceRecord.last_refresh_status == "in_progress")
                & ProductSourceRecord.refresh_lease_expires_at.is_not(None)
                & (ProductSourceRecord.refresh_lease_expires_at <= now_expr)
            )

        claim_stmt = (
            update(ProductSourceRecord)
            .where(
                ProductSourceRecord.id == source_record.id,
                ProductSourceRecord.source_name == _SOURCE_NAME,
                ProductSourceRecord.write_version == prior_write_version,
                ProductSourceRecord.normalization_generation == prior_norm_generation,
                ProductSourceRecord.normalization_generation <= worker_gen,
                (ProductSourceRecord.source_status != "active")
                | (ProductSourceRecord.expires_at <= now_expr),
                claim_path_predicate,
            )
            .values(
                last_refresh_status="in_progress",
                last_refresh_attempt_at=now_expr,
                refresh_claim_id=claim_id,
                refresh_lease_expires_at=lease_expires_expr,
                cooldown_until=None,
                write_version=ProductSourceRecord.write_version + 1,
                updated_at=now_expr,
            )
            .returning(
                ProductSourceRecord.id,
                ProductSourceRecord.product_id,
                ProductSourceRecord.source_product_id,
                ProductSourceRecord.write_version,
                ProductSourceRecord.last_refresh_attempt_at,
                ProductSourceRecord.refresh_lease_expires_at,
            )
        )
        row = (await session.execute(claim_stmt)).first()
        if row is None:
            return None
        return AttemptIdentity(
            attempt_token=claim_id,
            record_id=row.id,
            product_id=row.product_id,
            source_product_id=row.source_product_id,
            prior_source_status=prior_source_status,
            prior_claim_id=prior_claim_id,
            prior_refresh_attempt_at=prior_attempt_at,
            prior_refresh_lease_expires_at=prior_lease_expires_at,
            prior_last_refresh_status=prior_last_refresh_status,
            prior_cooldown_until=prior_cooldown_until,
            prior_source_api_version=prior_api_version,
            prior_source_revision=prior_source_revision,
            prior_source_snapshot_hash=prior_snapshot_hash,
            prior_source_envelope_hash=prior_envelope_hash,
            prior_normalization_contract_version=prior_contract_version,
            prior_normalization_generation=prior_norm_generation,
            prior_observation_hash_version=prior_obs_hash_version,
            prior_observation_set_hash=prior_obs_set_hash,
            expected_write_version=int(row.write_version),
            claimed_attempt_at=_ensure_utc(row.last_refresh_attempt_at),
            claimed_lease_expires_at=_ensure_utc(row.refresh_lease_expires_at),
        )

    async def _replace_source_observations(
        self,
        session: AsyncSession,
        *,
        source_record_id: uuid.UUID,
        normalized: NormalizedProduct,
        now_expr: Any,
    ) -> None:
        """Delete and re-insert source observations, enforcing deterministic key & pre-hash."""
        await session.execute(
            delete(ProductNutritionObservation).where(
                ProductNutritionObservation.source_record_id == source_record_id
            )
        )
        await session.flush()

        observations = normalized.nutrition_observations
        if observations:
            seen_keys: set[tuple[str, int, int]] = set()
            for item in observations:
                key = (item.set_kind, item.set_ordinal, item.observation_ordinal)
                if key in seen_keys:
                    raise ObservationDeterminismError(
                        f"Duplicate normalized observation key {key!r} detected before persistence."
                    )
                seen_keys.add(key)

        if normalized.observation_hash_version is not None:
            computed = compute_observation_set_hash(observations)
            if computed != normalized.observation_set_hash:
                raise ObservationDeterminismError(
                    "Normalized observation_set_hash disagrees with observation list before flush."
                )

        if observations:
            session.add_all(
                [
                    ProductNutritionObservation(
                        source_record_id=source_record_id,
                        set_kind=item.set_kind,
                        set_ordinal=item.set_ordinal,
                        observation_ordinal=item.observation_ordinal,
                        preparation=item.preparation,
                        source_class=item.source_class,
                        basis=item.basis,
                        raw_nutrient_key=item.raw_nutrient_key,
                        raw_basis=item.raw_basis,
                        raw_basis_truncated=item.raw_basis_truncated,
                        raw_basis_value_type=item.raw_basis_value_type,
                        raw_value_text=item.raw_value_text,
                        raw_value_numeric=item.raw_value_numeric,
                        raw_unit=item.raw_unit,
                        raw_modifier=item.raw_modifier,
                        modifier=item.modifier,
                        value_computed_numeric=item.value_computed_numeric,
                        canonical_nutrient_key=item.canonical_nutrient_key,
                        canonical_value_numeric=item.canonical_value_numeric,
                        canonical_unit=item.canonical_unit,
                        eligibility_status=item.eligibility_status,
                        notes=item.notes,
                        created_at=now_expr,
                    )
                    for item in observations
                ]
            )
            await session.flush()

    async def _verify_three_way_observation_hash(
        self,
        session: AsyncSession,
        *,
        source_record_id: uuid.UUID,
        expected_hash_version: str | None,
        expected_hash: str | None,
    ) -> CommittedObservationVerificationResult:
        """Read back stored source_record + observations and enforce 3-way hash equality."""
        if (expected_hash_version is None) != (expected_hash is None):
            raise ObservationIntegrityError(
                "Expected observation_hash_version and observation_set_hash must both be null "
                "or both be non-null."
            )

        row = await session.scalar(
            select(ProductSourceRecord)
            .where(ProductSourceRecord.id == source_record_id)
            .execution_options(populate_existing=True)
        )
        if row is None:
            raise ObservationIntegrityError(
                f"Source record {source_record_id} missing during observation verification."
            )

        if row.observation_hash_version != expected_hash_version or (
            row.observation_set_hash != expected_hash
        ):
            raise ObservationIntegrityError(
                f"Stored source record observation hash metadata mismatch for {source_record_id}: "
                f"expected=({expected_hash_version!r}, {expected_hash!r}), "
                f"actual=({row.observation_hash_version!r}, {row.observation_set_hash!r})."
            )

        db_rows = list(
            (
                await session.scalars(
                    select(ProductNutritionObservation)
                    .where(ProductNutritionObservation.source_record_id == source_record_id)
                    .order_by(
                        ProductNutritionObservation.set_kind.asc(),
                        ProductNutritionObservation.set_ordinal.asc(),
                        ProductNutritionObservation.observation_ordinal.asc(),
                    )
                    .execution_options(populate_existing=True)
                )
            ).all()
        )

        if expected_hash is None:
            if db_rows:
                raise ObservationIntegrityError(
                    f"Source record {source_record_id} has {len(db_rows)} unexpected observation "
                    "rows while observation_set_hash is null."
                )
            return CommittedObservationVerificationResult(
                source_record_id=source_record_id,
                observation_hash_version=None,
                observation_set_hash=None,
                observation_count=0,
                verified=True,
            )

        recomputed_hash = compute_observation_set_hash(db_rows)
        if recomputed_hash != expected_hash or recomputed_hash != row.observation_set_hash:
            raise ObservationIntegrityError(
                f"Three-way observation hash mismatch for source record {source_record_id}: "
                f"expected={expected_hash!r}, stored={row.observation_set_hash!r}, "
                f"recomputed={recomputed_hash!r}."
            )

        return CommittedObservationVerificationResult(
            source_record_id=source_record_id,
            observation_hash_version=row.observation_hash_version,
            observation_set_hash=row.observation_set_hash,
            observation_count=len(db_rows),
            verified=True,
        )

    async def verify_committed_observations_readonly(
        self,
        source_record_id: uuid.UUID,
        *,
        expected_hash_version: str | None = None,
        expected_hash: str | None = None,
        max_serialization_retries: int = 2,
    ) -> CommittedObservationVerificationResult:
        """Execute standalone Branch B zero-write verification in REPEATABLE READ READ ONLY."""
        attempt = 0
        while True:
            attempt += 1
            async with self._session_factory() as session:
                tx = await session.begin()
                try:
                    await session.connection(
                        execution_options={
                            "isolation_level": "REPEATABLE READ",
                            "postgresql_readonly": True,
                        }
                    )
                    row = await session.scalar(
                        select(ProductSourceRecord)
                        .where(ProductSourceRecord.id == source_record_id)
                        .execution_options(populate_existing=True)
                    )
                    if row is None:
                        raise ObservationIntegrityError(
                            f"Source record {source_record_id} does not exist."
                        )
                    target_version = (
                        row.observation_hash_version
                        if expected_hash_version is None
                        else expected_hash_version
                    )
                    target_hash = (
                        row.observation_set_hash if expected_hash is None else expected_hash
                    )
                    result = await self._verify_three_way_observation_hash(
                        session,
                        source_record_id=source_record_id,
                        expected_hash_version=target_version,
                        expected_hash=target_hash,
                    )
                except DBAPIError as exc:
                    await tx.rollback()
                    sqlstate = getattr(exc.orig, "sqlstate", None)
                    if sqlstate == "40001" and attempt <= max_serialization_retries:
                        continue
                    raise
                except Exception:
                    await tx.rollback()
                    raise
                else:
                    await tx.rollback()
                    return result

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
            allow_v3_fallback=(self._v36_scoring_engine_version == "v3.0.0"),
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
                    scoring_exposed=self._scoring_public_exposure_enabled,
                )
            return build_lookup_result_from_models(
                product,
                source_record,
                freshness_warning=True,
                cache_status="stale_fallback",
                stale_reason=_format_stale_reason(source_record.last_refresh_status),
                scoring_exposed=self._scoring_public_exposure_enabled,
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

    def _product_update_values(
        self,
        normalized: NormalizedProduct,
        *,
        field_states_dict: dict[str, str],
        now_expr: Any,
    ) -> dict[str, Any]:
        """Build the shared Product column update dictionary without duplication."""
        return {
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
            "updated_at": now_expr,
        }

    def _identity_fencing_predicates(self, identity: AttemptIdentity) -> tuple[Any, ...]:
        """Return complete AttemptIdentity SQL predicates shared by P3 and Branch D."""
        return (
            ProductSourceRecord.id == identity.record_id,
            ProductSourceRecord.refresh_claim_id == identity.attempt_token,
            ProductSourceRecord.last_refresh_status == "in_progress",
            ProductSourceRecord.write_version == identity.expected_write_version,
            ProductSourceRecord.source_api_version == identity.prior_source_api_version,
            ProductSourceRecord.source_revision == identity.prior_source_revision,
            ProductSourceRecord.normalization_contract_version
            == identity.prior_normalization_contract_version,
            ProductSourceRecord.normalization_generation == identity.prior_normalization_generation,
            _nullable_col_eq(
                ProductSourceRecord.source_snapshot_hash,
                identity.prior_source_snapshot_hash,
            ),
            _nullable_col_eq(
                ProductSourceRecord.source_envelope_hash,
                identity.prior_source_envelope_hash,
            ),
            _nullable_col_eq(
                ProductSourceRecord.observation_hash_version,
                identity.prior_observation_hash_version,
            ),
            _nullable_col_eq(
                ProductSourceRecord.observation_set_hash,
                identity.prior_observation_set_hash,
            ),
        )

    async def _persist_cache_miss_or_p2_conflict(
        self,
        *,
        fetched: OFFFetchedProduct,
        normalized: NormalizedProduct,
        outcome: Literal["found", "found_with_warnings"],
        validated: ValidatedBarcode,
        miss_attempt_started_at: datetime,
        now_override: datetime | None = None,
    ) -> ProductLookupResult:
        """Execute strict Revision 19 5-step cache-miss insert and P2 conflict resolution."""
        now_expr = self._sql_now(now_override)
        expires_expr = now_expr + self._cache_ttl
        field_states_dict = normalized.field_states_dict()
        source_warnings_list = normalized.source_warnings_list()
        raw_payload_value = self._raw_payload_sql_value(normalized)
        fenced_loss = False

        committed_result_meta: (
            tuple[datetime, datetime, datetime, int, _CommittedDeterministicContext | None, bool]
            | None
        ) = None
        async with self._session_factory() as session:
            tx = await session.begin()
            try:
                # Step 1: Ensure Product row exists without unsafe ON CONFLICT DO UPDATE
                await session.execute(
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
                        created_at=now_expr,
                        updated_at=now_expr,
                    )
                    .on_conflict_do_nothing(constraint="uq_products_gtin14")
                )

                # Step 2: Acquire global lock 1 -> products FOR NO KEY UPDATE
                product_id = (
                    await session.execute(
                        select(Product.id)
                        .where(Product.gtin14 == normalized.gtin14)
                        .with_for_update(key_share=True)
                    )
                ).scalar_one()

                # Step 3 (P2a): Attempt clean source_record insert via ON CONFLICT DO NOTHING
                inserted_row = (
                    await session.execute(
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
                            retrieved_at=now_expr,
                            normalized_at=now_expr,
                            expires_at=expires_expr,
                            last_refresh_attempt_at=miss_attempt_started_at,
                            last_refresh_status="success",
                            refresh_claim_id=None,
                            refresh_lease_expires_at=None,
                            cooldown_until=None,
                            write_version=1,
                            source_revision=1,
                            source_snapshot_hash=normalized.source_snapshot_hash,
                            source_envelope_hash=normalized.source_envelope_hash,
                            normalization_contract_version=normalized.normalization_contract_version,
                            normalization_generation=normalized.normalization_generation,
                            observation_hash_version=normalized.observation_hash_version,
                            observation_set_hash=normalized.observation_set_hash,
                            raw_payload=raw_payload_value,
                            created_at=now_expr,
                            updated_at=now_expr,
                        )
                        .on_conflict_do_nothing(constraint="uq_source_record_product_source")
                        .returning(
                            ProductSourceRecord.id,
                            ProductSourceRecord.retrieved_at,
                            ProductSourceRecord.normalized_at,
                            ProductSourceRecord.expires_at,
                            ProductSourceRecord.write_version,
                        )
                    )
                ).first()

                if inserted_row is not None:
                    await session.execute(
                        update(Product)
                        .where(Product.id == product_id)
                        .values(
                            **self._product_update_values(
                                normalized,
                                field_states_dict=field_states_dict,
                                now_expr=now_expr,
                            )
                        )
                    )
                    await self._replace_product_children(
                        session,
                        product_id=product_id,
                        normalized=normalized,
                        now=now_expr,
                    )
                    await self._replace_source_observations(
                        session,
                        source_record_id=inserted_row.id,
                        normalized=normalized,
                        now_expr=now_expr,
                    )
                    await self._verify_three_way_observation_hash(
                        session,
                        source_record_id=inserted_row.id,
                        expected_hash_version=normalized.observation_hash_version,
                        expected_hash=normalized.observation_set_hash,
                    )
                    (
                        scoring_summary,
                        det_ctx,
                    ) = await self._evaluate_and_persist_scoring_with_context(
                        session,
                        product_id=product_id,
                        source_record_id=inserted_row.id,
                        now_expr=now_expr,
                        raw_payload_override=fetched.raw_payload,
                    )
                    await self._append_provenance_log(
                        session,
                        product_id=product_id,
                        submitted_barcode=validated.submitted,
                        gtin14=validated.gtin14,
                        outcome=outcome,
                        http_status=fetched.http_status,
                        response_ms=fetched.elapsed_ms,
                        error_detail=None,
                        fetched_at=now_expr,
                    )
                    await tx.commit()
                    committed_result_meta = (
                        _ensure_utc(inserted_row.retrieved_at),
                        _ensure_utc(inserted_row.normalized_at),
                        _ensure_utc(inserted_row.expires_at),
                        int(inserted_row.write_version),
                        det_ctx,
                        False,
                    )
                else:
                    # Step 4: Conflict -> acquire global lock 2 (product_source_records FOR UPDATE)
                    existing = (
                        await session.scalars(
                            select(ProductSourceRecord)
                            .where(
                                ProductSourceRecord.product_id == product_id,
                                ProductSourceRecord.source_name == _SOURCE_NAME,
                            )
                            .with_for_update()
                            .execution_options(populate_existing=True)
                        )
                    ).one()
                    current_db_now = await self._effective_now(session, now_override)

                    # Step 5: Mutually exclusive P2 conflict classification
                    p2_outcome = classify_p2_conflict(
                        existing,
                        normalized=normalized,
                        now=current_db_now,
                    )

                    if p2_outcome == "p2_malformed":
                        raise MalformedClaimStateError(
                            f"Malformed claim state or normalization metadata on conflicted "
                            f"source record {existing.id}.",
                            gtin14=validated.gtin14,
                            record_id=existing.id,
                        )

                    if p2_outcome == "p2_b_replay_verified":
                        if existing.observation_hash_version is not None:
                            await self._verify_three_way_observation_hash(
                                session,
                                source_record_id=existing.id,
                                expected_hash_version=existing.observation_hash_version,
                                expected_hash=existing.observation_set_hash,
                            )
                        loaded_product, loaded_source = await self._load_product_with_source(
                            session,
                            validated.gtin14,
                            include_children=True,
                        )
                        assert loaded_product is not None and loaded_source is not None
                        materialized = build_lookup_result_from_models(
                            loaded_product,
                            loaded_source,
                            freshness_warning=False,
                            cache_status="fresh_hit",
                            scoring_exposed=self._scoring_public_exposure_enabled,
                        )
                        await tx.rollback()
                        return materialized

                    if p2_outcome == "p2_d_blocked":
                        loaded_product, loaded_source = await self._load_product_with_source(
                            session,
                            validated.gtin14,
                            include_children=True,
                        )
                        assert loaded_product is not None and loaded_source is not None
                        emit_operational_event(
                            logger,
                            event="product_refresh_cooldown_skipped",
                            gtin14=validated.gtin14,
                            source_status=loaded_source.source_status,
                            conflict_path=True,
                        )
                        if loaded_source.source_status == "active":
                            materialized = self._result_from_loaded_bundle(
                                product=loaded_product,
                                source_record=loaded_source,
                                validated=validated,
                                now=current_db_now,
                            )
                            await tx.rollback()
                            return materialized
                        reason: NotFoundReason = (
                            "non_food"
                            if loaded_source.source_status == "invalidated_non_food"
                            else "not_found"
                        )
                        await tx.rollback()
                        raise ProductNotFoundError(
                            f"Cached product for GTIN-14 {validated.gtin14} is "
                            f"{loaded_source.source_status}.",
                            gtin14=validated.gtin14,
                            submitted_barcode=validated.submitted,
                            reason=reason,
                        )

                    # p2_outcome == "p2_c_cas_replace": safe conditional CAS replacement
                    snapshot_changed = (
                        existing.source_api_version != normalized.source_api_version
                        or existing.source_snapshot_hash is None
                        or normalized.source_snapshot_hash is None
                        or existing.source_snapshot_hash != normalized.source_snapshot_hash
                    )
                    next_source_revision = (
                        existing.source_revision + 1
                        if snapshot_changed
                        else existing.source_revision
                    )
                    cas_row = (
                        await session.execute(
                            update(ProductSourceRecord)
                            .where(
                                ProductSourceRecord.id == existing.id,
                                ProductSourceRecord.write_version == existing.write_version,
                                ProductSourceRecord.normalization_generation
                                <= normalized.normalization_generation,
                                (ProductSourceRecord.source_status != "active")
                                | (ProductSourceRecord.expires_at <= now_expr),
                                (ProductSourceRecord.last_refresh_status != "in_progress")
                                | (
                                    ProductSourceRecord.refresh_lease_expires_at.is_not(None)
                                    & (ProductSourceRecord.refresh_lease_expires_at <= now_expr)
                                ),
                                ProductSourceRecord.last_refresh_status.in_(
                                    ("success", "in_progress")
                                )
                                | ProductSourceRecord.cooldown_until.is_(None)
                                | (ProductSourceRecord.cooldown_until <= now_expr),
                            )
                            .values(
                                source_product_id=normalized.source_product_id,
                                source_api_version=normalized.source_api_version,
                                source_schema_version=normalized.source_schema_version,
                                source_language=normalized.source_language,
                                source_last_modified_at=normalized.source_last_modified_at,
                                source_status="active",
                                source_warnings=source_warnings_list,
                                retrieved_at=now_expr,
                                normalized_at=now_expr,
                                expires_at=expires_expr,
                                last_refresh_attempt_at=miss_attempt_started_at,
                                last_refresh_status="success",
                                refresh_claim_id=None,
                                refresh_lease_expires_at=None,
                                cooldown_until=None,
                                write_version=ProductSourceRecord.write_version + 1,
                                source_revision=next_source_revision,
                                source_snapshot_hash=normalized.source_snapshot_hash,
                                source_envelope_hash=normalized.source_envelope_hash,
                                normalization_contract_version=(
                                    normalized.normalization_contract_version
                                ),
                                normalization_generation=normalized.normalization_generation,
                                observation_hash_version=normalized.observation_hash_version,
                                observation_set_hash=normalized.observation_set_hash,
                                raw_payload=raw_payload_value,
                                updated_at=now_expr,
                            )
                            .returning(
                                ProductSourceRecord.id,
                                ProductSourceRecord.retrieved_at,
                                ProductSourceRecord.normalized_at,
                                ProductSourceRecord.expires_at,
                                ProductSourceRecord.write_version,
                            )
                        )
                    ).first()

                    if cas_row is None:
                        fenced_loss = True
                        await tx.rollback()
                    else:
                        await session.execute(
                            update(Product)
                            .where(Product.id == product_id)
                            .values(
                                **self._product_update_values(
                                    normalized,
                                    field_states_dict=field_states_dict,
                                    now_expr=now_expr,
                                )
                            )
                        )
                        await self._replace_product_children(
                            session,
                            product_id=product_id,
                            normalized=normalized,
                            now=now_expr,
                        )
                        await self._replace_source_observations(
                            session,
                            source_record_id=cas_row.id,
                            normalized=normalized,
                            now_expr=now_expr,
                        )
                        await self._verify_three_way_observation_hash(
                            session,
                            source_record_id=cas_row.id,
                            expected_hash_version=normalized.observation_hash_version,
                            expected_hash=normalized.observation_set_hash,
                        )
                        _, det_ctx = await self._evaluate_and_persist_scoring_with_context(
                            session,
                            product_id=product_id,
                            source_record_id=cas_row.id,
                            now_expr=now_expr,
                            raw_payload_override=fetched.raw_payload,
                        )
                        await self._append_provenance_log(
                            session,
                            product_id=product_id,
                            submitted_barcode=validated.submitted,
                            gtin14=validated.gtin14,
                            outcome=outcome,
                            http_status=fetched.http_status,
                            response_ms=fetched.elapsed_ms,
                            error_detail=None,
                            fetched_at=now_expr,
                        )
                        await tx.commit()
                        committed_result_meta = (
                            _ensure_utc(cas_row.retrieved_at),
                            _ensure_utc(cas_row.normalized_at),
                            _ensure_utc(cas_row.expires_at),
                            int(cas_row.write_version),
                            det_ctx,
                            True,
                        )
            except Exception:
                if tx.is_active:
                    await tx.rollback()
                raise

        if committed_result_meta is not None:
            ret_at, norm_at, exp_at, src_wv, det_ctx, was_cas = committed_result_meta
            return await self._finalize_after_tx1_commit(
                normalized=normalized,
                validated=validated,
                retrieved_at=ret_at,
                normalized_at=norm_at,
                expires_at=exp_at,
                expected_source_write_version=src_wv,
                det_ctx=det_ctx,
                cache_status="cache_miss_fetched",
                event_name="product_lookup_cache_miss_fetched",
                cas_replace=was_cas,
                now_override=now_override,
            )

        assert fenced_loss is True
        fence_ts = await self._standalone_effective_now(now_override)
        await self._record_isolated_provenance_log(
            product_id=None,
            submitted_barcode=validated.submitted,
            gtin14=validated.gtin14,
            outcome=outcome,
            http_status=fetched.http_status,
            response_ms=fetched.elapsed_ms,
            error_detail=None,
            fetched_at=fence_ts,
        )
        return await self._serve_after_fenced_loss(validated=validated, now=fence_ts)

    async def _standalone_effective_now(self, now_override: datetime | None = None) -> datetime:
        """Read effective DB/injected clock outside an outer transaction."""
        if now_override is not None:
            return _ensure_utc(now_override)
        if not self._use_db_clock:
            return self._current_time()
        async with self._session_factory() as session:
            return await self._effective_now(session, None)

    async def _persist_fenced_refresh_success(
        self,
        *,
        identity: AttemptIdentity,
        snapshot_result: FetchedSnapshotResult,
        now_override: datetime | None = None,
    ) -> ProductLookupResult:
        """Persist P3 fenced refresh across A1/A2a/A2b/A-Renewal/Branch-C branches."""
        fetched = snapshot_result.fetched
        normalized = snapshot_result.normalized
        outcome = snapshot_result.outcome
        validated = snapshot_result.validated

        # Monotonic generation enforcement prior to DB write
        if normalized.normalization_generation < identity.prior_normalization_generation:
            fence_ts = await self._standalone_effective_now(now_override)
            await self._record_isolated_provenance_log(
                product_id=identity.product_id,
                submitted_barcode=validated.submitted,
                gtin14=validated.gtin14,
                outcome=outcome,
                http_status=fetched.http_status,
                response_ms=fetched.elapsed_ms,
                error_detail="normalization_generation_downgrade_fenced",
                fetched_at=fence_ts,
            )
            return await self._serve_after_fenced_loss(validated=validated, now=fence_ts)

        now_expr = self._sql_now(now_override)
        expires_expr = now_expr + self._cache_ttl
        field_states_dict = normalized.field_states_dict()
        source_warnings_list = normalized.source_warnings_list()
        raw_payload_value = self._raw_payload_sql_value(normalized)
        fenced_out = False
        committed_refresh_meta: (
            tuple[datetime, datetime, datetime, int, _CommittedDeterministicContext | None] | None
        ) = None
        async with self._session_factory() as session:
            tx = await session.begin()
            try:
                # Global lock order 1: products FOR NO KEY UPDATE
                locked_prod_id = await session.scalar(
                    select(Product.id)
                    .where(Product.id == identity.product_id)
                    .with_for_update(key_share=True)
                )
                # Global lock order 2: product_source_records FOR UPDATE
                locked_src = await session.scalar(
                    select(ProductSourceRecord)
                    .where(ProductSourceRecord.id == identity.record_id)
                    .with_for_update()
                    .execution_options(populate_existing=True)
                )
                current_db_now = await self._effective_now(session, now_override)

                if (
                    locked_prod_id is None
                    or locked_src is None
                    or locked_src.refresh_claim_id != identity.attempt_token
                    or locked_src.last_refresh_status != "in_progress"
                    or locked_src.write_version != identity.expected_write_version
                    or locked_src.refresh_lease_expires_at is None
                    or _ensure_utc(locked_src.refresh_lease_expires_at) <= current_db_now
                    or locked_src.source_api_version != identity.prior_source_api_version
                    or locked_src.source_revision != identity.prior_source_revision
                    or locked_src.normalization_contract_version
                    != identity.prior_normalization_contract_version
                    or locked_src.normalization_generation
                    != identity.prior_normalization_generation
                    or locked_src.source_snapshot_hash != identity.prior_source_snapshot_hash
                    or locked_src.source_envelope_hash != identity.prior_source_envelope_hash
                    or locked_src.observation_hash_version
                    != identity.prior_observation_hash_version
                    or locked_src.observation_set_hash != identity.prior_observation_set_hash
                ):
                    fenced_out = True

                if fenced_out:
                    await tx.rollback()
                else:
                    same_api = normalized.source_api_version == identity.prior_source_api_version
                    same_snapshot = (
                        same_api
                        and normalized.source_snapshot_hash is not None
                        and identity.prior_source_snapshot_hash is not None
                        and normalized.source_snapshot_hash == identity.prior_source_snapshot_hash
                    )
                    same_contract = (
                        normalized.normalization_contract_version
                        == identity.prior_normalization_contract_version
                        and normalized.normalization_generation
                        == identity.prior_normalization_generation
                    )
                    same_obs_hash = (
                        normalized.observation_hash_version
                        == identity.prior_observation_hash_version
                        and normalized.observation_set_hash == identity.prior_observation_set_hash
                    )

                    if (
                        same_snapshot
                        and same_contract
                        and not same_obs_hash
                        and identity.prior_observation_set_hash is not None
                        and identity.prior_source_status == "active"
                    ):
                        raise ObservationDeterminismError(
                            f"Determinism failure for source record {identity.record_id}: "
                            "identical snapshot and contract produced differing observation_set_hash."
                        )

                    is_renewal = (
                        same_snapshot
                        and same_contract
                        and same_obs_hash
                        and identity.prior_source_status == "active"
                    )
                    if is_renewal and identity.prior_observation_hash_version is not None:
                        # Step 8 read-only 3-way check on existing children before renewing lease
                        await self._verify_three_way_observation_hash(
                            session,
                            source_record_id=identity.record_id,
                            expected_hash_version=identity.prior_observation_hash_version,
                            expected_hash=identity.prior_observation_set_hash,
                        )

                    next_revision = (
                        identity.prior_source_revision
                        if same_snapshot
                        else identity.prior_source_revision + 1
                    )
                    update_values: dict[str, Any] = {
                        "source_product_id": normalized.source_product_id,
                        "source_api_version": normalized.source_api_version,
                        "source_schema_version": normalized.source_schema_version,
                        "source_language": normalized.source_language,
                        "source_last_modified_at": normalized.source_last_modified_at,
                        "source_status": "active",
                        "source_warnings": source_warnings_list,
                        "retrieved_at": now_expr,
                        "expires_at": expires_expr,
                        "last_refresh_attempt_at": identity.claimed_attempt_at,
                        "last_refresh_status": "success",
                        "refresh_claim_id": None,
                        "refresh_lease_expires_at": None,
                        "cooldown_until": None,
                        "write_version": ProductSourceRecord.write_version + 1,
                        "source_revision": next_revision,
                        "source_envelope_hash": normalized.source_envelope_hash,
                        "updated_at": now_expr,
                    }
                    if not is_renewal:
                        update_values.update(
                            {
                                "normalized_at": now_expr,
                                "source_snapshot_hash": normalized.source_snapshot_hash,
                                "normalization_contract_version": (
                                    normalized.normalization_contract_version
                                ),
                                "normalization_generation": normalized.normalization_generation,
                                "observation_hash_version": normalized.observation_hash_version,
                                "observation_set_hash": normalized.observation_set_hash,
                                "raw_payload": raw_payload_value,
                            }
                        )

                    fenced_row = (
                        await session.execute(
                            update(ProductSourceRecord)
                            .where(
                                *self._identity_fencing_predicates(identity),
                                ProductSourceRecord.refresh_lease_expires_at.is_not(None),
                                ProductSourceRecord.refresh_lease_expires_at > now_expr,
                                ProductSourceRecord.normalization_generation
                                <= normalized.normalization_generation,
                            )
                            .values(**update_values)
                            .returning(
                                ProductSourceRecord.product_id,
                                ProductSourceRecord.retrieved_at,
                                ProductSourceRecord.normalized_at,
                                ProductSourceRecord.expires_at,
                                ProductSourceRecord.write_version,
                            )
                        )
                    ).first()

                    if fenced_row is None:
                        fenced_out = True
                        await tx.rollback()
                    else:
                        if not is_renewal:
                            await session.execute(
                                update(Product)
                                .where(Product.id == fenced_row.product_id)
                                .values(
                                    **self._product_update_values(
                                        normalized,
                                        field_states_dict=field_states_dict,
                                        now_expr=now_expr,
                                    )
                                )
                            )
                            await self._replace_product_children(
                                session,
                                product_id=fenced_row.product_id,
                                normalized=normalized,
                                now=now_expr,
                            )
                            await self._replace_source_observations(
                                session,
                                source_record_id=identity.record_id,
                                normalized=normalized,
                                now_expr=now_expr,
                            )
                            await self._verify_three_way_observation_hash(
                                session,
                                source_record_id=identity.record_id,
                                expected_hash_version=normalized.observation_hash_version,
                                expected_hash=normalized.observation_set_hash,
                            )
                        _, det_ctx = await self._evaluate_and_persist_scoring_with_context(
                            session,
                            product_id=fenced_row.product_id,
                            source_record_id=identity.record_id,
                            now_expr=now_expr,
                            raw_payload_override=fetched.raw_payload,
                        )
                        await self._append_provenance_log(
                            session,
                            product_id=fenced_row.product_id,
                            submitted_barcode=validated.submitted,
                            gtin14=validated.gtin14,
                            outcome=outcome,
                            http_status=fetched.http_status,
                            response_ms=fetched.elapsed_ms,
                            error_detail=None,
                            fetched_at=now_expr,
                        )
                        await tx.commit()
                        committed_refresh_meta = (
                            _ensure_utc(fenced_row.retrieved_at),
                            _ensure_utc(fenced_row.normalized_at),
                            _ensure_utc(fenced_row.expires_at),
                            int(fenced_row.write_version),
                            det_ctx,
                        )
            except Exception:
                if tx.is_active:
                    await tx.rollback()
                raise

        if committed_refresh_meta is not None:
            ret_at, norm_at, exp_at, src_wv, det_ctx = committed_refresh_meta
            return await self._finalize_after_tx1_commit(
                normalized=normalized,
                validated=validated,
                retrieved_at=ret_at,
                normalized_at=norm_at,
                expires_at=exp_at,
                expected_source_write_version=src_wv,
                det_ctx=det_ctx,
                cache_status="refreshed",
                event_name="product_lookup_refreshed",
                cas_replace=False,
                now_override=now_override,
            )

        assert fenced_out is True
        fence_ts = await self._standalone_effective_now(now_override)
        await self._record_isolated_provenance_log(
            product_id=identity.product_id,
            submitted_barcode=validated.submitted,
            gtin14=validated.gtin14,
            outcome=outcome,
            http_status=fetched.http_status,
            response_ms=fetched.elapsed_ms,
            error_detail=None,
            fetched_at=fence_ts,
        )
        return await self._serve_after_fenced_loss(validated=validated, now=fence_ts)

    async def _persist_fenced_refresh_failure(
        self,
        *,
        identity: AttemptIdentity,
        classification: FailureClassification,
        validated: ValidatedBarcode,
        response_ms: int,
        now_override: datetime | None = None,
    ) -> ProductLookupResult:
        """Persist Branch D failure with complete identity fence and cooldown_until separation."""
        now_expr = self._sql_now(now_override)
        new_source_status = classification.source_status_override or identity.prior_source_status
        new_cooldown_expr = (
            (now_expr + self._failure_cooldown) if classification.sets_cooldown else None
        )
        fenced_out = False
        loaded_result: ProductLookupResult | None = None

        async with self._session_factory() as session:
            tx = await session.begin()
            try:
                # Global lock order 1: products FOR NO KEY UPDATE
                await session.execute(
                    select(Product.id)
                    .where(Product.id == identity.product_id)
                    .with_for_update(key_share=True)
                )
                fenced_stmt = (
                    update(ProductSourceRecord)
                    .where(
                        *self._identity_fencing_predicates(identity),
                        ProductSourceRecord.refresh_lease_expires_at.is_not(None),
                        ProductSourceRecord.refresh_lease_expires_at > now_expr,
                    )
                    .values(
                        source_status=new_source_status,
                        last_refresh_status=classification.last_refresh_status,
                        refresh_claim_id=None,
                        refresh_lease_expires_at=None,
                        last_refresh_attempt_at=identity.claimed_attempt_at,
                        cooldown_until=new_cooldown_expr,
                        write_version=ProductSourceRecord.write_version + 1,
                        updated_at=now_expr,
                    )
                    .returning(ProductSourceRecord.product_id)
                )
                matched_product_id = (await session.execute(fenced_stmt)).scalar_one_or_none()
                if matched_product_id is None:
                    fenced_out = True
                    await tx.rollback()
                else:
                    if classification.is_not_found:
                        await session.execute(
                            update(Product)
                            .where(Product.id == matched_product_id)
                            .values(
                                current_scoring_result_id=None,
                                updated_at=now_expr,
                            )
                        )
                    await self._append_provenance_log(
                        session,
                        product_id=matched_product_id,
                        submitted_barcode=validated.submitted,
                        gtin14=validated.gtin14,
                        outcome=classification.provenance_outcome,
                        http_status=classification.http_status,
                        response_ms=response_ms,
                        error_detail=classification.error_detail,
                        fetched_at=now_expr,
                    )
                    if not classification.is_not_found and identity.prior_source_status == "active":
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
                                stale_reason=_format_stale_reason(
                                    classification.last_refresh_status
                                ),
                                scoring_exposed=self._scoring_public_exposure_enabled,
                            )
                    await tx.commit()
            except Exception:
                if tx.is_active:
                    await tx.rollback()
                raise

        if fenced_out:
            fence_ts = await self._standalone_effective_now(now_override)
            await self._record_isolated_provenance_log(
                product_id=identity.product_id,
                submitted_barcode=validated.submitted,
                gtin14=validated.gtin14,
                outcome=classification.provenance_outcome,
                http_status=classification.http_status,
                response_ms=response_ms,
                error_detail=classification.error_detail,
                fetched_at=fence_ts,
            )
            emit_operational_event(
                logger,
                event="product_refresh_fenced_out",
                level=logging.WARNING,
                gtin14=validated.gtin14,
                outcome=classification.provenance_outcome,
            )
            return await self._serve_after_fenced_loss(validated=validated, now=fence_ts)

        emit_operational_event(
            logger,
            event="product_refresh_failed",
            level=logging.WARNING,
            gtin14=validated.gtin14,
            outcome=classification.provenance_outcome,
            sets_cooldown=classification.sets_cooldown,
            source_status=classification.source_status_override or identity.prior_source_status,
            served_stale_fallback=loaded_result is not None,
        )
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
        validate_claim_state_invariants(source_record, gtin14=validated.gtin14)
        return self._result_from_loaded_bundle(
            product=product,
            source_record=source_record,
            validated=validated,
            now=now,
        )

    async def lookup(self, raw_barcode: str) -> ProductLookupResult:
        """Look up a food product by raw barcode with cache-first, fenced OFF orchestration."""
        validated = validate_lookup_barcode(raw_barcode)

        async with self._session_factory() as session:
            (
                product,
                source_record,
                extracted_categories,
                current_now,
            ) = await self._load_fresh_hit_bundle(session, validated.gtin14)
            if product is not None and source_record is not None:
                validate_claim_state_invariants(source_record, gtin14=validated.gtin14)
                if source_record.source_status == "active" and current_now < _ensure_utc(
                    source_record.expires_at
                ):
                    emit_operational_event(
                        logger,
                        event="product_lookup_fresh_hit",
                        gtin14=validated.gtin14,
                        locked=False,
                    )
                    return build_lookup_result_from_models(
                        product,
                        source_record,
                        freshness_warning=False,
                        cache_status="fresh_hit",
                        scoring_exposed=self._scoring_public_exposure_enabled,
                        categories_tags_override=extracted_categories,
                    )

        claim_identity: AttemptIdentity | None = None
        miss_attempt_started_at: datetime | None = None

        async with self._lock_registry.acquire(validated.gtin14):
            async with self._session_factory() as session, session.begin():
                current_now = await self._effective_now(session, None)
                product, source_record = await self._load_product_with_source(
                    session,
                    validated.gtin14,
                    include_children=False,
                    lock_for_claim=True,
                )
                if product is not None and source_record is not None:
                    validate_claim_state_invariants(source_record, gtin14=validated.gtin14)
                    # Fresh-record protection: serve fresh active records without HTTP refresh
                    if source_record.source_status == "active" and current_now < _ensure_utc(
                        source_record.expires_at
                    ):
                        loaded_product, loaded_source = await self._load_product_with_source(
                            session,
                            validated.gtin14,
                            include_children=True,
                        )
                        assert loaded_product is not None and loaded_source is not None
                        emit_operational_event(
                            logger,
                            event="product_lookup_fresh_hit",
                            gtin14=validated.gtin14,
                            locked=True,
                        )
                        return build_lookup_result_from_models(
                            loaded_product,
                            loaded_source,
                            freshness_warning=False,
                            cache_status="fresh_hit",
                            scoring_exposed=self._scoring_public_exposure_enabled,
                        )

                    claim_id = uuid.uuid4()
                    claim_identity = await self._attempt_refresh_claim(
                        session,
                        source_record=source_record,
                        claim_id=claim_id,
                    )
                    if claim_identity is None:
                        loaded_product, loaded_source = await self._load_product_with_source(
                            session,
                            validated.gtin14,
                            include_children=True,
                        )
                        assert loaded_product is not None and loaded_source is not None
                        emit_operational_event(
                            logger,
                            event="product_refresh_cooldown_skipped",
                            gtin14=validated.gtin14,
                            source_status=loaded_source.source_status,
                            conflict_path=False,
                        )
                        return self._result_from_loaded_bundle(
                            product=loaded_product,
                            source_record=loaded_source,
                            validated=validated,
                            now=current_now,
                        )
                    existing_product_id: uuid.UUID | None = product.id
                else:
                    existing_product_id = None if product is None else product.id
                    miss_attempt_started_at = current_now

            if claim_identity is None:
                assert miss_attempt_started_at is not None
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
                    attempt_at = await self._standalone_effective_now(None)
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
                    emit_operational_event(
                        logger,
                        event="product_lookup_miss_failed",
                        level=logging.WARNING,
                        gtin14=validated.gtin14,
                        outcome=classification.provenance_outcome,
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

                return await self._persist_cache_miss_or_p2_conflict(
                    fetched=fetched,
                    normalized=normalized,
                    outcome=outcome,
                    validated=validated,
                    miss_attempt_started_at=miss_attempt_started_at,
                )

        # Option B: lock released before OFF HTTP call for stale / invalidated refresh claims.
        assert claim_identity is not None
        lookup_barcode = select_off_lookup_barcode(validated, claim_identity.source_product_id)
        started = time.monotonic()
        try:
            fetched, normalized, outcome = await self._fetch_and_normalize(
                lookup_barcode=lookup_barcode,
                validated=validated,
            )
        except (OFFIntegrationError, NormalizationError) as exc:
            classification = classify_off_failure(exc)
            elapsed_ms = max(0, round((time.monotonic() - started) * 1000))
            return await self._persist_fenced_refresh_failure(
                identity=claim_identity,
                classification=classification,
                validated=validated,
                response_ms=elapsed_ms,
            )

        return await self._persist_fenced_refresh_success(
            identity=claim_identity,
            snapshot_result=FetchedSnapshotResult(
                fetched=fetched,
                normalized=normalized,
                outcome=outcome,
                validated=validated,
            ),
        )

    async def backfill_product_scoring_in_tx(
        self,
        session: AsyncSession,
        *,
        product_id: uuid.UUID,
        source_record_id: uuid.UUID,
        now_override: datetime | None = None,
    ) -> ScoringResultRecord | None:
        """Compute and persist scoring inside a caller-held product/source lock transaction.

        Caller MUST hold ``products FOR NO KEY UPDATE`` before ``product_source_records FOR UPDATE``
        (accepted Proposal B Rev19 global lock order) and construct this service with
        ``scoring_compute_enabled=True``.
        """
        if not self._scoring_compute_enabled:
            raise RuntimeError(
                "backfill_product_scoring_in_tx requires scoring_compute_enabled=True."
            )
        await self._evaluate_and_persist_scoring(
            session,
            product_id=product_id,
            source_record_id=source_record_id,
            now_expr=self._sql_now(now_override),
        )
        return await session.scalar(
            select(ScoringResultRecord)
            .join(Product, Product.current_scoring_result_id == ScoringResultRecord.id)
            .where(Product.id == product_id)
        )

    async def upgrade_legacy_v3_product_from_off(
        self,
        *,
        gtin14: str,
        now_override: datetime | None = None,
    ) -> ScoringResultRecord | None:
        """Controlled offline upgrade of a persisted legacy OFF v3 product to v3.6 + v2.0.0."""
        validated = validate_barcode(gtin14)
        async with self._lock_registry.acquire(validated.gtin14):
            # Step 1: check candidate metadata cleanly before making network call
            async with self._session_factory() as session:
                row = (
                    await session.execute(
                        select(Product, ProductSourceRecord)
                        .join(
                            ProductSourceRecord,
                            ProductSourceRecord.product_id == Product.id,
                        )
                        .where(
                            Product.gtin14 == validated.gtin14,
                            ProductSourceRecord.source_name == _SOURCE_NAME,
                        )
                        .execution_options(populate_existing=True)
                    )
                ).first()
                if row is None:
                    return None
                _, src = row
                if src.source_status != "active" or src.source_api_version == "v3.6":
                    return None
                lookup_barcode = select_off_lookup_barcode(validated, src.source_product_id)

            # Step 2: rate-limited OFF v3.6 fetch outside DB locks
            fetched = await self._off_client.fetch_product(
                lookup_barcode=lookup_barcode,
                expected_gtin14=validated.gtin14,
            )
            normalized = normalize_product(fetched)
            if normalized.source_api_version != "v3.6":
                raise ObservationIntegrityError(
                    f"Upgrade expected v3.6 payload for {validated.gtin14}, "
                    f"got {normalized.source_api_version!r}."
                )

            now_expr = self._sql_now(now_override)
            expires_expr = now_expr + self._cache_ttl
            field_states_dict = normalized.field_states_dict()
            source_warnings_list = json.loads(normalized.source_warnings_json)
            raw_payload_value = parse_bounded_json_text(
                dumps_exact_json(fetched.raw_payload),
                parse_float="float",
                reject_duplicate_keys=False,
                require_object_root=True,
            )

            # Step 3: apply upgrade under global lock order (products -> source_records)
            async with self._session_factory() as session:
                tx = await session.begin()
                try:
                    locked_product = await session.scalar(
                        select(Product)
                        .where(Product.gtin14 == validated.gtin14)
                        .with_for_update(key_share=True)
                        .execution_options(populate_existing=True)
                    )
                    if locked_product is None:
                        await tx.rollback()
                        return None
                    locked_source = await session.scalar(
                        select(ProductSourceRecord)
                        .where(
                            ProductSourceRecord.product_id == locked_product.id,
                            ProductSourceRecord.source_name == _SOURCE_NAME,
                        )
                        .with_for_update()
                        .execution_options(populate_existing=True)
                    )
                    if locked_source is None or locked_source.source_status != "active":
                        await tx.rollback()
                        return None

                    snapshot_changed = (
                        locked_source.source_api_version != normalized.source_api_version
                        or locked_source.source_snapshot_hash != normalized.source_snapshot_hash
                    )
                    await session.execute(
                        update(ProductSourceRecord)
                        .where(ProductSourceRecord.id == locked_source.id)
                        .values(
                            source_product_id=normalized.source_product_id,
                            source_api_version=normalized.source_api_version,
                            source_schema_version=normalized.source_schema_version,
                            source_language=normalized.source_language,
                            source_last_modified_at=normalized.source_last_modified_at,
                            source_status="active",
                            source_warnings=source_warnings_list,
                            retrieved_at=now_expr,
                            normalized_at=now_expr,
                            expires_at=expires_expr,
                            last_refresh_attempt_at=now_expr,
                            last_refresh_status="success",
                            refresh_claim_id=None,
                            refresh_lease_expires_at=None,
                            cooldown_until=None,
                            write_version=ProductSourceRecord.write_version + 1,
                            source_revision=(
                                locked_source.source_revision + 1
                                if snapshot_changed
                                else locked_source.source_revision
                            ),
                            source_snapshot_hash=normalized.source_snapshot_hash,
                            source_envelope_hash=normalized.source_envelope_hash,
                            normalization_contract_version=normalized.normalization_contract_version,
                            normalization_generation=normalized.normalization_generation,
                            observation_hash_version=normalized.observation_hash_version,
                            observation_set_hash=normalized.observation_set_hash,
                            raw_payload=raw_payload_value,
                            updated_at=now_expr,
                        )
                    )
                    await session.execute(
                        update(Product)
                        .where(Product.id == locked_product.id)
                        .values(
                            **self._product_update_values(
                                normalized,
                                field_states_dict=field_states_dict,
                                now_expr=now_expr,
                            )
                        )
                    )
                    await self._replace_product_children(
                        session,
                        product_id=locked_product.id,
                        normalized=normalized,
                        now=now_expr,
                    )
                    await self._replace_source_observations(
                        session,
                        source_record_id=locked_source.id,
                        normalized=normalized,
                        now_expr=now_expr,
                    )
                    await self._verify_three_way_observation_hash(
                        session,
                        source_record_id=locked_source.id,
                        expected_hash_version=normalized.observation_hash_version,
                        expected_hash=normalized.observation_set_hash,
                    )
                    await self._evaluate_and_persist_scoring(
                        session,
                        product_id=locked_product.id,
                        source_record_id=locked_source.id,
                        now_expr=now_expr,
                        raw_payload_override=fetched.raw_payload,
                    )
                    score_row = await session.scalar(
                        select(ScoringResultRecord)
                        .join(Product, Product.current_scoring_result_id == ScoringResultRecord.id)
                        .where(Product.id == locked_product.id)
                        .execution_options(populate_existing=True)
                    )
                    await tx.commit()
                    return score_row
                except Exception:
                    await tx.rollback()
                    raise

    async def renormalize_source_record_offline(
        self,
        source_record_id: uuid.UUID,
        *,
        target_contract_version: str | None = None,
        now_override: datetime | None = None,
    ) -> OfflineRenormalizationResult:
        """Execute P4 offline renormalization with full prior-identity fence and claim rotation."""
        contract_ver = (
            self._worker_contract_version
            if target_contract_version is None
            else target_contract_version
        )
        if contract_ver not in CONTRACT_REGISTRY:
            raise NormalizationContractRegistryError(
                f"Unregistered target normalization contract: {contract_ver!r}."
            )
        target_generation = resolve_normalization_contract(contract_ver)
        now_expr = self._sql_now(now_override)

        async with self._session_factory() as session:
            tx = await session.begin()
            try:
                product_id = await session.scalar(
                    select(ProductSourceRecord.product_id).where(
                        ProductSourceRecord.id == source_record_id
                    )
                )
                if product_id is None:
                    raise OfflineRenormalizationError(
                        f"Source record {source_record_id} does not exist."
                    )

                # Global lock order 1: products FOR NO KEY UPDATE
                product = await session.scalar(
                    select(Product)
                    .where(Product.id == product_id)
                    .with_for_update(key_share=True)
                    .execution_options(populate_existing=True)
                )
                # Global lock order 2: product_source_records FOR UPDATE
                source_record = await session.scalar(
                    select(ProductSourceRecord)
                    .where(ProductSourceRecord.id == source_record_id)
                    .with_for_update()
                    .execution_options(populate_existing=True)
                )
                if product is None or source_record is None:
                    raise OfflineRenormalizationError(
                        f"Source record {source_record_id} or parent product missing under lock."
                    )

                validate_claim_state_invariants(source_record, gtin14=product.gtin14)

                if source_record.normalization_generation > target_generation:
                    raise OfflineRenormalizationFencedError(
                        f"Cannot downgrade normalization_generation from "
                        f"{source_record.normalization_generation} to {target_generation}."
                    )

                if source_record.source_status != "active":
                    raise OfflineRenormalizationError(
                        f"Cannot offline-renormalize non-active source record "
                        f"({source_record.source_status!r})."
                    )

                raw_payload_text = await session.scalar(
                    select(cast(ProductSourceRecord.raw_payload, Text)).where(
                        ProductSourceRecord.id == source_record_id
                    )
                )
                if raw_payload_text is None:
                    raise OfflineRenormalizationError(
                        f"Missing raw_payload text on source record {source_record_id}."
                    )

                # Snapshot identity capture
                prior_claim_id = source_record.refresh_claim_id
                prior_attempt_at = source_record.last_refresh_attempt_at
                prior_lease_expires_at = source_record.refresh_lease_expires_at
                prior_last_refresh_status = source_record.last_refresh_status
                prior_cooldown_until = source_record.cooldown_until
                prior_source_revision = source_record.source_revision
                prior_snapshot_hash = source_record.source_snapshot_hash
                prior_envelope_hash = source_record.source_envelope_hash
                prior_contract_version = source_record.normalization_contract_version
                prior_generation = source_record.normalization_generation
                prior_obs_hash_version = source_record.observation_hash_version
                prior_obs_set_hash = source_record.observation_set_hash
                prior_write_version = source_record.write_version

                # Decode exact JSON without float loss for v3.6 payloads
                is_v36_payload = source_record.source_api_version == "v3.6"
                decoded_obj = parse_bounded_json_text(
                    raw_payload_text,
                    parse_float="decimal" if is_v36_payload else "float",
                    reject_duplicate_keys=is_v36_payload,
                    require_object_root=True,
                )
                if is_v36_payload and prior_snapshot_hash is not None:
                    product_slice = decoded_obj.get("product")
                    if type(product_slice) is not dict:
                        raise ObservationIntegrityError(
                            f"Stored v3.6 raw_payload on {source_record_id} lacks product object."
                        )
                    try:
                        actual_snapshot_hash = compute_source_snapshot_hash(product_slice)
                    except CanonicalSerializationError as exc:
                        raise ObservationIntegrityError(
                            f"Failed snapshot hash verification for {source_record_id}: {exc}"
                        ) from exc
                    if actual_snapshot_hash != prior_snapshot_hash:
                        raise ObservationIntegrityError(
                            f"Stored snapshot hash mismatch on {source_record_id}: "
                            f"expected={prior_snapshot_hash!r}, actual={actual_snapshot_hash!r}."
                        )

                raw_bytes = raw_payload_text.encode("utf-8")
                if is_v36_payload:
                    fetched = map_off_v36_product_response(
                        raw_body=raw_bytes,
                        http_status=200,
                        expected_gtin14=product.gtin14,
                    )
                else:
                    fetched = map_off_product_response(
                        raw_body=raw_bytes,
                        http_status=200,
                        expected_gtin14=product.gtin14,
                    )
                validated = validate_barcode(product.barcode)
                normalized = normalize_product(fetched, validated_barcode=validated)
                if normalized.normalization_contract_version != contract_ver:
                    raise NormalizationContractRegistryError(
                        f"Payload API version {source_record.source_api_version!r} normalized to "
                        f"{normalized.normalization_contract_version!r}, expected {contract_ver!r}."
                    )

                # Rotate active claim UUID and expire at -1ms if an in_progress claim exists
                rotated_claim_id: uuid.UUID | None = None
                next_claim_id: uuid.UUID | None = None
                next_lease_expr: Any = None
                if prior_last_refresh_status == "in_progress":
                    rotated_claim_id = uuid.uuid4()
                    while rotated_claim_id == prior_claim_id:
                        rotated_claim_id = uuid.uuid4()
                    next_claim_id = rotated_claim_id
                    next_lease_expr = now_expr - timedelta(milliseconds=1)

                field_states_dict = normalized.field_states_dict()
                p4_predicates: tuple[Any, ...] = (
                    ProductSourceRecord.id == source_record_id,
                    ProductSourceRecord.write_version == prior_write_version,
                    ProductSourceRecord.source_status == "active",
                    ProductSourceRecord.last_refresh_status == prior_last_refresh_status,
                    ProductSourceRecord.source_revision == prior_source_revision,
                    ProductSourceRecord.normalization_contract_version == prior_contract_version,
                    ProductSourceRecord.normalization_generation == prior_generation,
                    _nullable_col_eq(ProductSourceRecord.refresh_claim_id, prior_claim_id),
                    _nullable_col_eq(ProductSourceRecord.last_refresh_attempt_at, prior_attempt_at),
                    _nullable_col_eq(
                        ProductSourceRecord.refresh_lease_expires_at,
                        prior_lease_expires_at,
                    ),
                    _nullable_col_eq(ProductSourceRecord.cooldown_until, prior_cooldown_until),
                    _nullable_col_eq(
                        ProductSourceRecord.source_snapshot_hash,
                        prior_snapshot_hash,
                    ),
                    _nullable_col_eq(
                        ProductSourceRecord.source_envelope_hash,
                        prior_envelope_hash,
                    ),
                    _nullable_col_eq(
                        ProductSourceRecord.observation_hash_version,
                        prior_obs_hash_version,
                    ),
                    _nullable_col_eq(
                        ProductSourceRecord.observation_set_hash,
                        prior_obs_set_hash,
                    ),
                )

                updated_row = (
                    await session.execute(
                        update(ProductSourceRecord)
                        .where(*p4_predicates)
                        .values(
                            last_refresh_status=prior_last_refresh_status,
                            last_refresh_attempt_at=prior_attempt_at,
                            refresh_claim_id=next_claim_id,
                            refresh_lease_expires_at=next_lease_expr,
                            cooldown_until=prior_cooldown_until,
                            source_revision=prior_source_revision,
                            normalization_contract_version=normalized.normalization_contract_version,
                            normalization_generation=normalized.normalization_generation,
                            observation_hash_version=normalized.observation_hash_version,
                            observation_set_hash=normalized.observation_set_hash,
                            normalized_at=now_expr,
                            write_version=ProductSourceRecord.write_version + 1,
                            updated_at=now_expr,
                        )
                        .returning(ProductSourceRecord.write_version)
                    )
                ).first()
                if updated_row is None:
                    raise OfflineRenormalizationFencedError(
                        f"Offline renormalization fenced out by concurrent writer on "
                        f"source record {source_record_id}."
                    )

                await session.execute(
                    update(Product)
                    .where(Product.id == product.id)
                    .values(
                        **self._product_update_values(
                            normalized,
                            field_states_dict=field_states_dict,
                            now_expr=now_expr,
                        )
                    )
                )
                await self._replace_product_children(
                    session,
                    product_id=product.id,
                    normalized=normalized,
                    now=now_expr,
                )
                await self._replace_source_observations(
                    session,
                    source_record_id=source_record_id,
                    normalized=normalized,
                    now_expr=now_expr,
                )
                verified = await self._verify_three_way_observation_hash(
                    session,
                    source_record_id=source_record_id,
                    expected_hash_version=normalized.observation_hash_version,
                    expected_hash=normalized.observation_set_hash,
                )
                await self._evaluate_and_persist_scoring(
                    session,
                    product_id=product.id,
                    source_record_id=source_record_id,
                    now_expr=now_expr,
                    raw_payload_override=decoded_obj,
                )
                await tx.commit()
                return OfflineRenormalizationResult(
                    source_record_id=source_record_id,
                    product_id=product.id,
                    source_revision=prior_source_revision,
                    prior_normalization_generation=prior_generation,
                    new_normalization_generation=normalized.normalization_generation,
                    normalization_contract_version=normalized.normalization_contract_version,
                    observation_hash_version=verified.observation_hash_version,
                    observation_set_hash=verified.observation_set_hash,
                    observation_count=verified.observation_count,
                    rotated_claim_id=rotated_claim_id,
                    write_version=int(updated_row.write_version),
                )
            except Exception:
                if tx.is_active:
                    await tx.rollback()
                raise
