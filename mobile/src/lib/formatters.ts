/**
 * Pure presentation formatters for OWL's Nest Mobile.
 * Zero React/RN dependencies; enforces exact Decimal preservation ("0.0000" != null),
 * contaminated ingredient suppression, and full v1.x + v2.0.0 withholding coverage.
 */

import type {
  AllergenConflictResponse,
  AllergenItemResponse,
  AllergenSource,
  AllergenStatus,
  ClassificationDomain,
  DataQualityResponse,
  DecimalString,
  GradeBand,
  IngredientNodeResponse,
  IngredientParseStatus,
  NutritionBasis,
  NutritionDataState,
  NutritionValueOrigin,
  NutritionValueResponse,
  PolicyStatus,
  ProductAllergensResponse,
  ProductIngredientResponse,
  ProductNutritionResponse,
  ProductScoringResponse,
  ProvenanceResponse,
  ScoringEngineVersion,
  ScoringProfile,
  SugarBasis,
} from "./types";

const BASIS_ORDER: readonly NutritionBasis[] = ["100g", "100ml", "serving"];

const BASIS_LABELS: Readonly<Record<NutritionBasis, string>> = {
  "100g": "Per 100 g",
  "100ml": "Per 100 ml",
  serving: "Per serving",
};

const CORE_NUTRIENT_ORDER: readonly string[] = [
  "energy_kcal",
  "energy_kj",
  "fat",
  "saturated_fat",
  "carbohydrates",
  "sugars",
  "added_sugars",
  "fiber",
  "proteins",
  "salt",
  "sodium",
];

const NUTRIENT_LABELS: Readonly<Record<string, string>> = {
  energy_kcal: "Energy (kcal)",
  energy_kj: "Energy (kJ)",
  fat: "Fat",
  saturated_fat: "Saturated fat",
  carbohydrates: "Carbohydrates",
  sugars: "Sugars",
  added_sugars: "Added sugars",
  fiber: "Fiber",
  proteins: "Protein",
  salt: "Salt",
  sodium: "Sodium",
};

const ORIGIN_LABELS: Readonly<Record<NutritionValueOrigin, string>> = {
  declared: "Label-declared",
  inferred: "Crowdsourced (unverified)",
  derived: "Calculated",
  none: "Not provided",
};

const NUTRITION_STATE_LABELS: Readonly<Record<NutritionDataState, string>> = {
  known: "Reported",
  unknown: "Unknown",
  not_declared: "Not declared",
  not_applicable: "Not applicable",
  invalid: "Invalid source value",
  conflicting: "Conflicting source values",
};

const ALLERGEN_SOURCE_LABELS: Readonly<Record<AllergenSource, string>> = {
  declared: "Manufacturer declared",
  off_tag: "Open Food Facts tag",
  inferred: "Inferred from ingredients",
};

const ALLERGEN_STATUS_LABELS: Readonly<Record<AllergenStatus, string>> = {
  contains: "Contains",
  may_contain: "May contain traces",
  free_from: "Free from",
  unknown: "Unknown",
};

export interface GradeScaleBandSpec {
  grade: GradeBand;
  label: string;
  consumerLabel: string;
  rangeLabel: string;
  range10Label: string;
  min: number;
  max: number;
  arcStart: number;
  arcEnd: number;
  lightStrokeHex: string;
  darkStrokeHex: string;
}

export const GRADE_SCALE_BANDS_E_TO_A: readonly GradeScaleBandSpec[] = [
  {
    grade: "E",
    label: "0.0–1.9",
    consumerLabel: "Low rating",
    rangeLabel: "0–19.99",
    range10Label: "0.0–1.9",
    min: 0,
    max: 19.99,
    arcStart: 0,
    arcEnd: 19.3,
    lightStrokeHex: "#DC2626",
    darkStrokeHex: "#EF4444",
  },
  {
    grade: "D",
    label: "2.0–3.9",
    consumerLabel: "Below average",
    rangeLabel: "20–39.99",
    range10Label: "2.0–3.9",
    min: 20,
    max: 39.99,
    arcStart: 20.7,
    arcEnd: 39.3,
    lightStrokeHex: "#EA580C",
    darkStrokeHex: "#F97316",
  },
  {
    grade: "C",
    label: "4.0–5.9",
    consumerLabel: "Moderate profile",
    rangeLabel: "40–59.99",
    range10Label: "4.0–5.9",
    min: 40,
    max: 59.99,
    arcStart: 40.7,
    arcEnd: 59.3,
    lightStrokeHex: "#EAB308",
    darkStrokeHex: "#FACC15",
  },
  {
    grade: "B",
    label: "6.0–7.9",
    consumerLabel: "Balanced overall",
    rangeLabel: "60–79.99",
    range10Label: "6.0–7.9",
    min: 60,
    max: 79.99,
    arcStart: 60.7,
    arcEnd: 79.3,
    lightStrokeHex: "#2563EB",
    darkStrokeHex: "#3B82F6",
  },
  {
    grade: "A",
    label: "8.0–10.0",
    consumerLabel: "Strong nutrition",
    rangeLabel: "80–100",
    range10Label: "8.0–10.0",
    min: 80,
    max: 100,
    arcStart: 80.7,
    arcEnd: 100,
    lightStrokeHex: "#15803D",
    darkStrokeHex: "#22C55E",
  },
] as const;

export const SCORE_SCALE_BANDS_LOW_TO_HIGH = GRADE_SCALE_BANDS_E_TO_A;
export const GRADE_SCALE_BANDS_A_TO_E: readonly GradeScaleBandSpec[] = [
  ...GRADE_SCALE_BANDS_E_TO_A,
].reverse();
export const SCORE_SCALE_BANDS_HIGH_TO_LOW = GRADE_SCALE_BANDS_A_TO_E;

export const GRADE_SCALE_BY_BAND: Readonly<Record<GradeBand, GradeScaleBandSpec>> = {
  A: GRADE_SCALE_BANDS_E_TO_A[4],
  B: GRADE_SCALE_BANDS_E_TO_A[3],
  C: GRADE_SCALE_BANDS_E_TO_A[2],
  D: GRADE_SCALE_BANDS_E_TO_A[1],
  E: GRADE_SCALE_BANDS_E_TO_A[0],
};

export function formatScoreOutOf10(rawScore: string | null): string | null {
  if (rawScore === null) {
    return null;
  }
  const trimmed = rawScore.trim();
  if (!/^-?[0-9]+(?:\.[0-9]+)?$/.test(trimmed)) {
    return null;
  }
  const n = Number(trimmed);
  if (!Number.isFinite(n)) {
    return null;
  }
  const clamped = Math.min(10, Math.max(0, n / 10));
  return clamped.toFixed(1);
}

export interface FormattedNutritionRow {
  nutrientKey: string;
  label: string;
  basis: NutritionBasis;
  value: DecimalString | null;
  reportedValue: DecimalString | null;
  unit: string | null;
  dataState: NutritionDataState;
  stateLabel: string;
  valueOrigin: NutritionValueOrigin;
  originLabel: string;
  sourceName: string;
  rawValueText: string | null;
  rawUnit: string | null;
  rawSourceLabel: string | null;
  issue: string | null;
  issueLabel: string | null;
  isZero: boolean;
  isAvailable: boolean;
  isConflicting: boolean;
  isInvalid: boolean;
  isMissingOrUnavailable: boolean;
  unavailableLabel: string | null;
}

export interface NutritionBasisGroup {
  basis: NutritionBasis;
  basisLabel: string;
  rows: FormattedNutritionRow[];
  missingKeys: string[];
}

export interface FormattedAllergenItem {
  allergenTag: string;
  allergenName: string;
  status: AllergenStatus;
  statusLabel: string;
  source: AllergenSource;
  sourceLabel: string;
  rawTag: string | null;
  isUnknownFallback: boolean;
}

export interface FormattedAllergenConflict {
  allergenTag: string;
  allergenName: string;
  statuses: AllergenStatus[];
  statusLabels: string[];
  sources: AllergenSource[];
  sourceLabels: string[];
}

export interface FormattedAllergensSummary {
  contains: FormattedAllergenItem[];
  mayContain: FormattedAllergenItem[];
  freeFrom: FormattedAllergenItem[];
  unknown: FormattedAllergenItem[];
  conflicts: FormattedAllergenConflict[];
  hasUnknownFallback: boolean;
  hasAnyUnknown: boolean;
  hasDeclaredFreeFromItems: boolean;
  hasMissingTraceCoverage: boolean;
  hasInferredClaims: boolean;
  isSafeToTreatAsFreeFrom: boolean;
}

export interface FormattedIngredientNode {
  position: number;
  id: string | null;
  text: string | null;
  percent: DecimalString | null;
  percentEstimate: DecimalString | null;
  percentMin: DecimalString | null;
  percentMax: DecimalString | null;
  rawPercentages: Record<string, string>;
  vegan: string | null;
  vegetarian: string | null;
  fromPalmOil: string | null;
  quantity: string | null;
  isInTaxonomy: boolean | null;
  isUnallocatedZeroEstimate: boolean;
  hasPercentConflict: boolean;
  hasContradictorySiblingGroup: boolean;
  subIngredients: FormattedIngredientNode[];
}

export interface FormattedIngredientStatement {
  language: string;
  rawText: string | null;
  parseStatus: IngredientParseStatus;
  sourceName: string;
  hasStructuredTree: boolean;
  isRawOnly: boolean;
  isUnparseable: boolean;
  isUnknown: boolean;
  hasUnrecognizedNodes: boolean;
  hasContaminatedNodes: boolean;
  hasPercentContradiction: boolean;
  hasUnallocatedZeroEstimates: boolean;
  hasQualityWarnings: boolean;
  nodes: FormattedIngredientNode[];
}

export interface FormattedDataQualitySummary {
  sourceCompletenessScore: DecimalString | null;
  sourceCompletenessPercentLabel: string | null;
  sourceCompletenessOrigin: string | null;
  sourceCompletenessNotice: string;
  fieldStates: Record<string, string>;
  warnings: string[];
  errors: string[];
  hasIssues: boolean;
}

export interface FormattedProvenanceSummary {
  sourceName: string;
  sourceApiVersion: string;
  sourceProductId: string;
  cacheStatus: ProvenanceResponse["cache_status"];
  freshnessWarning: boolean;
  staleReason: string | null;
  staleMessage: string | null;
  sourceStatus: ProvenanceResponse["source_status"];
  lastRefreshStatus: ProvenanceResponse["last_refresh_status"];
  retrievedAt: string;
  normalizedAt: string;
  expiresAt: string;
  sourceLastModifiedAt: string | null;
  attribution: string;
  disclaimer: string;
}

export interface WithholdingReasonExplanation {
  code: string;
  title: string;
  description: string;
}

export const WITHHOLDING_REASON_EXPLANATIONS: Readonly<
  Record<string, WithholdingReasonExplanation>
> = {
  animal_pet_food: {
    code: "animal_pet_food",
    title: "Animal or pet food product",
    description:
      "Gate 0 classified this item as animal or pet food, so human nutrition grading is withheld.",
  },
  non_food_product: {
    code: "non_food_product",
    title: "Non-food product",
    description:
      "Gate 0 identified this record as non-food, so no human nutrition score applies.",
  },
  conflicting_product_classification: {
    code: "conflicting_product_classification",
    title: "Conflicting product classification signals",
    description:
      "Category or product-type evidence contained conflicting human-food and non-food/pet-food signals.",
  },
  insufficient_classification_evidence: {
    code: "insufficient_classification_evidence",
    title: "Insufficient category classification evidence",
    description:
      "Only broad root tags (such as Food) or incomplete product metadata were available; specific food category evidence is required.",
  },
  unsupported_product_type: {
    code: "unsupported_product_type",
    title: "Unsupported product type",
    description:
      "Only packaged food and beverage items are eligible for nutrition scoring.",
  },
  unsupported_source_schema_version: {
    code: "unsupported_source_schema_version",
    title: "Unsupported source schema version",
    description:
      "The upstream Open Food Facts record uses a schema version outside the pinned scoring contract.",
  },
  malformed_categories_tags: {
    code: "malformed_categories_tags",
    title: "Malformed category tags",
    description:
      "Category metadata on this source record was structurally malformed, so profile routing stopped fail-closed.",
  },
  missing_categories_tags: {
    code: "missing_categories_tags",
    title: "Missing product categories",
    description:
      "No normalized category tags were available to determine the nutrition scoring profile.",
  },
  missing_or_invalid_nutriments: {
    code: "missing_or_invalid_nutriments",
    title: "Missing or invalid legacy nutrition table",
    description:
      "The Open Food Facts v3 nutriments container was missing or malformed.",
  },
  missing_or_invalid_v36_nutrition: {
    code: "missing_or_invalid_v36_nutrition",
    title: "Missing or invalid aggregated nutrition data",
    description:
      "The Open Food Facts v3.6 record lacked a valid aggregated nutrition set required for scoring.",
  },
  unsupported_nutrition_preparation: {
    code: "unsupported_nutrition_preparation",
    title: "Unsupported nutrition preparation state",
    description:
      "Only nutrition reported 'as sold' is eligible; prepared or unsupported preparations are withheld.",
  },
  excluded_human_category: {
    code: "excluded_human_category",
    title: "Excluded nutrition category",
    description:
      "Human-edible categories requiring specialized clinical or policy rules (such as infant formula, medical foods, alcohol, single spices/salt, or meal kits) are withheld.",
  },
  category_pending_scientific_review: {
    code: "category_pending_scientific_review",
    title: "Category awaiting scientific review",
    description:
      "This food category is outside OWL's Wave-1 provisional launch profiles (for example, dairy, prepared meals, meats, fats/sweets, or sauces/seasonings).",
  },
  unsupported_category: {
    code: "unsupported_category",
    title: "Unsupported food category",
    description:
      "The item's verified category tags do not map to an active OWL provisional launch nutrition profile.",
  },
  missing_required_basis_nutrition: {
    code: "missing_required_basis_nutrition",
    title: "Missing active-basis nutrition data",
    description:
      "No eligible nutrition rows matched the required per-100g or per-100ml measurement basis.",
  },
  non_nutritive_sweeteners_not_scored: {
    code: "non_nutritive_sweeteners_not_scored",
    title: "Beverage with non-nutritive sweeteners withheld",
    description:
      "Diet or artificially sweetened beverages (including sweeteners E950–E969) are withheld under OWL's provisional beverage policy pending expert guidance.",
  },
  out_of_profile_coverage: {
    code: "out_of_profile_coverage",
    title: "Outside scoring profile coverage",
    description:
      "Excluded categories (such as dairy milk drinks, infant formula, medical foods, alcohol, or meal kits) are intentionally withheld.",
  },
  ambiguous_category: {
    code: "ambiguous_category",
    title: "Ambiguous or unverified category provenance",
    description:
      "Category tags could not be safely mapped to one scoring profile or lacked verified provenance.",
  },
  unknown_category_provenance_source: {
    code: "unknown_category_provenance_source",
    title: "Unrecognized category provenance source",
    description:
      "Open Food Facts reported an unrecognized category provenance key; scoring fails closed until reviewed.",
  },
  invalid_or_conflicting_required_nutrient: {
    code: "invalid_or_conflicting_required_nutrient",
    title: "Conflicting or invalid required nutrient",
    description:
      "A required negative nutrient (energy, saturated fat, added/total sugars, or sodium) had invalid or conflicting readings.",
  },
  not_applicable_required_nutrient: {
    code: "not_applicable_required_nutrient",
    title: "Required nutrient marked not applicable",
    description:
      "A required scoring nutrient was marked not applicable on the active nutrition basis.",
  },
  conflicting_or_invalid_total_sugars: {
    code: "conflicting_or_invalid_total_sugars",
    title: "Conflicting or invalid total sugars",
    description:
      "Total sugars were invalid or conflicting, preventing sugar verification.",
  },
  invalid_or_conflicting_positive_nutrient: {
    code: "invalid_or_conflicting_positive_nutrient",
    title: "Conflicting or invalid positive nutrient",
    description:
      "Reported fiber or protein contained conflicting or invalid source values.",
  },
  not_applicable_positive_nutrient: {
    code: "not_applicable_positive_nutrient",
    title: "Positive nutrient marked not applicable",
    description:
      "Reported fiber or protein was marked not applicable on the active scoring basis.",
  },
  ineligible_value_origin: {
    code: "ineligible_value_origin",
    title: "Ineligible nutrient value origin",
    description:
      "One or more required nutrient values originated from an unverified or disallowed inference source.",
  },
  mismatched_nutrient_basis: {
    code: "mismatched_nutrient_basis",
    title: "Mismatched nutrient measurement basis",
    description:
      "Required nutrients did not align on the active per-100g or per-100ml basis.",
  },
  unsupported_nutrient_unit: {
    code: "unsupported_nutrient_unit",
    title: "Unsupported nutrient unit",
    description:
      "A scored nutrient carried an unsupported or missing unit that could not be safely converted.",
  },
  ineligible_numeric_value: {
    code: "ineligible_numeric_value",
    title: "Out-of-bounds or ineligible nutrient number",
    description:
      "A nutrient reading failed physical bounds checks or had a non-finite value.",
  },
  ineligible_derived_nutrient: {
    code: "ineligible_derived_nutrient",
    title: "Ineligible derived nutrient calculation",
    description:
      "A derived nutrient (such as sodium from salt) depended on an ineligible or inconsistent upstream value.",
  },
  missing_required_negative_nutrient: {
    code: "missing_required_negative_nutrient",
    title: "Missing required negative nutrient",
    description:
      "Scoring requires energy (kJ), saturated fat, sugars, and sodium on the active basis.",
  },
  missing_or_ineligible_added_sugars: {
    code: "missing_or_ineligible_added_sugars",
    title: "Added sugars missing or ineligible",
    description:
      "Added sugars are required as a direct eligible value where bounded intervals do not apply.",
  },
  added_sugars_exceeds_total_sugars: {
    code: "added_sugars_exceeds_total_sugars",
    title: "Added sugars exceed total sugars",
    description:
      "Reported added sugars exceeded reported total sugars beyond precision tolerance, so scoring stopped.",
  },
  withheld_insufficient_positive_data: {
    code: "withheld_insufficient_positive_data",
    title: "Positive nutrient uncertainty interval exceeds limit",
    description:
      "Missing fiber and/or protein produced an uncertainty interval wider than 10.00 points, so the score is withheld.",
  },
  withheld_uncertainty_interval_too_wide: {
    code: "withheld_uncertainty_interval_too_wide",
    title: "Nutrient uncertainty interval exceeds 10-point limit",
    description:
      "Missing added sugars and/or positive nutrients created a bounded score range wider than 10.00 points, so OWL withholds the score rather than guessing.",
  },
};

export function getWithholdingReasonExplanation(
  reasonCode: string
): WithholdingReasonExplanation {
  return (
    WITHHOLDING_REASON_EXPLANATIONS[reasonCode] ?? {
      code: reasonCode,
      title: "Score withheld by quality gates",
      description: `The scoring engine withheld a score with code '${reasonCode}' rather than guessing from incomplete data.`,
    }
  );
}

const PROFILE_LABELS: Readonly<Record<ScoringProfile, string>> = {
  general_solid_foods_100g: "Solid food profile (per 100 g)",
  non_dairy_beverages_100ml: "Beverage profile (per 100 ml)",
  plain_drinking_water_100ml: "Plain drinking water profile (per 100 ml)",
};

const ENGINE_LABELS: Readonly<Record<ScoringEngineVersion, string>> = {
  "v1.0.0": "Methodology v1.0.0 (OFF v3)",
  "v1.1.0": "Methodology v1.1.0 (OFF v3.6)",
  "v2.0.0": "OWL Provisional v2.0.0 (OFF v3.6)",
};

const OUT_OF_SCOPE_WITHHOLDING_CODES = new Set<string>([
  "animal_pet_food",
  "non_food_product",
  "excluded_human_category",
  "category_pending_scientific_review",
  "non_nutritive_sweeteners_not_scored",
  "out_of_profile_coverage",
]);

export interface FormattedScoringSummary {
  status: "unavailable" | "withheld" | "point" | "interval";
  engineVersion: ScoringEngineVersion | null;
  engineLabel: string | null;
  profileLabel: string | null;
  basis: "100g" | "100ml" | null;
  basisLabel: string | null;
  sugarBasis: SugarBasis | null;
  classificationDomain: ClassificationDomain | null;
  categoryId: string | null;
  policyStatus: PolicyStatus | null;
  isProvisionalLaunch: boolean;
  score: DecimalString | null;
  scoreMin: DecimalString | null;
  scoreMax: DecimalString | null;
  score10: string | null;
  score10Min: string | null;
  score10Max: string | null;
  scoreHeadline: string;
  grade: GradeBand | null;
  gradeMin: GradeBand | null;
  gradeMax: GradeBand | null;
  gradeHeadline: string;
  unavailabilityKind: "insufficient_data" | "out_of_scope" | null;
  withholding: WithholdingReasonExplanation | null;
  missingInputs: string[];
  missingInputLabels: string[];
  warnings: string[];
  negativePoints: number | null;
  positivePointsMin: number | null;
  positivePointsMax: number | null;
  proteinCapped: boolean;
  computedAt: string | null;
  disclaimer: string | null;
  unavailableReasonNotice: string | null;
}

export function formatNutrientLabel(nutrientKey: string): string {
  const known = NUTRIENT_LABELS[nutrientKey];
  if (known) {
    return known;
  }
  return nutrientKey
    .split("_")
    .filter(Boolean)
    .map((part) => part.charAt(0).toUpperCase() + part.slice(1))
    .join(" ");
}

export function formatBasisLabel(basis: NutritionBasis): string {
  return BASIS_LABELS[basis];
}

export function formatValueOriginLabel(origin: NutritionValueOrigin): string {
  return ORIGIN_LABELS[origin];
}

export function isDecimalZeroString(value: DecimalString | null): boolean {
  if (value === null) {
    return false;
  }
  return /^0(?:\.0+)?$/.test(value.trim());
}

export function formatDisplayDecimal(raw: DecimalString | null): string | null {
  if (raw === null) {
    return null;
  }
  const trimmed = raw.trim();
  if (!/^-?[0-9]+(?:\.[0-9]+)?$/.test(trimmed)) {
    return trimmed;
  }
  if (!trimmed.includes(".")) {
    return trimmed;
  }
  const stripped = trimmed.replace(/(\.[0-9]*?)0+$/, "$1").replace(/\.$/, "");
  return stripped === "-0" ? "0" : stripped;
}

export function groupMissingFieldsByBasis(
  missingFields: readonly string[]
): Record<NutritionBasis, string[]> {
  const grouped: Record<NutritionBasis, string[]> = {
    "100g": [],
    "100ml": [],
    serving: [],
  };
  for (const qualified of missingFields) {
    const colonIdx = qualified.indexOf(":");
    if (colonIdx <= 0) {
      continue;
    }
    const basis = qualified.slice(0, colonIdx);
    const key = qualified.slice(colonIdx + 1);
    if (!key) {
      continue;
    }
    if (basis === "100g" || basis === "100ml" || basis === "serving") {
      grouped[basis].push(key);
    }
  }
  return grouped;
}

const NUTRITION_ISSUE_LABELS: Readonly<Record<string, string>> = {
  exceeds_100g_physical_limit:
    "Value exceeds the 100 g physical limit per 100 g and was rejected.",
  negative_value: "Negative nutrient value is invalid and was rejected.",
  unsupported_unit: "Reported unit is unsupported and was rejected.",
  non_numeric_value: "Reported source value is non-numeric and was rejected.",
  numeric_overflow: "Reported value exceeds numeric bounds and was rejected.",
  excessive_decimal_precision:
    "Reported value exceeds decimal precision bounds and was rejected.",
  salt_sodium_mismatch:
    "Reported salt and sodium values conflict beyond consistency tolerance; withheld.",
  energy_kcal_kj_mismatch:
    "Reported kcal and kJ values conflict beyond consistency tolerance; withheld.",
  sugars_exceeds_carbohydrates:
    "Reported sugars exceed carbohydrates beyond tolerance; withheld.",
  saturated_fat_exceeds_fat:
    "Reported saturated fat exceeds total fat beyond tolerance; withheld.",
  duplicate_canonical_key_collision:
    "Conflicting duplicate nutrient entries were reported upstream; withheld.",
  derived_from_salt: "Calculated from reported salt (salt ÷ 2.5).",
  derived_from_sodium: "Calculated from reported sodium (sodium × 2.5).",
  derived_from_energy_kcal: "Calculated from reported Energy (kcal × 4.184).",
  derived_from_energy_kj: "Calculated from reported Energy (kJ ÷ 4.184).",
};

export function formatNutritionIssueLabel(issue: string | null): string | null {
  if (!issue) {
    return null;
  }
  const parts = issue
    .split(";")
    .map((p) => p.trim())
    .filter(Boolean);
  if (parts.length === 0) {
    return null;
  }
  return parts
    .map((code) => NUTRITION_ISSUE_LABELS[code] ?? code.replace(/_/g, " "))
    .join(" ");
}

export function formatNutritionRow(
  item: NutritionValueResponse
): FormattedNutritionRow {
  const isAvailable = item.data_state === "known" && item.value !== null;
  const isConflicting = item.data_state === "conflicting";
  const isInvalid = item.data_state === "invalid";
  const isMissingOrUnavailable =
    item.data_state === "unknown" ||
    item.data_state === "not_declared" ||
    item.data_state === "not_applicable";

  const value = isAvailable ? item.value : null;
  const reportedValue = isConflicting ? item.reported_value : null;
  const stateLabel = NUTRITION_STATE_LABELS[item.data_state];
  const rawSourceLabel =
    item.raw_value_text && item.raw_value_text.trim() !== ""
      ? `${isInvalid ? "Upstream rejected: " : "Raw: "}${item.raw_value_text.trim()}${item.raw_unit ? ` ${item.raw_unit}` : ""}`
      : null;

  return {
    nutrientKey: item.nutrient_key,
    label: formatNutrientLabel(item.nutrient_key),
    basis: item.basis,
    value,
    reportedValue,
    unit: item.unit,
    dataState: item.data_state,
    stateLabel,
    valueOrigin: item.value_origin,
    originLabel: formatValueOriginLabel(item.value_origin),
    sourceName: item.source_name,
    rawValueText: item.raw_value_text,
    rawUnit: item.raw_unit,
    rawSourceLabel,
    issue: item.issue,
    issueLabel: formatNutritionIssueLabel(item.issue),
    isZero: isAvailable && isDecimalZeroString(value),
    isAvailable,
    isConflicting,
    isInvalid,
    isMissingOrUnavailable,
    unavailableLabel: isAvailable ? null : stateLabel,
  };
}

function compareNutrientKeys(a: string, b: string): number {
  const idxA = CORE_NUTRIENT_ORDER.indexOf(a);
  const idxB = CORE_NUTRIENT_ORDER.indexOf(b);
  if (idxA !== -1 && idxB !== -1) {
    return idxA - idxB;
  }
  if (idxA !== -1) {
    return -1;
  }
  if (idxB !== -1) {
    return 1;
  }
  return a.localeCompare(b);
}

export function groupNutritionByBasis(
  nutrition: ProductNutritionResponse
): NutritionBasisGroup[] {
  const missingByBasis = groupMissingFieldsByBasis(nutrition.missing_fields);
  const buckets = new Map<NutritionBasis, FormattedNutritionRow[]>();

  for (const item of nutrition.facts) {
    const list = buckets.get(item.basis) ?? [];
    list.push(formatNutritionRow(item));
    buckets.set(item.basis, list);
  }

  const groups: NutritionBasisGroup[] = [];
  for (const basis of BASIS_ORDER) {
    const rows = buckets.get(basis);
    if (!rows || rows.length === 0) {
      continue;
    }
    rows.sort((a, b) => compareNutrientKeys(a.nutrientKey, b.nutrientKey));
    groups.push({
      basis,
      basisLabel: formatBasisLabel(basis),
      rows,
      missingKeys: missingByBasis[basis],
    });
  }
  return groups;
}

function formatAllergenItem(item: AllergenItemResponse): FormattedAllergenItem {
  return {
    allergenTag: item.allergen_tag,
    allergenName: item.allergen_name,
    status: item.status,
    statusLabel: ALLERGEN_STATUS_LABELS[item.status],
    source: item.source,
    sourceLabel: ALLERGEN_SOURCE_LABELS[item.source],
    rawTag: item.raw_tag,
    isUnknownFallback: item.allergen_tag === "__all__",
  };
}

function formatAllergenConflict(
  conflict: AllergenConflictResponse
): FormattedAllergenConflict {
  return {
    allergenTag: conflict.allergen_tag,
    allergenName: conflict.allergen_name,
    statuses: [...conflict.statuses],
    statusLabels: conflict.statuses.map((s) => ALLERGEN_STATUS_LABELS[s]),
    sources: [...conflict.sources],
    sourceLabels: conflict.sources.map((s) => ALLERGEN_SOURCE_LABELS[s]),
  };
}

export function formatAllergensSummary(
  allergens: ProductAllergensResponse
): FormattedAllergensSummary {
  const contains: FormattedAllergenItem[] = [];
  const mayContain: FormattedAllergenItem[] = [];
  const freeFrom: FormattedAllergenItem[] = [];
  const unknown: FormattedAllergenItem[] = [];

  let hasUnknownFallback = false;
  for (const rawItem of allergens.items) {
    const item = formatAllergenItem(rawItem);
    if (item.isUnknownFallback) {
      hasUnknownFallback = true;
    }
    if (item.status === "contains") {
      contains.push(item);
    } else if (item.status === "may_contain") {
      mayContain.push(item);
    } else if (item.status === "free_from" && item.source === "declared") {
      freeFrom.push(item);
    } else {
      unknown.push(item);
    }
  }

  const hasAnyUnknown = hasUnknownFallback || unknown.length > 0;
  const conflicts = allergens.conflicts.map(formatAllergenConflict);
  const isSafeToTreatAsFreeFrom =
    !hasAnyUnknown &&
    contains.length === 0 &&
    mayContain.length === 0 &&
    conflicts.length === 0 &&
    freeFrom.length > 0;

  return {
    contains,
    mayContain,
    freeFrom,
    unknown,
    conflicts,
    hasUnknownFallback,
    hasAnyUnknown,
    hasDeclaredFreeFromItems: freeFrom.length > 0,
    hasMissingTraceCoverage: mayContain.length === 0 && !isSafeToTreatAsFreeFrom,
    hasInferredClaims: allergens.items.some((item) => item.source === "inferred"),
    isSafeToTreatAsFreeFrom,
  };
}

function parseFinitePercentNumber(val: DecimalString | null): number | null {
  if (val === null) {
    return null;
  }
  const n = Number(val);
  return Number.isFinite(n) ? n : null;
}

const CONTAMINATED_DISTRIBUTOR_RE =
  /\b(?:marketed|manufactured|packed|distributed|imported|exported)\s+by\b|\b(?:customer\s+care|consumer\s+products\s+limited)\b/i;
const CONTAMINATED_ADDRESS_RE =
  /\b(?:floor-\d+|plot\s+\d+|court\s+house)\b|(?:^|[-,\s])\d{6}$/i;

function isContaminatedIngredientNode(
  text: string | null,
  id: string | null,
  isInTaxonomy: boolean | null
): boolean {
  const candidates = [text, id]
    .filter((v): v is string => typeof v === "string" && v.trim() !== "")
    .map((v) => v.replace(/^[a-z]{2,3}:/i, "").trim());
  for (const raw of candidates) {
    if (CONTAMINATED_DISTRIBUTOR_RE.test(raw)) {
      return true;
    }
  }
  if (isInTaxonomy !== true) {
    for (const raw of candidates) {
      if (CONTAMINATED_ADDRESS_RE.test(raw) || /^[0-9]+$/.test(raw)) {
        return true;
      }
    }
  }
  return false;
}

function analyzeIngredientList(rawNodes: readonly IngredientNodeResponse[]): {
  hasUnrecognizedNodes: boolean;
  hasContaminatedNodes: boolean;
  hasPercentContradiction: boolean;
  hasUnallocatedZeroEstimates: boolean;
  nodes: FormattedIngredientNode[];
} {
  let hasUnrecognizedNodes = false;
  let hasContaminatedNodes = false;
  let hasPercentContradiction = false;
  let hasUnallocatedZeroEstimates = false;

  const stage1 = rawNodes.map((node) => {
    const child = analyzeIngredientList(node.sub_ingredients);
    if (child.hasUnrecognizedNodes) hasUnrecognizedNodes = true;
    if (child.hasContaminatedNodes) hasContaminatedNodes = true;
    if (child.hasPercentContradiction) hasPercentContradiction = true;
    if (child.hasUnallocatedZeroEstimates) hasUnallocatedZeroEstimates = true;

    const isInTaxonomy =
      typeof node.is_in_taxonomy === "boolean" ? node.is_in_taxonomy : null;
    if (isInTaxonomy === false) hasUnrecognizedNodes = true;
    if (isContaminatedIngredientNode(node.text, node.id, isInTaxonomy)) {
      hasContaminatedNodes = true;
    }

    const isUnallocatedZeroEstimate = isDecimalZeroString(node.percent_estimate);
    if (isUnallocatedZeroEstimate) hasUnallocatedZeroEstimates = true;
    const percentEstimate = isUnallocatedZeroEstimate
      ? null
      : node.percent_estimate;

    const pctNum = parseFinitePercentNumber(node.percent);
    const estNum = parseFinitePercentNumber(percentEstimate);
    const nodeConflict =
      pctNum !== null && estNum !== null && Math.abs(pctNum - estNum) > 5;

    return {
      position: node.position,
      id: node.id,
      text: node.text,
      percent: node.percent,
      percentEstimate,
      percentMin: node.percent_min,
      percentMax: node.percent_max,
      rawPercentages: { ...node.raw_percentages },
      vegan: node.vegan,
      vegetarian: node.vegetarian,
      fromPalmOil: node.from_palm_oil,
      quantity: node.quantity ?? null,
      isInTaxonomy,
      isUnallocatedZeroEstimate,
      hasPercentConflict: nodeConflict,
      hasContradictorySiblingGroup: false,
      subIngredients: child.nodes,
    } satisfies FormattedIngredientNode;
  });

  let explicitSum = 0;
  let estimateSum = 0;
  let combinedSum = 0;
  let siblingHasConflict = false;
  for (const n of stage1) {
    const p = parseFinitePercentNumber(n.percent);
    const e = parseFinitePercentNumber(n.percentEstimate);
    if (p !== null) explicitSum += p;
    if (e !== null) estimateSum += e;
    combinedSum += p ?? e ?? 0;
    if (n.hasPercentConflict) siblingHasConflict = true;
  }

  const levelContradiction =
    siblingHasConflict || explicitSum > 100.5 || estimateSum > 105 || combinedSum > 105;
  if (levelContradiction) {
    hasPercentContradiction = true;
  }

  const withConflictFlags = levelContradiction
    ? stage1.map((n) => ({ ...n, hasContradictorySiblingGroup: true }))
    : stage1;

  const clearEstimatesRecursively = (
    list: readonly FormattedIngredientNode[]
  ): FormattedIngredientNode[] =>
    list.map((n) => ({
      ...n,
      percentEstimate: null,
      percentMin: null,
      percentMax: null,
      subIngredients: clearEstimatesRecursively(n.subIngredients),
    }));

  const nodes = hasContaminatedNodes
    ? clearEstimatesRecursively(withConflictFlags)
    : withConflictFlags;

  return {
    hasUnrecognizedNodes,
    hasContaminatedNodes,
    hasPercentContradiction,
    hasUnallocatedZeroEstimates,
    nodes,
  };
}

export function formatIngredients(
  ingredients: readonly ProductIngredientResponse[]
): FormattedIngredientStatement[] {
  return ingredients.map((statement) => {
    const analysis =
      statement.parsed_items === null
        ? {
            hasUnrecognizedNodes: false,
            hasContaminatedNodes: false,
            hasPercentContradiction: false,
            hasUnallocatedZeroEstimates: false,
            nodes: [],
          }
        : analyzeIngredientList(statement.parsed_items);
    const hasQualityWarnings =
      analysis.hasUnrecognizedNodes ||
      analysis.hasContaminatedNodes ||
      analysis.hasPercentContradiction;
    return {
      language: statement.language,
      rawText: statement.raw_text,
      parseStatus: statement.parse_status,
      sourceName: statement.source_name,
      hasStructuredTree:
        statement.parse_status === "parsed" && statement.parsed_items !== null,
      isRawOnly: statement.parse_status === "raw_only",
      isUnparseable: statement.parse_status === "unparseable",
      isUnknown: statement.parse_status === "unknown",
      hasUnrecognizedNodes: analysis.hasUnrecognizedNodes,
      hasContaminatedNodes: analysis.hasContaminatedNodes,
      hasPercentContradiction: analysis.hasPercentContradiction,
      hasUnallocatedZeroEstimates: analysis.hasUnallocatedZeroEstimates,
      hasQualityWarnings,
      nodes: analysis.nodes,
    };
  });
}

export function formatDataQualitySummary(
  dataQuality: DataQualityResponse
): FormattedDataQualitySummary {
  let pctLabel: string | null = null;
  if (dataQuality.source_completeness_score !== null) {
    const numeric = Number(dataQuality.source_completeness_score);
    if (Number.isFinite(numeric)) {
      pctLabel = `${Math.round(numeric * 1000) / 10}%`;
    }
  }
  return {
    sourceCompletenessScore: dataQuality.source_completeness_score,
    sourceCompletenessPercentLabel: pctLabel,
    sourceCompletenessOrigin: dataQuality.source_completeness_origin,
    sourceCompletenessNotice:
      "Open Food Facts listing completeness only — not an OWL's Nest confidence, verification, or nutrition rating.",
    fieldStates: { ...dataQuality.field_states },
    warnings: [...dataQuality.warnings],
    errors: [...dataQuality.errors],
    hasIssues: dataQuality.warnings.length > 0 || dataQuality.errors.length > 0,
  };
}

const STALE_REASON_MESSAGES: Readonly<Record<string, string>> = {
  refresh_in_progress:
    "A refresh is currently running; showing the most recent cached snapshot.",
  upstream_timeout:
    "Open Food Facts timed out during refresh; showing cached product data.",
  rate_limited:
    "Open Food Facts refresh quota is temporarily limited; showing cached product data.",
  upstream_error:
    "Open Food Facts was temporarily unreachable; showing cached product data.",
  malformed_response:
    "The latest upstream refresh returned an unreadable payload; showing cached product data.",
};

export function formatProvenanceSummary(
  provenance: ProvenanceResponse
): FormattedProvenanceSummary {
  let staleMessage: string | null = null;
  if (provenance.freshness_warning) {
    staleMessage =
      (provenance.stale_reason && STALE_REASON_MESSAGES[provenance.stale_reason]) ||
      "Cached product data is older than 30 days and could not be refreshed just now.";
  }

  return {
    sourceName: provenance.source_name,
    sourceApiVersion: provenance.source_api_version,
    sourceProductId: provenance.source_product_id,
    cacheStatus: provenance.cache_status,
    freshnessWarning: provenance.freshness_warning,
    staleReason: provenance.stale_reason,
    staleMessage,
    sourceStatus: provenance.source_status,
    lastRefreshStatus: provenance.last_refresh_status,
    retrievedAt: provenance.retrieved_at,
    normalizedAt: provenance.normalized_at,
    expiresAt: provenance.expires_at,
    sourceLastModifiedAt: provenance.source_last_modified_at,
    attribution: provenance.attribution,
    disclaimer: provenance.disclaimer,
  };
}

export function formatScoringSummary(
  scoring: ProductScoringResponse | null
): FormattedScoringSummary {
  if (scoring === null) {
    return {
      status: "unavailable",
      engineVersion: null,
      engineLabel: null,
      profileLabel: null,
      basis: null,
      basisLabel: null,
      sugarBasis: null,
      classificationDomain: null,
      categoryId: null,
      policyStatus: null,
      isProvisionalLaunch: false,
      score: null,
      scoreMin: null,
      scoreMax: null,
      score10: null,
      score10Min: null,
      score10Max: null,
      scoreHeadline: "Not enough reliable data to rate",
      grade: null,
      gradeMin: null,
      gradeMax: null,
      gradeHeadline: "No rating",
      unavailabilityKind: "insufficient_data",
      withholding: null,
      missingInputs: [],
      missingInputLabels: [],
      warnings: [],
      negativePoints: null,
      positivePointsMin: null,
      positivePointsMax: null,
      proteinCapped: false,
      computedAt: null,
      disclaimer: null,
      unavailableReasonNotice:
        "No nutrition rating is available for this item yet because complete label facts are missing.",
    };
  }

  const profileLabel = scoring.profile ? PROFILE_LABELS[scoring.profile] : null;
  const basisLabel = scoring.basis ? BASIS_LABELS[scoring.basis] : null;
  const isProvisionalLaunch =
    scoring.engine_version === "v2.0.0" ||
    scoring.policy_status === "provisional_launch";

  const missingInputLabels = scoring.missing_inputs.map((rawKey) => {
    const colonIdx = rawKey.indexOf(":");
    if (colonIdx > 0 && colonIdx < rawKey.length - 1) {
      const basisPart = rawKey.slice(0, colonIdx) as NutritionBasis;
      const nutrientPart = rawKey.slice(colonIdx + 1);
      const nutrientLabel =
        NUTRIENT_LABELS[nutrientPart] ?? nutrientPart.replace(/_/g, " ");
      const mappedBasis = BASIS_LABELS[basisPart];
      return mappedBasis ? `${nutrientLabel} (${mappedBasis.toLowerCase()})` : nutrientLabel;
    }
    return NUTRIENT_LABELS[rawKey] ?? rawKey.replace(/_/g, " ");
  });

  if (!scoring.scoreable) {
    const reasonCode =
      scoring.withholding_reason ?? "withheld_insufficient_positive_data";
    const explanation = getWithholdingReasonExplanation(reasonCode);
    const isOutOfScope = OUT_OF_SCOPE_WITHHOLDING_CODES.has(reasonCode);
    return {
      status: "withheld",
      engineVersion: scoring.engine_version,
      engineLabel: ENGINE_LABELS[scoring.engine_version],
      profileLabel,
      basis: scoring.basis,
      basisLabel,
      sugarBasis: scoring.sugar_basis,
      classificationDomain: scoring.classification_domain ?? null,
      categoryId: scoring.category_id ?? null,
      policyStatus: scoring.policy_status ?? null,
      isProvisionalLaunch,
      score: null,
      scoreMin: null,
      scoreMax: null,
      score10: null,
      score10Min: null,
      score10Max: null,
      scoreHeadline: isOutOfScope
        ? "Not rated"
        : "Not enough reliable data to rate",
      grade: null,
      gradeMin: null,
      gradeMax: null,
      gradeHeadline: isOutOfScope
        ? "Not rated"
        : "Not enough reliable data to rate",
      unavailabilityKind: isOutOfScope ? "out_of_scope" : "insufficient_data",
      withholding: explanation,
      missingInputs: [...scoring.missing_inputs],
      missingInputLabels,
      warnings: [...scoring.warnings],
      negativePoints: scoring.negative_points,
      positivePointsMin: scoring.positive_points_min,
      positivePointsMax: scoring.positive_points_max,
      proteinCapped: scoring.protein_capped,
      computedAt: scoring.computed_at,
      disclaimer: scoring.disclaimer,
      unavailableReasonNotice: null,
    };
  }

  if (scoring.is_interval) {
    const score10Min = formatScoreOutOf10(scoring.score_min);
    const score10Max = formatScoreOutOf10(scoring.score_max);
    const bandSpec = scoring.grade_min
      ? GRADE_SCALE_BY_BAND[scoring.grade_min]
      : null;
    const endSpec = scoring.grade_max
      ? GRADE_SCALE_BY_BAND[scoring.grade_max]
      : null;
    const rangeLabel =
      bandSpec && endSpec && bandSpec !== endSpec
        ? `${bandSpec.consumerLabel} to ${endSpec.consumerLabel.toLowerCase()}`
        : bandSpec?.consumerLabel ?? "Estimated range";
    return {
      status: "interval",
      engineVersion: scoring.engine_version,
      engineLabel: ENGINE_LABELS[scoring.engine_version],
      profileLabel,
      basis: scoring.basis,
      basisLabel,
      sugarBasis: scoring.sugar_basis,
      classificationDomain: scoring.classification_domain ?? null,
      categoryId: scoring.category_id ?? null,
      policyStatus: scoring.policy_status ?? null,
      isProvisionalLaunch,
      score: null,
      scoreMin: scoring.score_min,
      scoreMax: scoring.score_max,
      score10: null,
      score10Min,
      score10Max,
      scoreHeadline: `${score10Min ?? "?"}–${score10Max ?? "?"} / 10`,
      grade: null,
      gradeMin: scoring.grade_min,
      gradeMax: scoring.grade_max,
      gradeHeadline: rangeLabel,
      unavailabilityKind: null,
      withholding: null,
      missingInputs: [...scoring.missing_inputs],
      missingInputLabels,
      warnings: [...scoring.warnings],
      negativePoints: scoring.negative_points,
      positivePointsMin: scoring.positive_points_min,
      positivePointsMax: scoring.positive_points_max,
      proteinCapped: scoring.protein_capped,
      computedAt: scoring.computed_at,
      disclaimer: scoring.disclaimer,
      unavailableReasonNotice: null,
    };
  }

  const score10 = formatScoreOutOf10(scoring.score);
  const bandSpec = scoring.grade ? GRADE_SCALE_BY_BAND[scoring.grade] : null;
  return {
    status: "point",
    engineVersion: scoring.engine_version,
    engineLabel: ENGINE_LABELS[scoring.engine_version],
    profileLabel,
    basis: scoring.basis,
    basisLabel,
    sugarBasis: scoring.sugar_basis,
    classificationDomain: scoring.classification_domain ?? null,
    categoryId: scoring.category_id ?? null,
    policyStatus: scoring.policy_status ?? null,
    isProvisionalLaunch,
    score: scoring.score,
    scoreMin: null,
    scoreMax: null,
    score10,
    score10Min: null,
    score10Max: null,
    scoreHeadline: `${score10 ?? "?"} / 10`,
    grade: scoring.grade,
    gradeMin: null,
    gradeMax: null,
    gradeHeadline: bandSpec?.consumerLabel ?? "Nutrition rating",
    unavailabilityKind: null,
    withholding: null,
    missingInputs: [...scoring.missing_inputs],
    missingInputLabels,
    warnings: [...scoring.warnings],
    negativePoints: scoring.negative_points,
    positivePointsMin: scoring.positive_points_min,
    positivePointsMax: scoring.positive_points_max,
    proteinCapped: scoring.protein_capped,
    computedAt: scoring.computed_at,
    disclaimer: scoring.disclaimer,
    unavailableReasonNotice: null,
  };
}
