"""PostgreSQL 16 integration tests for the Stage 5-gated scoring backfill CLI and service."""

from __future__ import annotations

import asyncio
import json
import uuid
from contextlib import asynccontextmanager
from decimal import Decimal
from typing import TYPE_CHECKING, Any

import httpx
import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import func, select, text
from sqlalchemy.engine import make_url
from sqlalchemy.exc import OperationalError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.orm import selectinload

from app.cli.scoring_backfill import run_cli_async
from app.config import settings
from app.integrations.open_food_facts.bounded_json import dumps_exact_json
from app.integrations.open_food_facts.client import OFFClient, SlidingWindowRateLimiter
from app.models import Product, ProductSourceRecord, ScoringResultRecord
from app.services.product_lookup import KeyedLockRegistry, ProductLookupService
from app.services.scoring_backfill import BackfillAuthorizationError, ScoringBackfillService

if TYPE_CHECKING:
    from collections.abc import AsyncIterator, Callable
    from pathlib import Path

pytestmark = pytest.mark.anyio


def _make_off_client(
    handler: Callable[[httpx.Request], Any],
    *,
    v36_enabled: bool,
) -> OFFClient:
    return OFFClient(
        http_client=httpx.AsyncClient(transport=httpx.MockTransport(handler)),
        base_url="https://world.openfoodfacts.org",
        v36_enabled=v36_enabled,
        rate_limiter=SlidingWindowRateLimiter(max_requests=100, window_seconds=60.0),
        dns_resolver=lambda host, port: asyncio.sleep(
            0, result=[(2, 1, 6, "", ("93.184.216.34", port))]
        ),  # type: ignore[arg-type, return-value]
    )


def _v3_scoreable_bytes(code: str) -> bytes:
    return json.dumps(
        {
            "status": "success",
            "product": {
                "code": code,
                "product_type": "food",
                "schema_version": 1004,
                "product_name": f"Legacy v3 Crackers {code}",
                "categories_tags": ["en:crackers"],
                "tags_sources": {"categories": {"user": {"tags": ["en:crackers"]}}},
                "nutriments": {
                    "energy-kj_100g": 1750,
                    "saturated-fat_100g": 1.5,
                    "added-sugars_100g": 2.0,
                    "sugars_100g": 3.0,
                    "sodium_100g": 0.4,
                    "fiber_100g": 6.0,
                    "proteins_100g": 9.0,
                },
            },
        }
    ).encode("utf-8")


def _v36_scoreable_bytes(code: str) -> bytes:
    payload = {
        "status": "success",
        "product": {
            "code": code,
            "product_type": "food",
            "schema_version": 1004,
            "product_name": f"v3.6 Crackers {code}",
            "categories_tags": ["en:crackers"],
            "tags_sources": {"categories": {"user": {"tags": ["en:crackers"]}}},
            "nutrition": {
                "aggregated_set": {
                    "preparation": "as_sold",
                    "source": "packaging",
                    "nutrients": {
                        "energy-kj": {
                            "value": Decimal("1750"),
                            "unit": "kJ",
                            "source_per": "100g",
                            "source": "packaging",
                        },
                        "saturated-fat": {
                            "value": Decimal("1.5"),
                            "unit": "g",
                            "source_per": "100g",
                            "source": "packaging",
                        },
                        "added-sugars": {
                            "value": Decimal("2.0"),
                            "unit": "g",
                            "source_per": "100g",
                            "source": "packaging",
                        },
                        "sugars": {
                            "value": Decimal("3.0"),
                            "unit": "g",
                            "source_per": "100g",
                            "source": "packaging",
                        },
                        "sodium": {
                            "value": Decimal("0.4"),
                            "unit": "g",
                            "source_per": "100g",
                            "source": "packaging",
                        },
                        "fiber": {
                            "value": Decimal("6.0"),
                            "unit": "g",
                            "source_per": "100g",
                            "source": "packaging",
                        },
                        "proteins": {
                            "value": Decimal("9.0"),
                            "unit": "g",
                            "source_per": "100g",
                            "source": "packaging",
                        },
                    },
                }
            },
        },
    }
    return dumps_exact_json(payload).encode("utf-8")


@asynccontextmanager
async def _isolated_backfill_db() -> AsyncIterator[tuple[async_sessionmaker[AsyncSession], str]]:
    from pathlib import Path

    base_url = make_url(settings.database_url)
    admin_url = base_url.set(database="postgres")
    temp_db = f"owls_bkf_{uuid.uuid4().hex[:10]}"
    temp_url = base_url.set(database=temp_db).render_as_string(hide_password=False)

    admin_engine = create_async_engine(admin_url, isolation_level="AUTOCOMMIT")
    try:
        async with admin_engine.connect() as conn:
            await conn.execute(text(f'CREATE DATABASE "{temp_db}"'))
    except (OperationalError, OSError) as exc:
        await admin_engine.dispose()
        pytest.skip(f"PostgreSQL 16 not reachable: {exc}")
    finally:
        await admin_engine.dispose()

    backend_dir = Path(__file__).resolve().parents[1]
    cfg = Config(str(backend_dir / "alembic.ini"))
    cfg.set_main_option("script_location", str(backend_dir / "alembic"))
    orig_url = settings.database_url
    try:
        settings.database_url = temp_url
        await asyncio.to_thread(command.upgrade, cfg, "head")
    finally:
        settings.database_url = orig_url

    engine = create_async_engine(temp_url)
    session_factory = async_sessionmaker(engine, expire_on_commit=False)
    try:
        yield session_factory, temp_url
    finally:
        await engine.dispose()
        cleanup_engine = create_async_engine(admin_url, isolation_level="AUTOCOMMIT")
        try:
            async with cleanup_engine.connect() as conn:
                await conn.execute(
                    text(
                        "SELECT pg_terminate_backend(pid) FROM pg_stat_activity "
                        "WHERE datname = :db AND pid <> pg_backend_pid()"
                    ),
                    {"db": temp_db},
                )
                await conn.execute(text(f'DROP DATABASE IF EXISTS "{temp_db}"'))
        finally:
            await cleanup_engine.dispose()


async def test_scoring_backfill_dry_run_stage5_gate_execute_and_idempotency(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async with _isolated_backfill_db() as (session_factory, _db_url):
        lock_registry = KeyedLockRegistry(max_entries=32)

        def _handler_v3(request: httpx.Request) -> httpx.Response:
            return httpx.Response(200, content=_v3_scoreable_bytes("3017620422003"))

        def _handler_v36(request: httpx.Request) -> httpx.Response:
            return httpx.Response(200, content=_v36_scoreable_bytes("3228857000166"))

        c_v3 = _make_off_client(_handler_v3, v36_enabled=False)
        c_v36 = _make_off_client(_handler_v36, v36_enabled=True)
        try:
            svc_v3 = ProductLookupService(
                session_factory=session_factory,
                off_client=c_v3,
                lock_registry=lock_registry,
                scoring_compute_enabled=False,
                scoring_public_exposure_enabled=False,
            )
            svc_v36 = ProductLookupService(
                session_factory=session_factory,
                off_client=c_v36,
                lock_registry=lock_registry,
                scoring_compute_enabled=False,
                scoring_public_exposure_enabled=False,
            )
            await svc_v3.lookup("3017620422003")
            await svc_v36.lookup("3228857000166")
        finally:
            await c_v3.aclose()
            await c_v36.aclose()

        backfill = ScoringBackfillService(session_factory=session_factory)
        try:
            # 1. Dry-run evaluates eligible v3 + v3.6 products with ZERO writes
            dry_report = await backfill.run(batch_size=1)
            assert dry_report.mode == "dry_run"
            assert dry_report.scanned == 2
            assert dry_report.eligible_v3 == 1
            assert dry_report.eligible_v36 == 1
            assert dry_report.scored_point + dry_report.scored_interval + dry_report.withheld == 2
            assert dry_report.integrity_errors == 0
            assert dry_report.failures == 0

            async with session_factory() as session:
                score_count = await session.scalar(select(func.count(ScoringResultRecord.id)))
                assert score_count == 0

            # 2a. With Stage 5 scientific approval NOT granted in code (default False),
            # passing stage5_approved=True / --confirm-stage5-approved alone MUST fail closed
            with pytest.raises(BackfillAuthorizationError, match="STAGE5_SCIENTIFIC_APPROVAL"):
                await backfill.run(execute=True, stage5_approved=True)
            monkeypatch.setattr("app.cli.scoring_backfill.async_session_factory", session_factory)
            assert await run_cli_async(["--execute", "--confirm-stage5-approved"]) == 2
            async with session_factory() as session:
                assert await session.scalar(select(func.count(ScoringResultRecord.id))) == 0

            # 2b. Simulate separate Stage 5 scientific authorization (test-only);
            # missing operator acknowledgement flag MUST still fail closed
            monkeypatch.setattr(
                "app.services.scoring_backfill.STAGE5_SCIENTIFIC_APPROVAL_GRANTED", True
            )
            with pytest.raises(BackfillAuthorizationError, match="--confirm-stage5-approved"):
                await backfill.run(execute=True, stage5_approved=False)

            # 3. Provisional launch execute populates v1.0.0 and v2.0.0 scoring rows
            exec_report = await backfill.run(execute=True, provisional_launch=True, batch_size=1)
            assert exec_report.mode == "provisional_launch_execute"
            assert exec_report.scanned == 2
            assert exec_report.eligible_v3 == 1
            assert exec_report.eligible_v36 == 1
            assert exec_report.integrity_errors == 0
            assert exec_report.failures == 0

            async with session_factory() as session:
                rows = list((await session.scalars(select(ScoringResultRecord))).all())
                assert len(rows) == 2
                assert {r.engine_version for r in rows} == {"v1.0.0", "v2.0.0"}
                prods = list((await session.scalars(select(Product))).all())
                assert all(p.current_scoring_result_id is not None for p in prods)

            # 4. Repeat execution is completely idempotent
            repeat_report = await backfill.run(execute=True, provisional_launch=True)
            assert repeat_report.scanned == 2
            assert repeat_report.skipped_already_scored == 2
            assert repeat_report.eligible_v3 == 0
            assert repeat_report.eligible_v36 == 0
        finally:
            await backfill.aclose()


async def test_scoring_backfill_upgrades_legacy_v3_product_to_v36_and_v2() -> None:
    """--upgrade-v3-from-off replaces legacy v3 source records and persists v2.0.0 score."""
    async with _isolated_backfill_db() as (session_factory, _db_url):
        lock_registry = KeyedLockRegistry(max_entries=16)

        def _handler_v3(_req: httpx.Request) -> httpx.Response:
            return httpx.Response(200, content=_v3_scoreable_bytes("3017620422003"))

        def _handler_v36(_req: httpx.Request) -> httpx.Response:
            return httpx.Response(200, content=_v36_scoreable_bytes("3017620422003"))

        seed_client = _make_off_client(_handler_v3, v36_enabled=False)
        upgrade_client = _make_off_client(_handler_v36, v36_enabled=True)
        try:
            seed_svc = ProductLookupService(
                session_factory=session_factory,
                off_client=seed_client,
                lock_registry=lock_registry,
                scoring_compute_enabled=False,
                scoring_public_exposure_enabled=False,
            )
            await seed_svc.lookup("3017620422003")

            upgrade_lookup = ProductLookupService(
                session_factory=session_factory,
                off_client=upgrade_client,
                lock_registry=lock_registry,
                scoring_compute_enabled=True,
                scoring_public_exposure_enabled=False,
                v36_scoring_engine_version="v2.0.0",
            )
            backfill = ScoringBackfillService(
                session_factory=session_factory,
                lookup_service=upgrade_lookup,
            )
            report = await backfill.run(
                execute=True,
                provisional_launch=True,
                upgrade_v3_from_off=True,
            )
            assert report.scanned == 1
            assert report.eligible_v3 == 1
            assert report.upgraded_v3_to_v36 == 1
            assert report.scored_point == 1
            assert report.integrity_errors == 0
            assert report.failures == 0

            async with session_factory() as session:
                src = await session.scalar(select(ProductSourceRecord))
                rec = await session.scalar(select(ScoringResultRecord))
                assert src is not None and src.source_api_version == "v3.6"
                assert rec is not None and rec.engine_version == "v2.0.0"
                assert rec.policy_status == "provisional_launch"
                assert rec.category_id == "provisional_staple_solids_100g"
        finally:
            await seed_client.aclose()
            await upgrade_client.aclose()


async def test_scoring_backfill_isolates_integrity_errors_and_cli_gates(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async with _isolated_backfill_db() as (session_factory, temp_url):
        lock_registry = KeyedLockRegistry(max_entries=32)

        def _handler_v36(request: httpx.Request) -> httpx.Response:
            code = "3017620422003" if "3017620422003" in str(request.url) else "3228857000166"
            return httpx.Response(200, content=_v36_scoreable_bytes(code))

        client = _make_off_client(_handler_v36, v36_enabled=True)
        try:
            svc = ProductLookupService(
                session_factory=session_factory,
                off_client=client,
                lock_registry=lock_registry,
                scoring_compute_enabled=False,
                scoring_public_exposure_enabled=False,
            )
            await svc.lookup("3017620422003")
            await svc.lookup("3228857000166")
        finally:
            await client.aclose()

        # Corrupt observation_set_hash on one product and invalidate a separate non-food entry
        async with session_factory() as session, session.begin():
            bad_prod = await session.scalar(
                select(Product).where(Product.gtin14 == "03017620422003")
            )
            assert bad_prod is not None
            bad_src = await session.scalar(
                select(ProductSourceRecord).where(ProductSourceRecord.product_id == bad_prod.id)
            )
            assert bad_src is not None
            bad_src.observation_set_hash = "0" * 64

            inactive_prod = Product(
                gtin14="00012345678905",
                barcode="0012345678905",
                product_type="food",
            )
            session.add(inactive_prod)
            await session.flush()
            session.add(
                ProductSourceRecord(
                    product_id=inactive_prod.id,
                    source_name="open_food_facts",
                    source_product_id="0012345678905",
                    source_api_version="v3.6",
                    source_status="invalidated_non_food",
                    retrieved_at=bad_src.retrieved_at,
                    normalized_at=bad_src.normalized_at,
                    expires_at=bad_src.expires_at,
                    last_refresh_status="non_food",
                    raw_payload={},
                )
            )

        # CLI blocks --execute even with --confirm-stage5-approved when Stage 5 gate is False
        monkeypatch.setattr("app.cli.scoring_backfill.async_session_factory", session_factory)
        assert await run_cli_async(["--execute", "--confirm-stage5-approved"]) == 2

        # Once Stage 5 gate is unlocked in tests, missing operator ack still blocks --execute
        monkeypatch.setattr(
            "app.services.scoring_backfill.STAGE5_SCIENTIFIC_APPROVAL_GRANTED", True
        )
        monkeypatch.setattr("app.cli.scoring_backfill.STAGE5_SCIENTIFIC_APPROVAL_GRANTED", True)
        blocked_code = await run_cli_async(["--execute"])
        assert blocked_code == 2

        # Approved CLI run writes JSON report, commits valid product, isolates corrupted one -> exit 1
        report_file = tmp_path / "backfill_report.json"
        exec_code = await run_cli_async(
            [
                "--execute",
                "--confirm-stage5-approved",
                "--batch-size",
                "1",
                "--report-json",
                str(report_file),
            ]
        )
        assert exec_code == 1
        written = json.loads(report_file.read_text(encoding="utf-8"))
        assert written["scanned"] == 3
        assert written["skipped_inactive"] == 1
        assert written["integrity_errors"] == 1
        assert written["failures"] == 0
        assert written["errors"][0]["error_type"] == "ObservationIntegrityError"

        async with session_factory() as session:
            good_prod = await session.scalar(
                select(Product).where(Product.gtin14 == "03228857000166")
            )
            bad_prod_after = await session.scalar(
                select(Product).where(Product.gtin14 == "03017620422003")
            )
            assert good_prod is not None and good_prod.current_scoring_result_id is not None
            assert bad_prod_after is not None and bad_prod_after.current_scoring_result_id is None
            assert temp_url


async def test_scoring_backfill_respects_global_lock_order_without_deadlock(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Backfill acquires products FOR NO KEY UPDATE before product_source_records FOR UPDATE."""
    monkeypatch.setattr("app.services.scoring_backfill.STAGE5_SCIENTIFIC_APPROVAL_GRANTED", True)
    async with _isolated_backfill_db() as (session_factory, _db_url):
        lock_registry = KeyedLockRegistry(max_entries=16)
        client = _make_off_client(
            lambda _req: httpx.Response(200, content=_v36_scoreable_bytes("3017620422003")),
            v36_enabled=True,
        )
        try:
            svc = ProductLookupService(
                session_factory=session_factory,
                off_client=client,
                lock_registry=lock_registry,
                scoring_compute_enabled=False,
                scoring_public_exposure_enabled=False,
            )
            await svc.lookup("3017620422003")
        finally:
            await client.aclose()

        holder_acquired = asyncio.Event()
        release_holder = asyncio.Event()

        async def _concurrent_writer_holding_product_then_source() -> None:
            async with session_factory() as s1, s1.begin():
                prod = await s1.scalar(
                    select(Product)
                    .where(Product.gtin14 == "03017620422003")
                    .with_for_update(key_share=True)
                )
                assert prod is not None
                holder_acquired.set()
                await release_holder.wait()
                src = await s1.scalar(
                    select(ProductSourceRecord)
                    .where(ProductSourceRecord.product_id == prod.id)
                    .with_for_update()
                )
                assert src is not None

        holder_task = asyncio.create_task(_concurrent_writer_holding_product_then_source())
        await holder_acquired.wait()

        backfill = ScoringBackfillService(session_factory=session_factory)
        backfill_task = asyncio.create_task(
            backfill.run(execute=True, stage5_approved=True, gtin14_filter="03017620422003")
        )
        try:
            await asyncio.sleep(0.15)
            # Backfill must block on the same root lock order cleanly without deadlock
            assert not backfill_task.done()
            release_holder.set()
            await holder_task
            report = await backfill_task
            assert report.scanned == 1
            assert report.integrity_errors == 0
            assert report.failures == 0
        finally:
            release_holder.set()
            if not holder_task.done():
                await holder_task
            await backfill.aclose()


async def test_upgrade_scored_to_v2_preserves_legacy_history_and_advances_pointer() -> None:
    """Opt-in --upgrade-scored-to-v2 transitions legacy v1.1.0 products to v2.0.0 cleanly."""
    async with _isolated_backfill_db() as (session_factory, _db_url):
        client = _make_off_client(
            lambda _req: httpx.Response(200, content=_v36_scoreable_bytes("3017620422003")),
            v36_enabled=True,
        )
        try:
            svc_v11 = ProductLookupService(
                session_factory=session_factory,
                off_client=client,
                lock_registry=KeyedLockRegistry(max_entries=16),
                scoring_compute_enabled=True,
                scoring_public_exposure_enabled=True,
                v36_scoring_engine_version="v1.1.0",
            )
            legacy_res = await svc_v11.lookup("3017620422003")
            assert legacy_res.scoring is not None
            assert legacy_res.scoring.engine_version == "v1.1.0"
        finally:
            await client.aclose()

        svc_v2 = ProductLookupService(
            session_factory=session_factory,
            off_client=_make_off_client(lambda _req: httpx.Response(404), v36_enabled=True),
            lock_registry=KeyedLockRegistry(max_entries=16),
            scoring_compute_enabled=True,
            scoring_public_exposure_enabled=False,
            v36_scoring_engine_version="v2.0.0",
        )
        backfill = ScoringBackfillService(
            session_factory=session_factory,
            lookup_service=svc_v2,
        )
        try:
            # Default run still skips already-scored rows
            default_rep = await backfill.run(execute=True, provisional_launch=True)
            assert default_rep.skipped_already_scored == 1

            # Opt-in transition appends v2.0.0 row while retaining v1.1.0 history
            upgrade_rep = await backfill.run(
                execute=True,
                provisional_launch=True,
                upgrade_scored_to_v2=True,
            )
            assert upgrade_rep.scanned == 1
            assert upgrade_rep.eligible_v36 == 1
            assert upgrade_rep.scored_point == 1
            assert upgrade_rep.skipped_already_scored == 0

            # Second run skips because pointer now references v2.0.0
            repeat_rep = await backfill.run(
                execute=True,
                provisional_launch=True,
                upgrade_scored_to_v2=True,
            )
            assert repeat_rep.skipped_already_scored == 1
        finally:
            await backfill.aclose()
            await svc_v2._off_client.aclose()

        async with session_factory() as session:
            versions = list(
                (
                    await session.scalars(
                        select(ScoringResultRecord.engine_version).order_by(
                            ScoringResultRecord.computed_at.asc()
                        )
                    )
                ).all()
            )
            assert versions == ["v1.1.0", "v2.0.0"]
            prod = await session.scalar(
                select(Product)
                .where(Product.gtin14 == "03017620422003")
                .options(selectinload(Product.current_scoring_result))
            )
            assert prod is not None and prod.current_scoring_result is not None
            assert prod.current_scoring_result.engine_version == "v2.0.0"
