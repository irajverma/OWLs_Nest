"""Versioned immutable scoring results SQLAlchemy ORM model."""

import uuid
from datetime import datetime
from decimal import Decimal
from typing import TYPE_CHECKING, Any

from sqlalchemy import (
    CHAR,
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Numeric,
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
    from app.models.source_record import ProductSourceRecord


class ScoringResultRecord(Base):
    """Immutable versioned product score / withholding evaluation linked to canonical inputs."""

    __tablename__ = "scoring_results"
    __table_args__ = (
        UniqueConstraint(
            "product_id",
            "engine_version",
            "input_hash",
            name="uq_scoring_results_product_engine_hash",
        ),
        Index("ix_scoring_results_product_id", "product_id"),
        Index("ix_scoring_results_source_record_id", "source_record_id"),
        CheckConstraint(
            "engine_version IN ('v1.0.0', 'v1.1.0', 'v2.0.0')",
            name="ck_scoring_results_engine_version",
        ),
        CheckConstraint(
            "input_hash ~ '^[0-9a-f]{64}$' AND ("
            "(engine_version IN ('v1.0.0', 'v1.1.0') "
            "AND taxonomy_hash IS NOT NULL AND taxonomy_hash ~ '^[0-9a-f]{64}$' "
            "AND tag_source_rule_hash IS NOT NULL AND tag_source_rule_hash ~ '^[0-9a-f]{64}$') "
            "OR "
            "(engine_version = 'v2.0.0' "
            "AND registry_hash IS NOT NULL AND registry_hash ~ '^[0-9a-f]{64}$' "
            "AND classifier_rule_hash IS NOT NULL AND classifier_rule_hash ~ '^[0-9a-f]{64}$' "
            "AND classification_domain IN "
            "('human_edible', 'animal_pet_food', 'non_food', 'uncertain_unclassified'))"
            ")",
            name="ck_scoring_results_hash_formats",
        ),
        CheckConstraint(
            "profile IS NULL OR profile IN "
            "('general_solid_foods_100g', 'non_dairy_beverages_100ml', "
            "'plain_drinking_water_100ml')",
            name="ck_scoring_results_profile",
        ),
        CheckConstraint(
            "basis IS NULL OR basis IN ('100g', '100ml')",
            name="ck_scoring_results_basis",
        ),
        CheckConstraint(
            "sugar_basis IS NULL OR sugar_basis IN "
            "('added_sugars', 'bounded_total_sugars_interval', 'water_zero_declared')",
            name="ck_scoring_results_sugar_basis",
        ),
        CheckConstraint(
            "classification_domain IS NULL OR classification_domain IN "
            "('human_edible', 'animal_pet_food', 'non_food', 'uncertain_unclassified')",
            name="ck_scoring_results_classification_domain",
        ),
        CheckConstraint(
            "policy_status IS NULL OR policy_status IN "
            "('draft', 'scientific_review', 'policy_excluded', "
            "'provisional_launch', 'approved', 'deprecated')",
            name="ck_scoring_results_policy_status",
        ),
        CheckConstraint(
            "score IS NULL OR (score >= 0 AND score <= 100)",
            name="ck_scoring_results_score_range",
        ),
        CheckConstraint(
            "score_min IS NULL OR (score_min >= 0 AND score_min <= 100)",
            name="ck_scoring_results_score_min_range",
        ),
        CheckConstraint(
            "score_max IS NULL OR (score_max >= 0 AND score_max <= 100)",
            name="ck_scoring_results_score_max_range",
        ),
        CheckConstraint(
            "grade IS NULL OR grade IN ('A', 'B', 'C', 'D', 'E')",
            name="ck_scoring_results_grade",
        ),
        CheckConstraint(
            "grade_min IS NULL OR grade_min IN ('A', 'B', 'C', 'D', 'E')",
            name="ck_scoring_results_grade_min",
        ),
        CheckConstraint(
            "grade_max IS NULL OR grade_max IN ('A', 'B', 'C', 'D', 'E')",
            name="ck_scoring_results_grade_max",
        ),
        CheckConstraint(
            "("
            "scoreable = false "
            "AND withholding_reason IS NOT NULL "
            "AND is_interval = false "
            "AND score IS NULL "
            "AND score_min IS NULL "
            "AND score_max IS NULL "
            "AND grade IS NULL "
            "AND grade_min IS NULL "
            "AND grade_max IS NULL"
            ") OR ("
            "scoreable = true "
            "AND withholding_reason IS NULL "
            "AND (("
            "is_interval = false "
            "AND score IS NOT NULL "
            "AND grade IS NOT NULL "
            "AND score_min IS NULL "
            "AND score_max IS NULL "
            "AND grade_min IS NULL "
            "AND grade_max IS NULL"
            ") OR ("
            "is_interval = true "
            "AND score IS NULL "
            "AND score_min IS NOT NULL "
            "AND score_max IS NOT NULL "
            "AND score_min < score_max "
            "AND grade_min IS NOT NULL "
            "AND grade_max IS NOT NULL"
            "))"
            ")",
            name="ck_scoring_results_scoreable_consistency",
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
        ForeignKey("product_source_records.id", ondelete="SET NULL"),
        nullable=True,
    )
    engine_version: Mapped[str] = mapped_column(String(16), nullable=False)
    taxonomy_hash: Mapped[str | None] = mapped_column(CHAR(64), nullable=True)
    tag_source_rule_hash: Mapped[str | None] = mapped_column(CHAR(64), nullable=True)
    classification_domain: Mapped[str | None] = mapped_column(String(32), nullable=True)
    category_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    policy_status: Mapped[str | None] = mapped_column(String(32), nullable=True)
    registry_hash: Mapped[str | None] = mapped_column(CHAR(64), nullable=True)
    classifier_rule_hash: Mapped[str | None] = mapped_column(CHAR(64), nullable=True)
    input_hash: Mapped[str] = mapped_column(CHAR(64), nullable=False)
    profile: Mapped[str | None] = mapped_column(String(32), nullable=True)
    basis: Mapped[str | None] = mapped_column(String(16), nullable=True)
    sugar_basis: Mapped[str | None] = mapped_column(String(32), nullable=True)
    scoreable: Mapped[bool] = mapped_column(Boolean, nullable=False)
    is_interval: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=False,
        server_default=text("false"),
    )
    score: Mapped[Decimal | None] = mapped_column(Numeric(5, 2), nullable=True)
    score_min: Mapped[Decimal | None] = mapped_column(Numeric(5, 2), nullable=True)
    score_max: Mapped[Decimal | None] = mapped_column(Numeric(5, 2), nullable=True)
    grade: Mapped[str | None] = mapped_column(CHAR(1), nullable=True)
    grade_min: Mapped[str | None] = mapped_column(CHAR(1), nullable=True)
    grade_max: Mapped[str | None] = mapped_column(CHAR(1), nullable=True)
    withholding_reason: Mapped[str | None] = mapped_column(String(64), nullable=True)
    missing_inputs: Mapped[list[str]] = mapped_column(
        JSONB,
        nullable=False,
        default=list,
        server_default=text("'[]'::jsonb"),
    )
    warnings: Mapped[list[str]] = mapped_column(
        JSONB,
        nullable=False,
        default=list,
        server_default=text("'[]'::jsonb"),
    )
    negative_points: Mapped[int | None] = mapped_column(Integer, nullable=True)
    positive_points_min: Mapped[int | None] = mapped_column(Integer, nullable=True)
    positive_points_max: Mapped[int | None] = mapped_column(Integer, nullable=True)
    protein_capped: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=False,
        server_default=text("false"),
    )
    input_snapshot: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
    computed_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )

    product: Mapped["Product"] = relationship(
        "Product",
        foreign_keys=[product_id],
        back_populates="scoring_results",
    )
    source_record: Mapped["ProductSourceRecord | None"] = relationship(
        "ProductSourceRecord",
        foreign_keys=[source_record_id],
    )
