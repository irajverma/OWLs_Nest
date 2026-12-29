"""Versioned Gate 0 & Wave-1 category taxonomy expansions for OWL's Nest v3.0.0.

Preserves all v2.0.0 domain separation vetoes (pet-food, non-food, host, phrase)
while adding Wave-1 packaged food categories (noodles/pasta, snacks/chips,
biscuits/cookies, chocolates/confectionery, sweet spreads, cereals, yogurts,
non-dairy beverages, 100% fruit juices, plain drinking water).

Products lacking corroborated category tags (`categories_tags=None` or broad
`en:food`/`en:beverages`-only roots) stay `uncertain_unclassified` and unrated.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from app.services.scoring.categories_v3_hierarchy import (
    CATEGORIES_GOVERNED_ANCESTORS_V3,
    CATEGORIES_HIERARCHY_HASH_V3,
)
from app.services.scoring.classifier import (
    _NON_FOOD_PHRASE_PATTERNS,
    _PET_PHRASE_PATTERNS,
    _match_host_domain,
    _normalize_text_for_phrase_match,
    normalize_classification_tag,
)
from app.services.scoring.hashing import sha256_canonical
from app.services.scoring.taxonomy_v2 import (
    IGNORED_BROAD_PARENTS_V2,
    LEAF_TO_CANONICAL_PARENT_TAGS_V2,
    NON_FOOD_PHRASE_VETOES,
    NON_FOOD_PRODUCT_TYPE_VALUES,
    NON_FOOD_VETO_TAGS,
    PET_FOOD_PHRASE_VETOES,
    PET_FOOD_PRODUCT_TYPE_VALUES,
    PET_FOOD_VETO_TAGS,
    TAG_SOURCE_KEY_MAP_V2,
)
from app.services.scoring.types import (
    CLASSIFIER_RULE_VERSION_V3,
    TAG_SOURCE_CLASSIFICATION_RULE_VERSION_V2,
    ClassificationSignal,
    ProductClassificationSnapshot,
    ProductDomain,
)

if TYPE_CHECKING:
    from collections.abc import Iterable, Mapping

# Generic top-level roots remain ignored (`uncertain_unclassified`) unless accompanied
# by a more specific category tag in the compiled OFF hierarchy.
IGNORED_BROAD_PARENTS_V3: frozenset[str] = IGNORED_BROAD_PARENTS_V2 | frozenset(
    {"en:plant-based-foods-and-beverages", "en:beverages-and-beverages-preparations"}
)

TAG_SOURCE_KEY_MAP_V3: dict[str, str] = {
    **TAG_SOURCE_KEY_MAP_V2,
}

PET_FOOD_VETO_TAGS_V3: frozenset[str] = PET_FOOD_VETO_TAGS | frozenset({"en:open-pet-food-facts"})
NON_FOOD_VETO_TAGS_V3: frozenset[str] = NON_FOOD_VETO_TAGS | frozenset(
    {
        "en:non-food-products",
        "en:incorrect-product-type",
        "en:open-beauty-facts",
        "en:open-products-facts",
        "en:cigarettes",
        "en:tobacco-products",
        "en:soaps",
        "en:washing-up-liquids",
        "en:dishwashing-liquids",
    }
)

CLASSIFIER_TAXONOMY_PAYLOAD_V3: dict[str, object] = {
    "categories_hierarchy_hash": CATEGORIES_HIERARCHY_HASH_V3,
    "classifier_rule_version": CLASSIFIER_RULE_VERSION_V3,
    "ignored_broad_parents": sorted(IGNORED_BROAD_PARENTS_V3),
    "non_food_phrase_vetoes": list(NON_FOOD_PHRASE_VETOES),
    "non_food_product_type_values": sorted(NON_FOOD_PRODUCT_TYPE_VALUES),
    "non_food_veto_tags": sorted(NON_FOOD_VETO_TAGS_V3),
    "pet_food_phrase_vetoes": list(PET_FOOD_PHRASE_VETOES),
    "pet_food_product_type_values": sorted(PET_FOOD_PRODUCT_TYPE_VALUES),
    "pet_food_veto_tags": sorted(PET_FOOD_VETO_TAGS_V3),
    "tag_source_classification_rule_version": TAG_SOURCE_CLASSIFICATION_RULE_VERSION_V2,
    "tag_source_key_map": dict(sorted(TAG_SOURCE_KEY_MAP_V3.items())),
}

CLASSIFIER_RULE_HASH_V3: str = sha256_canonical(CLASSIFIER_TAXONOMY_PAYLOAD_V3)

# Curated synonym aliases complementing the compiled 12,843-node OFF taxonomy graph.
LEAF_TO_CANONICAL_PARENT_TAGS_V3: dict[str, tuple[str, ...]] = {
    **LEAF_TO_CANONICAL_PARENT_TAGS_V2,
    "en:noodles": ("en:noodles",),
    "en:instant-noodles": ("en:noodles", "en:pastas"),
    "en:ramen-noodles": ("en:noodles", "en:pastas"),
    "en:rice-noodles": ("en:noodles", "en:pastas"),
    "en:egg-noodles": ("en:noodles", "en:pastas"),
    "en:chips-and-crisps": ("en:crisps", "en:salty-snacks"),
    "en:potato-chips": ("en:potato-crisps", "en:crisps", "en:chips-and-fries", "en:salty-snacks"),
    "en:corn-chips": ("en:crisps", "en:salty-snacks"),
    "en:tortilla-chips": ("en:crisps", "en:salty-snacks"),
    "en:extruded-snacks": ("en:salty-snacks",),
    "en:popcorn": ("en:popcorn",),
    "en:puffed-snacks": ("en:salty-snacks",),
    "en:namkeen": ("en:salty-snacks",),
    "en:salty-snacks": ("en:salty-snacks",),
    "en:cookies": ("en:biscuits",),
    "en:sweet-biscuits": ("en:biscuits",),
    "en:digestive-biscuits": ("en:biscuits",),
    "en:butter-cookies": ("en:biscuits",),
    "en:wafers": ("en:biscuits",),
    "en:shortbread": ("en:biscuits",),
    "en:brioches": ("en:viennoiseries", "en:sweet-pastries-and-pies"),
    "fr:brioches-tranchees": ("en:viennoiseries", "en:sweet-pastries-and-pies"),
    "en:gaches": ("en:viennoiseries", "en:sweet-pastries-and-pies"),
    "en:sweet-buns": ("en:viennoiseries", "en:sweet-pastries-and-pies"),
    "en:milk-bread-rolls": ("en:viennoiseries", "en:sweet-pastries-and-pies"),
    "fr:barres-de-céréales": ("en:cereal-bars", "en:bars"),
    "en:greek-yogurts": ("en:yogurts",),
    "en:oat-drinks": ("en:plant-based-milk-alternatives", "en:milk-substitutes"),
    "en:soy-milk": ("en:plant-based-milk-alternatives", "en:milk-substitutes"),
    "en:almond-milk": ("en:plant-based-milk-alternatives", "en:milk-substitutes"),
    "en:100-percent-fruit-juices": ("en:fruit-juices",),
    "en:mango-juices": ("en:fruit-juices",),
    "en:mixed-fruit-juices": ("en:fruit-juices",),
    "en:cola-drinks": ("en:sodas",),
    "en:soft-drinks": ("en:sodas",),
    "en:diet-sodas": ("en:artificially-sweetened-beverages", "en:diet-beverages", "en:sodas"),
    "en:packaged-breads": ("en:breads",),
    "en:toasted-bread-rolls": ("en:breads",),
    "en:bouillons": ("en:broths", "en:bouillon-cubes"),
    "en:salt": ("en:salts",),
    "en:pet-food": ("en:open-pet-food-facts",),
    "en:plant-based-milks": ("en:plant-based-milk-alternatives", "en:milk-substitutes"),
    "en:ice-creams": ("en:ice-creams-and-sorbets",),
    "en:pasta-sauces": ("en:sauces",),
    "en:pasta-dishes": ("en:meals",),
    "en:fruit-spreads": ("en:sweet-spreads",),
    "en:confectionary-based-spreads": ("en:sweet-spreads",),
    "en:cocoa-and-hazelnuts-spreads": ("en:chocolate-spreads", "en:sweet-spreads"),
    "en:white-chocolates": ("en:chocolates",),
    "en:chocolate-bars": ("en:chocolates",),
    "en:chocolate-candies": ("en:chocolates", "en:confectioneries"),
    "en:gummies": ("en:candies", "en:confectioneries"),
    "en:toffee": ("en:candies", "en:confectioneries"),
    "en:caramels": ("en:candies", "en:confectioneries"),
    # Sweet spreads
    "en:hazelnut-spreads": ("en:chocolate-spreads", "en:sweet-spreads"),
    "en:marmalades": ("en:jams", "en:sweet-spreads"),
    # Yogurts (where general solid profile fits as-sold per 100g)
    "en:plain-yogurts": ("en:yogurts",),
    "en:flavored-yogurts": ("en:yogurts",),
    "en:fruit-yogurts": ("en:yogurts",),
    "en:low-fat-yogurts": ("en:yogurts",),
    # Non-dairy soft drinks
    "en:carbonated-fruit-soft-drink": ("en:sodas",),
    # 100% fruit & vegetable juices (always scored on free/total sugars)
    "en:orange-juices": ("en:fruit-juices",),
    "en:apple-juices": ("en:fruit-juices",),
    # Eggs & animal protein mains
    "en:eggs": ("en:eggs",),
    "en:chicken-eggs": ("en:eggs",),
    "en:medium-eggs": ("en:eggs",),
    "en:free-range-chicken-eggs": ("en:eggs",),
    "en:hen-eggs": ("en:eggs",),
    "en:organic-eggs": ("en:eggs",),
    # Cereal starches, semolinas & multi-language cheeses/butters/seeds/snacks
    "en:cereal-starches": ("en:flours", "en:cereals-and-their-products"),
    "en:corn-starch": ("en:flours", "en:cereals-and-their-products"),
    "en:potato-starch": ("en:flours", "en:cereals-and-their-products"),
    "en:tapioca-starches": ("en:flours", "en:cereals-and-their-products"),
    "en:durum-wheat-semolinas": ("en:pastas", "en:cereals-and-their-products"),
    "en:semolinas": ("en:pastas", "en:cereals-and-their-products"),
    "en:couscous": ("en:pastas", "en:cereals-and-their-products"),
    "it:fiocchi-di-latte": ("en:cheeses", "en:cottage-cheeses"),
    "it:fiocchi di latte": ("en:cheeses", "en:cottage-cheeses"),
    "it:cioccolatini": ("en:chocolates", "en:confectioneries"),
    "fr:huile-de-piment": ("en:vegetable-oils", "en:fats"),
    "fr:huile de piment": ("en:vegetable-oils", "en:fats"),
    "en:plantaardige yoghurt": ("en:non-dairy-yogurts",),
    "en:plantaardige yoghurt naturel": ("en:non-dairy-yogurts",),
    "en:plantaardige zuivel alternatieven": ("en:non-dairy-yogurts",),
    "en:yule-log": ("en:cakes", "en:sweet-pastries-and-pies"),
    "en:christmas-foods-and-drinks": ("en:sweet-pastries-and-pies",),
    "en:olives": ("en:vegetables",),
    "en:pickles": ("en:vegetables",),
    "en:cottage-cheeses": ("en:cheeses",),
    "en:cream-cheeses": ("en:cheeses",),
    "en:paneer": ("en:cheeses",),
    "fr:beurre-d-amande-cremeux": ("en:nut-butters", "en:nuts-and-their-products"),
    "fr:beurre d amande cremeux": ("en:nut-butters", "en:nuts-and-their-products"),
    "en:almond-butters": ("en:nut-butters", "en:nuts-and-their-products"),
    "en:cashew-butters": ("en:nut-butters", "en:nuts-and-their-products"),
    "en:peanut-butters": ("en:nut-butters", "en:nuts-and-their-products"),
    "en:tahini": ("en:nut-butters", "en:seeds"),
    "ro:seminte-dovleac": ("en:seeds",),
    "ro:seminte dovleac": ("en:seeds",),
    "en:pumpkin-seeds": ("en:seeds",),
    "en:sunflower-seeds": ("en:seeds",),
    "en:chia-seeds": ("en:seeds",),
    "en:flax-seeds": ("en:seeds",),
    "en:sesame-seeds": ("en:seeds",),
    "en:snacks-sales": ("en:salty-snacks",),
    "en:snacks salés": ("en:salty-snacks",),
    "en:ready-to-eat savouries": ("en:salty-snacks",),
    "en:aperitif": ("en:salty-snacks",),
    "en:apéritif": ("en:salty-snacks",),
    "fr:biscuits-aperitifs": ("en:salty-snacks",),
    # Positively confirmed plain/unsweetened vs flavored dairy tags
    "en:plain-milks": ("en:milks",),
    "en:whole-milks": ("en:milks",),
    "en:semi-skimmed-milks": ("en:milks",),
    "en:skimmed-milks": ("en:milks",),
    "en:uht-milks": ("en:milks",),
    "en:pasteurized-milks": ("en:milks",),
    "en:buttermilks": ("en:milks",),
    "en:plain-greek-yogurts": ("en:plain-yogurts", "en:yogurts"),
    "en:unsweetened-yogurts": ("en:plain-yogurts", "en:yogurts"),
    "en:fat-free-plain-yogurts": ("en:plain-yogurts", "en:yogurts"),
    "en:greek-style-yogurts-plain": ("en:plain-yogurts", "en:yogurts"),
    "en:plain-cow-milk-yogurts": ("en:plain-yogurts", "en:yogurts"),
    "en:plain-goat-yogurts": ("en:plain-yogurts", "en:yogurts"),
    "en:plain-low-fat-yogurts": ("en:plain-yogurts", "en:yogurts"),
    "en:plain-low-fat-yogurts-with-uht-milk": ("en:plain-yogurts", "en:yogurts"),
    "en:plain-sheep-milk-yogurts": ("en:plain-yogurts", "en:yogurts"),
    "en:plain-stirred-yogurts": ("en:plain-yogurts", "en:yogurts"),
    "en:plain-yogurts-with-uht-milk": ("en:plain-yogurts", "en:yogurts"),
    "en:thermised-milk-plain-yogurts": ("en:plain-yogurts", "en:yogurts"),
    "en:flavoured-yogurts": ("en:flavored-yogurts", "en:yogurts"),
    "en:flavoured-milks": ("en:flavored-milks", "en:dairy-drinks", "en:milks"),
    "en:flavored-milks": ("en:dairy-drinks", "en:milks"),
    "en:chocolate-milks": ("en:dairy-drinks", "en:milks"),
    "en:sweetened-milks": ("en:dairy-drinks", "en:milks"),
    "en:drinking-yogurts": ("en:dairy-drinks", "en:yogurts"),
    # Fats & oils
    "en:olive-oils": ("en:vegetable-oils", "en:fats"),
    "en:extra-virgin-olive-oils": ("en:olive-oils", "en:vegetable-oils", "en:fats"),
    "en:sunflower-oils": ("en:vegetable-oils", "en:fats"),
    "en:rapeseed-oils": ("en:vegetable-oils", "en:fats"),
    "en:canola-oils": ("en:vegetable-oils", "en:fats"),
    "en:coconut-oils": ("en:vegetable-oils", "en:fats"),
    "en:palm-oils": ("en:vegetable-oils", "en:fats"),
    "en:ghee": ("en:butters", "en:fats"),
    "en:salted-butters": ("en:butters", "en:fats"),
    "en:unsalted-butters": ("en:butters", "en:fats"),
    # Culinary sweeteners
    "en:flower-honeys": ("en:honeys", "en:sweeteners"),
    "en:brown-sugars": ("en:sugars", "en:sweeteners"),
    "en:white-sugars": ("en:sugars", "en:sweeteners"),
    "en:cane-sugars": ("en:sugars", "en:sweeteners"),
    "en:maple-syrups": ("en:syrups", "en:sweeteners"),
    "en:agave-syrups": ("en:syrups", "en:sweeteners"),
    "en:molasses": ("en:syrups", "en:sweeteners"),
    "en:jaggery": ("en:sugars", "en:sweeteners"),
    # Dehydrated mixes / dry bouillons
    "en:bouillon-cubes": ("en:bouillons", "en:dried-products-to-be-rehydrated"),
    "en:broths": ("en:bouillons",),
    "en:dehydrated-soups": ("en:dried-products-to-be-rehydrated", "en:soups"),
    "en:drink-powders": ("en:dried-products-to-be-rehydrated",),
    "en:instant-beverages": ("en:dried-products-to-be-rehydrated",),
    "en:dry-mixes": ("en:dried-products-to-be-rehydrated",),
    "en:cake-mixes": ("en:dried-products-to-be-rehydrated",),
    "en:pancake-mixes": ("en:dried-products-to-be-rehydrated",),
}


def classify_product_v3(
    *,
    raw_product_type: Mapping[str, Any],
    categories_tags_state: str,
    raw_category_tags: Iterable[str],
    tags_sources_tags: Iterable[str] = (),
    product_name: Any = None,
    generic_name: Any = None,
    ingredients_text: Any = None,
    source_host: str | None = None,
) -> ProductClassificationSnapshot:
    """Gate 0 classification for v3.0.0 preserving strict pet/non-food/unclassified vetoes."""
    signals: list[ClassificationSignal] = []

    host_domain, normalized_host = _match_host_domain(source_host)
    if host_domain is not None and normalized_host is not None:
        signals.append(
            ClassificationSignal(
                source_layer="host",
                field="source_host",
                raw_value=normalized_host,
                mapped_domain=host_domain,
                weight="hard_veto",
            )
        )

    raw_pt_is_food = raw_product_type == {"present": True, "type": "str", "value": "food"}
    raw_pt_val = raw_product_type.get("value")
    raw_pt_type = raw_product_type.get("type")

    pt_domain: ProductDomain
    if raw_pt_is_food:
        pt_domain = "human_edible"
        signals.append(
            ClassificationSignal(
                source_layer="envelope",
                field="product_type",
                raw_value="food",
                mapped_domain="human_edible",
                weight="provisional_candidate",
            )
        )
    elif raw_pt_type == "str" and type(raw_pt_val) is str:
        norm_pt = normalize_classification_tag(raw_pt_val)
        if norm_pt in PET_FOOD_PRODUCT_TYPE_VALUES:
            pt_domain = "animal_pet_food"
        elif norm_pt in NON_FOOD_PRODUCT_TYPE_VALUES:
            pt_domain = "non_food"
        else:
            pt_domain = "uncertain_unclassified"
        signals.append(
            ClassificationSignal(
                source_layer="envelope",
                field="product_type",
                raw_value=norm_pt,
                mapped_domain=pt_domain,
                weight="hard_veto" if pt_domain != "uncertain_unclassified" else "insufficient",
            )
        )
    else:
        pt_domain = "uncertain_unclassified"
        signals.append(
            ClassificationSignal(
                source_layer="envelope",
                field="product_type",
                raw_value=str(raw_pt_type or "absent"),
                mapped_domain="uncertain_unclassified",
                weight="insufficient",
            )
        )

    norm_primary_cats = [
        normalize_classification_tag(raw)
        for raw in raw_category_tags
        if type(raw) is str and raw.strip()
    ]
    norm_ts_cats = [
        normalize_classification_tag(raw)
        for raw in tags_sources_tags
        if type(raw) is str and raw.strip()
    ]
    all_tags = sorted(set(norm_primary_cats) | set(norm_ts_cats))

    veto_tags: list[str] = []
    broad_only_tags: list[str] = []
    specific_food_tags: list[str] = []
    has_pet_tag = False
    has_non_food_tag = False

    for tag in all_tags:
        ancestors = CATEGORIES_GOVERNED_ANCESTORS_V3.get(tag, ())
        expanded_set = {tag, *ancestors, *LEAF_TO_CANONICAL_PARENT_TAGS_V3.get(tag, ())}
        if expanded_set & PET_FOOD_VETO_TAGS_V3:
            has_pet_tag = True
            veto_tags.append(tag)
            signals.append(
                ClassificationSignal(
                    source_layer="taxonomy",
                    field="category_tag",
                    raw_value=tag,
                    mapped_domain="animal_pet_food",
                    weight="hard_veto",
                )
            )
        elif expanded_set & NON_FOOD_VETO_TAGS_V3:
            has_non_food_tag = True
            veto_tags.append(tag)
            signals.append(
                ClassificationSignal(
                    source_layer="taxonomy",
                    field="category_tag",
                    raw_value=tag,
                    mapped_domain="non_food",
                    weight="hard_veto",
                )
            )
        elif tag in IGNORED_BROAD_PARENTS_V3:
            broad_only_tags.append(tag)
        else:
            specific_food_tags.append(tag)

    has_pet_phrase = False
    has_non_food_phrase = False
    for field_name, raw_text in (
        ("product_name", product_name),
        ("generic_name", generic_name),
        ("ingredients_text", ingredients_text),
    ):
        text_norm = _normalize_text_for_phrase_match(raw_text)
        if not text_norm:
            continue
        for phrase, pattern in _PET_PHRASE_PATTERNS:
            if pattern.search(text_norm):
                has_pet_phrase = True
                signals.append(
                    ClassificationSignal(
                        source_layer="text_veto",
                        field=field_name,
                        raw_value=phrase,
                        mapped_domain="animal_pet_food",
                        weight="contradiction_veto",
                    )
                )
        for phrase, pattern in _NON_FOOD_PHRASE_PATTERNS:
            if pattern.search(text_norm):
                has_non_food_phrase = True
                signals.append(
                    ClassificationSignal(
                        source_layer="text_veto",
                        field=field_name,
                        raw_value=phrase,
                        mapped_domain="non_food",
                        weight="contradiction_veto",
                    )
                )

    pet_signal = (
        host_domain == "animal_pet_food"
        or pt_domain == "animal_pet_food"
        or (has_pet_tag or has_pet_phrase)
    )
    non_food_signal = (
        host_domain == "non_food"
        or pt_domain == "non_food"
        or (has_non_food_tag or has_non_food_phrase)
    )
    sorted_signals = tuple(
        sorted(
            signals,
            key=lambda s: (s.source_layer, s.field, s.mapped_domain, s.raw_value),
        )
    )

    def _snapshot(
        domain: ProductDomain, *, reason_code: str, conflict_detected: bool
    ) -> ProductClassificationSnapshot:
        return ProductClassificationSnapshot(
            domain=domain,
            eligibility="eligible_for_profile_routing" if domain == "human_edible" else "withheld",
            reason_code=reason_code,
            conflict_detected=conflict_detected,
            specific_food_tags=tuple(sorted(specific_food_tags)),
            broad_only_tags=tuple(sorted(broad_only_tags)),
            veto_tags=tuple(sorted(veto_tags)),
            evidence_signals=sorted_signals,
            classifier_version=CLASSIFIER_RULE_VERSION_V3,
            classifier_rule_hash=CLASSIFIER_RULE_HASH_V3,
        )

    if pet_signal and non_food_signal:
        return _snapshot(
            "uncertain_unclassified",
            reason_code="conflicting_pet_and_non_food_signals",
            conflict_detected=True,
        )
    if pet_signal:
        return _snapshot(
            "animal_pet_food",
            reason_code=(
                "pet_food_envelope_or_host"
                if (host_domain == "animal_pet_food" or pt_domain == "animal_pet_food")
                else "pet_food_contradiction_on_food_envelope"
            ),
            conflict_detected=raw_pt_is_food,
        )
    if non_food_signal:
        return _snapshot(
            "non_food",
            reason_code=(
                "non_food_envelope_or_host"
                if (host_domain == "non_food" or pt_domain == "non_food")
                else "non_food_contradiction_on_food_envelope"
            ),
            conflict_detected=raw_pt_is_food,
        )
    if not raw_pt_is_food:
        return _snapshot(
            "uncertain_unclassified",
            reason_code="invalid_or_missing_product_type",
            conflict_detected=False,
        )
    if categories_tags_state != "valid":
        return _snapshot(
            "uncertain_unclassified",
            reason_code="missing_or_malformed_categories_tags",
            conflict_detected=False,
        )
    primary_specific = [t for t in norm_primary_cats if t not in IGNORED_BROAD_PARENTS_V3]
    if not primary_specific:
        return _snapshot(
            "uncertain_unclassified",
            reason_code="broad_root_only_categories_tags",
            conflict_detected=False,
        )
    return _snapshot(
        "human_edible",
        reason_code="corroborated_human_edible_taxonomy",
        conflict_detected=False,
    )
