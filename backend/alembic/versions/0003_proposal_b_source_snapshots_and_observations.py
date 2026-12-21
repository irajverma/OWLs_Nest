"""proposal_b_source_snapshots_and_observations

Revision ID: 0003
Revises: 0002
Create Date: 2026-12-22 02:15:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import context, op
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = "0003"
down_revision: str | Sequence[str] | None = "0002"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def _run_upgrade_prechecks() -> None:
    """Verify legacy product_source_records rows satisfy clean 0003 precheck invariants."""
    conn = op.get_bind()

    dangling_claim = conn.execute(
        sa.text(
            "SELECT COUNT(*) FROM product_source_records "
            "WHERE last_refresh_status <> 'in_progress' AND refresh_claim_id IS NOT NULL"
        )
    ).scalar_one()
    if dangling_claim:
        raise RuntimeError(
            f"Precheck failed: {dangling_claim} non-in_progress row(s) hold dangling refresh_claim_id."
        )

    incomplete_lease = conn.execute(
        sa.text(
            "SELECT COUNT(*) FROM product_source_records "
            "WHERE last_refresh_status = 'in_progress' "
            "AND (refresh_claim_id IS NULL OR last_refresh_attempt_at IS NULL)"
        )
    ).scalar_one()
    if incomplete_lease:
        raise RuntimeError(
            f"Precheck failed: {incomplete_lease} in_progress row(s) lack claim ID or attempt timestamp."
        )

    unexpected_api = conn.execute(
        sa.text(
            "SELECT COUNT(*) FROM product_source_records "
            "WHERE source_api_version IS DISTINCT FROM 'v3'"
        )
    ).scalar_one()
    if unexpected_api:
        raise RuntimeError(
            f"Precheck failed: {unexpected_api} row(s) have source_api_version distinct from 'v3'."
        )

    bad_status = conn.execute(
        sa.text(
            "SELECT COUNT(*) FROM product_source_records "
            "WHERE source_status NOT IN ('active', 'invalidated_not_found', 'invalidated_non_food') "
            "OR last_refresh_status NOT IN ("
            "'in_progress', 'success', 'failed_timeout', 'failed_rate_limit', "
            "'failed_upstream', 'failed_malformed', 'not_found', 'non_food')"
        )
    ).scalar_one()
    if bad_status:
        raise RuntimeError(
            f"Precheck failed: {bad_status} row(s) have unrecognized source/refresh statuses."
        )


def upgrade() -> None:
    """Add Proposal B snapshot/fencing columns and product_nutrition_observations table."""
    if not context.is_offline_mode():
        _run_upgrade_prechecks()

    op.add_column(
        "product_source_records",
        sa.Column("refresh_lease_expires_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.add_column(
        "product_source_records",
        sa.Column("cooldown_until", sa.DateTime(timezone=True), nullable=True),
    )
    op.add_column(
        "product_source_records",
        sa.Column(
            "write_version",
            sa.BigInteger(),
            server_default=sa.text("1"),
            nullable=False,
        ),
    )
    op.add_column(
        "product_source_records",
        sa.Column(
            "source_revision",
            sa.BigInteger(),
            server_default=sa.text("1"),
            nullable=False,
        ),
    )
    op.add_column(
        "product_source_records",
        sa.Column("source_snapshot_hash", sa.String(length=64), nullable=True),
    )
    op.add_column(
        "product_source_records",
        sa.Column("source_envelope_hash", sa.String(length=64), nullable=True),
    )
    op.add_column(
        "product_source_records",
        sa.Column(
            "normalization_contract_version",
            sa.String(length=32),
            server_default=sa.text("'norm-m1-v1'"),
            nullable=False,
        ),
    )
    op.add_column(
        "product_source_records",
        sa.Column(
            "normalization_generation",
            sa.Integer(),
            server_default=sa.text("1"),
            nullable=False,
        ),
    )
    op.add_column(
        "product_source_records",
        sa.Column("observation_hash_version", sa.String(length=16), nullable=True),
    )
    op.add_column(
        "product_source_records",
        sa.Column("observation_set_hash", sa.String(length=64), nullable=True),
    )

    # Backfill active lease expiry & legacy non-local cooldowns deterministically
    op.execute(
        sa.text(
            "UPDATE product_source_records "
            "SET refresh_lease_expires_at = CASE "
            "  WHEN last_refresh_status = 'in_progress' "
            "    THEN last_refresh_attempt_at + interval '45 seconds' "
            "  ELSE NULL "
            "END, "
            "cooldown_until = CASE "
            "  WHEN last_refresh_status IN ("
            "    'failed_timeout', 'failed_rate_limit', 'failed_upstream', "
            "    'failed_malformed', 'not_found', 'non_food'"
            "  ) AND last_refresh_attempt_at IS NOT NULL "
            "    AND last_refresh_attempt_at + interval '15 minutes' > clock_timestamp() "
            "    THEN last_refresh_attempt_at + interval '15 minutes' "
            "  ELSE NULL "
            "END"
        )
    )

    op.drop_constraint(
        "ck_source_record_in_progress_lease",
        "product_source_records",
        type_="check",
    )
    op.create_check_constraint(
        "ck_source_record_claim_state_consistency",
        "product_source_records",
        "(last_refresh_status = 'in_progress' AND refresh_claim_id IS NOT NULL "
        "AND last_refresh_attempt_at IS NOT NULL AND refresh_lease_expires_at IS NOT NULL) "
        "OR "
        "(last_refresh_status <> 'in_progress' AND refresh_claim_id IS NULL "
        "AND refresh_lease_expires_at IS NULL)",
    )
    op.create_check_constraint(
        "ck_source_record_api_version",
        "product_source_records",
        "source_api_version IN ('v3', 'v3.6')",
    )
    op.create_check_constraint(
        "ck_source_record_source_revision_positive",
        "product_source_records",
        "source_revision >= 1",
    )
    op.create_check_constraint(
        "ck_source_record_normalization_generation_positive",
        "product_source_records",
        "normalization_generation >= 1",
    )
    op.create_check_constraint(
        "ck_source_record_write_version_positive",
        "product_source_records",
        "write_version >= 1",
    )
    op.create_check_constraint(
        "ck_source_record_obs_hash_pair",
        "product_source_records",
        "(observation_hash_version IS NULL AND observation_set_hash IS NULL) "
        "OR (observation_hash_version IS NOT NULL AND observation_set_hash IS NOT NULL)",
    )
    op.create_check_constraint(
        "ck_source_record_hash_formats",
        "product_source_records",
        "(source_snapshot_hash IS NULL OR source_snapshot_hash ~ '^[0-9a-f]{64}$') "
        "AND (source_envelope_hash IS NULL OR source_envelope_hash ~ '^[0-9a-f]{64}$') "
        "AND (observation_set_hash IS NULL OR observation_set_hash ~ '^[0-9a-f]{64}$')",
    )

    op.create_table(
        "product_nutrition_observations",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            server_default=sa.text("gen_random_uuid()"),
            nullable=False,
        ),
        sa.Column("source_record_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("set_kind", sa.String(length=16), nullable=False),
        sa.Column("set_ordinal", sa.Integer(), nullable=False),
        sa.Column("observation_ordinal", sa.Integer(), nullable=False),
        sa.Column("preparation", sa.String(length=16), nullable=False),
        sa.Column("source_class", sa.String(length=16), nullable=False),
        sa.Column("basis", sa.String(length=16), nullable=False),
        sa.Column("raw_nutrient_key", sa.Text(), nullable=False),
        sa.Column("raw_basis", sa.Text(), nullable=True),
        sa.Column(
            "raw_basis_truncated",
            sa.Boolean(),
            server_default=sa.text("false"),
            nullable=False,
        ),
        sa.Column("raw_basis_value_type", sa.String(length=16), nullable=False),
        sa.Column("raw_value_text", sa.Text(), nullable=True),
        sa.Column("raw_value_numeric", sa.Numeric(), nullable=True),
        sa.Column("raw_unit", sa.Text(), nullable=True),
        sa.Column("raw_modifier", sa.Text(), nullable=True),
        sa.Column("modifier", sa.String(length=4), nullable=True),
        sa.Column("value_computed_numeric", sa.Numeric(), nullable=True),
        sa.Column("canonical_nutrient_key", sa.String(length=64), nullable=True),
        sa.Column("canonical_value_numeric", sa.Numeric(), nullable=True),
        sa.Column("canonical_unit", sa.String(length=16), nullable=True),
        sa.Column("eligibility_status", sa.String(length=32), nullable=False),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint("set_kind IN ('aggregated_set', 'input_set')", name="ck_obs_set_kind"),
        sa.CheckConstraint("set_ordinal >= 0", name="ck_obs_set_ordinal"),
        sa.CheckConstraint("observation_ordinal >= 0", name="ck_obs_observation_ordinal"),
        sa.CheckConstraint(
            "set_kind <> 'aggregated_set' OR set_ordinal = 0",
            name="ck_obs_aggregated_ordinal",
        ),
        sa.CheckConstraint(
            "preparation IN ('as_sold', 'prepared', 'unknown', 'unsupported')",
            name="ck_obs_preparation",
        ),
        sa.CheckConstraint(
            "source_class IN ("
            "'packaging', 'manufacturer', 'estimate', 'rules', "
            "'ml', 'absent', 'malformed', 'unknown'"
            ")",
            name="ck_obs_source_class",
        ),
        sa.CheckConstraint(
            "basis IN ('100g', '100ml', 'serving', 'unsupported')",
            name="ck_obs_basis",
        ),
        sa.CheckConstraint(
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
        sa.CheckConstraint(
            "modifier IS NULL OR modifier IN ('~', '<', '>')",
            name="ck_obs_modifier",
        ),
        sa.CheckConstraint(
            "eligibility_status IN ("
            "'invalid', 'unsupported_context', 'unmapped_or_skipped', 'excluded_policy', "
            "'eligible_candidate', 'selected_known', 'superseded_duplicate', 'selected_conflicting'"
            ")",
            name="ck_obs_eligibility_status",
        ),
        sa.CheckConstraint(
            "raw_value_numeric IS NULL OR "
            "(raw_value_numeric >= 0 AND raw_value_numeric < 100000000)",
            name="ck_obs_raw_value_magnitude",
        ),
        sa.CheckConstraint(
            "canonical_value_numeric IS NULL OR "
            "(canonical_value_numeric >= 0 AND canonical_value_numeric < 100000000)",
            name="ck_obs_canonical_value_magnitude",
        ),
        sa.CheckConstraint(
            "value_computed_numeric IS NULL OR "
            "(value_computed_numeric >= 0 AND value_computed_numeric < 100000000)",
            name="ck_obs_value_computed_magnitude",
        ),
        sa.CheckConstraint(
            "(canonical_value_numeric IS NULL AND canonical_unit IS NULL) "
            "OR ("
            "canonical_value_numeric IS NOT NULL AND canonical_unit IS NOT NULL "
            "AND canonical_unit IN ('g', 'kcal', 'kJ') AND canonical_nutrient_key IS NOT NULL"
            ")",
            name="ck_obs_canonical_tuple_consistency",
        ),
        sa.CheckConstraint(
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
        sa.CheckConstraint(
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
        sa.CheckConstraint(
            "source_class NOT IN ('estimate', 'rules', 'ml') "
            "OR eligibility_status IN ("
            "'invalid', 'unsupported_context', 'unmapped_or_skipped', 'excluded_policy'"
            ")",
            name="ck_obs_excluded_policy_sources_consistency",
        ),
        sa.CheckConstraint(
            "source_class NOT IN ('absent', 'malformed', 'unknown') "
            "OR eligibility_status IN ("
            "'invalid', 'unsupported_context', 'unmapped_or_skipped', 'excluded_policy'"
            ")",
            name="ck_obs_non_scoreable_source_consistency",
        ),
        sa.CheckConstraint(
            "modifier IS NULL OR ("
            "modifier IN ('~', '<', '>') AND eligibility_status IN ("
            "'invalid', 'unsupported_context', 'unmapped_or_skipped', 'excluded_policy'"
            "))",
            name="ck_obs_modifier_exclusion_consistency",
        ),
        sa.CheckConstraint(
            "eligibility_status <> 'invalid' "
            "OR (canonical_value_numeric IS NULL AND canonical_unit IS NULL)",
            name="ck_obs_invalid_null_canonical",
        ),
        sa.CheckConstraint(
            "eligibility_status NOT IN ('unsupported_context', 'unmapped_or_skipped') "
            "OR (canonical_value_numeric IS NULL AND canonical_unit IS NULL)",
            name="ck_obs_non_projected_null_canonical",
        ),
        sa.CheckConstraint(
            "basis <> 'unsupported' "
            "OR eligibility_status IN ('invalid', 'unsupported_context', 'unmapped_or_skipped')",
            name="ck_obs_unsupported_basis_consistency",
        ),
        sa.ForeignKeyConstraint(
            ["source_record_id"],
            ["product_source_records.id"],
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "source_record_id",
            "set_kind",
            "set_ordinal",
            "observation_ordinal",
            name="uq_obs_source_set_obs_ordinal",
        ),
    )
    op.create_index(
        "ix_obs_source_record_id",
        "product_nutrition_observations",
        ["source_record_id"],
        unique=False,
    )


def downgrade() -> None:
    """Fail-closed non-destructive downgrade to 0002 (refuses if v3.6/observation rows exist)."""
    if not context.is_offline_mode():
        conn = op.get_bind()
        has_v36 = conn.execute(
            sa.text(
                "SELECT EXISTS ("
                "SELECT 1 FROM product_source_records "
                "WHERE source_api_version = 'v3.6' OR normalization_generation > 1)"
            )
        ).scalar_one()
        has_obs = conn.execute(
            sa.text("SELECT EXISTS (SELECT 1 FROM product_nutrition_observations)")
        ).scalar_one()
        if has_v36 or has_obs:
            raise RuntimeError(
                "Refusing destructive downgrade from 0003 to 0002 while v3.6 source records "
                "or nutrition observations exist; restore pre-0003 backup or purge explicitly first."
            )
        conn.execute(
            sa.text(
                "UPDATE product_source_records "
                "SET last_refresh_attempt_at = NULL "
                "WHERE last_refresh_status = 'failed_rate_limit' AND cooldown_until IS NULL"
            )
        )

    op.drop_index("ix_obs_source_record_id", table_name="product_nutrition_observations")
    op.drop_table("product_nutrition_observations")

    for name in (
        "ck_source_record_hash_formats",
        "ck_source_record_obs_hash_pair",
        "ck_source_record_write_version_positive",
        "ck_source_record_normalization_generation_positive",
        "ck_source_record_source_revision_positive",
        "ck_source_record_api_version",
        "ck_source_record_claim_state_consistency",
    ):
        op.drop_constraint(name, "product_source_records", type_="check")

    op.create_check_constraint(
        "ck_source_record_in_progress_lease",
        "product_source_records",
        "last_refresh_status <> 'in_progress' OR "
        "(refresh_claim_id IS NOT NULL AND last_refresh_attempt_at IS NOT NULL)",
    )

    for col in (
        "observation_set_hash",
        "observation_hash_version",
        "normalization_generation",
        "normalization_contract_version",
        "source_envelope_hash",
        "source_snapshot_hash",
        "source_revision",
        "write_version",
        "cooldown_until",
        "refresh_lease_expires_at",
    ):
        op.drop_column("product_source_records", col)
