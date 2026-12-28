"""Versioned Gate 0 domain taxonomy sets and provenance mappings for v2.0.0.

Strictly scopes domain separation (human_edible vs animal_pet_food vs non_food vs
uncertain_unclassified). Human-consumable policy exclusions (spices, herbs, infant
formula, baby foods, medical foods, alcoholic beverages, meal kits) are NEVER
placed in NON_FOOD_VETO_TAGS; they remain human_edible in Gate 0 and fail closed
at the Category Registry layer pending Phase 2B scientific/policy approval.
"""

from __future__ import annotations

import re
from typing import TYPE_CHECKING

from app.services.scoring.hashing import sha256_canonical
from app.services.scoring.types import (
    CLASSIFIER_RULE_VERSION_V2,
    TAG_SOURCE_CLASSIFICATION_RULE_VERSION_V2,
)

if TYPE_CHECKING:
    from collections.abc import Sequence

# Canonical case-folded taxonomy tags identifying animal / pet food products.
PET_FOOD_VETO_TAGS: frozenset[str] = frozenset(
    {
        "en:pet-food",
        "en:pet-foods",
        "en:dog-food",
        "en:dog-foods",
        "en:cat-food",
        "en:cat-foods",
        "en:bird-food",
        "en:fish-food",
        "en:small-animal-food",
        "en:animal-feed",
        "en:pet-treats",
        "en:dog-treats",
        "en:cat-treats",
        "en:pet-snacks",
        "fr:aliments-pour-chiens",
        "fr:aliments-pour-chats",
        "fr:aliments-pour-animaux",
        "de:hundefutter",
        "de:katzenfutter",
        "de:tierfutter",
        "es:comida-para-perros",
        "es:comida-para-gatos",
        "es:alimentos-para-mascotas",
        "it:cibo-per-cani",
        "it:cibo-per-gatti",
    }
)

# Canonical case-folded taxonomy tags identifying non-food products.
NON_FOOD_VETO_TAGS: frozenset[str] = frozenset(
    {
        "en:cosmetics",
        "en:soaps",
        "en:shampoos",
        "en:detergents",
        "en:household-products",
        "en:cleaning-products",
        "en:beauty-products",
        "en:personal-care",
        "en:skin-care",
        "en:hair-care",
        "en:tobacco",
        "en:e-liquids",
        "fr:cosmetiques",
        "fr:produits-menagers",
        "fr:savons",
        "de:kosmetik",
        "de:reinigungsmittel",
        "es:cosmeticos",
        "es:productos-de-limpieza",
    }
)

# Broad root tags that carry zero specific category identity and cannot establish
# human_edible domain eligibility or profile routing on their own.
IGNORED_BROAD_PARENTS_V2: frozenset[str] = frozenset(
    {
        "en:food",
        "en:foods",
        "en:beverages",
        "en:snacks",
        "en:groceries",
        "en:plant-based-foods",
        "en:fruits-and-vegetables-based-foods",
        "fr:aliments",
        "fr:aliments-et-boissons",
        "de:lebensmittel",
        "es:alimentos",
    }
)

# Bounded multi-word contradiction phrases (veto-only; never match single words
# such as 'dog' or 'cat' to avoid false positives on 'Hot Dog' or 'Cat's Tongue').
PET_FOOD_PHRASE_VETOES: tuple[str, ...] = (
    "complete pet food",
    "complementary pet food",
    "complementary feed for dogs",
    "complementary feed for cats",
    "pet food only",
    "for adult dogs",
    "for adult cats",
    "for puppies and dogs",
    "for kittens and cats",
    "dog food",
    "cat food",
)

NON_FOOD_PHRASE_VETOES: tuple[str, ...] = (
    "not for human consumption",
    "not for consumption",
    "for external use only",
    "laundry detergent",
    "dishwashing liquid",
    "toilet cleaner",
)

# OFF product_type values mapped explicitly to Gate 0 domain outcomes.
NON_FOOD_PRODUCT_TYPE_VALUES: frozenset[str] = frozenset({"beauty", "product"})
PET_FOOD_PRODUCT_TYPE_VALUES: frozenset[str] = frozenset({"petfood"})

OFF_SISTER_PET_FOOD_HOST_PREFIXES: tuple[str, ...] = (".openpetfoodfacts.org",)
OFF_SISTER_NON_FOOD_HOST_PREFIXES: tuple[str, ...] = (
    ".openbeautyfacts.org",
    ".openproductsfacts.org",
)

TAG_SOURCE_KEY_MAP_V2: dict[str, str] = {
    "user": "accepted_user",
    "packager": "accepted_packager",
    "category_properties": "accepted_property",
    "manufacturer": "recognized_manufacturer",
    "packaging": "inferred_packaging",
    "rules": "inferred_rules",
    "ml": "inferred_ml",
}

CLASSIFIER_TAXONOMY_PAYLOAD_V2: dict[str, object] = {
    "classifier_rule_version": CLASSIFIER_RULE_VERSION_V2,
    "ignored_broad_parents": sorted(IGNORED_BROAD_PARENTS_V2),
    "non_food_phrase_vetoes": list(NON_FOOD_PHRASE_VETOES),
    "non_food_product_type_values": sorted(NON_FOOD_PRODUCT_TYPE_VALUES),
    "non_food_veto_tags": sorted(NON_FOOD_VETO_TAGS),
    "pet_food_phrase_vetoes": list(PET_FOOD_PHRASE_VETOES),
    "pet_food_product_type_values": sorted(PET_FOOD_PRODUCT_TYPE_VALUES),
    "pet_food_veto_tags": sorted(PET_FOOD_VETO_TAGS),
    "tag_source_classification_rule_version": TAG_SOURCE_CLASSIFICATION_RULE_VERSION_V2,
    "tag_source_key_map": dict(sorted(TAG_SOURCE_KEY_MAP_V2.items())),
}

CLASSIFIER_RULE_HASH_V2: str = sha256_canonical(CLASSIFIER_TAXONOMY_PAYLOAD_V2)

# Curated, versioned leaf-to-canonical-parent category mappings used in Gate 3.
# Leaves strictly inherit the exact provenance source of the attributed leaf tag
# and never promote broad roots, excluded child tags, or blocked rules/ML tags.
LEAF_TO_CANONICAL_PARENT_TAGS_V2: dict[str, tuple[str, ...]] = {
    "en:baguettes": ("en:breads",),
    "en:buns": ("en:breads",),
    "en:cereal-flakes": ("en:breakfast-cereals",),
    "en:colas": ("en:sodas",),
    "en:corn-flakes": ("en:breakfast-cereals",),
    "en:crispbreads": ("en:breads",),
    "en:diet-sodas": ("en:sodas",),
    "en:dry-pastas": ("en:pastas",),
    "en:durum-wheat-pasta": ("en:pastas",),
    "en:egg-pastas": ("en:pastas",),
    "en:extruded-cereals": ("en:breakfast-cereals",),
    "en:fusilli": ("en:pastas",),
    "en:gnocchi": ("en:pastas",),
    "en:granola": ("en:breakfast-cereals",),
    "en:lemon-lime-sodas": ("en:sodas",),
    "en:macaroni": ("en:pastas",),
    "en:mueslis": ("en:breakfast-cereals",),
    "en:noodles": ("en:pastas",),
    "en:oat-flakes": ("en:breakfast-cereals",),
    "en:orange-sodas": ("en:sodas",),
    "en:penne": ("en:pastas",),
    "en:porridge": ("en:breakfast-cereals",),
    "en:puffed-cereals": ("en:breakfast-cereals",),
    "en:rolled-flakes": ("en:breakfast-cereals",),
    "en:rolled-oats": ("en:breakfast-cereals",),
    "en:rolls": ("en:breads",),
    "en:rusks": ("en:breads",),
    "en:rye-breads": ("en:breads",),
    "en:sandwich-breads": ("en:breads",),
    "en:spaghettis": ("en:pastas",),
    "en:sparkling-natural-mineral-waters": ("en:mineral-waters", "en:waters"),
    "en:spring-natural-waters": ("en:waters",),
    "en:still-natural-mineral-waters": ("en:mineral-waters", "en:waters"),
    "en:tonic-waters": ("en:sodas",),
    "en:wheat-flakes": ("en:breakfast-cereals",),
    "en:white-breads": ("en:breads",),
    "en:whole-wheat-breads": ("en:breads",),
    "en:whole-wheat-pasta": ("en:pastas",),
}

# Canonical category & OFF additive identifiers indicating non-nutritive sweeteners
# (INS / EU E950-E969, including sub-lettered variants such as E960a).
NNS_CATEGORY_TAGS_V2: frozenset[str] = frozenset(
    {
        "en:artificially-sweetened-beverages",
        "en:artificially-sweetened-sodas",
        "en:diet-sodas",
        "en:light-sodas",
    }
)
_NNS_ADDITIVE_TAG_RE = re.compile(r"^(?:[a-z]{2}:)?e9[56][0-9](?:[a-z]{1,4})?$")


def contains_nns_evidence(
    normalized_categories_tags: Sequence[str],
    normalized_additives_tags: Sequence[str],
) -> bool:
    """Return True when categories or OFF additives_tags identify non-nutritive sweeteners."""
    if any(tag in NNS_CATEGORY_TAGS_V2 for tag in normalized_categories_tags):
        return True
    return any(_NNS_ADDITIVE_TAG_RE.fullmatch(tag) for tag in normalized_additives_tags)
