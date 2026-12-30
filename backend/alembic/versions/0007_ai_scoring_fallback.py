"""AI-assisted scoring fallback audit table and scoring_results pathway tracking

Revision ID: 0007
Revises: 0006
Create Date: 2026-12-30 03:00:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import context, op
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = "0007"
down_revision: str | Sequence[str] | None = "0006"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Create immutable ai_scoring_evaluations table and additive scoring_results columns."""
    op.create_table(
        "ai_budget_counters",
        sa.Column("provider", sa.String(length=32), nullable=False),
        sa.Column("window_kind", sa.String(length=16), nullable=False),
        sa.Column("window_key", sa.String(length=32), nullable=False),
        sa.Column(
            "call_count",
            sa.Integer(),
            server_default=sa.text("0"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.CheckConstraint(
            "window_kind IN ('minute', 'day')",
            name="ck_ai_budget_window_kind",
        ),
        sa.CheckConstraint(
            "call_count >= 0",
            name="ck_ai_budget_call_count_nonneg",
        ),
        sa.PrimaryKeyConstraint("provider", "window_kind", "window_key"),
    )

    op.create_table(
        "ai_scoring_evaluations",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            server_default=sa.text("gen_random_uuid()"),
            nullable=False,
        ),
        sa.Column("product_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("source_record_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("deterministic_scoring_result_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("ai_methodology_version", sa.String(length=32), nullable=False),
        sa.Column("prompt_version", sa.String(length=32), nullable=False),
        sa.Column("provider", sa.String(length=32), nullable=False),
        sa.Column("model_id", sa.String(length=64), nullable=False),
        sa.Column("input_payload_hash", sa.CHAR(length=64), nullable=False),
        sa.Column("deterministic_withholding_reason", sa.String(length=64), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("recovered_category_id", sa.String(length=64), nullable=True),
        sa.Column("rejection_reason", sa.String(length=128), nullable=True),
        sa.Column(
            "sanitized_input_snapshot",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
        ),
        sa.Column(
            "raw_structured_output",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=True,
        ),
        sa.Column(
            "evidence_citations",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'[]'::jsonb"),
            nullable=False,
        ),
        sa.Column(
            "guardrail_checks",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'{}'::jsonb"),
            nullable=False,
        ),
        sa.Column("latency_ms", sa.Integer(), nullable=True),
        sa.Column("input_tokens", sa.Integer(), nullable=True),
        sa.Column("output_tokens", sa.Integer(), nullable=True),
        sa.Column("estimated_cost_usd", sa.Numeric(precision=10, scale=6), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.CheckConstraint(
            "input_payload_hash ~ '^[0-9a-f]{64}$'",
            name="ck_ai_eval_input_payload_hash_hex64",
        ),
        sa.CheckConstraint(
            "status IN ("
            "'recovered_scored', "
            "'recovered_withheld', "
            "'abstained_insufficient', "
            "'rejected_guardrail', "
            "'failed_timeout', "
            "'failed_rate_limit', "
            "'failed_error', "
            "'disabled'"
            ")",
            name="ck_ai_eval_status",
        ),
        sa.CheckConstraint(
            "latency_ms IS NULL OR latency_ms >= 0",
            name="ck_ai_eval_latency_ms_nonneg",
        ),
        sa.CheckConstraint(
            "input_tokens IS NULL OR input_tokens >= 0",
            name="ck_ai_eval_input_tokens_nonneg",
        ),
        sa.CheckConstraint(
            "output_tokens IS NULL OR output_tokens >= 0",
            name="ck_ai_eval_output_tokens_nonneg",
        ),
        sa.CheckConstraint(
            "estimated_cost_usd IS NULL OR estimated_cost_usd >= 0",
            name="ck_ai_eval_estimated_cost_nonneg",
        ),
        sa.CheckConstraint(
            "(status IN ('recovered_scored', 'recovered_withheld') "
            "AND recovered_category_id IS NOT NULL) "
            "OR "
            "(status NOT IN ('recovered_scored', 'recovered_withheld'))",
            name="ck_ai_eval_recovered_category_consistency",
        ),
        sa.ForeignKeyConstraint(["product_id"], ["products.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(
            ["source_record_id"], ["product_source_records.id"], ondelete="SET NULL"
        ),
        sa.ForeignKeyConstraint(
            ["deterministic_scoring_result_id"],
            ["scoring_results.id"],
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_ai_scoring_evaluations_product_id",
        "ai_scoring_evaluations",
        ["product_id"],
    )
    op.create_index(
        "ix_ai_scoring_evaluations_source_record_id",
        "ai_scoring_evaluations",
        ["source_record_id"],
    )
    op.create_index(
        "ix_ai_scoring_evaluations_cache_lookup",
        "ai_scoring_evaluations",
        [
            "source_record_id",
            "input_payload_hash",
            "ai_methodology_version",
            "provider",
            "model_id",
        ],
    )

    op.add_column(
        "scoring_results",
        sa.Column(
            "evaluation_pathway",
            sa.String(length=16),
            server_default=sa.text("'deterministic'"),
            nullable=False,
        ),
    )
    op.add_column(
        "scoring_results",
        sa.Column("ai_evaluation_id", postgresql.UUID(as_uuid=True), nullable=True),
    )
    op.add_column(
        "scoring_results",
        sa.Column("ai_methodology_version", sa.String(length=32), nullable=True),
    )
    op.create_foreign_key(
        "fk_scoring_results_ai_evaluation_id",
        "scoring_results",
        "ai_scoring_evaluations",
        ["ai_evaluation_id"],
        ["id"],
        ondelete="RESTRICT",
    )
    op.create_index(
        "ix_scoring_results_ai_evaluation_id",
        "scoring_results",
        ["ai_evaluation_id"],
    )
    op.create_check_constraint(
        "ck_scoring_results_evaluation_pathway",
        "scoring_results",
        "evaluation_pathway IN ('deterministic', 'ai_assisted')",
    )
    op.create_check_constraint(
        "ck_scoring_results_ai_pathway_consistency",
        "scoring_results",
        "(evaluation_pathway = 'deterministic' AND ai_evaluation_id IS NULL "
        "AND ai_methodology_version IS NULL) "
        "OR "
        "(evaluation_pathway = 'ai_assisted' AND ai_evaluation_id IS NOT NULL "
        "AND ai_methodology_version IS NOT NULL)",
    )

    op.execute(
        """
        CREATE OR REPLACE FUNCTION enforce_ai_audit_immutability()
        RETURNS trigger
        LANGUAGE plpgsql
        AS $$
        BEGIN
            IF TG_OP = 'UPDATE' THEN
                RAISE EXCEPTION 'Immutable AI audit table % forbids UPDATE operations.', TG_TABLE_NAME;
            END IF;
            IF TG_OP = 'DELETE' THEN
                IF current_setting('owls.allow_ai_audit_purge', true) = 'on' THEN
                    RETURN OLD;
                END IF;
                RAISE EXCEPTION
                    'Immutable AI audit table % forbids DELETE without transaction-scoped owls.allow_ai_audit_purge=on.',
                    TG_TABLE_NAME;
            END IF;
            RETURN NULL;
        END;
        $$
        """
    )
    op.execute(
        """
        CREATE OR REPLACE FUNCTION purge_ai_audit_children_on_product_delete()
        RETURNS trigger
        LANGUAGE plpgsql
        AS $$
        BEGIN
            IF EXISTS (
                SELECT 1 FROM ai_scoring_evaluations WHERE product_id = OLD.id
            ) OR EXISTS (
                SELECT 1 FROM scoring_results
                WHERE product_id = OLD.id AND evaluation_pathway = 'ai_assisted'
            ) THEN
                IF current_setting('owls.allow_ai_audit_purge', true) <> 'on' THEN
                    RAISE EXCEPTION
                        'Cannot delete product % with immutable AI audit records without owls.allow_ai_audit_purge=on.',
                        OLD.id;
                END IF;
                -- Delete ai_assisted scoring_results before ai_scoring_evaluations so ON DELETE RESTRICT is ordered safely.
                DELETE FROM scoring_results
                WHERE product_id = OLD.id AND evaluation_pathway = 'ai_assisted';
                DELETE FROM ai_scoring_evaluations
                WHERE product_id = OLD.id;
            END IF;
            RETURN OLD;
        END;
        $$
        """
    )
    op.execute(
        """
        CREATE TRIGGER tr_ai_scoring_evaluations_immutable
        BEFORE UPDATE OR DELETE ON ai_scoring_evaluations
        FOR EACH ROW
        EXECUTE FUNCTION enforce_ai_audit_immutability()
        """
    )
    op.execute(
        """
        CREATE TRIGGER tr_scoring_results_ai_no_update
        BEFORE UPDATE ON scoring_results
        FOR EACH ROW
        WHEN (OLD.evaluation_pathway = 'ai_assisted' OR NEW.evaluation_pathway = 'ai_assisted')
        EXECUTE FUNCTION enforce_ai_audit_immutability()
        """
    )
    op.execute(
        """
        CREATE TRIGGER tr_scoring_results_ai_no_delete
        BEFORE DELETE ON scoring_results
        FOR EACH ROW
        WHEN (OLD.evaluation_pathway = 'ai_assisted')
        EXECUTE FUNCTION enforce_ai_audit_immutability()
        """
    )
    op.execute(
        """
        CREATE TRIGGER tr_products_ai_audit_cascade_order
        BEFORE DELETE ON products
        FOR EACH ROW
        EXECUTE FUNCTION purge_ai_audit_children_on_product_delete()
        """
    )


def downgrade() -> None:
    """Fail-closed downgrade when AI-assisted evaluations exist; drop 0007 artifacts otherwise."""
    if not context.is_offline_mode():
        bind = op.get_bind()
        ai_rows = bind.execute(sa.text("SELECT COUNT(*) FROM ai_scoring_evaluations")).scalar()
        ai_scores = bind.execute(
            sa.text(
                "SELECT COUNT(*) FROM scoring_results WHERE "
                "evaluation_pathway = 'ai_assisted' OR ai_evaluation_id IS NOT NULL"
            )
        ).scalar()
        if (ai_rows and ai_rows > 0) or (ai_scores and ai_scores > 0):
            raise RuntimeError(
                "Refusing lossy downgrade from 0007 to 0006 while "
                f"{ai_rows} ai_scoring_evaluations and {ai_scores} ai_assisted scoring_results exist."
            )

    op.execute("DROP TRIGGER IF EXISTS tr_products_ai_audit_cascade_order ON products")
    op.execute("DROP TRIGGER IF EXISTS tr_scoring_results_ai_no_delete ON scoring_results")
    op.execute("DROP TRIGGER IF EXISTS tr_scoring_results_ai_no_update ON scoring_results")
    op.execute(
        "DROP TRIGGER IF EXISTS tr_ai_scoring_evaluations_immutable ON ai_scoring_evaluations"
    )
    op.execute("DROP FUNCTION IF EXISTS purge_ai_audit_children_on_product_delete()")
    op.execute("DROP FUNCTION IF EXISTS enforce_ai_audit_immutability()")

    op.drop_constraint(
        "ck_scoring_results_ai_pathway_consistency", "scoring_results", type_="check"
    )
    op.drop_constraint("ck_scoring_results_evaluation_pathway", "scoring_results", type_="check")
    op.drop_index("ix_scoring_results_ai_evaluation_id", table_name="scoring_results")
    op.drop_constraint("fk_scoring_results_ai_evaluation_id", "scoring_results", type_="foreignkey")
    op.drop_column("scoring_results", "ai_methodology_version")
    op.drop_column("scoring_results", "ai_evaluation_id")
    op.drop_column("scoring_results", "evaluation_pathway")

    op.drop_index("ix_ai_scoring_evaluations_cache_lookup", table_name="ai_scoring_evaluations")
    op.drop_index("ix_ai_scoring_evaluations_source_record_id", table_name="ai_scoring_evaluations")
    op.drop_index("ix_ai_scoring_evaluations_product_id", table_name="ai_scoring_evaluations")
    op.drop_table("ai_scoring_evaluations")
    op.drop_table("ai_budget_counters")
