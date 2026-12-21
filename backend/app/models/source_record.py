"""Product source records SQLAlchemy ORM model."""

import uuid
from datetime import datetime
from typing import TYPE_CHECKING, Any

from sqlalchemy import (
    BigInteger,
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
    from app.models.nutrition_observation import ProductNutritionObservation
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
            "(last_refresh_status = 'in_progress' AND refresh_claim_id IS NOT NULL "
            "AND last_refresh_attempt_at IS NOT NULL AND refresh_lease_expires_at IS NOT NULL) "
            "OR "
            "(last_refresh_status <> 'in_progress' AND refresh_claim_id IS NULL "
            "AND refresh_lease_expires_at IS NULL)",
            name="ck_source_record_claim_state_consistency",
        ),
        CheckConstraint(
            "source_api_version IN ('v3', 'v3.6')",
            name="ck_source_record_api_version",
        ),
        CheckConstraint("source_revision >= 1", name="ck_source_record_source_revision_positive"),
        CheckConstraint(
            "normalization_generation >= 1",
            name="ck_source_record_normalization_generation_positive",
        ),
        CheckConstraint("write_version >= 1", name="ck_source_record_write_version_positive"),
        CheckConstraint(
            "(observation_hash_version IS NULL AND observation_set_hash IS NULL) "
            "OR (observation_hash_version IS NOT NULL AND observation_set_hash IS NOT NULL)",
            name="ck_source_record_obs_hash_pair",
        ),
        CheckConstraint(
            "(source_snapshot_hash IS NULL OR source_snapshot_hash ~ '^[0-9a-f]{64}$') "
            "AND (source_envelope_hash IS NULL OR source_envelope_hash ~ '^[0-9a-f]{64}$') "
            "AND (observation_set_hash IS NULL OR observation_set_hash ~ '^[0-9a-f]{64}$')",
            name="ck_source_record_hash_formats",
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
    refresh_lease_expires_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )
    cooldown_until: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )
    write_version: Mapped[int] = mapped_column(
        BigInteger,
        nullable=False,
        default=1,
        server_default=text("1"),
    )
    source_revision: Mapped[int] = mapped_column(
        BigInteger,
        nullable=False,
        default=1,
        server_default=text("1"),
    )
    source_snapshot_hash: Mapped[str | None] = mapped_column(String(64), nullable=True)
    source_envelope_hash: Mapped[str | None] = mapped_column(String(64), nullable=True)
    normalization_contract_version: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
        default="norm-m1-v1",
        server_default=text("'norm-m1-v1'"),
    )
    normalization_generation: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=1,
        server_default=text("1"),
    )
    observation_hash_version: Mapped[str | None] = mapped_column(String(16), nullable=True)
    observation_set_hash: Mapped[str | None] = mapped_column(String(64), nullable=True)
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
    observations: Mapped[list["ProductNutritionObservation"]] = relationship(
        "ProductNutritionObservation",
        back_populates="source_record",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )
