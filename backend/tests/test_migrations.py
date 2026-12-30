"""Tests for Alembic migrations (0001_m1_product_foundation and 0002_product_nutrition_precision)."""

from __future__ import annotations

import asyncio
import uuid
from decimal import Decimal
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from alembic.script import ScriptDirectory
from sqlalchemy import pool, text
from sqlalchemy.exc import DBAPIError, OperationalError
from sqlalchemy.ext.asyncio import create_async_engine

import app.models  # noqa: F401
from app.config import settings
from app.db.base import Base

BACKEND_DIR = Path(__file__).resolve().parents[1]


def _alembic_config() -> Config:
    cfg = Config(str(BACKEND_DIR / "alembic.ini"))
    cfg.set_main_option("script_location", str(BACKEND_DIR / "alembic"))
    return cfg


def test_alembic_has_single_head_revision() -> None:
    """Verify migration graph has single head 0007 chained cleanly from 0001 -> ... -> 0007."""
    script = ScriptDirectory.from_config(_alembic_config())
    heads = script.get_heads()
    assert heads == ["0007"]
    rev_0001 = script.get_revision("0001")
    assert rev_0001 is not None
    assert rev_0001.down_revision is None
    assert Path(rev_0001.path).name == "0001_m1_product_foundation.py"

    rev_0002 = script.get_revision("0002")
    assert rev_0002 is not None
    assert rev_0002.down_revision == "0001"
    assert Path(rev_0002.path).name == "0002_product_nutrition_precision.py"

    rev_0003 = script.get_revision("0003")
    assert rev_0003 is not None
    assert rev_0003.down_revision == "0002"
    assert Path(rev_0003.path).name == "0003_proposal_b_source_snapshots_and_observations.py"

    rev_0004 = script.get_revision("0004")
    assert rev_0004 is not None
    assert rev_0004.down_revision == "0003"
    assert Path(rev_0004.path).name == "0004_scoring_results.py"

    rev_0005 = script.get_revision("0005")
    assert rev_0005 is not None
    assert rev_0005.down_revision == "0004"
    assert Path(rev_0005.path).name == "0005_scoring_v2.py"

    rev_0006 = script.get_revision("0006")
    assert rev_0006 is not None
    assert rev_0006.down_revision == "0005"
    assert Path(rev_0006.path).name == "0006_scoring_v3.py"

    rev_0007 = script.get_revision("0007")
    assert rev_0007 is not None
    assert rev_0007.down_revision == "0006"
    assert Path(rev_0007.path).name == "0007_ai_scoring_fallback.py"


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
        "ck_product_nutrition_value_magnitude",
        "ck_product_allergens_free_from_declared",
        "ck_source_record_source_status",
        "ck_source_record_last_refresh_status",
        "ck_source_record_in_progress_lease",
        "ck_source_record_claim_state_consistency",
        "ck_obs_selected_eligibility_consistency",
        "ck_obs_canonical_unit_key_match",
        "ck_provenance_log_outcome",
        "uq_scoring_results_product_engine_hash",
        "ck_scoring_results_engine_version",
        "ck_scoring_results_scoreable_consistency",
        "ck_scoring_results_classification_domain",
        "ck_scoring_results_policy_status",
        "fk_products_current_scoring_result_id",
        "ck_ai_eval_status",
        "ck_ai_budget_window_kind",
        "ck_scoring_results_evaluation_pathway",
        "ck_scoring_results_ai_pathway_consistency",
        "fk_scoring_results_ai_evaluation_id",
    ):
        assert constraint_name in up_sql

    assert "CREATE TRIGGER tr_ai_scoring_evaluations_immutable" in up_sql
    assert "CREATE TRIGGER tr_scoring_results_ai_no_update" in up_sql
    assert "CREATE TRIGGER tr_scoring_results_ai_no_delete" in up_sql
    assert "CREATE TRIGGER tr_products_ai_audit_cascade_order" in up_sql
    assert "ALTER COLUMN value_numeric TYPE NUMERIC" in up_sql
    assert "ADD CONSTRAINT ck_product_nutrition_value_magnitude" in up_sql
    assert "ADD COLUMN classification_domain VARCHAR(32)" in up_sql
    assert "ADD COLUMN registry_hash CHAR(64)" in up_sql
    assert "ADD COLUMN direct_coverage_percent NUMERIC(5, 2)" in up_sql
    assert "ADD COLUMN explanation_summary TEXT" in up_sql
    assert "ADD COLUMN evaluation_pathway VARCHAR(16)" in up_sql

    command.downgrade(_alembic_config(), "0007:0006", sql=True)
    down_0007_sql = capsys.readouterr().out
    assert "DROP TRIGGER IF EXISTS tr_products_ai_audit_cascade_order" in down_0007_sql
    assert "DROP TRIGGER IF EXISTS tr_scoring_results_ai_no_delete" in down_0007_sql
    assert "DROP TRIGGER IF EXISTS tr_scoring_results_ai_no_update" in down_0007_sql
    assert "DROP TRIGGER IF EXISTS tr_ai_scoring_evaluations_immutable" in down_0007_sql
    assert "DROP TABLE ai_scoring_evaluations" in down_0007_sql
    assert "DROP TABLE ai_budget_counters" in down_0007_sql
    assert "DROP COLUMN evaluation_pathway" in down_0007_sql

    command.downgrade(_alembic_config(), "0006:0005", sql=True)
    down_0006_sql = capsys.readouterr().out
    assert "DROP COLUMN explanation_summary" in down_0006_sql
    assert "DROP CONSTRAINT ck_scoring_results_coverage_tier" in down_0006_sql

    command.downgrade(_alembic_config(), "0005:0004", sql=True)
    down_0005_sql = capsys.readouterr().out
    assert "DROP COLUMN classifier_rule_hash" in down_0005_sql
    assert "DROP CONSTRAINT ck_scoring_results_policy_status" in down_0005_sql

    command.downgrade(_alembic_config(), "0004:0003", sql=True)
    down_0004_sql = capsys.readouterr().out
    assert "DROP COLUMN current_scoring_result_id" in down_0004_sql
    assert "DROP TABLE scoring_results" in down_0004_sql

    command.downgrade(_alembic_config(), "0003:0002", sql=True)
    down_0003_sql = capsys.readouterr().out
    assert "DROP TABLE product_nutrition_observations" in down_0003_sql
    assert "DROP CONSTRAINT ck_source_record_claim_state_consistency" in down_0003_sql

    command.downgrade(_alembic_config(), "0002:0001", sql=True)
    down_0002_sql = capsys.readouterr().out
    assert "DROP CONSTRAINT ck_product_nutrition_value_magnitude" in down_0002_sql
    assert "ALTER COLUMN value_numeric TYPE NUMERIC(12, 4)" in down_0002_sql

    command.downgrade(_alembic_config(), "0001:base", sql=True)
    down_sql = capsys.readouterr().out
    combined_down_sql = (
        down_0007_sql + down_0006_sql + down_0005_sql + down_0004_sql + down_0003_sql + down_sql
    )
    for table_name in Base.metadata.tables:
        assert f"DROP TABLE {table_name}" in combined_down_sql


def test_live_postgres_schema_matches_models() -> None:
    """When PostgreSQL 16 is reachable and migrated, verify zero autogenerate drift."""

    async def _get_public_tables_and_revision() -> tuple[set[str], str | None]:
        test_engine = create_async_engine(settings.database_url, poolclass=pool.NullPool)
        try:
            async with test_engine.connect() as conn:
                result = await conn.execute(
                    text(
                        "SELECT table_name FROM information_schema.tables "
                        "WHERE table_schema = 'public'"
                    )
                )
                tables = {row[0] for row in result}
                ver = None
                if "alembic_version" in tables:
                    ver = await conn.scalar(text("SELECT version_num FROM alembic_version"))
                return tables, ver
        finally:
            await test_engine.dispose()

    try:
        tables, rev = asyncio.run(_get_public_tables_and_revision())
    except (OperationalError, OSError) as exc:
        pytest.skip(
            f"PostgreSQL 16 not reachable at {settings.database_url} "
            f"(start with 'docker compose up -d db'): {exc}"
        )

    expected = set(Base.metadata.tables.keys())
    if not expected.issubset(tables) or rev != "0007":
        pytest.skip("Migration 0007 has not been applied to local PostgreSQL public schema yet.")

    command.check(_alembic_config())


def test_isolated_db_migration_0001_to_0002_and_downgrade_rounding() -> None:
    """Exercise real 0001->0002->0001->0002 lifecycle against an isolated temp Postgres DB."""
    from sqlalchemy.engine import make_url

    base_url = make_url(settings.database_url)
    admin_url = base_url.set(database="postgres")
    temp_db_name = f"owls_mig_test_{uuid.uuid4().hex[:10]}"
    temp_url = base_url.set(database=temp_db_name)

    async def _create_temp_db() -> None:
        eng = create_async_engine(admin_url, isolation_level="AUTOCOMMIT", poolclass=pool.NullPool)
        try:
            async with eng.connect() as conn:
                await conn.execute(text(f'CREATE DATABASE "{temp_db_name}"'))
        finally:
            await eng.dispose()

    async def _drop_temp_db() -> None:
        eng = create_async_engine(admin_url, isolation_level="AUTOCOMMIT", poolclass=pool.NullPool)
        try:
            async with eng.connect() as conn:
                await conn.execute(
                    text(
                        "SELECT pg_terminate_backend(pid) FROM pg_stat_activity "
                        "WHERE datname = :db AND pid <> pg_backend_pid()"
                    ),
                    {"db": temp_db_name},
                )
                await conn.execute(text(f'DROP DATABASE IF EXISTS "{temp_db_name}"'))
        finally:
            await eng.dispose()

    async def _run_temp_sql(stmt: str, params: dict[str, object] | None = None) -> object:
        eng = create_async_engine(temp_url, poolclass=pool.NullPool)
        try:
            async with eng.begin() as conn:
                res = await conn.execute(text(stmt), params or {})
                if res.returns_rows:
                    return res.scalar()
                return None
        finally:
            await eng.dispose()

    try:
        asyncio.run(_create_temp_db())
    except (OperationalError, OSError) as exc:
        pytest.skip(f"PostgreSQL 16 not reachable for isolated migration test: {exc}")

    original_db_url = settings.database_url
    try:
        settings.database_url = temp_url.render_as_string(hide_password=False)
        cfg = _alembic_config()

        # 1. Start at 0001 and insert valid 0001 data
        command.upgrade(cfg, "0001")
        pid = uuid.uuid4()
        nid = uuid.uuid4()
        asyncio.run(
            _run_temp_sql(
                "INSERT INTO products (id, gtin14, barcode, barcode_format, product_type) "
                "VALUES (:pid, '03017620422003', '3017620422003', 'EAN_13', 'food')",
                {"pid": pid},
            )
        )
        asyncio.run(
            _run_temp_sql(
                "INSERT INTO product_nutrition "
                "(id, product_id, nutrient_key, basis, value_numeric, unit, data_state, value_origin) "
                "VALUES (:nid, :pid, 'fat', '100g', 30.9000, 'g', 'known', 'declared')",
                {"nid": nid, "pid": pid},
            )
        )

        # 2. Upgrade to 0002 -> preserves data (command.check requires head, verified at step 4)
        command.upgrade(cfg, "0002")
        rev_0002 = asyncio.run(_run_temp_sql("SELECT version_num FROM alembic_version"))
        assert rev_0002 == "0002"
        val_after_up = asyncio.run(
            _run_temp_sql(
                "SELECT value_numeric FROM product_nutrition WHERE id = :nid", {"nid": nid}
            )
        )
        assert val_after_up == Decimal("30.9000")

        # Insert >4 fractional decimal places under 0002 and verify lossless storage
        nid_fine = uuid.uuid4()
        asyncio.run(
            _run_temp_sql(
                "INSERT INTO product_nutrition "
                "(id, product_id, nutrient_key, basis, value_numeric, unit, data_state, value_origin) "
                "VALUES (:nid, :pid, 'vitamin_d', '100g', 0.00000357, 'g', 'known', 'inferred')",
                {"nid": nid_fine, "pid": pid},
            )
        )
        val_fine = asyncio.run(
            _run_temp_sql(
                "SELECT value_numeric FROM product_nutrition WHERE id = :nid", {"nid": nid_fine}
            )
        )
        assert val_fine == Decimal("0.00000357")

        # 3. Downgrade 0002 -> 0001 -> documented PostgreSQL NUMERIC(12, 4) rounding occurs
        command.downgrade(cfg, "0001")
        val_after_down = asyncio.run(
            _run_temp_sql(
                "SELECT value_numeric FROM product_nutrition WHERE id = :nid", {"nid": nid_fine}
            )
        )
        assert val_after_down == Decimal("0.0000")

        # 4. Upgrade cleanly back to head
        command.upgrade(cfg, "head")
        command.check(cfg)
    finally:
        settings.database_url = original_db_url
        asyncio.run(_drop_temp_db())


def test_live_db_migration_0003_proposal_b_backfill_and_fail_closed_downgrade() -> None:
    """Live PG test verifying 0002->0003 cooldown backfill, model parity, and fail-closed downgrade."""
    from sqlalchemy.engine import make_url

    base_url = make_url(settings.database_url)
    admin_url = base_url.set(database="postgres")
    temp_db_name = f"owls_mig03_test_{uuid.uuid4().hex[:10]}"
    temp_url = base_url.set(database=temp_db_name)

    async def _create_temp_db() -> None:
        eng = create_async_engine(admin_url, isolation_level="AUTOCOMMIT", poolclass=pool.NullPool)
        try:
            async with eng.connect() as conn:
                await conn.execute(text(f'CREATE DATABASE "{temp_db_name}"'))
        finally:
            await eng.dispose()

    async def _drop_temp_db() -> None:
        eng = create_async_engine(admin_url, isolation_level="AUTOCOMMIT", poolclass=pool.NullPool)
        try:
            async with eng.connect() as conn:
                await conn.execute(
                    text(
                        "SELECT pg_terminate_backend(pid) FROM pg_stat_activity "
                        "WHERE datname = :db AND pid <> pg_backend_pid()"
                    ),
                    {"db": temp_db_name},
                )
                await conn.execute(text(f'DROP DATABASE IF EXISTS "{temp_db_name}"'))
        finally:
            await eng.dispose()

    async def _run_temp_sql(stmt: str, params: dict[str, object] | None = None) -> object:
        eng = create_async_engine(temp_url, poolclass=pool.NullPool)
        try:
            async with eng.begin() as conn:
                res = await conn.execute(text(stmt), params or {})
                if res.returns_rows:
                    return res.scalar()
                return None
        finally:
            await eng.dispose()

    try:
        asyncio.run(_create_temp_db())
    except (OperationalError, OSError) as exc:
        pytest.skip(f"PostgreSQL 16 not reachable for isolated 0003 migration test: {exc}")

    original_db_url = settings.database_url
    try:
        settings.database_url = temp_url.render_as_string(hide_password=False)
        cfg = _alembic_config()

        command.upgrade(cfg, "0002")
        pid_rl = uuid.uuid4()
        sr_rl = uuid.uuid4()
        pid_fail = uuid.uuid4()
        sr_fail = uuid.uuid4()
        asyncio.run(
            _run_temp_sql(
                "INSERT INTO products (id, gtin14, barcode, barcode_format, product_type) VALUES "
                "(:p1, '03017620422003', '3017620422003', 'EAN_13', 'food'), "
                "(:p2, '08076800195057', '8076800195057', 'EAN_13', 'food')",
                {"p1": pid_rl, "p2": pid_fail},
            )
        )
        # Seed one legacy Option B2 local_rate_limit row (attempt=NULL) and one upstream failure row
        asyncio.run(
            _run_temp_sql(
                "INSERT INTO product_source_records "
                "(id, product_id, source_name, source_product_id, source_api_version, source_status, "
                "retrieved_at, normalized_at, expires_at, last_refresh_attempt_at, last_refresh_status, "
                "refresh_claim_id, raw_payload) VALUES "
                "(:sr1, :p1, 'open_food_facts', '3017620422003', 'v3', 'active', "
                "now(), now(), now() + interval '1 day', NULL, 'failed_rate_limit', NULL, '{}'::jsonb), "
                "(:sr2, :p2, 'open_food_facts', '8076800195057', 'v3', 'active', "
                "now(), now(), now() + interval '1 day', now(), 'failed_upstream', NULL, '{}'::jsonb)",
                {"sr1": sr_rl, "p1": pid_rl, "sr2": sr_fail, "p2": pid_fail},
            )
        )

        # Upgrade 0002 -> 0003: local_rate_limit keeps cooldown_until=NULL, upstream failure gets cooldown
        command.upgrade(cfg, "0003")

        rl_cooldown = asyncio.run(
            _run_temp_sql(
                "SELECT cooldown_until FROM product_source_records WHERE id = :sr",
                {"sr": sr_rl},
            )
        )
        fail_cooldown = asyncio.run(
            _run_temp_sql(
                "SELECT cooldown_until FROM product_source_records WHERE id = :sr",
                {"sr": sr_fail},
            )
        )
        assert rl_cooldown is None
        assert fail_cooldown is not None

        # Downgrade fails closed if v3.6 data exists
        asyncio.run(
            _run_temp_sql(
                "UPDATE product_source_records SET source_api_version = 'v3.6' WHERE id = :sr",
                {"sr": sr_fail},
            )
        )
        with pytest.raises(RuntimeError, match="v3.6"):
            command.downgrade(cfg, "0002")

        # Restore v3 and confirm clean 0003 -> 0002 downgrade succeeds when v3-only
        asyncio.run(
            _run_temp_sql(
                "UPDATE product_source_records SET source_api_version = 'v3' WHERE id = :sr",
                {"sr": sr_fail},
            )
        )
        command.downgrade(cfg, "0002")
        command.upgrade(cfg, "head")
        command.check(cfg)
    finally:
        settings.database_url = original_db_url
        asyncio.run(_drop_temp_db())


def test_live_db_migration_0004_scoring_results_and_pointer_downgrade() -> None:
    """Verify 0003->0004->0003->0004 migration lifecycle on an isolated temp Postgres DB."""
    from sqlalchemy.engine import make_url

    base_url = make_url(settings.database_url)
    admin_url = base_url.set(database="postgres")
    temp_db_name = f"owls_mig04_test_{uuid.uuid4().hex[:10]}"
    temp_url = base_url.set(database=temp_db_name)

    async def _create_temp_db() -> None:
        eng = create_async_engine(admin_url, isolation_level="AUTOCOMMIT", poolclass=pool.NullPool)
        try:
            async with eng.connect() as conn:
                await conn.execute(text(f'CREATE DATABASE "{temp_db_name}"'))
        finally:
            await eng.dispose()

    async def _drop_temp_db() -> None:
        eng = create_async_engine(admin_url, isolation_level="AUTOCOMMIT", poolclass=pool.NullPool)
        try:
            async with eng.connect() as conn:
                await conn.execute(
                    text(
                        "SELECT pg_terminate_backend(pid) FROM pg_stat_activity "
                        "WHERE datname = :db AND pid <> pg_backend_pid()"
                    ),
                    {"db": temp_db_name},
                )
                await conn.execute(text(f'DROP DATABASE IF EXISTS "{temp_db_name}"'))
        finally:
            await eng.dispose()

    async def _run_temp_sql(stmt: str, params: dict[str, object] | None = None) -> object:
        eng = create_async_engine(temp_url, poolclass=pool.NullPool)
        try:
            async with eng.begin() as conn:
                res = await conn.execute(text(stmt), params or {})
                if res.returns_rows:
                    return res.scalar()
                return None
        finally:
            await eng.dispose()

    try:
        asyncio.run(_create_temp_db())
    except (OperationalError, OSError) as exc:
        pytest.skip(f"PostgreSQL 16 not reachable for isolated 0004 migration test: {exc}")

    original_db_url = settings.database_url
    try:
        settings.database_url = temp_url.render_as_string(hide_password=False)
        cfg = _alembic_config()

        command.upgrade(cfg, "0003")
        pid = uuid.uuid4()
        asyncio.run(
            _run_temp_sql(
                "INSERT INTO products (id, gtin14, barcode, barcode_format, product_type) "
                "VALUES (:pid, '03017620422003', '3017620422003', 'EAN_13', 'food')",
                {"pid": pid},
            )
        )

        command.upgrade(cfg, "0004")
        assert asyncio.run(_run_temp_sql("SELECT version_num FROM alembic_version")) == "0004"

        sid = uuid.uuid4()
        hex64 = "a" * 64
        asyncio.run(
            _run_temp_sql(
                "INSERT INTO scoring_results "
                "(id, product_id, engine_version, taxonomy_hash, tag_source_rule_hash, input_hash, "
                "profile, basis, sugar_basis, scoreable, is_interval, score, grade, input_snapshot) "
                "VALUES (:sid, :pid, 'v1.1.0', :h1, :h2, :h3, "
                "'general_solid_foods_100g', '100g', 'added_sugars', true, false, 80.00, 'A', '{}'::jsonb)",
                {"sid": sid, "pid": pid, "h1": hex64, "h2": hex64, "h3": hex64},
            )
        )
        asyncio.run(
            _run_temp_sql(
                "UPDATE products SET current_scoring_result_id = :sid WHERE id = :pid",
                {"sid": sid, "pid": pid},
            )
        )
        assert (
            asyncio.run(
                _run_temp_sql(
                    "SELECT current_scoring_result_id FROM products WHERE id = :pid",
                    {"pid": pid},
                )
            )
            == sid
        )

        # Deleting scoring_results row sets pointer to NULL via ON DELETE SET NULL
        asyncio.run(_run_temp_sql("DELETE FROM scoring_results WHERE id = :sid", {"sid": sid}))
        assert (
            asyncio.run(
                _run_temp_sql(
                    "SELECT current_scoring_result_id FROM products WHERE id = :pid",
                    {"pid": pid},
                )
            )
            is None
        )

        command.downgrade(cfg, "0003")
        assert asyncio.run(_run_temp_sql("SELECT version_num FROM alembic_version")) == "0003"
        assert asyncio.run(_run_temp_sql("SELECT to_regclass('public.scoring_results')")) is None

        # Verify 0004 -> 0005 upgrade, v2.0.0 persistence, fail-closed 0005 -> 0004 downgrade, and roundtrip
        command.upgrade(cfg, "0004")
        v1_sid = uuid.uuid4()
        asyncio.run(
            _run_temp_sql(
                "INSERT INTO scoring_results "
                "(id, product_id, engine_version, taxonomy_hash, tag_source_rule_hash, input_hash, "
                "profile, basis, sugar_basis, scoreable, is_interval, score, grade, input_snapshot) "
                "VALUES (:sid, :pid, 'v1.1.0', :h1, :h2, :h3, "
                "'general_solid_foods_100g', '100g', 'added_sugars', true, false, 80.00, 'A', '{}'::jsonb)",
                {"sid": v1_sid, "pid": pid, "h1": hex64, "h2": hex64, "h3": hex64},
            )
        )
        command.upgrade(cfg, "0005")
        assert asyncio.run(_run_temp_sql("SELECT version_num FROM alembic_version")) == "0005"

        v2_sid = uuid.uuid4()
        asyncio.run(
            _run_temp_sql(
                "INSERT INTO scoring_results "
                "(id, product_id, engine_version, classification_domain, category_id, policy_status, "
                "registry_hash, classifier_rule_hash, input_hash, profile, basis, sugar_basis, "
                "scoreable, is_interval, score, grade, input_snapshot) "
                "VALUES (:sid, :pid, 'v2.0.0', 'human_edible', 'provisional_plain_drinking_waters_100ml', "
                "'provisional_launch', :h1, :h2, :h3, 'plain_drinking_water_100ml', '100ml', "
                "'water_zero_declared', true, false, 80.00, 'A', '{}'::jsonb)",
                {"sid": v2_sid, "pid": pid, "h1": hex64, "h2": "b" * 64, "h3": "c" * 64},
            )
        )
        with pytest.raises(RuntimeError, match="Refusing lossy downgrade from 0005 to 0004"):
            command.downgrade(cfg, "0004")

        # Deleting v2.0.0 rows allows safe non-lossy 0005 -> 0004 -> 0005 roundtrip preserving v1.1.0
        asyncio.run(_run_temp_sql("DELETE FROM scoring_results WHERE id = :sid", {"sid": v2_sid}))
        command.downgrade(cfg, "0004")
        assert asyncio.run(_run_temp_sql("SELECT version_num FROM alembic_version")) == "0004"

        # Verify 0005 -> 0006 upgrade, v3.0.0 persistence alongside preserved v2.0.0, and fail-closed 0006 -> 0005
        command.upgrade(cfg, "0005")
        asyncio.run(
            _run_temp_sql(
                "INSERT INTO scoring_results "
                "(id, product_id, engine_version, classification_domain, category_id, policy_status, "
                "registry_hash, classifier_rule_hash, input_hash, profile, basis, sugar_basis, "
                "scoreable, is_interval, score, grade, input_snapshot) "
                "VALUES (:sid, :pid, 'v2.0.0', 'human_edible', 'provisional_plain_drinking_waters_100ml', "
                "'provisional_launch', :h1, :h2, :h3, 'plain_drinking_water_100ml', '100ml', "
                "'water_zero_declared', true, false, 80.00, 'A', '{}'::jsonb)",
                {"sid": v2_sid, "pid": pid, "h1": hex64, "h2": "b" * 64, "h3": "c" * 64},
            )
        )
        command.upgrade(cfg, "0006")
        assert asyncio.run(_run_temp_sql("SELECT version_num FROM alembic_version")) == "0006"

        v3_sid = uuid.uuid4()
        asyncio.run(
            _run_temp_sql(
                "INSERT INTO scoring_results "
                "(id, product_id, engine_version, classification_domain, category_id, policy_status, "
                "registry_hash, classifier_rule_hash, input_hash, profile, engine_family, "
                "scoreability_tier, basis, sugar_basis, scoreable, is_interval, score, grade, "
                "direct_coverage_percent, effective_coverage_percent, coverage_tier, "
                "available_dimensions_count, total_dimensions_count, dimension_breakdown, "
                "score_floor, score_ceiling, explanation_summary, input_snapshot) "
                "VALUES (:sid, :pid, 'v3.0.0', 'human_edible', 'provisional_fruit_solids_100g', "
                "'provisional_launch', :h1, :h2, :h3, 'produce_fruit_solids_100g', 'solid_core', "
                "'partial', '100g', 'intrinsic_fruit_sugars', true, false, 82.00, 'A', 83.33, 83.33, "
                "'high_partial', 5, 6, '{\"energy\":\"direct_label\"}'::jsonb, 82.00, 82.00, "
                "'Calculated from 5 of 6 core nutrients.', '{}'::jsonb)",
                {"sid": v3_sid, "pid": pid, "h1": hex64, "h2": "b" * 64, "h3": "d" * 64},
            )
        )
        with pytest.raises(RuntimeError, match="Refusing lossy downgrade from 0006 to 0005"):
            command.downgrade(cfg, "0005")

        # Deleting v3.0.0 row permits clean non-lossy 0006 -> 0005 preserving v2.0.0, then upgrade head
        asyncio.run(_run_temp_sql("DELETE FROM scoring_results WHERE id = :sid", {"sid": v3_sid}))
        command.downgrade(cfg, "0005")
        assert asyncio.run(_run_temp_sql("SELECT version_num FROM alembic_version")) == "0005"

        # Verify 0005 -> 0006 -> 0007 upgrade preserves existing deterministic v3 rows alongside v2 rows
        command.upgrade(cfg, "0006")
        assert asyncio.run(_run_temp_sql("SELECT version_num FROM alembic_version")) == "0006"
        v3_persist_sid = uuid.uuid4()
        asyncio.run(
            _run_temp_sql(
                "INSERT INTO scoring_results "
                "(id, product_id, engine_version, classification_domain, category_id, policy_status, "
                "registry_hash, classifier_rule_hash, input_hash, profile, engine_family, "
                "scoreability_tier, basis, sugar_basis, scoreable, is_interval, score, grade, "
                "direct_coverage_percent, effective_coverage_percent, coverage_tier, "
                "available_dimensions_count, total_dimensions_count, dimension_breakdown, "
                "score_floor, score_ceiling, explanation_summary, input_snapshot) "
                "VALUES (:sid, :pid, 'v3.0.0', 'human_edible', 'provisional_fruit_solids_100g', "
                "'provisional_launch', :h1, :h2, :h3, 'produce_fruit_solids_100g', 'solid_core', "
                "'partial', '100g', 'intrinsic_fruit_sugars', true, false, 82.00, 'A', 83.33, 83.33, "
                "'high_partial', 5, 6, '{\"energy\":\"direct_label\"}'::jsonb, 82.00, 82.00, "
                "'Preserved 0006 deterministic v3 row.', '{}'::jsonb)",
                {"sid": v3_persist_sid, "pid": pid, "h1": hex64, "h2": "b" * 64, "h3": "e" * 64},
            )
        )
        command.upgrade(cfg, "head")
        command.check(cfg)
        assert asyncio.run(_run_temp_sql("SELECT version_num FROM alembic_version")) == "0007"
        assert (
            asyncio.run(
                _run_temp_sql(
                    "SELECT evaluation_pathway FROM scoring_results WHERE id = :sid",
                    {"sid": v3_persist_sid},
                )
            )
            == "deterministic"
        )

        ai_eval_id = uuid.uuid4()
        asyncio.run(
            _run_temp_sql(
                "INSERT INTO ai_scoring_evaluations "
                "(id, product_id, ai_methodology_version, prompt_version, provider, model_id, "
                "input_payload_hash, deterministic_withholding_reason, status, "
                "recovered_category_id, sanitized_input_snapshot) "
                "VALUES (:aid, :pid, 'ai-fallback-v1.0.0', 'cat-classify-v1', 'gemini', "
                "'gemini-3.5-flash-lite', :h1, 'missing_categories_tags', 'recovered_scored', "
                "'provisional_noodles_and_pasta_100g', '{}'::jsonb)",
                {"aid": ai_eval_id, "pid": pid, "h1": hex64},
            )
        )
        with pytest.raises(RuntimeError, match="Refusing lossy downgrade from 0007 to 0006"):
            command.downgrade(cfg, "0006")

        # Direct DELETE without explicit purge GUC must fail via DB immutability trigger
        with pytest.raises(DBAPIError, match="forbids DELETE"):
            asyncio.run(
                _run_temp_sql(
                    "DELETE FROM ai_scoring_evaluations WHERE id = :aid",
                    {"aid": ai_eval_id},
                )
            )

        async def _purge_ai_row_with_opt_in() -> None:
            eng = create_async_engine(temp_url, poolclass=pool.NullPool)
            try:
                async with eng.begin() as conn:
                    await conn.execute(text("SET LOCAL owls.allow_ai_audit_purge = 'on'"))
                    await conn.execute(
                        text("DELETE FROM ai_scoring_evaluations WHERE id = :aid"),
                        {"aid": ai_eval_id},
                    )
            finally:
                await eng.dispose()

        asyncio.run(_purge_ai_row_with_opt_in())
        command.downgrade(cfg, "0006")
        assert asyncio.run(_run_temp_sql("SELECT version_num FROM alembic_version")) == "0006"
        command.upgrade(cfg, "head")
        command.check(cfg)
    finally:
        settings.database_url = original_db_url
        asyncio.run(_drop_temp_db())


def test_alembic_env_handles_percent_encoded_database_url(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Verify alembic/env.py preserves percent-encoded credentials and %(here)s interpolation."""
    encoded_url = (
        "postgresql+asyncpg://postgres.proj:r%40jV%25rm%2399@localhost:5432/owls_nest?ssl=require"
    )
    monkeypatch.setattr(settings, "database_url", encoded_url)

    cfg = Config(str(BACKEND_DIR / "alembic.ini"))
    command.upgrade(cfg, "head", sql=True)
    _ = capsys.readouterr()

    assert cfg.get_main_option("script_location") == str((BACKEND_DIR / "alembic").as_posix())
    section = cfg.get_section(cfg.config_ini_section, {})
    assert section["sqlalchemy.url"] == encoded_url
