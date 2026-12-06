"""Append-only external lookup provenance audit log ORM model."""

import uuid
from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import (
    CHAR,
    BigInteger,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base

if TYPE_CHECKING:
    from app.models.product import Product


class DataProvenanceLog(Base):
    """Append-only audit log recording each external lookup and originally submitted barcode.

    Application-level append-only discipline applies in MVP; database-level triggers or
    role restrictions are deferred as a future hardening consideration.
    """

    __tablename__ = "data_provenance_log"
    __table_args__ = (
        Index("ix_provenance_barcode", "barcode"),
        Index("ix_provenance_gtin14", "gtin14"),
        Index("ix_provenance_fetched_at", "fetched_at"),
        Index("ix_provenance_product_id", "product_id"),
        CheckConstraint(
            "outcome IN ("
            "'found', 'found_with_warnings', 'not_found', 'non_food', "
            "'timeout', 'rate_limited', 'upstream_error', 'malformed'"
            ")",
            name="ck_provenance_log_outcome",
        ),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    product_id: Mapped[uuid.UUID | None] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("products.id", ondelete="SET NULL"),
        nullable=True,
    )
    barcode: Mapped[str] = mapped_column(String(64), nullable=False)
    gtin14: Mapped[str | None] = mapped_column(CHAR(14), nullable=True)
    source_name: Mapped[str] = mapped_column(
        String(50),
        nullable=False,
        default="open_food_facts",
        server_default=text("'open_food_facts'"),
    )
    outcome: Mapped[str] = mapped_column(String(32), nullable=False)
    http_status: Mapped[int | None] = mapped_column(Integer, nullable=True)
    response_ms: Mapped[int | None] = mapped_column(Integer, nullable=True)
    error_detail: Mapped[str | None] = mapped_column(Text, nullable=True)
    fetched_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )

    product: Mapped["Product | None"] = relationship("Product", back_populates="provenance_logs")
