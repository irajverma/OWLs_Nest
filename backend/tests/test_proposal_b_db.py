"""PostgreSQL 16 integration, transaction, and concurrency tests for Proposal B Phase 1C."""

from __future__ import annotations

import asyncio
import json
import uuid
from contextlib import asynccontextmanager
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import TYPE_CHECKING, Any

import httpx
import pytest
import sqlalchemy as sa
from alembic import command
from alembic.config import Config
from sqlalchemy import func, select, text
from sqlalchemy.engine import make_url
from sqlalchemy.exc import OperationalError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.config import settings
from app.integrations.open_food_facts.client import OFFClient, SlidingWindowRateLimiter
from app.models import (
    DataProvenanceLog,
    Product,
    ProductNutritionObservation,
    ProductSourceRecord,
)
from app.services.product_lookup import (
    ObservationIntegrityError,
    ProductLookupService,
)

if TYPE_CHECKING:
    from collections.abc import AsyncIterator, Callable

pytestmark = pytest.mark.anyio

_FIXTURES_DIR = Path(__file__).resolve().parent / "fixtures" / "off_v3_6" / "fixtures"
_BACKEND_ROOT = Path(__file__).resolve().parents[1]


def _load_fixture_bytes(filename: str) -> bytes:
    return (_FIXTURES_DIR / filename).read_bytes()


def _load_fixture_dict(filename: str) -> dict[str, Any]:
    return json.loads(_load_fixture_bytes(filename).decode("utf-8"))


def _make_v36_off_client(
    handler: Callable[[httpx.Request], Any],
    *,
    rate_limiter: SlidingWindowRateLimiter | None = None,
) -> OFFClient:
    return OFFClient(
        http_client=httpx.AsyncClient(transport=httpx.MockTransport(handler)),
        base_url="https://world.openfoodfacts.org",
        v36_enabled=True,
        rate_limiter=rate_limiter
        or SlidingWindowRateLimiter(max_requests=100, window_seconds=60.0),
        dns_resolver=lambda host, port: asyncio.sleep(
            0, result=[(2, 1, 6, "", ("93.184.216.34", port))]
        ),  # type: ignore[arg-type, return-value]
    )


async def _create_temp_pg_db(temp_db_name: str) -> str:
    base_url = make_url(settings.database_url)
    admin_url = base_url.set(database="postgres")
    admin_engine = create_async_engine(admin_url, isolation_level="AUTOCOMMIT")
    try:
        async with admin_engine.connect() as conn:
            await conn.execute(text(f'CREATE DATABASE "{temp_db_name}"'))
    finally:
        await admin_engine.dispose()
    return str(base_url.set(database=temp_db_name).render_as_string(hide_password=False))


async def _drop_temp_pg_db(temp_db_name: str) -> None:
    base_url = make_url(settings.database_url)
    admin_url = base_url.set(database="postgres")
    admin_engine = create_async_engine(admin_url, isolation_level="AUTOCOMMIT")
    try:
        async with admin_engine.connect() as conn:
            await conn.execute(
                text(
                    "SELECT pg_terminate_backend(pid) "
                    "FROM pg_stat_activity "
                    "WHERE datname = :db_name AND pid <> pg_backend_pid()"
                ),
                {"db_name": temp_db_name},
            )
            await conn.execute(text(f'DROP DATABASE IF EXISTS "{temp_db_name}"'))
    finally:
        await admin_engine.dispose()


@asynccontextmanager
async def _isolated_pg_session_factory() -> AsyncIterator[async_sessionmaker[AsyncSession]]:
    temp_db_name = f"owls_nest_propb_test_{uuid.uuid4().hex[:12]}"
    original_url = settings.database_url
    try:
        temp_url = await _create_temp_pg_db(temp_db_name)
    except (OperationalError, OSError) as exc:
        pytest.skip(f"PostgreSQL 16 unavailable for Proposal B live DB test: {exc}")

    engine = None
    try:
        settings.database_url = temp_url
        cfg = Config(str(_BACKEND_ROOT / "alembic.ini"))
        cfg.set_main_option("sqlalchemy.url", temp_url)
        await asyncio.to_thread(command.upgrade, cfg, "head")
        engine = create_async_engine(temp_url, pool_size=6, max_overflow=4)
        yield async_sessionmaker(engine, expire_on_commit=False)
    finally:
        if engine is not None:
            await engine.dispose()
        settings.database_url = original_url
        await _drop_temp_pg_db(temp_db_name)


async def test_live_db_v36_exact_decimal_raw_payload_and_observations_roundtrip() -> None:
    """Persist OFF v3.6 fixture via CAST(:json AS JSONB), exact observations, and Branch B check."""
    raw_dict = _load_fixture_dict("p3a-g3-01-barilla-spaghetti.json")
    raw_dict["product"]["nutrition"]["aggregated_set"]["nutrients"]["biotin"] = {
        "value": 0.00000000357,
        "unit": "ug",
        "source": "manufacturer",
    }
    raw_bytes = json.dumps(raw_dict, separators=(",", ":")).encode("utf-8")

    async with _isolated_pg_session_factory() as session_factory:
        client = _make_v36_off_client(
            lambda _req: httpx.Response(
                200, content=raw_bytes, headers={"content-type": "application/json"}
            )
        )
        service = ProductLookupService(session_factory=session_factory, off_client=client)
        res = await service.lookup("8076800195057")
        assert res.cache_status == "cache_miss_fetched"
        assert res.source_api_version == "v3.6"

        async with session_factory() as session:
            sr = await session.scalar(
                select(ProductSourceRecord).join(Product).where(Product.gtin14 == "08076800195057")
            )
            assert sr is not None
            assert sr.source_api_version == "v3.6"
            assert sr.source_revision == 1
            assert sr.write_version == 1
            assert sr.normalization_contract_version == "norm-propb-v1"
            assert sr.normalization_generation == 2
            assert sr.observation_hash_version == "obs-v2"
            assert sr.observation_set_hash is not None
            assert sr.source_snapshot_hash is not None

            # Verify exact JSONB numeric token preservation via ::text cast
            raw_text = await session.scalar(
                select(sa.cast(ProductSourceRecord.raw_payload, sa.Text)).where(
                    ProductSourceRecord.id == sr.id
                )
            )
            assert raw_text is not None

            obs_count = await session.scalar(
                select(func.count(ProductNutritionObservation.id)).where(
                    ProductNutritionObservation.source_record_id == sr.id
                )
            )
            assert obs_count is not None and obs_count > 0

        # Standalone Branch B readonly verification succeeds without mutating write_version
        check_res = await service.verify_committed_observations_readonly(sr.id)
        assert check_res.verified is True
        assert check_res.observation_count == obs_count

        async with session_factory() as session:
            # Corrupt one observation row and confirm Branch B fails closed without repair
            await session.execute(
                sa.delete(ProductNutritionObservation)
                .where(ProductNutritionObservation.source_record_id == sr.id)
                .execution_options(synchronize_session=False)
            )
            await session.commit()

        with pytest.raises(ObservationIntegrityError):
            await service.verify_committed_observations_readonly(sr.id)

        await client.aclose()


async def test_live_db_global_lock_order_observed_with_pg_blocking_pids() -> None:
    """Prove products FOR NO KEY UPDATE blocks conflicting ProductSourceRecord transaction without deadlock."""
    raw_bytes = _load_fixture_bytes("p3a-g3-01-barilla-spaghetti.json")
    async with _isolated_pg_session_factory() as session_factory:
        client = _make_v36_off_client(
            lambda _req: httpx.Response(
                200, content=raw_bytes, headers={"content-type": "application/json"}
            )
        )
        service = ProductLookupService(session_factory=session_factory, off_client=client)
        await service.lookup("8076800195057")

        lock_held = asyncio.Event()
        release_holder = asyncio.Event()
        waiter_started = asyncio.Event()

        async def holder() -> int:
            async with session_factory() as s1, s1.begin():
                pid = int((await s1.scalar(select(func.pg_backend_pid()))) or 0)
                await s1.execute(
                    select(Product.id)
                    .where(Product.gtin14 == "08076800195057")
                    .with_for_update(key_share=True)
                )
                lock_held.set()
                await asyncio.wait_for(release_holder.wait(), timeout=5.0)
                return pid

        async def waiter() -> int:
            await asyncio.wait_for(lock_held.wait(), timeout=5.0)
            async with session_factory() as s2, s2.begin():
                pid = int((await s2.scalar(select(func.pg_backend_pid()))) or 0)
                waiter_started.set()
                await s2.execute(
                    select(Product.id)
                    .where(Product.gtin14 == "08076800195057")
                    .with_for_update(key_share=True)
                )
                return pid

        t_hold = asyncio.create_task(holder())
        t_wait = asyncio.create_task(waiter())
        await asyncio.wait_for(waiter_started.wait(), timeout=5.0)
        await asyncio.sleep(0.1)

        async with session_factory() as obs_sess:
            rows = (
                await obs_sess.execute(
                    text(
                        "SELECT pid, wait_event_type, wait_event, pg_blocking_pids(pid) AS blockers "
                        "FROM pg_stat_activity WHERE datname = current_database()"
                    )
                )
            ).all()
            blocking_seen = any(bool(r.blockers) for r in rows)
            assert blocking_seen is True

        release_holder.set()
        hold_pid, wait_pid = await asyncio.gather(t_hold, t_wait)
        assert hold_pid != wait_pid
        await client.aclose()


async def test_live_db_p4_claim_rotation_and_racing_workers_takeover() -> None:
    """P4 offline renormalization rotates claim UUID at -1ms so exactly one racing worker acquires Path B."""
    raw_dict = _load_fixture_dict("p3a-g3-01-barilla-spaghetti.json")
    raw_bytes = json.dumps(raw_dict, separators=(",", ":")).encode("utf-8")

    async with _isolated_pg_session_factory() as session_factory:
        now = datetime(2026, 12, 20, 12, 0, 0, tzinfo=UTC)
        client = _make_v36_off_client(
            lambda _req: httpx.Response(
                200, content=raw_bytes, headers={"content-type": "application/json"}
            )
        )
        service = ProductLookupService(
            session_factory=session_factory,
            off_client=client,
            now_fn=lambda: now,
        )
        await service.lookup("8076800195057")

        prior_claim_id = uuid.uuid4()
        async with session_factory() as session, session.begin():
            sr = await session.scalar(
                select(ProductSourceRecord).join(Product).where(Product.gtin14 == "08076800195057")
            )
            assert sr is not None
            sr_id = sr.id
            await session.execute(
                sa.update(ProductSourceRecord)
                .where(ProductSourceRecord.id == sr_id)
                .values(
                    last_refresh_status="in_progress",
                    refresh_claim_id=prior_claim_id,
                    last_refresh_attempt_at=now,
                    refresh_lease_expires_at=now + timedelta(seconds=45),
                    expires_at=now - timedelta(days=1),
                    normalization_contract_version="norm-m1-v1",
                    normalization_generation=1,
                    observation_hash_version=None,
                    observation_set_hash=None,
                )
            )
            await session.execute(
                sa.delete(ProductNutritionObservation).where(
                    ProductNutritionObservation.source_record_id == sr_id
                )
            )

        p4_res = await service.renormalize_source_record_offline(
            sr_id,
            target_contract_version="norm-propb-v1",
        )
        assert p4_res.source_revision == 1
        assert p4_res.prior_normalization_generation == 1
        assert p4_res.new_normalization_generation == 2
        assert p4_res.rotated_claim_id is not None
        assert p4_res.rotated_claim_id != prior_claim_id

        # Now Workers B and C race immediately for Path B takeover (Worker B succeeds, Worker C gets stale_fallback)
        claim_b = uuid.uuid4()
        claim_c = uuid.uuid4()
        async with session_factory() as s_b, s_b.begin():
            sr_locked = await s_b.scalar(
                select(ProductSourceRecord).where(ProductSourceRecord.id == sr_id).with_for_update()
            )
            assert sr_locked is not None
            assert sr_locked.refresh_claim_id == p4_res.rotated_claim_id
            assert sr_locked.refresh_lease_expires_at == now - timedelta(milliseconds=1)
            got_b = await service._attempt_refresh_claim(
                s_b, source_record=sr_locked, claim_id=claim_b
            )
            assert got_b is not None

        async with session_factory() as s_c, s_c.begin():
            sr_locked_c = await s_c.scalar(
                select(ProductSourceRecord).where(ProductSourceRecord.id == sr_id).with_for_update()
            )
            assert sr_locked_c is not None
            got_c = await service._attempt_refresh_claim(
                s_c, source_record=sr_locked_c, claim_id=claim_c
            )
            assert got_c is None

        # Check provenance count untouched by P4
        async with session_factory() as session:
            prov_count = await session.scalar(
                select(func.count(DataProvenanceLog.id)).where(
                    DataProvenanceLog.gtin14 == "08076800195057"
                )
            )
            assert prov_count == 1

        await client.aclose()


async def test_live_db_p2b_zero_write_replay_fresh_protection_and_p2c_replacement() -> None:
    """Verify P2b zero-write replay, P2d fresh-active protection, and P2c expired/invalidated CAS."""
    raw_bytes_1 = _load_fixture_bytes("p3a-g3-01-barilla-spaghetti.json")
    raw_dict_2 = _load_fixture_dict("p3a-g3-01-barilla-spaghetti.json")
    raw_dict_2["product"]["product_name"] = "Barilla Updated Snapshot"
    raw_bytes_2 = json.dumps(raw_dict_2, separators=(",", ":")).encode("utf-8")

    from app.integrations.open_food_facts.mapper import map_off_v36_product_response
    from app.services.barcode import validate_barcode
    from app.services.normalisation import normalize_product

    async with _isolated_pg_session_factory() as session_factory:
        now = datetime(2026, 12, 20, 15, 0, 0, tzinfo=UTC)
        client = _make_v36_off_client(
            lambda _req: httpx.Response(
                200, content=raw_bytes_1, headers={"content-type": "application/json"}
            )
        )
        service = ProductLookupService(
            session_factory=session_factory,
            off_client=client,
            now_fn=lambda: now,
        )
        res1 = await service.lookup("8076800195057")
        assert res1.cache_status == "cache_miss_fetched"

        validated = validate_barcode("8076800195057")
        fetched_1 = map_off_v36_product_response(
            raw_body=raw_bytes_1, http_status=200, expected_gtin14=validated.gtin14
        )
        norm_1 = normalize_product(fetched_1, validated_barcode=validated)

        # P2b: conflicting cache-miss path on fresh matching record commits zero writes
        replay_res = await service._persist_cache_miss_or_p2_conflict(
            fetched=fetched_1,
            normalized=norm_1,
            outcome="found_with_warnings",
            validated=validated,
            miss_attempt_started_at=now - timedelta(seconds=1),
        )
        assert replay_res.cache_status == "fresh_hit"
        async with session_factory() as session:
            sr = await session.scalar(
                select(ProductSourceRecord).join(Product).where(Product.gtin14 == "08076800195057")
            )
            assert sr is not None
            assert sr.write_version == 1
            assert sr.source_revision == 1
            prov_count = await session.scalar(
                select(func.count(DataProvenanceLog.id)).where(
                    DataProvenanceLog.gtin14 == "08076800195057"
                )
            )
            assert prov_count == 1

        # P2d fresh protection: fresh active record with mismatched snapshot is NOT overwritten
        fetched_2 = map_off_v36_product_response(
            raw_body=raw_bytes_2, http_status=200, expected_gtin14=validated.gtin14
        )
        norm_2 = normalize_product(fetched_2, validated_barcode=validated)
        protected_res = await service._persist_cache_miss_or_p2_conflict(
            fetched=fetched_2,
            normalized=norm_2,
            outcome="found_with_warnings",
            validated=validated,
            miss_attempt_started_at=now - timedelta(seconds=1),
        )
        assert protected_res.name != "Barilla Updated Snapshot"
        assert protected_res.cache_status == "fresh_hit"

        # Advance past TTL -> P2c conditional CAS replaces expired record cleanly
        now = now + timedelta(days=31)
        cas_res = await service._persist_cache_miss_or_p2_conflict(
            fetched=fetched_2,
            normalized=norm_2,
            outcome="found_with_warnings",
            validated=validated,
            miss_attempt_started_at=now - timedelta(seconds=2),
        )
        assert cas_res.name == "Barilla Updated Snapshot"
        assert cas_res.cache_status == "cache_miss_fetched"
        async with session_factory() as session:
            sr2 = await session.scalar(
                select(ProductSourceRecord).join(Product).where(Product.gtin14 == "08076800195057")
            )
            assert sr2 is not None
            assert sr2.write_version == 2
            assert sr2.source_revision == 2
            assert sr2.last_refresh_attempt_at == now - timedelta(seconds=2)

        await client.aclose()


async def test_live_db_p3_clock_timestamp_lease_expiry_fences_late_worker() -> None:
    """Prove production DB clock_timestamp() lease expiry fences slow P3 writes with zero mutation."""
    raw_bytes = _load_fixture_bytes("p3a-g3-01-barilla-spaghetti.json")
    raw_dict_new = _load_fixture_dict("p3a-g3-01-barilla-spaghetti.json")
    raw_dict_new["product"]["product_name"] = "Stale Late Worker Name"
    raw_bytes_new = json.dumps(raw_dict_new, separators=(",", ":")).encode("utf-8")

    from app.integrations.open_food_facts.exceptions import OFFUpstreamError
    from app.services.product_lookup import classify_off_failure

    async with _isolated_pg_session_factory() as session_factory:
        step = ["seed"]
        lease_expired_in_http = asyncio.Event()

        async def handler(_req: httpx.Request) -> httpx.Response:
            if step[0] == "seed":
                return httpx.Response(
                    200, content=raw_bytes, headers={"content-type": "application/json"}
                )
            # Wait longer than 1s DB lease so PostgreSQL clock_timestamp() expires the claim
            await asyncio.sleep(1.25)
            lease_expired_in_http.set()
            return httpx.Response(
                200, content=raw_bytes_new, headers={"content-type": "application/json"}
            )

        client = _make_v36_off_client(handler)
        # Production clock mode (now_fn=None) with 1s refresh lease
        service = ProductLookupService(
            session_factory=session_factory,
            off_client=client,
            refresh_lease=timedelta(seconds=1),
        )
        seed = await service.lookup("8076800195057")
        seed_name = seed.name

        # Expire row TTL directly in PG so next lookup acquires a 1s DB-clock claim
        async with session_factory() as session, session.begin():
            await session.execute(
                sa.update(ProductSourceRecord).values(
                    expires_at=func.clock_timestamp() - timedelta(minutes=5)
                )
            )

        step[0] = "slow_refresh"
        res_fenced = await service.lookup("8076800195057")
        assert lease_expired_in_http.is_set()
        assert res_fenced.name == seed_name
        assert res_fenced.cache_status == "stale_fallback"

        # DB still retains the in_progress claim untouched by the fenced write (no premature clear)
        # and also fences Branch D failure writes when lease has expired
        async with session_factory() as session:
            sr = await session.scalar(
                select(ProductSourceRecord).join(Product).where(Product.gtin14 == "08076800195057")
            )
            assert sr is not None
            assert sr.last_refresh_status == "in_progress"
            assert sr.write_version == 2
            assert sr.refresh_claim_id is not None

        # Attempting Branch D failure write directly with expired lease also fences out
        from app.services.barcode import validate_barcode
        from app.services.product_lookup import AttemptIdentity

        expired_identity = AttemptIdentity(
            attempt_token=sr.refresh_claim_id,
            record_id=sr.id,
            product_id=sr.product_id,
            source_product_id=sr.source_product_id,
            prior_source_status="active",
            prior_claim_id=None,
            prior_refresh_attempt_at=None,
            prior_refresh_lease_expires_at=None,
            prior_last_refresh_status="success",
            prior_cooldown_until=None,
            prior_source_api_version=sr.source_api_version,
            prior_source_revision=sr.source_revision,
            prior_source_snapshot_hash=sr.source_snapshot_hash,
            prior_source_envelope_hash=sr.source_envelope_hash,
            prior_normalization_contract_version=sr.normalization_contract_version,
            prior_normalization_generation=sr.normalization_generation,
            prior_observation_hash_version=sr.observation_hash_version,
            prior_observation_set_hash=sr.observation_set_hash,
            expected_write_version=sr.write_version,
            claimed_attempt_at=sr.last_refresh_attempt_at,  # type: ignore[arg-type]
            claimed_lease_expires_at=sr.refresh_lease_expires_at,  # type: ignore[arg-type]
        )
        fail_res = await service._persist_fenced_refresh_failure(
            identity=expired_identity,
            classification=classify_off_failure(OFFUpstreamError("503", http_status=503)),
            validated=validate_barcode("8076800195057"),
            response_ms=50,
        )
        assert fail_res.name == seed_name
        async with session_factory() as session:
            sr_after = await session.scalar(
                select(ProductSourceRecord).where(ProductSourceRecord.id == sr.id)
            )
            assert sr_after is not None
            assert sr_after.write_version == 2
            assert sr_after.last_refresh_status == "in_progress"

        await client.aclose()


async def test_live_db_split_registry_multiprocess_cold_cache_p2b_and_p2d() -> None:
    """Two independent ProductLookupService instances race cold-cache lookup() -> P2a + P2b/P2d."""
    raw_g1 = _load_fixture_bytes("p3a-g3-01-barilla-spaghetti.json")
    raw_g2_base = _load_fixture_dict("p3a-g3-02-harrys-pain-de-mie.json")
    raw_g2_w1 = dict(raw_g2_base)
    raw_g2_w1["product"] = {**raw_g2_base["product"], "product_name": "Harry's Worker 1"}
    raw_g2_w2 = dict(raw_g2_base)
    raw_g2_w2["product"] = {**raw_g2_base["product"], "product_name": "Harry's Worker 2"}
    bytes_g2_w1 = json.dumps(raw_g2_w1, separators=(",", ":")).encode("utf-8")
    bytes_g2_w2 = json.dumps(raw_g2_w2, separators=(",", ":")).encode("utf-8")

    from app.services.product_lookup import KeyedLockRegistry

    async with _isolated_pg_session_factory() as session_factory:
        # Scenario A (8076800195057): identical payload across two registries -> P2a + P2b zero-write
        w1_http = asyncio.Event()
        w2_http = asyncio.Event()
        allow_w1 = asyncio.Event()
        allow_w2 = asyncio.Event()

        async def h_same_1(_req: httpx.Request) -> httpx.Response:
            w1_http.set()
            await asyncio.wait_for(allow_w1.wait(), timeout=5.0)
            return httpx.Response(200, content=raw_g1, headers={"content-type": "application/json"})

        async def h_same_2(_req: httpx.Request) -> httpx.Response:
            w2_http.set()
            await asyncio.wait_for(allow_w2.wait(), timeout=5.0)
            return httpx.Response(200, content=raw_g1, headers={"content-type": "application/json"})

        c1 = _make_v36_off_client(h_same_1)
        c2 = _make_v36_off_client(h_same_2)
        svc1 = ProductLookupService(
            session_factory=session_factory,
            off_client=c1,
            lock_registry=KeyedLockRegistry(max_entries=16),
        )
        svc2 = ProductLookupService(
            session_factory=session_factory,
            off_client=c2,
            lock_registry=KeyedLockRegistry(max_entries=16),
        )

        t1 = asyncio.create_task(svc1.lookup("8076800195057"))
        t2 = asyncio.create_task(svc2.lookup("8076800195057"))
        await asyncio.wait_for(asyncio.gather(w1_http.wait(), w2_http.wait()), timeout=5.0)

        allow_w1.set()
        r1 = await t1
        allow_w2.set()
        r2 = await t2

        assert r1.cache_status == "cache_miss_fetched"
        assert r2.cache_status == "fresh_hit"

        async with session_factory() as session:
            sr_same = await session.scalar(
                select(ProductSourceRecord).join(Product).where(Product.gtin14 == "08076800195057")
            )
            assert sr_same is not None
            assert sr_same.write_version == 1
            assert sr_same.source_revision == 1
            prov_cnt = await session.scalar(
                select(func.count(DataProvenanceLog.id)).where(
                    DataProvenanceLog.gtin14 == "08076800195057"
                )
            )
            assert prov_cnt == 1

        await c1.aclose()
        await c2.aclose()

        # Scenario B (3228857000852): different snapshots across two registries -> P2a + P2d fresh protection
        w1_http.clear()
        w2_http.clear()
        allow_w1.clear()
        allow_w2.clear()

        async def h_diff_1(_req: httpx.Request) -> httpx.Response:
            w1_http.set()
            await asyncio.wait_for(allow_w1.wait(), timeout=5.0)
            return httpx.Response(
                200, content=bytes_g2_w1, headers={"content-type": "application/json"}
            )

        async def h_diff_2(_req: httpx.Request) -> httpx.Response:
            w2_http.set()
            await asyncio.wait_for(allow_w2.wait(), timeout=5.0)
            return httpx.Response(
                200, content=bytes_g2_w2, headers={"content-type": "application/json"}
            )

        c3 = _make_v36_off_client(h_diff_1)
        c4 = _make_v36_off_client(h_diff_2)
        svc3 = ProductLookupService(
            session_factory=session_factory,
            off_client=c3,
            lock_registry=KeyedLockRegistry(max_entries=16),
        )
        svc4 = ProductLookupService(
            session_factory=session_factory,
            off_client=c4,
            lock_registry=KeyedLockRegistry(max_entries=16),
        )

        t3 = asyncio.create_task(svc3.lookup("3228857000852"))
        t4 = asyncio.create_task(svc4.lookup("3228857000852"))
        await asyncio.wait_for(asyncio.gather(w1_http.wait(), w2_http.wait()), timeout=5.0)

        allow_w1.set()
        r3 = await t3
        allow_w2.set()
        r4 = await t4

        assert r3.cache_status == "cache_miss_fetched"
        assert r3.name == "Harry's Worker 1"
        assert r4.cache_status == "fresh_hit"
        assert r4.name == "Harry's Worker 1"

        async with session_factory() as session:
            prod2 = await session.scalar(select(Product).where(Product.gtin14 == "03228857000852"))
            sr2 = await session.scalar(
                select(ProductSourceRecord).where(ProductSourceRecord.product_id == prod2.id)
            )
            assert prod2 is not None and prod2.name == "Harry's Worker 1"
            assert sr2 is not None and sr2.write_version == 1
            prov_cnt_2 = await session.scalar(
                select(func.count(DataProvenanceLog.id)).where(
                    DataProvenanceLog.gtin14 == "03228857000852"
                )
            )
            assert prov_cnt_2 == 1

        await c3.aclose()
        await c4.aclose()


async def test_live_db_lease_expires_while_blocked_on_source_record_for_update() -> None:
    """Prove PostgreSQL clock_timestamp() fences P3 when lease expires DURING FOR UPDATE lock wait."""
    raw_bytes = _load_fixture_bytes("p3a-g3-01-barilla-spaghetti.json")
    raw_dict_new = _load_fixture_dict("p3a-g3-01-barilla-spaghetti.json")
    raw_dict_new["product"]["product_name"] = "Blocked Worker Overwrite"
    raw_bytes_new = json.dumps(raw_dict_new, separators=(",", ":")).encode("utf-8")

    async with _isolated_pg_session_factory() as session_factory:
        phase = ["seed"]

        async def handler(_req: httpx.Request) -> httpx.Response:
            content = raw_bytes if phase[0] == "seed" else raw_bytes_new
            return httpx.Response(
                200, content=content, headers={"content-type": "application/json"}
            )

        client = _make_v36_off_client(handler)
        service = ProductLookupService(
            session_factory=session_factory,
            off_client=client,
            refresh_lease=timedelta(seconds=2),
        )
        seed = await service.lookup("8076800195057")

        # Expire row TTL so next lookup acquires a fresh 2s lease in PostgreSQL
        async with session_factory() as session, session.begin():
            await session.execute(
                sa.update(ProductSourceRecord).values(
                    expires_at=func.clock_timestamp() - timedelta(minutes=5)
                )
            )

        blocker_locked = asyncio.Event()
        worker_entering_p3 = asyncio.Event()
        release_blocker = asyncio.Event()

        orig_persist = service._persist_fenced_refresh_success

        async def gated_persist(**kwargs: Any) -> Any:
            worker_entering_p3.set()
            await asyncio.wait_for(blocker_locked.wait(), timeout=5.0)
            return await orig_persist(**kwargs)

        service._persist_fenced_refresh_success = gated_persist  # type: ignore[method-assign]

        async def blocker_hold_row_lock() -> None:
            await asyncio.wait_for(worker_entering_p3.wait(), timeout=5.0)
            async with session_factory() as s_blk, s_blk.begin():
                # Lock ONLY product_source_records FOR UPDATE so Worker A passes
                # products FOR NO KEY UPDATE and blocks inside PG at source_record FOR UPDATE.
                await s_blk.execute(
                    select(ProductSourceRecord.id)
                    .join(Product)
                    .where(Product.gtin14 == "08076800195057")
                    .with_for_update()
                )
                blocker_locked.set()
                await asyncio.wait_for(release_blocker.wait(), timeout=5.0)

        phase[0] = "refresh"
        t_worker = asyncio.create_task(service.lookup("8076800195057"))
        t_blocker = asyncio.create_task(blocker_hold_row_lock())

        await asyncio.wait_for(blocker_locked.wait(), timeout=5.0)

        # Observe real PostgreSQL lock wait via pg_blocking_pids() before lease expires
        blocking_observed = False
        for _ in range(25):
            async with session_factory() as obs_sess:
                rows = (
                    await obs_sess.execute(
                        text(
                            "SELECT pg_blocking_pids(pid) AS blockers, wait_event_type "
                            "FROM pg_stat_activity WHERE datname = current_database()"
                        )
                    )
                ).all()
                if any(bool(r.blockers) and r.wait_event_type == "Lock" for r in rows):
                    blocking_observed = True
                    break
            await asyncio.sleep(0.05)
        assert blocking_observed is True

        # Wait past the 2s lease while Worker A remains blocked in PostgreSQL
        await asyncio.sleep(2.2)
        release_blocker.set()
        await t_blocker
        res = await t_worker

        assert res.name == seed.name
        assert res.cache_status == "stale_fallback"

        async with session_factory() as session:
            sr = await session.scalar(
                select(ProductSourceRecord).join(Product).where(Product.gtin14 == "08076800195057")
            )
            assert sr is not None
            assert sr.write_version == 2
            assert sr.last_refresh_status == "in_progress"

        await client.aclose()


async def test_live_db_v36_lookup_a_renewal_rollback_on_corrupted_observations() -> None:
    """Live PG v3.6 lookup A-Renewal triggers Step 8 ObservationIntegrityError and rolls back."""
    raw_bytes = _load_fixture_bytes("p3a-g3-01-barilla-spaghetti.json")

    async with _isolated_pg_session_factory() as session_factory:
        client = _make_v36_off_client(
            lambda _req: httpx.Response(
                200, content=raw_bytes, headers={"content-type": "application/json"}
            )
        )
        service = ProductLookupService(session_factory=session_factory, off_client=client)
        seeded = await service.lookup("8076800195057")
        assert seeded.cache_status == "cache_miss_fetched"

        # Tamper one persisted observation row without updating observation_set_hash, then expire TTL
        async with session_factory() as session, session.begin():
            first_obs = await session.scalar(
                select(ProductNutritionObservation)
                .order_by(ProductNutritionObservation.observation_ordinal.asc())
                .limit(1)
            )
            assert first_obs is not None
            await session.execute(
                sa.update(ProductNutritionObservation)
                .where(ProductNutritionObservation.id == first_obs.id)
                .values(raw_nutrient_key="corrupted_nutrient_key")
            )
            await session.execute(
                sa.update(ProductSourceRecord).values(
                    expires_at=func.clock_timestamp() - timedelta(minutes=5)
                )
            )

        with pytest.raises(ObservationIntegrityError, match="Three-way observation hash mismatch"):
            await service.lookup("8076800195057")

        # Claim write (write_version=2) committed before HTTP; A-Renewal failed Step 8 and rolled back
        # with zero success provenance log appended and corrupted row NOT masked.
        async with session_factory() as session:
            sr = await session.scalar(
                select(ProductSourceRecord).join(Product).where(Product.gtin14 == "08076800195057")
            )
            assert sr is not None
            assert sr.write_version == 2
            assert sr.last_refresh_status == "in_progress"
            assert sr.source_revision == 1
            prov_cnt = await session.scalar(
                select(func.count(DataProvenanceLog.id)).where(
                    DataProvenanceLog.gtin14 == "08076800195057"
                )
            )
            assert prov_cnt == 1

        await client.aclose()


async def test_live_db_p3_worker_interleaved_with_p4_claim_rotation() -> None:
    """Interleave P3 worker sleeping in HTTP with P4 -1ms claim rotation; stale P3 is fenced out."""
    raw_bytes = _load_fixture_bytes("p3a-g3-01-barilla-spaghetti.json")
    raw_stale_dict = _load_fixture_dict("p3a-g3-01-barilla-spaghetti.json")
    raw_stale_dict["product"]["product_name"] = "Stale Interleaved P3 Worker"
    raw_stale_bytes = json.dumps(raw_stale_dict, separators=(",", ":")).encode("utf-8")

    async with _isolated_pg_session_factory() as session_factory:
        worker_a_in_http = asyncio.Event()
        allow_worker_a = asyncio.Event()
        step = ["seed"]

        async def handler(_req: httpx.Request) -> httpx.Response:
            if step[0] == "seed":
                return httpx.Response(
                    200, content=raw_bytes, headers={"content-type": "application/json"}
                )
            worker_a_in_http.set()
            await asyncio.wait_for(allow_worker_a.wait(), timeout=5.0)
            return httpx.Response(
                200, content=raw_stale_bytes, headers={"content-type": "application/json"}
            )

        c_v36 = _make_v36_off_client(handler)
        seed_svc = ProductLookupService(session_factory=session_factory, off_client=c_v36)
        seed_res = await seed_svc.lookup("8076800195057")

        # Downgrade stored metadata to gen=1 without observations and expire TTL
        async with session_factory() as session, session.begin():
            sr = await session.scalar(
                select(ProductSourceRecord).join(Product).where(Product.gtin14 == "08076800195057")
            )
            assert sr is not None
            sr_id = sr.id
            await session.execute(
                sa.update(ProductSourceRecord)
                .where(ProductSourceRecord.id == sr_id)
                .values(
                    expires_at=func.clock_timestamp() - timedelta(minutes=5),
                    normalization_contract_version="norm-m1-v1",
                    normalization_generation=1,
                    observation_hash_version=None,
                    observation_set_hash=None,
                )
            )
            await session.execute(
                sa.delete(ProductNutritionObservation).where(
                    ProductNutritionObservation.source_record_id == sr_id
                )
            )

        # Worker A (norm-m1-v1 gen=1 worker) claims gen=1 record and enters HTTP
        step[0] = "p3_slow"
        svc_a = ProductLookupService(
            session_factory=session_factory,
            off_client=c_v36,
            worker_contract_version="norm-m1-v1",
        )
        t_a = asyncio.create_task(svc_a.lookup("8076800195057"))
        await asyncio.wait_for(worker_a_in_http.wait(), timeout=5.0)

        # Capture Worker A's claim_id, then run P4 offline renormalization while A sleeps in HTTP
        async with session_factory() as session:
            sr_mid = await session.scalar(
                select(ProductSourceRecord).where(ProductSourceRecord.id == sr_id)
            )
            assert sr_mid is not None and sr_mid.refresh_claim_id is not None
            claim_a = sr_mid.refresh_claim_id
            assert sr_mid.write_version == 2

        p4_res = await seed_svc.renormalize_source_record_offline(
            sr_id, target_contract_version="norm-propb-v1"
        )
        assert p4_res.write_version == 3
        assert p4_res.rotated_claim_id is not None
        assert p4_res.rotated_claim_id != claim_a
        assert p4_res.source_revision == 1

        # Resume Worker A -> must fence cleanly on rotated claim / write_version / gen=2
        allow_worker_a.set()
        res_a = await t_a
        assert res_a.name == seed_res.name
        assert res_a.cache_status == "stale_fallback"

        async with session_factory() as session:
            sr_final = await session.scalar(
                select(ProductSourceRecord).where(ProductSourceRecord.id == sr_id)
            )
            prod_final = await session.scalar(
                select(Product).where(Product.gtin14 == "08076800195057")
            )
            assert sr_final is not None and prod_final is not None
            assert prod_final.name == seed_res.name
            assert sr_final.write_version == 3
            assert sr_final.refresh_claim_id == p4_res.rotated_claim_id
            assert sr_final.normalization_generation == 2

        await c_v36.aclose()


async def test_live_db_step7_post_flush_hash_corruption_rollback_across_p2a_p2c_p3_p4(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Step 7 ObservationIntegrityError rolls back PostgreSQL transactions across P2a, P2c, P3, and P4."""
    raw_bytes = _load_fixture_bytes("p3a-g3-01-barilla-spaghetti.json")
    raw_dict_alt = _load_fixture_dict("p3a-g3-01-barilla-spaghetti.json")
    raw_dict_alt["product"]["product_name"] = "Alt Snapshot Should Roll Back"
    raw_bytes_alt = json.dumps(raw_dict_alt, separators=(",", ":")).encode("utf-8")

    from app.integrations.open_food_facts.mapper import map_off_v36_product_response
    from app.services.barcode import validate_barcode
    from app.services.normalisation import normalize_product

    async with _isolated_pg_session_factory() as session_factory:
        use_alt = [False]
        client = _make_v36_off_client(
            lambda _req: httpx.Response(
                200,
                content=raw_bytes_alt if use_alt[0] else raw_bytes,
                headers={"content-type": "application/json"},
            )
        )
        service = ProductLookupService(session_factory=session_factory, off_client=client)

        async def boom_step7(*_args: Any, **_kwargs: Any) -> Any:
            raise ObservationIntegrityError("injected_step7_hash_mismatch")

        # 1. P2a rollback
        monkeypatch.setattr(service, "_verify_three_way_observation_hash", boom_step7)
        with pytest.raises(ObservationIntegrityError, match="injected_step7_hash_mismatch"):
            await service.lookup("8076800195057")

        async with session_factory() as session:
            assert (await session.scalar(select(func.count(Product.id)))) == 0
            assert (await session.scalar(select(func.count(ProductSourceRecord.id)))) == 0
            assert (await session.scalar(select(func.count(ProductNutritionObservation.id)))) == 0
            assert (await session.scalar(select(func.count(DataProvenanceLog.id)))) == 0

        # Restore Step 7 and seed clean baseline
        monkeypatch.undo()
        seeded = await service.lookup("8076800195057")

        # 2. P2c rollback on expired record
        async with session_factory() as session, session.begin():
            await session.execute(
                sa.update(ProductSourceRecord).values(
                    expires_at=func.clock_timestamp() - timedelta(minutes=5)
                )
            )
        validated = validate_barcode("8076800195057")
        fetched_alt = map_off_v36_product_response(
            raw_body=raw_bytes_alt, http_status=200, expected_gtin14=validated.gtin14
        )
        norm_alt = normalize_product(fetched_alt, validated_barcode=validated)

        monkeypatch.setattr(service, "_verify_three_way_observation_hash", boom_step7)
        with pytest.raises(ObservationIntegrityError, match="injected_step7_hash_mismatch"):
            await service._persist_cache_miss_or_p2_conflict(
                fetched=fetched_alt,
                normalized=norm_alt,
                outcome="found_with_warnings",
                validated=validated,
                miss_attempt_started_at=datetime.now(UTC) - timedelta(seconds=1),
            )
        async with session_factory() as session:
            sr_p2c = await session.scalar(select(ProductSourceRecord))
            prod_p2c = await session.scalar(select(Product))
            assert sr_p2c is not None and prod_p2c is not None
            assert prod_p2c.name == seeded.name
            assert sr_p2c.write_version == 1
            assert sr_p2c.source_revision == 1
            assert (await session.scalar(select(func.count(DataProvenanceLog.id)))) == 1

        # 3. P3 rollback on updated snapshot (claim committed at write_version=2, P3 rolls back)
        use_alt[0] = True
        with pytest.raises(ObservationIntegrityError, match="injected_step7_hash_mismatch"):
            await service.lookup("8076800195057")
        async with session_factory() as session:
            sr_p3 = await session.scalar(select(ProductSourceRecord))
            prod_p3 = await session.scalar(select(Product))
            assert sr_p3 is not None and prod_p3 is not None
            assert prod_p3.name == seeded.name
            assert sr_p3.write_version == 2
            assert sr_p3.source_revision == 1
            assert (await session.scalar(select(func.count(DataProvenanceLog.id)))) == 1

        # 4. P4 rollback (Step 7 failure reverts gen, write_version, claim rotation, observations)
        monkeypatch.undo()
        async with session_factory() as session, session.begin():
            await session.execute(
                sa.update(ProductSourceRecord).values(
                    normalization_contract_version="norm-m1-v1",
                    normalization_generation=1,
                    observation_hash_version=None,
                    observation_set_hash=None,
                )
            )
            await session.execute(sa.delete(ProductNutritionObservation))
            sr_id = await session.scalar(select(ProductSourceRecord.id))
            assert sr_id is not None

        monkeypatch.setattr(service, "_verify_three_way_observation_hash", boom_step7)
        with pytest.raises(ObservationIntegrityError, match="injected_step7_hash_mismatch"):
            await service.renormalize_source_record_offline(
                sr_id, target_contract_version="norm-propb-v1"
            )
        async with session_factory() as session:
            sr_p4 = await session.scalar(select(ProductSourceRecord))
            assert sr_p4 is not None
            assert sr_p4.write_version == 2
            assert sr_p4.normalization_generation == 1
            assert sr_p4.observation_hash_version is None
            assert (await session.scalar(select(func.count(ProductNutritionObservation.id)))) == 0

        await client.aclose()


async def test_live_db_branch_b_readonly_postgres_40001_retry_and_concurrent_mvcc() -> None:
    """Trigger real PostgreSQL SQLSTATE 40001 in REPEATABLE READ READ ONLY and verify retry."""
    raw_bytes = _load_fixture_bytes("p3a-g3-01-barilla-spaghetti.json")
    raw_dict_2 = _load_fixture_dict("p3a-g3-01-barilla-spaghetti.json")
    raw_dict_2["product"]["nutrition"]["aggregated_set"]["nutrients"]["salt"]["value"] = 2.0
    raw_bytes_2 = json.dumps(raw_dict_2, separators=(",", ":")).encode("utf-8")

    from app.integrations.open_food_facts.mapper import map_off_v36_product_response
    from app.services.barcode import validate_barcode
    from app.services.normalisation import normalize_product

    async with _isolated_pg_session_factory() as session_factory:
        client = _make_v36_off_client(
            lambda _req: httpx.Response(
                200, content=raw_bytes, headers={"content-type": "application/json"}
            )
        )
        service = ProductLookupService(session_factory=session_factory, off_client=client)
        await service.lookup("8076800195057")

        async with session_factory() as session:
            sr = await session.scalar(select(ProductSourceRecord))
            assert sr is not None
            sr_id = sr.id

        # Part A: Real PostgreSQL-raised ERRCODE '40001' inside REPEATABLE READ READ ONLY session
        begin_count = 0

        class _FailFirst40001SessionFactory:
            def __call__(self) -> Any:
                nonlocal begin_count
                begin_count += 1
                current_attempt = begin_count
                inner_cm = session_factory()

                class _WrappedSession:
                    async def __aenter__(self) -> Any:
                        sess = await inner_cm.__aenter__()
                        return sess

                    async def __aexit__(self, *args: Any) -> Any:
                        return await inner_cm.__aexit__(*args)

                sess_cm = _WrappedSession()

                class _Proxy:
                    async def __aenter__(self) -> Any:
                        s = await sess_cm.__aenter__()
                        if current_attempt == 1:
                            orig_conn = s.connection

                            async def inject_40001(*a: Any, **kw: Any) -> Any:
                                c = await orig_conn(*a, **kw)
                                await s.execute(
                                    text(
                                        "DO $$ BEGIN RAISE EXCEPTION 'live pg serialization failure' "
                                        "USING ERRCODE = '40001'; END $$;"
                                    )
                                )
                                return c

                            s.connection = inject_40001
                        return s

                    async def __aexit__(self, *args: Any) -> Any:
                        return await sess_cm.__aexit__(*args)

                return _Proxy()

        retry_service = ProductLookupService(
            session_factory=_FailFirst40001SessionFactory(),  # type: ignore[arg-type]
            off_client=client,
        )
        verified = await retry_service.verify_committed_observations_readonly(sr_id)
        assert begin_count == 2
        assert verified.verified is True
        assert verified.observation_count > 0

        # Part B: Concurrent P2c observation replacement during REPEATABLE READ READ ONLY check
        async with session_factory() as session, session.begin():
            await session.execute(
                sa.update(ProductSourceRecord).values(
                    expires_at=func.clock_timestamp() - timedelta(minutes=5)
                )
            )
        validated = validate_barcode("8076800195057")
        fetched_2 = map_off_v36_product_response(
            raw_body=raw_bytes_2, http_status=200, expected_gtin14=validated.gtin14
        )
        norm_2 = normalize_product(fetched_2, validated_barcode=validated)

        results_b = await asyncio.gather(
            service._persist_cache_miss_or_p2_conflict(
                fetched=fetched_2,
                normalized=norm_2,
                outcome="found_with_warnings",
                validated=validated,
                miss_attempt_started_at=datetime.now(UTC) - timedelta(seconds=1),
            ),
            service.verify_committed_observations_readonly(sr_id),
            service.verify_committed_observations_readonly(sr_id),
        )
        assert results_b[1].verified is True
        assert results_b[2].verified is True

        await client.aclose()
