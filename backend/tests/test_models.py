"""Tests for M1 SQLAlchemy ORM models, relationships, and DB constraints."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from typing import TYPE_CHECKING, Any

import pytest
from sqlalchemy import CHAR, CheckConstraint, inspect, pool, select, text
from sqlalchemy.exc import IntegrityError, OperationalError
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine
from sqlalchemy.orm import configure_mappers

import app.models  # noqa: F401
from app.config import settings
from app.db.base import Base
from app.models import (
    DataProvenanceLog,
    Product,
    ProductAllergen,
    ProductIngredient,
    ProductNutrition,
    ProductNutritionObservation,
    ProductSourceRecord,
    ScoringResultRecord,
)

if TYPE_CHECKING:
    from collections.abc import AsyncIterator


def _check_constraint_names(table_name: str) -> set[str]:
    table = Base.metadata.tables[table_name]
    return {
        c.name for c in table.constraints if isinstance(c, CheckConstraint) and c.name is not None
    }


def _unique_constraint_names(table_name: str) -> set[str]:
    table = Base.metadata.tables[table_name]
    return {c.name for c in table.constraints if c.name and c.name.startswith("uq_")}


def test_metadata_registers_all_stage3b_tables() -> None:
    """Ensure Base.metadata registers all ten tables including ai_budget_counters."""
    configure_mappers()
    assert sorted(Base.metadata.tables.keys()) == [
        "ai_budget_counters",
        "ai_scoring_evaluations",
        "data_provenance_log",
        "product_allergens",
        "product_ingredients",
        "product_nutrition",
        "product_nutrition_observations",
        "product_source_records",
        "products",
        "scoring_results",
    ]


def test_product_columns_constraints_and_relationships() -> None:
    """Verify canonical identity columns, source completeness isolation, and relationships."""
    products = Base.metadata.tables["products"]
    assert isinstance(products.c.gtin14.type, CHAR)
    assert products.c.gtin14.type.length == 14
    assert "source_completeness_score" in products.c
    assert "source_completeness_origin" in products.c
    assert "completeness_score" not in products.c

    assert "uq_products_gtin14" in _unique_constraint_names("products")
    assert {idx.name for idx in products.indexes} >= {
        "ix_products_barcode",
        "ix_products_current_scoring_result_id",
    }
    assert "current_scoring_result_id" in products.c
    assert "current_scoring_result_id" not in Base.metadata.tables["product_source_records"].c
    assert {
        "ck_products_barcode_format",
        "ck_products_product_type",
        "ck_products_source_completeness_score",
    }.issubset(_check_constraint_names("products"))

    mapper = inspect(Product)
    expected_rels = {
        "nutrition_facts": ProductNutrition,
        "ingredients": ProductIngredient,
        "allergens": ProductAllergen,
        "source_records": ProductSourceRecord,
        "provenance_logs": DataProvenanceLog,
        "scoring_results": ScoringResultRecord,
    }
    for rel_name, target_cls in expected_rels.items():
        rel = mapper.relationships[rel_name]
        assert rel.mapper.class_ is target_cls
        assert rel.passive_deletes is True
        if rel_name == "provenance_logs":
            assert "delete-orphan" not in rel.cascade
        else:
            assert "delete-orphan" in rel.cascade
    assert mapper.relationships["current_scoring_result"].mapper.class_ is ScoringResultRecord


def test_nutrition_and_source_record_constraints_declared() -> None:
    """Verify provenance CHECK constraints, fencing column, and log barcode sizing."""
    nutrition_checks = _check_constraint_names("product_nutrition")
    assert {
        "ck_product_nutrition_basis",
        "ck_product_nutrition_value_origin",
        "ck_product_nutrition_data_state",
        "ck_product_nutrition_none_origin_null_value",
        "ck_product_nutrition_state_origin_value",
        "ck_product_nutrition_nonnegative_value",
        "ck_product_nutrition_value_magnitude",
    }.issubset(nutrition_checks)
    assert Base.metadata.tables["product_nutrition"].c.value_numeric.type.precision is None
    assert Base.metadata.tables["product_nutrition"].c.value_numeric.type.scale is None
    assert "uq_product_nutrition_key_basis" in _unique_constraint_names("product_nutrition")

    allergen_checks = _check_constraint_names("product_allergens")
    assert {
        "ck_product_allergens_status",
        "ck_product_allergens_source",
        "ck_product_allergens_free_from_declared",
    }.issubset(allergen_checks)
    assert "uq_product_allergens_tag_status" in _unique_constraint_names("product_allergens")

    source_table = Base.metadata.tables["product_source_records"]
    assert "refresh_claim_id" in source_table.c
    assert "refresh_lease_expires_at" in source_table.c
    assert "cooldown_until" in source_table.c
    assert "write_version" in source_table.c
    assert "source_revision" in source_table.c
    assert "normalization_generation" in source_table.c
    assert "observation_set_hash" in source_table.c
    assert "source_status" in source_table.c
    assert "source_warnings" in source_table.c
    assert {
        "ck_source_record_source_status",
        "ck_source_record_last_refresh_status",
        "ck_source_record_claim_state_consistency",
        "ck_source_record_api_version",
        "ck_source_record_source_revision_positive",
        "ck_source_record_normalization_generation_positive",
        "ck_source_record_write_version_positive",
        "ck_source_record_obs_hash_pair",
        "ck_source_record_hash_formats",
    }.issubset(_check_constraint_names("product_source_records"))

    obs_table = Base.metadata.tables["product_nutrition_observations"]
    assert len(obs_table.c) == 24
    assert "uq_obs_source_set_obs_ordinal" in _unique_constraint_names(
        "product_nutrition_observations"
    )
    assert len(_check_constraint_names("product_nutrition_observations")) == 22
    assert inspect(ProductSourceRecord).relationships["observations"].mapper.class_ is (
        ProductNutritionObservation
    )

    provenance_table = Base.metadata.tables["data_provenance_log"]
    assert provenance_table.c.barcode.type.length == 64
    assert isinstance(provenance_table.c.gtin14.type, CHAR)
    assert provenance_table.c.gtin14.type.length == 14
    assert {"ix_provenance_barcode", "ix_provenance_gtin14", "ix_provenance_fetched_at"}.issubset(
        {idx.name for idx in provenance_table.indexes}
    )


async def _get_live_session() -> AsyncIterator[AsyncSession]:
    """Yield a NullPool-backed async session wrapped in a rolled-back transaction."""
    test_engine = create_async_engine(settings.database_url, poolclass=pool.NullPool)
    try:
        conn = await test_engine.connect()
    except (OperationalError, OSError) as exc:
        await test_engine.dispose()
        pytest.skip(
            f"PostgreSQL 16 not reachable at {settings.database_url} "
            f"(start with 'docker compose up -d db'): {exc}"
        )

    trans = await conn.begin()
    session = AsyncSession(bind=conn, expire_on_commit=False)
    try:
        table_exists = await conn.scalar(text("SELECT to_regclass('public.products')"))
        if table_exists is None:
            pytest.skip("M1 schema migration 0001 has not been applied to PostgreSQL yet.")
        yield session
    finally:
        await session.close()
        if trans.is_active:
            await trans.rollback()
        await conn.close()
        await test_engine.dispose()


def _make_sample_product(gtin14: str = "03017620422003", barcode: str = "3017620422003") -> Product:
    return Product(
        gtin14=gtin14,
        barcode=barcode,
        barcode_format="EAN_13",
        product_type="food",
        name="Sample Product",
        source_completeness_score=Decimal("0.8500"),
        source_completeness_origin="open_food_facts_checklist",
    )


async def _assert_nutrition_invariant_fails(
    product: Product,
    **kwargs: Any,
) -> None:
    async for session in _get_live_session():
        session.add(product)
        await session.flush()
        with pytest.raises(IntegrityError):
            async with session.begin_nested():
                session.add(ProductNutrition(product_id=product.id, **kwargs))
                await session.flush()


async def test_live_db_relationships_and_cascade_semantics() -> None:
    """Verify ORM round-trip, conflicting number retention, and cascade/SET NULL rules."""
    async for session in _get_live_session():
        now = datetime.now(UTC)
        product = _make_sample_product()
        product.nutrition_facts = [
            ProductNutrition(
                nutrient_key="sugars",
                basis="100g",
                value_numeric=Decimal("56.3000"),
                unit="g",
                data_state="known",
                value_origin="inferred",
            ),
            ProductNutrition(
                nutrient_key="energy_kcal",
                basis="100g",
                value_numeric=Decimal("539.0000"),
                unit="kcal",
                data_state="conflicting",
                value_origin="inferred",
                notes="energy_kcal_kj_mismatch",
            ),
            ProductNutrition(
                nutrient_key="fiber",
                basis="100g",
                value_numeric=None,
                unit=None,
                data_state="unknown",
                value_origin="none",
            ),
            ProductNutrition(
                nutrient_key="sodium",
                basis="100g",
                value_numeric=None,
                unit=None,
                data_state="invalid",
                value_origin="declared",
                raw_value_text="120",
                raw_unit="kg",
            ),
        ]
        product.ingredients = [
            ProductIngredient(
                language="en",
                raw_text="Sugar, Palm Oil",
                parsed_items=[{"id": "en:sugar", "text": "Sugar"}],
                parse_status="parsed",
            )
        ]
        product.allergens = [
            ProductAllergen(
                allergen_tag="__all__",
                allergen_name="Allergens",
                status="unknown",
                source="off_tag",
            )
        ]
        product.source_records = [
            ProductSourceRecord(
                source_product_id="3017620422003",
                source_api_version="v3",
                source_schema_version=1004,
                retrieved_at=now,
                normalized_at=now,
                expires_at=now + timedelta(days=30),
                last_refresh_status="success",
                refresh_claim_id=None,
                raw_payload={"code": "3017620422003"},
            )
        ]
        log_entry = DataProvenanceLog(
            product=product,
            barcode="03017620422003",
            gtin14="03017620422003",
            outcome="found",
            http_status=200,
        )
        session.add_all([product, log_entry])
        await session.flush()

        log_id = log_entry.id
        await session.delete(product)
        await session.flush()

        # Child tables cascade delete; audit log stays with NULL product_id
        remaining_nutrition = await session.scalar(
            text("SELECT count(*) FROM product_nutrition WHERE product_id = :pid"),
            {"pid": product.id},
        )
        assert remaining_nutrition == 0
        preserved_product_id = await session.scalar(
            text("SELECT product_id FROM data_provenance_log WHERE id = :lid"),
            {"lid": log_id},
        )
        assert preserved_product_id is None


@pytest.mark.parametrize(
    "bad_row",
    [
        # value_origin = 'none' with non-null numeric value
        {
            "nutrient_key": "fiber",
            "basis": "100g",
            "value_numeric": Decimal("1.0"),
            "data_state": "unknown",
            "value_origin": "none",
        },
        # known cannot have value_origin = 'none' or NULL numeric value
        {
            "nutrient_key": "fat",
            "basis": "100g",
            "value_numeric": None,
            "data_state": "known",
            "value_origin": "declared",
        },
        # conflicting cannot have NULL numeric value or derived origin
        {
            "nutrient_key": "energy_kcal",
            "basis": "100g",
            "value_numeric": Decimal("100.0"),
            "data_state": "conflicting",
            "value_origin": "derived",
        },
        # invalid cannot hold parsed numeric value
        {
            "nutrient_key": "sodium",
            "basis": "100g",
            "value_numeric": Decimal("5.0"),
            "data_state": "invalid",
            "value_origin": "inferred",
        },
        # known and conflicting values must be non-negative
        {
            "nutrient_key": "fat",
            "basis": "100g",
            "value_numeric": Decimal("-0.5"),
            "data_state": "known",
            "value_origin": "inferred",
        },
        {
            "nutrient_key": "sugars",
            "basis": "100g",
            "value_numeric": Decimal("-1.0"),
            "data_state": "conflicting",
            "value_origin": "declared",
        },
    ],
)
async def test_live_db_rejects_invalid_nutrition_invariants(bad_row: dict[str, Any]) -> None:
    """Verify PostgreSQL CHECK constraints enforce nutrition provenance invariants."""
    await _assert_nutrition_invariant_fails(_make_sample_product(), **bad_row)


async def test_live_db_allows_zero_nutrition_when_explicitly_known() -> None:
    """Verify zero is permitted for genuinely known/conflicting rows while negative fails."""
    async for session in _get_live_session():
        product = _make_sample_product()
        product.nutrition_facts = [
            ProductNutrition(
                nutrient_key="trans_fat",
                basis="100g",
                value_numeric=Decimal("0.0000"),
                unit="g",
                data_state="known",
                value_origin="declared",
            )
        ]
        session.add(product)
        await session.flush()


async def test_live_db_allows_fine_precision_and_rejects_magnitude_overflow() -> None:
    """Verify unconstrained NUMERIC preserves >4 decimal places while enforcing <10^8."""
    async for session in _get_live_session():
        ver = await session.scalar(text("SELECT version_num FROM alembic_version"))
        if ver not in ("0002", "0003", "0004", "0005", "0006", "0007"):
            pytest.skip("Migration 0002+ has not been applied to public schema.")

        product = _make_sample_product()
        product.nutrition_facts = [
            ProductNutrition(
                nutrient_key="vitamin_d3",
                basis="100g",
                value_numeric=Decimal("0.0000000013125"),
                unit="g",
                data_state="known",
                value_origin="inferred",
            ),
            ProductNutrition(
                nutrient_key="energy_kj",
                basis="100g",
                value_numeric=Decimal("99999999.99995"),
                unit="kJ",
                data_state="known",
                value_origin="inferred",
            ),
        ]
        session.add(product)
        await session.flush()
        pid = product.id
        session.expire_all()
        loaded_d3 = await session.scalar(
            select(ProductNutrition).where(
                ProductNutrition.product_id == pid,
                ProductNutrition.nutrient_key == "vitamin_d3",
            )
        )
        assert loaded_d3 is not None
        assert loaded_d3.value_numeric == Decimal("0.0000000013125")
        loaded_kj = await session.scalar(
            select(ProductNutrition).where(
                ProductNutrition.product_id == pid,
                ProductNutrition.nutrient_key == "energy_kj",
            )
        )
        assert loaded_kj is not None
        assert loaded_kj.value_numeric == Decimal("99999999.99995")

    await _assert_nutrition_invariant_fails(
        _make_sample_product(gtin14="03017620422010", barcode="3017620422010"),
        nutrient_key="energy_kj",
        basis="100g",
        value_numeric=Decimal("100000000"),
        data_state="known",
        value_origin="inferred",
    )
    await _assert_nutrition_invariant_fails(
        _make_sample_product(gtin14="03017620422011", barcode="3017620422011"),
        nutrient_key="vitamin_d3",
        basis="100g",
        value_numeric=Decimal("-0.000000001"),
        data_state="known",
        value_origin="declared",
    )


async def test_live_db_enforces_allergen_free_from_and_preserves_conflicts() -> None:
    """Verify free_from requires declared source while different statuses remain preservable."""
    async for session in _get_live_session():
        product = _make_sample_product()
        session.add(product)
        await session.flush()

        for bad_source in ("inferred", "off_tag"):
            with pytest.raises(IntegrityError):
                async with session.begin_nested():
                    session.add(
                        ProductAllergen(
                            product_id=product.id,
                            allergen_tag="en:milk",
                            allergen_name="Milk",
                            status="free_from",
                            source=bad_source,
                        )
                    )
                    await session.flush()

        # Declared free_from and conflicting contains status for same tag are both persisted
        session.add_all(
            [
                ProductAllergen(
                    product_id=product.id,
                    allergen_tag="en:milk",
                    allergen_name="Milk",
                    status="free_from",
                    source="declared",
                ),
                ProductAllergen(
                    product_id=product.id,
                    allergen_tag="en:milk",
                    allergen_name="Milk",
                    status="contains",
                    source="off_tag",
                ),
            ]
        )
        await session.flush()


async def test_live_db_enforces_source_record_in_progress_lease_fields() -> None:
    """Verify in_progress refresh status requires both refresh_claim_id and timestamp."""
    async for session in _get_live_session():
        now = datetime.now(UTC)
        product = _make_sample_product()
        session.add(product)
        await session.flush()

        base_kwargs = {
            "product_id": product.id,
            "source_product_id": "3017620422003",
            "source_api_version": "v3",
            "retrieved_at": now,
            "normalized_at": now,
            "expires_at": now + timedelta(days=30),
            "last_refresh_status": "in_progress",
            "raw_payload": {"code": "3017620422003"},
        }

        with pytest.raises(IntegrityError):
            async with session.begin_nested():
                session.add(
                    ProductSourceRecord(
                        **base_kwargs,
                        refresh_claim_id=None,
                        last_refresh_attempt_at=now,
                    )
                )
                await session.flush()

        with pytest.raises(IntegrityError):
            async with session.begin_nested():
                session.add(
                    ProductSourceRecord(
                        **base_kwargs,
                        refresh_claim_id=uuid.uuid4(),
                        last_refresh_attempt_at=None,
                    )
                )
                await session.flush()

        with pytest.raises(IntegrityError):
            async with session.begin_nested():
                session.add(
                    ProductSourceRecord(
                        **base_kwargs,
                        refresh_claim_id=uuid.uuid4(),
                        last_refresh_attempt_at=now,
                        refresh_lease_expires_at=None,
                    )
                )
                await session.flush()

        with pytest.raises(IntegrityError):
            async with session.begin_nested():
                session.add(
                    ProductSourceRecord(
                        product_id=product.id,
                        source_product_id="3017620422003",
                        source_api_version="v3",
                        retrieved_at=now,
                        normalized_at=now,
                        expires_at=now + timedelta(days=30),
                        last_refresh_status="success",
                        refresh_claim_id=uuid.uuid4(),
                        raw_payload={"code": "3017620422003"},
                    )
                )
                await session.flush()

        session.add(
            ProductSourceRecord(
                **base_kwargs,
                refresh_claim_id=uuid.uuid4(),
                last_refresh_attempt_at=now,
                refresh_lease_expires_at=now + timedelta(seconds=45),
            )
        )
        await session.flush()


async def test_live_db_enforces_product_gtin14_uniqueness_and_checks() -> None:
    """Verify PostgreSQL rejects duplicate gtin14, unsupported barcode_format, and non-food."""
    async for session in _get_live_session():
        session.add(_make_sample_product())
        await session.flush()

        with pytest.raises(IntegrityError):
            async with session.begin_nested():
                session.add(_make_sample_product(barcode="03017620422003"))
                await session.flush()

        with pytest.raises(IntegrityError):
            async with session.begin_nested():
                session.add(
                    Product(
                        gtin14="00012345678905",
                        barcode="12345678",
                        barcode_format="UPC_E",
                        product_type="food",
                    )
                )
                await session.flush()

        with pytest.raises(IntegrityError):
            async with session.begin_nested():
                session.add(
                    Product(
                        gtin14="00012345678905",
                        barcode="00012345678905",
                        barcode_format="GTIN_14",
                        product_type="cosmetic",
                    )
                )
                await session.flush()
