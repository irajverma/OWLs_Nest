"""v2.0.0 scoring governance columns, conditional hash/domain constraints, and profile expansion

Revision ID: 0005
Revises: 0004
Create Date: 2026-12-28 16:30:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import context, op

# revision identifiers, used by Alembic.
revision: str = "0005"
down_revision: str | Sequence[str] | None = "0004"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Extend scoring_results for v2.0.0 Gate 0 domains, registry hashes, and Wave-1 profiles."""
    op.drop_constraint("ck_scoring_results_engine_version", "scoring_results", type_="check")
    op.drop_constraint("ck_scoring_results_hash_formats", "scoring_results", type_="check")
    op.drop_constraint("ck_scoring_results_profile", "scoring_results", type_="check")
    op.drop_constraint("ck_scoring_results_sugar_basis", "scoring_results", type_="check")

    op.alter_column(
        "scoring_results",
        "taxonomy_hash",
        existing_type=sa.CHAR(length=64),
        nullable=True,
    )
    op.alter_column(
        "scoring_results",
        "tag_source_rule_hash",
        existing_type=sa.CHAR(length=64),
        nullable=True,
    )

    op.add_column(
        "scoring_results",
        sa.Column("classification_domain", sa.String(length=32), nullable=True),
    )
    op.add_column(
        "scoring_results",
        sa.Column("category_id", sa.String(length=64), nullable=True),
    )
    op.add_column(
        "scoring_results",
        sa.Column("policy_status", sa.String(length=32), nullable=True),
    )
    op.add_column(
        "scoring_results",
        sa.Column("registry_hash", sa.CHAR(length=64), nullable=True),
    )
    op.add_column(
        "scoring_results",
        sa.Column("classifier_rule_hash", sa.CHAR(length=64), nullable=True),
    )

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
    op.create_check_constraint(
        "ck_scoring_results_classification_domain",
        "scoring_results",
        "classification_domain IS NULL OR classification_domain IN "
        "('human_edible', 'animal_pet_food', 'non_food', 'uncertain_unclassified')",
    )
    op.create_check_constraint(
        "ck_scoring_results_policy_status",
        "scoring_results",
        "policy_status IS NULL OR policy_status IN "
        "('draft', 'scientific_review', 'policy_excluded', "
        "'provisional_launch', 'approved', 'deprecated')",
    )


def downgrade() -> None:
    """Fail-closed downgrade when v2.0.0 rows exist; restore 0004 constraints otherwise."""
    if not context.is_offline_mode():
        incompatible_count = (
            op.get_bind()
            .execute(
                sa.text(
                    "SELECT COUNT(*) FROM scoring_results WHERE "
                    "engine_version = 'v2.0.0' "
                    "OR profile = 'plain_drinking_water_100ml' "
                    "OR sugar_basis IN ('bounded_total_sugars_interval', 'water_zero_declared') "
                    "OR taxonomy_hash IS NULL "
                    "OR tag_source_rule_hash IS NULL"
                )
            )
            .scalar()
        )
        if incompatible_count and incompatible_count > 0:
            raise RuntimeError(
                "Refusing lossy downgrade from 0005 to 0004 while "
                f"{incompatible_count} v2.0.0 scoring_results row(s) exist."
            )

    op.drop_constraint("ck_scoring_results_policy_status", "scoring_results", type_="check")
    op.drop_constraint("ck_scoring_results_classification_domain", "scoring_results", type_="check")
    op.drop_constraint("ck_scoring_results_sugar_basis", "scoring_results", type_="check")
    op.drop_constraint("ck_scoring_results_profile", "scoring_results", type_="check")
    op.drop_constraint("ck_scoring_results_hash_formats", "scoring_results", type_="check")
    op.drop_constraint("ck_scoring_results_engine_version", "scoring_results", type_="check")

    op.drop_column("scoring_results", "classifier_rule_hash")
    op.drop_column("scoring_results", "registry_hash")
    op.drop_column("scoring_results", "policy_status")
    op.drop_column("scoring_results", "category_id")
    op.drop_column("scoring_results", "classification_domain")

    op.alter_column(
        "scoring_results",
        "tag_source_rule_hash",
        existing_type=sa.CHAR(length=64),
        nullable=False,
    )
    op.alter_column(
        "scoring_results",
        "taxonomy_hash",
        existing_type=sa.CHAR(length=64),
        nullable=False,
    )

    op.create_check_constraint(
        "ck_scoring_results_engine_version",
        "scoring_results",
        "engine_version IN ('v1.0.0', 'v1.1.0')",
    )
    op.create_check_constraint(
        "ck_scoring_results_hash_formats",
        "scoring_results",
        "taxonomy_hash ~ '^[0-9a-f]{64}$' "
        "AND tag_source_rule_hash ~ '^[0-9a-f]{64}$' "
        "AND input_hash ~ '^[0-9a-f]{64}$'",
    )
    op.create_check_constraint(
        "ck_scoring_results_profile",
        "scoring_results",
        "profile IS NULL OR profile IN ('general_solid_foods_100g', 'non_dairy_beverages_100ml')",
    )
    op.create_check_constraint(
        "ck_scoring_results_sugar_basis",
        "scoring_results",
        "sugar_basis IS NULL OR sugar_basis = 'added_sugars'",
    )
