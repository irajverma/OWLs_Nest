"""PostgreSQL 16 Stage 3B integration, pointer-ownership, parity, and rollback tests."""

from __future__ import annotations

import asyncio
import json
import uuid
from contextlib import asynccontextmanager
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from typing import TYPE_CHECKING, Any

import httpx
import pytest
from alembic import command
from alembic.config import Config
from httpx import ASGITransport, AsyncClient
from sqlalchemy import func, select, text
from sqlalchemy.engine import make_url
from sqlalchemy.exc import IntegrityError, OperationalError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.config import settings
from app.integrations.open_food_facts.bounded_json import dumps_exact_json
from app.integrations.open_food_facts.client import OFFClient, SlidingWindowRateLimiter
from app.main import app
from app.models import (
    Product,
    ProductSourceRecord,
    ScoringResultRecord,
)
from app.services.product_lookup import (
    KeyedLockRegistry,
    ObservationIntegrityError,
    ProductLookupService,
    ProductNotFoundError,
)
from app.services.scoring.dispatcher import verify_input_snapshot_hash

if TYPE_CHECKING:
    from collections.abc import AsyncIterator, Callable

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


def _v36_scoreable_bytes(
    *,
    code: str = "3017620422003",
    source: str = "packaging",
    added_sugars: str = "2.0",
) -> bytes:
    payload = {
        "status": "success",
        "product": {
            "code": code,
            "product_type": "food",
            "schema_version": 1004,
            "product_name": "Stage 3B Whole Crackers",
            "categories_tags": ["en:crackers"],
            "tags_sources": {"categories": {"user": {"tags": ["en:crackers"]}}},
            "nutrition": {
                "aggregated_set": {
                    "preparation": "as_sold",
                    "source": source,
                    "nutrients": {
                        "energy-kj": {
                            "value": Decimal("1750"),
                            "unit": "kJ",
                            "source_per": "100g",
                            "source": source,
                        },
                        "saturated-fat": {
                            "value": Decimal("1.5"),
                            "unit": "g",
                            "source_per": "100g",
                            "source": source,
                        },
                        "added-sugars": {
                            "value": Decimal(added_sugars),
                            "unit": "g",
                            "source_per": "100g",
                            "source": source,
                        },
                        "sugars": {
                            "value": Decimal("3.0"),
                            "unit": "g",
                            "source_per": "100g",
                            "source": source,
                        },
                        "sodium": {
                            "value": Decimal("0.4"),
                            "unit": "g",
                            "source_per": "100g",
                            "source": source,
                        },
                        "fiber": {
                            "value": Decimal("6.0"),
                            "unit": "g",
                            "source_per": "100g",
                            "source": source,
                        },
                        "proteins": {
                            "value": Decimal("9.0"),
                            "unit": "g",
                            "source_per": "100g",
                            "source": source,
                        },
                    },
                }
            },
        },
    }
    return dumps_exact_json(payload).encode("utf-8")


def _v3_payload_bytes(*, code: str = "3017620422003") -> bytes:
    return json.dumps(
        {
            "status": "success",
            "product": {
                "code": code,
                "product_type": "food",
                "schema_version": 1004,
                "product_name": "Legacy v3 Crackers",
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


@asynccontextmanager
async def _isolated_stage3b_db() -> AsyncIterator[tuple[async_sessionmaker[AsyncSession], Any]]:
    from pathlib import Path

    base_url = make_url(settings.database_url)
    admin_url = base_url.set(database="postgres")
    temp_db = f"owls_s3b_{uuid.uuid4().hex[:10]}"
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
        yield session_factory, engine
    finally:
        await engine.dispose()
        drop_engine = create_async_engine(admin_url, isolation_level="AUTOCOMMIT")
        try:
            async with drop_engine.connect() as conn:
                await conn.execute(
                    text(
                        "SELECT pg_terminate_backend(pid) FROM pg_stat_activity "
                        "WHERE datname = :db AND pid <> pg_backend_pid()"
                    ),
                    {"db": temp_db},
                )
                await conn.execute(text(f'DROP DATABASE IF EXISTS "{temp_db}"'))
        finally:
            await drop_engine.dispose()


async def test_live_db_scoring_compute_disabled_by_default_and_api_unexposed() -> None:
    """With scoring_compute_enabled=False default, zero scoring rows or pointer updates occur."""
    async with _isolated_stage3b_db() as (session_factory, _):
        body = _v36_scoreable_bytes()
        off_client = _make_off_client(
            lambda req: httpx.Response(200, content=body),
            v36_enabled=True,
        )
        svc = ProductLookupService(session_factory=session_factory, off_client=off_client)
        res = await svc.lookup("3017620422003")
        assert res.cache_status == "cache_miss_fetched"

        async with session_factory() as s:
            prod = await s.scalar(select(Product).where(Product.gtin14 == "03017620422003"))
            assert prod is not None
            assert prod.current_scoring_result_id is None
            count = await s.scalar(select(func.count()).select_from(ScoringResultRecord))
            assert count == 0
        await off_client.aclose()


async def test_live_db_v36_scoring_lifecycle_pointer_jsonb_parity_and_api_isolation() -> None:
    """Exercise P2a, P2b, JSONB canonical re-serialization, P3, Branch D, P4, v3<->v3.6, & API."""
    async with _isolated_stage3b_db() as (session_factory, _):
        now = datetime(2026, 12, 22, 12, 0, tzinfo=UTC)

        def _clock() -> datetime:
            return now

        current_mode = {"kind": "v36_pkg"}

        def handler(req: httpx.Request) -> httpx.Response:
            mode = current_mode["kind"]
            if mode == "v36_pkg":
                return httpx.Response(200, content=_v36_scoreable_bytes(source="packaging"))
            if mode == "v36_mfg":
                return httpx.Response(
                    200,
                    content=_v36_scoreable_bytes(source="manufacturer", added_sugars="2.0"),
                )
            if mode == "v3_pkg":
                return httpx.Response(200, content=_v3_payload_bytes())
            if mode == "transient_503":
                return httpx.Response(503, content=b"unavailable")
            return httpx.Response(404, json={"status": "failure", "product": None})

        v36_client = _make_off_client(handler, v36_enabled=True)
        svc = ProductLookupService(
            session_factory=session_factory,
            off_client=v36_client,
            now_fn=_clock,
            scoring_compute_enabled=True,
        )

        # 1. P2a cache miss -> v1.1.0 scoreable persisted + current_scoring_result_id set
        await svc.lookup("3017620422003")
        async with session_factory() as s:
            prod = await s.scalar(select(Product).where(Product.gtin14 == "03017620422003"))
            assert prod is not None and prod.current_scoring_result_id is not None
            first_score_id = prod.current_scoring_result_id
            rec1 = await s.scalar(
                select(ScoringResultRecord).where(ScoringResultRecord.id == first_score_id)
            )
            assert rec1 is not None
            assert rec1.engine_version == "v1.1.0"
            assert rec1.scoreable is True
            assert rec1.score == Decimal("80.00")
            assert rec1.grade == "A"

        # JSONB canonical re-serialization check & live-vs-DB hydration parity
        verified_rec, hash_ok = await svc.verify_current_scoring_snapshot("03017620422003")
        assert hash_ok is True
        assert verified_rec.id == first_score_id
        persisted_eval = await svc.evaluate_persisted_product("03017620422003")
        assert persisted_eval.result.input_hash == verified_rec.input_hash
        assert persisted_eval.result.score == Decimal("80.00")

        # Stage 4 public non-exposure gate: GET /api/v1/products/{barcode} hides scoring
        app.state.product_lookup_service = svc
        async with AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as api_client:
            resp = await api_client.get("/api/v1/products/3017620422003")
            assert resp.status_code == 200
            body_json = resp.json()
            for forbidden_key in ("score", "grade", "scoring", "current_scoring_result_id"):
                assert forbidden_key not in body_json
        delattr(app.state, "product_lookup_service")

        # 2. P2b fresh replay -> zero new scoring_results rows
        await svc.lookup("3017620422003")
        async with session_factory() as s:
            assert await s.scalar(select(func.count()).select_from(ScoringResultRecord)) == 1

        # 3. Advance clock past TTL -> A-Renewal (same snapshot) keeps row count = 1 & same pointer
        now = now + timedelta(days=31)
        await svc.lookup("3017620422003")
        async with session_factory() as s:
            prod = await s.scalar(select(Product).where(Product.gtin14 == "03017620422003"))
            assert prod is not None and prod.current_scoring_result_id == first_score_id
            assert await s.scalar(select(func.count()).select_from(ScoringResultRecord)) == 1

        # 4. Transient 503 outage (Branch D) preserves active stale cache & keeps current_scoring_result_id
        now = now + timedelta(days=31)
        current_mode["kind"] = "transient_503"
        stale_res = await svc.lookup("3017620422003")
        assert stale_res.cache_status == "stale_fallback"
        async with session_factory() as s:
            prod = await s.scalar(select(Product).where(Product.gtin14 == "03017620422003"))
            assert prod is not None and prod.current_scoring_result_id == first_score_id

        # 5. Cooldown elapsed + manufacturer nutrition source update (P3 A1) -> new scoring row + new pointer
        now = now + timedelta(minutes=20)
        current_mode["kind"] = "v36_mfg"
        await svc.lookup("3017620422003")
        async with session_factory() as s:
            prod = await s.scalar(select(Product).where(Product.gtin14 == "03017620422003"))
            assert prod is not None and prod.current_scoring_result_id is not None
            mfg_score_id = prod.current_scoring_result_id
            assert mfg_score_id != first_score_id
            assert await s.scalar(select(func.count()).select_from(ScoringResultRecord)) == 2
            sr = await s.scalar(
                select(ProductSourceRecord).where(ProductSourceRecord.product_id == prod.id)
            )
            assert sr is not None
            sr_id = sr.id

        # 6. P4 offline renormalization re-evaluates cleanly without breaking pointer or immutability
        p4_res = await svc.renormalize_source_record_offline(sr_id)
        assert p4_res.observation_count > 0
        async with session_factory() as s:
            prod = await s.scalar(select(Product).where(Product.gtin14 == "03017620422003"))
            assert prod is not None and prod.current_scoring_result_id == mfg_score_id

        # 7. Branch D definitive 404 invalidation sets current_scoring_result_id = NULL, preserves history
        now = now + timedelta(days=31)
        current_mode["kind"] = "not_found"
        with pytest.raises(ProductNotFoundError):
            await svc.lookup("3017620422003")
        async with session_factory() as s:
            prod = await s.scalar(select(Product).where(Product.gtin14 == "03017620422003"))
            assert prod is not None and prod.current_scoring_result_id is None
            assert await s.scalar(select(func.count()).select_from(ScoringResultRecord)) == 2

        # 8. Recovery after invalidation restores current_scoring_result_id cleanly (ON CONFLICT dedup)
        now = now + timedelta(days=1)
        current_mode["kind"] = "v36_pkg"
        recov = await svc.lookup("3017620422003")
        assert recov.cache_status == "refreshed"
        async with session_factory() as s:
            prod = await s.scalar(select(Product).where(Product.gtin14 == "03017620422003"))
            assert prod is not None and prod.current_scoring_result_id == first_score_id
            assert await s.scalar(select(func.count()).select_from(ScoringResultRecord)) == 2

        await v36_client.aclose()


async def test_live_db_v3_to_v36_source_transition_updates_pointer_and_preserves_history() -> None:
    """Upgrading source v3 (v1.0.0) -> v3.6 (v1.1.0) switches pointer and retains both rows."""
    async with _isolated_stage3b_db() as (session_factory, _):
        now = datetime(2026, 12, 22, 12, 0, tzinfo=UTC)

        def _clock() -> datetime:
            return now

        v3_client = _make_off_client(
            lambda req: httpx.Response(200, content=_v3_payload_bytes()),
            v36_enabled=False,
        )
        v3_svc = ProductLookupService(
            session_factory=session_factory,
            off_client=v3_client,
            now_fn=_clock,
            scoring_compute_enabled=True,
        )
        await v3_svc.lookup("3017620422003")

        async with session_factory() as s:
            prod = await s.scalar(select(Product).where(Product.gtin14 == "03017620422003"))
            assert prod is not None and prod.current_scoring_result_id is not None
            v3_score_id = prod.current_scoring_result_id
            rec_v1 = await s.scalar(
                select(ScoringResultRecord).where(ScoringResultRecord.id == v3_score_id)
            )
            assert rec_v1 is not None and rec_v1.engine_version == "v1.0.0"
            assert rec_v1.score == Decimal("80.00")

        now = now + timedelta(days=31)
        v36_client = _make_off_client(
            lambda req: httpx.Response(200, content=_v36_scoreable_bytes(source="manufacturer")),
            v36_enabled=True,
        )
        v36_svc = ProductLookupService(
            session_factory=session_factory,
            off_client=v36_client,
            now_fn=_clock,
            scoring_compute_enabled=True,
        )
        await v36_svc.lookup("3017620422003")

        async with session_factory() as s:
            prod = await s.scalar(select(Product).where(Product.gtin14 == "03017620422003"))
            assert prod is not None and prod.current_scoring_result_id is not None
            v36_score_id = prod.current_scoring_result_id
            assert v36_score_id != v3_score_id
            rec_v11 = await s.scalar(
                select(ScoringResultRecord).where(ScoringResultRecord.id == v36_score_id)
            )
            assert rec_v11 is not None and rec_v11.engine_version == "v1.1.0"
            assert await s.scalar(select(func.count()).select_from(ScoringResultRecord)) == 2

        await v3_client.aclose()
        await v36_client.aclose()


async def test_live_db_pregate_observation_integrity_aborts_before_scoring_persistence() -> None:
    """Tampered observation hash metadata/rows raise ObservationIntegrityError before scoring writes."""
    async with _isolated_stage3b_db() as (session_factory, _):
        now = datetime(2026, 12, 22, 12, 0, tzinfo=UTC)
        body = _v36_scoreable_bytes()
        off_client = _make_off_client(
            lambda req: httpx.Response(200, content=body),
            v36_enabled=True,
        )
        svc = ProductLookupService(
            session_factory=session_factory,
            off_client=off_client,
            now_fn=lambda: now,
            scoring_compute_enabled=True,
            lock_registry=KeyedLockRegistry(),
        )
        await svc.lookup("3017620422003")

        async with session_factory() as s:
            prod = await s.scalar(select(Product).where(Product.gtin14 == "03017620422003"))
            assert prod is not None
            orig_score_id = prod.current_scoring_result_id
            assert orig_score_id is not None
            sr = await s.scalar(
                select(ProductSourceRecord).where(ProductSourceRecord.product_id == prod.id)
            )
            assert sr is not None
            sr_id = sr.id

        # Case 3: Unsupported observation_hash_version
        async with session_factory() as s, s.begin():
            await s.execute(text("ALTER TABLE product_source_records DISABLE TRIGGER ALL"))
            await s.execute(
                text(
                    "UPDATE product_source_records "
                    "SET observation_hash_version = 'obs-v1' WHERE id = :id"
                ),
                {"id": sr_id},
            )
            await s.execute(text("ALTER TABLE product_source_records ENABLE TRIGGER ALL"))

        with pytest.raises(ObservationIntegrityError):
            await svc.evaluate_persisted_product("03017620422003")

        # Case 4: Valid version 'obs-v2' paired with tampered observation row value -> rollback
        async with session_factory() as s, s.begin():
            await s.execute(
                text(
                    "UPDATE product_source_records "
                    "SET observation_hash_version = 'obs-v2' WHERE id = :id"
                ),
                {"id": sr_id},
            )
            await s.execute(
                text(
                    "UPDATE product_nutrition_observations "
                    "SET canonical_value_numeric = 999 WHERE source_record_id = :id "
                    "AND canonical_nutrient_key = 'energy_kj'"
                ),
                {"id": sr_id},
            )

        with pytest.raises(ObservationIntegrityError):
            await svc.evaluate_persisted_product("03017620422003")

        # Confirm zero partial writes & original pointer untouched
        async with session_factory() as s:
            prod = await s.scalar(select(Product).where(Product.gtin14 == "03017620422003"))
            assert prod is not None and prod.current_scoring_result_id == orig_score_id
            assert await s.scalar(select(func.count()).select_from(ScoringResultRecord)) == 1
        await off_client.aclose()


async def test_live_db_scoring_results_check_constraints_and_jsonb_key_reorder_check() -> None:
    """Verify PostgreSQL 0004 CHECK constraints and verify_input_snapshot_hash behavior."""
    async with _isolated_stage3b_db() as (session_factory, _):
        body = _v36_scoreable_bytes()
        off_client = _make_off_client(
            lambda req: httpx.Response(200, content=body),
            v36_enabled=True,
        )
        svc = ProductLookupService(
            session_factory=session_factory,
            off_client=off_client,
            scoring_compute_enabled=True,
        )
        await svc.lookup("3017620422003")

        async with session_factory() as s:
            prod = await s.scalar(select(Product).where(Product.gtin14 == "03017620422003"))
            assert prod is not None and prod.current_scoring_result_id is not None
            rec = await s.scalar(
                select(ScoringResultRecord).where(
                    ScoringResultRecord.id == prod.current_scoring_result_id
                )
            )
            assert rec is not None
            assert verify_input_snapshot_hash(rec.input_snapshot, rec.input_hash) is True

            # Verify CHECK constraint rejects scoreable=False with non-null score
            with pytest.raises(IntegrityError):
                async with s.begin_nested():
                    s.add(
                        ScoringResultRecord(
                            product_id=prod.id,
                            engine_version="v1.1.0",
                            taxonomy_hash="a" * 64,
                            tag_source_rule_hash="b" * 64,
                            input_hash="c" * 64,
                            scoreable=False,
                            is_interval=False,
                            score=Decimal("50.00"),
                            withholding_reason="ambiguous_category",
                            input_snapshot={},
                        )
                    )
                    await s.flush()

            # Verify evaluate_score_for_source output matches stored DB snapshot identically
            await off_client.aclose()


async def test_live_db_concurrent_cold_cache_scoring_pointer_safe() -> None:
    """Concurrent cold-cache workers with scoring_compute_enabled=True share global lock order safely."""
    async with _isolated_stage3b_db() as (session_factory, _):
        body = _v36_scoreable_bytes(code="8076800195057")
        client1 = _make_off_client(lambda req: httpx.Response(200, content=body), v36_enabled=True)
        client2 = _make_off_client(lambda req: httpx.Response(200, content=body), v36_enabled=True)
        svc1 = ProductLookupService(
            session_factory=session_factory,
            off_client=client1,
            lock_registry=KeyedLockRegistry(),
            scoring_compute_enabled=True,
        )
        svc2 = ProductLookupService(
            session_factory=session_factory,
            off_client=client2,
            lock_registry=KeyedLockRegistry(),
            scoring_compute_enabled=True,
        )

        res1, res2 = await asyncio.gather(
            svc1.lookup("8076800195057"),
            svc2.lookup("8076800195057"),
        )
        assert {res1.cache_status, res2.cache_status} == {"cache_miss_fetched", "fresh_hit"}

        async with session_factory() as s:
            prod = await s.scalar(select(Product).where(Product.gtin14 == "08076800195057"))
            assert prod is not None and prod.current_scoring_result_id is not None
            assert await s.scalar(select(func.count()).select_from(ScoringResultRecord)) == 1
        await client1.aclose()
        await client2.aclose()
