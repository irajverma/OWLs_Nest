"""Immutable domain dataclasses for M1-C product normalization."""

from __future__ import annotations

import json
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any, Literal

if TYPE_CHECKING:
    from datetime import datetime
    from decimal import Decimal

    from app.services.barcode import BarcodeFormat

NutritionBasis = Literal["100g", "100ml", "serving"]
ObservationBasis = Literal["100g", "100ml", "serving", "unsupported"]
ObservationSetKind = Literal["aggregated_set", "input_set"]
ObservationPreparation = Literal["as_sold", "prepared", "unknown", "unsupported"]
ObservationSourceClass = Literal[
    "packaging",
    "manufacturer",
    "estimate",
    "rules",
    "ml",
    "absent",
    "malformed",
    "unknown",
]
ObservationModifier = Literal["~", "<", ">"]
ObservationEligibilityStatus = Literal[
    "invalid",
    "unsupported_context",
    "unmapped_or_skipped",
    "excluded_policy",
    "eligible_candidate",
    "selected_known",
    "superseded_duplicate",
    "selected_conflicting",
]

CONTRACT_REGISTRY: dict[str, int] = {
    "norm-m1-v1": 1,
    "norm-propb-v1": 2,
}
CONTRACT_GENERATION_TO_VERSION: dict[int, str] = {
    gen: ver for ver, gen in CONTRACT_REGISTRY.items()
}


def resolve_normalization_contract(version: str) -> int:
    """Resolve a registered normalization contract version to its monotonic generation."""
    gen = CONTRACT_REGISTRY.get(version)
    if gen is None:
        raise ValueError(f"Unregistered normalization contract version: {version!r}.")
    return gen


NutritionDataState = Literal[
    "known",
    "unknown",
    "not_declared",
    "not_applicable",
    "invalid",
    "conflicting",
]
NutritionValueOrigin = Literal["declared", "inferred", "derived", "none"]

IngredientParseStatus = Literal[
    "parsed",
    "raw_only",
    "unknown",
    "not_declared",
    "unparseable",
]
AllergenStatus = Literal["contains", "may_contain", "free_from", "unknown"]
AllergenSource = Literal["declared", "inferred", "off_tag"]


@dataclass(frozen=True, slots=True)
class NormalizedNutritionItem:
    """Normalized nutrition measurement aligned with ProductNutrition DB invariants."""

    nutrient_key: str
    basis: NutritionBasis
    value_numeric: Decimal | None
    unit: str | None
    data_state: NutritionDataState
    value_origin: NutritionValueOrigin
    source_name: str = "open_food_facts"
    raw_value_text: str | None = None
    raw_unit: str | None = None
    notes: str | None = None


@dataclass(frozen=True, slots=True)
class NormalizedObservationItem:
    """Immutable persisted-shape observation matching all 21 _OBSERVATION_HASH_FIELDS."""

    set_kind: ObservationSetKind
    set_ordinal: int
    observation_ordinal: int
    preparation: ObservationPreparation
    source_class: ObservationSourceClass
    basis: ObservationBasis
    raw_nutrient_key: str
    raw_basis: str | None
    raw_basis_truncated: bool
    raw_basis_value_type: str
    raw_value_text: str | None
    raw_value_numeric: Decimal | None
    raw_unit: str | None
    raw_modifier: str | None
    modifier: ObservationModifier | None
    value_computed_numeric: Decimal | None
    canonical_nutrient_key: str | None
    canonical_value_numeric: Decimal | None
    canonical_unit: str | None
    eligibility_status: ObservationEligibilityStatus
    notes: str | None = None


@dataclass(frozen=True, slots=True)
class CategoryTagsSourceSummary:
    """Ingestion-layer category provenance preserving manufacturer and unknown source keys."""

    raw_state: Literal["absent", "null", "malformed", "present"]
    recognized_classes: tuple[str, ...] = ()
    unknown_source_keys: tuple[str, ...] = ()
    tag_sources: tuple[tuple[str, tuple[str, ...]], ...] = ()
    has_manufacturer: bool = False
    has_unknown_sources: bool = False


@dataclass(frozen=True, slots=True)
class NutritionProcessingResult:
    """Deterministic output from Stage 1 / v3.6 nutrition normalization."""

    items: tuple[NormalizedNutritionItem, ...] = ()
    warnings: tuple[str, ...] = ()
    errors: tuple[str, ...] = ()
    observations: tuple[NormalizedObservationItem, ...] = ()
    observation_hash_version: Literal["obs-v2"] | None = None
    observation_set_hash: str | None = None


@dataclass(frozen=True, slots=True)
class NormalizedIngredientNode:
    """Deeply immutable structured ingredient node preserving source hierarchy."""

    position: int
    id: str | None = None
    text: str | None = None
    percent: Decimal | None = None
    percent_estimate: Decimal | None = None
    percent_min: Decimal | None = None
    percent_max: Decimal | None = None
    raw_percentages: tuple[tuple[str, str], ...] = ()
    vegan: str | None = None
    vegetarian: str | None = None
    from_palm_oil: str | None = None
    sub_ingredients: tuple[NormalizedIngredientNode, ...] = ()
    quantity: str | None = None
    is_in_taxonomy: bool | None = None

    def to_dict(self) -> dict[str, Any]:
        """Serialize this node into a JSONB-safe dictionary preserving Decimal text."""
        payload: dict[str, Any] = {
            "position": self.position,
            "id": self.id,
            "text": self.text,
            "percent": str(self.percent) if self.percent is not None else None,
            "percent_estimate": (
                str(self.percent_estimate) if self.percent_estimate is not None else None
            ),
            "percent_min": str(self.percent_min) if self.percent_min is not None else None,
            "percent_max": str(self.percent_max) if self.percent_max is not None else None,
            "vegan": self.vegan,
            "vegetarian": self.vegetarian,
            "from_palm_oil": self.from_palm_oil,
            "sub_ingredients": [child.to_dict() for child in self.sub_ingredients],
        }
        if self.raw_percentages:
            payload["raw_percentages"] = dict(self.raw_percentages)
        if self.quantity is not None:
            payload["quantity"] = self.quantity
        if self.is_in_taxonomy is not None:
            payload["is_in_taxonomy"] = self.is_in_taxonomy
        return payload


@dataclass(frozen=True, slots=True)
class NormalizedIngredientItem:
    """Normalized ingredient record aligned with ProductIngredient ORM invariants."""

    language: str
    raw_text: str | None
    parsed_items: tuple[NormalizedIngredientNode, ...] | None
    parse_status: IngredientParseStatus
    source_name: str = "open_food_facts"

    def parsed_items_to_json(self) -> list[dict[str, Any]] | None:
        """Convert parsed nodes into a JSONB-ready list for ProductIngredient persistence."""
        if self.parsed_items is None:
            return None
        return [node.to_dict() for node in self.parsed_items]


@dataclass(frozen=True, slots=True)
class IngredientProcessingResult:
    """Deterministic output from Stage 2 ingredient normalization."""

    items: tuple[NormalizedIngredientItem, ...] = ()
    warnings: tuple[str, ...] = ()
    errors: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True)
class NormalizedAllergenItem:
    """Normalized allergen claim aligned with ProductAllergen ORM invariants."""

    allergen_tag: str
    allergen_name: str
    status: AllergenStatus
    source: AllergenSource
    raw_tag: str | None = None


@dataclass(frozen=True, slots=True)
class AllergenConflict:
    """Explicit conflict disclosure when one allergen_tag holds distinct statuses."""

    allergen_tag: str
    allergen_name: str
    statuses: tuple[AllergenStatus, ...]
    sources: tuple[AllergenSource, ...] = ()


@dataclass(frozen=True, slots=True)
class AllergenProcessingResult:
    """Deterministic output from Stage 2 allergen normalization."""

    items: tuple[NormalizedAllergenItem, ...] = ()
    conflicts: tuple[AllergenConflict, ...] = ()
    warnings: tuple[str, ...] = ()
    errors: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True)
class NormalizedProduct:
    """Deeply immutable unified product normalization bundle ready for M1-D persistence."""

    gtin14: str
    barcode: str
    barcode_format: BarcodeFormat
    source_product_id: str
    product_type: Literal["food"] = "food"
    source_name: str = "open_food_facts"
    source_api_version: str = "v3"
    name: str | None = None
    brand: str | None = None
    generic_name: str | None = None
    quantity_text: str | None = None
    serving_size_text: str | None = None
    serving_quantity: Decimal | None = None
    serving_quantity_unit: str | None = None
    image_url: str | None = None
    image_thumb_url: str | None = None
    primary_lang: str | None = None
    countries_tags: tuple[str, ...] = ()
    languages_tags: tuple[str, ...] = ()
    source_completeness_score: Decimal | None = None
    source_completeness_origin: str | None = None
    nutrition_facts: tuple[NormalizedNutritionItem, ...] = ()
    ingredients: tuple[NormalizedIngredientItem, ...] = ()
    allergens: tuple[NormalizedAllergenItem, ...] = ()
    allergen_conflicts: tuple[AllergenConflict, ...] = ()
    data_quality_errors: tuple[str, ...] = ()
    data_quality_warnings: tuple[str, ...] = ()
    field_states: tuple[tuple[str, str], ...] = ()
    source_schema_version: int | None = None
    source_language: str | None = None
    source_last_modified_at: datetime | None = None
    source_warnings_json: str = "[]"
    raw_payload_json: str = "{}"
    categories_tags: tuple[str, ...] = ()
    normalization_contract_version: str = "norm-m1-v1"
    normalization_generation: int = 1
    source_snapshot_hash: str | None = None
    source_envelope_hash: str | None = None
    observation_hash_version: Literal["obs-v2"] | None = None
    observation_set_hash: str | None = None
    nutrition_observations: tuple[NormalizedObservationItem, ...] = ()
    category_tags_source_summary: CategoryTagsSourceSummary | None = None

    def field_states_dict(self) -> dict[str, str]:
        """Return a fresh mutable dictionary copy of normalized product field states."""
        return dict(self.field_states)

    def source_warnings_list(self) -> list[dict[str, Any]]:
        """Return a fresh mutable list copy of source envelope warnings."""
        return json.loads(self.source_warnings_json)

    def raw_payload_dict(self) -> dict[str, Any]:
        """Return a fresh mutable dictionary copy of the canonical raw source snapshot."""
        return json.loads(self.raw_payload_json)
