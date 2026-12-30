/**
 * Typed FastAPI backend client for OWL's Nest Android/Mobile.
 * Reuses the exact backend HTTP & JSON contracts (no separate scoring logic).
 */

import type {
  AllergenItemResponse,
  AllergenSource,
  AllergenStatus,
  BarcodeFormat,
  CategoryEvidenceCitationResponse,
  CategoryEvidenceField,
  ClassificationDomain,
  CoverageTier,
  EngineFamily,
  ErrorResponse,
  EvaluationPathway,
  GradeBand,
  IngredientNodeResponse,
  IngredientParseStatus,
  LookupCacheStatus,
  NutritionBasis,
  NutritionDataState,
  NutritionValueOrigin,
  NutritionValueResponse,
  PolicyStatus,
  ProductIngredientResponse,
  ProductLookupErrorKind,
  ProductLookupResult,
  ProductResponse,
  ProductScoringResponse,
  ScoreabilityTier,
  ScoringBasis,
  ScoringEngineVersion,
  ScoringProfile,
  SourceRecordStatus,
  SourceRefreshStatus,
  SugarBasis,
} from "./types";

const DEFAULT_MOBILE_API_BASE_URL = "http://10.0.2.2:8000";

const BARCODE_FORMATS = new Set<BarcodeFormat>([
  "EAN_8",
  "UPC_A",
  "EAN_13",
  "GTIN_14",
]);
const NUTRITION_BASES = new Set<NutritionBasis>(["100g", "100ml", "serving"]);
const NUTRITION_STATES = new Set<NutritionDataState>([
  "known",
  "unknown",
  "not_declared",
  "not_applicable",
  "invalid",
  "conflicting",
]);
const NUTRITION_ORIGINS = new Set<NutritionValueOrigin>([
  "declared",
  "inferred",
  "derived",
  "none",
]);
const INGREDIENT_STATUSES = new Set<IngredientParseStatus>([
  "parsed",
  "raw_only",
  "unknown",
  "not_declared",
  "unparseable",
]);
const ALLERGEN_STATUSES = new Set<AllergenStatus>([
  "contains",
  "may_contain",
  "free_from",
  "unknown",
]);
const ALLERGEN_SOURCES = new Set<AllergenSource>([
  "declared",
  "inferred",
  "off_tag",
]);
const SOURCE_STATUSES = new Set<SourceRecordStatus>([
  "active",
  "invalidated_not_found",
  "invalidated_non_food",
]);
const REFRESH_STATUSES = new Set<SourceRefreshStatus>([
  "in_progress",
  "success",
  "failed_timeout",
  "failed_rate_limit",
  "failed_upstream",
  "failed_malformed",
  "not_found",
  "non_food",
]);
const CACHE_STATUSES = new Set<LookupCacheStatus>([
  "fresh_hit",
  "cache_miss_fetched",
  "refreshed",
  "stale_fallback",
]);
const SCORING_ENGINE_VERSIONS = new Set<ScoringEngineVersion>([
  "v1.0.0",
  "v1.1.0",
  "v2.0.0",
  "v3.0.0",
]);
const LEGACY_SCORING_PROFILES = new Set<string>([
  "general_solid_foods_100g",
  "non_dairy_beverages_100ml",
  "plain_drinking_water_100ml",
]);
const GOVERNED_V3_PROFILE_REGEX = /^[a-z0-9_]{3,64}$/;
const ENGINE_FAMILIES = new Set<EngineFamily>([
  "solid_core",
  "dairy_plant_milk",
  "cheese",
  "fats_nuts_seeds",
  "protein_mains",
  "beverage",
  "prepared_composite",
  "sweetener_ref",
]);
const SCOREABILITY_TIERS = new Set<ScoreabilityTier>([
  "reliable",
  "partial",
  "insufficient",
]);
const COVERAGE_TIERS = new Set<CoverageTier>([
  "complete_direct",
  "proxy_complete",
  "high_partial",
  "moderate_partial",
  "insufficient",
]);
const SCORING_BASES = new Set<ScoringBasis>(["100g", "100ml"]);
const SUGAR_BASES = new Set<SugarBasis>([
  "added_sugars",
  "total_sugars_fallback",
  "total_sugars_free_sugars",
  "intrinsic_fruit_sugars",
  "bounded_total_sugars_interval",
  "water_zero_declared",
]);
const CLASSIFICATION_DOMAINS = new Set<ClassificationDomain>([
  "human_edible",
  "animal_pet_food",
  "non_food",
  "uncertain_unclassified",
]);
const POLICY_STATUSES = new Set<PolicyStatus>([
  "draft",
  "scientific_review",
  "policy_excluded",
  "provisional_launch",
  "approved",
  "deprecated",
]);
const GRADE_BANDS = new Set<GradeBand>(["A", "B", "C", "D", "E"]);
const EVALUATION_PATHWAYS = new Set<EvaluationPathway>([
  "deterministic",
  "ai_assisted",
]);
const CATEGORY_EVIDENCE_FIELDS = new Set<CategoryEvidenceField>([
  "product_name",
  "generic_name",
  "ingredients_text",
  "categories_tags",
  "tags_sources_tags",
]);

function parseCategoryEvidenceCitations(
  raw: unknown,
  fieldName: string
): CategoryEvidenceCitationResponse[] {
  if (!Array.isArray(raw)) {
    throw new Error(`Expected array for '${fieldName}'`);
  }
  return raw.map((item, idx) => {
    const itemPath = `${fieldName}[${idx}]`;
    if (!isPlainObject(item)) {
      throw new Error(`Expected object for '${itemPath}'`);
    }
    const rawField = asString(item.field, `${itemPath}.field`);
    if (!CATEGORY_EVIDENCE_FIELDS.has(rawField as CategoryEvidenceField)) {
      throw new Error(`Invalid ${itemPath}.field '${rawField}'`);
    }
    const quote = asString(item.quote, `${itemPath}.quote`);
    if (quote.trim().length === 0 || quote.length > 300) {
      throw new Error(
        `Invalid ${itemPath}.quote: expected non-empty string up to 300 chars`
      );
    }
    return {
      field: rawField as CategoryEvidenceField,
      quote,
    };
  });
}

function isPlainObject(value: unknown): value is Record<string, unknown> {
  return value !== null && typeof value === "object" && !Array.isArray(value);
}

function asString(value: unknown, fieldName: string): string {
  if (typeof value !== "string") {
    throw new Error(`Expected string for '${fieldName}'`);
  }
  return value;
}

function asNullableString(value: unknown, fieldName: string): string | null {
  if (value === null) {
    return null;
  }
  if (typeof value !== "string") {
    throw new Error(`Expected string or null for '${fieldName}'`);
  }
  return value;
}

function asNullableDecimalString(
  value: unknown,
  fieldName: string
): string | null {
  if (value === null) {
    return null;
  }
  if (
    typeof value !== "string" ||
    value.trim() === "" ||
    !/^-?[0-9]+(?:\.[0-9]+)?(?:[eE][+-]?[0-9]+)?$/.test(value.trim())
  ) {
    throw new Error(
      `Expected non-empty Decimal string or null for '${fieldName}'`
    );
  }
  return value;
}

function asNullableNonNegativeDecimalString(
  value: unknown,
  fieldName: string
): string | null {
  const dec = asNullableDecimalString(value, fieldName);
  if (dec === null) {
    return null;
  }
  if (dec.trim().startsWith("-")) {
    throw new Error(`Expected non-negative Decimal string or null for '${fieldName}'`);
  }
  return dec;
}

function asNullableUnitIntervalDecimalString(
  value: unknown,
  fieldName: string
): string | null {
  const dec = asNullableNonNegativeDecimalString(value, fieldName);
  if (dec === null) {
    return null;
  }
  const numeric = Number(dec.trim());
  if (!Number.isFinite(numeric) || numeric < 0 || numeric > 1) {
    throw new Error(
      `Expected Decimal string in [0, 1] or null for '${fieldName}'`
    );
  }
  return dec;
}

function normalizeDecimalParts(raw: string): {
  isZero: boolean;
  adjustedExp: number;
  trimmedSig: string;
} {
  const match = /^([0-9]+)(?:\.([0-9]+))?(?:[eE]([+-]?[0-9]+))?$/.exec(
    raw.trim()
  );
  if (!match) {
    throw new Error(`Invalid non-negative decimal string '${raw}'`);
  }
  const intPart = match[1];
  const fracPart = match[2] ?? "";
  const explicitExp = match[3] ? Number(match[3]) : 0;
  const rawDigits = `${intPart}${fracPart}`.replace(/^0+/, "");
  if (rawDigits.length === 0) {
    return { isZero: true, adjustedExp: 0, trimmedSig: "0" };
  }
  const trimmedSig = rawDigits.replace(/0+$/, "");
  const leadingZerosBeforeTrim = rawDigits.length - trimmedSig.length;
  const adjustedExp = explicitExp - fracPart.length + leadingZerosBeforeTrim;
  return { isZero: false, adjustedExp, trimmedSig };
}

function compareNonNegativeDecimalStrings(a: string, b: string): number {
  const pa = normalizeDecimalParts(a);
  const pb = normalizeDecimalParts(b);
  if (pa.isZero && pb.isZero) {
    return 0;
  }
  if (pa.isZero) {
    return -1;
  }
  if (pb.isZero) {
    return 1;
  }
  const magA = pa.adjustedExp + pa.trimmedSig.length;
  const magB = pb.adjustedExp + pb.trimmedSig.length;
  if (magA !== magB) {
    return magA < magB ? -1 : 1;
  }
  const maxLen = Math.max(pa.trimmedSig.length, pb.trimmedSig.length);
  const aPadded = pa.trimmedSig.padEnd(maxLen, "0");
  const bPadded = pb.trimmedSig.padEnd(maxLen, "0");
  if (aPadded === bPadded) {
    return 0;
  }
  return aPadded < bPadded ? -1 : 1;
}

function asNullableScoreDecimalString(
  value: unknown,
  fieldName: string
): string | null {
  const dec = asNullableNonNegativeDecimalString(value, fieldName);
  if (dec === null) {
    return null;
  }
  if (
    compareNonNegativeDecimalStrings(dec, "0") < 0 ||
    compareNonNegativeDecimalStrings(dec, "100") > 0
  ) {
    throw new Error(`Expected Decimal string in [0, 100] for '${fieldName}'`);
  }
  return dec;
}

function asNullableGradeBand(
  value: unknown,
  fieldName: string
): GradeBand | null {
  if (value === null) {
    return null;
  }
  const grade = asString(value, fieldName);
  if (!GRADE_BANDS.has(grade as GradeBand)) {
    throw new Error(`Invalid grade band '${grade}' for '${fieldName}'`);
  }
  return grade as GradeBand;
}

function asNullableNonNegativeInt(
  value: unknown,
  fieldName: string
): number | null {
  if (value === null) {
    return null;
  }
  if (typeof value !== "number" || !Number.isInteger(value) || value < 0) {
    throw new Error(
      `Expected non-negative integer or null for '${fieldName}'`
    );
  }
  return value;
}

function asStringArray(value: unknown, fieldName: string): string[] {
  if (!Array.isArray(value)) {
    throw new Error(`Expected array for '${fieldName}'`);
  }
  return value.map((item, idx) => asString(item, `${fieldName}[${idx}]`));
}

function asStringRecord(
  value: unknown,
  fieldName: string
): Record<string, string> {
  if (!isPlainObject(value)) {
    throw new Error(`Expected object for '${fieldName}'`);
  }
  const result: Record<string, string> = {};
  for (const [key, entry] of Object.entries(value)) {
    result[key] = asString(entry, `${fieldName}.${key}`);
  }
  return result;
}

function parseIngredientNode(
  raw: unknown,
  path: string
): IngredientNodeResponse {
  if (!isPlainObject(raw)) {
    throw new Error(`Expected object for ${path}`);
  }
  if (typeof raw.position !== "number" || !Number.isInteger(raw.position)) {
    throw new Error(`Expected integer position for ${path}`);
  }
  if (!Array.isArray(raw.sub_ingredients)) {
    throw new Error(`Expected array for ${path}.sub_ingredients`);
  }
  let quantity: string | null | undefined;
  if (raw.quantity !== undefined) {
    quantity = asNullableString(raw.quantity, `${path}.quantity`);
  }
  let isInTaxonomy: boolean | null | undefined;
  if (raw.is_in_taxonomy !== undefined) {
    if (raw.is_in_taxonomy !== null && typeof raw.is_in_taxonomy !== "boolean") {
      throw new Error(`Expected boolean or null for ${path}.is_in_taxonomy`);
    }
    isInTaxonomy = raw.is_in_taxonomy;
  }

  return {
    position: raw.position,
    id: asNullableString(raw.id, `${path}.id`),
    text: asNullableString(raw.text, `${path}.text`),
    percent: asNullableNonNegativeDecimalString(raw.percent, `${path}.percent`),
    percent_estimate: asNullableNonNegativeDecimalString(
      raw.percent_estimate,
      `${path}.percent_estimate`
    ),
    percent_min: asNullableNonNegativeDecimalString(
      raw.percent_min,
      `${path}.percent_min`
    ),
    percent_max: asNullableNonNegativeDecimalString(
      raw.percent_max,
      `${path}.percent_max`
    ),
    raw_percentages: asStringRecord(
      raw.raw_percentages,
      `${path}.raw_percentages`
    ),
    vegan: asNullableString(raw.vegan, `${path}.vegan`),
    vegetarian: asNullableString(raw.vegetarian, `${path}.vegetarian`),
    from_palm_oil: asNullableString(raw.from_palm_oil, `${path}.from_palm_oil`),
    ...(quantity !== undefined ? { quantity } : {}),
    ...(isInTaxonomy !== undefined ? { is_in_taxonomy: isInTaxonomy } : {}),
    sub_ingredients: raw.sub_ingredients.map((child, idx) =>
      parseIngredientNode(child, `${path}.sub_ingredients[${idx}]`)
    ),
  };
}

function parseNutritionValue(
  raw: unknown,
  idx: number
): NutritionValueResponse {
  if (!isPlainObject(raw)) {
    throw new Error(`Expected object for nutrition.facts[${idx}]`);
  }
  const basis = asString(raw.basis, `nutrition.facts[${idx}].basis`);
  if (!NUTRITION_BASES.has(basis as NutritionBasis)) {
    throw new Error(`Invalid basis '${basis}'`);
  }
  const dataState = asString(
    raw.data_state,
    `nutrition.facts[${idx}].data_state`
  );
  if (!NUTRITION_STATES.has(dataState as NutritionDataState)) {
    throw new Error(`Invalid data_state '${dataState}'`);
  }
  const valueOrigin = asString(
    raw.value_origin,
    `nutrition.facts[${idx}].value_origin`
  );
  if (!NUTRITION_ORIGINS.has(valueOrigin as NutritionValueOrigin)) {
    throw new Error(`Invalid value_origin '${valueOrigin}'`);
  }

  return {
    nutrient_key: asString(
      raw.nutrient_key,
      `nutrition.facts[${idx}].nutrient_key`
    ),
    basis: basis as NutritionBasis,
    value: asNullableNonNegativeDecimalString(
      raw.value,
      `nutrition.facts[${idx}].value`
    ),
    reported_value: asNullableNonNegativeDecimalString(
      raw.reported_value,
      `nutrition.facts[${idx}].reported_value`
    ),
    unit: asNullableString(raw.unit, `nutrition.facts[${idx}].unit`),
    data_state: dataState as NutritionDataState,
    value_origin: valueOrigin as NutritionValueOrigin,
    source_name: asString(
      raw.source_name,
      `nutrition.facts[${idx}].source_name`
    ),
    raw_value_text: asNullableString(
      raw.raw_value_text,
      `nutrition.facts[${idx}].raw_value_text`
    ),
    raw_unit: asNullableString(raw.raw_unit, `nutrition.facts[${idx}].raw_unit`),
    issue: asNullableString(raw.issue, `nutrition.facts[${idx}].issue`),
  };
}

function parseIngredientStatement(
  raw: unknown,
  idx: number
): ProductIngredientResponse {
  if (!isPlainObject(raw)) {
    throw new Error(`Expected object for ingredients[${idx}]`);
  }
  const parseStatus = asString(
    raw.parse_status,
    `ingredients[${idx}].parse_status`
  );
  if (!INGREDIENT_STATUSES.has(parseStatus as IngredientParseStatus)) {
    throw new Error(`Invalid parse_status '${parseStatus}'`);
  }
  let parsedItems: IngredientNodeResponse[] | null = null;
  if (raw.parsed_items !== null) {
    if (!Array.isArray(raw.parsed_items)) {
      throw new Error(`Expected array or null for ingredients[${idx}].parsed_items`);
    }
    parsedItems = raw.parsed_items.map((node, nodeIdx) =>
      parseIngredientNode(node, `ingredients[${idx}].parsed_items[${nodeIdx}]`)
    );
  }

  return {
    language: asString(raw.language, `ingredients[${idx}].language`),
    raw_text: asNullableString(raw.raw_text, `ingredients[${idx}].raw_text`),
    parse_status: parseStatus as IngredientParseStatus,
    source_name: asString(raw.source_name, `ingredients[${idx}].source_name`),
    parsed_items: parsedItems,
  };
}

function parseAllergenItem(raw: unknown, idx: number): AllergenItemResponse {
  if (!isPlainObject(raw)) {
    throw new Error(`Expected object for allergens.items[${idx}]`);
  }
  const status = asString(raw.status, `allergens.items[${idx}].status`);
  if (!ALLERGEN_STATUSES.has(status as AllergenStatus)) {
    throw new Error(`Invalid allergen status '${status}'`);
  }
  const source = asString(raw.source, `allergens.items[${idx}].source`);
  if (!ALLERGEN_SOURCES.has(source as AllergenSource)) {
    throw new Error(`Invalid allergen source '${source}'`);
  }

  return {
    allergen_tag: asString(
      raw.allergen_tag,
      `allergens.items[${idx}].allergen_tag`
    ),
    allergen_name: asString(
      raw.allergen_name,
      `allergens.items[${idx}].allergen_name`
    ),
    status: status as AllergenStatus,
    source: source as AllergenSource,
    raw_tag: asNullableString(raw.raw_tag, `allergens.items[${idx}].raw_tag`),
  };
}

function parseProductScoring(raw: unknown): ProductScoringResponse {
  if (!isPlainObject(raw)) {
    throw new Error("Expected object or null for 'scoring'");
  }
  const engineVersion = asString(raw.engine_version, "scoring.engine_version");
  if (!SCORING_ENGINE_VERSIONS.has(engineVersion as ScoringEngineVersion)) {
    throw new Error(`Invalid scoring.engine_version '${engineVersion}'`);
  }
  if (typeof raw.scoreable !== "boolean") {
    throw new Error("Expected boolean for 'scoring.scoreable'");
  }
  if (typeof raw.is_interval !== "boolean") {
    throw new Error("Expected boolean for 'scoring.is_interval'");
  }
  if (typeof raw.protein_capped !== "boolean") {
    throw new Error("Expected boolean for 'scoring.protein_capped'");
  }

  let profile: ScoringProfile | null = null;
  if (raw.profile !== null) {
    const rawProfile = asString(raw.profile, "scoring.profile");
    if (engineVersion === "v3.0.0") {
      if (!GOVERNED_V3_PROFILE_REGEX.test(rawProfile)) {
        throw new Error(`Invalid v3.0.0 scoring.profile '${rawProfile}'`);
      }
    } else if (!LEGACY_SCORING_PROFILES.has(rawProfile)) {
      throw new Error(`Invalid scoring.profile '${rawProfile}'`);
    }
    profile = rawProfile;
  }

  let engineFamily: EngineFamily | null = null;
  if (raw.engine_family !== undefined && raw.engine_family !== null) {
    const rawFamily = asString(raw.engine_family, "scoring.engine_family");
    if (!ENGINE_FAMILIES.has(rawFamily as EngineFamily)) {
      throw new Error(`Invalid scoring.engine_family '${rawFamily}'`);
    }
    engineFamily = rawFamily as EngineFamily;
  }

  let scoreabilityTier: ScoreabilityTier | null = null;
  if (raw.scoreability_tier !== undefined && raw.scoreability_tier !== null) {
    const rawScoreability = asString(raw.scoreability_tier, "scoring.scoreability_tier");
    if (!SCOREABILITY_TIERS.has(rawScoreability as ScoreabilityTier)) {
      throw new Error(`Invalid scoring.scoreability_tier '${rawScoreability}'`);
    }
    scoreabilityTier = rawScoreability as ScoreabilityTier;
  }

  const profileLabel =
    raw.profile_label === undefined
      ? null
      : asNullableString(raw.profile_label, "scoring.profile_label");

  let basis: ScoringBasis | null = null;
  if (raw.basis !== null) {
    const rawBasis = asString(raw.basis, "scoring.basis");
    if (!SCORING_BASES.has(rawBasis as ScoringBasis)) {
      throw new Error(`Invalid scoring.basis '${rawBasis}'`);
    }
    basis = rawBasis as ScoringBasis;
  }

  let sugarBasis: SugarBasis | null = null;
  if (raw.sugar_basis !== null) {
    const rawSugarBasis = asString(raw.sugar_basis, "scoring.sugar_basis");
    if (!SUGAR_BASES.has(rawSugarBasis as SugarBasis)) {
      throw new Error(`Invalid scoring.sugar_basis '${rawSugarBasis}'`);
    }
    sugarBasis = rawSugarBasis as SugarBasis;
  }

  let classificationDomain: ClassificationDomain | null = null;
  if (
    raw.classification_domain !== undefined &&
    raw.classification_domain !== null
  ) {
    const rawDomain = asString(
      raw.classification_domain,
      "scoring.classification_domain"
    );
    if (!CLASSIFICATION_DOMAINS.has(rawDomain as ClassificationDomain)) {
      throw new Error(`Invalid scoring.classification_domain '${rawDomain}'`);
    }
    classificationDomain = rawDomain as ClassificationDomain;
  }

  const categoryId =
    raw.category_id === undefined
      ? null
      : asNullableString(raw.category_id, "scoring.category_id");

  let policyStatus: PolicyStatus | null = null;
  if (raw.policy_status !== undefined && raw.policy_status !== null) {
    const rawPolicy = asString(raw.policy_status, "scoring.policy_status");
    if (!POLICY_STATUSES.has(rawPolicy as PolicyStatus)) {
      throw new Error(`Invalid scoring.policy_status '${rawPolicy}'`);
    }
    policyStatus = rawPolicy as PolicyStatus;
  }

  const score = asNullableScoreDecimalString(raw.score, "scoring.score");
  const scoreMin = asNullableScoreDecimalString(
    raw.score_min,
    "scoring.score_min"
  );
  const scoreMax = asNullableScoreDecimalString(
    raw.score_max,
    "scoring.score_max"
  );
  const grade = asNullableGradeBand(raw.grade, "scoring.grade");
  const gradeMin = asNullableGradeBand(raw.grade_min, "scoring.grade_min");
  const gradeMax = asNullableGradeBand(raw.grade_max, "scoring.grade_max");
  const withholdingReason = asNullableString(
    raw.withholding_reason,
    "scoring.withholding_reason"
  );

  if (!raw.scoreable) {
    if (!withholdingReason || withholdingReason.trim() === "") {
      throw new Error(
        "Withheld scoring payload must include non-empty 'scoring.withholding_reason'"
      );
    }
    if (raw.is_interval) {
      throw new Error("Withheld scoring payload cannot set 'scoring.is_interval' to true");
    }
    if (
      score !== null ||
      scoreMin !== null ||
      scoreMax !== null ||
      grade !== null ||
      gradeMin !== null ||
      gradeMax !== null
    ) {
      throw new Error("Withheld scoring payload must leave scores and grades null");
    }
  } else {
    if (withholdingReason !== null) {
      throw new Error("Scoreable payload must have null 'scoring.withholding_reason'");
    }
    if (!raw.is_interval) {
      if (score === null || grade === null) {
        throw new Error(
          "Point scoring payload must define both 'scoring.score' and 'scoring.grade'"
        );
      }
      if (
        scoreMin !== null ||
        scoreMax !== null ||
        gradeMin !== null ||
        gradeMax !== null
      ) {
        throw new Error("Point scoring payload must leave interval fields null");
      }
    } else {
      if (score !== null) {
        throw new Error("Interval scoring payload must leave point score null");
      }
      if (
        scoreMin === null ||
        scoreMax === null ||
        gradeMin === null ||
        gradeMax === null
      ) {
        throw new Error(
          "Interval scoring payload must define score_min, score_max, grade_min, and grade_max"
        );
      }
      if (compareNonNegativeDecimalStrings(scoreMin, scoreMax) >= 0) {
        throw new Error("Interval scoring payload must satisfy score_min < score_max");
      }
      if (gradeMin === gradeMax && grade !== null && grade !== gradeMin) {
        throw new Error(
          "Single-band interval payload must match grade_min/grade_max when grade is set"
        );
      }
      if (gradeMin !== gradeMax && grade !== null) {
        throw new Error(
          "Multi-band interval scoring payload must leave point grade null"
        );
      }
    }
  }

  let coverageTier: CoverageTier | null = null;
  if (raw.coverage_tier !== undefined && raw.coverage_tier !== null) {
    const rawTier = asString(raw.coverage_tier, "scoring.coverage_tier");
    if (!COVERAGE_TIERS.has(rawTier as CoverageTier)) {
      throw new Error(`Invalid scoring.coverage_tier '${rawTier}'`);
    }
    coverageTier = rawTier as CoverageTier;
  }

  let evaluationPathway: EvaluationPathway = "deterministic";
  if (raw.evaluation_pathway !== undefined) {
    const rawPathway = asString(
      raw.evaluation_pathway,
      "scoring.evaluation_pathway"
    );
    if (!EVALUATION_PATHWAYS.has(rawPathway as EvaluationPathway)) {
      throw new Error(`Invalid scoring.evaluation_pathway '${rawPathway}'`);
    }
    evaluationPathway = rawPathway as EvaluationPathway;
  }

  const aiMethodologyVersion =
    raw.ai_methodology_version === undefined
      ? null
      : asNullableString(
          raw.ai_methodology_version,
          "scoring.ai_methodology_version"
        );
  const categoryResolutionExplanation =
    raw.category_resolution_explanation === undefined
      ? null
      : asNullableString(
          raw.category_resolution_explanation,
          "scoring.category_resolution_explanation"
        );
  const categoryEvidenceCitations =
    raw.category_evidence_citations === undefined
      ? []
      : parseCategoryEvidenceCitations(
          raw.category_evidence_citations,
          "scoring.category_evidence_citations"
        );

  if (evaluationPathway === "deterministic") {
    if (aiMethodologyVersion !== null) {
      throw new Error(
        "Deterministic scoring response must not set scoring.ai_methodology_version"
      );
    }
    if (categoryResolutionExplanation !== null) {
      throw new Error(
        "Deterministic scoring response must not set scoring.category_resolution_explanation"
      );
    }
    if (categoryEvidenceCitations.length > 0) {
      throw new Error(
        "Deterministic scoring response must not include scoring.category_evidence_citations"
      );
    }
  } else {
    if (!raw.scoreable) {
      throw new Error("AI-assisted scoring response must be scoreable");
    }
    if (
      aiMethodologyVersion === null ||
      aiMethodologyVersion.trim().length === 0
    ) {
      throw new Error(
        "AI-assisted scoring response must define scoring.ai_methodology_version"
      );
    }
  }

  return {
    engine_version: engineVersion as ScoringEngineVersion,
    scoreable: raw.scoreable,
    profile,
    engine_family: engineFamily,
    scoreability_tier: scoreabilityTier,
    profile_label: profileLabel,
    basis,
    sugar_basis: sugarBasis,
    is_interval: raw.is_interval,
    score,
    score_min: scoreMin,
    score_max: scoreMax,
    grade,
    grade_min: gradeMin,
    grade_max: gradeMax,
    withholding_reason: withholdingReason,
    missing_inputs: asStringArray(raw.missing_inputs, "scoring.missing_inputs"),
    warnings: asStringArray(raw.warnings, "scoring.warnings"),
    negative_points: asNullableNonNegativeInt(
      raw.negative_points,
      "scoring.negative_points"
    ),
    positive_points_min: asNullableNonNegativeInt(
      raw.positive_points_min,
      "scoring.positive_points_min"
    ),
    positive_points_max: asNullableNonNegativeInt(
      raw.positive_points_max,
      "scoring.positive_points_max"
    ),
    protein_capped: raw.protein_capped,
    classification_domain: classificationDomain,
    category_id: categoryId,
    policy_status: policyStatus,
    direct_coverage_percent:
      raw.direct_coverage_percent === undefined
        ? null
        : asNullableScoreDecimalString(
            raw.direct_coverage_percent,
            "scoring.direct_coverage_percent"
          ),
    effective_coverage_percent:
      raw.effective_coverage_percent === undefined
        ? null
        : asNullableScoreDecimalString(
            raw.effective_coverage_percent,
            "scoring.effective_coverage_percent"
          ),
    coverage_tier: coverageTier,
    available_dimensions_count:
      raw.available_dimensions_count === undefined
        ? null
        : asNullableNonNegativeInt(
            raw.available_dimensions_count,
            "scoring.available_dimensions_count"
          ),
    total_dimensions_count:
      raw.total_dimensions_count === undefined
        ? null
        : asNullableNonNegativeInt(
            raw.total_dimensions_count,
            "scoring.total_dimensions_count"
          ),
    dimension_breakdown:
      raw.dimension_breakdown === undefined || raw.dimension_breakdown === null
        ? undefined
        : asStringRecord(raw.dimension_breakdown, "scoring.dimension_breakdown"),
    score_floor:
      raw.score_floor === undefined
        ? null
        : asNullableScoreDecimalString(raw.score_floor, "scoring.score_floor"),
    score_ceiling:
      raw.score_ceiling === undefined
        ? null
        : asNullableScoreDecimalString(raw.score_ceiling, "scoring.score_ceiling"),
    explanation_summary:
      raw.explanation_summary === undefined
        ? null
        : asNullableString(
            raw.explanation_summary,
            "scoring.explanation_summary"
          ),
    evaluation_pathway: evaluationPathway,
    ai_methodology_version: aiMethodologyVersion,
    category_resolution_explanation: categoryResolutionExplanation,
    category_evidence_citations: categoryEvidenceCitations,
    computed_at: asString(raw.computed_at, "scoring.computed_at"),
    disclaimer: asString(raw.disclaimer, "scoring.disclaimer"),
  };
}

export function parseProductResponse(payload: unknown): ProductResponse {
  if (!isPlainObject(payload)) {
    throw new Error("Unexpected product response: expected a JSON object");
  }
  if (payload.product_type !== "food") {
    throw new Error(
      `Unexpected product response: unsupported product_type '${String(payload.product_type)}'`
    );
  }

  let barcodeFormat: BarcodeFormat | null = null;
  if (payload.barcode_format !== null) {
    const rawFormat = asString(payload.barcode_format, "barcode_format");
    if (!BARCODE_FORMATS.has(rawFormat as BarcodeFormat)) {
      throw new Error(`Invalid barcode_format '${rawFormat}'`);
    }
    barcodeFormat = rawFormat as BarcodeFormat;
  }

  if (!isPlainObject(payload.identity)) {
    throw new Error("Expected object for 'identity'");
  }
  if (!isPlainObject(payload.nutrition) || !Array.isArray(payload.nutrition.facts)) {
    throw new Error("Expected object with facts[] for 'nutrition'");
  }
  if (!Array.isArray(payload.ingredients)) {
    throw new Error("Expected array for 'ingredients'");
  }
  if (
    !isPlainObject(payload.allergens) ||
    !Array.isArray(payload.allergens.items) ||
    !Array.isArray(payload.allergens.conflicts)
  ) {
    throw new Error("Expected items[] and conflicts[] for 'allergens'");
  }
  if (!isPlainObject(payload.data_quality)) {
    throw new Error("Expected object for 'data_quality'");
  }
  if (!isPlainObject(payload.provenance)) {
    throw new Error("Expected object for 'provenance'");
  }

  const sourceStatus = asString(
    payload.provenance.source_status,
    "provenance.source_status"
  );
  if (!SOURCE_STATUSES.has(sourceStatus as SourceRecordStatus)) {
    throw new Error(`Invalid provenance.source_status '${sourceStatus}'`);
  }
  const lastRefreshStatus = asString(
    payload.provenance.last_refresh_status,
    "provenance.last_refresh_status"
  );
  if (!REFRESH_STATUSES.has(lastRefreshStatus as SourceRefreshStatus)) {
    throw new Error(
      `Invalid provenance.last_refresh_status '${lastRefreshStatus}'`
    );
  }
  const cacheStatus = asString(
    payload.provenance.cache_status,
    "provenance.cache_status"
  );
  if (!CACHE_STATUSES.has(cacheStatus as LookupCacheStatus)) {
    throw new Error(`Invalid provenance.cache_status '${cacheStatus}'`);
  }
  if (typeof payload.provenance.freshness_warning !== "boolean") {
    throw new Error("Expected boolean for 'provenance.freshness_warning'");
  }
  if (
    payload.provenance.source_schema_version !== null &&
    (typeof payload.provenance.source_schema_version !== "number" ||
      !Number.isInteger(payload.provenance.source_schema_version))
  ) {
    throw new Error(
      "Expected integer or null for 'provenance.source_schema_version'"
    );
  }

  const conflicts = payload.allergens.conflicts.map((raw, idx) => {
    if (!isPlainObject(raw)) {
      throw new Error(`Expected object for allergens.conflicts[${idx}]`);
    }
    const statuses = asStringArray(
      raw.statuses,
      `allergens.conflicts[${idx}].statuses`
    );
    if (
      statuses.length < 2 ||
      !statuses.every((st) => ALLERGEN_STATUSES.has(st as AllergenStatus))
    ) {
      throw new Error(`Invalid statuses in allergens.conflicts[${idx}]`);
    }
    const sources = asStringArray(
      raw.sources,
      `allergens.conflicts[${idx}].sources`
    );
    if (!sources.every((src) => ALLERGEN_SOURCES.has(src as AllergenSource))) {
      throw new Error(`Invalid sources in allergens.conflicts[${idx}]`);
    }
    return {
      allergen_tag: asString(
        raw.allergen_tag,
        `allergens.conflicts[${idx}].allergen_tag`
      ),
      allergen_name: asString(
        raw.allergen_name,
        `allergens.conflicts[${idx}].allergen_name`
      ),
      statuses: statuses as AllergenStatus[],
      sources: sources as AllergenSource[],
    };
  });

  const scoring =
    payload.scoring === undefined || payload.scoring === null
      ? null
      : parseProductScoring(payload.scoring);

  return {
    gtin14: asString(payload.gtin14, "gtin14"),
    barcode: asString(payload.barcode, "barcode"),
    barcode_format: barcodeFormat,
    product_type: "food",
    identity: {
      name: asNullableString(payload.identity.name, "identity.name"),
      brand: asNullableString(payload.identity.brand, "identity.brand"),
      generic_name: asNullableString(
        payload.identity.generic_name,
        "identity.generic_name"
      ),
      quantity_text: asNullableString(
        payload.identity.quantity_text,
        "identity.quantity_text"
      ),
      serving_size_text: asNullableString(
        payload.identity.serving_size_text,
        "identity.serving_size_text"
      ),
      serving_quantity: asNullableNonNegativeDecimalString(
        payload.identity.serving_quantity,
        "identity.serving_quantity"
      ),
      serving_quantity_unit: asNullableString(
        payload.identity.serving_quantity_unit,
        "identity.serving_quantity_unit"
      ),
      image_url: asNullableString(
        payload.identity.image_url,
        "identity.image_url"
      ),
      image_thumb_url: asNullableString(
        payload.identity.image_thumb_url,
        "identity.image_thumb_url"
      ),
      primary_lang: asNullableString(
        payload.identity.primary_lang,
        "identity.primary_lang"
      ),
      countries_tags: asStringArray(
        payload.identity.countries_tags,
        "identity.countries_tags"
      ),
      languages_tags: asStringArray(
        payload.identity.languages_tags,
        "identity.languages_tags"
      ),
      categories_tags:
        payload.identity.categories_tags === undefined ||
        payload.identity.categories_tags === null
          ? []
          : asStringArray(
              payload.identity.categories_tags,
              "identity.categories_tags"
            ),
    },
    nutrition: {
      facts: payload.nutrition.facts.map((item, idx) =>
        parseNutritionValue(item, idx)
      ),
      missing_fields: asStringArray(
        payload.nutrition.missing_fields,
        "nutrition.missing_fields"
      ),
    },
    ingredients: payload.ingredients.map((item, idx) =>
      parseIngredientStatement(item, idx)
    ),
    allergens: {
      items: payload.allergens.items.map((item, idx) =>
        parseAllergenItem(item, idx)
      ),
      conflicts,
    },
    scoring,
    data_quality: {
      source_completeness_score: asNullableUnitIntervalDecimalString(
        payload.data_quality.source_completeness_score,
        "data_quality.source_completeness_score"
      ),
      source_completeness_origin: asNullableString(
        payload.data_quality.source_completeness_origin,
        "data_quality.source_completeness_origin"
      ),
      field_states: asStringRecord(
        payload.data_quality.field_states,
        "data_quality.field_states"
      ),
      warnings: asStringArray(
        payload.data_quality.warnings,
        "data_quality.warnings"
      ),
      errors: asStringArray(payload.data_quality.errors, "data_quality.errors"),
    },
    provenance: {
      source_name: asString(
        payload.provenance.source_name,
        "provenance.source_name"
      ),
      source_api_version: asString(
        payload.provenance.source_api_version,
        "provenance.source_api_version"
      ),
      source_product_id: asString(
        payload.provenance.source_product_id,
        "provenance.source_product_id"
      ),
      source_schema_version:
        payload.provenance.source_schema_version === null
          ? null
          : (payload.provenance.source_schema_version as number),
      source_language: asNullableString(
        payload.provenance.source_language,
        "provenance.source_language"
      ),
      source_last_modified_at: asNullableString(
        payload.provenance.source_last_modified_at,
        "provenance.source_last_modified_at"
      ),
      retrieved_at: asString(
        payload.provenance.retrieved_at,
        "provenance.retrieved_at"
      ),
      normalized_at: asString(
        payload.provenance.normalized_at,
        "provenance.normalized_at"
      ),
      expires_at: asString(
        payload.provenance.expires_at,
        "provenance.expires_at"
      ),
      source_status: sourceStatus as SourceRecordStatus,
      last_refresh_status: lastRefreshStatus as SourceRefreshStatus,
      cache_status: cacheStatus as LookupCacheStatus,
      freshness_warning: payload.provenance.freshness_warning,
      stale_reason: asNullableString(
        payload.provenance.stale_reason,
        "provenance.stale_reason"
      ),
      attribution: asString(
        payload.provenance.attribution,
        "provenance.attribution"
      ),
      disclaimer: asString(
        payload.provenance.disclaimer,
        "provenance.disclaimer"
      ),
    },
  };
}

export function resolveMobileApiBaseUrl(overrideUrl?: string | null): string {
  const custom = overrideUrl?.trim();
  if (custom && (custom.startsWith("http://") || custom.startsWith("https://"))) {
    return custom.replace(/\/+$/, "");
  }
  const envUrl = process.env.EXPO_PUBLIC_API_URL?.trim();
  if (envUrl && (envUrl.startsWith("http://") || envUrl.startsWith("https://"))) {
    return envUrl.replace(/\/+$/, "");
  }
  return DEFAULT_MOBILE_API_BASE_URL;
}

export function parseRetryAfterHeader(rawHeader: string | null): number | null {
  if (!rawHeader) {
    return null;
  }
  const trimmed = rawHeader.trim();
  if (/^[0-9]+$/.test(trimmed)) {
    const secs = Number(trimmed);
    return Number.isFinite(secs) && secs >= 0 ? secs : null;
  }
  const parsedMs = Date.parse(trimmed);
  if (!Number.isNaN(parsedMs)) {
    const deltaSeconds = Math.ceil((parsedMs - Date.now()) / 1000);
    return deltaSeconds > 0 ? deltaSeconds : 0;
  }
  return null;
}

function classifyErrorResponse(
  status: number,
  body: ErrorResponse,
  retryAfterHeader: string | null
): ProductLookupResult {
  const code = body.error.code;
  const detailsRetry =
    body.error.details && typeof body.error.details.retry_after_seconds === "number"
      ? body.error.details.retry_after_seconds
      : null;
  const retryAfterSeconds = parseRetryAfterHeader(retryAfterHeader) ?? detailsRetry;

  let kind: ProductLookupErrorKind = "internal_error";
  if (status === 422 || code === "INVALID_BARCODE") {
    kind = "invalid_barcode";
  } else if (status === 404 && code === "NON_FOOD_PRODUCT") {
    kind = "non_food";
  } else if (status === 404) {
    kind = "not_found";
  } else if (status === 429 && code === "HTTP_RATE_LIMITED") {
    kind = "http_rate_limited";
  } else if (status === 429 && code === "UPSTREAM_RATE_LIMITED") {
    kind = "upstream_rate_limited";
  } else if (status === 429) {
    kind = "local_rate_limited";
  } else if (status === 504 || code === "UPSTREAM_TIMEOUT") {
    kind = "upstream_timeout";
  } else if (status === 502 || code === "UPSTREAM_MALFORMED") {
    kind = "upstream_malformed";
  } else if (status === 503 || code === "UPSTREAM_UNAVAILABLE") {
    kind = "upstream_unavailable";
  }

  return {
    ok: false,
    status,
    kind,
    error: body.error,
    retryAfterSeconds,
  };
}

export interface FetchProductOptions {
  baseUrl?: string;
  fetchImpl?: typeof fetch;
  timeoutMs?: number;
}

export async function fetchProductByBarcode(
  barcode: string,
  options: FetchProductOptions = {}
): Promise<ProductLookupResult> {
  const baseUrl = resolveMobileApiBaseUrl(options.baseUrl);
  const fetchFn = options.fetchImpl ?? fetch;
  const timeoutMs = options.timeoutMs ?? 12000;
  const encoded = encodeURIComponent(barcode.trim());
  const url = `${baseUrl}/api/v1/products/${encoded}`;

  const controller = typeof AbortController !== "undefined" ? new AbortController() : null;
  const timer =
    controller !== null ? setTimeout(() => controller.abort(), timeoutMs) : null;

  try {
    const response = await fetchFn(url, {
      method: "GET",
      headers: { Accept: "application/json" },
      ...(controller ? { signal: controller.signal } : {}),
    });
    const retryHeader = response.headers.get("Retry-After");

    let jsonBody: unknown;
    try {
      jsonBody = await response.json();
    } catch {
      return {
        ok: false,
        status: response.status,
        kind: "malformed_response",
        error: {
          code: "MALFORMED_JSON",
          message: "Received non-JSON response from product lookup service.",
          details: null,
        },
        retryAfterSeconds: parseRetryAfterHeader(retryHeader),
      };
    }

    if (response.ok) {
      try {
        const product = parseProductResponse(jsonBody);
        return { ok: true, status: 200, product };
      } catch (err) {
        return {
          ok: false,
          status: response.status,
          kind: "malformed_response",
          error: {
            code: "INVALID_PRODUCT_SCHEMA",
            message:
              err instanceof Error ? err.message : "Product response failed validation.",
            details: null,
          },
          retryAfterSeconds: null,
        };
      }
    }

    if (isPlainObject(jsonBody) && isPlainObject(jsonBody.error)) {
      const code =
        typeof jsonBody.error.code === "string"
          ? jsonBody.error.code
          : `HTTP_${response.status}`;
      const message =
        typeof jsonBody.error.message === "string"
          ? jsonBody.error.message
          : "Lookup request failed.";
      const details = isPlainObject(jsonBody.error.details)
        ? jsonBody.error.details
        : null;
      return classifyErrorResponse(
        response.status,
        { error: { code, message, details } },
        retryHeader
      );
    }

    return {
      ok: false,
      status: response.status,
      kind: "malformed_response",
      error: {
        code: `HTTP_${response.status}`,
        message: "Lookup service returned an unexpected error format.",
        details: null,
      },
      retryAfterSeconds: parseRetryAfterHeader(retryHeader),
    };
  } catch (err) {
    const isTimeout = err instanceof Error && err.name === "AbortError";
    return {
      ok: false,
      status: null,
      kind: isTimeout ? "upstream_timeout" : "network_error",
      error: {
        code: isTimeout ? "REQUEST_TIMEOUT" : "NETWORK_ERROR",
        message: isTimeout
          ? "Timed out waiting for the nutrition service."
          : "Unable to reach the nutrition service. Check your connection.",
        details: null,
      },
      retryAfterSeconds: null,
    };
  } finally {
    if (timer !== null) {
      clearTimeout(timer);
    }
  }
}

export interface MobileHealthCheckResult {
  reachable: boolean;
  service: string | null;
  version: string | null;
  database: "reachable" | "unreachable" | "unknown";
  errorMessage: string | null;
}

export async function checkBackendHealth(
  options: FetchProductOptions = {}
): Promise<MobileHealthCheckResult> {
  const baseUrl = resolveMobileApiBaseUrl(options.baseUrl);
  const fetchFn = options.fetchImpl ?? fetch;
  try {
    const res = await fetchFn(`${baseUrl}/health/ready`, {
      method: "GET",
      headers: { Accept: "application/json" },
    });
    const body = (await res.json().catch(() => null)) as Record<string, unknown> | null;
    if (body && typeof body.service === "string") {
      const db =
        body.database === "reachable" || body.database === "unreachable"
          ? body.database
          : "unknown";
      return {
        reachable: res.ok || res.status === 503,
        service: body.service,
        version: typeof body.version === "string" ? body.version : null,
        database: db,
        errorMessage: db === "unreachable" ? "Database temporarily unavailable" : null,
      };
    }
    return {
      reachable: false,
      service: null,
      version: null,
      database: "unknown",
      errorMessage: `Unexpected HTTP ${res.status}`,
    };
  } catch (err) {
    return {
      reachable: false,
      service: null,
      version: null,
      database: "unknown",
      errorMessage: err instanceof Error ? err.message : "Network request failed",
    };
  }
}
