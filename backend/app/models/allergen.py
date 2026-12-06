"""Product allergens SQLAlchemy ORM model."""

import uuid
from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    String,
    Text,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base

if TYPE_CHECKING:
    from app.models.product import Product


class ProductAllergen(Base):
    """Standardized product allergen entry with explicit status and source provenance.

    Retains ``UNIQUE (product_id, allergen_tag, status)`` so conflicting source claims
    are preserved rather than silently dropped; explicit conflict representation and
    disclosure belong to M1-C without assuming an undocumented precedence policy.
    """

    __tablename__ = "product_allergens"
    __table_args__ = (
        UniqueConstraint(
            "product_id",
            "allergen_tag",
            "status",
            name="uq_product_allergens_tag_status",
        ),
        Index("ix_product_allergens_product_id", "product_id"),
        CheckConstraint(
            "status IN ('contains', 'may_contain', 'free_from', 'unknown')",
            name="ck_product_allergens_status",
        ),
        CheckConstraint(
            "source IN ('declared', 'inferred', 'off_tag')",
            name="ck_product_allergens_source",
        ),
        CheckConstraint(
            "status <> 'free_from' OR source = 'declared'",
            name="ck_product_allergens_free_from_declared",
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
    allergen_tag: Mapped[str] = mapped_column(String(100), nullable=False)
    allergen_name: Mapped[str] = mapped_column(String(100), nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False)
    source: Mapped[str] = mapped_column(String(20), nullable=False)
    raw_tag: Mapped[str | None] = mapped_column(Text, nullable=True)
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

    product: Mapped["Product"] = relationship("Product", back_populates="allergens")
