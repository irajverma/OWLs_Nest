"""Offline unit tests for M1-D Stage 1 concurrency primitives and lookup contracts."""

from __future__ import annotations

import asyncio
import uuid
from dataclasses import FrozenInstanceError
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import httpx
import pytest
from sqlalchemy.dialects import postgresql
from sqlalchemy.exc import DBAPIError

from app.integrations.open_food_facts.bounded_json import (
    compute_observation_set_hash,
    compute_source_snapshot_hash,
)
from app.integrations.open_food_facts.exceptions import (
    OFFInvalidBarcodeError,
    OFFMalformedResponseError,
    OFFNonFoodProductError,
    OFFNotFoundError,
    OFFRateLimitError,
    OFFUpstreamError,
)
from app.integrations.open_food_facts.mapper import map_off_v36_product_response
from app.integrations.open_food_facts.schemas import OFFFetchedProduct, OFFProductRaw
from app.models import (
    Product,
    ProductAllergen,
    ProductIngredient,
    ProductNutrition,
    ProductNutritionObservation,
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
    AttemptIdentity,
    KeyedLockRegistry,
    LookupInvalidBarcodeError,
    MalformedClaimStateError,
    NormalizationContractRegistryError,
    ObservationIntegrityError,
    OfflineRenormalizationFencedError,
    ProductLookupResult,
    ProductLookupService,
    ProductNotFoundError,
    ProductUpstreamUnavailableError,
    _deserialize_ingredient_nodes,
    build_lookup_result_from_models,
    build_lookup_result_from_normalized,
    classify_off_failure,
    classify_p2_conflict,
    classify_provenance_success_outcome,
    reconstruct_allergen_conflicts,
    validate_claim_state_invariants,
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


def _make_unit_source_record(
    *,
    now: datetime,
    source_status: str = "active",
    expires_offset: timedelta = timedelta(days=10),
    last_refresh_status: str = "success",
    refresh_claim_id: uuid.UUID | None = None,
    last_refresh_attempt_at: datetime | None = None,
    refresh_lease_expires_at: datetime | None = None,
    cooldown_until: datetime | None = None,
    source_api_version: str = "v3.6",
    normalization_contract_version: str = "norm-propb-v1",
    normalization_generation: int = 2,
    source_snapshot_hash: str | None = "a" * 64,
    source_envelope_hash: str | None = "b" * 64,
    observation_hash_version: str | None = "obs-v2",
    observation_set_hash: str | None = "c" * 64,
    write_version: int = 1,
    source_revision: int = 1,
) -> ProductSourceRecord:
    return ProductSourceRecord(
        id=uuid.uuid4(),
        product_id=uuid.uuid4(),
        source_name="open_food_facts",
        source_product_id="3017620422003",
        source_api_version=source_api_version,
        source_status=source_status,
        source_warnings=[],
        retrieved_at=now,
        normalized_at=now,
        expires_at=now + expires_offset,
        last_refresh_attempt_at=last_refresh_attempt_at,
        last_refresh_status=last_refresh_status,
        refresh_claim_id=refresh_claim_id,
        refresh_lease_expires_at=refresh_lease_expires_at,
        cooldown_until=cooldown_until,
        write_version=write_version,
        source_revision=source_revision,
        source_snapshot_hash=source_snapshot_hash,
        source_envelope_hash=source_envelope_hash,
        normalization_contract_version=normalization_contract_version,
        normalization_generation=normalization_generation,
        observation_hash_version=observation_hash_version,
        observation_set_hash=observation_set_hash,
        raw_payload={"code": "3017620422003"},
    )


def test_validate_claim_state_invariants_and_p2_conflict_partition() -> None:
    """Verify fail-closed claim invariant checks and exhaustive P2 conflict classification."""
    now = datetime(2026, 12, 20, 12, 0, 0, tzinfo=UTC)
    claim_id = uuid.uuid4()

    valid_in_progress = _make_unit_source_record(
        now=now,
        last_refresh_status="in_progress",
        refresh_claim_id=claim_id,
        last_refresh_attempt_at=now,
        refresh_lease_expires_at=now + timedelta(seconds=45),
    )
    validate_claim_state_invariants(valid_in_progress, gtin14="03017620422003")

    bad_cases = [
        _make_unit_source_record(
            now=now,
            last_refresh_status="in_progress",
            refresh_claim_id=None,
            last_refresh_attempt_at=now,
            refresh_lease_expires_at=now + timedelta(seconds=45),
        ),
        _make_unit_source_record(
            now=now,
            last_refresh_status="in_progress",
            refresh_claim_id=claim_id,
            last_refresh_attempt_at=None,
            refresh_lease_expires_at=now + timedelta(seconds=45),
        ),
        _make_unit_source_record(
            now=now,
            last_refresh_status="in_progress",
            refresh_claim_id=claim_id,
            last_refresh_attempt_at=now,
            refresh_lease_expires_at=None,
        ),
        _make_unit_source_record(
            now=now,
            last_refresh_status="success",
            refresh_claim_id=claim_id,
            refresh_lease_expires_at=None,
        ),
        _make_unit_source_record(
            now=now,
            last_refresh_status="failed_upstream",
            refresh_claim_id=None,
            refresh_lease_expires_at=now + timedelta(seconds=10),
        ),
        _make_unit_source_record(
            now=now,
            normalization_contract_version="unknown-v99",
            normalization_generation=2,
        ),
        _make_unit_source_record(
            now=now,
            normalization_contract_version="norm-propb-v1",
            normalization_generation=1,
        ),
    ]
    for bad in bad_cases:
        with pytest.raises(MalformedClaimStateError):
            validate_claim_state_invariants(bad, gtin14="03017620422003")

    incoming_norm = NormalizedProduct(
        gtin14="03017620422003",
        barcode="3017620422003",
        barcode_format="EAN_13",
        source_product_id="3017620422003",
        source_api_version="v3.6",
        normalization_contract_version="norm-propb-v1",
        normalization_generation=2,
        source_snapshot_hash="a" * 64,
        source_envelope_hash="b" * 64,
        observation_hash_version="obs-v2",
        observation_set_hash="c" * 64,
    )

    # 1. Malformed -> p2_malformed
    assert classify_p2_conflict(bad_cases[0], normalized=incoming_norm, now=now) == "p2_malformed"
    # 2. Fresh active + matching identity -> p2_b_replay_verified
    fresh_match = _make_unit_source_record(now=now)
    assert (
        classify_p2_conflict(fresh_match, normalized=incoming_norm, now=now)
        == "p2_b_replay_verified"
    )
    # 3. Fresh active + mismatched snapshot -> p2_d_blocked (never overwrite fresh record!)
    fresh_mismatch = _make_unit_source_record(now=now, source_snapshot_hash="f" * 64)
    assert classify_p2_conflict(fresh_mismatch, normalized=incoming_norm, now=now) == "p2_d_blocked"
    # 4. Expired active + live unexpired claim -> p2_d_blocked
    assert (
        classify_p2_conflict(
            _make_unit_source_record(
                now=now,
                expires_offset=timedelta(seconds=-1),
                last_refresh_status="in_progress",
                refresh_claim_id=claim_id,
                last_refresh_attempt_at=now,
                refresh_lease_expires_at=now + timedelta(seconds=30),
            ),
            normalized=incoming_norm,
            now=now,
        )
        == "p2_d_blocked"
    )
    # 5. Expired active + active cooldown -> p2_d_blocked
    assert (
        classify_p2_conflict(
            _make_unit_source_record(
                now=now,
                expires_offset=timedelta(seconds=-1),
                last_refresh_status="failed_upstream",
                last_refresh_attempt_at=now - timedelta(minutes=1),
                cooldown_until=now + timedelta(minutes=14),
            ),
            normalized=incoming_norm,
            now=now,
        )
        == "p2_d_blocked"
    )
    # 6. Expired active + higher normalization generation -> p2_d_blocked
    legacy_incoming = NormalizedProduct(
        gtin14="03017620422003",
        barcode="3017620422003",
        barcode_format="EAN_13",
        source_product_id="3017620422003",
        source_api_version="v3",
        normalization_contract_version="norm-m1-v1",
        normalization_generation=1,
    )
    assert (
        classify_p2_conflict(
            _make_unit_source_record(now=now, expires_offset=timedelta(seconds=-1)),
            normalized=legacy_incoming,
            now=now,
        )
        == "p2_d_blocked"
    )
    # 7. Expired active / invalidated + expired lease or expired cooldown -> p2_c_cas_replace
    assert (
        classify_p2_conflict(
            _make_unit_source_record(
                now=now,
                expires_offset=timedelta(seconds=-1),
                last_refresh_status="in_progress",
                refresh_claim_id=claim_id,
                last_refresh_attempt_at=now - timedelta(seconds=60),
                refresh_lease_expires_at=now - timedelta(seconds=1),
            ),
            normalized=incoming_norm,
            now=now,
        )
        == "p2_c_cas_replace"
    )
    assert (
        classify_p2_conflict(
            _make_unit_source_record(
                now=now,
                source_status="invalidated_not_found",
                expires_offset=timedelta(seconds=-1),
                last_refresh_status="failed_rate_limit",
                last_refresh_attempt_at=now - timedelta(seconds=30),
                cooldown_until=None,
            ),
            normalized=incoming_norm,
            now=now,
        )
        == "p2_c_cas_replace"
    )


async def test_attempt_refresh_claim_sql_predicates_and_db_clock_compilation() -> None:
    """Verify Path A/B claim UPDATE emits clock_timestamp(), write_version, and generation fence."""
    executed_statements: list[str] = []
    dialect = postgresql.dialect()
    now = datetime(2026, 12, 20, 12, 0, 0, tzinfo=UTC)
    new_claim = uuid.uuid4()
    prior_claim = uuid.uuid4()

    class _Row:
        def __init__(self, sr: ProductSourceRecord, claim: uuid.UUID) -> None:
            self.id = sr.id
            self.product_id = sr.product_id
            self.source_product_id = sr.source_product_id
            self.write_version = sr.write_version + 1
            self.last_refresh_attempt_at = now
            self.refresh_lease_expires_at = now + timedelta(seconds=45)

    class _Res:
        def __init__(self, row: Any) -> None:
            self._row = row

        def first(self) -> Any:
            return self._row

    class _StubSession:
        def __init__(self, sr: ProductSourceRecord, claim: uuid.UUID) -> None:
            self._sr = sr
            self._claim = claim

        async def execute(self, stmt: Any) -> Any:
            executed_statements.append(str(stmt.compile(dialect=dialect)))
            return _Res(_Row(self._sr, self._claim))

    service = ProductLookupService(
        session_factory=None,  # type: ignore[arg-type]
        off_client=None,  # type: ignore[arg-type]
        worker_contract_version="norm-propb-v1",
    )
    assert service._use_db_clock is True

    sr_path_a = _make_unit_source_record(
        now=now, expires_offset=timedelta(seconds=-10), write_version=3
    )
    id_a = await service._attempt_refresh_claim(
        _StubSession(sr_path_a, new_claim),  # type: ignore[arg-type]
        source_record=sr_path_a,
        claim_id=new_claim,
    )
    assert isinstance(id_a, AttemptIdentity)
    assert id_a.prior_claim_id is None
    assert id_a.expected_write_version == 4
    sql_a = executed_statements[-1]
    assert "clock_timestamp()" in sql_a
    assert "write_version=(product_source_records.write_version +" in sql_a
    assert "normalization_generation <=" in sql_a
    assert "refresh_claim_id IS NULL" in sql_a
    assert "cooldown_until" in sql_a

    sr_path_b = _make_unit_source_record(
        now=now,
        expires_offset=timedelta(seconds=-10),
        last_refresh_status="in_progress",
        refresh_claim_id=prior_claim,
        last_refresh_attempt_at=now - timedelta(minutes=2),
        refresh_lease_expires_at=now - timedelta(seconds=1),
        write_version=7,
    )
    id_b = await service._attempt_refresh_claim(
        _StubSession(sr_path_b, new_claim),  # type: ignore[arg-type]
        source_record=sr_path_b,
        claim_id=new_claim,
    )
    assert id_b is not None
    assert id_b.prior_claim_id == prior_claim
    assert id_b.expected_write_version == 8
    sql_b = executed_statements[-1]
    assert "refresh_claim_id = " in sql_b
    assert "refresh_lease_expires_at <= clock_timestamp()" in sql_b

    with pytest.raises(NormalizationContractRegistryError):
        ProductLookupService(
            session_factory=None,  # type: ignore[arg-type]
            off_client=None,  # type: ignore[arg-type]
            worker_contract_version="nonexistent-v99",
        )


def test_phase3a_v36_fixture_observations_and_payload_hash_roundtrip() -> None:
    """Real Phase 3A v3.6 fixture produces deterministic 21-field hash and raw Decimal JSON."""
    fixture_path = (
        Path(__file__).resolve().parent
        / "fixtures"
        / "off_v3_6"
        / "fixtures"
        / "p3a-g3-01-barilla-spaghetti.json"
    )
    raw_bytes = fixture_path.read_bytes()
    fetched = map_off_v36_product_response(
        raw_body=raw_bytes,
        http_status=200,
        expected_gtin14="08076800195057",
    )
    validated = validate_barcode("8076800195057")
    normalized = normalize_product(fetched, validated_barcode=validated)
    assert normalized.source_api_version == "v3.6"
    assert normalized.normalization_contract_version == "norm-propb-v1"
    assert normalized.normalization_generation == 2
    assert normalized.observation_hash_version == "obs-v2"
    assert normalized.observation_set_hash is not None
    assert len(normalized.nutrition_observations) > 0

    # Roundtrip persisted-shape ProductNutritionObservation rows match hash identically
    orm_obs = [
        ProductNutritionObservation(
            source_record_id=uuid.uuid4(),
            set_kind=item.set_kind,
            set_ordinal=item.set_ordinal,
            observation_ordinal=item.observation_ordinal,
            preparation=item.preparation,
            source_class=item.source_class,
            basis=item.basis,
            raw_nutrient_key=item.raw_nutrient_key,
            raw_basis=item.raw_basis,
            raw_basis_truncated=item.raw_basis_truncated,
            raw_basis_value_type=item.raw_basis_value_type,
            raw_value_text=item.raw_value_text,
            raw_value_numeric=item.raw_value_numeric,
            raw_unit=item.raw_unit,
            raw_modifier=item.raw_modifier,
            modifier=item.modifier,
            value_computed_numeric=item.value_computed_numeric,
            canonical_nutrient_key=item.canonical_nutrient_key,
            canonical_value_numeric=item.canonical_value_numeric,
            canonical_unit=item.canonical_unit,
            eligibility_status=item.eligibility_status,
            notes=item.notes,
        )
        for item in normalized.nutrition_observations
    ]
    assert compute_observation_set_hash(orm_obs) == normalized.observation_set_hash


async def test_branch_b_readonly_verifier_retries_40001_and_rolls_back() -> None:
    """verify_committed_observations_readonly uses REPEATABLE READ READ ONLY, retries 40001, never commits."""
    now = datetime(2026, 12, 20, 12, 0, 0, tzinfo=UTC)
    sr = _make_unit_source_record(
        now=now,
        observation_hash_version="obs-v2",
        observation_set_hash=compute_observation_set_hash(()),
    )

    tx_events: list[str] = []
    exec_opts_seen: list[dict[str, Any]] = []
    attempt_counter = [0]

    class _FakeOrig(Exception):
        def __init__(self, sqlstate: str) -> None:
            self.sqlstate = sqlstate

    class _FakeScalarSeq:
        def __init__(self, items: list[Any]) -> None:
            self._items = items

        def all(self) -> list[Any]:
            return self._items

    class _FakeTx:
        async def commit(self) -> None:
            tx_events.append("commit")

        async def rollback(self) -> None:
            tx_events.append("rollback")

    class _FakeSession:
        async def __aenter__(self) -> _FakeSession:
            return self

        async def __aexit__(self, *args: Any) -> None:
            return None

        async def begin(self) -> _FakeTx:
            attempt_counter[0] += 1
            return _FakeTx()

        async def connection(self, *, execution_options: dict[str, Any]) -> None:
            exec_opts_seen.append(dict(execution_options))
            if attempt_counter[0] == 1:
                raise DBAPIError("SELECT 1", {}, _FakeOrig("40001"))

        async def scalar(self, stmt: Any) -> Any:
            return sr

        async def scalars(self, stmt: Any) -> _FakeScalarSeq:
            return _FakeScalarSeq([])

    service = ProductLookupService(
        session_factory=lambda: _FakeSession(),  # type: ignore[arg-type]
        off_client=None,  # type: ignore[arg-type]
    )
    res = await service.verify_committed_observations_readonly(sr.id)
    assert res.verified is True
    assert res.observation_count == 0
    assert attempt_counter[0] == 2
    assert "commit" not in tx_events
    assert tx_events == ["rollback", "rollback"]
    assert all(
        opt == {"isolation_level": "REPEATABLE READ", "postgresql_readonly": True}
        for opt in exec_opts_seen
    )

    # Mismatched expected hash fails closed with ObservationIntegrityError and rollback
    with pytest.raises(ObservationIntegrityError, match="mismatch"):
        await service.verify_committed_observations_readonly(
            sr.id,
            expected_hash_version="obs-v2",
            expected_hash="0" * 64,
        )
    assert "commit" not in tx_events


async def test_p4_offline_renormalization_lifecycle_and_snapshot_fences() -> None:
    """P4 rotates active claim UUID at -1ms, preserves source_revision, and fences hash corruption."""
    fixture_path = (
        Path(__file__).resolve().parent
        / "fixtures"
        / "off_v3_6"
        / "fixtures"
        / "p3a-g3-01-barilla-spaghetti.json"
    )
    raw_text = fixture_path.read_text(encoding="utf-8")
    fetched = map_off_v36_product_response(
        raw_body=raw_text.encode("utf-8"),
        http_status=200,
        expected_gtin14="08076800195057",
    )
    expected_norm = normalize_product(fetched, validated_barcode=validate_barcode("8076800195057"))

    now = datetime(2026, 12, 20, 12, 0, 0, tzinfo=UTC)
    prior_claim_id = uuid.uuid4()
    product = Product(
        id=uuid.uuid4(),
        gtin14="08076800195057",
        barcode="8076800195057",
        barcode_format="EAN_13",
        product_type="food",
        countries_tags=[],
        languages_tags=[],
        data_quality_errors=[],
        data_quality_warnings=[],
        field_states={},
    )
    sr = _make_unit_source_record(
        now=now,
        source_status="active",
        last_refresh_status="in_progress",
        refresh_claim_id=prior_claim_id,
        last_refresh_attempt_at=now - timedelta(seconds=10),
        refresh_lease_expires_at=now + timedelta(seconds=35),
        source_api_version="v3.6",
        normalization_contract_version="norm-m1-v1",
        normalization_generation=1,
        source_snapshot_hash=fetched.source_snapshot_hash,
        source_envelope_hash=fetched.source_envelope_hash,
        observation_hash_version=None,
        observation_set_hash=None,
        write_version=5,
        source_revision=3,
    )
    sr.product_id = product.id

    captured_obs: list[ProductNutritionObservation] = []
    captured_update_values: list[dict[str, Any]] = []
    tx_events: list[str] = []
    cas_returns_empty = [False]
    tamper_snapshot_hash = [False]

    class _FakeScalarSeq:
        def __init__(self, items: list[Any]) -> None:
            self._items = items

        def all(self) -> list[Any]:
            return self._items

    class _FakeExecResult:
        def __init__(self, row: Any) -> None:
            self._row = row

        def first(self) -> Any:
            return self._row

    class _FakeWriteRow:
        write_version = 6

    class _FakeTx:
        def __init__(self) -> None:
            self.is_active = True

        async def commit(self) -> None:
            self.is_active = False
            tx_events.append("commit")

        async def rollback(self) -> None:
            self.is_active = False
            tx_events.append("rollback")

    class _FakeP4Session:
        def __init__(self) -> None:
            self._scalar_idx = 0

        async def __aenter__(self) -> _FakeP4Session:
            return self

        async def __aexit__(self, *args: Any) -> None:
            return None

        async def begin(self) -> _FakeTx:
            return _FakeTx()

        def add_all(self, objs: list[Any]) -> None:
            for obj in objs:
                if isinstance(obj, ProductNutritionObservation):
                    captured_obs.append(obj)

        async def flush(self) -> None:
            return None

        async def scalar(self, stmt: Any) -> Any:
            self._scalar_idx += 1
            sql = str(stmt)
            if "CAST(" in sql:
                return raw_text
            if "FROM product_source_records" in sql and "product_source_records.product_id" in sql:
                if self._scalar_idx == 1:
                    return product.id
                return sr
            if "FROM product_source_records" in sql:
                return sr
            if "FROM products" in sql:
                return product
            return None

        async def scalars(self, stmt: Any) -> _FakeScalarSeq:
            return _FakeScalarSeq(captured_obs)

        async def execute(self, stmt: Any) -> Any:
            sql = str(stmt)
            if sql.startswith("UPDATE product_source_records"):
                params = stmt.compile().params
                captured_update_values.append(params)
                if cas_returns_empty[0]:
                    return _FakeExecResult(None)
                sr.normalization_contract_version = expected_norm.normalization_contract_version
                sr.normalization_generation = expected_norm.normalization_generation
                sr.observation_hash_version = expected_norm.observation_hash_version
                sr.observation_set_hash = expected_norm.observation_set_hash
                sr.write_version = 6
                return _FakeExecResult(_FakeWriteRow())
            return _FakeExecResult(None)

    service = ProductLookupService(
        session_factory=lambda: _FakeP4Session(),  # type: ignore[arg-type]
        off_client=None,  # type: ignore[arg-type]
        now_fn=lambda: now,
        worker_contract_version="norm-propb-v1",
        scoring_compute_enabled=False,
    )

    result = await service.renormalize_source_record_offline(sr.id)
    assert result.source_revision == 3
    assert result.prior_normalization_generation == 1
    assert result.new_normalization_generation == 2
    assert result.write_version == 6
    assert result.rotated_claim_id is not None
    assert result.rotated_claim_id != prior_claim_id
    assert result.observation_set_hash == expected_norm.observation_set_hash
    assert tx_events == ["commit"]
    assert (
        compute_source_snapshot_hash(fetched.raw_payload["product"]) == fetched.source_snapshot_hash
    )

    # Verify -1ms lease expiry and preserved source_revision / last_refresh_status in UPDATE params
    upd = captured_update_values[-1]
    assert upd["source_revision"] == 3
    assert upd["last_refresh_status"] == "in_progress"
    assert upd["refresh_lease_expires_at"] == now - timedelta(milliseconds=1)

    # Attempting downgrade 2 -> 1 fences cleanly with rollback
    tx_events.clear()
    with pytest.raises(OfflineRenormalizationFencedError, match="downgrade"):
        await service.renormalize_source_record_offline(sr.id, target_contract_version="norm-m1-v1")
    assert tx_events == ["rollback"]

    # Snapshot hash tamper fails closed before writing
    tx_events.clear()
    sr.normalization_generation = 1
    sr.normalization_contract_version = "norm-m1-v1"
    sr.source_snapshot_hash = "d" * 64
    tamper_snapshot_hash[0] = True
    with pytest.raises(ObservationIntegrityError, match="snapshot hash mismatch"):
        await service.renormalize_source_record_offline(
            sr.id, target_contract_version="norm-propb-v1"
        )
    assert tx_events == ["rollback"]

    # CAS loss fails closed with OfflineRenormalizationFencedError
    tx_events.clear()
    sr.source_snapshot_hash = fetched.source_snapshot_hash
    cas_returns_empty[0] = True
    with pytest.raises(OfflineRenormalizationFencedError, match="concurrent writer"):
        await service.renormalize_source_record_offline(
            sr.id, target_contract_version="norm-propb-v1"
        )
    assert tx_events == ["rollback"]


async def test_p2b_pre_rollback_materialization_and_branch_d_cooldown_separation() -> None:
    """Verify P2b materializes DTO before tx.rollback() and Branch D preserves attempt history."""
    fixture_path = (
        Path(__file__).resolve().parent
        / "fixtures"
        / "off_v3_6"
        / "fixtures"
        / "p3a-g3-01-barilla-spaghetti.json"
    )
    raw_bytes = fixture_path.read_bytes()
    fetched = map_off_v36_product_response(
        raw_body=raw_bytes,
        http_status=200,
        expected_gtin14="08076800195057",
    )
    validated = validate_barcode("8076800195057")
    normalized = normalize_product(fetched, validated_barcode=validated)

    now = datetime(2026, 12, 20, 14, 0, 0, tzinfo=UTC)
    existing_prod = Product(
        id=uuid.uuid4(),
        gtin14="08076800195057",
        barcode="8076800195057",
        barcode_format="EAN_13",
        product_type="food",
        name="Barilla Spaghetti",
        countries_tags=[],
        languages_tags=[],
        data_quality_errors=[],
        data_quality_warnings=[],
        field_states={"nutrition": "known"},
    )
    existing_prod.nutrition_facts = []
    existing_prod.ingredients = []
    existing_prod.allergens = []

    existing_sr = _make_unit_source_record(
        now=now,
        source_status="active",
        expires_offset=timedelta(days=5),
        last_refresh_status="success",
        source_api_version="v3.6",
        normalization_contract_version="norm-propb-v1",
        normalization_generation=2,
        source_snapshot_hash=normalized.source_snapshot_hash,
        source_envelope_hash=normalized.source_envelope_hash,
        observation_hash_version=normalized.observation_hash_version,
        observation_set_hash=normalized.observation_set_hash,
    )
    existing_sr.product_id = existing_prod.id
    orm_obs = [
        ProductNutritionObservation(
            source_record_id=existing_sr.id,
            set_kind=item.set_kind,
            set_ordinal=item.set_ordinal,
            observation_ordinal=item.observation_ordinal,
            preparation=item.preparation,
            source_class=item.source_class,
            basis=item.basis,
            raw_nutrient_key=item.raw_nutrient_key,
            raw_basis=item.raw_basis,
            raw_basis_truncated=item.raw_basis_truncated,
            raw_basis_value_type=item.raw_basis_value_type,
            raw_value_text=item.raw_value_text,
            raw_value_numeric=item.raw_value_numeric,
            raw_unit=item.raw_unit,
            raw_modifier=item.raw_modifier,
            modifier=item.modifier,
            value_computed_numeric=item.value_computed_numeric,
            canonical_nutrient_key=item.canonical_nutrient_key,
            canonical_value_numeric=item.canonical_value_numeric,
            canonical_unit=item.canonical_unit,
            eligibility_status=item.eligibility_status,
            notes=item.notes,
        )
        for item in normalized.nutrition_observations
    ]

    tx_events: list[str] = []

    class _FakeScalarSeq:
        def __init__(self, items: list[Any]) -> None:
            self._items = items

        def one(self) -> Any:
            return self._items[0]

        def all(self) -> list[Any]:
            return self._items

    class _FakeExecResult:
        def __init__(self, *, scalar_val: Any = None, row: Any = None) -> None:
            self._scalar = scalar_val
            self._row = row

        def scalar_one(self) -> Any:
            return self._scalar

        def first(self) -> Any:
            return self._row

    class _FakeTx:
        def __init__(self) -> None:
            self.is_active = True

        async def commit(self) -> None:
            self.is_active = False
            tx_events.append("commit")

        async def rollback(self) -> None:
            self.is_active = False
            tx_events.append("rollback")

    class _FakeP2bSession:
        async def __aenter__(self) -> _FakeP2bSession:
            return self

        async def __aexit__(self, *args: Any) -> None:
            return None

        async def begin(self) -> _FakeTx:
            return _FakeTx()

        async def execute(self, stmt: Any) -> Any:
            sql = str(stmt)
            if "INSERT INTO products" in sql:
                return _FakeExecResult()
            if "FOR NO KEY UPDATE" in sql:
                return _FakeExecResult(scalar_val=existing_prod.id)
            if "INSERT INTO product_source_records" in sql:
                # Simulate conflict -> returns None so Step 4 runs
                return _FakeExecResult(row=None)
            return _FakeExecResult()

        async def scalars(self, stmt: Any) -> _FakeScalarSeq:
            sql = str(stmt)
            if "FROM product_nutrition_observations" in sql:
                return _FakeScalarSeq(orm_obs)
            return _FakeScalarSeq([existing_sr])

        async def scalar(self, stmt: Any) -> Any:
            sql = str(stmt)
            if "FROM product_source_records" in sql:
                return existing_sr
            if "FROM products" in sql:
                return existing_prod
            return None

    service = ProductLookupService(
        session_factory=lambda: _FakeP2bSession(),  # type: ignore[arg-type]
        off_client=None,  # type: ignore[arg-type]
        now_fn=lambda: now,
        worker_contract_version="norm-propb-v1",
    )

    replayed = await service._persist_cache_miss_or_p2_conflict(
        fetched=fetched,
        normalized=normalized,
        outcome="found_with_warnings",
        validated=validated,
        miss_attempt_started_at=now - timedelta(seconds=1),
    )
    assert isinstance(replayed, ProductLookupResult)
    assert replayed.cache_status == "fresh_hit"
    assert replayed.name == "Barilla Spaghetti"
    assert tx_events == ["rollback"]

    # Branch D: local rate limit preserves last_refresh_attempt_at and keeps cooldown_until=None
    branch_d_updates: list[dict[str, Any]] = []
    added_logs: list[Any] = []
    claimed_at = now - timedelta(seconds=2)

    class _FakeBranchDSession:
        async def __aenter__(self) -> _FakeBranchDSession:
            return self

        async def __aexit__(self, *args: Any) -> None:
            return None

        async def begin(self) -> _FakeTx:
            return _FakeTx()

        def add(self, obj: Any) -> None:
            added_logs.append(obj)

        async def execute(self, stmt: Any) -> Any:
            sql = str(stmt)
            if sql.startswith("UPDATE product_source_records"):
                branch_d_updates.append(stmt.compile().params)
                return _FakeExecResult(scalar_val=existing_prod.id)
            return _FakeExecResult()

        async def scalar(self, stmt: Any) -> Any:
            sql = str(stmt)
            if "FROM products" in sql:
                return existing_prod
            if "FROM product_source_records" in sql:
                return existing_sr
            return None

        def scalar_one_or_none(self) -> Any:
            return existing_prod.id

    class _FakeScalarOneExecSession(_FakeBranchDSession):
        async def execute(self, stmt: Any) -> Any:
            sql = str(stmt)
            if sql.startswith("UPDATE product_source_records"):
                branch_d_updates.append(stmt.compile().params)

                class _ReturningScalar:
                    def scalar_one_or_none(self_inner) -> uuid.UUID:
                        return existing_prod.id

                return _ReturningScalar()
            return _FakeExecResult()

    branch_d_service = ProductLookupService(
        session_factory=lambda: _FakeScalarOneExecSession(),  # type: ignore[arg-type]
        off_client=None,  # type: ignore[arg-type]
        now_fn=lambda: now,
        worker_contract_version="norm-propb-v1",
    )
    identity = AttemptIdentity(
        attempt_token=uuid.uuid4(),
        record_id=existing_sr.id,
        product_id=existing_prod.id,
        source_product_id="8076800195057",
        prior_source_status="active",
        prior_claim_id=None,
        prior_refresh_attempt_at=None,
        prior_refresh_lease_expires_at=None,
        prior_last_refresh_status="success",
        prior_cooldown_until=None,
        prior_source_api_version="v3.6",
        prior_source_revision=1,
        prior_source_snapshot_hash=existing_sr.source_snapshot_hash,
        prior_source_envelope_hash=existing_sr.source_envelope_hash,
        prior_normalization_contract_version="norm-propb-v1",
        prior_normalization_generation=2,
        prior_observation_hash_version="obs-v2",
        prior_observation_set_hash=existing_sr.observation_set_hash,
        expected_write_version=2,
        claimed_attempt_at=claimed_at,
        claimed_lease_expires_at=now + timedelta(seconds=43),
    )

    tx_events.clear()
    local_rl = classify_off_failure(
        OFFRateLimitError("Local cap", retry_after_seconds=30, is_local_limit=True)
    )
    res_d = await branch_d_service._persist_fenced_refresh_failure(
        identity=identity,
        classification=local_rl,
        validated=validated,
        response_ms=5,
    )
    assert res_d.cache_status == "stale_fallback"
    assert tx_events == ["commit"]
    assert branch_d_updates[-1]["last_refresh_attempt_at"] == claimed_at
    assert branch_d_updates[-1]["cooldown_until"] is None

    # Remote upstream failure sets cooldown_until while still preserving last_refresh_attempt_at
    tx_events.clear()
    remote_fail = classify_off_failure(OFFUpstreamError("503", http_status=503))
    await branch_d_service._persist_fenced_refresh_failure(
        identity=identity,
        classification=remote_fail,
        validated=validated,
        response_ms=5,
    )
    assert branch_d_updates[-1]["last_refresh_attempt_at"] == claimed_at
    assert branch_d_updates[-1]["cooldown_until"] == now + timedelta(minutes=15)
