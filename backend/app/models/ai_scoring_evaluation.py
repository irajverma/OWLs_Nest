"""Immutable AI-assisted scoring fallback audit records."""

import uuid
from datetime import datetime
from decimal import Decimal
from typing import TYPE_CHECKING, Any

from sqlalchemy import (
    CHAR,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.dialects.postgresql import UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base

if TYPE_CHECKING:
    from app.models.product import Product
    from app.models.scoring_result import ScoringResultRecord
    from app.models.source_record import ProductSourceRecord


class AiScoringEvaluation(Base):
    """Immutable audit log & deterministic cache entry for AI-assisted scoring fallback."""

    __tablename__ = "ai_scoring_evaluations"
    __table_args__ = (
        Index("ix_ai_scoring_evaluations_product_id", "product_id"),
        Index("ix_ai_scoring_evaluations_source_record_id", "source_record_id"),
        Index(
            "ix_ai_scoring_evaluations_cache_lookup",
            "source_record_id",
            "input_payload_hash",
            "ai_methodology_version",
            "provider",
            "model_id",
        ),
        CheckConstraint(
            "input_payload_hash ~ '^[0-9a-f]{64}$'",
            name="ck_ai_eval_input_payload_hash_hex64",
        ),
        CheckConstraint(
            "status IN ("
            "'recovered_scored', "
            "'recovered_withheld', "
            "'abstained_insufficient', "
            "'rejected_guardrail', "
            "'failed_timeout', "
            "'failed_rate_limit', "
            "'failed_error', "
            "'disabled'"
            ")",
            name="ck_ai_eval_status",
        ),
        CheckConstraint(
            "latency_ms IS NULL OR latency_ms >= 0",
            name="ck_ai_eval_latency_ms_nonneg",
        ),
        CheckConstraint(
            "input_tokens IS NULL OR input_tokens >= 0",
            name="ck_ai_eval_input_tokens_nonneg",
        ),
        CheckConstraint(
            "output_tokens IS NULL OR output_tokens >= 0",
            name="ck_ai_eval_output_tokens_nonneg",
        ),
        CheckConstraint(
            "estimated_cost_usd IS NULL OR estimated_cost_usd >= 0",
            name="ck_ai_eval_estimated_cost_nonneg",
        ),
        CheckConstraint(
            "(status IN ('recovered_scored', 'recovered_withheld') "
            "AND recovered_category_id IS NOT NULL) "
            "OR "
            "(status NOT IN ('recovered_scored', 'recovered_withheld'))",
            name="ck_ai_eval_recovered_category_consistency",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
        server_default=text("gen_random_uuid()"),
    )
    product_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("products.id", ondelete="CASCADE"),
        nullable=False,
    )
    source_record_id: Mapped[uuid.UUID | None] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("product_source_records.id", ondelete="NO ACTION"),
        nullable=True,
    )
    deterministic_scoring_result_id: Mapped[uuid.UUID | None] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("scoring_results.id", ondelete="NO ACTION"),
        nullable=True,
    )
    ai_methodology_version: Mapped[str] = mapped_column(String(32), nullable=False)
    prompt_version: Mapped[str] = mapped_column(String(32), nullable=False)
    provider: Mapped[str] = mapped_column(String(32), nullable=False)
    model_id: Mapped[str] = mapped_column(String(64), nullable=False)
    input_payload_hash: Mapped[str] = mapped_column(CHAR(64), nullable=False)
    deterministic_withholding_reason: Mapped[str] = mapped_column(String(64), nullable=False)
    status: Mapped[str] = mapped_column(String(32), nullable=False)
    recovered_category_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    rejection_reason: Mapped[str | None] = mapped_column(String(128), nullable=True)
    sanitized_input_snapshot: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
    raw_structured_output: Mapped[dict[str, Any] | None] = mapped_column(JSONB, nullable=True)
    evidence_citations: Mapped[list[dict[str, Any]]] = mapped_column(
        JSONB,
        nullable=False,
        default=list,
        server_default=text("'[]'::jsonb"),
    )
    guardrail_checks: Mapped[dict[str, Any]] = mapped_column(
        JSONB,
        nullable=False,
        default=dict,
        server_default=text("'{}'::jsonb"),
    )
    latency_ms: Mapped[int | None] = mapped_column(Integer, nullable=True)
    input_tokens: Mapped[int | None] = mapped_column(Integer, nullable=True)
    output_tokens: Mapped[int | None] = mapped_column(Integer, nullable=True)
    estimated_cost_usd: Mapped[Decimal | None] = mapped_column(Numeric(10, 6), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )

    product: Mapped["Product"] = relationship("Product")
    source_record: Mapped["ProductSourceRecord | None"] = relationship("ProductSourceRecord")
    deterministic_scoring_result: Mapped["ScoringResultRecord | None"] = relationship(
        "ScoringResultRecord",
        foreign_keys=[deterministic_scoring_result_id],
    )
