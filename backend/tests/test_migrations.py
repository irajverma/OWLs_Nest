"""Tests for Alembic migration 0001_m1_product_foundation."""

from __future__ import annotations

import asyncio
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from alembic.script import ScriptDirectory
from sqlalchemy import pool, text
from sqlalchemy.exc import OperationalError
from sqlalchemy.ext.asyncio import create_async_engine

import app.models  # noqa: F401
from app.config import settings
from app.db.base import Base

BACKEND_DIR = Path(__file__).resolve().parents[1]


def _alembic_config() -> Config:
    cfg = Config(str(BACKEND_DIR / "alembic.ini"))
    cfg.set_main_option("script_location", str(BACKEND_DIR / "alembic"))
    return cfg


def test_alembic_has_single_m1_head_revision() -> None:
    """Verify migration graph has single initial head 0001_m1_product_foundation."""
    script = ScriptDirectory.from_config(_alembic_config())
    heads = script.get_heads()
    assert heads == ["0001"]
    rev = script.get_revision("0001")
    assert rev is not None
    assert rev.down_revision is None
    assert Path(rev.path).name == "0001_m1_product_foundation.py"


def test_alembic_offline_upgrade_and_downgrade_sql(
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Verify upgrade and downgrade emit PostgreSQL DDL for all six M1 tables."""
    command.upgrade(_alembic_config(), "head", sql=True)
    up_sql = capsys.readouterr().out

    for table_name in Base.metadata.tables:
        assert f"CREATE TABLE {table_name}" in up_sql

    for constraint_name in (
        "uq_products_gtin14",
        "ck_products_product_type",
        "ck_product_nutrition_none_origin_null_value",
        "ck_product_nutrition_state_origin_value",
        "ck_product_nutrition_nonnegative_value",
        "ck_product_allergens_free_from_declared",
        "ck_source_record_source_status",
        "ck_source_record_last_refresh_status",
        "ck_source_record_in_progress_lease",
        "ck_provenance_log_outcome",
    ):
        assert constraint_name in up_sql

    command.downgrade(_alembic_config(), "0001:base", sql=True)
    down_sql = capsys.readouterr().out
    for table_name in Base.metadata.tables:
        assert f"DROP TABLE {table_name}" in down_sql


def test_live_postgres_schema_matches_models() -> None:
    """When PostgreSQL 16 is reachable and migrated, verify zero autogenerate drift."""

    async def _get_public_tables() -> set[str]:
        test_engine = create_async_engine(settings.database_url, poolclass=pool.NullPool)
        try:
            async with test_engine.connect() as conn:
                result = await conn.execute(
                    text(
                        "SELECT table_name FROM information_schema.tables "
                        "WHERE table_schema = 'public'"
                    )
                )
                return {row[0] for row in result}
        finally:
            await test_engine.dispose()

    try:
        tables = asyncio.run(_get_public_tables())
    except (OperationalError, OSError) as exc:
        pytest.skip(
            f"PostgreSQL 16 not reachable at {settings.database_url} "
            f"(start with 'docker compose up -d db'): {exc}"
        )

    expected = set(Base.metadata.tables.keys())
    if not expected.issubset(tables):
        pytest.skip("M1 migration 0001 has not been applied to local PostgreSQL yet.")

    command.check(_alembic_config())
