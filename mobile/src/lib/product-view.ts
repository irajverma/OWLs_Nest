import {
  formatAllergensSummary,
  formatBasisLabel,
  formatDisplayDecimal,
  formatIngredients,
  formatNutritionRow,
  type FormattedNutritionRow,
  type FormattedScoringSummary,
  groupMissingFieldsByBasis,
  groupNutritionByBasis,
  type NutritionBasisGroup,
} from "./formatters";
import type {
  GradeBand,
  LookupCacheStatus,
  NutritionBasis,
  ProductLookupErrorKind,
  ProductLookupResult,
  ProductNutritionResponse,
  ProductResponse,
  ProductScoringResponse,
  SourceRecordStatus,
} from "./types";

const BASIS_ORDER: readonly NutritionBasis[] = ["100g", "100ml", "serving"];

export interface ProductErrorPresentation {
  kind: ProductLookupErrorKind;
  code: string;
  httpStatusLabel: string;
  title: string;
  description: string;
  guidance: string;
  canRetry: boolean;
  retryAfterSeconds: number | null;
  tone: "warning" | "destructive" | "secondary";
}

export function getProductErrorPresentation(
  failure: Extract<ProductLookupResult, { ok: false }>
): ProductErrorPresentation {
  const retryAfterSeconds = failure.retryAfterSeconds;
  const retryWindow =
    retryAfterSeconds !== null
      ? `Wait about ${retryAfterSeconds} second${retryAfterSeconds === 1 ? "" : "s"} before retrying.`
      : "Wait briefly before retrying.";

  switch (failure.kind) {
    case "invalid_barcode":
      return {
        kind: failure.kind,
        code: failure.error.code,
        httpStatusLabel: "Invalid barcode",
        title: "Check the barcode number",
        description:
          "That barcode number doesn't look valid. Food barcodes usually have 8, 12, 13, or 14 digits.",
        guidance: "Check the printed digits or scan the barcode again.",
        canRetry: false,
        retryAfterSeconds: null,
        tone: "warning",
      };
    case "non_food":
      return {
        kind: failure.kind,
        code: failure.error.code,
        httpStatusLabel: "Non-food item",
        title: "Not a food or drink",
        description:
          "This barcode belongs to a non-food item, so food ratings and nutrition labels don't apply.",
        guidance: "Scan a packaged food or beverage barcode instead.",
        canRetry: false,
        retryAfterSeconds: null,
        tone: "secondary",
      };
    case "not_found":
      return {
        kind: failure.kind,
        code: failure.error.code,
        httpStatusLabel: "Not listed",
        title: "Product not found",
        description:
          "We couldn't find a listing for this barcode yet.",
        guidance: "Check the digits or try another packaged food item.",
        canRetry: false,
        retryAfterSeconds: null,
        tone: "secondary",
      };
    case "http_rate_limited":
    case "local_rate_limited":
    case "upstream_rate_limited":
      return {
        kind: failure.kind,
        code: failure.error.code,
        httpStatusLabel: "Busy",
        title: "Search is busy right now",
        description:
          "Too many searches happened in a short moment.",
        guidance: retryWindow,
        canRetry: true,
        retryAfterSeconds,
        tone: "warning",
      };
    case "upstream_timeout":
      return {
        kind: failure.kind,
        code: failure.error.code,
        httpStatusLabel: "Timed out",
        title: "Lookup took too long",
        description:
          "The food database didn't respond quickly enough.",
        guidance: "Check your internet connection and tap Try Again.",
        canRetry: true,
        retryAfterSeconds,
        tone: "warning",
      };
    case "upstream_unavailable":
      return {
        kind: failure.kind,
        code: failure.error.code,
        httpStatusLabel: "Unavailable",
        title: "Food database unavailable",
        description:
          "We couldn't load fresh product details right now.",
        guidance: retryWindow,
        canRetry: true,
        retryAfterSeconds,
        tone: "warning",
      };
    case "upstream_malformed":
    case "malformed_response":
      return {
        kind: failure.kind,
        code: failure.error.code,
        httpStatusLabel: "Unverified data",
        title: "Product details couldn't be verified",
        description:
          "The data returned for this item failed safety checks, so it wasn't shown.",
        guidance: "Check the physical package label or try again later.",
        canRetry: true,
        retryAfterSeconds,
        tone: "destructive",
      };
    case "network_error":
      return {
        kind: failure.kind,
        code: "NETWORK_ERROR",
        httpStatusLabel: "Offline",
        title: "Can't connect right now",
        description:
          "Your phone couldn't reach OWL's Nest. Check your Wi-Fi or mobile data.",
        guidance: "Make sure you're online and tap Try Again.",
        canRetry: true,
        retryAfterSeconds: null,
        tone: "destructive",
      };
    default:
      return {
        kind: failure.kind,
        code: failure.error.code,
        httpStatusLabel: "Error",
        title: "Something went wrong",
        description: "We ran into an unexpected error looking up this product.",
        guidance: "Please try again in a moment.",
        canRetry: true,
        retryAfterSeconds,
        tone: "destructive",
      };
  }
}

export interface GaugeDisplayModel {
  mode: "point" | "interval" | "withheld" | "unavailable";
  scorePercent: number | null;
  minPercent: number | null;
  maxPercent: number | null;
  centerValueText: string;
  centerUnitText: string | null;
  gradeText: string | null;
  activeGrade: GradeBand | null;
  intervalGrades: readonly GradeBand[];
}

function clampGaugePercent(raw: string | null): number | null {
  if (!raw) {
    return null;
  }
  const parsed = Number(raw);
  if (!Number.isFinite(parsed)) {
    return null;
  }
  return Math.min(100, Math.max(0, parsed));
}

export function buildGaugeDisplayModel(
  summary: FormattedScoringSummary
): GaugeDisplayModel {
  if (summary.status === "point") {
    const scorePercent = clampGaugePercent(summary.score);
    const clean10 =
      summary.score10 ??
      (summary.score !== null
        ? formatDisplayDecimal(summary.score) ?? summary.score
        : "?");
    return {
      mode: "point",
      scorePercent,
      minPercent: null,
      maxPercent: null,
      centerValueText: clean10,
      centerUnitText: "/ 10",
      gradeText: summary.gradeHeadline,
      activeGrade: summary.grade,
      intervalGrades: summary.grade ? [summary.grade] : [],
    };
  }

  if (summary.status === "interval") {
    const minPercent = clampGaugePercent(summary.scoreMin);
    const maxPercent = clampGaugePercent(summary.scoreMax);
    const cleanMin = summary.score10Min ?? "?";
    const cleanMax = summary.score10Max ?? "?";
    const grades: GradeBand[] = [];
    if (summary.gradeMin) grades.push(summary.gradeMin);
    if (summary.gradeMax && summary.gradeMax !== summary.gradeMin) {
      grades.push(summary.gradeMax);
    }
    const singleBand =
      summary.gradeMin !== null && summary.gradeMin === summary.gradeMax;
    return {
      mode: "interval",
      scorePercent:
        minPercent !== null && maxPercent !== null
          ? (minPercent + maxPercent) / 2
          : null,
      minPercent,
      maxPercent,
      centerValueText: `${cleanMin}–${cleanMax}`,
      centerUnitText: "/ 10",
      gradeText: summary.gradeHeadline,
      activeGrade: singleBand ? summary.gradeMin : null,
      intervalGrades: grades,
    };
  }

  if (summary.status === "withheld") {
    const isOutOfScope = summary.unavailabilityKind === "out_of_scope";
    return {
      mode: "withheld",
      scorePercent: null,
      minPercent: null,
      maxPercent: null,
      centerValueText: isOutOfScope ? "Not rated" : "No rating",
      centerUnitText: null,
      gradeText: isOutOfScope
        ? "Outside rating scope"
        : "Not enough reliable data to rate",
      activeGrade: null,
      intervalGrades: [],
    };
  }

  return {
    mode: "unavailable",
    scorePercent: null,
    minPercent: null,
    maxPercent: null,
    centerValueText: "No rating",
    centerUnitText: null,
    gradeText: "Not enough reliable data to rate",
    activeGrade: null,
    intervalGrades: [],
  };
}

export interface ScoreInterpretationModel {
  headline: string;
  body: string;
  withholdingCode: string | null;
}

export function buildScoreInterpretation(
  summary: FormattedScoringSummary
): ScoreInterpretationModel {
  if (summary.status === "point") {
    const clean10 = summary.score10 ?? "?";
    const profileShort =
      summary.basis === "100ml" ? "per 100 ml drink" : "per 100 g food";
    const capClause = summary.proteinCapped
      ? " High salt, sugar, or saturated fat lowered the rating."
      : "";
    const policyCapClause = summary.policyCapNotice
      ? ` ${summary.policyCapNotice}`
      : "";
    if (summary.sugarBasis === "water_zero_declared") {
      return {
        headline: `${clean10} / 10 — ${summary.gradeHeadline}`,
        body: "Plain drinking water gets OWL's clean-hydration baseline rating of 8.0 out of 10.",
        withholdingCode: null,
      };
    }
    if (summary.explanationSummary) {
      const rangeClause = summary.rangeHeadline
        ? ` Estimated range with missing items: ${summary.rangeHeadline}.`
        : "";
      return {
        headline: `${clean10} / 10 — ${summary.gradeHeadline}`,
        body: `${summary.explanationSummary}${rangeClause}${capClause}${policyCapClause}`,
        withholdingCode: null,
      };
    }
    if (summary.missingInputLabels.length > 0) {
      const rangeClause = summary.rangeHeadline
        ? ` Estimated range with missing items: ${summary.rangeHeadline}.`
        : "";
      return {
        headline: `${clean10} / 10 — ${summary.gradeHeadline}`,
        body: `Rated ${clean10} out of 10 from verified ${profileShort} label nutrients (missing: ${summary.missingInputLabels.join(", ")}).${rangeClause}${capClause}${policyCapClause}`,
        withholdingCode: null,
      };
    }
    return {
      headline: `${clean10} / 10 — ${summary.gradeHeadline}`,
      body: `Rated ${clean10} out of 10 from ${profileShort} calories, saturated fat, added sugars, sodium, fiber, and protein.${capClause}${policyCapClause}`,
      withholdingCode: null,
    };
  }

  if (summary.status === "interval") {
    const boundedClause =
      summary.sugarBasis === "bounded_total_sugars_interval"
        ? " Added sugars weren't listed separately, so total sugars were used to estimate this range."
        : " Some fiber or protein details were missing, so an honest range is shown instead of guessing.";
    const policyCapClause = summary.policyCapNotice
      ? ` ${summary.policyCapNotice}`
      : "";
    return {
      headline: `${summary.scoreHeadline} — ${summary.gradeHeadline}`,
      body: `Estimated rating range.${boundedClause}${policyCapClause}`,
      withholdingCode: null,
    };
  }

  if (summary.status === "withheld" && summary.withholding) {
    const isOutOfScope = summary.unavailabilityKind === "out_of_scope";
    return {
      headline: isOutOfScope
        ? summary.withholding.title
        : "Not enough reliable data to rate",
      body: isOutOfScope
        ? summary.withholding.description
        : `${summary.withholding.description} OWL leaves this product unrated rather than inventing a score.`,
      withholdingCode: summary.withholding.code,
    };
  }

  return {
    headline: "Not enough reliable data to rate",
    body:
      summary.unavailableReasonNotice ??
      "No nutrition rating is available yet because complete nutrition details are missing.",
    withholdingCode: null,
  };
}

export interface NutritionBasisSection {
  basis: NutritionBasis;
  basisLabel: string;
  rows: FormattedNutritionRow[];
  missingKeys: string[];
}

export function buildNutritionBasisSections(
  nutrition: ProductNutritionResponse
): NutritionBasisSection[] {
  const existingGroups = groupNutritionByBasis(nutrition);
  const byBasis = new Map<NutritionBasis, NutritionBasisGroup>();
  for (const grp of existingGroups) {
    byBasis.set(grp.basis, grp);
  }
  const missingByBasis = groupMissingFieldsByBasis(nutrition.missing_fields);

  const sections: NutritionBasisSection[] = [];
  for (const basis of BASIS_ORDER) {
    const grp = byBasis.get(basis);
    const missing = grp ? grp.missingKeys : missingByBasis[basis];
    if (!grp && missing.length === 0) {
      continue;
    }
    sections.push({
      basis,
      basisLabel: grp ? grp.basisLabel : formatBasisLabel(basis),
      rows: grp ? grp.rows : [],
      missingKeys: missing,
    });
  }
  return sections;
}

export function formatTagLabel(tag: string): string {
  const trimmed = tag.trim();
  if (!trimmed) {
    return tag;
  }
  const colonIdx = trimmed.indexOf(":");
  const body =
    colonIdx > 0 && colonIdx <= 4 && colonIdx < trimmed.length - 1
      ? trimmed.slice(colonIdx + 1)
      : trimmed;
  return body
    .split(/[-_]+/)
    .filter(Boolean)
    .map((part) => part.charAt(0).toUpperCase() + part.slice(1))
    .join(" ");
}

export function formatIsoTimestamp(iso: string | null): string | null {
  if (typeof iso !== "string" || iso.trim() === "") {
    return null;
  }
  const ms = Date.parse(iso);
  if (Number.isNaN(ms)) {
    return iso;
  }
  return `${new Date(ms).toISOString().replace("T", " ").slice(0, 19)} UTC`;
}

export function formatCacheStatusLabel(status: LookupCacheStatus): string {
  switch (status) {
    case "fresh_hit":
      return "Cached snapshot (fresh)";
    case "cache_miss_fetched":
      return "Live fetch (just cached)";
    case "refreshed":
      return "Refreshed from Open Food Facts";
    case "stale_fallback":
      return "Stale cached fallback (> 30d)";
  }
}

export function formatSourceStatusLabel(status: SourceRecordStatus): string {
  switch (status) {
    case "active":
      return "Active";
    case "invalidated_not_found":
      return "Invalidated (not found)";
    case "invalidated_non_food":
      return "Invalidated (non-food)";
  }
}

export interface MobileNutritionHighlightTile {
  nutrientKey: string;
  label: string;
  valueText: string;
  detailText: string | null;
  tone: "normal" | "warning" | "muted";
}

function selectHighlightsBasis(
  nutrition: ProductNutritionResponse,
  scoring: FormattedScoringSummary
): NutritionBasis | null {
  if (
    scoring.basis &&
    nutrition.facts.some((f) => f.basis === scoring.basis)
  ) {
    return scoring.basis;
  }
  for (const basis of BASIS_ORDER) {
    if (nutrition.facts.some((f) => f.basis === basis)) {
      return basis;
    }
  }
  return null;
}

/**
 * Extracts optional quantified nutrition highlight tiles (e.g. caffeine, cholesterol)
 * for parity with the Web highlights grid when reported or conflicting on the active basis.
 */
export function buildOptionalNutritionHighlights(
  nutrition: ProductNutritionResponse,
  scoring: FormattedScoringSummary
): MobileNutritionHighlightTile[] {
  const basis = selectHighlightsBasis(nutrition, scoring);
  if (!basis) {
    return [];
  }
  const rowMap = new Map<string, FormattedNutritionRow>();
  for (const fact of nutrition.facts) {
    if (fact.basis === basis) {
      rowMap.set(fact.nutrient_key, formatNutritionRow(fact));
    }
  }

  const out: MobileNutritionHighlightTile[] = [];
  for (const [key, label] of [
    ["caffeine", "Caffeine"],
    ["cholesterol", "Cholesterol"],
  ] as const) {
    const row = rowMap.get(key);
    if (!row || (!row.isAvailable && !row.isConflicting)) {
      continue;
    }
    if (row.isAvailable && row.value !== null) {
      const clean = formatDisplayDecimal(row.value) ?? row.value;
      out.push({
        nutrientKey: key,
        label,
        valueText: row.unit ? `${clean} ${row.unit}` : clean,
        detailText: formatBasisLabel(basis),
        tone: "normal",
      });
    } else if (row.isConflicting) {
      out.push({
        nutrientKey: key,
        label,
        valueText: "Conflicting info",
        detailText: row.issueLabel ?? formatBasisLabel(basis),
        tone: "warning",
      });
    }
  }
  return out;
}

export function summarizeSafetyStatus(product: ProductResponse): {
  allergens: ReturnType<typeof formatAllergensSummary>;
  ingredients: ReturnType<typeof formatIngredients>;
} {
  return {
    allergens: formatAllergensSummary(product.allergens),
    ingredients: formatIngredients(product.ingredients),
  };
}
