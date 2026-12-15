"""Normalized product nutrition SQLAlchemy ORM model."""

import uuid
from datetime import datetime
from decimal import Decimal
from typing import TYPE_CHECKING

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Numeric,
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


class ProductNutrition(Base):
    """Per-product normalized nutrient row with explicit origin and data state."""

    __tablename__ = "product_nutrition"
    __table_args__ = (
        UniqueConstraint(
            "product_id",
            "nutrient_key",
            "basis",
            name="uq_product_nutrition_key_basis",
        ),
        Index("ix_product_nutrition_product_id", "product_id"),
        CheckConstraint(
            "basis IN ('100g', '100ml', 'serving')",
            name="ck_product_nutrition_basis",
        ),
        CheckConstraint(
            "value_origin IN ('declared', 'inferred', 'derived', 'none')",
            name="ck_product_nutrition_value_origin",
        ),
        CheckConstraint(
            "data_state IN "
            "('known', 'unknown', 'not_declared', 'not_applicable', 'invalid', 'conflicting')",
            name="ck_product_nutrition_data_state",
        ),
        CheckConstraint(
            "value_origin <> 'none' OR value_numeric IS NULL",
            name="ck_product_nutrition_none_origin_null_value",
        ),
        CheckConstraint(
            "("
            "data_state IN ('unknown', 'not_declared', 'not_applicable') "
            "AND value_origin = 'none' AND value_numeric IS NULL"
            ") OR ("
            "data_state = 'invalid' "
            "AND value_origin IN ('declared', 'inferred') AND value_numeric IS NULL"
            ") OR ("
            "data_state = 'conflicting' "
            "AND value_origin IN ('declared', 'inferred') AND value_numeric IS NOT NULL"
            ") OR ("
            "data_state = 'known' "
            "AND value_origin IN ('declared', 'inferred', 'derived') "
            "AND value_numeric IS NOT NULL"
            ")",
            name="ck_product_nutrition_state_origin_value",
        ),
        CheckConstraint(
            "data_state NOT IN ('known', 'conflicting') OR value_numeric >= 0",
            name="ck_product_nutrition_nonnegative_value",
        ),
        CheckConstraint(
            "value_numeric IS NULL OR (value_numeric >= 0 AND value_numeric < 100000000)",
            name="ck_product_nutrition_value_magnitude",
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
    nutrient_key: Mapped[str] = mapped_column(String(64), nullable=False)
    basis: Mapped[str] = mapped_column(String(16), nullable=False)
    value_numeric: Mapped[Decimal | None] = mapped_column(Numeric(), nullable=True)
    unit: Mapped[str | None] = mapped_column(String(16), nullable=True)
    data_state: Mapped[str] = mapped_column(String(20), nullable=False)
    value_origin: Mapped[str] = mapped_column(String(16), nullable=False)
    source_name: Mapped[str] = mapped_column(
        String(50),
        nullable=False,
        default="open_food_facts",
        server_default=text("'open_food_facts'"),
    )
    raw_value_text: Mapped[str | None] = mapped_column(Text, nullable=True)
    raw_unit: Mapped[str | None] = mapped_column(Text, nullable=True)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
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

    product: Mapped["Product"] = relationship("Product", back_populates="nutrition_facts")
