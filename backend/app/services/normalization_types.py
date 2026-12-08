"""Immutable domain dataclasses for Stage 1 nutrition normalization."""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING, Literal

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
