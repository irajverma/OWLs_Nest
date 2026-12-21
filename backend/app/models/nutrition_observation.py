"""Normalized v3.6 per-observation audit & hashing SQLAlchemy ORM model."""

import uuid
from datetime import datetime
from decimal import Decimal
from typing import TYPE_CHECKING

from sqlalchemy import (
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
from sqlalchemy.dialects.postgresql import UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base

if TYPE_CHECKING:
    from app.models.source_record import ProductSourceRecord


class ProductNutritionObservation(Base):
    """Per-source-record OFF v3.6 nutrition observation preserving all 21 hashed fields."""

    __tablename__ = "product_nutrition_observations"
    __table_args__ = (
        UniqueConstraint(
            "source_record_id",
            "set_kind",
            "set_ordinal",
            "observation_ordinal",
            name="uq_obs_source_set_obs_ordinal",
        ),
        Index("ix_obs_source_record_id", "source_record_id"),
        CheckConstraint(
            "set_kind IN ('aggregated_set', 'input_set')",
            name="ck_obs_set_kind",
        ),
        CheckConstraint("set_ordinal >= 0", name="ck_obs_set_ordinal"),
        CheckConstraint("observation_ordinal >= 0", name="ck_obs_observation_ordinal"),
        CheckConstraint(
            "set_kind <> 'aggregated_set' OR set_ordinal = 0",
            name="ck_obs_aggregated_ordinal",
        ),
        CheckConstraint(
            "preparation IN ('as_sold', 'prepared', 'unknown', 'unsupported')",
            name="ck_obs_preparation",
        ),
        CheckConstraint(
            "source_class IN ("
            "'packaging', 'manufacturer', 'estimate', 'rules', "
            "'ml', 'absent', 'malformed', 'unknown'"
            ")",
            name="ck_obs_source_class",
        ),
        CheckConstraint(
            "basis IN ('100g', '100ml', 'serving', 'unsupported')",
            name="ck_obs_basis",
        ),
        CheckConstraint(
            "raw_basis_value_type IN "
            "('absent', 'null', 'string', 'boolean', 'number', 'array', 'object') "
            "AND ("
            "(raw_basis_value_type IN ('absent', 'null') AND raw_basis IS NULL "
            "AND raw_basis_truncated = false) "
            "OR "
            "(raw_basis_value_type NOT IN ('absent', 'null') AND raw_basis IS NOT NULL)"
            ")",
            name="ck_obs_raw_basis_consistency",
        ),
        CheckConstraint(
            "modifier IS NULL OR modifier IN ('~', '<', '>')",
            name="ck_obs_modifier",
        ),
        CheckConstraint(
            "eligibility_status IN ("
            "'invalid', 'unsupported_context', 'unmapped_or_skipped', 'excluded_policy', "
            "'eligible_candidate', 'selected_known', 'superseded_duplicate', 'selected_conflicting'"
            ")",
            name="ck_obs_eligibility_status",
        ),
        CheckConstraint(
            "raw_value_numeric IS NULL OR "
            "(raw_value_numeric >= 0 AND raw_value_numeric < 100000000)",
            name="ck_obs_raw_value_magnitude",
        ),
        CheckConstraint(
            "canonical_value_numeric IS NULL OR "
            "(canonical_value_numeric >= 0 AND canonical_value_numeric < 100000000)",
            name="ck_obs_canonical_value_magnitude",
        ),
        CheckConstraint(
            "value_computed_numeric IS NULL OR "
            "(value_computed_numeric >= 0 AND value_computed_numeric < 100000000)",
            name="ck_obs_value_computed_magnitude",
        ),
        CheckConstraint(
            "(canonical_value_numeric IS NULL AND canonical_unit IS NULL) "
            "OR ("
            "canonical_value_numeric IS NOT NULL AND canonical_unit IS NOT NULL "
            "AND canonical_unit IN ('g', 'kcal', 'kJ') AND canonical_nutrient_key IS NOT NULL"
            ")",
            name="ck_obs_canonical_tuple_consistency",
        ),
        CheckConstraint(
            "(canonical_unit IS NULL AND canonical_value_numeric IS NULL) "
            "OR ("
            "canonical_unit IS NOT NULL AND canonical_nutrient_key IS NOT NULL AND ("
            "(canonical_nutrient_key = 'energy_kcal' AND canonical_unit = 'kcal') "
            "OR (canonical_nutrient_key = 'energy_kj' AND canonical_unit = 'kJ') "
            "OR (canonical_nutrient_key NOT IN ('energy_kcal', 'energy_kj') "
            "AND canonical_unit = 'g')"
            "))",
            name="ck_obs_canonical_unit_key_match",
        ),
        CheckConstraint(
            "eligibility_status NOT IN ("
            "'eligible_candidate', 'selected_known', 'superseded_duplicate', 'selected_conflicting'"
            ") "
            "OR ("
            "set_kind = 'aggregated_set' "
            "AND set_ordinal = 0 "
            "AND preparation = 'as_sold' "
            "AND basis IN ('100g', '100ml', 'serving') "
            "AND modifier IS NULL "
            "AND source_class IN ('packaging', 'manufacturer') "
            "AND canonical_nutrient_key IS NOT NULL "
            "AND canonical_unit IS NOT NULL "
            "AND canonical_unit IN ('g', 'kcal', 'kJ') "
            "AND canonical_value_numeric IS NOT NULL "
            "AND raw_value_numeric IS NOT NULL"
            ")",
            name="ck_obs_selected_eligibility_consistency",
        ),
        CheckConstraint(
            "source_class NOT IN ('estimate', 'rules', 'ml') "
            "OR eligibility_status IN ("
            "'invalid', 'unsupported_context', 'unmapped_or_skipped', 'excluded_policy'"
            ")",
            name="ck_obs_excluded_policy_sources_consistency",
        ),
        CheckConstraint(
            "source_class NOT IN ('absent', 'malformed', 'unknown') "
            "OR eligibility_status IN ("
            "'invalid', 'unsupported_context', 'unmapped_or_skipped', 'excluded_policy'"
            ")",
            name="ck_obs_non_scoreable_source_consistency",
        ),
        CheckConstraint(
            "modifier IS NULL OR ("
            "modifier IN ('~', '<', '>') AND eligibility_status IN ("
            "'invalid', 'unsupported_context', 'unmapped_or_skipped', 'excluded_policy'"
            "))",
            name="ck_obs_modifier_exclusion_consistency",
        ),
        CheckConstraint(
            "eligibility_status <> 'invalid' "
            "OR (canonical_value_numeric IS NULL AND canonical_unit IS NULL)",
            name="ck_obs_invalid_null_canonical",
        ),
        CheckConstraint(
            "eligibility_status NOT IN ('unsupported_context', 'unmapped_or_skipped') "
            "OR (canonical_value_numeric IS NULL AND canonical_unit IS NULL)",
            name="ck_obs_non_projected_null_canonical",
        ),
        CheckConstraint(
            "basis <> 'unsupported' "
            "OR eligibility_status IN ('invalid', 'unsupported_context', 'unmapped_or_skipped')",
            name="ck_obs_unsupported_basis_consistency",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
        server_default=text("gen_random_uuid()"),
    )
    source_record_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("product_source_records.id", ondelete="CASCADE"),
        nullable=False,
    )
    set_kind: Mapped[str] = mapped_column(String(16), nullable=False)
    set_ordinal: Mapped[int] = mapped_column(Integer, nullable=False)
    observation_ordinal: Mapped[int] = mapped_column(Integer, nullable=False)
    preparation: Mapped[str] = mapped_column(String(16), nullable=False)
    source_class: Mapped[str] = mapped_column(String(16), nullable=False)
    basis: Mapped[str] = mapped_column(String(16), nullable=False)
    raw_nutrient_key: Mapped[str] = mapped_column(Text, nullable=False)
    raw_basis: Mapped[str | None] = mapped_column(Text, nullable=True)
    raw_basis_truncated: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=False,
        server_default=text("false"),
    )
    raw_basis_value_type: Mapped[str] = mapped_column(String(16), nullable=False)
    raw_value_text: Mapped[str | None] = mapped_column(Text, nullable=True)
    raw_value_numeric: Mapped[Decimal | None] = mapped_column(Numeric(), nullable=True)
    raw_unit: Mapped[str | None] = mapped_column(Text, nullable=True)
    raw_modifier: Mapped[str | None] = mapped_column(Text, nullable=True)
    modifier: Mapped[str | None] = mapped_column(String(4), nullable=True)
    value_computed_numeric: Mapped[Decimal | None] = mapped_column(Numeric(), nullable=True)
    canonical_nutrient_key: Mapped[str | None] = mapped_column(String(64), nullable=True)
    canonical_value_numeric: Mapped[Decimal | None] = mapped_column(Numeric(), nullable=True)
    canonical_unit: Mapped[str | None] = mapped_column(String(16), nullable=True)
    eligibility_status: Mapped[str] = mapped_column(String(32), nullable=False)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )

    source_record: Mapped["ProductSourceRecord"] = relationship(
        "ProductSourceRecord", back_populates="observations"
    )
