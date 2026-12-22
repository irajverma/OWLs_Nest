"""Unit & fixture verification tests for Stage 3B v1.1.0 methodology and engine."""

from __future__ import annotations

import copy
import dataclasses
import json
from decimal import Decimal
from pathlib import Path
from typing import TYPE_CHECKING, Any

import pytest

from app.integrations.open_food_facts.bounded_json import (
    dumps_exact_json,
    parse_bounded_json_text,
)
from app.integrations.open_food_facts.mapper import map_off_v36_product_response
from app.services.barcode import validate_barcode
from app.services.normalisation import normalize_product
from app.services.scoring.adapter_v1_1 import build_scoring_input_v1_1
from app.services.scoring.dispatcher import evaluate_score_for_source, get_engine
from app.services.scoring.taxonomy import TAG_SOURCE_RULE_HASH, TAXONOMY_HASH
from app.services.scoring.taxonomy_v1_1 import TAG_SOURCE_RULE_HASH_V1_1, TAXONOMY_HASH_V1_1
from app.services.scoring.types import (
    ENGINE_VERSION_V1,
    ENGINE_VERSION_V1_1,
    ScoringObservationIntegrityError,
    UnsupportedScoringSourceError,
)
from app.services.scoring.v1_1 import (
    ScoreEngineV1_1,
    scoring_input_v1_1_to_payload,
    verify_input_snapshot_hash,
)

if TYPE_CHECKING:
    from app.services.normalization_types import NormalizedProduct

_FIXTURES_DIR = Path(__file__).resolve().parent / "fixtures" / "off_v3_6" / "fixtures"


def _make_v36_raw_envelope(
    *,
    code: str = "3017620422003",
    product_type: Any = "food",
    schema_version: Any = 1004,
    categories_tags: Any = None,
    tags_sources: Any = None,
    nutrients: Any = None,
    preparation: Any = "as_sold",
    aggregated_source: str = "packaging",
    omit_categories_tags: bool = False,
    omit_tags_sources: bool = False,
    omit_nutrition: bool = False,
    omit_aggregated_set: bool = False,
    omit_preparation: bool = False,
    raw_nutrition_override: Any = None,
    raw_aggregated_override: Any = None,
) -> dict[str, Any]:
    prod: dict[str, Any] = {
        "code": code,
        "product_type": product_type,
        "schema_version": schema_version,
    }
    if not omit_categories_tags:
        prod["categories_tags"] = (
            ["en:crackers"]
            if categories_tags is None and categories_tags != "__none__"
            else categories_tags
        )
    if categories_tags == "__none__":
        prod["categories_tags"] = None

    if not omit_tags_sources:
        prod["tags_sources"] = (
            {"categories": {"user": {"tags": ["en:crackers"]}}}
            if tags_sources is None
            else tags_sources
        )

    if not omit_nutrition:
        if raw_nutrition_override is not None:
            prod["nutrition"] = raw_nutrition_override
        else:
            agg: dict[str, Any]
            if raw_aggregated_override is not None:
                agg = raw_aggregated_override
            else:
                agg = {
                    "source": aggregated_source,
                    "nutrients": {} if nutrients is None else nutrients,
                }
                if not omit_preparation:
                    agg["preparation"] = preparation
            prod["nutrition"] = {} if omit_aggregated_set else {"aggregated_set": agg}

    return {"status": "success", "product": prod}


def _normalize_synthetic_v36(
    raw_envelope: dict[str, Any],
) -> tuple[NormalizedProduct, dict[str, Any]]:
    raw_bytes = dumps_exact_json(raw_envelope).encode("utf-8")
    code = str(raw_envelope["product"]["code"])
    validated = validate_barcode(code)
    fetched = map_off_v36_product_response(
        raw_body=raw_bytes,
        http_status=200,
        expected_gtin14=validated.gtin14,
    )
    normalized = normalize_product(fetched, validated_barcode=validated)
    return normalized, raw_envelope


def _solid_eligible_nutrients(
    *,
    source: str = "packaging",
    energy_kj: Decimal = Decimal("1750"),
    saturated_fat: Decimal = Decimal("1.5"),
    added_sugars: Decimal = Decimal("2.0"),
    sugars: Decimal = Decimal("3.0"),
    sodium_g: Decimal = Decimal("0.4"),
    fiber: Decimal | None = Decimal("6.0"),
    proteins: Decimal | None = Decimal("9.0"),
) -> dict[str, Any]:
    data: dict[str, Any] = {
        "energy-kj": {"value": energy_kj, "unit": "kJ", "source_per": "100g", "source": source},
        "saturated-fat": {
            "value": saturated_fat,
            "unit": "g",
            "source_per": "100g",
            "source": source,
        },
        "added-sugars": {
            "value": added_sugars,
            "unit": "g",
            "source_per": "100g",
            "source": source,
        },
        "sugars": {"value": sugars, "unit": "g", "source_per": "100g", "source": source},
        "sodium": {"value": sodium_g, "unit": "g", "source_per": "100g", "source": source},
    }
    if fiber is not None:
        data["fiber"] = {"value": fiber, "unit": "g", "source_per": "100g", "source": source}
    if proteins is not None:
        data["proteins"] = {"value": proteins, "unit": "g", "source_per": "100g", "source": source}
    return data


def test_v1_hashes_and_engine_remain_frozen() -> None:
    """Confirm v1.0.0 hashes remain untouched and distinct from v1.1.0 hashes."""
    assert TAXONOMY_HASH == "7c2bc4e5a2324f03bfc3f316bc9a019db3b949d336d008d8ddce4132cdb2dd81"
    assert (
        TAG_SOURCE_RULE_HASH == "256b38ae05b644aaf063c8b8b4abcc0e2f19360755354587ddbfae5f6774ced4"
    )
    assert TAG_SOURCE_RULE_HASH_V1_1 != TAG_SOURCE_RULE_HASH
    assert TAXONOMY_HASH_V1_1 != TAXONOMY_HASH
    assert get_engine(ENGINE_VERSION_V1).engine_version == "v1.0.0"
    assert get_engine(ENGINE_VERSION_V1_1).engine_version == "v1.1.0"
    with pytest.raises(ValueError, match="Unsupported scoring engine version"):
        get_engine("v9.9.9")


def test_strict_source_version_dispatch_rejects_cross_version_and_unknown() -> None:
    """Verify v3 -> v1.0.0, v3.6 -> v1.1.0, and fail-closed unknown versions."""
    raw = _make_v36_raw_envelope(nutrients=_solid_eligible_nutrients())
    normalized, parsed_raw = _normalize_synthetic_v36(raw)

    eval_v36 = evaluate_score_for_source(normalized, raw_payload=parsed_raw)
    assert eval_v36.result.engine_version == "v1.1.0"
    assert eval_v36.result.scoreable is True
    assert eval_v36.result.score == Decimal("80.00")
    assert eval_v36.result.grade == "A"

    as_v3 = dataclasses.replace(normalized, source_api_version="v3")
    with pytest.raises(UnsupportedScoringSourceError):
        build_scoring_input_v1_1(as_v3, raw_payload=parsed_raw)

    as_unknown = dataclasses.replace(normalized, source_api_version="v4")
    with pytest.raises(UnsupportedScoringSourceError):
        evaluate_score_for_source(as_unknown, raw_payload=parsed_raw)


def test_manufacturer_and_packaging_nutrition_provenance_policy() -> None:
    """Restore approved policy: both packaging (declared) and manufacturer (inferred) qualify."""
    pkg_raw = _make_v36_raw_envelope(nutrients=_solid_eligible_nutrients(source="packaging"))
    pkg_norm, pkg_payload = _normalize_synthetic_v36(pkg_raw)
    assert {n.nutrient_key: n.value_origin for n in pkg_norm.nutrition_facts}[
        "energy_kj"
    ] == "declared"
    pkg_eval = evaluate_score_for_source(pkg_norm, raw_payload=pkg_payload)
    assert pkg_eval.result.scoreable is True
    assert pkg_eval.result.score == Decimal("80.00")
    assert pkg_eval.result.grade == "A"

    mfg_raw = _make_v36_raw_envelope(nutrients=_solid_eligible_nutrients(source="manufacturer"))
    mfg_norm, mfg_payload = _normalize_synthetic_v36(mfg_raw)
    assert {n.nutrient_key: n.value_origin for n in mfg_norm.nutrition_facts}[
        "energy_kj"
    ] == "inferred"
    mfg_eval = evaluate_score_for_source(mfg_norm, raw_payload=mfg_payload)
    assert mfg_eval.result.scoreable is True
    assert mfg_eval.result.score == Decimal("80.00")
    assert mfg_eval.result.grade == "A"
    # Distinct canonical nutrition value_origin ensures distinct input_hash
    assert pkg_eval.result.input_hash != mfg_eval.result.input_hash

    # Category provenance remains strictly D-020: manufacturer in tags_sources stays non-allowlisted
    mfg_cat_raw = _make_v36_raw_envelope(
        tags_sources={"categories": {"manufacturer": {"tags": ["en:crackers"]}}},
        nutrients=_solid_eligible_nutrients(source="manufacturer"),
    )
    mfg_cat_norm, mfg_cat_payload = _normalize_synthetic_v36(mfg_cat_raw)
    mfg_cat_eval = evaluate_score_for_source(mfg_cat_norm, raw_payload=mfg_cat_payload)
    assert mfg_cat_eval.result.scoreable is False
    assert mfg_cat_eval.result.withholding_reason == "ambiguous_category"


def test_v36_policy_exclusions_estimate_rules_ml_and_modifiers() -> None:
    """Estimate, rules, ml, and modified observations cannot supply Gate 4 scoring values."""
    for src in ("estimate", "rules", "ml"):
        raw = _make_v36_raw_envelope(nutrients=_solid_eligible_nutrients(source=src))
        norm, payload = _normalize_synthetic_v36(raw)
        res = evaluate_score_for_source(norm, raw_payload=payload).result
        assert res.scoreable is False
        assert res.withholding_reason == "missing_required_negative_nutrient"
        assert "100g:added_sugars" in res.missing_inputs

    # Eligible core + estimate added_sugars -> Gate 4e missing_or_ineligible_added_sugars
    mixed_est_nutr = _solid_eligible_nutrients(source="packaging")
    mixed_est_nutr["added-sugars"] = {
        "value": Decimal("0"),
        "unit": "g",
        "source_per": "100g",
        "source": "estimate",
    }
    mixed_raw = _make_v36_raw_envelope(nutrients=mixed_est_nutr)
    mixed_norm, mixed_payload = _normalize_synthetic_v36(mixed_raw)
    mixed_res = evaluate_score_for_source(mixed_norm, raw_payload=mixed_payload).result
    assert mixed_res.scoreable is False
    assert mixed_res.withholding_reason == "missing_or_ineligible_added_sugars"

    # Modified (~ / < / >) core value -> Gate 4e missing_required_negative_nutrient
    for mod in ("~", "<", ">"):
        mod_nutr = _solid_eligible_nutrients(source="packaging")
        mod_nutr["saturated-fat"]["modifier"] = mod
        mod_norm, mod_payload = _normalize_synthetic_v36(_make_v36_raw_envelope(nutrients=mod_nutr))
        mod_res = evaluate_score_for_source(mod_norm, raw_payload=mod_payload).result
        assert mod_res.scoreable is False
        assert mod_res.withholding_reason == "missing_required_negative_nutrient"


def test_five_gate_precedence_and_gate2_isolation() -> None:
    """Verify exact Gate 1 -> Gate 2 (exclusions only) -> Gate 3 -> Gate 4 -> Gate 5 precedence."""
    # Gate 1(1b): strict built-in int == 1004 before Gate 2 exclusions
    raw_bad_sv = _make_v36_raw_envelope(
        schema_version="1004",
        categories_tags=["en:chocolates"],
        tags_sources={"categories": {"user": {"tags": ["en:chocolates"]}}},
        nutrients=_solid_eligible_nutrients(),
    )
    norm_bad_sv, p_bad_sv = _normalize_synthetic_v36(raw_bad_sv)
    res_bad_sv = evaluate_score_for_source(norm_bad_sv, raw_payload=p_bad_sv).result
    assert res_bad_sv.withholding_reason == "unsupported_source_schema_version"

    # Gate 1(1c): malformed categories_tags beats Gate 2 exclusions in tags_sources
    base_norm, _ = _normalize_synthetic_v36(
        _make_v36_raw_envelope(nutrients=_solid_eligible_nutrients())
    )
    raw_bad_cats = _make_v36_raw_envelope(
        categories_tags="en:chocolates",
        tags_sources={"categories": {"user": {"tags": ["en:chocolates"]}}},
        nutrients=_solid_eligible_nutrients(),
    )
    res_bad_cats = evaluate_score_for_source(base_norm, raw_payload=raw_bad_cats).result
    assert res_bad_cats.withholding_reason == "malformed_categories_tags"

    # Gate 1(1e): prepared preparation beats Gate 2 exclusion tag in categories
    raw_prep = _make_v36_raw_envelope(
        categories_tags=["en:chocolates"],
        tags_sources={"categories": {"user": {"tags": ["en:chocolates"]}}},
        preparation="prepared",
        nutrients=_solid_eligible_nutrients(),
    )
    norm_prep, p_prep = _normalize_synthetic_v36(raw_prep)
    res_prep = evaluate_score_for_source(norm_prep, raw_payload=p_prep).result
    assert res_prep.withholding_reason == "unsupported_nutrition_preparation"

    # Gate 2: exclusion beats Gate 3 malformed/unknown provenance (partial_for_exclusions)
    raw_g2 = _make_v36_raw_envelope(
        categories_tags=["en:crackers"],
        tags_sources={
            "categories": {
                "packaging": {"tags": ["en:chocolates"]},
                "future_ai": "not-a-bucket",
            }
        },
        nutrients=_solid_eligible_nutrients(),
    )
    norm_g2, p_g2 = _normalize_synthetic_v36(raw_g2)
    si_g2 = build_scoring_input_v1_1(norm_g2, raw_payload=p_g2)
    assert si_g2.input_completeness_stage == "withheld_gate2"
    assert si_g2.tags_sources_state == "partial_for_exclusions"
    assert si_g2.category_provenance == "not_evaluated"
    assert ScoreEngineV1_1().evaluate_score(si_g2).withholding_reason == "out_of_profile_coverage"

    # Gate 3: unknown source key fails closed even when user allowlist is also present
    raw_unk = _make_v36_raw_envelope(
        tags_sources={
            "categories": {
                "user": {"tags": ["en:crackers"]},
                "custom_partner_feed": {"tags": ["en:crackers"]},
            }
        },
        nutrients=_solid_eligible_nutrients(),
    )
    norm_unk, p_unk = _normalize_synthetic_v36(raw_unk)
    res_unk = evaluate_score_for_source(norm_unk, raw_payload=p_unk).result
    assert res_unk.withholding_reason == "unknown_category_provenance_source"

    # Different unknown source key produces distinct input_hash
    raw_unk2 = _make_v36_raw_envelope(
        tags_sources={
            "categories": {
                "user": {"tags": ["en:crackers"]},
                "other_partner_feed": {"tags": ["en:crackers"]},
            }
        },
        nutrients=_solid_eligible_nutrients(),
    )
    norm_unk2, p_unk2 = _normalize_synthetic_v36(raw_unk2)
    res_unk2 = evaluate_score_for_source(norm_unk2, raw_payload=p_unk2).result
    assert res_unk2.withholding_reason == "unknown_category_provenance_source"
    assert res_unk.input_hash != res_unk2.input_hash


def test_five_case_integrity_vs_early_withholding_and_anticollision() -> None:
    """Explicitly distinguish container withholding from ObservationIntegrityError."""
    # Case 1: missing nutrition / aggregated_set container with valid obs-v2 hash -> Gate 1 withhold
    no_nutr_raw = _make_v36_raw_envelope(omit_nutrition=True)
    no_nutr_norm, no_nutr_p = _normalize_synthetic_v36(no_nutr_raw)
    res_case1_a = evaluate_score_for_source(no_nutr_norm, raw_payload=no_nutr_p).result
    assert res_case1_a.withholding_reason == "missing_or_invalid_v36_nutrition"

    null_agg_raw = _make_v36_raw_envelope(raw_nutrition_override={"aggregated_set": None})
    res_case1_b = evaluate_score_for_source(no_nutr_norm, raw_payload=null_agg_raw).result
    assert res_case1_b.withholding_reason == "missing_or_invalid_v36_nutrition"
    assert res_case1_a.input_hash != res_case1_b.input_hash

    base_norm, base_p = _normalize_synthetic_v36(
        _make_v36_raw_envelope(nutrients=_solid_eligible_nutrients())
    )

    # Case 2: missing observation hash metadata -> raises ScoringObservationIntegrityError
    missing_meta = dataclasses.replace(
        base_norm, observation_hash_version=None, observation_set_hash=None
    )
    with pytest.raises(ScoringObservationIntegrityError, match="Missing v3.6 observation hash"):
        build_scoring_input_v1_1(missing_meta, raw_payload=base_p)

    # Case 3: unsupported observation hash version -> raises ScoringObservationIntegrityError
    bad_ver = dataclasses.replace(base_norm, observation_hash_version="obs-v1")  # type: ignore[arg-type]
    with pytest.raises(
        ScoringObservationIntegrityError, match="Unsupported observation_hash_version"
    ):
        build_scoring_input_v1_1(bad_ver, raw_payload=base_p)

    # Case 4: invalid / tampered observation_set_hash -> raises ScoringObservationIntegrityError
    tampered_hash = dataclasses.replace(base_norm, observation_set_hash="0" * 64)
    with pytest.raises(ScoringObservationIntegrityError, match="Observation-set hash mismatch"):
        build_scoring_input_v1_1(tampered_hash, raw_payload=base_p)

    # Engine direct call also refuses missing/unsupported observation metadata
    valid_si = build_scoring_input_v1_1(base_norm, raw_payload=base_p)
    with pytest.raises(ScoringObservationIntegrityError):
        ScoreEngineV1_1().evaluate_score(
            dataclasses.replace(valid_si, observation_hash_version=None, observation_set_hash=None)
        )

    # Stage & payload anti-collision checks
    n_miss, p_miss = _normalize_synthetic_v36(
        _make_v36_raw_envelope(omit_categories_tags=True, nutrients={})
    )
    si_missing_cats = build_scoring_input_v1_1(n_miss, raw_payload=p_miss)
    n_null, p_null = _normalize_synthetic_v36(
        _make_v36_raw_envelope(categories_tags="__none__", nutrients={})
    )
    si_null_cats = build_scoring_input_v1_1(n_null, raw_payload=p_null)
    n_empty, p_empty = _normalize_synthetic_v36(
        _make_v36_raw_envelope(categories_tags=[], nutrients={})
    )
    si_empty_cats = build_scoring_input_v1_1(n_empty, raw_payload=p_empty)
    hashes = {
        ScoreEngineV1_1().compute_input_hash(si_missing_cats),
        ScoreEngineV1_1().compute_input_hash(si_null_cats),
        ScoreEngineV1_1().compute_input_hash(si_empty_cats),
    }
    assert len(hashes) == 3

    # Simulated JSONB key reordering must still verify cleanly via canonical re-serialization
    snapshot_dict = scoring_input_v1_1_to_payload(valid_si)
    reversed_snapshot = {k: snapshot_dict[k] for k in reversed(list(snapshot_dict.keys()))}
    assert verify_input_snapshot_hash(
        reversed_snapshot,
        res := evaluate_score_for_source(base_norm, raw_payload=base_p).result.input_hash,
    )
    tampered_snapshot = copy.deepcopy(reversed_snapshot)
    tampered_snapshot["raw_v36_nutrition_state"] = "corrupted"
    assert not verify_input_snapshot_hash(tampered_snapshot, res)


def test_dedicated_gate4_gate5_synthetic_and_reference_vectors() -> None:
    """Independently test Gate 4, Gate 5, intervals, protein cap, and derived nutrients."""
    # 1. Beverage interval zero-width collapse under N >= 11 protein cap
    bev_nutr = {
        "energy-kj": {
            "value": Decimal("180"),
            "unit": "kJ",
            "source_per": "100ml",
            "source": "packaging",
        },
        "saturated-fat": {
            "value": Decimal("0"),
            "unit": "g",
            "source_per": "100ml",
            "source": "packaging",
        },
        "added-sugars": {
            "value": Decimal("9.5"),
            "unit": "g",
            "source_per": "100ml",
            "source": "manufacturer",
        },
        "sodium": {
            "value": Decimal("0.010"),
            "unit": "g",
            "source_per": "100ml",
            "source": "packaging",
        },
        "fiber": {"value": Decimal("0"), "unit": "g", "source_per": "100ml", "source": "packaging"},
    }
    bev_raw = _make_v36_raw_envelope(
        code="5449000011527",
        categories_tags=["en:sodas"],
        tags_sources={"categories": {"user": {"tags": ["en:sodas"]}}},
        nutrients=bev_nutr,
    )
    bev_norm, bev_p = _normalize_synthetic_v36(bev_raw)
    bev_res = evaluate_score_for_source(bev_norm, raw_payload=bev_p).result
    assert bev_res.scoreable is True
    assert bev_res.is_interval is False
    assert bev_res.protein_capped is True
    assert bev_res.negative_points == 15
    assert bev_res.score == Decimal("50.00")
    assert bev_res.grade == "C"
    assert bev_res.missing_inputs == ("100ml:proteins",)

    # 2. Active positive interval (missing fiber crossing grade boundary, B-A)
    int_nutr = _solid_eligible_nutrients(
        source="manufacturer",
        energy_kj=Decimal("1000"),
        saturated_fat=Decimal("1.5"),
        added_sugars=Decimal("3.0"),
        sugars=Decimal("4.0"),
        sodium_g=Decimal("0.300"),
        fiber=None,
        proteins=Decimal("8.5"),
    )
    int_raw = _make_v36_raw_envelope(
        categories_tags=["en:breads"],
        tags_sources={"categories": {"packager": {"tags": ["en:breads"]}}},
        nutrients=int_nutr,
    )
    int_norm, int_p = _normalize_synthetic_v36(int_raw)
    int_res = evaluate_score_for_source(int_norm, raw_payload=int_p).result
    assert int_res.scoreable is True
    assert int_res.is_interval is True
    assert int_res.score is None
    assert int_res.score_min == Decimal("76.00")
    assert int_res.score_max == Decimal("86.00")
    assert int_res.grade is None
    assert int_res.grade_min == "B"
    assert int_res.grade_max == "A"
    assert int_res.missing_inputs == ("100g:fiber",)

    # 3. Excessive uncertainty withheld at Gate 5 (both fiber & proteins missing when N < 11)
    wide_nutr = _solid_eligible_nutrients(
        energy_kj=Decimal("1000"),
        saturated_fat=Decimal("1.5"),
        added_sugars=Decimal("3.0"),
        sugars=Decimal("4.0"),
        sodium_g=Decimal("0.300"),
        fiber=None,
        proteins=None,
    )
    wide_norm, wide_p = _normalize_synthetic_v36(_make_v36_raw_envelope(nutrients=wide_nutr))
    wide_res = evaluate_score_for_source(wide_norm, raw_payload=wide_p).result
    assert wide_res.scoreable is False
    assert wide_res.withholding_reason == "withheld_insufficient_positive_data"
    assert wide_res.missing_inputs == ("100g:fiber", "100g:proteins")

    # 4. Derived energy_kj (from energy_kcal) & kg -> g conversion
    drv_nutr = {
        "energy-kcal": {
            "value": Decimal("400"),
            "unit": "kcal",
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
            "value": Decimal("0.0004"),
            "unit": "kg",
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
    }
    drv_norm, drv_p = _normalize_synthetic_v36(_make_v36_raw_envelope(nutrients=drv_nutr))
    drv_res = evaluate_score_for_source(drv_norm, raw_payload=drv_p).result
    assert drv_res.scoreable is True
    assert drv_res.score == Decimal("82.00")
    assert drv_res.grade == "A"

    # 5. Added sugars > sugars + 0.5 -> Gate 4f withholding
    bad_sug_nutr = _solid_eligible_nutrients(added_sugars=Decimal("5.0"), sugars=Decimal("3.0"))
    bad_sug_norm, bad_sug_p = _normalize_synthetic_v36(
        _make_v36_raw_envelope(nutrients=bad_sug_nutr)
    )
    assert (
        evaluate_score_for_source(bad_sug_norm, raw_payload=bad_sug_p).result.withholding_reason
        == "added_sugars_exceeds_total_sugars"
    )


def test_all_20_phase3a_fixtures_deterministic_v1_1_withholdings() -> None:
    """Verify all 20 Phase 3A fixtures establish exact Gate 1-3 withholding expectations."""
    expected_counts = {
        "ambiguous_category": 14,
        "out_of_profile_coverage": 5,
        "unsupported_nutrition_preparation": 1,
    }
    observed_counts: dict[str, int] = {}
    fixture_files = sorted(_FIXTURES_DIR.rglob("p3a-*.json"))
    assert len(fixture_files) == 20

    for fpath in fixture_files:
        raw_bytes = fpath.read_bytes()
        decoded = parse_bounded_json_text(
            raw_bytes.decode("utf-8"),
            parse_float="decimal",
            reject_duplicate_keys=True,
            require_object_root=True,
        )
        gtin14 = validate_barcode(str(decoded["product"]["code"])).gtin14
        fetched = map_off_v36_product_response(
            raw_body=raw_bytes,
            http_status=200,
            expected_gtin14=gtin14,
        )
        normalized = normalize_product(
            fetched, validated_barcode=validate_barcode(str(decoded["product"]["code"]))
        )
        ev = evaluate_score_for_source(normalized, raw_payload=decoded)
        assert ev.result.engine_version == "v1.1.0"
        assert ev.result.scoreable is False
        assert ev.result.withholding_reason is not None
        assert verify_input_snapshot_hash(
            json.loads(json.dumps(ev.input_snapshot)), ev.result.input_hash
        )
        observed_counts[ev.result.withholding_reason] = (
            observed_counts.get(ev.result.withholding_reason, 0) + 1
        )

    assert observed_counts == expected_counts
