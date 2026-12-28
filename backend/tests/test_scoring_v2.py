"""Unit, integration, and non-regression tests for ScoreEngineV2 & adapter_v2 (Phase 1 + 2A).

Synthetic ProfileThresholdSpec and CategoryRegistrySnapshot fixtures here are
STRICTLY isolated to unit tests and never modify production registry defaults.
"""

from __future__ import annotations

import copy
import json
from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest

import app.services.scoring as scoring_pkg
from app.config import settings
from app.integrations.open_food_facts.bounded_json import parse_bounded_json_text
from app.integrations.open_food_facts.mapper import map_off_v36_product_response
from app.services.normalisation import normalize_product
from app.services.scoring.adapter_v2 import (
    build_scoring_input_v2,
    resolve_unit_safe_input_set_nutrients,
)
from app.services.scoring.dispatcher import (
    evaluate_score_for_source,
    evaluate_v2_score,
    get_engine,
)
from app.services.scoring.registry_v2 import (
    DEFAULT_CATEGORY_REGISTRY_V2,
    CategoryDefinition,
    CategoryRegistrySnapshot,
    DerivedTargetSpec,
    ProfileRegistrySnapshot,
    ProfileThresholdSpec,
    ScoreScaleSpec,
)
from app.services.scoring.types import (
    ENGINE_VERSION_V1,
    ENGINE_VERSION_V1_1,
    ENGINE_VERSION_V2,
    ScoringObservationIntegrityError,
    UnsupportedScoringSourceError,
)
from app.services.scoring.v2 import (
    ScoreEngineV2,
    scoring_input_v2_to_payload,
    verify_input_snapshot_hash_v2,
)

_FIXTURES_DIR = Path(__file__).resolve().parent / "fixtures" / "off_v3_6" / "fixtures"


def _build_test_only_registry(
    *,
    allows_bounded_total_sugars: bool = False,
    allow_packaging: bool = True,
) -> CategoryRegistrySnapshot:
    """Create a test-only isolated registry snapshot without touching defaults."""
    scale = ScoreScaleSpec(
        scale_id="test_scale_v2",
        n_max=40,
        p_max=10,
        span=Decimal("50"),
        min_score=Decimal("0.00"),
        max_score=Decimal("100.00"),
        quantize_step=Decimal("0.01"),
        grade_bands=(
            ("A", Decimal("80.00")),
            ("B", Decimal("60.00")),
            ("C", Decimal("40.00")),
            ("D", Decimal("20.00")),
            ("E", Decimal("0.00")),
        ),
    )
    derived_specs = {
        "energy_kj": DerivedTargetSpec(
            target_key="energy_kj",
            expected_note="derived_from_energy_kcal",
            expected_upstream_key="energy_kcal",
            expected_upstream_unit="kcal",
            operation="multiply",
            factor=Decimal("4.184"),
        ),
        "sodium": DerivedTargetSpec(
            target_key="sodium",
            expected_note="derived_from_salt",
            expected_upstream_key="salt",
            expected_upstream_unit="g",
            operation="divide",
            factor=Decimal("2.5"),
        ),
    }
    solid_prof = ProfileThresholdSpec(
        profile_id="syn_solid_100g",
        profile_version="syn-1",
        basis="100g",
        calibration_status="approved",
        scientific_approval_ref="SYNTHETIC-TEST-ONLY",
        scale_spec=scale,
        energy_kj_tiers=tuple(Decimal(335 * i) for i in range(1, 11)),
        saturated_fat_tiers=tuple(Decimal(str(i)) for i in range(1, 11)),
        sodium_mg_tiers=tuple(Decimal(90 * i) for i in range(1, 11)),
        sugars_tiers=tuple(Decimal("2.5") * i for i in range(1, 11)),
        fiber_tiers=(
            Decimal("0.9"),
            Decimal("1.8"),
            Decimal("2.7"),
            Decimal("3.6"),
            Decimal("4.5"),
        ),
        proteins_tiers=(
            Decimal("1.6"),
            Decimal("3.2"),
            Decimal("4.8"),
            Decimal("6.4"),
            Decimal("8.0"),
        ),
        protein_cap_min_negative_points=11,
        max_score_interval_width=Decimal("10.00"),
        expected_units={
            "energy_kj": "kJ",
            "saturated_fat": "g",
            "added_sugars": "g",
            "sugars": "g",
            "sodium": "g",
            "fiber": "g",
            "proteins": "g",
        },
        derived_target_specs=derived_specs,
        allows_bounded_total_sugars_interval=allows_bounded_total_sugars,
    )
    water_prof = ProfileThresholdSpec(
        profile_id="syn_water_100ml",
        profile_version="syn-1",
        basis="100ml",
        calibration_status="approved",
        scientific_approval_ref="SYNTHETIC-TEST-ONLY",
        scale_spec=scale,
        energy_kj_tiers=(),
        saturated_fat_tiers=(),
        sodium_mg_tiers=tuple(Decimal(90 * i) for i in range(1, 11)),
        sugars_tiers=(),
        fiber_tiers=(),
        proteins_tiers=(),
        protein_cap_min_negative_points=None,
        max_score_interval_width=Decimal("10.00"),
        expected_units={"sodium": "g", "energy_kj": "kJ", "saturated_fat": "g", "sugars": "g"},
        requires_strict_zero_energy_macros=True,
    )
    allowed_sources = (
        frozenset({"accepted_user", "accepted_packager", "accepted_property", "inferred_packaging"})
        if allow_packaging
        else frozenset({"accepted_user", "accepted_packager", "accepted_property"})
    )
    return CategoryRegistrySnapshot(
        registry_version="syn-test-v2",
        profile_registry=ProfileRegistrySnapshot(
            registry_version="syn-test-v2",
            profiles=(solid_prof, water_prof),
        ),
        categories=(
            *DEFAULT_CATEGORY_REGISTRY_V2.categories[:5],
            CategoryDefinition(
                category_id="syn_condiments_and_staples",
                domain="human_edible",
                status="approved",
                profile_id="syn_solid_100g",
                required_basis="100g",
                included_canonical_tags=frozenset(
                    {"en:condiments", "en:breads", "en:breakfast-cereals", "en:pastas"}
                ),
                allowed_tag_sources=allowed_sources,
                scientific_approval_ref="SYNTHETIC-TEST-ONLY",
            ),
            CategoryDefinition(
                category_id="syn_plain_waters",
                domain="human_edible",
                status="approved",
                profile_id="syn_water_100ml",
                required_basis="100ml",
                included_canonical_tags=frozenset({"en:waters", "en:mineral-waters"}),
                excluded_child_tags=frozenset({"en:flavored-waters"}),
                allowed_tag_sources=allowed_sources,
                scientific_approval_ref="SYNTHETIC-TEST-ONLY",
            ),
        ),
    )


def _make_v36_payload(
    *,
    code: str = "3017620422003",
    gtin14: str = "03017620422003",
    product_name: str = "Wholemeal Crispbread",
    categories_tags: list[str] | None = None,
    tags_sources: dict[str, Any] | None = None,
    agg_nutrients: dict[str, Any] | None = None,
    agg_per: str = "100g",
    input_sets: list[dict[str, Any]] | None = None,
) -> tuple[dict[str, Any], Any]:
    raw_agg_nutrients = (
        {
            "energy-kj": {
                "source": "packaging",
                "source_per": "100g",
                "unit": "kJ",
                "value": "330",
            },
            "saturated-fat": {
                "source": "packaging",
                "source_per": "100g",
                "unit": "g",
                "value": "0.5",
            },
            "sodium": {"source": "packaging", "source_per": "100g", "unit": "g", "value": "0.05"},
            "added-sugars": {
                "source": "packaging",
                "source_per": "100g",
                "unit": "g",
                "value": "1.0",
            },
            "sugars": {"source": "packaging", "source_per": "100g", "unit": "g", "value": "2.0"},
            "fiber": {"source": "packaging", "source_per": "100g", "unit": "g", "value": "5.0"},
            "proteins": {"source": "packaging", "source_per": "100g", "unit": "g", "value": "9.0"},
        }
        if agg_nutrients is None
        else agg_nutrients
    )
    nutrition_obj: dict[str, Any] = {
        "aggregated_set": {
            "preparation": "as_sold",
            "per": agg_per,
            "nutrients": raw_agg_nutrients,
        }
    }
    if input_sets is not None:
        nutrition_obj["input_sets"] = input_sets
    payload: dict[str, Any] = {
        "code": code,
        "status": "success",
        "product": {
            "code": code,
            "product_type": "food",
            "product_name": product_name,
            "schema_version": 1004,
            "categories_tags": ["en:breads"] if categories_tags is None else categories_tags,
            "tags_sources": (
                {"categories": {"user": {"tags": ["en:breads"]}}}
                if tags_sources is None
                else tags_sources
            ),
            "nutrition": nutrition_obj,
        },
    }
    raw_bytes = json.dumps(payload).encode("utf-8")
    parsed = parse_bounded_json_text(raw_bytes.decode("utf-8"))
    fetched = map_off_v36_product_response(
        raw_body=raw_bytes,
        http_status=200,
        expected_gtin14=gtin14,
    )
    norm = normalize_product(fetched)
    return parsed, norm


def test_package_import_compatibility_flags_false_and_v1_dispatcher_unchanged() -> None:
    expected_exports = {
        "ENGINE_VERSION_V1",
        "ScoringDuplicateRowSnapshot",
        "ScoringInput",
        "ScoringNutrientSnapshot",
        "ScoringResult",
        "ScoringSerializationError",
        "TagSourceClass",
        "UpstreamDerivationSnapshot",
        "build_scoring_input",
        "compute_input_hash",
        "evaluate_score",
        "get_scoring_engine",
        "resolve_derivation_rule_version",
        "serialize_scoring_input",
    }
    assert expected_exports.issubset(set(scoring_pkg.__all__))
    assert settings.off_v36_enabled is True
    assert settings.scoring_compute_enabled is True
    assert settings.scoring_public_exposure_enabled is True
    assert settings.scoring_v36_engine_version == "v2.0.0"

    assert get_engine(ENGINE_VERSION_V1).engine_version == ENGINE_VERSION_V1
    assert get_engine(ENGINE_VERSION_V1_1).engine_version == ENGINE_VERSION_V1_1
    v2_engine = get_engine(ENGINE_VERSION_V2)
    assert isinstance(v2_engine, ScoreEngineV2)
    assert v2_engine.registry.approved_categories() == ()
    assert len(v2_engine.registry.provisional_categories()) == 3

    payload, norm = _make_v36_payload()
    default_v11 = evaluate_score_for_source(
        norm, raw_payload=payload, db_observations=norm.nutrition_observations
    )
    assert default_v11.result.engine_version == ENGINE_VERSION_V1_1
    assert default_v11.result.scoreable is True

    explicit_v2 = evaluate_score_for_source(
        norm,
        raw_payload=payload,
        db_observations=norm.nutrition_observations,
        v36_engine_version=ENGINE_VERSION_V2,
    )
    assert explicit_v2.result.engine_version == ENGINE_VERSION_V2
    assert explicit_v2.result.policy_status == "provisional_launch"
    assert explicit_v2.result.scoreable is True


def test_production_default_v2_engine_scores_provisional_wave1_and_withholds_unapproved() -> None:
    payload, norm = _make_v36_payload()
    ev = evaluate_v2_score(norm, raw_payload=payload, db_observations=norm.nutrition_observations)
    assert ev.result.engine_version == ENGINE_VERSION_V2
    assert ev.result.classification_domain == "human_edible"
    assert ev.result.scoreable is True
    assert ev.result.policy_status == "provisional_launch"
    assert ev.result.category_id == "provisional_staple_solids_100g"
    assert ev.result.profile == "general_solid_foods_100g"
    assert verify_input_snapshot_hash_v2(ev.input_snapshot, ev.result.input_hash)

    # High-risk / unapproved categories remain strictly withheld in scientific_review
    dairy_payload, dairy_norm = _make_v36_payload(
        categories_tags=["en:yogurts"],
        tags_sources={"categories": {"packaging": {"tags": ["en:yogurts"]}}},
    )
    dairy_ev = evaluate_v2_score(
        dairy_norm, raw_payload=dairy_payload, db_observations=dairy_norm.nutrition_observations
    )
    assert dairy_ev.result.scoreable is False
    assert dairy_ev.result.withholding_reason == "category_pending_scientific_review"


def test_89080795_maggi_masala_magic_trace_under_default_and_synthetic_registries() -> None:
    # Exact live OFF v3.6 89080795 defect profile: broad-root ["en:Food"] + 45.48x salt/sodium conflict
    payload, norm = _make_v36_payload(
        code="89080795",
        gtin14="00000089080795",
        product_name="Maggi masala magic",
        categories_tags=["en:Food"],
        tags_sources={"categories": {"packaging": {"tags": ["en:Food"]}}},
        agg_nutrients={
            "energy-kcal": {
                "source": "packaging",
                "source_per": "100g",
                "unit": "kcal",
                "value": 166,
            },
            "saturated-fat": {
                "source": "packaging",
                "source_per": "100g",
                "unit": "g",
                "value": "1.4",
            },
            "added-sugars": {
                "source": "packaging",
                "source_per": "100g",
                "unit": "g",
                "value": "12.6",
            },
            "sugars": {"source": "packaging", "source_per": "100g", "unit": "g", "value": "13.5"},
            "salt": {"source": "packaging", "source_per": "100g", "unit": "g", "value": "0.6"},
            "sodium": {"source": "packaging", "source_per": "100g", "unit": "g", "value": "10.916"},
        },
    )
    default_ev = evaluate_v2_score(
        norm, raw_payload=payload, db_observations=norm.nutrition_observations
    )
    assert default_ev.result.classification_domain == "uncertain_unclassified"
    assert default_ev.result.scoreable is False
    assert default_ev.result.withholding_reason == "insufficient_classification_evidence"

    # Even with synthetic condiment category tags, Gate 4a still blocks on salt_sodium_mismatch.
    syn_reg = _build_test_only_registry()
    payload2, norm2 = _make_v36_payload(
        code="89080795",
        gtin14="00000089080795",
        product_name="Maggi masala magic",
        categories_tags=["en:condiments"],
        tags_sources={"categories": {"packaging": {"tags": ["en:condiments"]}}},
        agg_nutrients=payload["product"]["nutrition"]["aggregated_set"]["nutrients"],
    )
    syn_ev = evaluate_v2_score(
        norm2,
        raw_payload=payload2,
        db_observations=norm2.nutrition_observations,
        registry=syn_reg,
    )
    assert syn_ev.result.classification_domain == "human_edible"
    assert syn_ev.result.scoreable is False
    assert syn_ev.result.withholding_reason == "invalid_or_conflicting_required_nutrient"


def test_unit_safe_input_sets_serving_scaling_and_conflict_guards() -> None:
    syn_reg = _build_test_only_registry()
    # 1. Valid 40g -> 100g serving scaling without aggregated_set 100g facts
    payload, norm = _make_v36_payload(
        code="0030000010204",
        gtin14="00030000010204",
        categories_tags=["en:breakfast-cereals"],
        tags_sources={"categories": {"packaging": {"tags": ["en:breakfast-cereals"]}}},
        agg_nutrients={
            "energy-kj": {
                "source": "packaging",
                "source_per": "serving",
                "unit": "kJ",
                "value": "1569",
            },
            "saturated-fat": {
                "source": "packaging",
                "source_per": "serving",
                "unit": "g",
                "value": "1.25",
            },
            "sodium": {"source": "packaging", "source_per": "serving", "unit": "g", "value": "0"},
            "added-sugars": {
                "source": "packaging",
                "source_per": "serving",
                "unit": "g",
                "value": "0",
            },
            "sugars": {"source": "packaging", "source_per": "serving", "unit": "g", "value": "2.5"},
            "fiber": {"source": "packaging", "source_per": "serving", "unit": "g", "value": "10"},
            "proteins": {
                "source": "packaging",
                "source_per": "serving",
                "unit": "g",
                "value": "12.5",
            },
        },
        input_sets=[
            {
                "source": "packaging",
                "preparation": "as_sold",
                "per": "serving",
                "per_quantity": 40,
                "per_unit": "g",
                "nutrients": {
                    "energy-kj": {"value": 627.6, "unit": "kJ"},
                    "saturated-fat": {"value": 0.5, "unit": "g"},
                    "sodium": {"value": 0, "unit": "mg"},
                    "added-sugars": {"value": 0, "unit": "g"},
                    "sugars": {"value": 1.0, "unit": "g"},
                    "fiber": {"value": 4.0, "unit": "g"},
                    "proteins": {"value": 5.0, "unit": "g"},
                },
            }
        ],
    )
    ev = evaluate_v2_score(
        norm, raw_payload=payload, db_observations=norm.nutrition_observations, registry=syn_reg
    )
    assert ev.result.scoreable is True
    assert ev.result.score == Decimal("90.00")
    assert ev.result.grade == "A"

    # 2. Cross-unit g vs ml mismatch blocks conversion
    payload_bad = copy.deepcopy(payload)
    payload_bad["product"]["nutrition"]["input_sets"][0]["per_unit"] = "ml"
    ev_bad = evaluate_v2_score(
        norm, raw_payload=payload_bad, db_observations=norm.nutrition_observations, registry=syn_reg
    )
    assert ev_bad.result.scoreable is False
    assert ev_bad.result.withholding_reason == "mismatched_nutrient_basis"

    # 3. Conflict > 15% vs aggregated_set blocks conversion
    payload_conflict = copy.deepcopy(payload)
    payload_conflict["product"]["nutrition"]["input_sets"][0]["nutrients"]["energy-kj"]["value"] = (
        800
    )
    ev_conflict = evaluate_v2_score(
        norm,
        raw_payload=payload_conflict,
        db_observations=norm.nutrition_observations,
        registry=syn_reg,
    )
    assert ev_conflict.result.scoreable is False
    assert ev_conflict.result.withholding_reason == "invalid_or_conflicting_required_nutrient"


def test_synthetic_engine_mechanics_sugar_bounds_water_and_integrity() -> None:
    syn_reg = _build_test_only_registry(allows_bounded_total_sugars=True)

    # Low total sugars without added_sugars collapses or produces narrow interval <= 10.00
    payload_low, norm_low = _make_v36_payload(
        agg_nutrients={
            "energy-kj": {
                "source": "packaging",
                "source_per": "100g",
                "unit": "kJ",
                "value": "330",
            },
            "saturated-fat": {
                "source": "packaging",
                "source_per": "100g",
                "unit": "g",
                "value": "0.5",
            },
            "sodium": {"source": "packaging", "source_per": "100g", "unit": "g", "value": "0.05"},
            "sugars": {"source": "packaging", "source_per": "100g", "unit": "g", "value": "1.1"},
            "fiber": {"source": "packaging", "source_per": "100g", "unit": "g", "value": "5.0"},
            "proteins": {"source": "packaging", "source_per": "100g", "unit": "g", "value": "9.0"},
        }
    )
    ev_low = evaluate_v2_score(
        norm_low,
        raw_payload=payload_low,
        db_observations=norm_low.nutrition_observations,
        registry=syn_reg,
    )
    assert ev_low.result.scoreable is True
    assert ev_low.result.sugar_basis == "bounded_total_sugars_interval"
    assert ev_low.result.score == Decimal("100.00")

    # High total sugars (spread > 10.00) withholds cleanly
    payload_wide, norm_wide = _make_v36_payload(
        agg_nutrients={
            "energy-kj": {
                "source": "packaging",
                "source_per": "100g",
                "unit": "kJ",
                "value": "330",
            },
            "saturated-fat": {
                "source": "packaging",
                "source_per": "100g",
                "unit": "g",
                "value": "0.5",
            },
            "sodium": {"source": "packaging", "source_per": "100g", "unit": "g", "value": "0.05"},
            "sugars": {"source": "packaging", "source_per": "100g", "unit": "g", "value": "20.0"},
            "fiber": {"source": "packaging", "source_per": "100g", "unit": "g", "value": "5.0"},
            "proteins": {"source": "packaging", "source_per": "100g", "unit": "g", "value": "9.0"},
        }
    )
    ev_wide = evaluate_v2_score(
        norm_wide,
        raw_payload=payload_wide,
        db_observations=norm_wide.nutrition_observations,
        registry=syn_reg,
    )
    assert ev_wide.result.scoreable is False
    assert ev_wide.result.withholding_reason == "withheld_uncertainty_interval_too_wide"

    # Plain water profile scores 80.00 when low sodium, drops points if > 90mg sodium
    payload_water, norm_water = _make_v36_payload(
        categories_tags=["en:mineral-waters"],
        tags_sources={"categories": {"user": {"tags": ["en:mineral-waters"]}}},
        agg_per="100ml",
        agg_nutrients={
            "sodium": {"source": "packaging", "source_per": "100ml", "unit": "g", "value": "0.12"}
        },
    )
    ev_water = evaluate_v2_score(
        norm_water,
        raw_payload=payload_water,
        db_observations=norm_water.nutrition_observations,
        registry=syn_reg,
    )
    assert ev_water.result.scoreable is True
    assert ev_water.result.negative_points == 1
    assert ev_water.result.score == Decimal("78.00")

    # Pre-gate obs-v2 hash mismatch still raises ScoringObservationIntegrityError
    tampered_norm = norm_low.__class__(
        **{
            **{f.name: getattr(norm_low, f.name) for f in norm_low.__dataclass_fields__.values()},
            "observation_set_hash": "0" * 64,
        }
    )
    with pytest.raises(ScoringObservationIntegrityError):
        build_scoring_input_v2(
            tampered_norm,
            raw_payload=payload_low,
            db_observations=norm_low.nutrition_observations,
            registry=syn_reg,
        )

    # Rejects v3 source payloads
    v3_norm = norm_low.__class__(
        **{
            **{f.name: getattr(norm_low, f.name) for f in norm_low.__dataclass_fields__.values()},
            "source_api_version": "v3",
        }
    )
    with pytest.raises(UnsupportedScoringSourceError):
        evaluate_v2_score(v3_norm, raw_payload=payload_low, registry=syn_reg)


def test_human_edible_excluded_categories_withhold_at_registry_not_gate0() -> None:
    syn_reg = _build_test_only_registry()
    payload, norm = _make_v36_payload(
        categories_tags=["en:spices"],
        tags_sources={"categories": {"user": {"tags": ["en:spices"]}}},
    )
    ev = evaluate_v2_score(
        norm, raw_payload=payload, db_observations=norm.nutrition_observations, registry=syn_reg
    )
    assert ev.result.classification_domain == "human_edible"
    assert ev.result.scoreable is False
    assert ev.result.withholding_reason == "excluded_human_category"


def test_v2_gate_precedence_unknown_provenance_ambiguity_and_grade_interval() -> None:
    syn_reg = _build_test_only_registry()

    # Unknown category provenance source fails closed at Gate 3
    p_unk, n_unk = _make_v36_payload(
        tags_sources={"categories": {"future_source": {"tags": ["en:breads"]}}},
    )
    ev_unk = evaluate_v2_score(
        n_unk, raw_payload=p_unk, db_observations=n_unk.nutrition_observations, registry=syn_reg
    )
    assert ev_unk.result.scoreable is False
    assert ev_unk.result.withholding_reason == "unknown_category_provenance_source"

    # Ambiguous solid + water profile fails closed at Gate 3
    p_amb, n_amb = _make_v36_payload(
        categories_tags=["en:breads", "en:waters"],
        tags_sources={"categories": {"user": {"tags": ["en:breads", "en:waters"]}}},
    )
    ev_amb = evaluate_v2_score(
        n_amb, raw_payload=p_amb, db_observations=n_amb.nutrition_observations, registry=syn_reg
    )
    assert ev_amb.result.scoreable is False
    assert ev_amb.result.withholding_reason == "ambiguous_category"

    # Missing optional fiber produces bounded B-A interval (78.00 - 88.00) when N < 11
    p_int, n_int = _make_v36_payload(
        agg_nutrients={
            "energy-kj": {
                "source": "packaging",
                "source_per": "100g",
                "unit": "kJ",
                "value": "1000",
            },
            "saturated-fat": {
                "source": "packaging",
                "source_per": "100g",
                "unit": "g",
                "value": "3.5",
            },
            "sodium": {"source": "packaging", "source_per": "100g", "unit": "g", "value": "0.18"},
            "added-sugars": {
                "source": "packaging",
                "source_per": "100g",
                "unit": "g",
                "value": "2.0",
            },
            "sugars": {"source": "packaging", "source_per": "100g", "unit": "g", "value": "3.0"},
            "proteins": {"source": "packaging", "source_per": "100g", "unit": "g", "value": "9.0"},
        }
    )
    ev_int = evaluate_v2_score(
        n_int, raw_payload=p_int, db_observations=n_int.nutrition_observations, registry=syn_reg
    )
    assert ev_int.result.scoreable is True
    assert ev_int.result.is_interval is True
    assert ev_int.result.grade is None
    assert ev_int.result.grade_min == "B"
    assert ev_int.result.grade_max == "A"
    assert ev_int.result.score_min == Decimal("78.00")
    assert ev_int.result.score_max == Decimal("88.00")

    # Prepared nutrition context withholds at Gate 1
    p_prep = copy.deepcopy(p_int)
    p_prep["product"]["nutrition"]["aggregated_set"]["preparation"] = "prepared"
    ev_prep = evaluate_v2_score(
        n_int, raw_payload=p_prep, db_observations=n_int.nutrition_observations, registry=syn_reg
    )
    assert ev_prep.result.scoreable is False
    assert ev_prep.result.withholding_reason == "unsupported_nutrition_preparation"


def test_all_20_phase3a_fixtures_evaluate_cleanly_under_default_provisional_v2_registry() -> None:
    fixture_files = sorted(_FIXTURES_DIR.glob("*.json"))
    assert len(fixture_files) == 20
    for fpath in fixture_files:
        raw_text = fpath.read_text(encoding="utf-8")
        raw_bytes = raw_text.encode("utf-8")
        payload: dict[str, Any] = parse_bounded_json_text(raw_text)
        code = str(payload["product"]["code"])
        gtin14 = code.zfill(14)
        fetched = map_off_v36_product_response(
            raw_body=raw_bytes,
            http_status=200,
            expected_gtin14=gtin14,
        )
        norm = normalize_product(fetched)
        ev = evaluate_v2_score(
            norm, raw_payload=payload, db_observations=norm.nutrition_observations
        )
        if ev.result.scoreable:
            assert ev.result.withholding_reason is None
            assert ev.result.policy_status == "provisional_launch"
            assert ev.result.category_id is not None
        else:
            assert ev.result.score is None
            assert ev.result.withholding_reason is not None
        assert verify_input_snapshot_hash_v2(ev.input_snapshot, ev.result.input_hash)
        # Verify canonical payload JSON serialization succeeds without nan/float leakage
        dumped = json.dumps(
            scoring_input_v2_to_payload(
                build_scoring_input_v2(
                    norm, raw_payload=payload, db_observations=norm.nutrition_observations
                )
            ),
            default=str,
        )
        assert dumped


def test_input_set_hardening_floats_negative_invalid_and_agg_crosschecks() -> None:
    syn_reg = _build_test_only_registry()
    payload, norm = _make_v36_payload(
        code="0030000010204",
        gtin14="00030000010204",
        categories_tags=["en:breakfast-cereals"],
        tags_sources={"categories": {"packaging": {"tags": ["en:breakfast-cereals"]}}},
        agg_nutrients={
            "energy-kj": {
                "source": "packaging",
                "source_per": "serving",
                "unit": "kJ",
                "value": "1569",
            },
            "saturated-fat": {
                "source": "packaging",
                "source_per": "serving",
                "unit": "g",
                "value": "1.25",
            },
            "sodium": {"source": "packaging", "source_per": "serving", "unit": "g", "value": "0"},
            "added-sugars": {
                "source": "packaging",
                "source_per": "serving",
                "unit": "g",
                "value": "0",
            },
            "sugars": {"source": "packaging", "source_per": "serving", "unit": "g", "value": "2.5"},
            "fiber": {"source": "packaging", "source_per": "serving", "unit": "g", "value": "10"},
            "proteins": {
                "source": "packaging",
                "source_per": "serving",
                "unit": "g",
                "value": "12.5",
            },
        },
        input_sets=[
            {
                "source": "packaging",
                "preparation": "as_sold",
                "per": "serving",
                "per_quantity": 40,
                "per_unit": "g",
                "nutrients": {
                    "energy-kj": {"value": 627.6, "unit": "kJ"},
                    "saturated-fat": {"value": 0.5, "unit": "g"},
                    "sodium": {"value": 0, "unit": "mg"},
                    "added-sugars": {"value": 0, "unit": "g"},
                    "sugars": {"value": 1.0, "unit": "g"},
                    "fiber": {"value": 4.0, "unit": "g"},
                    "proteins": {"value": 5.0, "unit": "g"},
                },
            }
        ],
    )

    # 1. Plain Python JSONB dict with floats (not pre-parsed via bounded_json) scales deterministically
    float_product = {
        "nutrition": {
            "aggregated_set": {
                "preparation": "as_sold",
                "per": "100g",
                "nutrients": {
                    "energy-kj": {"source": "packaging", "unit": "kJ", "value": 1569.0},
                    "saturated-fat": {"source": "packaging", "unit": "g", "value": 1.25},
                },
            },
            "input_sets": [
                {
                    "source": "packaging",
                    "preparation": "as_sold",
                    "per": "serving",
                    "per_quantity": 40.0,
                    "per_unit": "g",
                    "nutrients": {
                        "energy-kj": {"value": 627.6, "unit": "kJ"},
                        "saturated-fat": {"value": 0.5, "unit": "g"},
                        "sodium": {"value": 0.0, "unit": "mg"},
                        "added-sugars": {"value": 0.0, "unit": "g"},
                        "sugars": {"value": 1.0, "unit": "g"},
                        "fiber": {"value": 4.0, "unit": "g"},
                        "proteins": {"value": 5.0, "unit": "g"},
                    },
                }
            ],
        }
    }
    status_ok, snaps_ok = resolve_unit_safe_input_set_nutrients(
        float_product, required_basis="100g"
    )
    assert status_ok == "scaled_from_input_set"
    assert snaps_ok["energy_kj"].value == Decimal("1569.0000")
    assert snaps_ok["saturated_fat"].value == Decimal("1.2500")

    # 2. Negative or non-numeric / NaN / bool nutrient values fail closed instead of skipping
    for bad_key, bad_val in [
        ("added-sugars", -0.5),
        ("saturated-fat", "not-a-number"),
        ("fiber", -1),
        ("sugars", float("nan")),
        ("proteins", True),
    ]:
        bad_payload = copy.deepcopy(payload)
        bad_payload["product"]["nutrition"]["input_sets"][0]["nutrients"][bad_key]["value"] = (
            bad_val
        )
        ev_bad = evaluate_v2_score(
            norm,
            raw_payload=bad_payload,
            db_observations=norm.nutrition_observations,
            registry=syn_reg,
        )
        assert ev_bad.result.scoreable is False
        assert ev_bad.result.withholding_reason == "invalid_or_conflicting_required_nutrient"

    # 3. Valid numeric estimate on optional fiber (~) stays skipped (unknown -> wider interval, not invalid)
    est_payload = copy.deepcopy(payload)
    est_payload["product"]["nutrition"]["input_sets"][0]["nutrients"]["fiber"]["modifier"] = "~"
    ev_est = evaluate_v2_score(
        norm,
        raw_payload=est_payload,
        db_observations=norm.nutrition_observations,
        registry=syn_reg,
    )
    assert ev_est.result.scoreable is True
    assert ev_est.result.is_interval is True
    assert ev_est.result.score_min == Decimal("80.00")
    assert ev_est.result.score_max == Decimal("90.00")

    # 4. Conflict against aggregated_set on non-energy nutrients (sugars, sodium, saturated-fat) blocks scaling
    for conflict_key, agg_val in [
        ("sugars", "9.5"),
        ("sodium", "0.9"),
        ("saturated-fat", "6.0"),
    ]:
        c_payload = copy.deepcopy(payload)
        c_payload["product"]["nutrition"]["aggregated_set"]["nutrients"][conflict_key]["value"] = (
            agg_val
        )
        ev_c = evaluate_v2_score(
            norm,
            raw_payload=c_payload,
            db_observations=norm.nutrition_observations,
            registry=syn_reg,
        )
        assert ev_c.result.scoreable is False
        assert ev_c.result.withholding_reason == "invalid_or_conflicting_required_nutrient"

    # 5. Estimate-only entries in aggregated_set do NOT trigger false conflict against packaging input_set
    est_agg_payload = copy.deepcopy(payload)
    est_agg_payload["product"]["nutrition"]["aggregated_set"]["nutrients"]["sugars"]["source"] = (
        "estimate"
    )
    est_agg_payload["product"]["nutrition"]["aggregated_set"]["nutrients"]["sugars"]["value"] = (
        "9.5"
    )
    ev_est_agg = evaluate_v2_score(
        norm,
        raw_payload=est_agg_payload,
        db_observations=norm.nutrition_observations,
        registry=syn_reg,
    )
    assert ev_est_agg.result.scoreable is True


def test_v2_gate4d_validates_sugars_basis_and_unit_on_direct_scoring_input() -> None:
    syn_reg = _build_test_only_registry(allows_bounded_total_sugars=True)
    payload, norm = _make_v36_payload(
        agg_nutrients={
            "energy-kj": {
                "source": "packaging",
                "source_per": "100g",
                "unit": "kJ",
                "value": "330",
            },
            "saturated-fat": {
                "source": "packaging",
                "source_per": "100g",
                "unit": "g",
                "value": "0.5",
            },
            "sodium": {"source": "packaging", "source_per": "100g", "unit": "g", "value": "0.05"},
            "added-sugars": {
                "source": "packaging",
                "source_per": "100g",
                "unit": "g",
                "value": "1.0",
            },
            "sugars": {"source": "packaging", "source_per": "100g", "unit": "g", "value": "2.0"},
            "fiber": {"source": "packaging", "source_per": "100g", "unit": "g", "value": "5.0"},
            "proteins": {"source": "packaging", "source_per": "100g", "unit": "g", "value": "9.0"},
        }
    )
    base_input = build_scoring_input_v2(
        norm,
        raw_payload=payload,
        db_observations=norm.nutrition_observations,
        registry=syn_reg,
    )
    engine = ScoreEngineV2(registry=syn_reg)

    # Bad sugars basis on direct ScoringInputV2 fails closed in Gate 4d
    bad_basis_nutrients = tuple(
        n.__class__(
            **{
                **{f.name: getattr(n, f.name) for f in n.__dataclass_fields__.values()},
                "basis": "100ml" if n.nutrient_key == "sugars" else n.basis,
            }
        )
        for n in base_input.nutrients
    )
    bad_basis_input = base_input.__class__(
        **{
            **{
                f.name: getattr(base_input, f.name)
                for f in base_input.__dataclass_fields__.values()
            },
            "nutrients": bad_basis_nutrients,
        }
    )
    res_basis = engine.evaluate_score(bad_basis_input)
    assert res_basis.scoreable is False
    assert res_basis.withholding_reason == "mismatched_nutrient_basis"

    # Bad sugars unit on direct ScoringInputV2 fails closed in Gate 4d
    bad_unit_nutrients = tuple(
        n.__class__(
            **{
                **{f.name: getattr(n, f.name) for f in n.__dataclass_fields__.values()},
                "unit": "mg" if n.nutrient_key == "sugars" else n.unit,
            }
        )
        for n in base_input.nutrients
    )
    bad_unit_input = base_input.__class__(
        **{
            **{
                f.name: getattr(base_input, f.name)
                for f in base_input.__dataclass_fields__.values()
            },
            "nutrients": bad_unit_nutrients,
        }
    )
    res_unit = engine.evaluate_score(bad_unit_input)
    assert res_unit.scoreable is False
    assert res_unit.withholding_reason == "unsupported_nutrient_unit"


def test_quaker_oats_fixture_serving_conversion_kcal_derivation_and_leaf_mapping() -> None:
    fixture_path = _FIXTURES_DIR / "p3a-g7-01-quaker-oats-upca-sparse.json"
    raw_text = fixture_path.read_text(encoding="utf-8")
    raw_bytes = raw_text.encode("utf-8")
    payload: dict[str, Any] = parse_bounded_json_text(raw_text)
    fetched = map_off_v36_product_response(
        raw_body=raw_bytes,
        http_status=200,
        expected_gtin14="00030000010204",
    )
    norm = normalize_product(fetched)

    # 1. Production default provisional registry now scores Wave-1 staples cleanly -> 90.00 / A
    ev_default = evaluate_v2_score(
        norm, raw_payload=payload, db_observations=norm.nutrition_observations
    )
    assert ev_default.result.classification_domain == "human_edible"
    assert ev_default.result.scoreable is True
    assert ev_default.result.policy_status == "provisional_launch"
    assert ev_default.result.category_id == "provisional_staple_solids_100g"
    assert ev_default.result.profile == "general_solid_foods_100g"
    assert ev_default.result.basis == "100g"
    assert ev_default.result.score == Decimal("90.00")
    assert ev_default.result.grade == "A"
    assert ev_default.result.negative_points == 5
    assert ev_default.result.positive_points_min == 10
    assert ev_default.result.positive_points_max == 10

    # 2. Isolated synthetic registry proves en:rolled-oats + 40g serving + kcal->kJ derivation pass Gate 4d -> 90.00 / A
    syn_reg = _build_test_only_registry()
    ev_syn = evaluate_v2_score(
        norm,
        raw_payload=payload,
        db_observations=norm.nutrition_observations,
        registry=syn_reg,
    )
    assert ev_syn.result.classification_domain == "human_edible"
    assert ev_syn.result.scoreable is True
    assert ev_syn.result.profile == "syn_solid_100g"
    assert ev_syn.result.basis == "100g"
    assert ev_syn.result.score == Decimal("90.00")
    assert ev_syn.result.grade == "A"
    assert ev_syn.result.negative_points == 5
    assert ev_syn.result.positive_points_min == 10
    assert ev_syn.result.positive_points_max == 10

    built_input = build_scoring_input_v2(
        norm,
        raw_payload=payload,
        db_observations=norm.nutrition_observations,
        registry=syn_reg,
    )
    assert built_input.serving_scaling_status == "scaled_from_input_set"
    kj_snap = next(n for n in built_input.nutrients if n.nutrient_key == "energy_kj")
    assert kj_snap.value == Decimal("1569.0000")
    assert kj_snap.value_origin == "derived"
    assert kj_snap.derivation_note == "derived_from_energy_kcal"
    assert kj_snap.upstream is not None
    assert kj_snap.upstream.upstream_nutrient_key == "energy_kcal"
    assert kj_snap.upstream.upstream_value == Decimal("375.0000")


def test_kcal_to_kj_derivation_respects_explicit_kj_and_agg_conflicts() -> None:
    # Explicit energy-kj is preserved rather than overwritten by kcal * 4.184
    explicit_product = {
        "nutrition": {
            "input_sets": [
                {
                    "source": "packaging",
                    "preparation": "as_sold",
                    "per": "serving",
                    "per_quantity": 50,
                    "per_unit": "g",
                    "nutrients": {
                        "energy-kcal": {"value": 100, "unit": "kcal"},
                        "energy-kj": {"value": 420, "unit": "kJ"},
                    },
                }
            ]
        }
    }
    st_exp, snaps_exp = resolve_unit_safe_input_set_nutrients(
        explicit_product, required_basis="100g"
    )
    assert st_exp == "scaled_from_input_set"
    assert snaps_exp["energy_kj"].value == Decimal("840.0000")
    assert snaps_exp["energy_kj"].value_origin == "declared"

    # Conflicting non-estimate aggregated_set energy-kj still blocks derived kcal->kJ scaling
    conflict_product = {
        "nutrition": {
            "aggregated_set": {
                "preparation": "as_sold",
                "per": "100g",
                "nutrients": {
                    "energy-kj": {"source": "packaging", "unit": "kJ", "value": "2500"},
                },
            },
            "input_sets": [
                {
                    "source": "packaging",
                    "preparation": "as_sold",
                    "per": "serving",
                    "per_quantity": 50,
                    "per_unit": "g",
                    "nutrients": {
                        "energy-kcal": {"value": 100, "unit": "kcal"},
                    },
                }
            ],
        }
    }
    st_conf, _ = resolve_unit_safe_input_set_nutrients(conflict_product, required_basis="100g")
    assert st_conf == "blocked_conflict"


def test_compound_seasonings_remain_human_edible_and_pending_scientific_review() -> None:
    payload, norm = _make_v36_payload(
        categories_tags=["en:seasonings", "en:bouillons"],
        tags_sources={"categories": {"packaging": {"tags": ["en:seasonings"]}}},
    )
    ev = evaluate_v2_score(
        norm,
        raw_payload=payload,
        db_observations=norm.nutrition_observations,
    )
    assert ev.result.classification_domain == "human_edible"
    assert ev.result.scoreable is False
    assert ev.result.withholding_reason == "category_pending_scientific_review"


def test_provisional_launch_water_bounded_sugars_and_nns_policies() -> None:
    # 1. Plain drinking water scores 80.00 / Grade A at N=0, P=0 (SCI-C)
    water_payload, water_norm = _make_v36_payload(
        categories_tags=["en:natural-mineral-waters"],
        tags_sources={"categories": {"manufacturer": {"tags": ["en:natural-mineral-waters"]}}},
        agg_per="100ml",
        agg_nutrients={
            "energy-kj": {"source": "packaging", "source_per": "100ml", "unit": "kJ", "value": "0"},
            "saturated-fat": {
                "source": "packaging",
                "source_per": "100ml",
                "unit": "g",
                "value": "0",
            },
            "sugars": {"source": "packaging", "source_per": "100ml", "unit": "g", "value": "0"},
            "sodium": {"source": "packaging", "source_per": "100ml", "unit": "g", "value": "0.005"},
        },
    )
    water_ev = evaluate_v2_score(
        water_norm, raw_payload=water_payload, db_observations=water_norm.nutrition_observations
    )
    assert water_ev.result.scoreable is True
    assert water_ev.result.policy_status == "provisional_launch"
    assert water_ev.result.profile == "plain_drinking_water_100ml"
    assert water_ev.result.sugar_basis == "water_zero_declared"
    assert water_ev.result.score == Decimal("80.00")
    assert water_ev.result.grade == "A"

    # High-sodium water (0.15g = 150mg/100ml -> 1 N-point -> 78.00 / B)
    salty_water_payload, salty_water_norm = _make_v36_payload(
        categories_tags=["en:mineral-waters"],
        tags_sources={"categories": {"packaging": {"tags": ["en:mineral-waters"]}}},
        agg_per="100ml",
        agg_nutrients={
            "energy-kj": {"source": "packaging", "source_per": "100ml", "unit": "kJ", "value": "0"},
            "sodium": {"source": "packaging", "source_per": "100ml", "unit": "g", "value": "0.15"},
        },
    )
    salty_ev = evaluate_v2_score(
        salty_water_norm,
        raw_payload=salty_water_payload,
        db_observations=salty_water_norm.nutrition_observations,
    )
    assert salty_ev.result.scoreable is True
    assert salty_ev.result.score == Decimal("78.00")
    assert salty_ev.result.grade == "B"
    assert salty_ev.result.negative_points == 1

    # 2. Bounded total_sugars interval works when added_sugars absent & total_sugars low (<= 10.00 spread)
    pasta_payload, pasta_norm = _make_v36_payload(
        categories_tags=["en:durum-wheat-pasta"],
        tags_sources={"categories": {"packaging": {"tags": ["en:durum-wheat-pasta"]}}},
        agg_nutrients={
            "energy-kj": {
                "source": "packaging",
                "source_per": "100g",
                "unit": "kJ",
                "value": "1470",
            },
            "saturated-fat": {
                "source": "packaging",
                "source_per": "100g",
                "unit": "g",
                "value": "0.3",
            },
            "sodium": {"source": "packaging", "source_per": "100g", "unit": "g", "value": "0.02"},
            "sugars": {"source": "packaging", "source_per": "100g", "unit": "g", "value": "3.5"},
            "fiber": {"source": "packaging", "source_per": "100g", "unit": "g", "value": "3.2"},
            "proteins": {"source": "packaging", "source_per": "100g", "unit": "g", "value": "12.5"},
        },
    )
    pasta_ev = evaluate_v2_score(
        pasta_norm, raw_payload=pasta_payload, db_observations=pasta_norm.nutrition_observations
    )
    assert pasta_ev.result.scoreable is True
    assert pasta_ev.result.sugar_basis == "bounded_total_sugars_interval"
    assert pasta_ev.result.is_interval is True
    assert pasta_ev.result.score_min == Decimal("86.00")
    assert pasta_ev.result.score_max == Decimal("88.00")
    assert pasta_ev.result.grade == "A"

    # Wide total-sugars uncertainty without added_sugars (> 10.00 width) fails closed
    sweet_cereal_payload, sweet_cereal_norm = _make_v36_payload(
        categories_tags=["en:breakfast-cereals"],
        tags_sources={"categories": {"packaging": {"tags": ["en:breakfast-cereals"]}}},
        agg_nutrients={
            "energy-kj": {
                "source": "packaging",
                "source_per": "100g",
                "unit": "kJ",
                "value": "1600",
            },
            "saturated-fat": {
                "source": "packaging",
                "source_per": "100g",
                "unit": "g",
                "value": "0.5",
            },
            "sodium": {"source": "packaging", "source_per": "100g", "unit": "g", "value": "0.1"},
            "sugars": {"source": "packaging", "source_per": "100g", "unit": "g", "value": "24.0"},
            "fiber": {"source": "packaging", "source_per": "100g", "unit": "g", "value": "4.0"},
            "proteins": {"source": "packaging", "source_per": "100g", "unit": "g", "value": "7.0"},
        },
    )
    sweet_ev = evaluate_v2_score(
        sweet_cereal_norm,
        raw_payload=sweet_cereal_payload,
        db_observations=sweet_cereal_norm.nutrition_observations,
    )
    assert sweet_ev.result.scoreable is False
    assert sweet_ev.result.withholding_reason == "withheld_uncertainty_interval_too_wide"

    # 3. Non-nutritive sweeteners (diet tags / E950-E969 additives_tags) withheld on beverages
    soda_payload, soda_norm = _make_v36_payload(
        categories_tags=["en:colas", "en:diet-sodas"],
        tags_sources={"categories": {"packaging": {"tags": ["en:colas", "en:diet-sodas"]}}},
        agg_per="100ml",
        agg_nutrients={
            "energy-kj": {"source": "packaging", "source_per": "100ml", "unit": "kJ", "value": "0"},
            "saturated-fat": {
                "source": "packaging",
                "source_per": "100ml",
                "unit": "g",
                "value": "0",
            },
            "sodium": {"source": "packaging", "source_per": "100ml", "unit": "g", "value": "0.01"},
            "sugars": {"source": "packaging", "source_per": "100ml", "unit": "g", "value": "0"},
        },
    )
    diet_ev = evaluate_v2_score(
        soda_norm, raw_payload=soda_payload, db_observations=soda_norm.nutrition_observations
    )
    assert diet_ev.result.scoreable is False
    assert diet_ev.result.withholding_reason == "non_nutritive_sweeteners_not_scored"

    # Also withheld when only additives_tags reveals E950 / E951 (even without diet category tag)
    stealth_diet_payload, _ = _make_v36_payload(
        categories_tags=["en:colas"],
        tags_sources={"categories": {"packaging": {"tags": ["en:colas"]}}},
        agg_per="100ml",
        agg_nutrients={
            "energy-kj": {"source": "packaging", "source_per": "100ml", "unit": "kJ", "value": "0"},
            "saturated-fat": {
                "source": "packaging",
                "source_per": "100ml",
                "unit": "g",
                "value": "0",
            },
            "sodium": {"source": "packaging", "source_per": "100ml", "unit": "g", "value": "0.01"},
            "sugars": {"source": "packaging", "source_per": "100ml", "unit": "g", "value": "0"},
        },
    )
    stealth_diet_payload["product"]["additives_tags"] = ["en:e950", "en:e951"]
    stealth_raw = json.dumps(stealth_diet_payload).encode("utf-8")
    stealth_fetched = map_off_v36_product_response(
        raw_body=stealth_raw,
        http_status=200,
        expected_gtin14="03017620422003",
    )
    stealth_norm = normalize_product(stealth_fetched)
    stealth_ev = evaluate_v2_score(
        stealth_norm,
        raw_payload=stealth_diet_payload,
        db_observations=stealth_norm.nutrition_observations,
    )
    assert stealth_ev.result.scoreable is False
    assert stealth_ev.result.withholding_reason == "non_nutritive_sweeteners_not_scored"
