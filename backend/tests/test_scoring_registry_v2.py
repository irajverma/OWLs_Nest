"""Controlled Category Registry governance and validation tests for v2.0.0."""

from __future__ import annotations

from decimal import Decimal

import pytest

from app.services.scoring.registry_v2 import (
    DEFAULT_CATEGORY_REGISTRY_V2,
    DEFAULT_PROFILE_REGISTRY_V2,
    CategoryDefinition,
    CategoryRegistrySnapshot,
    ProfileRegistrySnapshot,
    ProfileThresholdSpec,
    ScoreScaleSpec,
    validate_registry_identifier_limits,
)


def _synthetic_scale() -> ScoreScaleSpec:
    return ScoreScaleSpec(
        scale_id="test_scale_0_100",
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


def _synthetic_profile(
    profile_id: str = "test_solid_100g",
    *,
    basis: str = "100g",
    calibration_status: str = "approved",
) -> ProfileThresholdSpec:
    return ProfileThresholdSpec(
        profile_id=profile_id,
        profile_version="test-v1",
        basis=basis,  # type: ignore[arg-type]
        calibration_status=calibration_status,  # type: ignore[arg-type]
        scientific_approval_ref="TEST-ONLY-SYNTHETIC" if calibration_status == "approved" else None,
        scale_spec=_synthetic_scale(),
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
    )


def test_production_default_registries_have_zero_approved_profiles_or_categories() -> None:
    assert DEFAULT_CATEGORY_REGISTRY_V2.approved_categories() == ()
    assert len(DEFAULT_PROFILE_REGISTRY_V2.profiles) == 3
    for prof in DEFAULT_PROFILE_REGISTRY_V2.profiles:
        assert prof.calibration_status == "provisional_launch"
        assert prof.scientific_approval_ref is None
        assert prof.provisional_policy_ref is not None
    assert len(DEFAULT_CATEGORY_REGISTRY_V2.provisional_categories()) == 3
    validate_registry_identifier_limits(DEFAULT_CATEGORY_REGISTRY_V2)

    policy_hits = DEFAULT_CATEGORY_REGISTRY_V2.find_policy_exclusions(
        {"en:spices", "en:baby-foods", "en:alcoholic-beverages"}
    )
    assert policy_hits == ("en:alcoholic-beverages", "en:baby-foods", "en:spices")

    provisional_solid = DEFAULT_CATEGORY_REGISTRY_V2.resolve_category(
        {"en:breads": ("inferred_packaging",)}
    )
    assert provisional_solid.outcome == "resolved_provisional"
    assert provisional_solid.category is not None
    assert provisional_solid.category.category_id == "provisional_staple_solids_100g"

    provisional_water = DEFAULT_CATEGORY_REGISTRY_V2.resolve_category(
        {"en:waters": ("accepted_user",)}
    )
    assert provisional_water.outcome == "resolved_provisional"
    assert provisional_water.category is not None
    assert provisional_water.category.category_id == "provisional_plain_drinking_waters_100ml"

    # Excluded child high-risk solids remain withheld in scientific_review even alongside en:pastas
    mixed_prepared = DEFAULT_CATEGORY_REGISTRY_V2.resolve_category(
        {"en:pastas": ("inferred_packaging",), "en:prepared-meals": ("inferred_packaging",)}
    )
    assert mixed_prepared.outcome == "pending_scientific_review"

    dairy = DEFAULT_CATEGORY_REGISTRY_V2.resolve_category(
        {"en:yogurts": ("recognized_manufacturer",)}
    )
    assert dairy.outcome == "pending_scientific_review"

    # Provisional governance strictly forbids setting scientific_approval_ref or omitting provisional_policy_ref
    with pytest.raises(ValueError, match="cannot set scientific_approval_ref"):
        _synthetic_profile("bad_prov", calibration_status="approved").__class__(
            profile_id="bad_prov",
            profile_version="v2.0.0-provisional-launch",
            basis="100g",
            calibration_status="provisional_launch",
            scientific_approval_ref="FAKE-EXPERT-REF",
            provisional_policy_ref="OWL-LAUNCH-2026",
            scale_spec=_synthetic_scale(),
            energy_kj_tiers=(),
            saturated_fat_tiers=(),
            sodium_mg_tiers=(),
            sugars_tiers=(),
            fiber_tiers=(),
            proteins_tiers=(),
            protein_cap_min_negative_points=None,
            max_score_interval_width=Decimal("10.00"),
            expected_units={},
        )

    with pytest.raises(ValueError, match="provisional_policy_ref"):
        CategoryDefinition(
            category_id="bad_prov_cat",
            domain="human_edible",
            status="provisional_launch",
            profile_id="general_solid_foods_100g",
            required_basis="100g",
            included_canonical_tags=frozenset({"en:breads"}),
            allowed_tag_sources=frozenset({"accepted_user"}),
            provisional_policy_ref=" ",
        )


def test_registry_governance_guards_reject_unsafe_definitions() -> None:
    with pytest.raises(ValueError, match="Broad root tag"):
        CategoryDefinition(
            category_id="bad_broad",
            domain="human_edible",
            status="scientific_review",
            profile_id=None,
            required_basis=None,
            included_canonical_tags=frozenset({"en:foods"}),
        )

    with pytest.raises(ValueError, match="scientific_approval_ref"):
        _synthetic_profile("missing_ref", calibration_status="approved").__class__(
            profile_id="missing_ref",
            profile_version="test-v1",
            basis="100g",
            calibration_status="approved",
            scientific_approval_ref=" ",
            scale_spec=_synthetic_scale(),
            energy_kj_tiers=(),
            saturated_fat_tiers=(),
            sodium_mg_tiers=(),
            sugars_tiers=(),
            fiber_tiers=(),
            proteins_tiers=(),
            protein_cap_min_negative_points=None,
            max_score_interval_width=Decimal("10.00"),
            expected_units={},
        )

    unapproved_prof = _synthetic_profile("unapproved_prof", calibration_status="scientific_review")
    prof_reg = ProfileRegistrySnapshot(registry_version="test", profiles=(unapproved_prof,))
    with pytest.raises(ValueError, match="cannot reference unapproved profile"):
        CategoryRegistrySnapshot(
            registry_version="test",
            profile_registry=prof_reg,
            categories=(
                CategoryDefinition(
                    category_id="bad_cat",
                    domain="human_edible",
                    status="approved",
                    profile_id="unapproved_prof",
                    required_basis="100g",
                    included_canonical_tags=frozenset({"en:breads"}),
                    allowed_tag_sources=frozenset({"accepted_user"}),
                    scientific_approval_ref="TEST-REF",
                ),
            ),
        )


def test_synthetic_registry_resolves_exclusions_ambiguity_and_hash_changes() -> None:
    solid = _synthetic_profile("syn_solid", basis="100g")
    bev = _synthetic_profile("syn_bev", basis="100ml")
    prof_reg_a = ProfileRegistrySnapshot(registry_version="test-1", profiles=(solid, bev))
    prof_reg_b = ProfileRegistrySnapshot(registry_version="test-1", profiles=(solid,))
    assert prof_reg_a.profile_registry_hash != prof_reg_b.profile_registry_hash

    reg = CategoryRegistrySnapshot(
        registry_version="test-1",
        profile_registry=prof_reg_a,
        categories=(
            CategoryDefinition(
                category_id="syn_breads",
                domain="human_edible",
                status="approved",
                profile_id="syn_solid",
                required_basis="100g",
                included_canonical_tags=frozenset({"en:breads"}),
                allowed_tag_sources=frozenset({"accepted_user"}),
                scientific_approval_ref="TEST-1",
            ),
            CategoryDefinition(
                category_id="syn_waters",
                domain="human_edible",
                status="approved",
                profile_id="syn_bev",
                required_basis="100ml",
                included_canonical_tags=frozenset({"en:waters"}),
                excluded_child_tags=frozenset({"en:flavored-waters"}),
                allowed_tag_sources=frozenset({"accepted_user"}),
                scientific_approval_ref="TEST-1",
            ),
        ),
    )

    assert reg.resolve_category({"en:flavored-waters": ("accepted_user",)}).outcome == (
        "unsupported_category"
    )
    ambiguous = reg.resolve_category(
        {"en:breads": ("accepted_user",), "en:waters": ("accepted_user",)}
    )
    assert ambiguous.outcome == "ambiguous_category"
    resolved = reg.resolve_category({"en:breads": ("accepted_user",)})
    assert resolved.outcome == "resolved_approved"
    assert resolved.category is not None
    assert resolved.category.category_id == "syn_breads"

    # Excluded child tag blocks parent resolution even when parent tag is also present
    assert (
        reg.resolve_category(
            {"en:waters": ("accepted_user",), "en:flavored-waters": ("accepted_user",)}
        ).outcome
        == "unsupported_category"
    )


def test_leaf_to_parent_resolution_preserves_provenance_and_separates_compound_seasonings() -> None:
    solid = _synthetic_profile("syn_solid", basis="100g")
    prof_reg = ProfileRegistrySnapshot(registry_version="test-leaf", profiles=(solid,))
    cereal_cat = CategoryDefinition(
        category_id="syn_cereals",
        domain="human_edible",
        status="approved",
        profile_id="syn_solid",
        required_basis="100g",
        included_canonical_tags=frozenset({"en:breakfast-cereals"}),
        allowed_tag_sources=frozenset({"accepted_user", "inferred_packaging"}),
        scientific_approval_ref="TEST-LEAF",
    )
    reg = CategoryRegistrySnapshot(
        registry_version="test-leaf",
        profile_registry=prof_reg,
        categories=(cereal_cat,),
    )

    # Leaf inherits exact packaging provenance -> resolves approved under synthetic test config
    pkg_leaf = reg.resolve_category({"en:rolled-oats": ("inferred_packaging",)})
    assert pkg_leaf.outcome == "resolved_approved"
    assert pkg_leaf.category is not None
    assert pkg_leaf.category.category_id == "syn_cereals"

    # Leaf carrying blocked rules/ml provenance NEVER promotes even via curated parent edge
    rules_leaf = reg.resolve_category({"en:rolled-oats": ("inferred_rules",)})
    assert rules_leaf.outcome == "unsupported_category"
    ml_leaf = reg.resolve_category({"en:rolled-oats": ("inferred_ml",)})
    assert ml_leaf.outcome == "unsupported_category"

    # Production default separates unprocessed single herbs/spices (excluded) from bouillons/seasonings (review)
    assert (
        DEFAULT_CATEGORY_REGISTRY_V2.find_policy_exclusions({"en:seasonings", "en:bouillons"}) == ()
    )
    assert DEFAULT_CATEGORY_REGISTRY_V2.find_policy_exclusions({"en:spices", "en:salt"}) == (
        "en:salt",
        "en:spices",
    )
    seasoning_res = DEFAULT_CATEGORY_REGISTRY_V2.resolve_category(
        {"en:seasonings": ("inferred_packaging",), "en:bouillons": ("recognized_manufacturer",)}
    )
    assert seasoning_res.outcome == "pending_scientific_review"
