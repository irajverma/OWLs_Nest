"""v3.0.0 available-data scoring coverage, uncertainty bounds, and explanation columns

Revision ID: 0006
Revises: 0005
Create Date: 2026-12-29 14:00:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import context, op
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = "0006"
down_revision: str | Sequence[str] | None = "0005"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Extend scoring_results for v3.0.0 available-data metrics while preserving v1.x/v2.0.0."""
    op.drop_constraint("ck_scoring_results_engine_version", "scoring_results", type_="check")
    op.drop_constraint("ck_scoring_results_hash_formats", "scoring_results", type_="check")
    op.drop_constraint("ck_scoring_results_profile", "scoring_results", type_="check")
    op.drop_constraint("ck_scoring_results_sugar_basis", "scoring_results", type_="check")

    op.add_column(
        "scoring_results",
        sa.Column("engine_family", sa.String(length=32), nullable=True),
    )
    op.add_column(
        "scoring_results",
        sa.Column("scoreability_tier", sa.String(length=16), nullable=True),
    )
    op.alter_column(
        "scoring_results",
        "profile",
        type_=sa.String(length=64),
        existing_type=sa.String(length=32),
        nullable=True,
    )
    op.add_column(
        "scoring_results",
        sa.Column("direct_coverage_percent", sa.Numeric(precision=5, scale=2), nullable=True),
    )
    op.add_column(
        "scoring_results",
        sa.Column("effective_coverage_percent", sa.Numeric(precision=5, scale=2), nullable=True),
    )
    op.add_column(
        "scoring_results",
        sa.Column("coverage_tier", sa.String(length=24), nullable=True),
    )
    op.add_column(
        "scoring_results",
        sa.Column("available_dimensions_count", sa.Integer(), nullable=True),
    )
    op.add_column(
        "scoring_results",
        sa.Column("total_dimensions_count", sa.Integer(), nullable=True),
    )
    op.add_column(
        "scoring_results",
        sa.Column("dimension_breakdown", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
    )
    op.add_column(
        "scoring_results",
        sa.Column("score_floor", sa.Numeric(precision=5, scale=2), nullable=True),
    )
    op.add_column(
        "scoring_results",
        sa.Column("score_ceiling", sa.Numeric(precision=5, scale=2), nullable=True),
    )
    op.add_column(
        "scoring_results",
        sa.Column("explanation_summary", sa.Text(), nullable=True),
    )

    op.create_check_constraint(
        "ck_scoring_results_engine_version",
        "scoring_results",
        "engine_version IN ('v1.0.0', 'v1.1.0', 'v2.0.0', 'v3.0.0')",
    )
    op.create_check_constraint(
        "ck_scoring_results_hash_formats",
        "scoring_results",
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
    )
    op.create_check_constraint(
        "ck_scoring_results_profile",
        "scoring_results",
        "profile IS NULL OR ("
        "(engine_version IN ('v1.0.0', 'v1.1.0', 'v2.0.0') "
        "AND profile IN ('general_solid_foods_100g', 'non_dairy_beverages_100ml', "
        "'plain_drinking_water_100ml')) "
        "OR "
        "(engine_version = 'v3.0.0' AND profile ~ '^[a-z0-9_]{3,64}$')"
        ")",
    )
    op.create_check_constraint(
        "ck_scoring_results_engine_family",
        "scoring_results",
        "engine_family IS NULL OR engine_family IN "
        "('solid_core', 'dairy_plant_milk', 'cheese', 'fats_nuts_seeds', "
        "'protein_mains', 'beverage', 'prepared_composite', 'sweetener_ref')",
    )
    op.create_check_constraint(
        "ck_scoring_results_scoreability_tier",
        "scoring_results",
        "scoreability_tier IS NULL OR scoreability_tier IN ('reliable', 'partial', 'insufficient')",
    )
    op.create_check_constraint(
        "ck_scoring_results_sugar_basis",
        "scoring_results",
        "sugar_basis IS NULL OR sugar_basis IN "
        "('added_sugars', 'total_sugars_fallback', 'total_sugars_free_sugars', "
        "'intrinsic_fruit_sugars', 'bounded_total_sugars_interval', 'water_zero_declared')",
    )
    op.create_check_constraint(
        "ck_scoring_results_coverage_tier",
        "scoring_results",
        "coverage_tier IS NULL OR coverage_tier IN "
        "('complete_direct', 'proxy_complete', 'high_partial', 'moderate_partial', 'insufficient')",
    )
    op.create_check_constraint(
        "ck_scoring_results_direct_cov_range",
        "scoring_results",
        "direct_coverage_percent IS NULL OR "
        "(direct_coverage_percent >= 0 AND direct_coverage_percent <= 100)",
    )
    op.create_check_constraint(
        "ck_scoring_results_eff_cov_range",
        "scoring_results",
        "effective_coverage_percent IS NULL OR "
        "(effective_coverage_percent >= 0 AND effective_coverage_percent <= 100)",
    )
    op.create_check_constraint(
        "ck_scoring_results_score_floor_range",
        "scoring_results",
        "score_floor IS NULL OR (score_floor >= 0 AND score_floor <= 100)",
    )
    op.create_check_constraint(
        "ck_scoring_results_score_ceiling_range",
        "scoring_results",
        "score_ceiling IS NULL OR (score_ceiling >= 0 AND score_ceiling <= 100)",
    )


def downgrade() -> None:
    """Fail-closed downgrade when v3.0.0 rows exist; restore 0005 constraints otherwise."""
    if not context.is_offline_mode():
        incompatible_count = (
            op.get_bind()
            .execute(
                sa.text(
                    "SELECT COUNT(*) FROM scoring_results WHERE "
                    "engine_version = 'v3.0.0' "
                    "OR engine_family IS NOT NULL "
                    "OR scoreability_tier IS NOT NULL "
                    "OR (profile IS NOT NULL AND profile NOT IN "
                    "('general_solid_foods_100g', 'non_dairy_beverages_100ml', "
                    "'plain_drinking_water_100ml')) "
                    "OR sugar_basis IN ('total_sugars_fallback', 'total_sugars_free_sugars', "
                    "'intrinsic_fruit_sugars')"
                )
            )
            .scalar()
        )
        if incompatible_count and incompatible_count > 0:
            raise RuntimeError(
                "Refusing lossy downgrade from 0006 to 0005 while "
                f"{incompatible_count} v3.0.0 scoring_results row(s) exist."
            )

    op.drop_constraint("ck_scoring_results_score_ceiling_range", "scoring_results", type_="check")
    op.drop_constraint("ck_scoring_results_score_floor_range", "scoring_results", type_="check")
    op.drop_constraint("ck_scoring_results_eff_cov_range", "scoring_results", type_="check")
    op.drop_constraint("ck_scoring_results_direct_cov_range", "scoring_results", type_="check")
    op.drop_constraint("ck_scoring_results_coverage_tier", "scoring_results", type_="check")
    op.drop_constraint("ck_scoring_results_scoreability_tier", "scoring_results", type_="check")
    op.drop_constraint("ck_scoring_results_engine_family", "scoring_results", type_="check")
    op.drop_constraint("ck_scoring_results_sugar_basis", "scoring_results", type_="check")
    op.drop_constraint("ck_scoring_results_profile", "scoring_results", type_="check")
    op.drop_constraint("ck_scoring_results_hash_formats", "scoring_results", type_="check")
    op.drop_constraint("ck_scoring_results_engine_version", "scoring_results", type_="check")

    op.drop_column("scoring_results", "explanation_summary")
    op.drop_column("scoring_results", "score_ceiling")
    op.drop_column("scoring_results", "score_floor")
    op.drop_column("scoring_results", "dimension_breakdown")
    op.drop_column("scoring_results", "total_dimensions_count")
    op.drop_column("scoring_results", "available_dimensions_count")
    op.drop_column("scoring_results", "coverage_tier")
    op.drop_column("scoring_results", "effective_coverage_percent")
    op.drop_column("scoring_results", "direct_coverage_percent")
    op.alter_column(
        "scoring_results",
        "profile",
        type_=sa.String(length=32),
        existing_type=sa.String(length=64),
        nullable=True,
    )
    op.drop_column("scoring_results", "scoreability_tier")
    op.drop_column("scoring_results", "engine_family")

    op.create_check_constraint(
        "ck_scoring_results_engine_version",
        "scoring_results",
        "engine_version IN ('v1.0.0', 'v1.1.0', 'v2.0.0')",
    )
    op.create_check_constraint(
        "ck_scoring_results_hash_formats",
        "scoring_results",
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
    )
    op.create_check_constraint(
        "ck_scoring_results_profile",
        "scoring_results",
        "profile IS NULL OR profile IN "
        "('general_solid_foods_100g', 'non_dairy_beverages_100ml', 'plain_drinking_water_100ml')",
    )
    op.create_check_constraint(
        "ck_scoring_results_sugar_basis",
        "scoring_results",
        "sugar_basis IS NULL OR sugar_basis IN "
        "('added_sugars', 'bounded_total_sugars_interval', 'water_zero_declared')",
    )
