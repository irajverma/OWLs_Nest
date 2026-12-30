/**
 * Pure presentation formatters for M1-Frontend.
 * Zero React/DOM dependencies, zero scoring, and strict preservation of
 * Decimal strings ("0.0000" stays zero; null stays unknown/unavailable).
 */

import type {
  AllergenConflictResponse,
  AllergenItemResponse,
  AllergenSource,
  AllergenStatus,
  CategoryEvidenceField,
  ClassificationDomain,
  CoverageTier,
  DataQualityResponse,
  DecimalString,
  EngineFamily,
  EvaluationPathway,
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
  ScoreabilityTier,
  ScoringEngineVersion,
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
  monounsaturated_fat: "Monounsaturated fat",
  polyunsaturated_fat: "Polyunsaturated fat",
  trans_fat: "Trans fat",
  cholesterol: "Cholesterol",
  carbohydrates: "Carbohydrates",
  sugars: "Sugars",
  added_sugars: "Added sugars",
  lactose: "Lactose",
  polyols: "Polyols",
  erythritol: "Erythritol",
  fiber: "Fiber",
  proteins: "Protein",
  salt: "Salt",
  sodium: "Sodium",
  caffeine: "Caffeine",
  calcium: "Calcium",
  iron: "Iron",
  potassium: "Potassium",
  alcohol: "Alcohol",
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

export interface FormattedNutritionRow {
  nutrientKey: string;
  label: string;
  basis: NutritionBasis;
  /** Exact backend decimal string when data_state === "known"; otherwise null. */
  value: DecimalString | null;
  /** Disclosed conflicting value string when data_state === "conflicting"; otherwise null. */
  reportedValue: DecimalString | null;
  unit: string | null;
  dataState: NutritionDataState;
  stateLabel: string;
  valueOrigin: NutritionValueOrigin;
  originLabel: string;
  sourceName: string;
  rawValueText: string | null;
  rawUnit: string | null;
  rawSourceLabel?: string | null;
  issue: string | null;
  issueLabel?: string | null;
  isZero: boolean;
  isAvailable: boolean;
  isConflicting: boolean;
  isInvalid: boolean;
  isMissingOrUnavailable: boolean;
  /** Explicit non-numeric placeholder for non-available states, or null when value is present. */
  unavailableLabel: string | null;
  /** Consumer-friendly unavailable text ("Information unavailable") for missing states. */
  consumerUnavailableLabel: string | null;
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
  /** True when at least one declared allergen-specific `free_from` claim exists. */
  hasDeclaredFreeFromItems: boolean;
  /** True when trace/may-contain coverage is absent and product is not verified free-from. */
  hasMissingTraceCoverage: boolean;
  /** True when any displayed allergen claim has source === "inferred". */
  hasInferredClaims: boolean;
  /**
   * True ONLY when declared `free_from` claims exist AND zero `contains`,
   * `may_contain`, `unknown`, or conflict claims are present.
   */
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
  /** Exact backend decimal string (0-1) or null — Open Food Facts checklist only. */
  sourceCompletenessScore: DecimalString | null;
  /** Clean percentage label derived solely for display, or null when score is null. */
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

export function formatValueOriginLabel(origin: NutritionValueOrigin): string {
  return ORIGIN_LABELS[origin];
}

export function formatBasisLabel(basis: NutritionBasis): string {
  return BASIS_LABELS[basis];
}

export function isDecimalZeroString(value: DecimalString | null): boolean {
  if (value === null) {
    return false;
  }
  return /^0(?:\.0+)?$/.test(value.trim());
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
    "Value is above the 100 g physical limit per 100 g and wasn't shown.",
  negative_value:
    "Negative nutrition value isn't valid and wasn't shown.",
  unsupported_unit:
    "Measurement unit couldn't be read and wasn't shown.",
  non_numeric_value:
    "Reported value wasn't a valid number.",
  numeric_overflow:
    "Value fell outside normal limits and wasn't shown.",
  excessive_decimal_precision:
    "Reported number format couldn't be read cleanly.",
  salt_sodium_mismatch:
    "Salt and sodium numbers disagree — check the package.",
  energy_kcal_kj_mismatch:
    "Calories in kcal and kJ disagree — check the package.",
  sugars_exceeds_carbohydrates:
    "Sugar is listed higher than total carbs — check the package.",
  saturated_fat_exceeds_fat:
    "Saturated fat is listed higher than total fat — check the package.",
  duplicate_canonical_key_collision:
    "Duplicate nutrition numbers disagree — check the package.",
  duplicate_canonical_key_consistent:
    "Matching duplicate entries combined cleanly.",
  derived_from_salt: "Calculated from reported salt (salt ÷ 2.5).",
  derived_from_sodium: "Calculated from reported sodium (sodium × 2.5).",
  derived_from_energy_kcal: "Calculated from reported calories (kcal × 4.184).",
  derived_from_energy_kj: "Calculated from reported energy (kJ ÷ 4.184).",
};

const SUBGRAM_DISPLAY_UNITS = new Set(["mg", "mcg", "\u00b5g", "\u03bcg", "ug"]);
const NUMERIC_DECIMAL_TEXT_RE = /^-?[0-9]+(?:\.[0-9]+)?$/;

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

function normalizeDecimalComparisonKey(raw: string | null): string | null {
  if (!raw) {
    return null;
  }
  const trimmed = raw.trim();
  if (!NUMERIC_DECIMAL_TEXT_RE.test(trimmed)) {
    return null;
  }
  const negative = trimmed.startsWith("-");
  const unsigned = negative ? trimmed.slice(1) : trimmed;
  const [rawInt, rawFrac = ""] = unsigned.split(".");
  const intPart = rawInt.replace(/^0+/, "") || "0";
  const fracPart = rawFrac.replace(/0+$/, "");
  if (intPart === "0" && fracPart === "") {
    return "0";
  }
  const sign = negative ? "-" : "";
  return fracPart ? `${sign}${intPart}.${fracPart}` : `${sign}${intPart}`;
}

function sameDecimalValueText(
  rawText: string | null,
  normalizedValue: string | null
): boolean {
  const a = normalizeDecimalComparisonKey(rawText);
  const b = normalizeDecimalComparisonKey(normalizedValue);
  return a !== null && b !== null && a === b;
}

function formatWithDisplayUnitNote(
  canonicalText: string,
  rawUnit: string | null
): string {
  if (
    rawUnit &&
    SUBGRAM_DISPLAY_UNITS.has(rawUnit.toLowerCase()) &&
    !canonicalText.includes("(_value:")
  ) {
    return `${canonicalText} (label display unit: ${rawUnit})`;
  }
  return canonicalText;
}

export function formatNutritionRawSourceLabel(input: {
  isInvalid: boolean;
  isAvailable: boolean;
  value: DecimalString | null;
  unit: string | null;
  rawValueText: string | null;
  rawUnit: string | null;
  issue?: string | null;
}): string | null {
  if (input.rawValueText === null) {
    return null;
  }
  const rawText = input.rawValueText.trim();
  if (rawText === "") {
    return null;
  }
  const rawUnit = input.rawUnit?.trim() || null;
  const isSubgramUnit =
    rawUnit !== null && SUBGRAM_DISPLAY_UNITS.has(rawUnit.toLowerCase());
  const hasCanonicalSuffix = /\s(?:g|kcal|kJ)(?:\s*\(_value:|$)/i.test(rawText);
  const issueCodes = (input.issue ?? "")
    .split(";")
    .map((code) => code.trim())
    .filter(Boolean);
  const isLegacyCanonicalKnown =
    input.isAvailable &&
    input.unit === "g" &&
    isSubgramUnit &&
    sameDecimalValueText(rawText, input.value);
  const isLegacyPhysicalLimitInvalid =
    input.isInvalid &&
    isSubgramUnit &&
    NUMERIC_DECIMAL_TEXT_RE.test(rawText) &&
    issueCodes.includes("exceeds_100g_physical_limit");

  let valueWithUnit: string;
  if (hasCanonicalSuffix) {
    valueWithUnit = formatWithDisplayUnitNote(rawText, rawUnit);
  } else if (isLegacyCanonicalKnown || isLegacyPhysicalLimitInvalid) {
    // Legacy cached rows stored canonical gram text alongside sub-gram `_unit`.
    valueWithUnit = formatWithDisplayUnitNote(`${rawText} g`, rawUnit);
  } else {
    valueWithUnit = rawUnit ? `${rawText} ${rawUnit}` : rawText;
  }

  return input.isInvalid
    ? `Upstream reported (rejected): ${valueWithUnit}`
    : `Raw: ${valueWithUnit}`;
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

  let unavailableLabel: string | null = null;
  if (!isAvailable) {
    unavailableLabel = stateLabel;
  }

  const issueLabel = formatNutritionIssueLabel(item.issue);
  const rawSourceLabel = formatNutritionRawSourceLabel({
    isInvalid,
    isAvailable,
    value,
    unit: item.unit,
    rawValueText: item.raw_value_text,
    rawUnit: item.raw_unit,
    issue: item.issue,
  });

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
    issueLabel,
    isZero: isAvailable && isDecimalZeroString(value),
    isAvailable,
    isConflicting,
    isInvalid,
    isMissingOrUnavailable,
    unavailableLabel,
    consumerUnavailableLabel: isMissingOrUnavailable
      ? "Information unavailable"
      : isConflicting
        ? "Conflicting info"
        : isInvalid
          ? "Not accepted"
          : null,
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
    // Unknown, empty, conflicting, contains, or may_contain sets must NEVER be represented as free-from.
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

interface IngredientTreeDiagnostics {
  hasUnrecognizedNodes: boolean;
  hasContaminatedNodes: boolean;
  hasPercentContradiction: boolean;
  hasUnallocatedZeroEstimates: boolean;
  nodes: FormattedIngredientNode[];
}

function analyzeIngredientList(
  rawNodes: readonly IngredientNodeResponse[]
): IngredientTreeDiagnostics {
  let hasUnrecognizedNodes = false;
  let hasContaminatedNodes = false;
  let hasPercentContradiction = false;
  let hasUnallocatedZeroEstimates = false;

  const stage1 = rawNodes.map((node) => {
    const childAnalysis = analyzeIngredientList(node.sub_ingredients);
    if (childAnalysis.hasUnrecognizedNodes) {
      hasUnrecognizedNodes = true;
    }
    if (childAnalysis.hasContaminatedNodes) {
      hasContaminatedNodes = true;
    }
    if (childAnalysis.hasPercentContradiction) {
      hasPercentContradiction = true;
    }
    if (childAnalysis.hasUnallocatedZeroEstimates) {
      hasUnallocatedZeroEstimates = true;
    }

    const isInTaxonomy =
      typeof node.is_in_taxonomy === "boolean" ? node.is_in_taxonomy : null;
    if (isInTaxonomy === false) {
      hasUnrecognizedNodes = true;
    }
    if (isContaminatedIngredientNode(node.text, node.id, isInTaxonomy)) {
      hasContaminatedNodes = true;
    }

    const isUnallocatedZeroEstimate = isDecimalZeroString(node.percent_estimate);
    if (isUnallocatedZeroEstimate) {
      hasUnallocatedZeroEstimates = true;
    }
    // Never propagate upstream unallocated percent_estimate=0 as a numeric estimate.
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
      subIngredients: childAnalysis.nodes,
    } satisfies FormattedIngredientNode;
  });

  let explicitSum = 0;
  let estimateSum = 0;
  let combinedSum = 0;
  let siblingHasConflict = false;

  for (const n of stage1) {
    const p = parseFinitePercentNumber(n.percent);
    const e = parseFinitePercentNumber(n.percentEstimate);
    if (p !== null) {
      explicitSum += p;
    }
    if (e !== null) {
      estimateSum += e;
    }
    combinedSum += p ?? e ?? 0;
    if (n.hasPercentConflict) {
      siblingHasConflict = true;
    }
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

function formatCompletenessPercentLabel(
  score: DecimalString | null
): string | null {
  if (score === null) {
    return null;
  }
  const numeric = Number(score);
  if (!Number.isFinite(numeric)) {
    return null;
  }
  const pct = Math.round(numeric * 1000) / 10;
  return `${pct}%`;
}

export function formatDataQualitySummary(
  dataQuality: DataQualityResponse
): FormattedDataQualitySummary {
  return {
    sourceCompletenessScore: dataQuality.source_completeness_score,
    sourceCompletenessPercentLabel: formatCompletenessPercentLabel(
      dataQuality.source_completeness_score
    ),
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

// ---------------------------------------------------------------------------
// Stage 4 Scoring Formatters & 24 Withholding Reason Explanations
// ---------------------------------------------------------------------------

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
  badgeClass: string;
  ringClass: string;
}

/**
 * Shared 5-tier score visual palette used identically by the product semicircular
 * gauge (left-to-right 0 -> 10) and homepage 0–10 guide cards.
 * Kept intentionally independent of Jade & Apricot brand tokens.
 */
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
    lightStrokeHex: "#F04438",
    darkStrokeHex: "#F87171",
    badgeClass: "bg-[#F04438] text-white",
    ringClass: "ring-[#F04438]/25",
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
    lightStrokeHex: "#FF7A1A",
    darkStrokeHex: "#FF9240",
    badgeClass: "bg-[#FF7A1A] text-[#26342D]",
    ringClass: "ring-[#FF7A1A]/30",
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
    lightStrokeHex: "#FFC928",
    darkStrokeHex: "#FFD54F",
    badgeClass: "bg-[#FFC928] text-[#26342D]",
    ringClass: "ring-[#FFC928]/35",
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
    lightStrokeHex: "#9BCB35",
    darkStrokeHex: "#AEE047",
    badgeClass: "bg-[#9BCB35] text-[#26342D]",
    ringClass: "ring-[#9BCB35]/35",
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
    lightStrokeHex: "#279447",
    darkStrokeHex: "#34B35B",
    badgeClass: "bg-[#279447] text-white",
    ringClass: "ring-[#279447]/25",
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
  if (!NUMERIC_DECIMAL_TEXT_RE.test(trimmed)) {
    return null;
  }
  const n = Number(trimmed);
  if (!Number.isFinite(n)) {
    return null;
  }
  const clamped = Math.min(10, Math.max(0, n / 10));
  const defaultDisplay = clamped.toFixed(1);

  if (n > 0 && n < 100) {
    const dotIdx = trimmed.indexOf(".");
    const rawInt = (dotIdx === -1 ? trimmed : trimmed.slice(0, dotIdx)).replace(
      /^0+(?=[0-9])/,
      ""
    );
    const whole10 = rawInt.length <= 1 ? "0" : rawInt.slice(0, -1);
    const wholeNum = Number(whole10);

    // Grade boundaries on 0–10 scale are 2.0 (E->D), 4.0 (D->C), 6.0 (C->B), 8.0 (B->A).
    if (wholeNum === 1 || wholeNum === 3 || wholeNum === 5 || wholeNum === 7) {
      const nextThreshold = wholeNum + 1;
      if (Number(defaultDisplay) >= nextThreshold) {
        return `${wholeNum}.9`;
      }
    }
  }

  return defaultDisplay;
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
    title: "Pet or animal food",
    description:
      "This item is listed as animal or pet food, so a human food rating does not apply.",
  },
  non_food_product: {
    code: "non_food_product",
    title: "Not a food product",
    description:
      "This item is not a food or drink, so no nutrition rating applies.",
  },
  conflicting_product_classification: {
    code: "conflicting_product_classification",
    title: "Product type is unclear",
    description:
      "Category details contained conflicting food and non-food labels, so no rating was shown.",
  },
  insufficient_classification_evidence: {
    code: "insufficient_classification_evidence",
    title: "Category information is incomplete",
    description:
      "We need clearer food category details before giving a reliable nutrition rating.",
  },
  unsupported_product_type: {
    code: "unsupported_product_type",
    title: "Outside food rating scope",
    description:
      "Only packaged food and beverage items can receive a nutrition rating.",
  },
  unsupported_source_schema_version: {
    code: "unsupported_source_schema_version",
    title: "Record format not supported",
    description:
      "The source nutrition record could not be read reliably enough to score.",
  },
  malformed_categories_tags: {
    code: "malformed_categories_tags",
    title: "Category details unreadable",
    description:
      "The product's category information was unreadable, so no rating was calculated.",
  },
  missing_categories_tags: {
    code: "missing_categories_tags",
    title: "Product category missing",
    description:
      "We couldn't tell whether this item should be rated as a food or a drink because its category is missing.",
  },
  missing_or_invalid_nutriments: {
    code: "missing_or_invalid_nutriments",
    title: "Nutrition table missing",
    description:
      "Nutrition facts were missing or unreadable in the source listing.",
  },
  missing_or_invalid_v36_nutrition: {
    code: "missing_or_invalid_v36_nutrition",
    title: "Nutrition facts incomplete",
    description:
      "Complete nutrition figures were not available to calculate a reliable rating.",
  },
  unsupported_nutrition_preparation: {
    code: "unsupported_nutrition_preparation",
    title: "Needs prepared nutrition",
    description:
      "This item is listed only as a dry mix or without matching as-sold/prepared label facts.",
  },
  excluded_human_category: {
    code: "excluded_human_category",
    title: "Special food category not rated",
    description:
      "Special categories such as infant formula, medical foods, alcoholic drinks, single spices, salt, or meal kits are not rated.",
  },
  category_pending_scientific_review: {
    code: "category_pending_scientific_review",
    title: "Category not covered yet",
    description:
      "This type of food (such as sauces, seasonings, dairy, meats, sweets, or ready meals) does not have a rating rule enabled yet.",
  },
  unsupported_category: {
    code: "unsupported_category",
    title: "Food category not covered yet",
    description:
      "This food category is not included in OWL's current nutrition rating rules.",
  },
  missing_required_basis_nutrition: {
    code: "missing_required_basis_nutrition",
    title: "Missing per-100 g or per-100 ml facts",
    description:
      "Nutrition facts per 100 g or per 100 ml are needed to calculate a fair rating.",
  },
  non_nutritive_sweeteners_not_scored: {
    code: "non_nutritive_sweeteners_not_scored",
    title: "Contains artificial sweeteners",
    description:
      "Diet or artificially sweetened drinks are currently kept unrated rather than scored on calories alone.",
  },
  out_of_profile_coverage: {
    code: "out_of_profile_coverage",
    title: "Category not rated",
    description:
      "Certain foods and drinks (such as milk, infant formula, alcohol, or meal kits) are intentionally left unrated.",
  },
  ambiguous_category: {
    code: "ambiguous_category",
    title: "Unconfirmed food category",
    description:
      "The food category was unverified or too uncertain to choose the right rating rule.",
  },
  unknown_category_provenance_source: {
    code: "unknown_category_provenance_source",
    title: "Unverified category source",
    description:
      "The food category source could not be verified safely, so no rating was shown.",
  },
  invalid_or_conflicting_required_nutrient: {
    code: "invalid_or_conflicting_required_nutrient",
    title: "Conflicting nutrition numbers",
    description:
      "A key nutrient (calories, saturated fat, sugars, or sodium) had conflicting or invalid numbers.",
  },
  not_applicable_required_nutrient: {
    code: "not_applicable_required_nutrient",
    title: "Key nutrient not applicable",
    description:
      "A required nutrient was marked not applicable on the nutrition table.",
  },
  conflicting_or_invalid_total_sugars: {
    code: "conflicting_or_invalid_total_sugars",
    title: "Conflicting sugar numbers",
    description:
      "Total sugar figures disagreed or looked invalid, so sugar impact could not be verified.",
  },
  invalid_or_conflicting_positive_nutrient: {
    code: "invalid_or_conflicting_positive_nutrient",
    title: "Conflicting fiber or protein numbers",
    description:
      "Reported fiber or protein numbers disagreed or failed accuracy checks.",
  },
  not_applicable_positive_nutrient: {
    code: "not_applicable_positive_nutrient",
    title: "Fiber or protein not applicable",
    description:
      "Fiber or protein was marked not applicable on this nutrition listing.",
  },
  ineligible_value_origin: {
    code: "ineligible_value_origin",
    title: "Estimated nutrition values only",
    description:
      "Key nutrition numbers were estimated rather than taken directly from a label.",
  },
  mismatched_nutrient_basis: {
    code: "mismatched_nutrient_basis",
    title: "Mixed nutrition units",
    description:
      "Key nutrients were not listed on the same per-100 g or per-100 ml scale.",
  },
  unsupported_nutrient_unit: {
    code: "unsupported_nutrient_unit",
    title: "Unsupported measurement unit",
    description:
      "A nutrient used an unfamiliar unit that could not be safely converted.",
  },
  ineligible_numeric_value: {
    code: "ineligible_numeric_value",
    title: "Unusual nutrition number",
    description:
      "One of the reported nutrition values fell outside physically possible limits.",
  },
  ineligible_derived_nutrient: {
    code: "ineligible_derived_nutrient",
    title: "Calculated value couldn't be verified",
    description:
      "A calculated nutrient (such as sodium from salt) relied on an unreliable number.",
  },
  missing_required_negative_nutrient: {
    code: "missing_required_negative_nutrient",
    title: "Missing key nutrition facts",
    description:
      "Calories, saturated fat, sugars, and sodium are needed before a rating can be given.",
  },
  missing_or_ineligible_added_sugars: {
    code: "missing_or_ineligible_added_sugars",
    title: "Sugar details missing",
    description:
      "Sugar details were missing or unverified, so OWL did not guess a rating.",
  },
  added_sugars_exceeds_total_sugars: {
    code: "added_sugars_exceeds_total_sugars",
    title: "Sugar numbers contradict each other",
    description:
      "Added sugar was listed as higher than total sugar, so the rating was withheld.",
  },
  withheld_insufficient_positive_data: {
    code: "withheld_insufficient_positive_data",
    title: "Missing fiber or protein details",
    description:
      "Missing fiber or protein values made the rating too uncertain, so OWL left it unrated.",
  },
  withheld_uncertainty_interval_too_wide: {
    code: "withheld_uncertainty_interval_too_wide",
    title: "Not enough reliable nutrition data",
    description:
      "Missing sugar, fiber, or protein details left too wide an uncertainty range, so OWL did not guess.",
  },
  conflicting_nutrition_data: {
    code: "conflicting_nutrition_data",
    title: "Conflicting nutrition numbers",
    description:
      "Nutrition values on the Open Food Facts listing contradicted each other (such as calories vs. fats, or salt vs. sodium), so OWL did not score it.",
  },
  invalid_nutrient_value: {
    code: "invalid_nutrient_value",
    title: "Physically invalid nutrient figure",
    description:
      "A nutrient reading exceeded physically possible limits on the source listing, so OWL kept this item unrated.",
  },
  missing_mandatory_category_nutrient: {
    code: "missing_mandatory_category_nutrient",
    title: "Key category nutrition fact missing",
    description:
      "One or more essential nutrients required for this type of food (like sodium for snacks or sugar for drinks) were missing or unverified.",
  },
  insufficient_available_nutrients: {
    code: "insufficient_available_nutrients",
    title: "Too few nutrition facts available",
    description:
      "Fewer than the minimum verified nutrients were available on Open Food Facts to calculate a reliable rating.",
  },
  no_verified_nutrition_facts: {
    code: "no_verified_nutrition_facts",
    title: "No nutrition facts listed",
    description:
      "This Open Food Facts listing currently has no verified nutrition numbers to evaluate.",
  },
  only_estimated_nutrition_available: {
    code: "only_estimated_nutrition_available",
    title: "Estimated values only",
    description:
      "Open Food Facts only lists automated category estimates here, rather than verified label numbers.",
  },
};

export function getWithholdingReasonExplanation(
  reasonCode: string
): WithholdingReasonExplanation {
  const known = WITHHOLDING_REASON_EXPLANATIONS[reasonCode];
  if (known) {
    return known;
  }
  return {
    code: reasonCode,
    title: "Not enough reliable data to rate",
    description:
      "Reliable nutrition or category details were incomplete, so OWL left this product unrated instead of guessing.",
  };
}

const PROFILE_LABELS: Readonly<Record<string, string>> = {
  general_solid_foods_100g: "Packaged food (per 100 g)",
  produce_fruit_solids_100g: "Fruit & fruit prep (per 100 g)",
  non_dairy_beverages_100ml: "Drink (per 100 ml)",
  non_dairy_beverages_100g: "Drink (per 100 g declared)",
  fruit_juices_100ml: "Juice (per 100 ml)",
  fruit_juices_100g: "Juice (per 100 g declared)",
  plain_drinking_water_100ml: "Plain drinking water",
  plain_drinking_water_100g: "Plain drinking water (per 100 g)",
  dairy_yogurts_100g: "Dairy yogurt (per 100 g)",
  ice_cream_and_frozen_desserts_100g: "Ice cream & frozen dessert (per 100 g)",
  dairy_milk_100ml: "Dairy milk (per 100 ml)",
  dairy_milk_100g: "Dairy milk (per 100 g declared)",
  plant_milk_100ml: "Plant-based milk (per 100 ml)",
  plant_milk_100g: "Plant-based milk (per 100 g declared)",
  cheese_100g: "Cheese & fresh curd (per 100 g)",
  oils_and_fats_100g: "Oils & solid fats (per 100 g)",
  nuts_seeds_and_butters_100g: "Nuts, seeds & nut butters (per 100 g)",
  animal_protein_mains_100g: "Meat, fish & eggs (per 100 g)",
  processed_meat_100g: "Processed meat (per 100 g)",
  plant_protein_mains_100g: "Plant-based protein (per 100 g)",
  prepared_meals_100g: "Prepared meal (per 100 g)",
  soups_sauces_condiments_100g: "Soup, sauce & condiment (per 100 g)",
  soups_sauces_condiments_100ml: "Soup, sauce & condiment (per 100 ml)",
  rehydrated_mixes_100ml: "Prepared dry mix & broth (per 100 ml as prepared)",
  rehydrated_mixes_100g: "Prepared dry mix & broth (per 100 g as prepared)",
  culinary_sweeteners_100g: "Sugar, honey & syrups (per 100 g)",
  culinary_sweeteners_100ml: "Sugar, honey & syrups (per 100 ml)",
};

const ENGINE_LABELS: Readonly<Record<ScoringEngineVersion, string>> = {
  "v1.0.0": "Methodology v1.0.0 (OFF v3)",
  "v1.1.0": "Methodology v1.1.0 (OFF v3.6)",
  "v2.0.0": "OWL Provisional v2.0.0 (OFF v3.6)",
  "v3.0.0": "OWL Available-Data v3.0.0",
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
  directCoveragePercent: DecimalString | null;
  effectiveCoveragePercent: DecimalString | null;
  coverageTier: CoverageTier | null;
  scoreabilityTier: ScoreabilityTier | null;
  scoreabilityLabel: string;
  engineFamily: EngineFamily | null;
  availableDimensionsCount: number | null;
  totalDimensionsCount: number | null;
  dimensionBreakdown: Record<string, string>;
  score10Floor: string | null;
  score10Ceiling: string | null;
  rangeHeadline: string | null;
  explanationSummary: string | null;
  isPartialData: boolean;
  usesProxyData: boolean;
  coverageBadgeLabel: string | null;
  isPolicyCappedBelowTopTier: boolean;
  policyCapBadgeLabel: string | null;
  policyCapNotice: string | null;
  evaluationPathway: EvaluationPathway;
  isAiAssisted: boolean;
  aiMethodologyVersion: string | null;
  aiEvaluationDisclosure: string | null;
  categoryResolutionExplanation: string | null;
  categoryEvidenceCitations: FormattedCategoryEvidenceCitation[];
  isPartialNegativeCapped: boolean;
  isAiCategoryCapped: boolean;
}

export interface FormattedCategoryEvidenceCitation {
  field: CategoryEvidenceField;
  fieldLabel: string;
  quote: string;
}

const CATEGORY_EVIDENCE_FIELD_LABELS: Readonly<
  Record<CategoryEvidenceField, string>
> = {
  product_name: "Product name",
  generic_name: "Generic name",
  ingredients_text: "Ingredients text",
  categories_tags: "Category tags",
  tags_sources_tags: "Tag sources",
};

export function formatCategoryEvidenceFieldLabel(
  field: CategoryEvidenceField
): string {
  return CATEGORY_EVIDENCE_FIELD_LABELS[field];
}

export const PARTIAL_NEGATIVE_POLICY_CAP_WARNING =
  "grade_capped_to_b_partial_negative_coverage";

export const AI_CATEGORY_RESOLUTION_WARNING =
  "category_resolved_via_ai_evidence";

export const AI_CATEGORY_POLICY_CAP_WARNING =
  "grade_capped_to_b_ai_category_recovery";

export const PARTIAL_NEGATIVE_POLICY_CAP_BADGE_LABEL = "Capped below top tier";

export const PARTIAL_NEGATIVE_POLICY_CAP_DISCLOSURE =
  "Capped below top tier (Grade B) because key negative label nutrients are missing (missing values are not treated as zero).";

export const AI_CATEGORY_POLICY_CAP_DISCLOSURE =
  "Capped at 79.99/100 maximum (Grade B) because the food category was resolved using AI-assisted evidence rather than structured label tags.";

export const COMBINED_POLICY_CAP_DISCLOSURE =
  "Capped at 79.99/100 maximum (Grade B) because key negative label nutrients are missing and the food category was resolved using AI-assisted evidence.";

export const AI_CATEGORY_EVALUATION_DISCLOSURE =
  "Category resolution used AI-assisted review of product metadata; nutrition facts and scoring rules remain deterministic.";

const SCOREABILITY_LABELS: Readonly<Record<ScoreabilityTier, string>> = {
  reliable: "Reliable Score",
  partial: "Partial-Data Score",
  insufficient: "Insufficient Evidence",
};

function resolveScoreabilityLabel(
  scoreabilityTier: ScoreabilityTier | null,
  engineVersion: ScoringEngineVersion
): string {
  if (scoreabilityTier !== null) {
    return SCOREABILITY_LABELS[scoreabilityTier];
  }
  return engineVersion !== "v3.0.0"
    ? "Legacy OWL Score"
    : "Scoreability details unavailable";
}

function buildCoverageFields(scoring: ProductScoringResponse) {
  const breakdown = scoring.dimension_breakdown ?? {};
  const coverageTier = scoring.coverage_tier ?? null;
  const availCnt = scoring.available_dimensions_count ?? null;
  const totalCnt = scoring.total_dimensions_count ?? null;
  const usesProxyData =
    scoring.sugar_basis === "total_sugars_fallback" ||
    scoring.sugar_basis === "intrinsic_fruit_sugars" ||
    Object.values(breakdown).includes("proxy_substituted");
  const isPartialData =
    coverageTier === "high_partial" ||
    coverageTier === "moderate_partial" ||
    (availCnt !== null && totalCnt !== null && availCnt < totalCnt);
  const scoreabilityTier: ScoreabilityTier | null =
    scoring.scoreability_tier !== undefined && scoring.scoreability_tier !== null
      ? scoring.scoreability_tier
      : !scoring.scoreable
        ? "insufficient"
        : null;
  const score10Floor = formatScoreOutOf10(scoring.score_floor ?? null);
  const score10Ceiling = formatScoreOutOf10(scoring.score_ceiling ?? null);
  const rangeHeadline =
    score10Floor && score10Ceiling && score10Floor !== score10Ceiling
      ? `${score10Floor}–${score10Ceiling} / 10`
      : null;

  let coverageBadgeLabel: string | null = null;
  if (availCnt !== null && totalCnt !== null && totalCnt > 0) {
    if (coverageTier === "complete_direct") {
      coverageBadgeLabel = `Full label data (${availCnt}/${totalCnt})`;
    } else if (coverageTier === "proxy_complete") {
      coverageBadgeLabel = `Full coverage (${availCnt}/${totalCnt} · includes proxy)`;
    } else if (scoring.scoreable) {
      coverageBadgeLabel = `Partial label data (${availCnt}/${totalCnt})`;
    } else {
      coverageBadgeLabel = `Limited data (${availCnt}/${totalCnt})`;
    }
  }

  const hasPartialNegativeCap =
    scoring.scoreable &&
    scoring.warnings.includes(PARTIAL_NEGATIVE_POLICY_CAP_WARNING);
  const hasAiCategoryCap =
    scoring.scoreable &&
    scoring.warnings.includes(AI_CATEGORY_POLICY_CAP_WARNING);
  const isPolicyCappedBelowTopTier = hasPartialNegativeCap || hasAiCategoryCap;

  let policyCapNotice: string | null = null;
  if (hasPartialNegativeCap && hasAiCategoryCap) {
    policyCapNotice = COMBINED_POLICY_CAP_DISCLOSURE;
  } else if (hasAiCategoryCap) {
    policyCapNotice = AI_CATEGORY_POLICY_CAP_DISCLOSURE;
  } else if (hasPartialNegativeCap) {
    policyCapNotice = PARTIAL_NEGATIVE_POLICY_CAP_DISCLOSURE;
  }

  const evaluationPathway: EvaluationPathway =
    scoring.evaluation_pathway ?? "deterministic";
  const isAiAssisted = evaluationPathway === "ai_assisted";
  const formattedCitations: FormattedCategoryEvidenceCitation[] = (
    scoring.category_evidence_citations ?? []
  ).map((citation) => ({
    field: citation.field,
    fieldLabel: formatCategoryEvidenceFieldLabel(citation.field),
    quote: citation.quote,
  }));

  return {
    directCoveragePercent: scoring.direct_coverage_percent ?? null,
    effectiveCoveragePercent: scoring.effective_coverage_percent ?? null,
    coverageTier,
    scoreabilityTier,
    scoreabilityLabel: resolveScoreabilityLabel(scoreabilityTier, scoring.engine_version),
    engineFamily: scoring.engine_family ?? null,
    availableDimensionsCount: availCnt,
    totalDimensionsCount: totalCnt,
    dimensionBreakdown: breakdown,
    score10Floor,
    score10Ceiling,
    rangeHeadline,
    explanationSummary: scoring.explanation_summary ?? null,
    isPartialData,
    usesProxyData,
    coverageBadgeLabel,
    isPolicyCappedBelowTopTier,
    policyCapBadgeLabel: isPolicyCappedBelowTopTier
      ? PARTIAL_NEGATIVE_POLICY_CAP_BADGE_LABEL
      : null,
    policyCapNotice,
    evaluationPathway,
    isAiAssisted,
    aiMethodologyVersion: scoring.ai_methodology_version ?? null,
    aiEvaluationDisclosure: isAiAssisted ? AI_CATEGORY_EVALUATION_DISCLOSURE : null,
    categoryResolutionExplanation: scoring.category_resolution_explanation ?? null,
    categoryEvidenceCitations: formattedCitations,
    isPartialNegativeCapped: hasPartialNegativeCap,
    isAiCategoryCapped: hasAiCategoryCap,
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
      directCoveragePercent: null,
      effectiveCoveragePercent: null,
      coverageTier: null,
      scoreabilityTier: "insufficient",
      scoreabilityLabel: SCOREABILITY_LABELS.insufficient,
      engineFamily: null,
      availableDimensionsCount: null,
      totalDimensionsCount: null,
      dimensionBreakdown: {},
      score10Floor: null,
      score10Ceiling: null,
      rangeHeadline: null,
      explanationSummary: null,
      isPartialData: false,
      usesProxyData: false,
      coverageBadgeLabel: null,
      isPolicyCappedBelowTopTier: false,
      policyCapBadgeLabel: null,
      policyCapNotice: null,
      evaluationPathway: "deterministic",
      isAiAssisted: false,
      aiMethodologyVersion: null,
      aiEvaluationDisclosure: null,
      categoryResolutionExplanation: null,
      categoryEvidenceCitations: [],
      isPartialNegativeCapped: false,
      isAiCategoryCapped: false,
    };
  }

  const profileLabel =
    scoring.profile_label ??
    (scoring.profile
      ? (PROFILE_LABELS[scoring.profile] ?? scoring.profile.replace(/_/g, " "))
      : null);
  const basisLabel = scoring.basis ? BASIS_LABELS[scoring.basis] : null;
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
      isProvisionalLaunch:
        scoring.engine_version === "v2.0.0" ||
        scoring.engine_version === "v3.0.0" ||
        scoring.policy_status === "provisional_launch",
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
      ...buildCoverageFields(scoring),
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
      isProvisionalLaunch:
        scoring.engine_version === "v2.0.0" ||
        scoring.engine_version === "v3.0.0" ||
        scoring.policy_status === "provisional_launch",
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
      ...buildCoverageFields(scoring),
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
    isProvisionalLaunch:
      scoring.engine_version === "v2.0.0" ||
      scoring.engine_version === "v3.0.0" ||
      scoring.policy_status === "provisional_launch",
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
    ...buildCoverageFields(scoring),
  };
}

export interface NutritionStatusBadgeInfo {
  label: string;
  variant: "outline" | "secondary" | "warning";
}

export function formatNutritionStatusBadge(
  scoring: ProductScoringResponse | null | undefined
): NutritionStatusBadgeInfo {
  if (!scoring) {
    return { label: "Facts only · Score unavailable", variant: "outline" };
  }
  if (!scoring.scoreable) {
    return { label: "Not rated", variant: "warning" };
  }
  return {
    label: scoring.basis ? `Per ${scoring.basis === "100ml" ? "100 ml" : "100 g"}` : "Nutrition facts",
    variant: "secondary",
  };
}

/**
 * Trims mathematically insignificant trailing fractional zeros for cleaner
 * visual display while preserving exact numeric precision and null !== 0.
 */
export function formatDisplayDecimal(value: DecimalString | null): string | null {
  if (value === null) {
    return null;
  }
  const trimmed = value.trim();
  if (!NUMERIC_DECIMAL_TEXT_RE.test(trimmed)) {
    return value;
  }
  if (!trimmed.includes(".")) {
    return trimmed;
  }
  const stripped = trimmed.replace(/(\.\d*?[1-9])0+$/, "$1").replace(/\.0+$/, "");
  return stripped === "-0" ? "0" : stripped;
}

const ACTIONABLE_WARNING_LABELS: Readonly<Record<string, string>> = {
  unrecognized_ingredient_taxonomy_nodes:
    "Ingredient list contains unrecognized pack text, OCR noise, or unmapped terms.",
  conflicting_ingredient_percentages:
    "Upstream ingredient percentages conflict or exceed 100%; synthetic estimates withheld.",
  off_allergens_from_user_unverified:
    "Allergen tags were community-entered on Open Food Facts and are not manufacturer-verified.",
  precautionary_allergen_inferred_from_ingredients_text:
    "Trace / may-contain allergen notice was inferred from the ingredient statement text.",
};

export interface CategorizedDataQualityWarnings {
  actionable: string[];
  offChecklist: string[];
}

export function splitDataQualityWarnings(
  warnings: readonly string[]
): CategorizedDataQualityWarnings {
  const actionable: string[] = [];
  const offChecklist: string[] = [];
  for (const warning of warnings) {
    if (
      warning.startsWith("off_state:") ||
      warning.startsWith("off_dq_warning:")
    ) {
      offChecklist.push(warning);
    } else {
      actionable.push(warning);
    }
  }
  return { actionable, offChecklist };
}

export function formatDataQualityWarningLabel(warning: string): string {
  const known = ACTIONABLE_WARNING_LABELS[warning];
  if (known) {
    return known;
  }
  if (warning.startsWith("off_state:")) {
    return warning.slice("off_state:".length).replace(/^en:/, "").replace(/[-_]+/g, " ");
  }
  if (warning.startsWith("off_dq_warning:")) {
    return warning.slice("off_dq_warning:".length).replace(/^en:/, "").replace(/[-_]+/g, " ");
  }
  return warning.replace(/_/g, " ");
}

export const PROVISIONAL_SCORING_DISCLOSURE =
  "Provisional OWL's Nest launch nutrition score based on a limited subset of label nutrients and Open Food Facts provenance rules. It is OWL's own provisional metric (not yet independently or clinically validated), not medical or dietary advice, and not equivalent to Nutri-Score or an official front-of-pack label.";

/**
 * Resolves the Tailwind badge classes for point and interval score pills/medallions
 * without falling back to a hardcoded green `success` badge on low or multi-band intervals.
 */
export function resolveComparisonScoreBadgeClass(
  scoring: FormattedScoringSummary
): string | null {
  if (scoring.status === "point" && scoring.grade) {
    return GRADE_SCALE_BY_BAND[scoring.grade].badgeClass;
  }
  if (scoring.status === "interval") {
    if (
      scoring.gradeMin &&
      scoring.gradeMax &&
      scoring.gradeMin === scoring.gradeMax
    ) {
      return GRADE_SCALE_BY_BAND[scoring.gradeMin].badgeClass;
    }
    return "border border-border bg-surface-subtle text-foreground";
  }
  return null;
}

const IGNORED_DISPLAY_CATEGORY_SLUGS = new Set([
  "food",
  "foods",
  "groceries",
  "plant-based-foods",
  "plant-based-foods-and-beverages",
  "beverages-and-beverages-preparations",
  "undefined",
]);

export function formatCategoryTagsForDisplay(
  tags?: readonly string[] | null,
  limit = 4
): string[] {
  if (!tags || tags.length === 0) {
    return [];
  }
  const ordered = [
    ...tags.filter((t) => t.startsWith("en:")),
    ...tags.filter((t) => !t.startsWith("en:")),
  ];
  const seen = new Set<string>();
  const labels: string[] = [];
  for (const rawTag of ordered) {
    const trimmed = rawTag.trim();
    if (!trimmed) continue;
    const colonIdx = trimmed.indexOf(":");
    const slug =
      colonIdx > 0 && colonIdx <= 4 && colonIdx < trimmed.length - 1
        ? trimmed.slice(colonIdx + 1)
        : trimmed;
    const lowerSlug = slug.toLowerCase();
    if (IGNORED_DISPLAY_CATEGORY_SLUGS.has(lowerSlug)) continue;
    // Skip opaque non-Latin or punctuation-only slugs cleanly without breaking UI.
    if (!/[a-zA-Z0-9]/.test(slug)) continue;
    const human = slug
      .replace(/[-_]+/g, " ")
      .replace(/\s+/g, " ")
      .trim();
    if (!human || human.length < 2 || human.length > 48) continue;
    const key = human.toLowerCase();
    if (seen.has(key)) continue;
    seen.add(key);
    labels.push(human.charAt(0).toUpperCase() + human.slice(1));
    if (labels.length >= limit) break;
  }
  return labels;
}
