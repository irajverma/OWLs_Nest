"""Canonical product SQLAlchemy ORM model."""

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
    Numeric,
    String,
    Text,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import ARRAY, JSONB
from sqlalchemy.dialects.postgresql import UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base

if TYPE_CHECKING:
    from app.models.allergen import ProductAllergen
    from app.models.ingredient import ProductIngredient
    from app.models.nutrition import ProductNutrition
    from app.models.provenance_log import DataProvenanceLog
    from app.models.scoring_result import ScoringResultRecord
    from app.models.source_record import ProductSourceRecord


class Product(Base):
    """Canonical product entity keyed internally by 14-digit GTIN-14."""

    __tablename__ = "products"
    __table_args__ = (
        UniqueConstraint("gtin14", name="uq_products_gtin14"),
        Index("ix_products_barcode", "barcode"),
        Index("ix_products_current_scoring_result_id", "current_scoring_result_id"),
        CheckConstraint(
            "barcode_format IS NULL OR barcode_format IN ('EAN_8', 'UPC_A', 'EAN_13', 'GTIN_14')",
            name="ck_products_barcode_format",
        ),
        CheckConstraint(
            "product_type = 'food'",
            name="ck_products_product_type",
        ),
        CheckConstraint(
            "source_completeness_score IS NULL OR "
            "(source_completeness_score >= 0 AND source_completeness_score <= 1)",
            name="ck_products_source_completeness_score",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
        server_default=text("gen_random_uuid()"),
    )
    gtin14: Mapped[str] = mapped_column(CHAR(14), nullable=False)
    barcode: Mapped[str] = mapped_column(String(14), nullable=False)
    barcode_format: Mapped[str | None] = mapped_column(String(16), nullable=True)
    product_type: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
        default="food",
        server_default=text("'food'"),
    )
    name: Mapped[str | None] = mapped_column(Text, nullable=True)
    brand: Mapped[str | None] = mapped_column(Text, nullable=True)
    generic_name: Mapped[str | None] = mapped_column(Text, nullable=True)
    quantity_text: Mapped[str | None] = mapped_column(Text, nullable=True)
    serving_size_text: Mapped[str | None] = mapped_column(Text, nullable=True)
    serving_quantity: Mapped[Decimal | None] = mapped_column(Numeric(10, 3), nullable=True)
    serving_quantity_unit: Mapped[str | None] = mapped_column(String(16), nullable=True)
    image_url: Mapped[str | None] = mapped_column(Text, nullable=True)
    image_thumb_url: Mapped[str | None] = mapped_column(Text, nullable=True)
    primary_lang: Mapped[str | None] = mapped_column(String(10), nullable=True)
    countries_tags: Mapped[list[str]] = mapped_column(
        ARRAY(Text),
        nullable=False,
        default=list,
        server_default=text("'{}'::text[]"),
    )
    languages_tags: Mapped[list[str]] = mapped_column(
        ARRAY(Text),
        nullable=False,
        default=list,
        server_default=text("'{}'::text[]"),
    )
    source_completeness_score: Mapped[Decimal | None] = mapped_column(
        Numeric(5, 4),
        nullable=True,
    )
    source_completeness_origin: Mapped[str | None] = mapped_column(String(50), nullable=True)
    data_quality_errors: Mapped[list[str]] = mapped_column(
        ARRAY(Text),
        nullable=False,
        default=list,
        server_default=text("'{}'::text[]"),
    )
    data_quality_warnings: Mapped[list[str]] = mapped_column(
        ARRAY(Text),
        nullable=False,
        default=list,
        server_default=text("'{}'::text[]"),
    )
    field_states: Mapped[dict[str, Any]] = mapped_column(
        JSONB,
        nullable=False,
        default=dict,
        server_default=text("'{}'::jsonb"),
    )
    current_scoring_result_id: Mapped[uuid.UUID | None] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey(
            "scoring_results.id",
            ondelete="SET NULL",
            use_alter=True,
            name="fk_products_current_scoring_result_id",
        ),
        nullable=True,
    )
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

    nutrition_facts: Mapped[list["ProductNutrition"]] = relationship(
        "ProductNutrition",
        back_populates="product",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )
    ingredients: Mapped[list["ProductIngredient"]] = relationship(
        "ProductIngredient",
        back_populates="product",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )
    allergens: Mapped[list["ProductAllergen"]] = relationship(
        "ProductAllergen",
        back_populates="product",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )
    source_records: Mapped[list["ProductSourceRecord"]] = relationship(
        "ProductSourceRecord",
        back_populates="product",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )
    provenance_logs: Mapped[list["DataProvenanceLog"]] = relationship(
        "DataProvenanceLog",
        back_populates="product",
        passive_deletes=True,
    )
    scoring_results: Mapped[list["ScoringResultRecord"]] = relationship(
        "ScoringResultRecord",
        foreign_keys="ScoringResultRecord.product_id",
        back_populates="product",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )
    current_scoring_result: Mapped["ScoringResultRecord | None"] = relationship(
        "ScoringResultRecord",
        foreign_keys=[current_scoring_result_id],
        post_update=True,
    )
