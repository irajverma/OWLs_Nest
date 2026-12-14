"""Pinned v1.0.0 category taxonomy, tag-source classification rules, and hashes."""

from __future__ import annotations

from app.services.scoring.hashing import sha256_canonical
from app.services.scoring.types import (
    TAG_SOURCE_RULE_VERSION_V1,
    TAXONOMY_VERSION_V1,
    TagSourceClass,
)

SOLID_ALLOWLIST_TAGS: frozenset[str] = frozenset(
    {
        "en:breads",
        "en:breakfast-cereals",
        "en:pastas",
        "en:rices",
        "en:flours",
        "en:crackers",
        "en:savory-snacks",
        "en:prepared-meals",
        "en:soups",
        "en:canned-vegetables",
        "en:legumes",
        "en:meats",
        "en:seafood",
        "en:meat-alternatives",
        "en:sauces",
        "en:condiments",
    }
)

BEVERAGE_ALLOWLIST_TAGS: frozenset[str] = frozenset(
    {
        "en:waters",
        "en:mineral-waters",
        "en:sparkling-waters",
        "en:sodas",
        "en:cola-drinks",
        "en:energy-drinks",
        "en:sports-drinks",
        "en:iced-teas",
    }
)

EXCLUSION_TAGS: frozenset[str] = frozenset(
    {
        "en:fruit-juices",
        "en:vegetable-juices",
        "en:fruit-nectars",
        "en:smoothies",
        "en:dried-fruits",
        "en:compotes",
        "en:jams",
        "en:honeys",
        "en:syrups",
        "en:dairies",
        "en:cheeses",
        "en:yogurts",
        "en:dairy-desserts",
        "en:ice-creams",
        "en:milks",
        "en:dairy-drinks",
        "en:plant-based-milks",
        "en:nuts",
        "en:seeds",
        "en:nut-butters",
        "en:fats",
        "en:vegetable-oils",
        "en:butters",
        "en:margarines",
        "en:confectioneries",
        "en:chocolates",
        "en:candies",
        "en:biscuits-and-cakes",
        "en:pastries",
        "en:baby-foods",
        "en:alcoholic-beverages",
        "en:spices",
        "en:herbs",
    }
)

IGNORED_BROAD_PARENTS: frozenset[str] = frozenset(
    {
        "en:foods",
        "en:beverages",
        "en:snacks",
        "en:plant-based-foods",
        "en:fruits-and-vegetables-based-foods",
        "en:groceries",
    }
)

TAG_SOURCE_KEY_MAP: dict[str, TagSourceClass] = {
    "user": TagSourceClass.ACCEPTED_USER,
    "packager": TagSourceClass.ACCEPTED_PACKAGER,
    "category_properties": TagSourceClass.ACCEPTED_PROPERTY,
    "packaging": TagSourceClass.INFERRED_PACKAGING,
    "rules": TagSourceClass.INFERRED_RULES,
    "ml": TagSourceClass.INFERRED_ML,
}

ALLOWLIST_ELIGIBLE_CLASSES: frozenset[TagSourceClass] = frozenset(
    {
        TagSourceClass.ACCEPTED_USER,
        TagSourceClass.ACCEPTED_PACKAGER,
        TagSourceClass.ACCEPTED_PROPERTY,
    }
)

EXCLUSION_ELIGIBLE_CLASSES: frozenset[TagSourceClass] = frozenset(
    {
        TagSourceClass.ACCEPTED_USER,
        TagSourceClass.ACCEPTED_PACKAGER,
        TagSourceClass.ACCEPTED_PROPERTY,
        TagSourceClass.INFERRED_PACKAGING,
        TagSourceClass.INFERRED_RULES,
        TagSourceClass.INFERRED_ML,
        TagSourceClass.UNATTRIBUTED,
        TagSourceClass.UNKNOWN_SOURCE,
    }
)

FAIL_CLOSED_PROVENANCE_STATES: tuple[str, ...] = (
    "attributed_inferred_only",
    "attributed_unknown_source",
    "malformed",
    "unattributed",
)

TAXONOMY_RULE_PAYLOAD: dict[str, object] = {
    "beverage_allowlist_tags": sorted(BEVERAGE_ALLOWLIST_TAGS),
    "exclusion_tags": sorted(EXCLUSION_TAGS),
    "ignored_broad_parents": sorted(IGNORED_BROAD_PARENTS),
    "solid_allowlist_tags": sorted(SOLID_ALLOWLIST_TAGS),
    "taxonomy_version": TAXONOMY_VERSION_V1,
}

TAG_SOURCE_RULE_PAYLOAD: dict[str, object] = {
    "allowlist_eligible_classes": sorted(c.value for c in ALLOWLIST_ELIGIBLE_CLASSES),
    "exclusion_eligible_classes": sorted(c.value for c in EXCLUSION_ELIGIBLE_CLASSES),
    "fail_closed_provenance_states": list(FAIL_CLOSED_PROVENANCE_STATES),
    "rule_version": TAG_SOURCE_RULE_VERSION_V1,
    "source_key_map": {k: v.value for k, v in sorted(TAG_SOURCE_KEY_MAP.items())},
    "special_states": {
        "absent_tags_sources": TagSourceClass.UNATTRIBUTED.value,
        "malformed_tags_sources": TagSourceClass.MALFORMED_TAGS_SOURCES.value,
        "unrecognized_source_key": TagSourceClass.UNKNOWN_SOURCE.value,
    },
}

TAXONOMY_HASH: str = sha256_canonical(TAXONOMY_RULE_PAYLOAD)
TAG_SOURCE_RULE_HASH: str = sha256_canonical(TAG_SOURCE_RULE_PAYLOAD)
