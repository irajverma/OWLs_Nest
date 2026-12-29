"""Pure domain types and constants for OWL's Nest Nutrition Scoring Engine."""

from __future__ import annotations

import re
from collections.abc import Mapping
from dataclasses import dataclass, field
from enum import StrEnum
from types import MappingProxyType
from typing import TYPE_CHECKING, Any, Literal

if TYPE_CHECKING:
    from decimal import Decimal

ENGINE_VERSION_V1 = "v1.0.0"
ENGINE_VERSION_V1_1 = "v1.1.0"
INPUT_SCHEMA_VERSION_V1_1 = "scoring-input-v1.1.0"
DERIVATION_RULE_VERSION_M1C_V1 = "m1c-v1"
CATEGORY_ROUTING_RULE_VERSION_V1 = "v1.0.0"
CATEGORY_ROUTING_RULE_VERSION_V1_1 = "v1.1.0"
TAG_SOURCE_CLASSIFICATION_RULE_VERSION_V1 = "v1.0.0"
TAG_SOURCE_CLASSIFICATION_RULE_VERSION_V1_1 = "v1.1.0"
TAXONOMY_VERSION_V1 = "v1.0.0"
TAXONOMY_VERSION_V1_1 = "v1.1.0"
TAG_SOURCE_RULE_VERSION_V1 = "v1.0.0"
TAG_SOURCE_RULE_VERSION_V1_1 = "v1.1.0"

MAX_RAW_SCHEMA_SANITIZE_DEPTH = 4

TRACKED_NUTRIENT_KEYS: tuple[str, ...] = (
    "added_sugars",
    "energy_kj",
    "fiber",
    "proteins",
    "saturated_fat",
    "sodium",
    "sugars",
)
REQUIRED_NEGATIVE_KEYS_LEXICAL: tuple[str, ...] = (
    "added_sugars",
    "energy_kj",
    "saturated_fat",
    "sodium",
)
OPTIONAL_POSITIVE_KEYS_LEXICAL: tuple[str, ...] = ("fiber", "proteins")
GATE_4D_NUTRIENT_ORDER: tuple[str, ...] = (
    "energy_kj",
    "saturated_fat",
    "added_sugars",
    "sodium",
    "fiber",
    "proteins",
)

# Independently pinned M3 v1.0.0 canonical nutrient keys and nutrition bases.
# Changes to M1 nutrition_processor constants must never silently alter M3 v1 behavior.
SUPPORTED_CANONICAL_NUTRIENT_KEYS: frozenset[str] = frozenset(
    {
        # Core nutrients
        "energy_kcal",
        "energy_kj",
        "fat",
        "saturated_fat",
        "carbohydrates",
        "sugars",
        "fiber",
        "proteins",
        "salt",
        "sodium",
        # Supported mass micronutrients
        "added_sugars",
        "alpha_linolenic_acid",
        "arachidonic_acid",
        "beta_carotene",
        "bicarbonate",
        "biotin",
        "butyric_acid",
        "caffeine",
        "calcium",
        "capric_acid",
        "caproic_acid",
        "caprylic_acid",
        "carnitine",
        "chloride",
        "cholesterol",
        "choline",
        "chromium",
        "collagen",
        "copper",
        "creatine",
        "docosahexaenoic_acid",
        "eicosapentaenoic_acid",
        "erythritol",
        "fluoride",
        "folate",
        "folic_acid",
        "fructose",
        "glucose",
        "insoluble_fiber",
        "iodine",
        "iron",
        "lactose",
        "lauric_acid",
        "linoleic_acid",
        "magnesium",
        "maltodextrins",
        "maltose",
        "manganese",
        "molybdenum",
        "monounsaturated_fat",
        "myristic_acid",
        "nitrate",
        "nucleotides",
        "oleic_acid",
        "omega_3_fat",
        "omega_6_fat",
        "omega_9_fat",
        "palmitic_acid",
        "pantothenic_acid",
        "phosphorus",
        "phytosterols",
        "polyols",
        "polyunsaturated_fat",
        "potassium",
        "selenium",
        "silica",
        "soluble_fiber",
        "starch",
        "stearic_acid",
        "sucrose",
        "sulphate",
        "taurine",
        "trans_fat",
        "vitamin_a",
        "vitamin_b1",
        "vitamin_b12",
        "vitamin_b2",
        "vitamin_b6",
        "vitamin_b9",
        "vitamin_c",
        "vitamin_d",
        "vitamin_e",
        "vitamin_k",
        "vitamin_pp",
        "zinc",
        # Non-mass OFF nutrients
        "alcohol",
        "cocoa",
        "collagen_meat_protein_ratio",
        "fruits_vegetables_legumes_estimate",
        "fruits_vegetables_nuts_estimate",
        "glycemic_index",
        "ph",
    }
)
ALLOWED_NUTRITION_BASES: frozenset[str] = frozenset({"100g", "100ml", "serving"})


def _freeze_canonical_dict(mapping: Mapping[Any, Any]) -> dict[str, Any]:
    frozen: dict[str, Any] = {}
    for k, v in mapping.items():
        if type(k) is not str:
            raise ScoringSerializationError(
                f"Unsupported mapping key type in frozen canonical field: "
                f"{type(k).__module__}.{type(k).__qualname__}"
            )
        frozen[k] = _freeze_canonical_value(v)
    return frozen


def _freeze_canonical_mapping(value: Any, *, field_name: str) -> MappingProxyType[str, Any]:
    """Validate and deeply freeze an already-encoded canonical mapping field."""
    if not isinstance(value, Mapping):
        raise ScoringSerializationError(
            f"{field_name} must be a Mapping, got "
            f"{type(value).__module__}.{type(value).__qualname__}"
        )
    return MappingProxyType(_freeze_canonical_dict(value))


def _freeze_canonical_value(value: Any) -> Any:
    """Validate and recursively freeze already-encoded canonical values.

    Only called on already-encoded canonical structures (never on raw caller objects
    before `_encode_raw_product_field`) so hashing remains byte-for-byte identical.
    """
    if value is None or type(value) in (bool, int, str):
        return value
    if isinstance(value, Mapping):
        return MappingProxyType(_freeze_canonical_dict(value))
    if type(value) in (list, tuple):
        return tuple(_freeze_canonical_value(item) for item in value)
    raise ScoringSerializationError(
        f"Unsupported canonical value type in frozen ScoringInput field: "
        f"{type(value).__module__}.{type(value).__qualname__}"
    )


class TagSourceClass(StrEnum):
    """Normalized category provenance classification from OFF tags_sources.categories."""

    ACCEPTED_USER = "accepted_user"
    ACCEPTED_PACKAGER = "accepted_packager"
    ACCEPTED_PROPERTY = "accepted_property"
    INFERRED_PACKAGING = "inferred_packaging"
    INFERRED_RULES = "inferred_rules"
    INFERRED_ML = "inferred_ml"
    UNATTRIBUTED = "unattributed"
    UNKNOWN_SOURCE = "unknown_source"
    MALFORMED_TAGS_SOURCES = "malformed_tags_sources"


ScoringProfile = Literal["general_solid_foods_100g", "non_dairy_beverages_100ml"]
ActiveBasis = Literal["100g", "100ml"]
GradeBand = Literal["A", "B", "C", "D", "E"]
SugarBasis = Literal["added_sugars"]
CategoryTagsState = Literal["valid", "missing", "malformed", "not_evaluated"]
TagsSourcesState = Literal["present", "absent", "malformed", "not_evaluated"]
CategoryProvenance = Literal[
    "attributed_accepted",
    "attributed_inferred_only",
    "attributed_unknown_source",
    "unattributed",
    "malformed",
    "not_evaluated",
]
WithholdingReason = Literal[
    "unsupported_product_type",
    "unsupported_source_schema_version",
    "malformed_categories_tags",
    "missing_categories_tags",
    "missing_or_invalid_nutriments",
    "out_of_profile_coverage",
    "ambiguous_category",
    "invalid_or_conflicting_required_nutrient",
    "not_applicable_required_nutrient",
    "conflicting_or_invalid_total_sugars",
    "invalid_or_conflicting_positive_nutrient",
    "not_applicable_positive_nutrient",
    "ineligible_value_origin",
    "mismatched_nutrient_basis",
    "unsupported_nutrient_unit",
    "ineligible_numeric_value",
    "ineligible_derived_nutrient",
    "missing_required_negative_nutrient",
    "missing_or_ineligible_added_sugars",
    "added_sugars_exceeds_total_sugars",
    "withheld_insufficient_positive_data",
]
WithholdingReasonV1_1 = Literal[
    "unsupported_product_type",
    "unsupported_source_schema_version",
    "malformed_categories_tags",
    "missing_categories_tags",
    "missing_or_invalid_nutriments",
    "missing_or_invalid_v36_nutrition",
    "unsupported_nutrition_preparation",
    "out_of_profile_coverage",
    "ambiguous_category",
    "unknown_category_provenance_source",
    "invalid_or_conflicting_required_nutrient",
    "not_applicable_required_nutrient",
    "conflicting_or_invalid_total_sugars",
    "invalid_or_conflicting_positive_nutrient",
    "not_applicable_positive_nutrient",
    "ineligible_value_origin",
    "mismatched_nutrient_basis",
    "unsupported_nutrient_unit",
    "ineligible_numeric_value",
    "ineligible_derived_nutrient",
    "missing_required_negative_nutrient",
    "missing_or_ineligible_added_sugars",
    "added_sugars_exceeds_total_sugars",
    "withheld_insufficient_positive_data",
]
InputCompletenessStage = Literal[
    "withheld_gate1",
    "withheld_gate2",
    "withheld_gate3",
    "evaluated_gate4_or_5",
]
Gate1SubstageStopped = Literal[
    "none",
    "product_type",
    "schema_version",
    "categories_tags_malformed",
    "categories_tags_missing",
    "nutrition_container",
    "nutrition_preparation",
]
TagsSourcesStateV1_1 = Literal[
    "present",
    "absent",
    "null",
    "malformed",
    "partial_for_exclusions",
    "not_evaluated",
]
CategoryProvenanceV1_1 = Literal[
    "attributed_accepted",
    "attributed_non_allowlisted",
    "attributed_unknown_source",
    "unattributed_or_empty",
    "malformed",
    "not_evaluated",
]


class ScoringSerializationError(ValueError):
    """Raised when canonical hash serialization encounters an unsupported type or key."""


class ScoringObservationIntegrityError(ValueError):
    """Raised when v3.6 observation metadata or obs-v2 hashes fail pre-gate integrity."""


class UnsupportedScoringSourceError(ValueError):
    """Raised when source_api_version is unsupported or incompatible with requested engine."""


@dataclass(frozen=True, slots=True)
class UpstreamDerivationSnapshot:
    """Canonical upstream nutrient provenance for derived scoring inputs."""

    upstream_present: bool
    upstream_nutrient_key: str | None
    upstream_value: Any
    upstream_unit: str | None
    upstream_basis: str | None
    upstream_data_state: str | None
    upstream_value_origin: str | None
    upstream_derivation_note: str | None
    upstream_derivation_rule_version: Literal["m1c-v1"] | None


@dataclass(frozen=True, slots=True)
class ScoringNutrientSnapshot:
    """Canonical per-nutrient input snapshot on active_basis."""

    nutrient_key: str
    row_present: bool
    value: Any
    unit: str | None
    basis: str
    data_state: str | None
    value_origin: str | None
    derivation_note: str | None
    derivation_rule_version: Literal["m1c-v1"] | None
    upstream: UpstreamDerivationSnapshot | None


@dataclass(frozen=True, slots=True)
class ScoringDuplicateRowSnapshot:
    """Immutable 8-field snapshot for Gate 1(v-b) duplicate or unsupported-slot rows."""

    nutrient_key: Any
    basis: Any
    value: Any
    unit: Any
    data_state: Any
    value_origin: Any
    derivation_note: Any
    derivation_rule_version: Literal["m1c-v1"] | None


@dataclass(frozen=True, slots=True)
class ScoringInput:
    """Canonical 21-key scoring input snapshot for deterministic hashing and evaluation."""

    engine_version: str
    derivation_rule_version: str
    category_routing_rule_version: str
    taxonomy_hash: str
    tag_source_classification_rule_version: str
    tag_source_rule_hash: str
    basis: ActiveBasis | None
    categories_tags_state: CategoryTagsState
    category_provenance: CategoryProvenance
    duplicate_nutrition_rows: tuple[ScoringDuplicateRowSnapshot, ...]
    normalized_categories_tags: tuple[str, ...]
    profile: ScoringProfile | None
    raw_nutriments_state: str
    raw_product_type: Mapping[str, Any]
    raw_schema_version: Mapping[str, Any]
    source_api_version: str
    source_schema_version: int | None
    sugar_basis: SugarBasis | None
    tags_sources_canonical: Mapping[str, tuple[str, ...]]
    tags_sources_state: TagsSourcesState
    nutrients: tuple[ScoringNutrientSnapshot, ...]

    def __post_init__(self) -> None:
        object.__setattr__(
            self,
            "raw_product_type",
            _freeze_canonical_mapping(self.raw_product_type, field_name="raw_product_type"),
        )
        object.__setattr__(
            self,
            "raw_schema_version",
            _freeze_canonical_mapping(self.raw_schema_version, field_name="raw_schema_version"),
        )
        object.__setattr__(
            self,
            "tags_sources_canonical",
            _freeze_canonical_mapping(
                self.tags_sources_canonical, field_name="tags_sources_canonical"
            ),
        )


@dataclass(frozen=True, slots=True)
class ScoringInputV1_1:
    """Canonical unified Stage 3B v1.1.0 scoring input snapshot for OFF v3.6."""

    input_schema_version: str
    engine_version: str
    source_api_version: str
    derivation_rule_version: str
    category_routing_rule_version: str
    taxonomy_hash: str
    tag_source_classification_rule_version: str
    tag_source_rule_hash: str
    input_completeness_stage: InputCompletenessStage
    gate1_substage_stopped: Gate1SubstageStopped
    raw_product_type: Mapping[str, Any]
    raw_schema_version: Mapping[str, Any]
    source_schema_version: int | None
    categories_tags_state: CategoryTagsState
    raw_categories_tags_snapshot: Any
    normalized_categories_tags: tuple[str, ...]
    raw_v36_nutrition_state: str
    raw_aggregated_preparation: Mapping[str, Any] | str
    observation_hash_version: Literal["obs-v2"] | None
    observation_set_hash: str | None
    tags_sources_state: TagsSourcesStateV1_1
    tags_sources_canonical: Mapping[str, tuple[str, ...]]
    tags_sources_error_detail: str | None
    category_provenance: CategoryProvenanceV1_1
    profile: ScoringProfile | None
    basis: ActiveBasis | None
    sugar_basis: SugarBasis | None
    nutrients: tuple[ScoringNutrientSnapshot, ...]

    def __post_init__(self) -> None:
        object.__setattr__(
            self,
            "raw_product_type",
            _freeze_canonical_mapping(self.raw_product_type, field_name="raw_product_type"),
        )
        object.__setattr__(
            self,
            "raw_schema_version",
            _freeze_canonical_mapping(self.raw_schema_version, field_name="raw_schema_version"),
        )
        object.__setattr__(
            self,
            "raw_categories_tags_snapshot",
            _freeze_canonical_value(self.raw_categories_tags_snapshot),
        )
        if isinstance(self.raw_aggregated_preparation, Mapping):
            object.__setattr__(
                self,
                "raw_aggregated_preparation",
                _freeze_canonical_mapping(
                    self.raw_aggregated_preparation,
                    field_name="raw_aggregated_preparation",
                ),
            )
        elif self.raw_aggregated_preparation != "not_evaluated":
            raise ScoringSerializationError(
                "raw_aggregated_preparation must be a Mapping or 'not_evaluated'."
            )
        object.__setattr__(
            self,
            "tags_sources_canonical",
            _freeze_canonical_mapping(
                self.tags_sources_canonical, field_name="tags_sources_canonical"
            ),
        )


@dataclass(frozen=True, slots=True)
class ScoringResult:
    """Deterministic output of OWL's Nest Nutrition Scoring Engine."""

    engine_version: str
    input_hash: str
    scoreable: bool
    profile: ScoringProfile | None
    basis: ActiveBasis | None
    sugar_basis: SugarBasis | None
    is_interval: bool
    score: Decimal | None
    score_min: Decimal | None
    score_max: Decimal | None
    grade: GradeBand | None
    grade_min: GradeBand | None
    grade_max: GradeBand | None
    withholding_reason: WithholdingReason | WithholdingReasonV1_1 | None
    missing_inputs: tuple[str, ...]
    warnings: tuple[str, ...]
    negative_points: int | None
    positive_points_min: int | None
    positive_points_max: int | None
    protein_capped: bool
    policy_status: RegistryEntryStatus | None = None


# ---------------------------------------------------------------------------
# Phase 1 + Phase 2A additive v2.0.0 domain contracts (unwired from M1/v1.x)
# ---------------------------------------------------------------------------

ENGINE_VERSION_V2 = "v2.0.0"
INPUT_SCHEMA_VERSION_V2 = "scoring-input-v2.0.0"
CLASSIFIER_RULE_VERSION_V2 = "v2.0.0"
CATEGORY_REGISTRY_VERSION_V2 = "v2.0.0"
PROFILE_REGISTRY_VERSION_V2 = "v2.0.0"
CATEGORY_ROUTING_RULE_VERSION_V2 = "v2.0.0"
TAG_SOURCE_CLASSIFICATION_RULE_VERSION_V2 = "v2.0.0"

ProductDomain = Literal[
    "human_edible",
    "animal_pet_food",
    "non_food",
    "uncertain_unclassified",
]
RegistryEntryStatus = Literal[
    "draft",
    "scientific_review",
    "policy_excluded",
    "provisional_launch",
    "approved",
    "deprecated",
]
SugarBasisV2 = Literal[
    "added_sugars",
    "bounded_total_sugars_interval",
    "water_zero_declared",
]
ServingScalingStatusV2 = Literal[
    "not_needed",
    "scaled_from_input_set",
    "blocked_unit_mismatch",
    "blocked_conflict",
    "blocked_no_eligible_input_set",
]
InputCompletenessStageV2 = Literal[
    "withheld_gate0",
    "withheld_gate1",
    "withheld_gate2",
    "withheld_gate3",
    "evaluated_gate4_or_5",
]
WithholdingReasonV2 = Literal[
    "animal_pet_food",
    "non_food_product",
    "conflicting_product_classification",
    "insufficient_classification_evidence",
    "unsupported_product_type",
    "unsupported_source_schema_version",
    "malformed_categories_tags",
    "missing_categories_tags",
    "missing_or_invalid_v36_nutrition",
    "unsupported_nutrition_preparation",
    "excluded_human_category",
    "out_of_profile_coverage",
    "category_pending_scientific_review",
    "unsupported_category",
    "ambiguous_category",
    "unknown_category_provenance_source",
    "missing_required_basis_nutrition",
    "invalid_or_conflicting_required_nutrient",
    "not_applicable_required_nutrient",
    "conflicting_or_invalid_total_sugars",
    "invalid_or_conflicting_positive_nutrient",
    "not_applicable_positive_nutrient",
    "ineligible_value_origin",
    "mismatched_nutrient_basis",
    "unsupported_nutrient_unit",
    "ineligible_numeric_value",
    "ineligible_derived_nutrient",
    "missing_required_negative_nutrient",
    "missing_or_ineligible_added_sugars",
    "added_sugars_exceeds_total_sugars",
    "non_nutritive_sweeteners_not_scored",
    "withheld_insufficient_positive_data",
    "withheld_uncertainty_interval_too_wide",
]


@dataclass(frozen=True, slots=True)
class ClassificationSignal:
    """Single deterministic evidence signal captured during Gate 0 domain classification."""

    source_layer: str
    field: str
    raw_value: str
    mapped_domain: ProductDomain
    weight: str


@dataclass(frozen=True, slots=True)
class ProductClassificationSnapshot:
    """Immutable Gate 0 classification snapshot hashed into ScoringInputV2."""

    domain: ProductDomain
    eligibility: Literal["eligible_for_profile_routing", "withheld"]
    reason_code: str
    conflict_detected: bool
    specific_food_tags: tuple[str, ...]
    broad_only_tags: tuple[str, ...]
    veto_tags: tuple[str, ...]
    evidence_signals: tuple[ClassificationSignal, ...]
    classifier_version: str
    classifier_rule_hash: str


@dataclass(frozen=True, slots=True)
class ScoringInputV2:
    """Canonical v2.0.0 scoring input snapshot for Gate 0-5 evaluation & input_hash."""

    input_schema_version: str
    engine_version: str
    source_api_version: str
    derivation_rule_version: str
    category_routing_rule_version: str
    classifier_rule_version: str
    classifier_rule_hash: str
    registry_version: str
    registry_hash: str
    profile_registry_hash: str
    tag_source_classification_rule_version: str
    input_completeness_stage: InputCompletenessStageV2
    gate1_substage_stopped: Gate1SubstageStopped
    classification: ProductClassificationSnapshot
    raw_product_type: Mapping[str, Any]
    raw_schema_version: Mapping[str, Any]
    source_schema_version: int | None
    categories_tags_state: CategoryTagsState
    raw_categories_tags_snapshot: Any
    normalized_categories_tags: tuple[str, ...]
    raw_v36_nutrition_state: str
    raw_aggregated_preparation: Mapping[str, Any] | str
    observation_hash_version: Literal["obs-v2"] | None
    observation_set_hash: str | None
    tags_sources_state: TagsSourcesStateV1_1
    tags_sources_canonical: Mapping[str, tuple[str, ...]]
    tags_sources_error_detail: str | None
    category_provenance: CategoryProvenanceV1_1
    category_id: str | None
    category_status: RegistryEntryStatus | None
    profile: str | None
    basis: ActiveBasis | None
    sugar_basis: SugarBasisV2 | None
    serving_scaling_status: ServingScalingStatusV2
    nutrients: tuple[ScoringNutrientSnapshot, ...]
    normalized_additives_tags: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        object.__setattr__(
            self,
            "raw_product_type",
            _freeze_canonical_mapping(self.raw_product_type, field_name="raw_product_type"),
        )
        object.__setattr__(
            self,
            "raw_schema_version",
            _freeze_canonical_mapping(self.raw_schema_version, field_name="raw_schema_version"),
        )
        object.__setattr__(
            self,
            "raw_categories_tags_snapshot",
            _freeze_canonical_value(self.raw_categories_tags_snapshot),
        )
        if isinstance(self.raw_aggregated_preparation, Mapping):
            object.__setattr__(
                self,
                "raw_aggregated_preparation",
                _freeze_canonical_mapping(
                    self.raw_aggregated_preparation,
                    field_name="raw_aggregated_preparation",
                ),
            )
        elif self.raw_aggregated_preparation != "not_evaluated":
            raise ScoringSerializationError(
                "raw_aggregated_preparation must be a Mapping or 'not_evaluated'."
            )
        object.__setattr__(
            self,
            "tags_sources_canonical",
            _freeze_canonical_mapping(
                self.tags_sources_canonical, field_name="tags_sources_canonical"
            ),
        )


@dataclass(frozen=True, slots=True)
class ScoringResultV2:
    """Deterministic v2.0.0 output carrying Gate 0 classification & registry metadata."""

    engine_version: str
    input_hash: str
    classification_domain: ProductDomain
    category_id: str | None
    registry_hash: str
    classifier_rule_hash: str
    scoreable: bool
    profile: str | None
    basis: ActiveBasis | None
    sugar_basis: SugarBasisV2 | None
    is_interval: bool
    score: Decimal | None
    score_min: Decimal | None
    score_max: Decimal | None
    grade: GradeBand | None
    grade_min: GradeBand | None
    grade_max: GradeBand | None
    withholding_reason: WithholdingReasonV2 | None
    missing_inputs: tuple[str, ...]
    warnings: tuple[str, ...]
    negative_points: int | None
    positive_points_min: int | None
    positive_points_max: int | None
    protein_capped: bool
    policy_status: RegistryEntryStatus | None = None


ENGINE_VERSION_V3 = "v3.0.0"
INPUT_SCHEMA_VERSION_V3 = "scoring-input-v3.0.0"
CATEGORY_ROUTING_RULE_VERSION_V3 = "v3.0.0"
PROFILE_REGISTRY_VERSION_V3 = "v3.0.0-provisional-launch"
CATEGORY_REGISTRY_VERSION_V3 = "v3.0.0-provisional-launch"
CLASSIFIER_RULE_VERSION_V3 = "v3.0.0"

PROFILE_IDENTIFIER_REGEX_V3 = re.compile(r"^[a-z0-9_]{3,64}$")

EngineFamilyV3 = Literal[
    "solid_core",
    "dairy_plant_milk",
    "cheese",
    "fats_nuts_seeds",
    "protein_mains",
    "beverage",
    "prepared_composite",
    "sweetener_ref",
]

ScoreabilityTierV3 = Literal[
    "reliable",
    "partial",
    "insufficient",
]

TRACKED_NUTRIENT_KEYS_V3: tuple[str, ...] = (
    "added_sugars",
    "alcohol",
    "calcium",
    "carbohydrates",
    "cocoa",
    "energy_kcal",
    "energy_kj",
    "fat",
    "fiber",
    "fruits_vegetables_legumes_estimate",
    "fruits_vegetables_nuts_estimate",
    "lactose",
    "monounsaturated_fat",
    "polyols",
    "polyunsaturated_fat",
    "proteins",
    "saturated_fat",
    "sodium",
    "sugars",
    "trans_fat",
)

SugarBasisV3 = Literal[
    "added_sugars",
    "total_sugars_fallback",
    "total_sugars_free_sugars",
    "intrinsic_fruit_sugars",
    "bounded_total_sugars_interval",
    "water_zero_declared",
]

DimensionEvidenceStatus = Literal[
    "direct_label",
    "derived_from_label",
    "proxy_substituted",
    "missing",
    "excluded_unreliable",
    "rejected_conflicting",
]

CoverageTierV3 = Literal[
    "complete_direct",
    "proxy_complete",
    "high_partial",
    "moderate_partial",
    "insufficient",
]

WithholdingReasonV3 = Literal[
    "animal_pet_food",
    "non_food_product",
    "conflicting_product_classification",
    "insufficient_classification_evidence",
    "unsupported_product_type",
    "unsupported_source_schema_version",
    "malformed_categories_tags",
    "missing_categories_tags",
    "missing_or_invalid_v36_nutrition",
    "unsupported_nutrition_preparation",
    "excluded_human_category",
    "out_of_profile_coverage",
    "category_pending_scientific_review",
    "unsupported_category",
    "ambiguous_category",
    "unknown_category_provenance_source",
    "missing_required_basis_nutrition",
    "invalid_or_conflicting_required_nutrient",
    "conflicting_nutrition_data",
    "invalid_nutrient_value",
    "not_applicable_required_nutrient",
    "conflicting_or_invalid_total_sugars",
    "invalid_or_conflicting_positive_nutrient",
    "not_applicable_positive_nutrient",
    "ineligible_value_origin",
    "mismatched_nutrient_basis",
    "unsupported_nutrient_unit",
    "ineligible_numeric_value",
    "ineligible_derived_nutrient",
    "missing_required_negative_nutrient",
    "missing_mandatory_category_nutrient",
    "insufficient_available_nutrients",
    "no_verified_nutrition_facts",
    "only_estimated_nutrition_available",
    "missing_or_ineligible_added_sugars",
    "added_sugars_exceeds_total_sugars",
    "non_nutritive_sweeteners_not_scored",
    "withheld_insufficient_positive_data",
    "withheld_uncertainty_interval_too_wide",
]

SCORED_DIMENSION_KEYS_V3: tuple[str, ...] = (
    "energy",
    "saturated_fat",
    "sugars_metric",
    "sodium",
    "fiber",
    "proteins",
)


@dataclass(frozen=True, slots=True)
class DimensionEvidenceSnapshot:
    """Explicit per-dimension provenance and availability status for v3.0.0 scoring."""

    dimension_key: str
    status: DimensionEvidenceStatus
    source_nutrient_key: str | None
    detail: str | None = None


@dataclass(frozen=True, slots=True)
class ScoringInputV3:
    """Canonical v3.0.0 available-data scoring input snapshot & deterministic hash payload."""

    input_schema_version: str
    engine_version: str
    source_api_version: str
    derivation_rule_version: str
    category_routing_rule_version: str
    classifier_rule_version: str
    classifier_rule_hash: str
    registry_version: str
    registry_hash: str
    profile_registry_hash: str
    tag_source_classification_rule_version: str
    input_completeness_stage: InputCompletenessStageV2
    gate1_substage_stopped: Gate1SubstageStopped
    classification: ProductClassificationSnapshot
    raw_product_type: Mapping[str, Any]
    raw_schema_version: Mapping[str, Any]
    source_schema_version: int | None
    categories_tags_state: CategoryTagsState
    raw_categories_tags_snapshot: Any
    normalized_categories_tags: tuple[str, ...]
    raw_nutrition_container_state: str
    raw_aggregated_preparation: Mapping[str, Any] | str
    observation_hash_version: Literal["obs-v2"] | None
    observation_set_hash: str | None
    tags_sources_state: TagsSourcesStateV1_1
    tags_sources_canonical: Mapping[str, tuple[str, ...]]
    tags_sources_error_detail: str | None
    category_provenance: CategoryProvenanceV1_1
    category_id: str | None
    category_status: RegistryEntryStatus | None
    profile: str | None
    basis: ActiveBasis | None
    sugar_basis: SugarBasisV3 | None
    serving_scaling_status: ServingScalingStatusV2
    nutrients: tuple[ScoringNutrientSnapshot, ...]
    dimension_evidence: tuple[DimensionEvidenceSnapshot, ...]
    engine_family: EngineFamilyV3 | None = None
    normalized_additives_tags: tuple[str, ...] = ()
    macro_energy_conflict_detail: str | None = None
    has_unreliable_estimate_only_nutrition: bool = False
    has_any_v36_nutrition_entries: bool = False
    has_verified_plain_dairy_ingredients: bool = False
    has_disqualifying_sweetened_dairy_ingredients: bool = False

    def __post_init__(self) -> None:
        if self.profile is not None and not PROFILE_IDENTIFIER_REGEX_V3.fullmatch(self.profile):
            raise ScoringSerializationError(f"Invalid governed v3 profile id: {self.profile!r}")
        object.__setattr__(
            self,
            "raw_product_type",
            _freeze_canonical_mapping(self.raw_product_type, field_name="raw_product_type"),
        )
        object.__setattr__(
            self,
            "raw_schema_version",
            _freeze_canonical_mapping(self.raw_schema_version, field_name="raw_schema_version"),
        )
        object.__setattr__(
            self,
            "raw_categories_tags_snapshot",
            _freeze_canonical_value(self.raw_categories_tags_snapshot),
        )
        if isinstance(self.raw_aggregated_preparation, Mapping):
            object.__setattr__(
                self,
                "raw_aggregated_preparation",
                _freeze_canonical_mapping(
                    self.raw_aggregated_preparation,
                    field_name="raw_aggregated_preparation",
                ),
            )
        elif self.raw_aggregated_preparation != "not_evaluated":
            raise ScoringSerializationError(
                "raw_aggregated_preparation must be a Mapping or 'not_evaluated'."
            )
        object.__setattr__(
            self,
            "tags_sources_canonical",
            _freeze_canonical_mapping(
                self.tags_sources_canonical, field_name="tags_sources_canonical"
            ),
        )


@dataclass(frozen=True, slots=True)
class ScoringResultV3:
    """Deterministic v3.0.0 output carrying available-data coverage, bounds, and explanations."""

    engine_version: str
    input_hash: str
    classification_domain: ProductDomain
    category_id: str | None
    registry_hash: str
    classifier_rule_hash: str
    scoreable: bool
    profile: str | None
    basis: ActiveBasis | None
    sugar_basis: SugarBasisV3 | None
    is_interval: bool
    score: Decimal | None
    score_min: Decimal | None
    score_max: Decimal | None
    grade: GradeBand | None
    grade_min: GradeBand | None
    grade_max: GradeBand | None
    withholding_reason: WithholdingReasonV3 | None
    missing_inputs: tuple[str, ...]
    warnings: tuple[str, ...]
    negative_points: int | None
    positive_points_min: int | None
    positive_points_max: int | None
    protein_capped: bool
    policy_status: RegistryEntryStatus | None = None
    engine_family: EngineFamilyV3 | None = None
    scoreability_tier: ScoreabilityTierV3 = "insufficient"
    direct_coverage_percent: Decimal | None = None
    effective_coverage_percent: Decimal | None = None
    coverage_tier: CoverageTierV3 | None = None
    available_dimensions_count: int = 0
    total_dimensions_count: int = 6
    dimension_breakdown: Mapping[str, DimensionEvidenceStatus] = field(
        default_factory=lambda: MappingProxyType({})
    )
    score_floor: Decimal | None = None
    score_ceiling: Decimal | None = None
    explanation_summary: str = ""

    def __post_init__(self) -> None:
        if self.profile is not None and not PROFILE_IDENTIFIER_REGEX_V3.fullmatch(self.profile):
            raise ScoringSerializationError(f"Invalid governed v3 profile id: {self.profile!r}")
        object.__setattr__(
            self,
            "dimension_breakdown",
            MappingProxyType(dict(self.dimension_breakdown)),
        )
