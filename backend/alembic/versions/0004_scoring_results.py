"""scoring_results and current_scoring_result_id pointer

Revision ID: 0004
Revises: 0003
Create Date: 2026-12-22 03:20:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = "0004"
down_revision: str | Sequence[str] | None = "0003"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Create immutable scoring_results table and products.current_scoring_result_id pointer."""
    op.create_table(
        "scoring_results",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            server_default=sa.text("gen_random_uuid()"),
            nullable=False,
        ),
        sa.Column("product_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("source_record_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("engine_version", sa.String(length=16), nullable=False),
        sa.Column("taxonomy_hash", sa.CHAR(length=64), nullable=False),
        sa.Column("tag_source_rule_hash", sa.CHAR(length=64), nullable=False),
        sa.Column("input_hash", sa.CHAR(length=64), nullable=False),
        sa.Column("profile", sa.String(length=32), nullable=True),
        sa.Column("basis", sa.String(length=16), nullable=True),
        sa.Column("sugar_basis", sa.String(length=32), nullable=True),
        sa.Column("scoreable", sa.Boolean(), nullable=False),
        sa.Column(
            "is_interval",
            sa.Boolean(),
            server_default=sa.text("false"),
            nullable=False,
        ),
        sa.Column("score", sa.Numeric(precision=5, scale=2), nullable=True),
        sa.Column("score_min", sa.Numeric(precision=5, scale=2), nullable=True),
        sa.Column("score_max", sa.Numeric(precision=5, scale=2), nullable=True),
        sa.Column("grade", sa.CHAR(length=1), nullable=True),
        sa.Column("grade_min", sa.CHAR(length=1), nullable=True),
        sa.Column("grade_max", sa.CHAR(length=1), nullable=True),
        sa.Column("withholding_reason", sa.String(length=64), nullable=True),
        sa.Column(
            "missing_inputs",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'[]'::jsonb"),
            nullable=False,
        ),
        sa.Column(
            "warnings",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'[]'::jsonb"),
            nullable=False,
        ),
        sa.Column("negative_points", sa.Integer(), nullable=True),
        sa.Column("positive_points_min", sa.Integer(), nullable=True),
        sa.Column("positive_points_max", sa.Integer(), nullable=True),
        sa.Column(
            "protein_capped",
            sa.Boolean(),
            server_default=sa.text("false"),
            nullable=False,
        ),
        sa.Column("input_snapshot", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column(
            "computed_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(["product_id"], ["products.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(
            ["source_record_id"],
            ["product_source_records.id"],
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "product_id",
            "engine_version",
            "input_hash",
            name="uq_scoring_results_product_engine_hash",
        ),
        sa.CheckConstraint(
            "engine_version IN ('v1.0.0', 'v1.1.0')",
            name="ck_scoring_results_engine_version",
        ),
        sa.CheckConstraint(
            "taxonomy_hash ~ '^[0-9a-f]{64}$' "
            "AND tag_source_rule_hash ~ '^[0-9a-f]{64}$' "
            "AND input_hash ~ '^[0-9a-f]{64}$'",
            name="ck_scoring_results_hash_formats",
        ),
        sa.CheckConstraint(
            "profile IS NULL OR profile IN "
            "('general_solid_foods_100g', 'non_dairy_beverages_100ml')",
            name="ck_scoring_results_profile",
        ),
        sa.CheckConstraint(
            "basis IS NULL OR basis IN ('100g', '100ml')",
            name="ck_scoring_results_basis",
        ),
        sa.CheckConstraint(
            "sugar_basis IS NULL OR sugar_basis = 'added_sugars'",
            name="ck_scoring_results_sugar_basis",
        ),
        sa.CheckConstraint(
            "score IS NULL OR (score >= 0 AND score <= 100)",
            name="ck_scoring_results_score_range",
        ),
        sa.CheckConstraint(
            "score_min IS NULL OR (score_min >= 0 AND score_min <= 100)",
            name="ck_scoring_results_score_min_range",
        ),
        sa.CheckConstraint(
            "score_max IS NULL OR (score_max >= 0 AND score_max <= 100)",
            name="ck_scoring_results_score_max_range",
        ),
        sa.CheckConstraint(
            "grade IS NULL OR grade IN ('A', 'B', 'C', 'D', 'E')",
            name="ck_scoring_results_grade",
        ),
        sa.CheckConstraint(
            "grade_min IS NULL OR grade_min IN ('A', 'B', 'C', 'D', 'E')",
            name="ck_scoring_results_grade_min",
        ),
        sa.CheckConstraint(
            "grade_max IS NULL OR grade_max IN ('A', 'B', 'C', 'D', 'E')",
            name="ck_scoring_results_grade_max",
        ),
        sa.CheckConstraint(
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
    op.create_index("ix_scoring_results_product_id", "scoring_results", ["product_id"])
    op.create_index(
        "ix_scoring_results_source_record_id",
        "scoring_results",
        ["source_record_id"],
    )

    op.add_column(
        "products",
        sa.Column(
            "current_scoring_result_id",
            postgresql.UUID(as_uuid=True),
            nullable=True,
        ),
    )
    op.create_foreign_key(
        "fk_products_current_scoring_result_id",
        "products",
        "scoring_results",
        ["current_scoring_result_id"],
        ["id"],
        ondelete="SET NULL",
    )
    op.create_index(
        "ix_products_current_scoring_result_id",
        "products",
        ["current_scoring_result_id"],
    )


def downgrade() -> None:
    """Drop current_scoring_result_id pointer and scoring_results table."""
    op.drop_index("ix_products_current_scoring_result_id", table_name="products")
    op.drop_constraint("fk_products_current_scoring_result_id", "products", type_="foreignkey")
    op.drop_column("products", "current_scoring_result_id")

    op.drop_index("ix_scoring_results_source_record_id", table_name="scoring_results")
    op.drop_index("ix_scoring_results_product_id", table_name="scoring_results")
    op.drop_table("scoring_results")
