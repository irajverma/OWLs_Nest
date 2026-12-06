"""Product source records SQLAlchemy ORM model."""

import uuid
from datetime import datetime
from typing import TYPE_CHECKING, Any

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.dialects.postgresql import UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base

if TYPE_CHECKING:
    from app.models.product import Product


class ProductSourceRecord(Base):
    """Current external source payload snapshot, freshness TTL, and fenced refresh lease.

    Note for M1-D: Core SQL ``UPDATE`` and ``INSERT ... ON CONFLICT DO UPDATE`` statements
    bypass Python ORM ``onupdate`` and must explicitly assign ``updated_at = NOW()``.
    """

    __tablename__ = "product_source_records"
    __table_args__ = (
        UniqueConstraint(
            "product_id",
            "source_name",
            name="uq_source_record_product_source",
        ),
        Index("ix_source_record_expires_at", "expires_at"),
        CheckConstraint(
            "source_status IN ('active', 'invalidated_not_found', 'invalidated_non_food')",
            name="ck_source_record_source_status",
        ),
        CheckConstraint(
            "last_refresh_status IN ("
            "'in_progress', 'success', 'failed_timeout', 'failed_rate_limit', "
            "'failed_upstream', 'failed_malformed', 'not_found', 'non_food'"
            ")",
            name="ck_source_record_last_refresh_status",
        ),
        CheckConstraint(
            "last_refresh_status <> 'in_progress' OR "
            "(refresh_claim_id IS NOT NULL AND last_refresh_attempt_at IS NOT NULL)",
            name="ck_source_record_in_progress_lease",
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
    source_name: Mapped[str] = mapped_column(
        String(50),
        nullable=False,
        default="open_food_facts",
        server_default=text("'open_food_facts'"),
    )
    source_product_id: Mapped[str] = mapped_column(String(64), nullable=False)
    source_api_version: Mapped[str] = mapped_column(String(16), nullable=False)
    source_schema_version: Mapped[int | None] = mapped_column(Integer, nullable=True)
    source_language: Mapped[str | None] = mapped_column(String(10), nullable=True)
    source_last_modified_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )
    source_status: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
        default="active",
        server_default=text("'active'"),
    )
    source_warnings: Mapped[list[Any]] = mapped_column(
        JSONB,
        nullable=False,
        default=list,
        server_default=text("'[]'::jsonb"),
    )
    retrieved_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    normalized_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    last_refresh_attempt_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )
    last_refresh_status: Mapped[str] = mapped_column(String(24), nullable=False)
    refresh_claim_id: Mapped[uuid.UUID | None] = mapped_column(
        PG_UUID(as_uuid=True),
        nullable=True,
    )
    raw_payload: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
        onupdate=func.now(),
    )

    product: Mapped["Product"] = relationship("Product", back_populates="source_records")
