/**
 * Public OWL's Nest API v1 TypeScript contracts + Mobile Interest Personalization types.
 * Mirrors backend Pydantic schemas identically (Decimal values are string | null).
 */

export type DecimalString = string;

export type BarcodeFormat = "EAN_8" | "UPC_A" | "EAN_13" | "GTIN_14";

export type NutritionBasis = "100g" | "100ml" | "serving";

export type NutritionDataState =
  | "known"
  | "unknown"
  | "not_declared"
  | "not_applicable"
  | "invalid"
  | "conflicting";

export type NutritionValueOrigin = "declared" | "inferred" | "derived" | "none";

export type IngredientParseStatus =
  | "parsed"
  | "raw_only"
  | "unknown"
  | "not_declared"
  | "unparseable";

export type AllergenStatus = "contains" | "may_contain" | "free_from" | "unknown";

export type AllergenSource = "declared" | "inferred" | "off_tag";

export type SourceRecordStatus =
  | "active"
  | "invalidated_not_found"
  | "invalidated_non_food";

export type SourceRefreshStatus =
  | "in_progress"
  | "success"
  | "failed_timeout"
  | "failed_rate_limit"
  | "failed_upstream"
  | "failed_malformed"
  | "not_found"
  | "non_food";

export type ScoringEngineVersion = "v1.0.0" | "v1.1.0" | "v2.0.0" | "v3.0.0";

export type ScoringProfile = string;

export type EngineFamily =
  | "solid_core"
  | "dairy_plant_milk"
  | "cheese"
  | "fats_nuts_seeds"
  | "protein_mains"
  | "beverage"
  | "prepared_composite"
  | "sweetener_ref";

export type ScoreabilityTier = "reliable" | "partial" | "insufficient";

export type CoverageTier =
  | "complete_direct"
  | "proxy_complete"
  | "high_partial"
  | "moderate_partial"
  | "insufficient";

export type ScoringBasis = "100g" | "100ml";

export type SugarBasis =
  | "added_sugars"
  | "total_sugars_fallback"
  | "total_sugars_free_sugars"
  | "intrinsic_fruit_sugars"
  | "bounded_total_sugars_interval"
  | "water_zero_declared";

export type ClassificationDomain =
  | "human_edible"
  | "animal_pet_food"
  | "non_food"
  | "uncertain_unclassified";

export type PolicyStatus =
  | "draft"
  | "scientific_review"
  | "policy_excluded"
  | "provisional_launch"
  | "approved"
  | "deprecated";

export type GradeBand = "A" | "B" | "C" | "D" | "E";

export type EvaluationPathway = "deterministic" | "ai_assisted";

export type CategoryEvidenceField =
  | "product_name"
  | "generic_name"
  | "ingredients_text"
  | "categories_tags"
  | "tags_sources_tags";

export interface CategoryEvidenceCitationResponse {
  field: CategoryEvidenceField;
  quote: string;
}

export interface ProductScoringResponse {
  engine_version: ScoringEngineVersion;
  scoreable: boolean;
  profile: ScoringProfile | null;
  engine_family?: EngineFamily | null;
  scoreability_tier?: ScoreabilityTier | null;
  profile_label?: string | null;
  basis: ScoringBasis | null;
  sugar_basis: SugarBasis | null;
  is_interval: boolean;
  score: DecimalString | null;
  score_min: DecimalString | null;
  score_max: DecimalString | null;
  grade: GradeBand | null;
  grade_min: GradeBand | null;
  grade_max: GradeBand | null;
  withholding_reason: string | null;
  missing_inputs: string[];
  warnings: string[];
  negative_points: number | null;
  positive_points_min: number | null;
  positive_points_max: number | null;
  protein_capped: boolean;
  classification_domain?: ClassificationDomain | null;
  category_id?: string | null;
  policy_status?: PolicyStatus | null;
  direct_coverage_percent?: DecimalString | null;
  effective_coverage_percent?: DecimalString | null;
  coverage_tier?: CoverageTier | null;
  available_dimensions_count?: number | null;
  total_dimensions_count?: number | null;
  dimension_breakdown?: Record<string, string>;
  score_floor?: DecimalString | null;
  score_ceiling?: DecimalString | null;
  explanation_summary?: string | null;
  evaluation_pathway?: EvaluationPathway;
  ai_methodology_version?: string | null;
  category_resolution_explanation?: string | null;
  category_evidence_citations?: CategoryEvidenceCitationResponse[];
  computed_at: string;
  disclaimer: string;
}

export type LookupCacheStatus =
  | "fresh_hit"
  | "cache_miss_fetched"
  | "refreshed"
  | "stale_fallback";

export interface ProductIdentityResponse {
  name: string | null;
  brand: string | null;
  generic_name: string | null;
  quantity_text: string | null;
  serving_size_text: string | null;
  serving_quantity: DecimalString | null;
  serving_quantity_unit: string | null;
  image_url: string | null;
  image_thumb_url: string | null;
  primary_lang: string | null;
  countries_tags: string[];
  languages_tags: string[];
  categories_tags?: string[];
}

export interface NutritionValueResponse {
  nutrient_key: string;
  basis: NutritionBasis;
  value: DecimalString | null;
  reported_value: DecimalString | null;
  unit: string | null;
  data_state: NutritionDataState;
  value_origin: NutritionValueOrigin;
  source_name: string;
  raw_value_text: string | null;
  raw_unit: string | null;
  issue: string | null;
}

export interface ProductNutritionResponse {
  facts: NutritionValueResponse[];
  missing_fields: string[];
}

export interface IngredientNodeResponse {
  position: number;
  id: string | null;
  text: string | null;
  percent: DecimalString | null;
  percent_estimate: DecimalString | null;
  percent_min: DecimalString | null;
  percent_max: DecimalString | null;
  raw_percentages: Record<string, string>;
  vegan: string | null;
  vegetarian: string | null;
  from_palm_oil: string | null;
  quantity?: string | null;
  is_in_taxonomy?: boolean | null;
  sub_ingredients: IngredientNodeResponse[];
}

export interface ProductIngredientResponse {
  language: string;
  raw_text: string | null;
  parse_status: IngredientParseStatus;
  source_name: string;
  parsed_items: IngredientNodeResponse[] | null;
}

export interface AllergenItemResponse {
  allergen_tag: string;
  allergen_name: string;
  status: AllergenStatus;
  source: AllergenSource;
  raw_tag: string | null;
}

export interface AllergenConflictResponse {
  allergen_tag: string;
  allergen_name: string;
  statuses: AllergenStatus[];
  sources: AllergenSource[];
}

export interface ProductAllergensResponse {
  items: AllergenItemResponse[];
  conflicts: AllergenConflictResponse[];
}

export interface DataQualityResponse {
  source_completeness_score: DecimalString | null;
  source_completeness_origin: string | null;
  field_states: Record<string, string>;
  warnings: string[];
  errors: string[];
}

export interface ProvenanceResponse {
  source_name: string;
  source_api_version: string;
  source_product_id: string;
  source_schema_version: number | null;
  source_language: string | null;
  source_last_modified_at: string | null;
  retrieved_at: string;
  normalized_at: string;
  expires_at: string;
  source_status: SourceRecordStatus;
  last_refresh_status: SourceRefreshStatus;
  cache_status: LookupCacheStatus;
  freshness_warning: boolean;
  stale_reason: string | null;
  attribution: string;
  disclaimer: string;
}

export interface ProductResponse {
  gtin14: string;
  barcode: string;
  barcode_format: BarcodeFormat | null;
  product_type: "food";
  identity: ProductIdentityResponse;
  nutrition: ProductNutritionResponse;
  ingredients: ProductIngredientResponse[];
  allergens: ProductAllergensResponse;
  scoring: ProductScoringResponse | null;
  data_quality: DataQualityResponse;
  provenance: ProvenanceResponse;
}

export interface ErrorDetail {
  code: string;
  message: string;
  details: Record<string, unknown> | null;
}

export interface ErrorResponse {
  error: ErrorDetail;
}

export type ProductLookupErrorKind =
  | "invalid_barcode"
  | "not_found"
  | "non_food"
  | "http_rate_limited"
  | "local_rate_limited"
  | "upstream_rate_limited"
  | "upstream_timeout"
  | "upstream_unavailable"
  | "upstream_malformed"
  | "internal_error"
  | "network_error"
  | "malformed_response";

export type ProductLookupResult =
  | {
      ok: true;
      status: 200;
      product: ProductResponse;
    }
  | {
      ok: false;
      status: number | null;
      kind: ProductLookupErrorKind;
      error: ErrorDetail;
      retryAfterSeconds: number | null;
    };

export type UserInterestId =
  | "fitness_gym"
  | "foodie"
  | "health_conscious"
  | "caffeine_conscious";

export interface UserPreferences {
  onboardingCompleted: boolean;
  interests: UserInterestId[];
  updatedAt: string | null;
}

export interface PersonalizedInsight {
  id: string;
  categoryLabel: string;
  matchedInterest: UserInterestId | "balanced";
  title: string;
  valueText: string;
  detailText: string;
  tone: "normal" | "positive" | "warning" | "danger" | "muted";
}

export interface RecentScanEntry {
  barcode: string;
  name: string;
  brand: string | null;
  grade: GradeBand | null;
  score: string | null;
  scoreable: boolean | null;
  scannedAt: string;
}
