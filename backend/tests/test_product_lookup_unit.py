"""Offline unit tests for M1-D Stage 1 concurrency primitives and lookup contracts."""

from __future__ import annotations

import asyncio
from dataclasses import FrozenInstanceError
from datetime import UTC, datetime, timedelta
from typing import Any

import httpx
import pytest

from app.integrations.open_food_facts.exceptions import (
    OFFInvalidBarcodeError,
    OFFMalformedResponseError,
    OFFNonFoodProductError,
    OFFNotFoundError,
    OFFRateLimitError,
    OFFUpstreamError,
)
from app.integrations.open_food_facts.schemas import OFFFetchedProduct, OFFProductRaw
from app.models import (
    Product,
    ProductAllergen,
    ProductIngredient,
    ProductNutrition,
    ProductSourceRecord,
)
from app.services.barcode import validate_barcode
from app.services.normalisation import NormalizationError, normalize_product
from app.services.normalization_types import (
    AllergenConflict,
    NormalizedAllergenItem,
    NormalizedIngredientNode,
    NormalizedProduct,
)
from app.services.product_lookup import (
    KeyedLockRegistry,
    LookupInvalidBarcodeError,
    ProductLookupResult,
    ProductLookupService,
    ProductNotFoundError,
    ProductUpstreamUnavailableError,
    _deserialize_ingredient_nodes,
    build_lookup_result_from_models,
    build_lookup_result_from_normalized,
    classify_off_failure,
    classify_provenance_success_outcome,
    reconstruct_allergen_conflicts,
    validate_lookup_barcode,
)


def _make_fetched_product(
    *,
    envelope_status: str = "success",
    source_warnings: list[dict[str, Any]] | None = None,
    allergens_tags: list[str] | None = None,
    traces_tags: list[str] | None = None,
    data_quality_warnings_tags: list[str] | None = None,
) -> OFFFetchedProduct:
    raw = OFFProductRaw(
        code="3017620422003",
        product_type="food",
        product_name="Hazelnut Spread",
        brands="Ferrero",
        nutrition_data_per="100g",
        nutriments={"energy-kcal_100g": 539, "fat_100g": 30.9},
        allergens_tags=allergens_tags,
        traces_tags=traces_tags,
        data_quality_warnings_tags=data_quality_warnings_tags,
    )
    return OFFFetchedProduct(
        source_product_id="3017620422003",
        gtin14="03017620422003",
        product=raw,
        envelope_status=envelope_status,
        source_warnings=[] if source_warnings is None else source_warnings,
        raw_payload={"code": "3017620422003", "product_type": "food"},
        http_status=200,
        elapsed_ms=42,
    )


async def test_keyed_lock_registry_serializes_same_key_and_allows_distinct_keys() -> None:
    """Same key serializes strictly while distinct keys execute concurrently."""
    registry = KeyedLockRegistry(max_entries=16)
    active_for_same = 0
    max_concurrent_same = 0
    events: list[str] = []

    async def worker_same(idx: int) -> None:
        nonlocal active_for_same, max_concurrent_same
        async with registry.acquire("03017620422003"):
            active_for_same += 1
            max_concurrent_same = max(max_concurrent_same, active_for_same)
            events.append(f"enter-{idx}")
            await asyncio.sleep(0.02)
            events.append(f"exit-{idx}")
            active_for_same -= 1

    await asyncio.gather(*(worker_same(i) for i in range(4)))
    assert max_concurrent_same == 1
    assert len(events) == 8
    assert registry.active_count == 0
    assert registry.is_locked("03017620422003") is False

    entered_distinct = 0
    both_concurrent = asyncio.Event()

    async def worker_distinct(key: str) -> None:
        nonlocal entered_distinct
        async with registry.acquire(key):
            entered_distinct += 1
            if entered_distinct == 2:
                both_concurrent.set()
            await asyncio.wait_for(both_concurrent.wait(), timeout=1.0)

    await asyncio.gather(
        worker_distinct("03017620422003"),
        worker_distinct("00012345678905"),
    )
    assert both_concurrent.is_set()
    assert registry.active_count == 0


async def test_keyed_lock_registry_never_evicts_active_or_awaited_entries_and_bounds_idle() -> None:
    """Active spikes > max_entries avoid split-lock races and shrink cleanly when released."""
    registry = KeyedLockRegistry(max_entries=2)
    hold_events = [asyncio.Event() for _ in range(4)]
    acquired_events = [asyncio.Event() for _ in range(4)]

    async def hold_key(idx: int) -> None:
        async with registry.acquire(f"key-{idx}"):
            acquired_events[idx].set()
            await hold_events[idx].wait()

    tasks = [asyncio.create_task(hold_key(i)) for i in range(4)]
    for ev in acquired_events:
        await asyncio.wait_for(ev.wait(), timeout=1.0)

    # Active holders exceed max_entries=2, yet all 4 stay protected with zero eviction
    assert registry.entry_count == 4
    assert registry.active_count == 4

    # Queue a waiter on key-0 while total entries exceed max_entries
    waiter_ran_concurrently = False
    waiter_acquired = asyncio.Event()

    async def queued_on_key0() -> None:
        nonlocal waiter_ran_concurrently
        async with registry.acquire("key-0"):
            if registry.active_count > 4:
                waiter_ran_concurrently = True
            waiter_acquired.set()

    waiter_task = asyncio.create_task(queued_on_key0())
    await asyncio.sleep(0)
    assert registry.waiter_count("key-0") == 1

    # Release key-1, key-2, key-3 first; key-0 must stay intact for its waiter
    hold_events[1].set()
    hold_events[2].set()
    hold_events[3].set()
    await asyncio.gather(tasks[1], tasks[2], tasks[3])
    assert registry.is_locked("key-0") is True
    assert registry.waiter_count("key-0") == 1

    hold_events[0].set()
    await asyncio.wait_for(asyncio.gather(tasks[0], waiter_task), timeout=1.0)
    assert waiter_ran_concurrently is False
    assert waiter_acquired.is_set()
    assert registry.active_count == 0
    assert registry.entry_count <= 2


async def test_keyed_lock_registry_lru_eviction_and_waiter_cancellation() -> None:
    """LRU order preserves hot keys and CancelledError decrements waiter counts safely."""
    registry = KeyedLockRegistry(max_entries=2)

    async with registry.acquire("k1"):
        pass
    async with registry.acquire("k2"):
        pass
    # Touch k1 again so k2 becomes the oldest idle entry
    async with registry.acquire("k1"):
        pass
    async with registry.acquire("k3"):
        pass

    assert registry.entry_count == 2
    assert set(registry._entries.keys()) == {"k1", "k3"}

    # Cancelled waiter cleanup
    holder_entered = asyncio.Event()
    holder_release = asyncio.Event()

    async def holder() -> None:
        async with registry.acquire("cancel-key"):
            holder_entered.set()
            await holder_release.wait()

    async def cancelled_waiter() -> None:
        async with registry.acquire("cancel-key"):
            pass

    t_hold = asyncio.create_task(holder())
    await asyncio.wait_for(holder_entered.wait(), timeout=1.0)
    t_wait = asyncio.create_task(cancelled_waiter())
    await asyncio.sleep(0)
    assert registry.waiter_count("cancel-key") == 1

    t_wait.cancel()
    with pytest.raises(asyncio.CancelledError):
        await t_wait

    assert registry.waiter_count("cancel-key") == 0
    holder_release.set()
    await t_hold
    assert registry.active_count == 0

    with pytest.raises(ValueError, match="positive"):
        KeyedLockRegistry(max_entries=0)
    with pytest.raises(ValueError, match="non-empty"):
        async with registry.acquire("   "):
            pass


def test_validate_lookup_barcode_and_domain_errors() -> None:
    """Valid barcodes return ValidatedBarcode; invalid inputs map to LookupInvalidBarcodeError."""
    validated = validate_lookup_barcode(" 012345678905 ")
    assert validated.submitted == "012345678905"
    assert validated.barcode_format == "UPC_A"
    assert validated.gtin14 == "00012345678905"

    for bad in ("", "1234567", "123456789", "3017620422004", "0000000000000"):
        with pytest.raises(LookupInvalidBarcodeError) as exc_info:
            validate_lookup_barcode(bad)
        assert exc_info.value.code == "INVALID_BARCODE"

    nf = ProductNotFoundError(
        "not found",
        gtin14="03017620422003",
        submitted_barcode="3017620422003",
        reason="non_food",
    )
    assert nf.reason == "non_food"

    up = ProductUpstreamUnavailableError(
        "timeout",
        gtin14="03017620422003",
        submitted_barcode="3017620422003",
        outcome="timeout",
        retry_after_seconds=30,
        http_status=504,
    )
    assert up.outcome == "timeout"
    assert up.retry_after_seconds == 30
    assert up.http_status == 504


def test_classify_off_failure_mappings_and_option_b2_local_rate_limit() -> None:
    """Verify exact DB refresh statuses, cooldown flags, timeout cause detection, and Option B2."""
    # Definitive 404 & non_food
    c_404 = classify_off_failure(OFFNotFoundError("Missing", http_status=404))
    assert c_404.last_refresh_status == "not_found"
    assert c_404.provenance_outcome == "not_found"
    assert c_404.source_status_override == "invalidated_not_found"
    assert c_404.sets_cooldown is True
    assert c_404.is_not_found is True
    assert c_404.not_found_reason == "not_found"

    c_nonfood = classify_off_failure(OFFNonFoodProductError("Cosmetic", http_status=200))
    assert c_nonfood.last_refresh_status == "non_food"
    assert c_nonfood.provenance_outcome == "non_food"
    assert c_nonfood.source_status_override == "invalidated_non_food"
    assert c_nonfood.sets_cooldown is True
    assert c_nonfood.not_found_reason == "non_food"

    # Option B2: local limiter does NOT trigger 15m cooldown while keeping failed_rate_limit status
    c_local_rl = classify_off_failure(
        OFFRateLimitError("Local 15/min hit", retry_after_seconds=42, is_local_limit=True)
    )
    assert c_local_rl.last_refresh_status == "failed_rate_limit"
    assert c_local_rl.provenance_outcome == "rate_limited"
    assert c_local_rl.source_status_override is None
    assert c_local_rl.sets_cooldown is False
    assert c_local_rl.retry_after_seconds == 42
    assert "local_rate_limit" in c_local_rl.error_detail
    assert "retry_after=42s" in c_local_rl.error_detail

    # Upstream HTTP 429 triggers 15m cooldown
    c_remote_rl = classify_off_failure(
        OFFRateLimitError(
            "Upstream 429", http_status=429, retry_after_seconds=120, is_local_limit=False
        )
    )
    assert c_remote_rl.last_refresh_status == "failed_rate_limit"
    assert c_remote_rl.provenance_outcome == "rate_limited"
    assert c_remote_rl.sets_cooldown is True
    assert c_remote_rl.http_status == 429

    # Malformed / OFF invalid_code / NormalizationError
    for exc in (
        OFFInvalidBarcodeError("400", http_status=400),
        OFFMalformedResponseError("Bad JSON", http_status=200),
        NormalizationError("Invariant failure"),
    ):
        c_mal = classify_off_failure(exc)
        assert c_mal.last_refresh_status == "failed_malformed"
        assert c_mal.provenance_outcome == "malformed"
        assert c_mal.source_status_override is None
        assert c_mal.sets_cooldown is True

    # Timeout vs generic upstream failure via cause chain
    try:
        try:
            raise TimeoutError("overall 10s deadline")
        except TimeoutError as inner:
            raise OFFUpstreamError("Timed out") from inner
    except OFFUpstreamError as outer:
        c_to = classify_off_failure(outer)
    assert c_to.last_refresh_status == "failed_timeout"
    assert c_to.provenance_outcome == "timeout"
    assert c_to.sets_cooldown is True

    try:
        try:
            raise httpx.ReadTimeout("socket read timeout")
        except httpx.ReadTimeout as inner:
            raise OFFUpstreamError("Read timeout") from inner
    except OFFUpstreamError as outer:
        c_httpx_to = classify_off_failure(outer)
    assert c_httpx_to.last_refresh_status == "failed_timeout"
    assert c_httpx_to.provenance_outcome == "timeout"

    c_up = classify_off_failure(OFFUpstreamError("503 Bad Gateway" + "x" * 1200, http_status=503))
    assert c_up.last_refresh_status == "failed_upstream"
    assert c_up.provenance_outcome == "upstream_error"
    assert c_up.http_status == 503
    assert len(c_up.error_detail) == 1000
    assert c_up.error_detail.endswith("...")

    # Unexpected internal exceptions must propagate unmodified
    with pytest.raises(RuntimeError, match="unexpected_internal_bug"):
        classify_off_failure(RuntimeError("unexpected_internal_bug"))


def test_reconstruct_allergen_conflicts_and_result_builder() -> None:
    """Reconstruct conflicts deterministically and verify immutable ProductLookupResult accessors."""
    unknown_only = [
        NormalizedAllergenItem(
            allergen_tag="__all__",
            allergen_name="Allergens",
            status="unknown",
            source="off_tag",
            raw_tag=None,
        )
    ]
    assert reconstruct_allergen_conflicts(unknown_only) == ()

    conflicting_rows = [
        NormalizedAllergenItem(
            allergen_tag="en:peanuts",
            allergen_name="Peanuts",
            status="may_contain",
            source="off_tag",
            raw_tag="en:peanuts",
        ),
        NormalizedAllergenItem(
            allergen_tag="en:milk",
            allergen_name="Milk",
            status="unknown",
            source="inferred",
            raw_tag="milk",
        ),
        NormalizedAllergenItem(
            allergen_tag="en:nuts",
            allergen_name="Nuts",
            status="may_contain",
            source="off_tag",
            raw_tag="en:nuts",
        ),
        NormalizedAllergenItem(
            allergen_tag="en:nuts",
            allergen_name="Nuts",
            status="contains",
            source="declared",
            raw_tag="nuts",
        ),
    ]
    rebuilt = reconstruct_allergen_conflicts(conflicting_rows)
    assert rebuilt == (
        AllergenConflict(
            allergen_tag="en:nuts",
            allergen_name="Nuts",
            statuses=("contains", "may_contain"),
            sources=("declared", "off_tag"),
        ),
    )

    clean_fetched = _make_fetched_product()
    clean_norm: NormalizedProduct = normalize_product(
        clean_fetched, validated_barcode=validate_barcode("3017620422003")
    )
    # Missing core nutrients emit partial state and nutrition warnings in M1-C -> found_with_warnings
    assert classify_provenance_success_outcome(clean_fetched, clean_norm) == "found_with_warnings"

    clean_full = NormalizedProduct(
        gtin14="03017620422003",
        barcode="3017620422003",
        barcode_format="EAN_13",
        source_product_id="3017620422003",
    )
    assert classify_provenance_success_outcome(clean_fetched, clean_full) == "found"

    warn_fetched = _make_fetched_product(
        envelope_status="success_with_warnings",
        source_warnings=[{"level": "warning", "message": "partial"}],
        allergens_tags=["en:nuts"],
        traces_tags=["en:nuts"],
    )
    warn_norm = normalize_product(warn_fetched, validated_barcode=validate_barcode("3017620422003"))
    assert classify_provenance_success_outcome(warn_fetched, warn_norm) == "found_with_warnings"

    now = datetime(2026, 12, 9, 17, 0, 0, tzinfo=UTC)
    result = build_lookup_result_from_normalized(
        warn_norm,
        retrieved_at=now,
        normalized_at=now,
        expires_at=now + timedelta(days=30),
        source_status="active",
        last_refresh_status="success",
        freshness_warning=True,
        cache_status="stale_fallback",
        stale_reason="upstream_timeout",
    )
    assert isinstance(result, ProductLookupResult)
    assert result.freshness_warning is True
    assert result.cache_status == "stale_fallback"
    assert result.stale_reason == "upstream_timeout"
    assert len(result.allergen_conflicts) == 1

    # Fresh copy accessors + frozen immutability
    fs1 = result.field_states_dict()
    fs1["nutrition"] = "tampered"
    assert result.field_states_dict()["nutrition"] != "tampered"

    sw1 = result.source_warnings_list()
    sw1[0]["level"] = "tampered"
    assert result.source_warnings_list() == [{"level": "warning", "message": "partial"}]

    with pytest.raises(FrozenInstanceError):
        result.freshness_warning = False  # type: ignore[misc]


async def test_keyed_lock_release_on_exception_and_service_validation() -> None:
    """Lock releases cleanly when body raises; ProductLookupService validates positive durations."""
    registry = KeyedLockRegistry(max_entries=4)
    assert registry.max_entries == 4

    with pytest.raises(RuntimeError, match="body_error"):
        async with registry.acquire("err-key"):
            raise RuntimeError("body_error")
    assert registry.is_locked("err-key") is False
    assert registry.active_count == 0

    for bad_kwarg in (
        {"cache_ttl": timedelta(0)},
        {"refresh_lease": timedelta(seconds=-1)},
        {"failure_cooldown": timedelta(0)},
    ):
        with pytest.raises(ValueError, match="positive"):
            ProductLookupService(
                session_factory=None,  # type: ignore[arg-type]
                off_client=None,  # type: ignore[arg-type]
                **bad_kwarg,
            )


def test_deserialize_ingredients_and_build_result_from_models_offline() -> None:
    """Verify ORM-to-ProductLookupResult reconstruction, Decimal nodes, and invalid guards."""
    from decimal import Decimal

    assert _deserialize_ingredient_nodes(None) is None
    nodes = _deserialize_ingredient_nodes(
        [
            {
                "position": 0,
                "id": "en:hazelnuts",
                "text": "Hazelnuts",
                "percent": "13",
                "percent_estimate": "13.0",
                "percent_min": "10",
                "percent_max": "15",
                "raw_percentages": {"percent": "13", "percent_estimate": "13.0"},
                "vegan": "yes",
                "vegetarian": "yes",
                "from_palm_oil": "no",
                "sub_ingredients": [{"position": 0, "id": "en:kernel", "text": "Kernel"}],
            }
        ]
    )
    assert nodes is not None
    assert len(nodes) == 1
    assert isinstance(nodes[0], NormalizedIngredientNode)
    assert nodes[0].percent == Decimal("13")
    assert nodes[0].raw_percentages == (("percent", "13"), ("percent_estimate", "13.0"))
    assert nodes[0].sub_ingredients[0].id == "en:kernel"

    now = datetime(2026, 12, 9, 12, 0, 0, tzinfo=UTC)
    product = Product(
        gtin14="03017620422003",
        barcode="3017620422003",
        barcode_format="EAN_13",
        product_type="food",
        name="Spread",
        countries_tags=["en:france"],
        languages_tags=["en:french"],
        data_quality_errors=[],
        data_quality_warnings=[],
        field_states={"nutrition": "partial", "allergens": "conflicting"},
    )
    product.nutrition_facts = [
        ProductNutrition(
            nutrient_key="fiber",
            basis="100g",
            value_numeric=None,
            unit=None,
            data_state="unknown",
            value_origin="none",
        )
    ]
    product.ingredients = [
        ProductIngredient(
            language="en",
            raw_text="Hazelnuts (13%)",
            parsed_items=[node.to_dict() for node in nodes],
            parse_status="parsed",
        )
    ]
    product.allergens = [
        ProductAllergen(
            allergen_tag="en:nuts",
            allergen_name="Nuts",
            status="may_contain",
            source="off_tag",
        ),
        ProductAllergen(
            allergen_tag="en:nuts",
            allergen_name="Nuts",
            status="contains",
            source="inferred",
        ),
    ]
    source_rec = ProductSourceRecord(
        source_name="open_food_facts",
        source_product_id="3017620422003",
        source_api_version="v3",
        source_status="active",
        source_warnings=[{"level": "warning", "code": "W1"}],
        retrieved_at=now,
        normalized_at=now,
        expires_at=now + timedelta(days=30),
        last_refresh_status="success",
        raw_payload={"code": "3017620422003"},
    )
    rebuilt = build_lookup_result_from_models(
        product,
        source_rec,
        freshness_warning=False,
        cache_status="fresh_hit",
    )
    assert rebuilt.cache_status == "fresh_hit"
    assert rebuilt.field_states_dict() == {"allergens": "conflicting", "nutrition": "partial"}
    assert rebuilt.source_warnings_list() == [{"level": "warning", "code": "W1"}]
    assert len(rebuilt.allergen_conflicts) == 1
    assert rebuilt.allergen_conflicts[0].statuses == ("contains", "may_contain")
    assert rebuilt.nutrition_facts[0].value_numeric is None

    with pytest.raises(ValueError, match="Unsupported allergen status"):
        reconstruct_allergen_conflicts(
            [
                ProductAllergen(
                    allergen_tag="en:milk",
                    allergen_name="Milk",
                    status="invalid_status",
                    source="off_tag",
                )
            ]
        )
    with pytest.raises(ValueError, match="Unsupported allergen source"):
        reconstruct_allergen_conflicts(
            [
                ProductAllergen(
                    allergen_tag="en:milk",
                    allergen_name="Milk",
                    status="contains",
                    source="bad_src",
                ),
                ProductAllergen(
                    allergen_tag="en:milk",
                    allergen_name="Milk",
                    status="may_contain",
                    source="off_tag",
                ),
            ]
        )
