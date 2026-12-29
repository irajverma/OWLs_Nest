"""Safe offline scoring backfill service for legacy unscored active products.

IMPORTANT SAFETY INVARIANT:
- Default mode is ``execute=False`` (strict read-only dry run; zero DB writes).
- Live write execution fails closed while ``STAGE5_SCIENTIFIC_APPROVAL_GRANTED`` is
  ``False``. Neither CLI ``--confirm-stage5-approved`` nor caller
  ``stage5_approved=True`` alone authorizes backfill writes; those arguments serve
  strictly as an explicit operator acknowledgement once M3 Stage 5 empirical
  validation and scientific approval have been separately completed and enabled.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import TYPE_CHECKING, Any, Literal

from sqlalchemy import select
from sqlalchemy.orm import selectinload

from app.integrations.open_food_facts.client import OFFClient, SlidingWindowRateLimiter
from app.models import Product, ProductSourceRecord, ScoringResultRecord
from app.services.observability import emit_operational_event
from app.services.product_lookup import (
    KeyedLockRegistry,
    ObservationIntegrityError,
    ProductLookupService,
)

if TYPE_CHECKING:
    import uuid

    from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

logger = logging.getLogger(__name__)

_SOURCE_NAME = "open_food_facts"
_SUPPORTED_SOURCE_API_VERSIONS = frozenset({"v3", "v3.6"})

# Hard build/code gate separating M3 Stage 5 scientific approval from operator CLI flags.
# MUST stay False until M3 Stage 5 empirical validation & scientific approval are complete.
STAGE5_SCIENTIFIC_APPROVAL_GRANTED: bool = False
# Explicit launch policy flag authorizing Wave-1 provisional scoring backfill only when
# operator confirms `--confirm-provisional-launch`.
PROVISIONAL_LAUNCH_BACKFILL_ENABLED: bool = True


class BackfillAuthorizationError(PermissionError):
    """Raised when live scoring backfill execution lacks explicit Stage 5 approval."""


@dataclass(frozen=True, slots=True)
class BackfillItemFailure:
    """Sanitized per-product failure record emitted in backfill audit reports."""

    product_id: str
    gtin14: str
    error_type: str
    detail: str


@dataclass(slots=True)
class BackfillAuditReport:
    """Summary counters and itemized failure diagnostics from a backfill run."""

    mode: Literal["dry_run", "execute", "provisional_launch_execute"]
    started_at: str
    finished_at: str
    scanned: int = 0
    eligible_v3: int = 0
    eligible_v36: int = 0
    upgraded_v3_to_v36: int = 0
    scored_point: int = 0
    scored_interval: int = 0
    withheld: int = 0
    skipped_already_scored: int = 0
    skipped_no_source: int = 0
    skipped_inactive: int = 0
    skipped_unsupported_source: int = 0
    integrity_errors: int = 0
    failures: int = 0
    grade_counts: dict[str, int] = field(default_factory=dict)
    withholding_reason_counts: dict[str, int] = field(default_factory=dict)
    errors: list[BackfillItemFailure] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        """Serialize audit report to a JSON-safe dictionary."""
        return {
            "mode": self.mode,
            "started_at": self.started_at,
            "finished_at": self.finished_at,
            "scanned": self.scanned,
            "eligible_v3": self.eligible_v3,
            "eligible_v36": self.eligible_v36,
            "upgraded_v3_to_v36": self.upgraded_v3_to_v36,
            "scored_point": self.scored_point,
            "scored_interval": self.scored_interval,
            "withheld": self.withheld,
            "skipped_already_scored": self.skipped_already_scored,
            "skipped_no_source": self.skipped_no_source,
            "skipped_inactive": self.skipped_inactive,
            "skipped_unsupported_source": self.skipped_unsupported_source,
            "integrity_errors": self.integrity_errors,
            "failures": self.failures,
            "grade_counts": dict(sorted(self.grade_counts.items())),
            "withholding_reason_counts": dict(sorted(self.withholding_reason_counts.items())),
            "errors": [
                {
                    "product_id": item.product_id,
                    "gtin14": item.gtin14,
                    "error_type": item.error_type,
                    "detail": item.detail,
                }
                for item in self.errors
            ],
        }


def _truncate_error(text: str, max_len: int = 240) -> str:
    return text if len(text) <= max_len else f"{text[: max_len - 3]}..."


def _record_outcome_metrics(
    report: BackfillAuditReport,
    *,
    scoreable: bool,
    is_interval: bool,
    grade: str | None,
    withholding_reason: str | None,
) -> None:
    if scoreable:
        if is_interval:
            report.scored_interval += 1
        else:
            report.scored_point += 1
        if grade is not None:
            report.grade_counts[grade] = report.grade_counts.get(grade, 0) + 1
        return
    report.withheld += 1
    if withholding_reason is not None:
        report.withholding_reason_counts[withholding_reason] = (
            report.withholding_reason_counts.get(withholding_reason, 0) + 1
        )


def _select_open_food_facts_source(product: Product) -> ProductSourceRecord | None:
    for record in product.source_records:
        if record.source_name == _SOURCE_NAME:
            return record
    return None


class ScoringBackfillService:
    """Offline keyset-paginated backfill service with Stage 5 fail-closed write gating."""

    def __init__(
        self,
        *,
        session_factory: async_sessionmaker[AsyncSession],
        lookup_service: ProductLookupService | None = None,
        now_override: datetime | None = None,
        target_engine_version: Literal["v2.0.0", "v3.0.0"] = "v2.0.0",
    ) -> None:
        self._session_factory = session_factory
        self._now_override = now_override
        self._target_engine_version: Literal["v2.0.0", "v3.0.0"] = target_engine_version
        if lookup_service is not None:
            self._lookup_service = lookup_service
            self._owns_off_client = False
        else:
            rate_limiter = SlidingWindowRateLimiter(max_requests=10, window_seconds=60.0)
            off_client = OFFClient(rate_limiter=rate_limiter, v36_enabled=True)
            self._lookup_service = ProductLookupService(
                session_factory=session_factory,
                off_client=off_client,
                lock_registry=KeyedLockRegistry(max_entries=128),
                scoring_compute_enabled=True,
                scoring_public_exposure_enabled=False,
                v36_scoring_engine_version=target_engine_version,
            )
            self._owns_off_client = True

    async def aclose(self) -> None:
        """Close internally owned OFF client resources cleanly."""
        if self._owns_off_client:
            await self._lookup_service._off_client.aclose()

    async def run(
        self,
        *,
        execute: bool = False,
        stage5_approved: bool = False,
        provisional_launch: bool = False,
        upgrade_v3_from_off: bool = False,
        upgrade_scored_to_v2: bool = False,
        batch_size: int = 100,
        limit: int | None = None,
        gtin14_filter: str | None = None,
    ) -> BackfillAuditReport:
        """Scan products deterministically and evaluate or persist missing scoring results."""
        if batch_size < 1 or batch_size > 1000:
            raise ValueError("batch_size must be between 1 and 1000.")
        if limit is not None and limit < 1:
            raise ValueError("limit must be >= 1 when provided.")
        if upgrade_scored_to_v2 and not (execute and provisional_launch):
            raise BackfillAuthorizationError(
                "--upgrade-scored-to-v2 requires both --execute and --confirm-provisional-launch."
            )
        if execute:
            if stage5_approved and provisional_launch:
                raise BackfillAuthorizationError(
                    "Choose either Stage 5 approval or provisional launch confirmation, not both."
                )
            if stage5_approved:
                if not STAGE5_SCIENTIFIC_APPROVAL_GRANTED:
                    raise BackfillAuthorizationError(
                        "Scoring backfill write execution is disabled: M3 Stage 5 empirical "
                        "validation and scientific approval have not been granted "
                        "(STAGE5_SCIENTIFIC_APPROVAL_GRANTED=False). CLI "
                        "--confirm-stage5-approved is an operator acknowledgement only and does "
                        "not authorize writes."
                    )
            elif provisional_launch:
                if not PROVISIONAL_LAUNCH_BACKFILL_ENABLED:
                    raise BackfillAuthorizationError(
                        "Provisional launch backfill is disabled "
                        "(PROVISIONAL_LAUNCH_BACKFILL_ENABLED=False)."
                    )
            else:
                raise BackfillAuthorizationError(
                    "Scoring backfill write execution requires either --confirm-stage5-approved "
                    "(when Stage 5 is approved) or --confirm-provisional-launch."
                )

        mode: Literal["dry_run", "execute", "provisional_launch_execute"] = (
            "provisional_launch_execute"
            if (execute and provisional_launch)
            else ("execute" if execute else "dry_run")
        )
        report = BackfillAuditReport(
            mode=mode,
            started_at=datetime.now(UTC).isoformat(),
            finished_at="",
        )
        emit_operational_event(
            logger,
            event="scoring_backfill_started",
            mode=mode,
            batch_size=batch_size,
            limit=limit,
            filtered_gtin14=bool(gtin14_filter),
            upgrade_v3_from_off=upgrade_v3_from_off,
        )

        last_product_id: uuid.UUID | None = None
        while True:
            if limit is not None and report.scanned >= limit:
                break
            fetch_size = (
                batch_size if limit is None else min(batch_size, max(1, limit - report.scanned))
            )
            candidates = await self._fetch_candidate_batch(
                last_product_id=last_product_id,
                batch_size=fetch_size,
                gtin14_filter=gtin14_filter,
            )
            if not candidates:
                break

            for candidate_id in candidates:
                last_product_id = candidate_id
                await self._process_candidate(
                    product_id=candidate_id,
                    execute=execute,
                    upgrade_v3_from_off=upgrade_v3_from_off,
                    upgrade_scored_to_v2=upgrade_scored_to_v2,
                    report=report,
                )
                if limit is not None and report.scanned >= limit:
                    break

            if gtin14_filter is not None:
                break

        report.finished_at = datetime.now(UTC).isoformat()
        emit_operational_event(
            logger,
            event="scoring_backfill_finished",
            mode=mode,
            scanned=report.scanned,
            eligible_v3=report.eligible_v3,
            eligible_v36=report.eligible_v36,
            upgraded_v3_to_v36=report.upgraded_v3_to_v36,
            scored_point=report.scored_point,
            scored_interval=report.scored_interval,
            withheld=report.withheld,
            skipped_already_scored=report.skipped_already_scored,
            integrity_errors=report.integrity_errors,
            failures=report.failures,
        )
        return report

    async def _fetch_candidate_batch(
        self,
        *,
        last_product_id: uuid.UUID | None,
        batch_size: int,
        gtin14_filter: str | None,
    ) -> list[uuid.UUID]:
        async with self._session_factory() as session:
            stmt = select(Product.id).order_by(Product.id.asc()).limit(batch_size)
            if last_product_id is not None:
                stmt = stmt.where(Product.id > last_product_id)
            if gtin14_filter is not None:
                stmt = stmt.where(Product.gtin14 == gtin14_filter)
            return list((await session.scalars(stmt)).all())

    async def _process_candidate(
        self,
        *,
        product_id: uuid.UUID,
        execute: bool,
        upgrade_v3_from_off: bool,
        upgrade_scored_to_v2: bool,
        report: BackfillAuditReport,
    ) -> None:
        report.scanned += 1
        gtin14 = ""
        try:
            if not execute:
                await self._process_dry_run_candidate(product_id=product_id, report=report)
                return

            upgrade_candidate_gtin14: str | None = None
            async with self._session_factory() as session:
                prod_preview = await session.scalar(
                    select(Product)
                    .where(Product.id == product_id)
                    .options(
                        selectinload(Product.source_records),
                        selectinload(Product.current_scoring_result),
                    )
                    .execution_options(populate_existing=True)
                )
                if prod_preview is not None:
                    src_preview = _select_open_food_facts_source(prod_preview)
                    current_engine = (
                        prod_preview.current_scoring_result.engine_version
                        if prod_preview.current_scoring_result is not None
                        else None
                    )
                    needs_transition = prod_preview.current_scoring_result_id is None or (
                        upgrade_scored_to_v2 and current_engine != self._target_engine_version
                    )
                    if (
                        upgrade_v3_from_off
                        and needs_transition
                        and src_preview is not None
                        and src_preview.source_status == "active"
                        and src_preview.source_api_version == "v3"
                    ):
                        upgrade_candidate_gtin14 = prod_preview.gtin14
                        gtin14 = prod_preview.gtin14

            if upgrade_candidate_gtin14 is not None:
                upgraded_row = await self._lookup_service.upgrade_legacy_v3_product_from_off(
                    gtin14=upgrade_candidate_gtin14,
                    now_override=self._now_override,
                )
                if upgraded_row is not None:
                    report.eligible_v3 += 1
                    report.upgraded_v3_to_v36 += 1
                    _record_outcome_metrics(
                        report,
                        scoreable=bool(upgraded_row.scoreable),
                        is_interval=bool(upgraded_row.is_interval),
                        grade=upgraded_row.grade,
                        withholding_reason=upgraded_row.withholding_reason,
                    )
                    return

            async with self._session_factory() as session, session.begin():
                # Accepted Proposal B Rev19 global lock order:
                # 1. products FOR NO KEY UPDATE -> 2. product_source_records FOR UPDATE
                locked_product = await session.scalar(
                    select(Product)
                    .where(Product.id == product_id)
                    .options(selectinload(Product.current_scoring_result))
                    .with_for_update(key_share=True)
                    .execution_options(populate_existing=True)
                )
                if locked_product is None:
                    report.skipped_no_source += 1
                    return
                gtin14 = locked_product.gtin14
                locked_source = await session.scalar(
                    select(ProductSourceRecord)
                    .where(
                        ProductSourceRecord.product_id == locked_product.id,
                        ProductSourceRecord.source_name == _SOURCE_NAME,
                    )
                    .with_for_update()
                    .execution_options(populate_existing=True)
                )
                skip_reason = self._classify_skip(
                    product=locked_product,
                    source_record=locked_source,
                    report=report,
                    upgrade_scored_to_v2=upgrade_scored_to_v2,
                    upgrade_v3_from_off=upgrade_v3_from_off,
                    target_engine=self._target_engine_version,
                )
                if skip_reason is not None:
                    return

                assert locked_source is not None
                if locked_source.source_api_version == "v3":
                    report.eligible_v3 += 1
                else:
                    report.eligible_v36 += 1

                score_row: (
                    ScoringResultRecord | None
                ) = await self._lookup_service.backfill_product_scoring_in_tx(
                    session,
                    product_id=locked_product.id,
                    source_record_id=locked_source.id,
                    now_override=self._now_override,
                )
                if score_row is None:
                    raise RuntimeError(
                        f"Backfill scoring returned no persisted record for {locked_product.gtin14}."
                    )
                _record_outcome_metrics(
                    report,
                    scoreable=bool(score_row.scoreable),
                    is_interval=bool(score_row.is_interval),
                    grade=score_row.grade,
                    withholding_reason=score_row.withholding_reason,
                )
        except ObservationIntegrityError as exc:
            report.integrity_errors += 1
            report.errors.append(
                BackfillItemFailure(
                    product_id=str(product_id),
                    gtin14=gtin14,
                    error_type=type(exc).__name__,
                    detail=_truncate_error(str(exc)),
                )
            )
            emit_operational_event(
                logger,
                event="scoring_backfill_integrity_error",
                level=logging.WARNING,
                product_id=str(product_id),
                gtin14=gtin14,
                error_type=type(exc).__name__,
            )
        except Exception as exc:
            report.failures += 1
            report.errors.append(
                BackfillItemFailure(
                    product_id=str(product_id),
                    gtin14=gtin14,
                    error_type=type(exc).__name__,
                    detail=_truncate_error(str(exc)),
                )
            )
            emit_operational_event(
                logger,
                event="scoring_backfill_item_failed",
                level=logging.ERROR,
                product_id=str(product_id),
                gtin14=gtin14,
                error_type=type(exc).__name__,
            )

    async def _process_dry_run_candidate(
        self,
        *,
        product_id: uuid.UUID,
        report: BackfillAuditReport,
    ) -> None:
        async with self._session_factory() as session:
            product = await session.scalar(
                select(Product)
                .where(Product.id == product_id)
                .options(selectinload(Product.source_records))
                .execution_options(populate_existing=True)
            )
            if product is None:
                report.skipped_no_source += 1
                return
            source_record = _select_open_food_facts_source(product)
            if (
                self._classify_skip(
                    product=product,
                    source_record=source_record,
                    report=report,
                )
                is not None
            ):
                return
            assert source_record is not None
            gtin14 = product.gtin14
            if source_record.source_api_version == "v3":
                report.eligible_v3 += 1
            else:
                report.eligible_v36 += 1

        evaluation = await self._lookup_service.evaluate_persisted_product(gtin14)
        res = evaluation.result
        _record_outcome_metrics(
            report,
            scoreable=bool(res.scoreable),
            is_interval=bool(res.is_interval),
            grade=res.grade,
            withholding_reason=res.withholding_reason,
        )

    @staticmethod
    def _classify_skip(
        *,
        product: Product,
        source_record: ProductSourceRecord | None,
        report: BackfillAuditReport,
        upgrade_scored_to_v2: bool = False,
        upgrade_v3_from_off: bool = False,
        target_engine: str = "v2.0.0",
    ) -> str | None:
        if source_record is None:
            report.skipped_no_source += 1
            return "no_source"
        if source_record.source_status != "active":
            report.skipped_inactive += 1
            return "inactive"
        if source_record.source_api_version not in _SUPPORTED_SOURCE_API_VERSIONS:
            report.skipped_unsupported_source += 1
            return "unsupported_source"
        if product.current_scoring_result_id is not None:
            current_engine = (
                product.current_scoring_result.engine_version
                if product.current_scoring_result is not None
                else None
            )
            eligible_for_upgrade = (
                upgrade_scored_to_v2
                and current_engine != target_engine
                and (
                    source_record.source_api_version == "v3.6"
                    or upgrade_v3_from_off
                    or target_engine == "v3.0.0"
                )
            )
            if not eligible_for_upgrade:
                report.skipped_already_scored += 1
                return "already_scored"
        return None
