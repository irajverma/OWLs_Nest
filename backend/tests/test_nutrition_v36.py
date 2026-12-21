"""Offline unit and 20-fixture Phase 3A tests for Proposal B v3.6 nutrition & provenance."""

from __future__ import annotations

import json
import pathlib
from decimal import Decimal

import pytest

from app.integrations.open_food_facts.bounded_json import compute_observation_set_hash
from app.integrations.open_food_facts.mapper import map_off_v36_product_response
from app.services.barcode import to_gtin14
from app.services.normalisation import extract_category_tags_source_summary, normalize_product
from app.services.normalization_types import (
    CONTRACT_REGISTRY,
    NormalizedProduct,
    resolve_normalization_contract,
)
from app.services.nutrition_v36 import normalize_v36_nutrition

_FIXTURES_DIR = pathlib.Path(__file__).resolve().parent / "fixtures" / "off_v3_6"


def test_contract_registry_bijection() -> None:
    """CONTRACT_REGISTRY strictly separates ingestion contracts from scoring versions."""
    assert CONTRACT_REGISTRY == {"norm-m1-v1": 1, "norm-propb-v1": 2}
    assert resolve_normalization_contract("norm-m1-v1") == 1
    assert resolve_normalization_contract("norm-propb-v1") == 2
    with pytest.raises(ValueError):
        resolve_normalization_contract("v1.0.0")


def test_category_tags_source_summary_preserves_manufacturer_and_unknown_sources() -> None:
    """Ingestion provenance distinguishes manufacturer from packager and retains unknown keys."""
    warnings: list[str] = []
    summary = extract_category_tags_source_summary(
        {
            "categories": {
                "user": {"tags": ["en:foods"]},
                "manufacturer": {"tags": ["en:pastas"]},
                "packager": {"tags": ["en:snacks"]},
                "category_properties": {"tags": ["en:dry-foods"]},
                "packaging": {"tags": ["en:packaged-pastas"]},
                "rules": {"tags": ["en:cereals"]},
                "ml": {"tags": ["en:pasta-shapes"]},
                "categories": {"tags": ["en:legacy-cat"]},
                "product_type": {"tags": ["en:legacy-type"]},
                "inferred": {"tags": ["en:legacy-inferred"]},
                "future_vendor_ai": {"tags": ["en:ai-cereals"]},
            }
        },
        warnings,
    )
    assert summary.raw_state == "present"
    assert summary.has_manufacturer is True
    assert summary.has_unknown_sources is True
    assert summary.unknown_source_keys == (
        "categories",
        "future_vendor_ai",
        "inferred",
        "product_type",
    )
    assert summary.recognized_classes == (
        "category_properties",
        "manufacturer",
        "ml",
        "packager",
        "packaging",
        "rules",
        "user",
    )
    assert dict(summary.tag_sources) == {
        "en:ai-cereals": ("unknown_source:future_vendor_ai",),
        "en:cereals": ("rules",),
        "en:dry-foods": ("category_properties",),
        "en:foods": ("user",),
        "en:legacy-cat": ("unknown_source:categories",),
        "en:legacy-inferred": ("unknown_source:inferred",),
        "en:legacy-type": ("unknown_source:product_type",),
        "en:packaged-pastas": ("packaging",),
        "en:pasta-shapes": ("ml",),
        "en:pastas": ("manufacturer",),
        "en:snacks": ("packager",),
    }
    assert "category_provenance_manufacturer_non_allowlisted" in warnings
    for unk in ("categories", "future_vendor_ai", "inferred", "product_type"):
        assert f"category_provenance_unknown_source:{unk}" in warnings


def test_v36_d020_kg_conversion_trace_precision_and_bounds() -> None:
    """D-020 kg->g conversion, 24-frac trace precision, and 100g mass ceiling work cleanly."""
    res = normalize_v36_nutrition(
        {
            "aggregated_set": {
                "nutrients": {
                    "carbohydrates": {
                        "value": Decimal("0.005"),
                        "unit": "kg",
                        "source": "packaging",
                        "source_per": "100g",
                    },
                    "vitamin-d": {
                        "value": Decimal("3.57"),
                        "unit": "µg",
                        "source": "packaging",
                        "source_per": "100g",
                    },
                    "sugars": {
                        "value": Decimal("1"),
                        "unit": "kg",
                        "source": "packaging",
                        "source_per": "100g",
                    },
                }
            }
        }
    )
    by_key = {(i.nutrient_key, i.basis): i for i in res.items}
    assert by_key[("carbohydrates", "100g")].data_state == "known"
    assert by_key[("carbohydrates", "100g")].value_numeric == Decimal("5.0000")
    assert by_key[("carbohydrates", "100g")].value_origin == "declared"
    assert by_key[("vitamin_d", "100g")].data_state == "known"
    assert by_key[("vitamin_d", "100g")].value_numeric == Decimal("0.00000357")
    assert by_key[("sugars", "100g")].data_state == "invalid"
    assert by_key[("sugars", "100g")].value_numeric is None

    obs_by_raw = {o.raw_nutrient_key: o for o in res.observations}
    assert obs_by_raw["sugars"].eligibility_status == "invalid"
    assert obs_by_raw["sugars"].notes == "exceeds_100g_mass_bound"
    assert res.observation_hash_version == "obs-v2"
    assert res.observation_set_hash == compute_observation_set_hash(res.observations)


def test_v36_estimate_modifiers_prepared_and_mixed_bases_handled_safely() -> None:
    """Estimates, modifiers, value_computed overrides, prepared sets, and mixed bases fail safely."""
    res = normalize_v36_nutrition(
        {
            "aggregated_set": {
                "nutrients": {
                    "added-sugars": {
                        "value": 0,
                        "unit": "g",
                        "source": "estimate",
                        "source_per": "100g",
                    },
                    "salt": {
                        "value": Decimal("0.1"),
                        "value_computed": Decimal("999.0"),
                        "unit": "g",
                        "modifier": "~",
                        "source": "packaging",
                        "source_per": "100g",
                    },
                    "energy-kcal": {
                        "value": Decimal("40"),
                        "value_computed": Decimal("999.0"),
                        "unit": "kcal",
                        "source": "manufacturer",
                        "source_per": "100ml",
                    },
                    "crude-ash": {
                        "value": Decimal("1.5"),
                        "unit": "%",
                        "source": "packaging",
                        "source_per": "100g",
                    },
                }
            }
        }
    )
    by_key = {(i.nutrient_key, i.basis): i for i in res.items}
    # Estimate & modifier do not become known scoreable rows
    assert by_key[("salt", "100g")].data_state == "unknown"
    assert by_key[("salt", "100g")].value_origin == "none"
    # Manufacturer valid entry uses 'inferred' and preserves declared value over value_computed
    assert by_key[("energy_kcal", "100ml")].data_state == "known"
    assert by_key[("energy_kcal", "100ml")].value_numeric == Decimal("40.0000")
    assert by_key[("energy_kcal", "100ml")].value_origin == "inferred"
    assert by_key[("energy_kj", "100ml")].value_origin == "derived"
    assert "mixed_per100_bases_in_aggregated_set" in res.warnings

    obs = {o.raw_nutrient_key: o for o in res.observations}
    assert obs["added-sugars"].eligibility_status == "excluded_policy"
    assert obs["salt"].eligibility_status == "excluded_policy"
    assert obs["crude-ash"].eligibility_status == "unmapped_or_skipped"

    prep_res = normalize_v36_nutrition(
        {
            "aggregated_set": {
                "preparation": "prepared",
                "nutrients": {
                    "fat": {"value": 10, "unit": "g", "source": "packaging", "source_per": "100g"}
                },
            }
        }
    )
    assert prep_res.items == ()
    assert len(prep_res.observations) == 1
    assert prep_res.observations[0].eligibility_status == "unsupported_context"


def test_v36_key_order_and_input_sets_permutation_invariance() -> None:
    """Reordering aggregated_set dict keys and input_sets elements keeps ProductNutrition identical."""
    base_pkg = {
        "energy": {"value": 195, "unit": "kJ", "source": "packaging", "source_per": "100ml"},
        "energy-kj": {"value": 250, "unit": "kJ", "source": "packaging", "source_per": "100ml"},
        "sugars": {
            "value": Decimal("4.6"),
            "unit": "g",
            "source": "packaging",
            "source_per": "100ml",
        },
    }
    rev_pkg = dict(reversed(list(base_pkg.items())))
    set_a = {
        "source": "packaging",
        "nutrients": {"sugars": {"value": Decimal("4.6"), "unit": "g", "source_per": "100ml"}},
    }
    set_b = {
        "source": "estimate",
        "nutrients": {"added-sugars": {"value": 0, "unit": "g", "source_per": "100ml"}},
    }

    res1 = normalize_v36_nutrition(
        {"aggregated_set": {"nutrients": base_pkg}, "input_sets": [set_a, set_b]}
    )
    res2 = normalize_v36_nutrition(
        {"aggregated_set": {"nutrients": rev_pkg}, "input_sets": [set_a, set_b]}
    )
    res3 = normalize_v36_nutrition(
        {"aggregated_set": {"nutrients": rev_pkg}, "input_sets": [set_b, set_a]}
    )

    assert res1.items == res2.items == res3.items
    assert res1.observation_set_hash == res2.observation_set_hash
    # Positional input_set set_ordinal changes obs hash while projected items remain identical
    assert res3.observation_set_hash != res1.observation_set_hash
    by_key = {(i.nutrient_key, i.basis): i for i in res1.items}
    assert by_key[("energy_kj", "100ml")].data_state == "conflicting"
    assert by_key[("energy_kj", "100ml")].value_numeric == Decimal("250.0000")


def test_phase3a_all_20_fixtures_ingest_and_normalize_cleanly() -> None:
    """All 20 saved Phase 3A OFF v3.6 fixtures map, normalize, preserve provenance, and hash cleanly."""
    manifest = json.loads((_FIXTURES_DIR / "manifest.json").read_text(encoding="utf-8"))
    fixture_files = sorted(
        p
        for p in _FIXTURES_DIR.rglob("*.json")
        if p.name not in ("manifest.json", "collection_log.json")
    )
    assert len(fixture_files) == 20
    assert len(manifest["fixtures"]) == 20

    seen_names: set[str] = set()
    normalized_by_name: dict[str, NormalizedProduct] = {}
    for p in fixture_files:
        seen_names.add(p.name)
        raw_bytes = p.read_bytes()
        raw_doc = json.loads(raw_bytes.decode("utf-8"))
        expected_gtin14 = to_gtin14(raw_doc["product"]["code"].strip())
        fetched = map_off_v36_product_response(
            raw_body=raw_bytes,
            http_status=200,
            expected_gtin14=expected_gtin14,
        )
        normalized = normalize_product(fetched)
        normalized_by_name[p.name] = normalized

        assert normalized.source_api_version == "v3.6"
        assert normalized.normalization_contract_version == "norm-propb-v1"
        assert normalized.normalization_generation == 2
        assert normalized.observation_hash_version == "obs-v2"
        assert normalized.source_snapshot_hash == fetched.source_snapshot_hash
        assert normalized.source_envelope_hash == fetched.source_envelope_hash
        assert normalized.observation_set_hash == compute_observation_set_hash(
            normalized.nutrition_observations
        )
        assert normalized.category_tags_source_summary is not None
        assert normalized.raw_payload_json.startswith("{")
        for obs in normalized.nutrition_observations:
            if obs.source_class in ("estimate", "rules", "ml", "unknown", "absent", "malformed"):
                assert obs.eligibility_status not in (
                    "eligible_candidate",
                    "selected_known",
                    "selected_conflicting",
                    "superseded_duplicate",
                )

    assert len(seen_names) == 20

    # Explicit representative fixture assertions grounded in saved fixture contents & manifest
    # 1. p3a-g3-01: manufacturer category provenance + added-sugars estimate exclusion
    g3_01 = normalized_by_name["p3a-g3-01-barilla-spaghetti.json"]
    assert g3_01.category_tags_source_summary is not None
    assert g3_01.category_tags_source_summary.has_manufacturer is True
    assert g3_01.category_tags_source_summary.has_unknown_sources is False
    assert g3_01.category_tags_source_summary.recognized_classes == ("manufacturer", "packaging")
    assert "category_provenance_manufacturer_non_allowlisted" in g3_01.data_quality_warnings
    g3_01_obs = {(o.set_kind, o.raw_nutrient_key): o for o in g3_01.nutrition_observations}
    assert g3_01_obs[("aggregated_set", "added-sugars")].source_class == "estimate"
    assert g3_01_obs[("aggregated_set", "added-sugars")].modifier == "~"
    assert g3_01_obs[("aggregated_set", "added-sugars")].eligibility_status == "excluded_policy"
    g3_01_items = {(i.nutrient_key, i.basis): i for i in g3_01.nutrition_facts}
    assert ("added_sugars", "100g") not in g3_01_items
    assert g3_01_items[("sugars", "100g")].data_state == "known"
    assert g3_01_items[("sugars", "100g")].value_origin == "inferred"
    assert g3_01_items[("sugars", "100g")].value_numeric == Decimal("3.5000")

    # 2. p3a-g2-03: mixed 100ml/100g source_per warning and exact serving precision
    g2_03 = normalized_by_name["p3a-g2-03-fanta-mixed-per.json"]
    assert "mixed_per100_bases_in_aggregated_set" in g2_03.data_quality_warnings
    g2_03_items = {(i.nutrient_key, i.basis): i for i in g2_03.nutrition_facts}
    assert g2_03_items[("sugars", "100ml")].data_state == "known"
    assert g2_03_items[("sugars", "100ml")].value_numeric == Decimal("4.5000")
    assert g2_03_items[("added_sugars", "serving")].value_numeric == Decimal("2.51515151515152")

    # 3. p3a-g5-01: duplicate observation handling ('energy' vs 'energy-kj') + value_computed non-override
    g5_01 = normalized_by_name["p3a-g5-01-coke-zero-dual-conflict.json"]
    g5_01_obs = {(o.set_kind, o.raw_nutrient_key): o for o in g5_01.nutrition_observations}
    assert g5_01_obs[("aggregated_set", "energy-kj")].eligibility_status == "selected_known"
    assert g5_01_obs[("aggregated_set", "energy")].eligibility_status == "superseded_duplicate"
    assert g5_01_obs[("aggregated_set", "salt")].value_computed_numeric == Decimal("0.0250")
    g5_01_items = {(i.nutrient_key, i.basis): i for i in g5_01.nutrition_facts}
    assert g5_01_items[("energy_kj", "100g")].data_state == "known"
    assert g5_01_items[("energy_kj", "100g")].value_numeric == Decimal("0.9000")
    assert g5_01_items[("salt", "100g")].value_numeric == Decimal("0.0200")

    # 4. p3a-g5-02: actual 100g energy cross-key conflict matching manifest energy_conflict_basis='100g'
    g5_02 = normalized_by_name["p3a-g5-02-heinz-ketchup-energy-conflict.json"]
    g5_02_items = {(i.nutrient_key, i.basis): i for i in g5_02.nutrition_facts}
    assert g5_02_items[("energy_kj", "100g")].data_state == "conflicting"
    assert g5_02_items[("energy_kcal", "100g")].data_state == "conflicting"
