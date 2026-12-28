"""Live PostgreSQL 16 integration, concurrency, lease-fencing, and rollback tests for M1-D."""

from __future__ import annotations

import asyncio
import json
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from typing import TYPE_CHECKING, Any
from unittest.mock import patch

import httpx
import pytest
from sqlalchemy import delete, func, pool, select, text
from sqlalchemy.exc import OperationalError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.config import settings
from app.integrations.open_food_facts.client import OFFClient, SlidingWindowRateLimiter
from app.models import (
    DataProvenanceLog,
    Product,
    ProductAllergen,
    ProductIngredient,
    ProductNutrition,
    ProductSourceRecord,
)
from app.services.product_lookup import (
    KeyedLockRegistry,
    LookupInvalidBarcodeError,
    ProductLookupService,
    ProductNotFoundError,
    ProductUpstreamUnavailableError,
)

if TYPE_CHECKING:
    from collections.abc import AsyncIterator

_TEST_GTINS = ("03017620422003", "00012345678905")


def _food_payload(
    *,
    code: str = "3017620422003",
    product_name: str = "Hazelnut Spread",
    brands: str = "Ferrero",
    energy_kcal: int = 539,
    fat: float = 30.9,
    allergens_tags: list[str] | None = None,
    traces_tags: list[str] | None = None,
    ingredients: list[dict[str, Any]] | None = None,
    envelope_status: str = "success",
    warnings: list[dict[str, Any]] | None = None,
    product_type: str = "food",
) -> dict[str, Any]:
    return {
        "code": code,
        "status": envelope_status,
        "warnings": warnings or [],
        "errors": [],
        "product": {
            "code": code,
            "product_type": product_type,
            "product_name": product_name,
            "brands": brands,
            "nutrition_data_per": "100g",
            "nutriments": {
                "energy-kcal_100g": energy_kcal,
                "fat_100g": fat,
                "carbohydrates_100g": 57.5,
                "sugars_100g": 56.3,
                "proteins_100g": 6.3,
                "salt_100g": 0.107,
            },
            "ingredients_text": "Sugar, Hazelnuts (13%)",
            "ingredients": ingredients
            if ingredients is not None
            else [
                {"id": "en:sugar", "text": "Sugar"},
                {
                    "id": "en:hazelnuts",
                    "text": "Hazelnuts",
                    "percent": 13,
                    "ingredients": [{"id": "en:roasted-hazelnuts", "text": "Roasted Hazelnuts"}],
                },
            ],
            "lang": "en",
            "allergens_tags": allergens_tags or [],
            "traces_tags": traces_tags or [],
            "completeness": "0.875",
            "schema_version": 1004,
            "last_modified_t": 1700000000,
        },
    }


def _json_response(payload: dict[str, Any], status_code: int = 200) -> httpx.Response:
    return httpx.Response(
        status_code,
        content=json.dumps(payload).encode("utf-8"),
        headers={"content-type": "application/json"},
    )


async def _cleanup_gtins(session_factory: async_sessionmaker[AsyncSession]) -> None:
    async with session_factory() as session, session.begin():
        await session.execute(
            delete(DataProvenanceLog).where(DataProvenanceLog.gtin14.in_(_TEST_GTINS))
        )
        await session.execute(delete(Product).where(Product.gtin14.in_(_TEST_GTINS)))


@pytest.fixture
async def db_session_factory() -> AsyncIterator[async_sessionmaker[AsyncSession]]:
    engine = create_async_engine(settings.database_url, poolclass=pool.NullPool)
    try:
        async with engine.connect() as conn:
            table_exists = await conn.scalar(text("SELECT to_regclass('public.products')"))
            if table_exists is None:
                pytest.skip("M1 schema migration 0001 has not been applied to PostgreSQL yet.")
    except (OperationalError, OSError) as exc:
        await engine.dispose()
        pytest.skip(
            f"PostgreSQL 16 not reachable at {settings.database_url} "
            f"(start with 'docker compose up -d db'): {exc}"
        )

    factory = async_sessionmaker(bind=engine, class_=AsyncSession, expire_on_commit=False)
    await _cleanup_gtins(factory)
    try:
        yield factory
    finally:
        await _cleanup_gtins(factory)
        await engine.dispose()


def _make_off_client(
    handler: Any,
    *,
    rate_limiter: SlidingWindowRateLimiter | None = None,
    max_retries: int = 0,
) -> OFFClient:
    transport = httpx.MockTransport(handler)
    http_client = httpx.AsyncClient(transport=transport, follow_redirects=False)
    return OFFClient(
        http_client=http_client,
        dns_resolver=_public_dns,
        rate_limiter=rate_limiter,
        max_retries=max_retries,
        retry_jitter_max_seconds=0.0,
        v36_enabled=False,
    )


async def _public_dns(_host: str, _port: int) -> list[Any]:
    return [(2, 1, 6, "", ("213.36.253.178", 443))]


async def test_live_db_cache_miss_upca_ean13_dedup_and_fresh_hit(
    db_session_factory: async_sessionmaker[AsyncSession],
) -> None:
    """UPC-A cache miss persists canonical GTIN-14; zero-prefixed EAN-13 hits cache with 0 OFF."""
    requested_urls: list[str] = []
    current_now = [datetime(2026, 12, 1, 12, 0, 0, tzinfo=UTC)]

    def handler(request: httpx.Request) -> httpx.Response:
        requested_urls.append(str(request.url))
        return _json_response(
            _food_payload(
                code="0012345678905",
                allergens_tags=["en:nuts"],
                traces_tags=["en:nuts"],
            )
        )

    client = _make_off_client(handler)
    service = ProductLookupService(
        session_factory=db_session_factory,
        off_client=client,
        now_fn=lambda: current_now[0],
    )

    with pytest.raises(LookupInvalidBarcodeError):
        await service.lookup("1234567")

    res1 = await service.lookup("012345678905")
    assert res1.cache_status == "cache_miss_fetched"
    assert res1.freshness_warning is False
    assert res1.gtin14 == "00012345678905"
    assert res1.barcode == "012345678905"
    assert res1.barcode_format == "UPC_A"
    assert res1.source_product_id == "0012345678905"
    assert len(requested_urls) == 1
    assert "/api/v3/product/012345678905" in requested_urls[0]

    # Advance 1 day (< 30d TTL) and look up zero-prefixed EAN-13 equivalent
    current_now[0] += timedelta(days=1)
    res2 = await service.lookup("0012345678905")
    assert res2.cache_status == "fresh_hit"
    assert res2.freshness_warning is False
    assert res2.gtin14 == "00012345678905"
    assert res2.barcode == "012345678905"
    assert res2.source_product_id == "0012345678905"
    assert len(requested_urls) == 1

    assert len(res2.allergen_conflicts) == 1
    assert res2.allergen_conflicts[0].allergen_tag == "en:nuts"
    assert res2.allergen_conflicts[0].statuses == ("contains", "may_contain")
    assert res2.ingredients[0].parsed_items is not None
    assert res2.ingredients[0].parsed_items[1].percent == Decimal("13")
    assert len(res2.ingredients[0].parsed_items[1].sub_ingredients) == 1
    fiber_rows = [n for n in res2.nutrition_facts if n.nutrient_key == "fiber"]
    assert fiber_rows and fiber_rows[0].data_state == "unknown"
    assert fiber_rows[0].value_numeric is None

    async with db_session_factory() as session:
        prov_count = await session.scalar(
            select(func.count(DataProvenanceLog.id)).where(
                DataProvenanceLog.gtin14 == "00012345678905"
            )
        )
        assert prov_count == 1
        prov = await session.scalar(
            select(DataProvenanceLog).where(DataProvenanceLog.gtin14 == "00012345678905")
        )
        assert prov is not None
        assert prov.barcode == "012345678905"
        assert prov.outcome == "found_with_warnings"

    await client.aclose()


async def test_live_db_concurrent_cache_miss_coalescing(
    db_session_factory: async_sessionmaker[AsyncSession],
) -> None:
    """Concurrent requests for the same uncached GTIN-14 issue exactly 1 OFF fetch."""
    call_count = 0
    now = datetime(2026, 12, 1, 12, 0, 0, tzinfo=UTC)

    async def handler(_request: httpx.Request) -> httpx.Response:
        nonlocal call_count
        call_count += 1
        await asyncio.sleep(0.05)
        return _json_response(_food_payload(code="3017620422003"))

    client = _make_off_client(handler)
    service = ProductLookupService(
        session_factory=db_session_factory,
        off_client=client,
        now_fn=lambda: now,
    )

    results = await asyncio.gather(*(service.lookup("3017620422003") for _ in range(5)))
    assert call_count == 1
    statuses = [r.cache_status for r in results]
    assert statuses.count("cache_miss_fetched") == 1
    assert statuses.count("fresh_hit") == 4
    assert all(r.gtin14 == "03017620422003" for r in results)

    async with db_session_factory() as session:
        prod_count = await session.scalar(
            select(func.count(Product.id)).where(Product.gtin14 == "03017620422003")
        )
        prov_count = await session.scalar(
            select(func.count(DataProvenanceLog.id)).where(
                DataProvenanceLog.gtin14 == "03017620422003"
            )
        )
        assert prod_count == 1
        assert prov_count == 1

    await client.aclose()


async def test_live_db_stale_refresh_option_b_and_atomic_child_replacement(
    db_session_factory: async_sessionmaker[AsyncSession],
) -> None:
    """Option B releases lock before HTTP, serves concurrent stale_fallback, and removes __all__."""
    current_now = [datetime(2026, 12, 1, 12, 0, 0, tzinfo=UTC)]
    phase = ["seed"]
    http_entered = asyncio.Event()
    allow_http_finish = asyncio.Event()
    requested_urls: list[str] = []

    async def handler(request: httpx.Request) -> httpx.Response:
        requested_urls.append(str(request.url))
        if phase[0] == "seed":
            return _json_response(
                _food_payload(
                    code="3017620422003",
                    product_name="Old Name",
                    allergens_tags=[],
                    traces_tags=[],
                )
            )
        http_entered.set()
        await asyncio.wait_for(allow_http_finish.wait(), timeout=2.0)
        return _json_response(
            _food_payload(
                code="3017620422003",
                product_name="New Name",
                energy_kcal=545,
                allergens_tags=["en:milk"],
            )
        )

    locks = KeyedLockRegistry(max_entries=16)
    client = _make_off_client(handler)
    service = ProductLookupService(
        session_factory=db_session_factory,
        off_client=client,
        lock_registry=locks,
        now_fn=lambda: current_now[0],
    )

    seed_res = await service.lookup("3017620422003")
    assert seed_res.allergens[0].allergen_tag == "__all__"
    assert seed_res.name == "Old Name"

    phase[0] = "refresh"
    current_now[0] += timedelta(days=31)
    t_refresh = asyncio.create_task(service.lookup("3017620422003"))
    await asyncio.wait_for(http_entered.wait(), timeout=2.0)

    # Lock MUST be released during OFF HTTP I/O (Option B)
    assert locks.is_locked("03017620422003") is False

    fallback_res = await service.lookup("3017620422003")
    assert fallback_res.cache_status == "stale_fallback"
    assert fallback_res.freshness_warning is True
    assert fallback_res.stale_reason == "refresh_in_progress"
    assert fallback_res.name == "Old Name"
    assert len(requested_urls) == 2

    allow_http_finish.set()
    refreshed_res = await t_refresh
    assert refreshed_res.cache_status == "refreshed"
    assert refreshed_res.freshness_warning is False
    assert refreshed_res.name == "New Name"
    assert all(a.allergen_tag != "__all__" for a in refreshed_res.allergens)
    assert [a.allergen_tag for a in refreshed_res.allergens] == ["en:milk"]

    async with db_session_factory() as session:
        src = await session.scalar(
            select(ProductSourceRecord).join(Product).where(Product.gtin14 == "03017620422003")
        )
        assert src is not None
        assert src.last_refresh_status == "success"
        assert src.refresh_claim_id is None
        allergen_count = await session.scalar(
            select(func.count(ProductAllergen.id))
            .join(Product)
            .where(Product.gtin14 == "03017620422003")
        )
        assert allergen_count == 1

    await client.aclose()


async def test_live_db_lease_expiry_and_refresh_claim_fencing(
    db_session_factory: async_sessionmaker[AsyncSession],
) -> None:
    """Superseded slow claimants (>45s lease) cannot overwrite newer success or failure state."""
    current_now = [datetime(2026, 12, 1, 12, 0, 0, tzinfo=UTC)]
    step = ["seed"]
    worker_a_in_http = asyncio.Event()
    allow_worker_a = asyncio.Event()
    worker_a_mode = ["success"]

    async def handler(_request: httpx.Request) -> httpx.Response:
        if step[0] == "seed":
            return _json_response(_food_payload(code="3017620422003", product_name="Seeded"))
        if step[0] == "worker_a":
            step[0] = "worker_b"
            worker_a_in_http.set()
            await asyncio.wait_for(allow_worker_a.wait(), timeout=2.0)
            if worker_a_mode[0] == "fail":
                return httpx.Response(500, json={"error": "upstream"})
            return _json_response(_food_payload(code="3017620422003", product_name="Stale A"))
        return _json_response(_food_payload(code="3017620422003", product_name="Winner B"))

    client = _make_off_client(handler)
    service = ProductLookupService(
        session_factory=db_session_factory,
        off_client=client,
        now_fn=lambda: current_now[0],
    )

    await service.lookup("3017620422003")
    current_now[0] += timedelta(days=31)
    step[0] = "worker_a"

    t_a = asyncio.create_task(service.lookup("3017620422003"))
    await asyncio.wait_for(worker_a_in_http.wait(), timeout=2.0)

    # Advance past 45s lease so Worker B acquires a new claim_id and wins
    current_now[0] += timedelta(seconds=46)
    res_b = await service.lookup("3017620422003")
    assert res_b.cache_status == "refreshed"
    assert res_b.name == "Winner B"

    allow_worker_a.set()
    res_a = await t_a
    assert res_a.name == "Winner B"
    assert res_a.cache_status == "fresh_hit"

    async with db_session_factory() as session:
        prod = await session.scalar(select(Product).where(Product.gtin14 == "03017620422003"))
        assert prod is not None
        src = await session.scalar(
            select(ProductSourceRecord).where(ProductSourceRecord.product_id == prod.id)
        )
        assert prod.name == "Winner B"
        assert src is not None and src.last_refresh_status == "success"
        assert src.refresh_claim_id is None

    # Late failure write is also fenced cleanly
    current_now[0] += timedelta(days=31)
    worker_a_in_http.clear()
    allow_worker_a.clear()
    step[0] = "worker_a"
    worker_a_mode[0] = "fail"
    t_a_fail = asyncio.create_task(service.lookup("3017620422003"))
    await asyncio.wait_for(worker_a_in_http.wait(), timeout=2.0)

    current_now[0] += timedelta(seconds=46)
    res_b2 = await service.lookup("3017620422003")
    assert res_b2.cache_status == "refreshed"

    allow_worker_a.set()
    res_a_late_fail = await t_a_fail
    assert res_a_late_fail.name == "Winner B"
    assert res_a_late_fail.cache_status == "fresh_hit"

    async with db_session_factory() as session:
        src2 = await session.scalar(
            select(ProductSourceRecord).join(Product).where(Product.gtin14 == "03017620422003")
        )
        assert src2 is not None and src2.last_refresh_status == "success"

    await client.aclose()


async def test_live_db_transient_cooldown_and_option_b2_local_rate_limit(
    db_session_factory: async_sessionmaker[AsyncSession],
) -> None:
    """Upstream failures trigger 15m cooldown while Option B2 local limits do not."""
    current_now = [datetime(2026, 12, 1, 12, 0, 0, tzinfo=UTC)]
    mono_clock = [100.0]
    limiter = SlidingWindowRateLimiter(
        max_requests=2,
        window_seconds=60.0,
        clock=lambda: mono_clock[0],
    )
    mode = ["seed"]

    def handler(request: httpx.Request) -> httpx.Response:
        if mode[0] == "fail_500":
            return httpx.Response(500, json={"error": "boom"})
        if "012345678905" in str(request.url):
            return _json_response(_food_payload(code="0012345678905", product_name="UPC Seed"))
        return _json_response(_food_payload(code="3017620422003", product_name="Spread"))

    client = _make_off_client(handler, rate_limiter=limiter)
    service = ProductLookupService(
        session_factory=db_session_factory,
        off_client=client,
        now_fn=lambda: current_now[0],
    )

    await service.lookup("3017620422003")
    await service.lookup("012345678905")
    mono_clock[0] += 61.0
    current_now[0] += timedelta(days=31)

    # Remote 500 triggers 15m cooldown and stale_fallback
    mode[0] = "fail_500"
    res_stale = await service.lookup("3017620422003")
    assert res_stale.cache_status == "stale_fallback"
    assert res_stale.freshness_warning is True
    assert res_stale.stale_reason == "upstream_error"

    mode[0] = "ok"
    current_now[0] += timedelta(minutes=5)
    res_cooldown = await service.lookup("3017620422003")
    assert res_cooldown.cache_status == "stale_fallback"
    assert res_cooldown.stale_reason == "upstream_error"

    current_now[0] += timedelta(minutes=11)
    mono_clock[0] += 61.0
    res_ok = await service.lookup("3017620422003")
    assert res_ok.cache_status == "refreshed"

    # Consume 2nd limiter slot via 012345678905, then force 3017620422003 stale without moving clock
    res_upc_refreshed = await service.lookup("012345678905")
    assert res_upc_refreshed.cache_status == "refreshed"

    async with db_session_factory() as session, session.begin():
        prod = await session.scalar(select(Product).where(Product.gtin14 == "03017620422003"))
        assert prod is not None
        await session.execute(
            ProductSourceRecord.__table__.update()
            .where(ProductSourceRecord.product_id == prod.id)
            .values(expires_at=current_now[0] - timedelta(minutes=1))
        )

    res_local_rl = await service.lookup("3017620422003")
    assert res_local_rl.cache_status == "stale_fallback"
    assert res_local_rl.freshness_warning is True
    assert res_local_rl.stale_reason == "rate_limited"

    async with db_session_factory() as session:
        src = await session.scalar(
            select(ProductSourceRecord).join(Product).where(Product.gtin14 == "03017620422003")
        )
        assert src is not None
        assert src.last_refresh_status == "failed_rate_limit"
        assert src.last_refresh_attempt_at is not None
        assert src.cooldown_until is None
        assert src.refresh_claim_id is None
        latest_prov = await session.scalar(
            select(DataProvenanceLog)
            .where(DataProvenanceLog.gtin14 == "03017620422003")
            .order_by(DataProvenanceLog.id.desc())
            .limit(1)
        )
        assert latest_prov is not None
        assert latest_prov.outcome == "rate_limited"
        assert latest_prov.error_detail is not None
        assert "local_rate_limit" in latest_prov.error_detail

    # Advance only 61s (< 15m!) -> succeeds immediately with no false cooldown
    mono_clock[0] += 61.0
    current_now[0] += timedelta(seconds=61)
    res_recovered = await service.lookup("3017620422003")
    assert res_recovered.cache_status == "refreshed"

    await client.aclose()


async def test_live_db_invalidation_recovery_and_rollback_atomicity(
    db_session_factory: async_sessionmaker[AsyncSession],
) -> None:
    """Verify miss 404 provenance, invalidation, transient recheck error, recovery, and rollback."""
    current_now = [datetime(2026, 12, 1, 12, 0, 0, tzinfo=UTC)]
    mode = ["miss_404"]

    def handler(_request: httpx.Request) -> httpx.Response:
        if mode[0] == "miss_404":
            return httpx.Response(404, json={"status": "failure"})
        if mode[0] == "non_food":
            return _json_response(_food_payload(code="3017620422003", product_type="beauty"))
        if mode[0] == "fail_500":
            return httpx.Response(500, json={"error": "down"})
        return _json_response(_food_payload(code="3017620422003", product_name="Restored"))

    client = _make_off_client(handler)
    service = ProductLookupService(
        session_factory=db_session_factory,
        off_client=client,
        now_fn=lambda: current_now[0],
    )

    with pytest.raises(ProductNotFoundError) as nf_err:
        await service.lookup("3017620422003")
    assert nf_err.value.reason == "not_found"

    async with db_session_factory() as session:
        prod_count = await session.scalar(
            select(func.count(Product.id)).where(Product.gtin14 == "03017620422003")
        )
        assert prod_count == 0
        prov = await session.scalar(
            select(DataProvenanceLog).where(DataProvenanceLog.gtin14 == "03017620422003")
        )
        assert prov is not None
        assert prov.product_id is None
        assert prov.outcome == "not_found"

    mode[0] = "ok"
    seeded = await service.lookup("3017620422003")
    assert seeded.name == "Restored"

    current_now[0] += timedelta(days=31)
    mode[0] = "non_food"
    with pytest.raises(ProductNotFoundError) as nonfood_err:
        await service.lookup("3017620422003")
    assert nonfood_err.value.reason == "non_food"

    mode[0] = "ok"
    current_now[0] += timedelta(minutes=5)
    with pytest.raises(ProductNotFoundError):
        await service.lookup("3017620422003")

    current_now[0] += timedelta(minutes=11)
    mode[0] = "fail_500"
    with pytest.raises(ProductUpstreamUnavailableError) as up_err:
        await service.lookup("3017620422003")
    assert up_err.value.outcome == "upstream_error"

    async with db_session_factory() as session:
        src = await session.scalar(
            select(ProductSourceRecord).join(Product).where(Product.gtin14 == "03017620422003")
        )
        assert src is not None
        assert src.source_status == "invalidated_non_food"
        assert src.last_refresh_status == "failed_upstream"

    current_now[0] += timedelta(minutes=16)
    mode[0] = "ok"
    recovered = await service.lookup("3017620422003")
    assert recovered.cache_status == "refreshed"
    assert recovered.source_status == "active"

    current_now[0] += timedelta(days=31)

    async def _boom(*_args: Any, **_kwargs: Any) -> None:
        raise RuntimeError("simulated_child_insert_failure")

    with (
        patch.object(service, "_replace_product_children", side_effect=_boom),
        pytest.raises(RuntimeError, match="simulated_child_insert_failure"),
    ):
        await service.lookup("3017620422003")

    async with db_session_factory() as session:
        nutr_count = await session.scalar(
            select(func.count(ProductNutrition.id))
            .join(Product)
            .where(Product.gtin14 == "03017620422003")
        )
        ing_count = await session.scalar(
            select(func.count(ProductIngredient.id))
            .join(Product)
            .where(Product.gtin14 == "03017620422003")
        )
        assert nutr_count and nutr_count >= 10
        assert ing_count == 1

    await client.aclose()


async def test_isolated_db_fine_precision_roundtrip_cache_miss_and_hit() -> None:
    """Verify PostgreSQL 0002 cache miss -> DB persistence -> cache hit -> ProductResponse JSON."""
    import uuid
    from pathlib import Path

    from alembic import command
    from alembic.config import Config
    from sqlalchemy.engine import make_url

    from app.schemas import ProductResponse

    base_url = make_url(settings.database_url)
    admin_url = base_url.set(database="postgres")
    temp_db_name = f"owls_lookup_prec_{uuid.uuid4().hex[:10]}"
    temp_url = base_url.set(database=temp_db_name)

    admin_engine = create_async_engine(
        admin_url, isolation_level="AUTOCOMMIT", poolclass=pool.NullPool
    )
    try:
        async with admin_engine.connect() as conn:
            await conn.execute(text(f'CREATE DATABASE "{temp_db_name}"'))
    except (OperationalError, OSError) as exc:
        await admin_engine.dispose()
        pytest.skip(f"PostgreSQL 16 not reachable for isolated lookup precision test: {exc}")

    backend_dir = Path(__file__).resolve().parents[1]
    cfg = Config(str(backend_dir / "alembic.ini"))
    cfg.set_main_option("script_location", str(backend_dir / "alembic"))

    original_db_url = settings.database_url
    temp_engine = None
    client = None
    try:
        settings.database_url = temp_url.render_as_string(hide_password=False)
        await asyncio.to_thread(command.upgrade, cfg, "head")

        temp_engine = create_async_engine(temp_url, poolclass=pool.NullPool)
        factory = async_sessionmaker(bind=temp_engine, class_=AsyncSession, expire_on_commit=False)

        payload = _food_payload(code="3017620422003")
        payload["product"]["nutriments"] = {
            "energy-kcal_100g": "0",
            "energy-kj_serving": "99999999.99995",
            "salt_100g": "0.0400",
            "vitamin-d_100g": "0.00000357",
            "vitamin-b12_100g": "3.57e-9",
            "biotin_100g": "1.3125e-9",
            "folate_100g": "0.000459459459459459",
            "potassium_100g": "0.107906976744186",
        }
        calls = 0

        def handler(_request: httpx.Request) -> httpx.Response:
            nonlocal calls
            calls += 1
            return _json_response(payload)

        client = _make_off_client(handler)
        now_val = datetime(2026, 12, 1, 12, 0, 0, tzinfo=UTC)
        service = ProductLookupService(
            session_factory=factory,
            off_client=client,
            now_fn=lambda: now_val,
        )

        miss_res = await service.lookup("3017620422003")
        assert miss_res.cache_status == "cache_miss_fetched"
        assert calls == 1

        hit_res = await service.lookup("3017620422003")
        assert hit_res.cache_status == "fresh_hit"
        assert calls == 1

        expected_pairs = {
            ("100g", "energy_kcal"): "0.0000",
            ("serving", "energy_kj"): "99999999.99995",
            ("100g", "salt"): "0.0400",
            ("100g", "vitamin_d"): "0.00000357",
            ("100g", "vitamin_b12"): "0.00000000357",
            ("100g", "biotin"): "0.0000000013125",
            ("100g", "folate"): "0.000459459459459459",
            ("100g", "potassium"): "0.107906976744186",
        }

        for res in (miss_res, hit_res):
            dumped = json.loads(ProductResponse.from_lookup_result(res).model_dump_json())
            facts = {
                (f["basis"], f["nutrient_key"]): f["value"] for f in dumped["nutrition"]["facts"]
            }
            for key, expected_str in expected_pairs.items():
                assert facts[key] == expected_str
    finally:
        settings.database_url = original_db_url
        if client is not None:
            await client.aclose()
        if temp_engine is not None:
            await temp_engine.dispose()
        async with admin_engine.connect() as conn:
            await conn.execute(
                text(
                    "SELECT pg_terminate_backend(pid) FROM pg_stat_activity "
                    "WHERE datname = :db AND pid <> pg_backend_pid()"
                ),
                {"db": temp_db_name},
            )
            await conn.execute(text(f'DROP DATABASE IF EXISTS "{temp_db_name}"'))
        await admin_engine.dispose()
