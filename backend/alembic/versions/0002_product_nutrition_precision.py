"""product_nutrition_precision

Revision ID: 0002
Revises: 0001
Create Date: 2026-12-15 23:10:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0002"
down_revision: str | Sequence[str] | None = "0001"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Widen value_numeric to unconstrained NUMERIC with explicit magnitude CHECK constraint."""
    op.alter_column(
        "product_nutrition",
        "value_numeric",
        existing_type=sa.Numeric(precision=12, scale=4),
        type_=sa.Numeric(),
        existing_nullable=True,
    )
    op.create_check_constraint(
        "ck_product_nutrition_value_magnitude",
        "product_nutrition",
        "value_numeric IS NULL OR (value_numeric >= 0 AND value_numeric < 100000000)",
    )


def downgrade() -> None:
    """Revert value_numeric to NUMERIC(12, 4).

    Note: Downgrading converts unconstrained NUMERIC values back to NUMERIC(12, 4),
    which rounds fractional digits beyond 4 decimal places in PostgreSQL.
    """
    op.drop_constraint(
        "ck_product_nutrition_value_magnitude",
        "product_nutrition",
        type_="check",
    )
    op.alter_column(
        "product_nutrition",
        "value_numeric",
        existing_type=sa.Numeric(),
        type_=sa.Numeric(precision=12, scale=4),
        existing_nullable=True,
    )
