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
        httpStatusLabel: "HTTP 422",
        title: "Invalid barcode format",
        description:
          failure.error.message ||
          "Barcodes must be 8, 12, 13, or 14 ASCII digits with a valid GS1 check digit.",
        guidance: "Check the printed digits or re-scan the barcode.",
        canRetry: false,
        retryAfterSeconds: null,
        tone: "warning",
      };
    case "non_food":
      return {
        kind: failure.kind,
        code: failure.error.code,
        httpStatusLabel: "HTTP 404",
        title: "Not a food or beverage item",
        description:
          "This barcode belongs to a non-food or cosmetic/pet product, outside OWL's Nest nutrition scope.",
        guidance: "Scan a packaged food or beverage barcode instead.",
        canRetry: false,
        retryAfterSeconds: null,
        tone: "secondary",
      };
    case "not_found":
      return {
        kind: failure.kind,
        code: failure.error.code,
        httpStatusLabel: "HTTP 404",
        title: "Product not found in Open Food Facts",
        description:
          "No food record matched this barcode. A product without a record is unavailable—not unsafe or zero.",
        guidance: "Verify the digits or try another packaged food item.",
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
        httpStatusLabel: "HTTP 429",
        title: "Temporarily rate limited",
        description:
          "Too many lookup requests occurred in a short window, so OWL's Nest paused automatically.",
        guidance: retryWindow,
        canRetry: true,
        retryAfterSeconds,
        tone: "warning",
      };
    case "upstream_timeout":
      return {
        kind: failure.kind,
        code: failure.error.code,
        httpStatusLabel: `HTTP ${failure.status ?? 504}`,
        title: "Lookup timed out",
        description:
          "The nutrition service took too long to respond and was safely cancelled.",
        guidance: "Check connectivity and tap Try again.",
        canRetry: true,
        retryAfterSeconds,
        tone: "warning",
      };
    case "upstream_unavailable":
      return {
        kind: failure.kind,
        code: failure.error.code,
        httpStatusLabel: `HTTP ${failure.status ?? 503}`,
        title: "Service temporarily unavailable",
        description:
          "Open Food Facts or the backend service could not complete this lookup right now.",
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
        httpStatusLabel:
          failure.status !== null ? `HTTP ${failure.status}` : "Invalid response",
        title: "Unreadable upstream product data",
        description:
          "The response failed OWL's schema safety validation, so unverified values were not shown.",
        guidance: "Inspect the physical packaging label or retry later.",
        canRetry: true,
        retryAfterSeconds,
        tone: "destructive",
      };
    case "network_error":
      return {
        kind: failure.kind,
        code: "NETWORK_ERROR",
        httpStatusLabel: "Offline / Connection",
        title: "Unable to reach OWL's Nest API",
        description:
          "The phone could not connect to the FastAPI backend. Check Wi-Fi/cellular data or backend API URL settings.",
        guidance: "Ensure the backend server is reachable and tap Retry.",
        canRetry: true,
        retryAfterSeconds: null,
        tone: "destructive",
      };
    default:
      return {
        kind: failure.kind,
        code: failure.error.code,
        httpStatusLabel: `HTTP ${failure.status ?? 500}`,
        title: "Unexpected lookup error",
        description: "The service encountered an unexpected error processing this lookup.",
        guidance: "Please retry in a moment.",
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
      summary.basis === "100ml" ? "per 100 ml beverage" : "per 100 g food";
    const capClause = summary.proteinCapped
      ? " Higher salt, sugar, or saturated-fat load limits protein credit."
      : "";
    if (summary.sugarBasis === "water_zero_declared") {
      return {
        headline: `${clean10} / 10 — ${summary.gradeHeadline}`,
        body: "Plain drinking water carries OWL's clean-hydration baseline rating of 8.0 out of 10.",
        withholdingCode: null,
      };
    }
    return {
      headline: `${clean10} / 10 — ${summary.gradeHeadline}`,
      body: `Rated ${clean10} out of 10 based on reported ${profileShort} energy, saturated fat, added sugars, sodium, fiber, and protein.${capClause}`,
      withholdingCode: null,
    };
  }

  if (summary.status === "interval") {
    const boundedClause =
      summary.sugarBasis === "bounded_total_sugars_interval"
        ? " Added sugars were not listed separately, so the score reflects an estimated range using total sugars."
        : " Some beneficial nutrients (such as fiber or protein) were missing, so an honest rating range is shown instead of guessing.";
    return {
      headline: `${summary.scoreHeadline} — ${summary.gradeHeadline}`,
      body: `Estimated rating range.${boundedClause}`,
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
        : `${summary.withholding.description} OWL leaves the product unrated rather than inventing a score.`,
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

export function summarizeSafetyStatus(product: ProductResponse): {
  allergens: ReturnType<typeof formatAllergensSummary>;
  ingredients: ReturnType<typeof formatIngredients>;
} {
  return {
    allergens: formatAllergensSummary(product.allergens),
    ingredients: formatIngredients(product.ingredients),
  };
}
