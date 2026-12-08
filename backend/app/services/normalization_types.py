"""Immutable domain dataclasses for M1-C product normalization."""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING, Any, Literal

if TYPE_CHECKING:
    from decimal import Decimal

NutritionBasis = Literal["100g", "100ml", "serving"]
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
class NutritionProcessingResult:
    """Deterministic output from Stage 1 nutrition normalization."""

    items: tuple[NormalizedNutritionItem, ...] = ()
    warnings: tuple[str, ...] = ()
    errors: tuple[str, ...] = ()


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
