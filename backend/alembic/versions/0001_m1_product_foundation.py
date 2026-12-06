"""m1_product_foundation

Revision ID: 0001
Revises:
Create Date: 2026-12-06 10:21:35.106024

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = "0001"
down_revision: str | Sequence[str] | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Create the six approved Milestone 1 product foundation tables."""
    op.create_table(
        "products",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            server_default=sa.text("gen_random_uuid()"),
            nullable=False,
        ),
        sa.Column("gtin14", sa.CHAR(length=14), nullable=False),
        sa.Column("barcode", sa.String(length=14), nullable=False),
        sa.Column("barcode_format", sa.String(length=16), nullable=True),
        sa.Column(
            "product_type",
            sa.String(length=32),
            server_default=sa.text("'food'"),
            nullable=False,
        ),
        sa.Column("name", sa.Text(), nullable=True),
        sa.Column("brand", sa.Text(), nullable=True),
        sa.Column("generic_name", sa.Text(), nullable=True),
        sa.Column("quantity_text", sa.Text(), nullable=True),
        sa.Column("serving_size_text", sa.Text(), nullable=True),
        sa.Column("serving_quantity", sa.Numeric(precision=10, scale=3), nullable=True),
        sa.Column("serving_quantity_unit", sa.String(length=16), nullable=True),
        sa.Column("image_url", sa.Text(), nullable=True),
        sa.Column("image_thumb_url", sa.Text(), nullable=True),
        sa.Column("primary_lang", sa.String(length=10), nullable=True),
        sa.Column(
            "countries_tags",
            postgresql.ARRAY(sa.Text()),
            server_default=sa.text("'{}'::text[]"),
            nullable=False,
        ),
        sa.Column(
            "languages_tags",
            postgresql.ARRAY(sa.Text()),
            server_default=sa.text("'{}'::text[]"),
            nullable=False,
        ),
        sa.Column(
            "source_completeness_score",
            sa.Numeric(precision=5, scale=4),
            nullable=True,
        ),
        sa.Column("source_completeness_origin", sa.String(length=50), nullable=True),
        sa.Column(
            "data_quality_errors",
            postgresql.ARRAY(sa.Text()),
            server_default=sa.text("'{}'::text[]"),
            nullable=False,
        ),
        sa.Column(
            "data_quality_warnings",
            postgresql.ARRAY(sa.Text()),
            server_default=sa.text("'{}'::text[]"),
            nullable=False,
        ),
        sa.Column(
            "field_states",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'{}'::jsonb"),
            nullable=False,
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "barcode_format IS NULL OR barcode_format IN ('EAN_8', 'UPC_A', 'EAN_13', 'GTIN_14')",
            name="ck_products_barcode_format",
        ),
        sa.CheckConstraint("product_type = 'food'", name="ck_products_product_type"),
        sa.CheckConstraint(
            "source_completeness_score IS NULL OR "
            "(source_completeness_score >= 0 AND source_completeness_score <= 1)",
            name="ck_products_source_completeness_score",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("gtin14", name="uq_products_gtin14"),
    )
    op.create_index("ix_products_barcode", "products", ["barcode"], unique=False)

    op.create_table(
        "product_nutrition",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            server_default=sa.text("gen_random_uuid()"),
            nullable=False,
        ),
        sa.Column("product_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("nutrient_key", sa.String(length=64), nullable=False),
        sa.Column("basis", sa.String(length=16), nullable=False),
        sa.Column("value_numeric", sa.Numeric(precision=12, scale=4), nullable=True),
        sa.Column("unit", sa.String(length=16), nullable=True),
        sa.Column("data_state", sa.String(length=20), nullable=False),
        sa.Column("value_origin", sa.String(length=16), nullable=False),
        sa.Column(
            "source_name",
            sa.String(length=50),
            server_default=sa.text("'open_food_facts'"),
            nullable=False,
        ),
        sa.Column("raw_value_text", sa.Text(), nullable=True),
        sa.Column("raw_unit", sa.Text(), nullable=True),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "basis IN ('100g', '100ml', 'serving')", name="ck_product_nutrition_basis"
        ),
        sa.CheckConstraint(
            "value_origin IN ('declared', 'inferred', 'derived', 'none')",
            name="ck_product_nutrition_value_origin",
        ),
        sa.CheckConstraint(
            "data_state IN "
            "('known', 'unknown', 'not_declared', 'not_applicable', 'invalid', 'conflicting')",
            name="ck_product_nutrition_data_state",
        ),
        sa.CheckConstraint(
            "value_origin <> 'none' OR value_numeric IS NULL",
            name="ck_product_nutrition_none_origin_null_value",
        ),
        sa.CheckConstraint(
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
        sa.CheckConstraint(
            "data_state NOT IN ('known', 'conflicting') OR value_numeric >= 0",
            name="ck_product_nutrition_nonnegative_value",
        ),
        sa.ForeignKeyConstraint(["product_id"], ["products.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "product_id",
            "nutrient_key",
            "basis",
            name="uq_product_nutrition_key_basis",
        ),
    )
    op.create_index(
        "ix_product_nutrition_product_id",
        "product_nutrition",
        ["product_id"],
        unique=False,
    )

    op.create_table(
        "product_ingredients",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            server_default=sa.text("gen_random_uuid()"),
            nullable=False,
        ),
        sa.Column("product_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("language", sa.String(length=10), nullable=False),
        sa.Column("raw_text", sa.Text(), nullable=True),
        sa.Column("parsed_items", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("parse_status", sa.String(length=20), nullable=False),
        sa.Column(
            "source_name",
            sa.String(length=50),
            server_default=sa.text("'open_food_facts'"),
            nullable=False,
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "parse_status IN ('parsed', 'raw_only', 'unknown', 'not_declared', 'unparseable')",
            name="ck_product_ingredients_parse_status",
        ),
        sa.ForeignKeyConstraint(["product_id"], ["products.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("product_id", "language", name="uq_product_ingredients_lang"),
    )
    op.create_index(
        "ix_product_ingredients_product_id",
        "product_ingredients",
        ["product_id"],
        unique=False,
    )

    op.create_table(
        "product_allergens",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            server_default=sa.text("gen_random_uuid()"),
            nullable=False,
        ),
        sa.Column("product_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("allergen_tag", sa.String(length=100), nullable=False),
        sa.Column("allergen_name", sa.String(length=100), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("source", sa.String(length=20), nullable=False),
        sa.Column("raw_tag", sa.Text(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "status IN ('contains', 'may_contain', 'free_from', 'unknown')",
            name="ck_product_allergens_status",
        ),
        sa.CheckConstraint(
            "source IN ('declared', 'inferred', 'off_tag')",
            name="ck_product_allergens_source",
        ),
        sa.CheckConstraint(
            "status <> 'free_from' OR source = 'declared'",
            name="ck_product_allergens_free_from_declared",
        ),
        sa.ForeignKeyConstraint(["product_id"], ["products.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "product_id",
            "allergen_tag",
            "status",
            name="uq_product_allergens_tag_status",
        ),
    )
    op.create_index(
        "ix_product_allergens_product_id",
        "product_allergens",
        ["product_id"],
        unique=False,
    )

    op.create_table(
        "product_source_records",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            server_default=sa.text("gen_random_uuid()"),
            nullable=False,
        ),
        sa.Column("product_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column(
            "source_name",
            sa.String(length=50),
            server_default=sa.text("'open_food_facts'"),
            nullable=False,
        ),
        sa.Column("source_product_id", sa.String(length=64), nullable=False),
        sa.Column("source_api_version", sa.String(length=16), nullable=False),
        sa.Column("source_schema_version", sa.Integer(), nullable=True),
        sa.Column("source_language", sa.String(length=10), nullable=True),
        sa.Column("source_last_modified_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "source_status",
            sa.String(length=32),
            server_default=sa.text("'active'"),
            nullable=False,
        ),
        sa.Column(
            "source_warnings",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'[]'::jsonb"),
            nullable=False,
        ),
        sa.Column("retrieved_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("normalized_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("last_refresh_attempt_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_refresh_status", sa.String(length=24), nullable=False),
        sa.Column("refresh_claim_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("raw_payload", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "source_status IN ('active', 'invalidated_not_found', 'invalidated_non_food')",
            name="ck_source_record_source_status",
        ),
        sa.CheckConstraint(
            "last_refresh_status IN ("
            "'in_progress', 'success', 'failed_timeout', 'failed_rate_limit', "
            "'failed_upstream', 'failed_malformed', 'not_found', 'non_food'"
            ")",
            name="ck_source_record_last_refresh_status",
        ),
        sa.CheckConstraint(
            "last_refresh_status <> 'in_progress' OR "
            "(refresh_claim_id IS NOT NULL AND last_refresh_attempt_at IS NOT NULL)",
            name="ck_source_record_in_progress_lease",
        ),
        sa.ForeignKeyConstraint(["product_id"], ["products.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("product_id", "source_name", name="uq_source_record_product_source"),
    )
    op.create_index(
        "ix_source_record_expires_at",
        "product_source_records",
        ["expires_at"],
        unique=False,
    )

    op.create_table(
        "data_provenance_log",
        sa.Column("id", sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column("product_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("barcode", sa.String(length=64), nullable=False),
        sa.Column("gtin14", sa.CHAR(length=14), nullable=True),
        sa.Column(
            "source_name",
            sa.String(length=50),
            server_default=sa.text("'open_food_facts'"),
            nullable=False,
        ),
        sa.Column("outcome", sa.String(length=32), nullable=False),
        sa.Column("http_status", sa.Integer(), nullable=True),
        sa.Column("response_ms", sa.Integer(), nullable=True),
        sa.Column("error_detail", sa.Text(), nullable=True),
        sa.Column(
            "fetched_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "outcome IN ("
            "'found', 'found_with_warnings', 'not_found', 'non_food', "
            "'timeout', 'rate_limited', 'upstream_error', 'malformed'"
            ")",
            name="ck_provenance_log_outcome",
        ),
        sa.ForeignKeyConstraint(["product_id"], ["products.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_provenance_barcode", "data_provenance_log", ["barcode"], unique=False)
    op.create_index("ix_provenance_fetched_at", "data_provenance_log", ["fetched_at"], unique=False)
    op.create_index("ix_provenance_gtin14", "data_provenance_log", ["gtin14"], unique=False)
    op.create_index("ix_provenance_product_id", "data_provenance_log", ["product_id"], unique=False)


def downgrade() -> None:
    """Drop the six Milestone 1 product foundation tables in reverse dependency order."""
    op.drop_index("ix_provenance_product_id", table_name="data_provenance_log")
    op.drop_index("ix_provenance_gtin14", table_name="data_provenance_log")
    op.drop_index("ix_provenance_fetched_at", table_name="data_provenance_log")
    op.drop_index("ix_provenance_barcode", table_name="data_provenance_log")
    op.drop_table("data_provenance_log")

    op.drop_index("ix_source_record_expires_at", table_name="product_source_records")
    op.drop_table("product_source_records")

    op.drop_index("ix_product_allergens_product_id", table_name="product_allergens")
    op.drop_table("product_allergens")

    op.drop_index("ix_product_ingredients_product_id", table_name="product_ingredients")
    op.drop_table("product_ingredients")

    op.drop_index("ix_product_nutrition_product_id", table_name="product_nutrition")
    op.drop_table("product_nutrition")

    op.drop_index("ix_products_barcode", table_name="products")
    op.drop_table("products")
