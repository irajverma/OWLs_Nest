"""Public Pydantic v2 product response schemas for M1-E."""

from datetime import datetime
from decimal import Decimal
from typing import TYPE_CHECKING, Annotated, Literal, Self

from pydantic import AfterValidator, BaseModel, ConfigDict, Field, PlainSerializer, model_validator

from app.services.scoring.registry_v3 import DEFAULT_CATEGORY_REGISTRY_V3
from app.services.scoring.types import PROFILE_IDENTIFIER_REGEX_V3

if TYPE_CHECKING:
    from app.services.product_lookup import ProductLookupResult

BarcodeFormatLiteral = Literal["EAN_8", "UPC_A", "EAN_13", "GTIN_14"]
NutritionBasisLiteral = Literal["100g", "100ml", "serving"]
NutritionDataStateLiteral = Literal[
    "known",
    "unknown",
    "not_declared",
    "not_applicable",
    "invalid",
    "conflicting",
]
NutritionValueOriginLiteral = Literal["declared", "inferred", "derived", "none"]
IngredientParseStatusLiteral = Literal[
    "parsed",
    "raw_only",
    "unknown",
    "not_declared",
    "unparseable",
]
AllergenStatusLiteral = Literal["contains", "may_contain", "free_from", "unknown"]
AllergenSourceLiteral = Literal["declared", "inferred", "off_tag"]
SourceRecordStatusLiteral = Literal["active", "invalidated_not_found", "invalidated_non_food"]
ScoringEngineVersionLiteral = Literal["v1.0.0", "v1.1.0", "v2.0.0", "v3.0.0"]
ScoringProfileLiteral = str
_LEGACY_SCORING_PROFILES: frozenset[str] = frozenset(
    {
        "general_solid_foods_100g",
        "non_dairy_beverages_100ml",
        "plain_drinking_water_100ml",
    }
)
EngineFamilyLiteral = Literal[
    "solid_core",
    "dairy_plant_milk",
    "cheese",
    "fats_nuts_seeds",
    "protein_mains",
    "beverage",
    "prepared_composite",
    "sweetener_ref",
]
ScoreabilityTierLiteral = Literal["reliable", "partial", "insufficient"]
ScoringBasisLiteral = Literal["100g", "100ml"]
SugarBasisLiteral = Literal[
    "added_sugars",
    "total_sugars_fallback",
    "total_sugars_free_sugars",
    "intrinsic_fruit_sugars",
    "bounded_total_sugars_interval",
    "water_zero_declared",
]
CoverageTierLiteral = Literal[
    "complete_direct",
    "proxy_complete",
    "high_partial",
    "moderate_partial",
    "insufficient",
]
ClassificationDomainLiteral = Literal[
    "human_edible",
    "animal_pet_food",
    "non_food",
    "uncertain_unclassified",
]
PolicyStatusLiteral = Literal[
    "draft",
    "scientific_review",
    "policy_excluded",
    "provisional_launch",
    "approved",
    "deprecated",
]
EvaluationPathwayLiteral = Literal["deterministic", "ai_assisted"]
CategoryEvidenceFieldLiteral = Literal[
    "product_name",
    "generic_name",
    "ingredients_text",
    "categories_tags",
    "tags_sources_tags",
]
GradeBandLiteral = Literal["A", "B", "C", "D", "E"]
SourceRefreshStatusLiteral = Literal[
    "in_progress",
    "success",
    "failed_timeout",
    "failed_rate_limit",
    "failed_upstream",
    "failed_malformed",
    "not_found",
    "non_food",
]
LookupCacheStatusLiteral = Literal[
    "fresh_hit",
    "cache_miss_fetched",
    "refreshed",
    "stale_fallback",
]

_MAX_SERIALIZER_INT_DIGITS = 8
_MAX_SERIALIZER_FRAC_DIGITS = 24
_MAX_SERIALIZER_COEFF_LEN = _MAX_SERIALIZER_INT_DIGITS + _MAX_SERIALIZER_FRAC_DIGITS


def _validate_bounded_decimal(value: Decimal) -> Decimal:
    """Validate Decimal magnitude (<10^8) and precision (<=24 sig frac digits) via as_tuple()."""
    tup = value.as_tuple()
    exp = tup.exponent
    if not isinstance(exp, int):
        raise ValueError("Decimal value must be finite.")
    if all(d == 0 for d in tup.digits):
        return Decimal("0.0000")
    digits = tup.digits
    n = len(digits)
    tz = 0
    while tz < n and digits[n - 1 - tz] == 0:
        tz += 1
    trimmed_len = n - tz
    eff_exp = exp + tz
    if trimmed_len + eff_exp > _MAX_SERIALIZER_INT_DIGITS:
        raise ValueError(
            "Decimal magnitude exceeds maximum allowed 8 integer digits (< 100000000)."
        )
    if max(0, -eff_exp) > _MAX_SERIALIZER_FRAC_DIGITS:
        raise ValueError("Decimal fractional precision exceeds maximum 24 digits.")
    return value


def _serialize_bounded_fixed_point(value: Decimal) -> str:
    """Serialize any bounded finite Decimal without scientific notation; zeros emit '0.0000'."""
    _validate_bounded_decimal(value)
    tup = value.as_tuple()
    exp = tup.exponent
    assert isinstance(exp, int)
    if all(d == 0 for d in tup.digits):
        return "0.0000"
    digits = tup.digits
    n = len(digits)
    tz = 0
    while tz < n and digits[n - 1 - tz] == 0:
        tz += 1
    trimmed = digits[: n - tz]
    eff_exp = exp + tz
    keep_original = (
        exp >= 0 or -exp <= _MAX_SERIALIZER_FRAC_DIGITS
    ) and n <= _MAX_SERIALIZER_COEFF_LEN
    use_digits, use_exp = (digits, exp) if keep_original else (trimmed, eff_exp)
    sign_prefix = "-" if tup.sign else ""
    coeff = "".join(str(d) for d in use_digits)
    if use_exp >= 0:
        return f"{sign_prefix}{coeff}{'0' * use_exp}"
    frac_len = -use_exp
    if len(coeff) <= frac_len:
        return f"{sign_prefix}0.{coeff.rjust(frac_len, '0')}"
    split = len(coeff) - frac_len
    return f"{sign_prefix}{coeff[:split]}.{coeff[split:]}"


FiniteDecimal = Annotated[
    Decimal,
    Field(allow_inf_nan=False),
    AfterValidator(_validate_bounded_decimal),
    PlainSerializer(_serialize_bounded_fixed_point, return_type=str, when_used="json"),
]
NonNegativeDecimal = Annotated[
    Decimal,
    Field(ge=Decimal("0"), allow_inf_nan=False),
    AfterValidator(_validate_bounded_decimal),
    PlainSerializer(_serialize_bounded_fixed_point, return_type=str, when_used="json"),
]
ScoreDecimal = Annotated[
    Decimal,
    Field(ge=Decimal("0"), le=Decimal("100"), allow_inf_nan=False),
    AfterValidator(_validate_bounded_decimal),
    PlainSerializer(_serialize_bounded_fixed_point, return_type=str, when_used="json"),
]

DEFAULT_OFF_ATTRIBUTION = (
    "Product data sourced from Open Food Facts (ODbL 1.0 / DbCL 1.0; images CC-BY-SA)."
)
DEFAULT_LEGAL_DISCLAIMER = (
    "Crowdsourced product information is not automatically manufacturer-verified. "
    "Unknown or conflicting nutrition and allergen entries must not be treated as safe or zero."
)
DEFAULT_SCORING_DISCLAIMER = (
    "Provisional OWL's Nest launch nutrition score based on a limited subset of label nutrients "
    "and explicit Open Food Facts provenance rules. It is OWL's own provisional metric "
    "(not yet independently nutrition-expert approved), not dietary, medical, or clinical advice, "
    "and not Nutri-Score or an official front-of-pack label."
)


class _StrictResponseSchema(BaseModel):
    """Base schema rejecting unexpected properties to prevent accidental internal leakage."""

    model_config = ConfigDict(extra="forbid")


class ProductIdentityResponse(_StrictResponseSchema):
    """Normalized descriptive product metadata and display media links."""

    name: str | None = None
    brand: str | None = None
    generic_name: str | None = None
    quantity_text: str | None = None
    serving_size_text: str | None = None
    serving_quantity: NonNegativeDecimal | None = None
    serving_quantity_unit: str | None = None
    image_url: str | None = None
    image_thumb_url: str | None = None
    primary_lang: str | None = None
    countries_tags: list[str] = Field(default_factory=list)
    languages_tags: list[str] = Field(default_factory=list)
    categories_tags: list[str] = Field(default_factory=list)


class NutritionValueResponse(_StrictResponseSchema):
    """Normalized nutrient reading preserving provenance, uncertainty, and conflicts."""

    nutrient_key: str = Field(..., min_length=1, max_length=64)
    basis: NutritionBasisLiteral
    value: NonNegativeDecimal | None = None
    reported_value: NonNegativeDecimal | None = None
    unit: str | None = None
    data_state: NutritionDataStateLiteral
    value_origin: NutritionValueOriginLiteral
    source_name: str = "open_food_facts"
    raw_value_text: str | None = None
    raw_unit: str | None = None
    issue: str | None = None

    @model_validator(mode="after")
    def _enforce_state_origin_and_conflict_rules(self) -> Self:
        if self.value is not None and self.value == Decimal("0") and self.value.is_signed():
            self.value = Decimal("0.0000")
        if (
            self.reported_value is not None
            and self.reported_value == Decimal("0")
            and self.reported_value.is_signed()
        ):
            self.reported_value = Decimal("0.0000")

        if self.data_state == "known":
            if self.value is None:
                raise ValueError("Known nutrition entries must include a non-null numeric value.")
            if self.reported_value is not None:
                raise ValueError("Known nutrition entries must not set reported_value.")
            if self.value_origin not in ("declared", "inferred", "derived"):
                raise ValueError(
                    "Known nutrition entries must have declared/inferred/derived origin."
                )
        elif self.data_state == "conflicting":
            if self.value is not None:
                raise ValueError("Conflicting nutrition entries must set value to null.")
            if self.reported_value is None:
                raise ValueError("Conflicting nutrition entries must disclose reported_value.")
            if self.value_origin not in ("declared", "inferred"):
                raise ValueError(
                    "Conflicting nutrition entries must have declared or inferred value_origin."
                )
        elif self.data_state == "invalid":
            if self.value is not None or self.reported_value is not None:
                raise ValueError(
                    "Invalid nutrition entries must set value and reported_value to null."
                )
            if self.value_origin not in ("declared", "inferred"):
                raise ValueError(
                    "Invalid nutrition entries must preserve declared or inferred value_origin."
                )
        else:
            # unknown, not_declared, not_applicable
            if self.value is not None or self.reported_value is not None:
                raise ValueError(
                    f"Nutrition entries with state {self.data_state!r} must not have numeric values."
                )
            if self.value_origin != "none":
                raise ValueError(
                    f"Nutrition entries with state {self.data_state!r} must use value_origin='none'."
                )
        return self


class ProductNutritionResponse(_StrictResponseSchema):
    """Normalized nutrition facts paired with explicit qualified missing-field keys."""

    facts: list[NutritionValueResponse] = Field(default_factory=list)
    missing_fields: list[str] = Field(default_factory=list)

    @model_validator(mode="after")
    def _enforce_qualified_missing_fields(self) -> Self:
        valid_prefixes = ("100g:", "100ml:", "serving:")
        for field_key in self.missing_fields:
            if not field_key.startswith(valid_prefixes) or len(field_key.split(":", 1)[1]) == 0:
                raise ValueError(
                    f"Missing nutrient identifier {field_key!r} must be qualified by basis "
                    "(e.g. '100g:fiber' or 'serving:protein')."
                )
        return self


class IngredientNodeResponse(_StrictResponseSchema):
    """Structured ingredient node preserving hierarchy and raw percentage text."""

    position: int = Field(..., ge=1)
    id: str | None = None
    text: str | None = None
    percent: FiniteDecimal | None = None
    percent_estimate: FiniteDecimal | None = None
    percent_min: FiniteDecimal | None = None
    percent_max: FiniteDecimal | None = None
    raw_percentages: dict[str, str] = Field(default_factory=dict)
    vegan: str | None = None
    vegetarian: str | None = None
    from_palm_oil: str | None = None
    quantity: str | None = None
    is_in_taxonomy: bool | None = None
    sub_ingredients: list["IngredientNodeResponse"] = Field(default_factory=list)

    @classmethod
    def from_domain(cls, node: object) -> Self:
        """Construct from a Stage 2/3 NormalizedIngredientNode instance."""
        from app.services.normalization_types import NormalizedIngredientNode

        if not isinstance(node, NormalizedIngredientNode):
            raise TypeError(f"Expected NormalizedIngredientNode, got {type(node).__name__}.")
        return cls(
            position=node.position,
            id=node.id,
            text=node.text,
            percent=node.percent,
            percent_estimate=node.percent_estimate,
            percent_min=node.percent_min,
            percent_max=node.percent_max,
            raw_percentages=dict(node.raw_percentages),
            vegan=node.vegan,
            vegetarian=node.vegetarian,
            from_palm_oil=node.from_palm_oil,
            quantity=node.quantity,
            is_in_taxonomy=node.is_in_taxonomy,
            sub_ingredients=[cls.from_domain(child) for child in node.sub_ingredients],
        )


IngredientNodeResponse.model_rebuild()


class ProductIngredientResponse(_StrictResponseSchema):
    """Normalized ingredient statement per language with raw text preserved."""

    language: str = Field(..., min_length=1, max_length=10)
    raw_text: str | None = None
    parse_status: IngredientParseStatusLiteral
    source_name: str = "open_food_facts"
    parsed_items: list[IngredientNodeResponse] | None = None


class AllergenItemResponse(_StrictResponseSchema):
    """Standardized allergen claim retaining conservative status and source provenance."""

    allergen_tag: str = Field(..., min_length=1, max_length=100)
    allergen_name: str = Field(..., min_length=1, max_length=100)
    status: AllergenStatusLiteral
    source: AllergenSourceLiteral
    raw_tag: str | None = None

    @model_validator(mode="after")
    def _enforce_free_from_requires_declared(self) -> Self:
        if self.status == "free_from" and self.source != "declared":
            raise ValueError("Allergen status 'free_from' requires source='declared'.")
        return self


class AllergenConflictResponse(_StrictResponseSchema):
    """Explicit disclosure when one allergen_tag holds multiple distinct statuses."""

    allergen_tag: str = Field(..., min_length=1, max_length=100)
    allergen_name: str = Field(..., min_length=1, max_length=100)
    statuses: list[AllergenStatusLiteral] = Field(..., min_length=2)
    sources: list[AllergenSourceLiteral] = Field(default_factory=list)


class ProductAllergensResponse(_StrictResponseSchema):
    """Allergen claims and conflict disclosures without silent status suppression."""

    items: list[AllergenItemResponse] = Field(default_factory=list)
    conflicts: list[AllergenConflictResponse] = Field(default_factory=list)


class DataQualityResponse(_StrictResponseSchema):
    """Data-quality diagnostics and upstream Open Food Facts completeness checklist metric."""

    source_completeness_score: FiniteDecimal | None = Field(
        default=None,
        ge=Decimal("0"),
        le=Decimal("1"),
        description=(
            "Upstream Open Food Facts checklist completeness ratio (0-1); "
            "this is source completeness metadata only, not OWL's Nest trust or nutrition score."
        ),
    )
    source_completeness_origin: str | None = None
    field_states: dict[str, str] = Field(default_factory=dict)
    warnings: list[str] = Field(default_factory=list)
    errors: list[str] = Field(default_factory=list)


class ProvenanceResponse(_StrictResponseSchema):
    """Source attribution, freshness status, and legal disclaimer metadata."""

    source_name: str
    source_api_version: str
    source_product_id: str
    source_schema_version: int | None = None
    source_language: str | None = None
    source_last_modified_at: datetime | None = None
    retrieved_at: datetime
    normalized_at: datetime
    expires_at: datetime
    source_status: SourceRecordStatusLiteral
    last_refresh_status: SourceRefreshStatusLiteral
    cache_status: LookupCacheStatusLiteral
    freshness_warning: bool
    stale_reason: str | None = None
    attribution: str = DEFAULT_OFF_ATTRIBUTION
    disclaimer: str = DEFAULT_LEGAL_DISCLAIMER


class CategoryEvidenceCitationResponse(_StrictResponseSchema):
    """Verified verbatim product-metadata snippet justifying recovered food category."""

    field: CategoryEvidenceFieldLiteral
    quote: str = Field(..., min_length=1, max_length=300)


class ProductScoringResponse(_StrictResponseSchema):
    """Public Stage 4 nutrition scoring summary projected from persisted scoring_results."""

    engine_version: ScoringEngineVersionLiteral
    scoreable: bool
    profile: str | None = Field(default=None, min_length=3, max_length=64)
    engine_family: EngineFamilyLiteral | None = None
    scoreability_tier: ScoreabilityTierLiteral | None = None
    profile_label: str | None = None
    basis: ScoringBasisLiteral | None = None
    sugar_basis: SugarBasisLiteral | None = None
    is_interval: bool = False
    score: ScoreDecimal | None = None
    score_min: ScoreDecimal | None = None
    score_max: ScoreDecimal | None = None
    grade: GradeBandLiteral | None = None
    grade_min: GradeBandLiteral | None = None
    grade_max: GradeBandLiteral | None = None
    withholding_reason: str | None = None
    missing_inputs: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    negative_points: int | None = Field(default=None, ge=0)
    positive_points_min: int | None = Field(default=None, ge=0)
    positive_points_max: int | None = Field(default=None, ge=0)
    protein_capped: bool = False
    classification_domain: ClassificationDomainLiteral | None = None
    category_id: str | None = None
    policy_status: PolicyStatusLiteral | None = None
    direct_coverage_percent: FiniteDecimal | None = Field(
        default=None, ge=Decimal("0"), le=Decimal("100")
    )
    effective_coverage_percent: FiniteDecimal | None = Field(
        default=None, ge=Decimal("0"), le=Decimal("100")
    )
    coverage_tier: CoverageTierLiteral | None = None
    available_dimensions_count: int | None = Field(default=None, ge=0)
    total_dimensions_count: int | None = Field(default=None, ge=0)
    dimension_breakdown: dict[str, str] = Field(default_factory=dict)
    score_floor: ScoreDecimal | None = None
    score_ceiling: ScoreDecimal | None = None
    explanation_summary: str | None = None
    evaluation_pathway: EvaluationPathwayLiteral = "deterministic"
    ai_methodology_version: str | None = None
    category_resolution_explanation: str | None = None
    category_evidence_citations: list[CategoryEvidenceCitationResponse] = Field(
        default_factory=list
    )
    computed_at: datetime
    disclaimer: str = DEFAULT_SCORING_DISCLAIMER

    @model_validator(mode="after")
    def _validate_scoreable_consistency(self) -> Self:
        if self.evaluation_pathway == "deterministic":
            if self.ai_methodology_version is not None:
                raise ValueError(
                    "Deterministic scoring response must not set ai_methodology_version."
                )
            if self.category_resolution_explanation is not None:
                raise ValueError(
                    "Deterministic scoring response must not set category_resolution_explanation."
                )
            if self.category_evidence_citations:
                raise ValueError(
                    "Deterministic scoring response must not include category_evidence_citations."
                )
        else:
            if not self.scoreable:
                raise ValueError("AI-assisted scoring response must be scoreable.")
            if self.ai_methodology_version is None or not self.ai_methodology_version.strip():
                raise ValueError("AI-assisted scoring response must define ai_methodology_version.")
        if self.profile is not None:
            if self.engine_version == "v3.0.0":
                if (
                    not PROFILE_IDENTIFIER_REGEX_V3.fullmatch(self.profile)
                    or DEFAULT_CATEGORY_REGISTRY_V3.profile_registry.get(self.profile) is None
                ):
                    raise ValueError(
                        f"Ungoverned v3.0.0 scoring profile identifier: {self.profile!r}"
                    )
            elif self.profile not in _LEGACY_SCORING_PROFILES:
                raise ValueError(
                    f"Unsupported scoring profile {self.profile!r} for engine {self.engine_version!r}"
                )

        if not self.scoreable:
            if self.withholding_reason is None or not self.withholding_reason.strip():
                raise ValueError("Withheld scoring response must include withholding_reason.")
            if self.is_interval:
                raise ValueError("Withheld scoring response cannot set is_interval=True.")
            if any(
                val is not None
                for val in (
                    self.score,
                    self.score_min,
                    self.score_max,
                    self.grade,
                    self.grade_min,
                    self.grade_max,
                )
            ):
                raise ValueError("Withheld scoring response must leave all scores and grades null.")
            return self

        if self.withholding_reason is not None:
            raise ValueError("Scoreable response cannot set withholding_reason.")
        if not self.is_interval:
            if self.score is None or self.grade is None:
                raise ValueError("Point scoring response must define both score and grade.")
            if any(
                val is not None
                for val in (self.score_min, self.score_max, self.grade_min, self.grade_max)
            ):
                raise ValueError("Point scoring response must leave interval fields null.")
            return self

        if self.score is not None:
            raise ValueError("Interval scoring response must leave point score null.")
        if (
            self.score_min is None
            or self.score_max is None
            or self.grade_min is None
            or self.grade_max is None
        ):
            raise ValueError(
                "Interval scoring response must define score_min, score_max, grade_min, and grade_max."
            )
        if not (self.score_min < self.score_max):
            raise ValueError("Interval scoring response must satisfy score_min < score_max.")
        if self.grade_min == self.grade_max:
            if self.grade is not None and self.grade != self.grade_min:
                raise ValueError(
                    "Single-band interval scoring response must match grade_min/grade_max when grade is set."
                )
        elif self.grade is not None:
            raise ValueError("Multi-band interval scoring response must leave point grade null.")
        return self


class ProductResponse(_StrictResponseSchema):
    """Public API v1 product lookup response envelope (isolated from ORM & OFF schemas)."""

    gtin14: str = Field(..., min_length=14, max_length=14)
    barcode: str = Field(..., min_length=8, max_length=14)
    barcode_format: BarcodeFormatLiteral | None = None
    product_type: Literal["food"] = "food"
    identity: ProductIdentityResponse
    nutrition: ProductNutritionResponse
    ingredients: list[ProductIngredientResponse] = Field(default_factory=list)
    allergens: ProductAllergensResponse
    scoring: ProductScoringResponse | None = None
    data_quality: DataQualityResponse
    provenance: ProvenanceResponse

    @classmethod
    def from_lookup_result(cls, result: "ProductLookupResult") -> Self:
        """Project an immutable M1-D ProductLookupResult into the public API contract."""
        nutrition_facts: list[NutritionValueResponse] = []
        missing_fields: list[str] = []

        for item in result.nutrition_facts:
            if item.data_state == "known":
                api_value = item.value_numeric
                api_reported = None
            elif item.data_state == "conflicting":
                api_value = None
                api_reported = item.value_numeric
            else:
                api_value = None
                api_reported = None

            if item.data_state == "unknown":
                missing_fields.append(f"{item.basis}:{item.nutrient_key}")

            nutrition_facts.append(
                NutritionValueResponse(
                    nutrient_key=item.nutrient_key,
                    basis=item.basis,
                    value=api_value,
                    reported_value=api_reported,
                    unit=item.unit,
                    data_state=item.data_state,
                    value_origin=item.value_origin,
                    source_name=item.source_name,
                    raw_value_text=item.raw_value_text,
                    raw_unit=item.raw_unit,
                    issue=item.notes,
                )
            )

        ingredients = [
            ProductIngredientResponse(
                language=ing.language,
                raw_text=ing.raw_text,
                parse_status=ing.parse_status,
                source_name=ing.source_name,
                parsed_items=(
                    None
                    if ing.parsed_items is None
                    else [IngredientNodeResponse.from_domain(node) for node in ing.parsed_items]
                ),
            )
            for ing in result.ingredients
        ]

        allergens = ProductAllergensResponse(
            items=[
                AllergenItemResponse(
                    allergen_tag=al.allergen_tag,
                    allergen_name=al.allergen_name,
                    status=al.status,
                    source=al.source,
                    raw_tag=al.raw_tag,
                )
                for al in result.allergens
            ],
            conflicts=[
                AllergenConflictResponse(
                    allergen_tag=conflict.allergen_tag,
                    allergen_name=conflict.allergen_name,
                    statuses=list(conflict.statuses),
                    sources=list(conflict.sources),
                )
                for conflict in result.allergen_conflicts
            ],
        )

        return cls(
            gtin14=result.gtin14,
            barcode=result.barcode,
            barcode_format=result.barcode_format,
            product_type=result.product_type,
            identity=ProductIdentityResponse(
                name=result.name,
                brand=result.brand,
                generic_name=result.generic_name,
                quantity_text=result.quantity_text,
                serving_size_text=result.serving_size_text,
                serving_quantity=result.serving_quantity,
                serving_quantity_unit=result.serving_quantity_unit,
                image_url=result.image_url,
                image_thumb_url=result.image_thumb_url,
                primary_lang=result.primary_lang,
                countries_tags=list(result.countries_tags),
                languages_tags=list(result.languages_tags),
                categories_tags=list(result.categories_tags),
            ),
            nutrition=ProductNutritionResponse(
                facts=nutrition_facts,
                missing_fields=missing_fields,
            ),
            ingredients=ingredients,
            allergens=allergens,
            scoring=(
                None
                if result.scoring is None
                else ProductScoringResponse(
                    engine_version=result.scoring.engine_version,
                    scoreable=result.scoring.scoreable,
                    profile=result.scoring.profile,
                    engine_family=result.scoring.engine_family,
                    scoreability_tier=result.scoring.scoreability_tier,
                    profile_label=result.scoring.profile_label,
                    basis=result.scoring.basis,
                    sugar_basis=result.scoring.sugar_basis,
                    is_interval=result.scoring.is_interval,
                    score=result.scoring.score,
                    score_min=result.scoring.score_min,
                    score_max=result.scoring.score_max,
                    grade=result.scoring.grade,
                    grade_min=result.scoring.grade_min,
                    grade_max=result.scoring.grade_max,
                    withholding_reason=result.scoring.withholding_reason,
                    missing_inputs=list(result.scoring.missing_inputs),
                    warnings=list(result.scoring.warnings),
                    negative_points=result.scoring.negative_points,
                    positive_points_min=result.scoring.positive_points_min,
                    positive_points_max=result.scoring.positive_points_max,
                    protein_capped=result.scoring.protein_capped,
                    classification_domain=result.scoring.classification_domain,
                    category_id=result.scoring.category_id,
                    policy_status=result.scoring.policy_status,
                    direct_coverage_percent=result.scoring.direct_coverage_percent,
                    effective_coverage_percent=result.scoring.effective_coverage_percent,
                    coverage_tier=result.scoring.coverage_tier,
                    available_dimensions_count=result.scoring.available_dimensions_count,
                    total_dimensions_count=result.scoring.total_dimensions_count,
                    dimension_breakdown=dict(result.scoring.dimension_breakdown),
                    score_floor=result.scoring.score_floor,
                    score_ceiling=result.scoring.score_ceiling,
                    explanation_summary=result.scoring.explanation_summary,
                    evaluation_pathway=result.scoring.evaluation_pathway,
                    ai_methodology_version=result.scoring.ai_methodology_version,
                    category_resolution_explanation=result.scoring.category_resolution_explanation,
                    category_evidence_citations=[
                        CategoryEvidenceCitationResponse(field=field, quote=quote)  # type: ignore[arg-type]
                        for field, quote in result.scoring.category_evidence_citations
                    ],
                    computed_at=result.scoring.computed_at,
                )
            ),
            data_quality=DataQualityResponse(
                source_completeness_score=result.source_completeness_score,
                source_completeness_origin=result.source_completeness_origin,
                field_states=result.field_states_dict(),
                warnings=list(result.data_quality_warnings),
                errors=list(result.data_quality_errors),
            ),
            provenance=ProvenanceResponse(
                source_name=result.source_name,
                source_api_version=result.source_api_version,
                source_product_id=result.source_product_id,
                source_schema_version=result.source_schema_version,
                source_language=result.source_language,
                source_last_modified_at=result.source_last_modified_at,
                retrieved_at=result.retrieved_at,
                normalized_at=result.normalized_at,
                expires_at=result.expires_at,
                source_status=result.source_status,
                last_refresh_status=result.last_refresh_status,
                cache_status=result.cache_status,
                freshness_warning=result.freshness_warning,
                stale_reason=result.stale_reason,
            ),
        )
