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
  DataQualityResponse,
  DecimalString,
  IngredientNodeResponse,
  IngredientParseStatus,
  NutritionBasis,
  NutritionDataState,
  NutritionValueOrigin,
  NutritionValueResponse,
  ProductAllergensResponse,
  ProductIngredientResponse,
  ProductNutritionResponse,
  ProvenanceResponse,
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
  carbohydrates: "Carbohydrates",
  sugars: "Sugars",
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
  issue: string | null;
  isZero: boolean;
  isAvailable: boolean;
  isConflicting: boolean;
  isInvalid: boolean;
  isMissingOrUnavailable: boolean;
  /** Explicit non-numeric placeholder for non-available states, or null when value is present. */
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
  /** True when at least one declared allergen-specific `free_from` claim exists. */
  hasDeclaredFreeFromItems: boolean;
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
    issue: item.issue,
    isZero: isAvailable && isDecimalZeroString(value),
    isAvailable,
    isConflicting,
    isInvalid,
    isMissingOrUnavailable,
    unavailableLabel,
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

  return {
    contains,
    mayContain,
    freeFrom,
    unknown,
    conflicts,
    hasUnknownFallback,
    hasAnyUnknown,
    hasDeclaredFreeFromItems: freeFrom.length > 0,
    // Unknown, empty, conflicting, contains, or may_contain sets must NEVER be represented as free-from.
    isSafeToTreatAsFreeFrom:
      !hasAnyUnknown &&
      contains.length === 0 &&
      mayContain.length === 0 &&
      conflicts.length === 0 &&
      freeFrom.length > 0,
  };
}

function formatIngredientNode(
  node: IngredientNodeResponse
): FormattedIngredientNode {
  return {
    position: node.position,
    id: node.id,
    text: node.text,
    percent: node.percent,
    percentEstimate: node.percent_estimate,
    percentMin: node.percent_min,
    percentMax: node.percent_max,
    rawPercentages: { ...node.raw_percentages },
    vegan: node.vegan,
    vegetarian: node.vegetarian,
    fromPalmOil: node.from_palm_oil,
    subIngredients: node.sub_ingredients.map(formatIngredientNode),
  };
}

export function formatIngredients(
  ingredients: readonly ProductIngredientResponse[]
): FormattedIngredientStatement[] {
  return ingredients.map((statement) => {
    const nodes =
      statement.parsed_items === null
        ? []
        : statement.parsed_items.map(formatIngredientNode);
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
      nodes,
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
