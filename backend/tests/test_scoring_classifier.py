"""Unit and adversarial domain-classification tests for Gate 0 ProductClassifier (v2.0.0)."""

from __future__ import annotations

from enum import StrEnum

import pytest

from app.services.scoring.classifier import classify_product, normalize_classification_tag
from app.services.scoring.taxonomy_v2 import CLASSIFIER_RULE_HASH_V2


class _SpoofedFoodStr(StrEnum):
    FOOD = "food"


class _CustomFoodSubclass(str):
    pass


def test_classifier_hash_and_tag_normalization() -> None:
    assert len(CLASSIFIER_RULE_HASH_V2) == 64
    assert normalize_classification_tag("  \uff45\uff4e:Food  ") == "en:food"
    assert normalize_classification_tag("FR:Aliments-Pour-Chiens") == "fr:aliments-pour-chiens"


@pytest.mark.parametrize(
    ("cats_state", "cats", "expected_reason"),
    [
        ("missing", [], "missing_or_malformed_categories_tags"),
        ("malformed", [], "missing_or_malformed_categories_tags"),
        ("valid", ["en:Food"], "broad_root_only_categories_tags"),
        ("valid", ["en:foods", "en:snacks", "FR:Aliments"], "broad_root_only_categories_tags"),
    ],
)
def test_broad_root_or_missing_categories_resolve_uncertain_never_human_edible(
    cats_state: str,
    cats: list[str],
    expected_reason: str,
) -> None:
    snap = classify_product(
        raw_product_type={"present": True, "type": "str", "value": "food"},
        categories_tags_state=cats_state,
        raw_category_tags=cats,
        product_name="Maggi Masala Magic",
    )
    assert snap.domain == "uncertain_unclassified"
    assert snap.eligibility == "withheld"
    assert snap.reason_code == expected_reason
    assert snap.conflict_detected is False


@pytest.mark.parametrize(
    ("veto_tag", "expected_domain"),
    [
        ("en:dog-food", "animal_pet_food"),
        ("en:Dog-Food", "animal_pet_food"),
        ("fr:aliments-pour-chiens", "animal_pet_food"),
        ("de:hundefutter", "animal_pet_food"),
        ("es:comida-para-perros", "animal_pet_food"),
        ("en:pet-treats", "animal_pet_food"),
        ("en:soaps", "non_food"),
        ("en:Cosmetics", "non_food"),
        ("fr:cosmetiques", "non_food"),
        ("de:reinigungsmittel", "non_food"),
        ("en:e-liquids", "non_food"),
    ],
)
def test_masquerading_food_with_multilingual_pet_or_non_food_tags_fails_closed(
    veto_tag: str,
    expected_domain: str,
) -> None:
    snap = classify_product(
        raw_product_type={"present": True, "type": "str", "value": "food"},
        categories_tags_state="valid",
        raw_category_tags=["en:snacks"],
        tags_sources_tags=[veto_tag],
    )
    assert snap.domain == expected_domain
    assert snap.eligibility == "withheld"
    assert snap.conflict_detected is True
    assert veto_tag.casefold() in snap.veto_tags


def test_guarded_phrase_vetoes_and_dual_veto_conflict() -> None:
    pet_phrase = classify_product(
        raw_product_type={"present": True, "type": "str", "value": "food"},
        categories_tags_state="valid",
        raw_category_tags=["en:biscuits-and-cakes"],
        product_name="Crunchy Complete Pet Food for Adult Dogs",
    )
    assert pet_phrase.domain == "animal_pet_food"
    assert pet_phrase.conflict_detected is True

    non_food_phrase = classify_product(
        raw_product_type={"present": True, "type": "str", "value": "food"},
        categories_tags_state="valid",
        raw_category_tags=["en:oils"],
        generic_name="Aromatic oil — not for human consumption",
    )
    assert non_food_phrase.domain == "non_food"
    assert non_food_phrase.conflict_detected is True

    dual_conflict = classify_product(
        raw_product_type={"present": True, "type": "str", "value": "food"},
        categories_tags_state="valid",
        raw_category_tags=["en:dog-food", "en:soaps"],
    )
    assert dual_conflict.domain == "uncertain_unclassified"
    assert dual_conflict.conflict_detected is True
    assert dual_conflict.reason_code == "conflicting_pet_and_non_food_signals"


@pytest.mark.parametrize(
    ("product_name", "tag"),
    [
        ("Classic Hot Dog Buns", "en:breads"),
        ("All Beef Hot Dog Sausages", "en:meats"),
        ("Organic Coconut Milk", "en:plant-based-milks"),
        ("Traditional Cat's Tongue Biscuits", "en:biscuits-and-cakes"),
    ],
)
def test_culinary_homonyms_with_clean_food_tags_avoid_false_positives(
    product_name: str,
    tag: str,
) -> None:
    snap = classify_product(
        raw_product_type={"present": True, "type": "str", "value": "food"},
        categories_tags_state="valid",
        raw_category_tags=[tag],
        product_name=product_name,
    )
    assert snap.domain == "human_edible"
    assert snap.eligibility == "eligible_for_profile_routing"
    assert snap.conflict_detected is False


@pytest.mark.parametrize(
    "excluded_food_tag",
    [
        "en:spices",
        "en:herbs",
        "en:seasonings",
        "en:baby-foods",
        "en:infant-formulas",
        "en:medical-foods",
        "en:alcoholic-beverages",
        "en:meal-kits",
    ],
)
def test_policy_excluded_human_consumables_stay_human_edible_not_non_food(
    excluded_food_tag: str,
) -> None:
    snap = classify_product(
        raw_product_type={"present": True, "type": "str", "value": "food"},
        categories_tags_state="valid",
        raw_category_tags=[excluded_food_tag],
    )
    assert snap.domain == "human_edible"
    assert snap.eligibility == "eligible_for_profile_routing"
    assert snap.conflict_detected is False


def test_host_explicit_envelopes_and_type_spoofing_fail_closed() -> None:
    pet_host = classify_product(
        raw_product_type={"present": True, "type": "str", "value": "petfood"},
        categories_tags_state="missing",
        raw_category_tags=[],
        source_host="world.openpetfoodfacts.org",
    )
    assert pet_host.domain == "animal_pet_food"

    beauty_host = classify_product(
        raw_product_type={"present": True, "type": "str", "value": "beauty"},
        categories_tags_state="missing",
        raw_category_tags=[],
        source_host="world.openbeautyfacts.org",
    )
    assert beauty_host.domain == "non_food"

    spoofed_enum = classify_product(
        raw_product_type={
            "present": True,
            "type": f"{_SpoofedFoodStr.__module__}.{_SpoofedFoodStr.__qualname__}",
            "value": str(_SpoofedFoodStr.FOOD),
        },
        categories_tags_state="valid",
        raw_category_tags=["en:breads"],
    )
    assert spoofed_enum.domain == "uncertain_unclassified"

    spoofed_subclass = classify_product(
        raw_product_type={
            "present": True,
            "type": f"{_CustomFoodSubclass.__module__}.{_CustomFoodSubclass.__qualname__}",
            "value": {"__str_subclass__": "x", "value": "food"},
        },
        categories_tags_state="valid",
        raw_category_tags=["en:breads"],
    )
    assert spoofed_subclass.domain == "uncertain_unclassified"
