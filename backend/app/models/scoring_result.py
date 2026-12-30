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
    Text,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.dialects.postgresql import UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base

if TYPE_CHECKING:
    from app.models.ai_scoring_evaluation import AiScoringEvaluation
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
            "engine_version IN ('v1.0.0', 'v1.1.0', 'v2.0.0', 'v3.0.0')",
            name="ck_scoring_results_engine_version",
        ),
        CheckConstraint(
            "input_hash ~ '^[0-9a-f]{64}$' AND ("
            "(engine_version IN ('v1.0.0', 'v1.1.0') "
            "AND taxonomy_hash IS NOT NULL AND taxonomy_hash ~ '^[0-9a-f]{64}$' "
            "AND tag_source_rule_hash IS NOT NULL AND tag_source_rule_hash ~ '^[0-9a-f]{64}$') "
            "OR "
            "(engine_version IN ('v2.0.0', 'v3.0.0') "
            "AND registry_hash IS NOT NULL AND registry_hash ~ '^[0-9a-f]{64}$' "
            "AND classifier_rule_hash IS NOT NULL AND classifier_rule_hash ~ '^[0-9a-f]{64}$' "
            "AND classification_domain IN "
            "('human_edible', 'animal_pet_food', 'non_food', 'uncertain_unclassified'))"
            ")",
            name="ck_scoring_results_hash_formats",
        ),
        CheckConstraint(
            "profile IS NULL OR ("
            "(engine_version IN ('v1.0.0', 'v1.1.0', 'v2.0.0') "
            "AND profile IN ('general_solid_foods_100g', 'non_dairy_beverages_100ml', "
            "'plain_drinking_water_100ml')) "
            "OR "
            "(engine_version = 'v3.0.0' AND profile ~ '^[a-z0-9_]{3,64}$')"
            ")",
            name="ck_scoring_results_profile",
        ),
        CheckConstraint(
            "engine_family IS NULL OR engine_family IN "
            "('solid_core', 'dairy_plant_milk', 'cheese', 'fats_nuts_seeds', "
            "'protein_mains', 'beverage', 'prepared_composite', 'sweetener_ref')",
            name="ck_scoring_results_engine_family",
        ),
        CheckConstraint(
            "scoreability_tier IS NULL OR scoreability_tier IN "
            "('reliable', 'partial', 'insufficient')",
            name="ck_scoring_results_scoreability_tier",
        ),
        CheckConstraint(
            "basis IS NULL OR basis IN ('100g', '100ml')",
            name="ck_scoring_results_basis",
        ),
        CheckConstraint(
            "sugar_basis IS NULL OR sugar_basis IN "
            "('added_sugars', 'total_sugars_fallback', 'total_sugars_free_sugars', "
            "'intrinsic_fruit_sugars', 'bounded_total_sugars_interval', 'water_zero_declared')",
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
            "coverage_tier IS NULL OR coverage_tier IN "
            "('complete_direct', 'proxy_complete', 'high_partial', 'moderate_partial', 'insufficient')",
            name="ck_scoring_results_coverage_tier",
        ),
        CheckConstraint(
            "direct_coverage_percent IS NULL OR "
            "(direct_coverage_percent >= 0 AND direct_coverage_percent <= 100)",
            name="ck_scoring_results_direct_cov_range",
        ),
        CheckConstraint(
            "effective_coverage_percent IS NULL OR "
            "(effective_coverage_percent >= 0 AND effective_coverage_percent <= 100)",
            name="ck_scoring_results_eff_cov_range",
        ),
        CheckConstraint(
            "score_floor IS NULL OR (score_floor >= 0 AND score_floor <= 100)",
            name="ck_scoring_results_score_floor_range",
        ),
        CheckConstraint(
            "score_ceiling IS NULL OR (score_ceiling >= 0 AND score_ceiling <= 100)",
            name="ck_scoring_results_score_ceiling_range",
        ),
        CheckConstraint(
            "evaluation_pathway IN ('deterministic', 'ai_assisted')",
            name="ck_scoring_results_evaluation_pathway",
        ),
        CheckConstraint(
            "(evaluation_pathway = 'deterministic' AND ai_evaluation_id IS NULL "
            "AND ai_methodology_version IS NULL) "
            "OR "
            "(evaluation_pathway = 'ai_assisted' AND ai_evaluation_id IS NOT NULL "
            "AND ai_methodology_version IS NOT NULL)",
            name="ck_scoring_results_ai_pathway_consistency",
        ),
        Index("ix_scoring_results_ai_evaluation_id", "ai_evaluation_id"),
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
    profile: Mapped[str | None] = mapped_column(String(64), nullable=True)
    engine_family: Mapped[str | None] = mapped_column(String(32), nullable=True)
    scoreability_tier: Mapped[str | None] = mapped_column(String(16), nullable=True)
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
    direct_coverage_percent: Mapped[Decimal | None] = mapped_column(Numeric(5, 2), nullable=True)
    effective_coverage_percent: Mapped[Decimal | None] = mapped_column(Numeric(5, 2), nullable=True)
    coverage_tier: Mapped[str | None] = mapped_column(String(24), nullable=True)
    available_dimensions_count: Mapped[int | None] = mapped_column(Integer, nullable=True)
    total_dimensions_count: Mapped[int | None] = mapped_column(Integer, nullable=True)
    dimension_breakdown: Mapped[dict[str, str] | None] = mapped_column(JSONB, nullable=True)
    score_floor: Mapped[Decimal | None] = mapped_column(Numeric(5, 2), nullable=True)
    score_ceiling: Mapped[Decimal | None] = mapped_column(Numeric(5, 2), nullable=True)
    explanation_summary: Mapped[str | None] = mapped_column(Text, nullable=True)
    evaluation_pathway: Mapped[str] = mapped_column(
        String(16),
        nullable=False,
        default="deterministic",
        server_default=text("'deterministic'"),
    )
    ai_evaluation_id: Mapped[uuid.UUID | None] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey(
            "ai_scoring_evaluations.id",
            ondelete="NO ACTION",
            name="fk_scoring_results_ai_evaluation_id",
            use_alter=True,
        ),
        nullable=True,
    )
    ai_methodology_version: Mapped[str | None] = mapped_column(String(32), nullable=True)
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
    ai_evaluation: Mapped["AiScoringEvaluation | None"] = relationship(
        "AiScoringEvaluation",
        foreign_keys=[ai_evaluation_id],
    )
