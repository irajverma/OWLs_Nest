"""Pinned v1.1.0 category taxonomy, D-020 manufacturer provenance rules, and hashes."""

from __future__ import annotations

from enum import StrEnum

from app.services.scoring.hashing import sha256_canonical
from app.services.scoring.taxonomy import (
    BEVERAGE_ALLOWLIST_TAGS,
    EXCLUSION_TAGS,
    IGNORED_BROAD_PARENTS,
    SOLID_ALLOWLIST_TAGS,
)
from app.services.scoring.types import (
    TAG_SOURCE_RULE_VERSION_V1_1,
    TAXONOMY_VERSION_V1_1,
)


class TagSourceClassV1_1(StrEnum):
    """Category provenance classifications for OFF v3.6 under D-020 / D-021."""

    ACCEPTED_USER = "accepted_user"
    ACCEPTED_PACKAGER = "accepted_packager"
    ACCEPTED_PROPERTY = "accepted_property"
    RECOGNIZED_MANUFACTURER = "recognized_manufacturer"
    INFERRED_PACKAGING = "inferred_packaging"
    INFERRED_RULES = "inferred_rules"
    INFERRED_ML = "inferred_ml"
    UNATTRIBUTED = "unattributed"
    UNKNOWN_SOURCE = "unknown_source"
    MALFORMED_TAGS_SOURCES = "malformed_tags_sources"


TAG_SOURCE_KEY_MAP_V1_1: dict[str, TagSourceClassV1_1] = {
    "user": TagSourceClassV1_1.ACCEPTED_USER,
    "packager": TagSourceClassV1_1.ACCEPTED_PACKAGER,
    "category_properties": TagSourceClassV1_1.ACCEPTED_PROPERTY,
    "manufacturer": TagSourceClassV1_1.RECOGNIZED_MANUFACTURER,
    "packaging": TagSourceClassV1_1.INFERRED_PACKAGING,
    "rules": TagSourceClassV1_1.INFERRED_RULES,
    "ml": TagSourceClassV1_1.INFERRED_ML,
}

ALLOWLIST_ELIGIBLE_CLASSES_V1_1: frozenset[TagSourceClassV1_1] = frozenset(
    {
        TagSourceClassV1_1.ACCEPTED_USER,
        TagSourceClassV1_1.ACCEPTED_PACKAGER,
        TagSourceClassV1_1.ACCEPTED_PROPERTY,
    }
)

EXCLUSION_ELIGIBLE_CLASSES_V1_1: frozenset[TagSourceClassV1_1] = frozenset(
    {
        TagSourceClassV1_1.ACCEPTED_USER,
        TagSourceClassV1_1.ACCEPTED_PACKAGER,
        TagSourceClassV1_1.ACCEPTED_PROPERTY,
        TagSourceClassV1_1.RECOGNIZED_MANUFACTURER,
        TagSourceClassV1_1.INFERRED_PACKAGING,
        TagSourceClassV1_1.INFERRED_RULES,
        TagSourceClassV1_1.INFERRED_ML,
        TagSourceClassV1_1.UNATTRIBUTED,
        TagSourceClassV1_1.UNKNOWN_SOURCE,
    }
)

FAIL_CLOSED_PROVENANCE_STATES_V1_1: tuple[str, ...] = (
    "attributed_non_allowlisted",
    "attributed_unknown_source",
    "malformed",
    "unattributed_or_empty",
)

TAXONOMY_RULE_PAYLOAD_V1_1: dict[str, object] = {
    "beverage_allowlist_tags": sorted(BEVERAGE_ALLOWLIST_TAGS),
    "exclusion_tags": sorted(EXCLUSION_TAGS),
    "ignored_broad_parents": sorted(IGNORED_BROAD_PARENTS),
    "solid_allowlist_tags": sorted(SOLID_ALLOWLIST_TAGS),
    "taxonomy_version": TAXONOMY_VERSION_V1_1,
}

TAG_SOURCE_RULE_PAYLOAD_V1_1: dict[str, object] = {
    "allowlist_eligible_classes": sorted(c.value for c in ALLOWLIST_ELIGIBLE_CLASSES_V1_1),
    "exclusion_eligible_classes": sorted(c.value for c in EXCLUSION_ELIGIBLE_CLASSES_V1_1),
    "fail_closed_provenance_states": list(FAIL_CLOSED_PROVENANCE_STATES_V1_1),
    "rule_version": TAG_SOURCE_RULE_VERSION_V1_1,
    "source_key_map": {k: v.value for k, v in sorted(TAG_SOURCE_KEY_MAP_V1_1.items())},
    "special_states": {
        "absent_tags_sources": TagSourceClassV1_1.UNATTRIBUTED.value,
        "malformed_tags_sources": TagSourceClassV1_1.MALFORMED_TAGS_SOURCES.value,
        "unrecognized_source_key": TagSourceClassV1_1.UNKNOWN_SOURCE.value,
    },
}

TAXONOMY_HASH_V1_1: str = sha256_canonical(TAXONOMY_RULE_PAYLOAD_V1_1)
TAG_SOURCE_RULE_HASH_V1_1: str = sha256_canonical(TAG_SOURCE_RULE_PAYLOAD_V1_1)
