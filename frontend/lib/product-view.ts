/**
 * Pure presentation helpers and route-level loader for /product/[barcode].
 * Zero React/DOM dependencies; reuses Stage 1 API client and formatters.
 */

import { type FetchProductOptions, fetchProductByBarcode } from "./api";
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
import {
  resolveServingNutrientValue,
  resolveServingPlan,
  type ResolvedServingPlan,
} from "./serving";
import type {
  GradeBand,
  LookupCacheStatus,
  NutritionBasis,
  ProductIdentityResponse,
  ProductLookupErrorKind,
  ProductLookupResult,
  ProductNutritionResponse,
  ProductResponse,
  ProductScoringResponse,
  SourceRecordStatus,
  SourceRefreshStatus,
} from "./types";
import { buildConsumerWarnings } from "./warnings";

import { isSafeHttpUrl } from "./urls";

export { isSafeHttpUrl } from "./urls";

export interface ProductImageLoadState {
  primaryFailedKey: string | null;
  allFailedKey: string | null;
}

export const INITIAL_PRODUCT_IMAGE_LOAD_STATE: ProductImageLoadState = {
  primaryFailedKey: null,
  allFailedKey: null,
};

export function resolveProductImageRender(
  imageUrl: string | null,
  thumbUrl: string | null,
  state: ProductImageLoadState
): {
  urlKey: string;
  primary: string | null;
  fallback: string | null;
  activeSrc: string | null;
  useFallback: boolean;
  failedAll: boolean;
} {
  const primary = isSafeHttpUrl(imageUrl) ? imageUrl : null;
  const fallback =
    isSafeHttpUrl(thumbUrl) && thumbUrl !== primary ? thumbUrl : null;
  const urlKey = `${primary ?? ""}|${fallback ?? ""}`;
  const useFallback =
    primary !== null &&
    fallback !== null &&
    state.primaryFailedKey === urlKey;
  const failedAll = state.allFailedKey === urlKey;
  const activeSrc = useFallback ? fallback : primary ?? fallback;
  return {
    urlKey,
    primary,
    fallback,
    activeSrc,
    useFallback,
    failedAll,
  };
}

export function advanceProductImageOnError(
  imageUrl: string | null,
  thumbUrl: string | null,
  state: ProductImageLoadState
): ProductImageLoadState {
  const resolved = resolveProductImageRender(imageUrl, thumbUrl, state);
  if (
    !resolved.useFallback &&
    resolved.fallback !== null &&
    resolved.activeSrc === resolved.primary
  ) {
    return {
      primaryFailedKey: resolved.urlKey,
      allFailedKey: null,
    };
  }
  return {
    primaryFailedKey: state.primaryFailedKey,
    allFailedKey: resolved.urlKey,
  };
}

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

export type ProductRouteViewModel =
  | {
      kind: "ok";
      submittedBarcode: string;
      product: ProductResponse;
    }
  | {
      kind: "error";
      submittedBarcode: string;
      failure: Extract<ProductLookupResult, { ok: false }>;
      presentation: ProductErrorPresentation;
    };

/**
 * Safely decodes the dynamic `[barcode]` route parameter without throwing on
 * malformed percent-encodings (e.g. `/product/%E0%A4%A`).
 */
export function decodeBarcodeParam(rawParam: string): string {
  try {
    return decodeURIComponent(rawParam).trim();
  } catch {
    return rawParam.trim();
  }
}

/**
 * Formats an Open Food Facts tag (such as `en:united-states`) into readable
 * display text while remaining safe for arbitrary unprefixed strings.
 */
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

/**
 * Formats ISO-8601 timestamps deterministically in UTC so server and client
 * output match regardless of local timezone settings.
 */
export function formatIsoTimestamp(iso: string | null): string | null {
  if (typeof iso !== "string" || iso.trim() === "") {
    return null;
  }
  const parsed = new Date(iso);
  if (Number.isNaN(parsed.getTime())) {
    return iso.trim();
  }
  const yyyy = parsed.getUTCFullYear();
  const mm = String(parsed.getUTCMonth() + 1).padStart(2, "0");
  const dd = String(parsed.getUTCDate()).padStart(2, "0");
  const hh = String(parsed.getUTCHours()).padStart(2, "0");
  const min = String(parsed.getUTCMinutes()).padStart(2, "0");
  return `${yyyy}-${mm}-${dd} ${hh}:${min} UTC`;
}

/**
 * Combines reported nutrient rows with qualified `missing_fields` so a basis
 * that has only missing fields (zero present rows) is still disclosed honestly.
 */
export function buildNutritionBasisSections(
  nutrition: ProductNutritionResponse
): NutritionBasisGroup[] {
  const existingGroups = groupNutritionByBasis(nutrition);
  const byBasis = new Map<NutritionBasis, NutritionBasisGroup>(
    existingGroups.map((group) => [group.basis, group])
  );
  const missingByBasis = groupMissingFieldsByBasis(nutrition.missing_fields);

  const sections: NutritionBasisGroup[] = [];
  for (const basis of BASIS_ORDER) {
    const existing = byBasis.get(basis);
    if (existing) {
      sections.push(existing);
      continue;
    }
    const missingKeys = missingByBasis[basis];
    if (missingKeys.length > 0) {
      sections.push({
        basis,
        basisLabel: formatBasisLabel(basis),
        rows: [],
        missingKeys,
      });
    }
  }
  return sections;
}

const CACHE_STATUS_LABELS: Readonly<Record<LookupCacheStatus, string>> = {
  fresh_hit: "Fresh cache hit",
  cache_miss_fetched: "Fetched from Open Food Facts",
  refreshed: "Refreshed from Open Food Facts",
  stale_fallback: "Stale cached fallback",
};

export function formatCacheStatusLabel(status: LookupCacheStatus): string {
  return CACHE_STATUS_LABELS[status];
}

const SOURCE_STATUS_LABELS: Readonly<Record<SourceRecordStatus, string>> = {
  active: "Active",
  invalidated_not_found: "Invalidated (not found)",
  invalidated_non_food: "Invalidated (non-food)",
};

export function formatSourceStatusLabel(status: SourceRecordStatus): string {
  return SOURCE_STATUS_LABELS[status];
}

const REFRESH_STATUS_LABELS: Readonly<Record<SourceRefreshStatus, string>> = {
  in_progress: "Refresh in progress",
  success: "Succeeded",
  failed_timeout: "Failed (upstream timeout)",
  failed_rate_limit: "Paused (rate limited)",
  failed_upstream: "Failed (upstream error)",
  failed_malformed: "Failed (malformed upstream data)",
  not_found: "Not found upstream",
  non_food: "Non-food product",
};

export function formatRefreshStatusLabel(status: SourceRefreshStatus): string {
  return REFRESH_STATUS_LABELS[status];
}

export function getProductErrorPresentation(
  failure: Extract<ProductLookupResult, { ok: false }>
): ProductErrorPresentation {
  const retryAfterSeconds = failure.retryAfterSeconds;
  const retryHint =
    retryAfterSeconds !== null && retryAfterSeconds > 0
      ? ` Please wait about ${retryAfterSeconds} second${retryAfterSeconds === 1 ? "" : "s"} before trying again.`
      : " Please wait a moment and try again.";

  switch (failure.kind) {
    case "invalid_barcode":
      return {
        kind: failure.kind,
        code: failure.error.code,
        httpStatusLabel: `HTTP ${failure.status ?? 422}`,
        title: "Check the barcode number",
        description:
          "That barcode number doesn't look complete or valid. Food barcodes usually have 8, 12, 13, or 14 digits.",
        guidance:
          "Double-check the digits printed below the lines on the pack and try again.",
        canRetry: false,
        retryAfterSeconds: null,
        tone: "warning",
      };

    case "not_found":
      return {
        kind: failure.kind,
        code: failure.error.code,
        httpStatusLabel: `HTTP ${failure.status ?? 404}`,
        title: "Product not found",
        description:
          "We couldn't find a food listing for this barcode yet.",
        guidance:
          "Check every digit of the barcode, or try searching another packaged food item.",
        canRetry: false,
        retryAfterSeconds: null,
        tone: "secondary",
      };

    case "non_food":
      return {
        kind: failure.kind,
        code: failure.error.code,
        httpStatusLabel: `HTTP ${failure.status ?? 404}`,
        title: "Not a food product",
        description:
          "This barcode belongs to a non-food item, so nutrition ratings and food labels don't apply.",
        guidance:
          "Scan or enter a barcode from a packaged food or drink instead.",
        canRetry: false,
        retryAfterSeconds: null,
        tone: "secondary",
      };

    case "http_rate_limited":
      return {
        kind: failure.kind,
        code: failure.error.code,
        httpStatusLabel: `HTTP ${failure.status ?? 429}`,
        title: "Too many searches",
        description:
          "You've checked several products very quickly.",
        guidance: `Please pause for a moment.${retryHint}`,
        canRetry: true,
        retryAfterSeconds,
        tone: "warning",
      };

    case "local_rate_limited":
      return {
        kind: failure.kind,
        code: failure.error.code,
        httpStatusLabel: `HTTP ${failure.status ?? 503}`,
        title: "Search is busy right now",
        description:
          "We're temporarily slowing down new product lookups to keep the service steady.",
        guidance: `Please wait a moment and try again.${retryHint}`,
        canRetry: true,
        retryAfterSeconds,
        tone: "warning",
      };

    case "upstream_rate_limited":
      return {
        kind: failure.kind,
        code: failure.error.code,
        httpStatusLabel: `HTTP ${failure.status ?? 503}`,
        title: "Food database is busy",
        description:
          "Open Food Facts is temporarily limiting product requests.",
        guidance: `This usually clears quickly.${retryHint}`,
        canRetry: true,
        retryAfterSeconds,
        tone: "warning",
      };

    case "upstream_timeout":
      return {
        kind: failure.kind,
        code: failure.error.code,
        httpStatusLabel: `HTTP ${failure.status ?? 503}`,
        title: "Lookup took too long",
        description:
          "The food database didn't respond quickly enough for this product.",
        guidance: `Please try again in a moment.${retryHint}`,
        canRetry: true,
        retryAfterSeconds,
        tone: "warning",
      };

    case "upstream_unavailable":
      return {
        kind: failure.kind,
        code: failure.error.code,
        httpStatusLabel: `HTTP ${failure.status ?? 503}`,
        title: "Food database temporarily unavailable",
        description:
          "We couldn't load fresh product details from Open Food Facts right now.",
        guidance: `Please try again shortly.${retryHint}`,
        canRetry: true,
        retryAfterSeconds,
        tone: "warning",
      };

    case "upstream_malformed":
      return {
        kind: failure.kind,
        code: failure.error.code,
        httpStatusLabel: `HTTP ${failure.status ?? 502}`,
        title: "Product details couldn't be verified",
        description:
          "The data returned for this barcode couldn't pass safety checks, so it wasn't shown.",
        guidance:
          "Try again later, or check the physical label on the package.",
        canRetry: true,
        retryAfterSeconds,
        tone: "destructive",
      };

    case "malformed_response":
      return {
        kind: failure.kind,
        code: failure.error.code,
        httpStatusLabel:
          failure.status !== null ? `HTTP ${failure.status}` : "Invalid response",
        title: "Couldn't read product response",
        description:
          "We received an unexpected response while loading this product.",
        guidance: "Please try again or search for another product.",
        canRetry: true,
        retryAfterSeconds,
        tone: "destructive",
      };

    case "network_error":
      return {
        kind: failure.kind,
        code: "NETWORK_ERROR",
        httpStatusLabel: "Connection error",
        title: "Can't connect right now",
        description:
          "We couldn't reach the product lookup service.",
        guidance:
          "Check your internet connection and try again shortly.",
        canRetry: true,
        retryAfterSeconds: null,
        tone: "destructive",
      };

    case "internal_error":
      return {
        kind: failure.kind,
        code: failure.error.code,
        httpStatusLabel: `HTTP ${failure.status ?? 500}`,
        title: "Something went wrong",
        description:
          "We ran into an unexpected issue while looking up this barcode.",
        guidance: "Please try again in a moment or return to the home search.",
        canRetry: true,
        retryAfterSeconds,
        tone: "destructive",
      };
  }
}

export async function loadProductForRoute(
  rawBarcodeParam: string,
  options: FetchProductOptions = {}
): Promise<ProductRouteViewModel> {
  const submittedBarcode = decodeBarcodeParam(rawBarcodeParam);
  const result = await fetchProductByBarcode(submittedBarcode, options);

  if (result.ok) {
    return {
      kind: "ok",
      submittedBarcode,
      product: result.product,
    };
  }

  return {
    kind: "error",
    submittedBarcode,
    failure: result,
    presentation: getProductErrorPresentation(result),
  };
}

// ---------------------------------------------------------------------------
// Label Verification Summary & Semicircular Gauge View Models
// ---------------------------------------------------------------------------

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
    const pct = clampGaugePercent(summary.score);
    const clean10 =
      summary.score10 ??
      (summary.score !== null ? formatDisplayDecimal(summary.score) ?? summary.score : "?");
    return {
      mode: "point",
      scorePercent: pct,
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
    const minPct = clampGaugePercent(summary.scoreMin);
    const maxPct = clampGaugePercent(summary.scoreMax);
    const cleanMin = summary.score10Min ?? "?";
    const cleanMax = summary.score10Max ?? "?";
    const bandOrder: readonly GradeBand[] = ["E", "D", "C", "B", "A"];
    const startIdx = summary.gradeMin ? bandOrder.indexOf(summary.gradeMin) : -1;
    const endIdx = summary.gradeMax ? bandOrder.indexOf(summary.gradeMax) : -1;
    const intervalGrades =
      startIdx >= 0 && endIdx >= startIdx
        ? bandOrder.slice(startIdx, endIdx + 1)
        : summary.gradeMin
          ? [summary.gradeMin]
          : [];
    return {
      mode: "interval",
      scorePercent: null,
      minPercent: minPct,
      maxPercent: maxPct,
      centerValueText: `${cleanMin}–${cleanMax}`,
      centerUnitText: "/ 10",
      gradeText: summary.gradeHeadline,
      activeGrade: summary.gradeMin === summary.gradeMax ? summary.gradeMin : null,
      intervalGrades,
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
    const boundedSugarsClause =
      summary.sugarBasis === "bounded_total_sugars_interval"
        ? " Added sugars weren't listed separately, so total sugars were used to estimate this range."
        : " Some fiber or protein details were missing, so an honest range is shown instead of guessing.";
    const policyCapClause = summary.policyCapNotice
      ? ` ${summary.policyCapNotice}`
      : "";
    return {
      headline: `${summary.scoreHeadline} — ${summary.gradeHeadline}`,
      body: `Estimated rating range.${boundedSugarsClause}${policyCapClause}`,
      withholdingCode: null,
    };
  }

  if (summary.status === "withheld" && summary.withholding) {
    const isOutOfScope = summary.unavailabilityKind === "out_of_scope";
    const detail = summary.explanationSummary || summary.withholding.description;
    return {
      headline: isOutOfScope
        ? summary.withholding.title
        : summary.withholding.title || "Not enough reliable data to rate",
      body: isOutOfScope
        ? detail
        : `${detail} OWL leaves this product unrated rather than guessing missing figures.`,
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

export interface NutritionHighlightTile {
  key: string;
  label: string;
  valueText: string;
  secondaryText: string | null;
  tone: "normal" | "zero" | "warning" | "danger" | "muted";
  originLabel: string | null;
}

export interface NutritionHighlightsSummary {
  basis: NutritionBasis | null;
  basisLabel: string | null;
  tiles: NutritionHighlightTile[];
}

function resolveHighlightsBasis(
  nutrition: ProductNutritionResponse,
  scoring: ProductScoringResponse | null
): NutritionBasis | null {
  const scoringBasis = scoring?.basis;
  if (scoringBasis && nutrition.facts.some((f) => f.basis === scoringBasis)) {
    return scoringBasis;
  }
  for (const candidate of BASIS_ORDER) {
    if (nutrition.facts.some((f) => f.basis === candidate)) {
      return candidate;
    }
  }
  const missingByBasis = groupMissingFieldsByBasis(nutrition.missing_fields);
  for (const candidate of BASIS_ORDER) {
    if (missingByBasis[candidate].length > 0) {
      return candidate;
    }
  }
  return null;
}

function formatHighlightRow(
  key: string,
  label: string,
  row: FormattedNutritionRow | undefined,
  secondaryRow?: FormattedNutritionRow | undefined
): NutritionHighlightTile {
  if (!row) {
    return {
      key,
      label,
      valueText: "Information unavailable",
      secondaryText: null,
      tone: "muted",
      originLabel: null,
    };
  }

  let secondaryText: string | null = null;
  if (
    secondaryRow?.isAvailable &&
    secondaryRow.value !== null &&
    row.isAvailable
  ) {
    const cleanSec =
      formatDisplayDecimal(secondaryRow.value) ?? secondaryRow.value;
    secondaryText = `${cleanSec}${secondaryRow.unit ? `\u00A0${secondaryRow.unit}` : ""}`;
  }

  if (row.isAvailable && row.value !== null) {
    const clean = formatDisplayDecimal(row.value) ?? row.value;
    const unit = row.unit ? `\u00A0${row.unit}` : "";
    return {
      key,
      label,
      valueText: `${clean}${unit}`,
      secondaryText,
      tone: row.isZero ? "zero" : "normal",
      originLabel: row.isZero ? "Declared 0" : row.originLabel,
    };
  }

  if (row.isConflicting) {
    const reported = row.reportedValue
      ? formatDisplayDecimal(row.reportedValue) ?? row.reportedValue
      : null;
    const unit = row.unit ? `\u00A0${row.unit}` : "";
    return {
      key,
      label,
      valueText: "Conflicting",
      secondaryText: reported ? `Reported: ${reported}${unit}` : null,
      tone: "warning",
      originLabel: "Needs review",
    };
  }

  if (row.isInvalid) {
    return {
      key,
      label,
      valueText: "Rejected",
      secondaryText:
        row.rawSourceLabel ??
        (row.rawValueText
          ? `Upstream: ${row.rawValueText}${row.rawUnit ? ` ${row.rawUnit}` : ""}`
          : null),
      tone: "danger",
      originLabel: "Invalid value",
    };
  }

  return {
    key,
    label,
    valueText: "Information unavailable",
    secondaryText: null,
    tone: "muted",
    originLabel: null,
  };
}

export function buildNutritionHighlights(
  nutrition: ProductNutritionResponse,
  scoring: ProductScoringResponse | null
): NutritionHighlightsSummary {
  const basis = resolveHighlightsBasis(nutrition, scoring);
  const rowMap = new Map<string, FormattedNutritionRow>();

  if (basis) {
    for (const fact of nutrition.facts) {
      if (fact.basis === basis) {
        rowMap.set(fact.nutrient_key, formatNutritionRow(fact));
      }
    }
  }

  const kcalRow = rowMap.get("energy_kcal");
  const kjRow = rowMap.get("energy_kj");
  const useKjPrimary =
    (!kcalRow || (!kcalRow.isAvailable && !kcalRow.isConflicting && !kcalRow.isInvalid)) &&
    kjRow !== undefined;

  const energyTile = useKjPrimary
    ? formatHighlightRow("energy_kj", "Energy", kjRow)
    : formatHighlightRow("energy_kcal", "Energy", kcalRow, kjRow);

  const tiles: NutritionHighlightTile[] = [
    energyTile,
    formatHighlightRow("sugars", "Sugar", rowMap.get("sugars")),
    formatHighlightRow("added_sugars", "Added sugar", rowMap.get("added_sugars")),
    formatHighlightRow("saturated_fat", "Saturated fat", rowMap.get("saturated_fat")),
    formatHighlightRow("sodium", "Sodium", rowMap.get("sodium")),
    formatHighlightRow("proteins", "Protein", rowMap.get("proteins")),
  ];

  const caffeineRow = rowMap.get("caffeine");
  if (caffeineRow && (caffeineRow.isAvailable || caffeineRow.isConflicting)) {
    tiles.push(formatHighlightRow("caffeine", "Caffeine", caffeineRow));
  }
  const cholesterolRow = rowMap.get("cholesterol");
  if (cholesterolRow && (cholesterolRow.isAvailable || cholesterolRow.isConflicting)) {
    tiles.push(formatHighlightRow("cholesterol", "Cholesterol", cholesterolRow));
  }

  return {
    basis,
    basisLabel: basis ? formatBasisLabel(basis) : null,
    tiles,
  };
}

export interface HeaderCaffeineAlert {
  level: "high" | "mentioned" | "declared";
  badgeLabel: string;
  detailText: string;
  perServingText: string | null;
  per100Text: string | null;
}

export interface HeaderUrgentNotice {
  id: string;
  tone: "danger" | "warning";
  label: string;
  detailPerServing: string | null;
  detailPer100: string | null;
  href: "#allergens" | "#verification-summary" | "#nutrition";
}

export interface NutritionAtAGlanceViewModel {
  servingPlan: ResolvedServingPlan;
  per100Basis: NutritionBasis | null;
  per100BasisLabel: string | null;
  per100Tiles: NutritionHighlightTile[];
  perServingTiles: NutritionHighlightTile[];
  caffeineAlert: HeaderCaffeineAlert | null;
  urgentHeaderNotices: HeaderUrgentNotice[];
}

function formatGramOrMgAmount(valueStr: string, unit: string | null): string {
  const num = Number(valueStr);
  if (Number.isFinite(num) && unit === "g" && num > 0 && num < 1) {
    const mg = Math.round(num * 1000);
    return `${mg} mg`;
  }
  const clean = formatDisplayDecimal(valueStr) ?? valueStr;
  return `${clean}${unit ? ` ${unit}` : ""}`;
}

function resolveScaledMgOrGram(
  per100Row: FormattedNutritionRow | undefined,
  servingWeightGOrMl: number | null,
  directServingRow: FormattedNutritionRow | undefined
): string | null {
  if (directServingRow?.isAvailable && directServingRow.value !== null && !directServingRow.isZero) {
    return formatGramOrMgAmount(directServingRow.value, directServingRow.unit);
  }
  if (
    per100Row?.isAvailable &&
    per100Row.value !== null &&
    !per100Row.isZero &&
    servingWeightGOrMl !== null &&
    servingWeightGOrMl > 0
  ) {
    const scaled = (Number(per100Row.value) * servingWeightGOrMl) / 100;
    if (Number.isFinite(scaled) && scaled > 0) {
      if (per100Row.unit === "g" && scaled < 1) {
        return `${Math.round(scaled * 1000)} mg`;
      }
      const rounded = scaled >= 10 ? Number(scaled.toFixed(1)) : Number(scaled.toFixed(2));
      return `${rounded}${per100Row.unit ? ` ${per100Row.unit}` : ""}`;
    }
  }
  return null;
}

function buildRowMapForBasis(
  nutrition: ProductNutritionResponse,
  basis: NutritionBasis | null
): Map<string, FormattedNutritionRow> {
  const rowMap = new Map<string, FormattedNutritionRow>();
  if (!basis) {
    return rowMap;
  }
  for (const fact of nutrition.facts) {
    if (fact.basis === basis) {
      rowMap.set(fact.nutrient_key, formatNutritionRow(fact));
    }
  }
  return rowMap;
}

function buildScaledEnergyTile(
  kcalRow: FormattedNutritionRow | undefined,
  kjRow: FormattedNutritionRow | undefined,
  servingWeightGOrMl: number | null,
  directKcalRow: FormattedNutritionRow | undefined,
  directKjRow: FormattedNutritionRow | undefined
): NutritionHighlightTile {
  const useKjPrimary =
    (!kcalRow || (!kcalRow.isAvailable && !kcalRow.isConflicting && !kcalRow.isInvalid)) &&
    (!directKcalRow ||
      (!directKcalRow.isAvailable && !directKcalRow.isConflicting && !directKcalRow.isInvalid)) &&
    Boolean(kjRow || directKjRow);

  if (useKjPrimary) {
    const primary = resolveServingNutrientValue(kjRow, servingWeightGOrMl, directKjRow);
    return {
      key: "energy_kj",
      label: "Energy",
      valueText: primary.valueText,
      secondaryText: null,
      tone: primary.tone,
      originLabel: primary.originLabel,
    };
  }

  const kcalScaled = resolveServingNutrientValue(kcalRow, servingWeightGOrMl, directKcalRow);
  const kjScaled = resolveServingNutrientValue(kjRow, servingWeightGOrMl, directKjRow);
  const secondaryText =
    kcalScaled.tone !== "muted" &&
    kcalScaled.tone !== "warning" &&
    kcalScaled.tone !== "danger" &&
    kjScaled.tone !== "muted" &&
    kjScaled.tone !== "warning" &&
    kjScaled.tone !== "danger"
      ? kjScaled.valueText
      : null;

  return {
    key: "energy_kcal",
    label: "Energy",
    valueText: kcalScaled.valueText,
    secondaryText,
    tone: kcalScaled.tone,
    originLabel: kcalScaled.originLabel,
  };
}

function resolveCaffeineAlert(
  warnings: ReturnType<typeof buildConsumerWarnings>,
  per100Map: Map<string, FormattedNutritionRow>,
  directServingMap: Map<string, FormattedNutritionRow>,
  servingPlan: ResolvedServingPlan
): HeaderCaffeineAlert | null {
  const basisText = servingPlan.per100Basis === "100ml" ? "100 ml" : "100 g";
  const caffeinePer100 = per100Map.get("caffeine");
  const caffeineServing = directServingMap.get("caffeine");

  const per100Text =
    caffeinePer100?.isAvailable && caffeinePer100.value !== null && !caffeinePer100.isZero
      ? `${formatGramOrMgAmount(caffeinePer100.value, caffeinePer100.unit)} / ${basisText}`
      : null;
  const perServingText = resolveScaledMgOrGram(
    caffeinePer100,
    servingPlan.servingWeightGOrMl,
    caffeineServing
  );

  const highWarning = warnings.find((w) => w.id === "nutrient-high-caffeine");
  if (highWarning) {
    return {
      level: "high",
      badgeLabel: "High caffeine",
      detailText: highWarning.detail,
      perServingText: perServingText ? `${perServingText} / serving` : null,
      per100Text,
    };
  }

  const hasNumeric =
    (caffeinePer100 &&
      (caffeinePer100.isAvailable || caffeinePer100.isConflicting || caffeinePer100.isInvalid)) ||
    (caffeineServing &&
      (caffeineServing.isAvailable || caffeineServing.isConflicting || caffeineServing.isInvalid));

  if (hasNumeric) {
    if (caffeinePer100?.isConflicting || caffeineServing?.isConflicting) {
      return {
        level: "declared",
        badgeLabel: "Caffeine: conflicting",
        detailText: "Caffeine entries disagree; verify the physical package label.",
        perServingText: null,
        per100Text: null,
      };
    }
    if (caffeinePer100?.isInvalid || caffeineServing?.isInvalid) {
      return {
        level: "declared",
        badgeLabel: "Caffeine: invalid entry",
        detailText: "Reported caffeine value failed validation.",
        perServingText: null,
        per100Text: null,
      };
    }
    const row = caffeinePer100?.isAvailable ? caffeinePer100 : caffeineServing;
    if (row?.isZero) {
      return {
        level: "declared",
        badgeLabel: "Caffeine: 0 (declared)",
        detailText: "Label reports 0 caffeine.",
        perServingText: "0 (declared)",
        per100Text: "0 (declared)",
      };
    }
    const clean = row?.value ? formatGramOrMgAmount(row.value, row.unit) : "";
    return {
      level: "declared",
      badgeLabel: "Contains caffeine",
      detailText: `Reported caffeine: ${clean} per ${caffeinePer100?.isAvailable ? basisText : "serving"}.`,
      perServingText: perServingText ? `${perServingText} / serving` : null,
      per100Text,
    };
  }

  const mentionedWarning = warnings.find((w) => w.id === "ingredient-caffeine-mentioned");
  if (mentionedWarning) {
    return {
      level: "mentioned",
      badgeLabel: "Contains caffeine source",
      detailText: mentionedWarning.detail,
      perServingText: null,
      per100Text: null,
    };
  }

  return null;
}

function buildUrgentHeaderNotices(
  warnings: ReturnType<typeof buildConsumerWarnings>,
  per100Map: Map<string, FormattedNutritionRow>,
  directServingMap: Map<string, FormattedNutritionRow>,
  servingPlan: ResolvedServingPlan,
  caffeineAlert: HeaderCaffeineAlert | null
): HeaderUrgentNotice[] {
  const notices: HeaderUrgentNotice[] = [];
  const basisText = servingPlan.per100Basis === "100ml" ? "100 ml" : "100 g";

  // 1. High-priority Allergen conflicts or confirmed declarations
  const allergenPriorityIds = [
    "allergen-conflict",
    "allergen-contains-declared",
    "allergen-contains-reported",
  ];
  for (const id of allergenPriorityIds) {
    const match = warnings.find((w) => w.id === id);
    if (match) {
      notices.push({
        id: match.id,
        tone: "danger",
        label: match.title,
        detailPerServing: null,
        detailPer100: null,
        href: "#allergens",
      });
      break;
    }
  }

  // 2. Quantified or ingredient-mentioned Caffeine (skipping explicit declared 0)
  if (caffeineAlert && caffeineAlert.badgeLabel !== "Caffeine: 0 (declared)") {
    notices.push({
      id: "header-caffeine",
      tone: caffeineAlert.level === "high" ? "danger" : "warning",
      label: caffeineAlert.badgeLabel,
      detailPerServing: caffeineAlert.perServingText
        ? caffeineAlert.per100Text
          ? `${caffeineAlert.perServingText} (${caffeineAlert.per100Text})`
          : caffeineAlert.perServingText
        : caffeineAlert.per100Text,
      detailPer100: caffeineAlert.per100Text,
      href: "#verification-summary",
    });
  }

  // 3. Non-zero declared Trans Fat or Alcohol when reported in nutrition
  for (const [key, title] of [
    ["trans_fat", "Trans fat"],
    ["alcohol", "Contains alcohol"],
  ] as const) {
    const row100 = per100Map.get(key);
    const rowServ = directServingMap.get(key);
    const hasNonZero =
      (row100?.isAvailable && row100.value !== null && !row100.isZero && Number(row100.value) > 0) ||
      (rowServ?.isAvailable && rowServ.value !== null && !rowServ.isZero && Number(rowServ.value) > 0);
    if (hasNonZero) {
      const servVal = resolveScaledMgOrGram(row100, servingPlan.servingWeightGOrMl, rowServ);
      const per100Val =
        row100?.isAvailable && row100.value !== null
          ? `${formatDisplayDecimal(row100.value) ?? row100.value}${row100.unit ? ` ${row100.unit}` : ""} / ${basisText}`
          : null;
      notices.push({
        id: `header-${key}`,
        tone: "warning",
        label: title,
        detailPerServing: servVal ? `${servVal} / serving` : per100Val,
        detailPer100: per100Val,
        href: "#nutrition",
      });
    }
  }

  // 4. Artificial / non-nutritive sweeteners or conflicting nutrition
  const nnsWarning = warnings.find((w) => w.id === "ingredient-artificial-sweeteners");
  if (nnsWarning) {
    notices.push({
      id: nnsWarning.id,
      tone: "warning",
      label: "Contains artificial sweeteners",
      detailPerServing: null,
      detailPer100: null,
      href: "#verification-summary",
    });
  }

  const conflictWarning = warnings.find((w) => w.id === "dq-conflicting-nutrition");
  if (conflictWarning) {
    notices.push({
      id: conflictWarning.id,
      tone: "warning",
      label: "Conflicting nutrition entries",
      detailPerServing: null,
      detailPer100: null,
      href: "#verification-summary",
    });
  }

  return notices;
}

/**
 * Builds the compact header "Nutrition at a Glance" summary across both
 * verified per-100g/ml values and per-serving / per-packet values.
 */
export function buildNutritionAtAGlance(
  product: ProductResponse
): NutritionAtAGlanceViewModel {
  const servingPlan = resolveServingPlan(
    product.identity,
    product.nutrition,
    product.scoring
  );
  const per100Basis: NutritionBasis | null =
    servingPlan.per100Basis ??
    (servingPlan.hasDirectServingFacts ? "serving" : null);

  const per100Map = buildRowMapForBasis(product.nutrition, per100Basis);
  const directServingMap = buildRowMapForBasis(product.nutrition, "serving");

  const useSaltFallback =
    !per100Map.has("sodium") &&
    !directServingMap.has("sodium") &&
    (per100Map.has("salt") || directServingMap.has("salt"));

  // Strictly 8 core macro tiles for a symmetric 4x2 desktop grid
  const nutrientSpecs: Array<{
    key: string;
    label: string;
  }> = [
    { key: "proteins", label: "Protein" },
    { key: "carbohydrates", label: "Carbohydrates" },
    { key: "sugars", label: "Sugar" },
    { key: "added_sugars", label: "Added sugar" },
    { key: "fat", label: "Total fat" },
    { key: "saturated_fat", label: "Saturated fat" },
    useSaltFallback
      ? { key: "salt", label: "Salt" }
      : { key: "sodium", label: "Sodium" },
  ];

  const per100Kcal = per100Map.get("energy_kcal");
  const per100Kj = per100Map.get("energy_kj");
  const per100UseKjPrimary =
    (!per100Kcal ||
      (!per100Kcal.isAvailable && !per100Kcal.isConflicting && !per100Kcal.isInvalid)) &&
    per100Kj !== undefined;

  const per100EnergyTile = per100UseKjPrimary
    ? formatHighlightRow("energy_kj", "Energy", per100Kj)
    : formatHighlightRow("energy_kcal", "Energy", per100Kcal, per100Kj);

  const per100Tiles: NutritionHighlightTile[] = [
    per100EnergyTile,
    ...nutrientSpecs.map((spec) =>
      formatHighlightRow(spec.key, spec.label, per100Map.get(spec.key))
    ),
  ];

  let perServingTiles: NutritionHighlightTile[] = [];
  if (servingPlan.canCalculatePerServing) {
    const scaleBasisMap = per100Basis === "serving" ? new Map() : per100Map;
    const perServingEnergy = buildScaledEnergyTile(
      scaleBasisMap.get("energy_kcal"),
      scaleBasisMap.get("energy_kj"),
      servingPlan.servingWeightGOrMl,
      directServingMap.get("energy_kcal"),
      directServingMap.get("energy_kj")
    );
    perServingTiles = [
      perServingEnergy,
      ...nutrientSpecs.map((spec) => {
        const scaled = resolveServingNutrientValue(
          scaleBasisMap.get(spec.key),
          servingPlan.servingWeightGOrMl,
          directServingMap.get(spec.key)
        );
        return {
          key: spec.key,
          label: spec.label,
          valueText: scaled.valueText,
          secondaryText: null,
          tone: scaled.tone,
          originLabel: scaled.originLabel,
        };
      }),
    ];
  }

  const warnings = buildConsumerWarnings(product);
  const caffeineAlert = resolveCaffeineAlert(
    warnings,
    per100Map,
    directServingMap,
    servingPlan
  );
  const urgentHeaderNotices = buildUrgentHeaderNotices(
    warnings,
    per100Map,
    directServingMap,
    servingPlan,
    caffeineAlert
  );

  return {
    servingPlan,
    per100Basis,
    per100BasisLabel: per100Basis ? formatBasisLabel(per100Basis) : null,
    per100Tiles,
    perServingTiles,
    caffeineAlert,
    urgentHeaderNotices,
  };
}

export interface CalculatedServingTableSection {
  servingLabel: string;
  sourceLabel: string;
  rows: Array<{
    nutrientKey: string;
    label: string;
    valueText: string;
    tone: "normal" | "zero" | "warning" | "danger" | "muted";
    originLabel: string | null;
    isCalculatedFromPer100: boolean;
  }>;
}

/**
 * Provides a full calculated per-serving table section for NutritionSection
 * when verified 100g/ml facts and serving weight exist without raw OFF serving rows.
 */
export function buildCalculatedServingTableSection(
  identity: ProductIdentityResponse,
  nutrition: ProductNutritionResponse,
  scoring: ProductScoringResponse | null
): CalculatedServingTableSection | null {
  const plan = resolveServingPlan(identity, nutrition, scoring);
  if (
    !plan.canCalculatePerServing ||
    plan.servingWeightGOrMl === null ||
    !plan.per100Basis
  ) {
    return null;
  }

  const groups = groupNutritionByBasis(nutrition);
  const per100Group = groups.find((g) => g.basis === plan.per100Basis);
  if (!per100Group || per100Group.rows.length === 0) {
    return null;
  }

  const directServingMap = buildRowMapForBasis(nutrition, "serving");

  return {
    servingLabel: plan.servingLabel ?? `${plan.servingWeightGOrMl} ${plan.servingUnit ?? ""}`,
    sourceLabel: plan.sourceLabel,
    rows: per100Group.rows.map((row) => {
      const scaled = resolveServingNutrientValue(
        row,
        plan.servingWeightGOrMl,
        directServingMap.get(row.nutrientKey)
      );
      return {
        nutrientKey: row.nutrientKey,
        label: row.label,
        valueText: scaled.valueText,
        tone: scaled.tone,
        originLabel: scaled.originLabel,
        isCalculatedFromPer100: scaled.isCalculatedFromPer100,
      };
    }),
  };
}

export interface SafetyVerificationIndicators {
  containsNames: string[];
  mayContainNames: string[];
  tracesState: "confirmed_traces" | "declared_free_from" | "unknown_traces";
  tracesHeadline: string;
  hasUnknownAllergens: boolean;
  allergenConflictCount: number;
  hasInferredTraces: boolean;
  ingredientStatus: "clean_tree" | "warnings" | "raw_only" | "missing";
  ingredientHeadline: string;
  ingredientDetail: string | null;
}

export function buildSafetyVerificationIndicators(
  product: ProductResponse
): SafetyVerificationIndicators {
  const allergenSummary = formatAllergensSummary(product.allergens);
  const containsNames = allergenSummary.contains.map((a) => a.allergenName);
  const mayContainNames = allergenSummary.mayContain.map((a) => a.allergenName);

  let tracesState: SafetyVerificationIndicators["tracesState"] = "unknown_traces";
  let tracesHeadline = "Trace coverage unknown / unconfirmed — inspect package label";

  if (mayContainNames.length > 0) {
    tracesState = "confirmed_traces";
    tracesHeadline = `May contain traces: ${mayContainNames.join(", ")}`;
  } else if (allergenSummary.isSafeToTreatAsFreeFrom) {
    tracesState = "declared_free_from";
    tracesHeadline = "Declared free-from (no unknown trace gaps reported)";
  }

  const statements = formatIngredients(product.ingredients);
  const hasContaminated = statements.some((s) => s.hasContaminatedNodes);
  const hasUnparseable = statements.some((s) => s.isUnparseable);
  const hasContradiction = statements.some((s) => s.hasPercentContradiction);
  const hasUnrecognized = statements.some((s) => s.hasUnrecognizedNodes);
  const hasStructured = statements.some((s) => s.hasStructuredTree);
  const hasRawOnly = statements.some((s) => s.isRawOnly);

  let ingredientStatus: SafetyVerificationIndicators["ingredientStatus"] = "missing";
  let ingredientHeadline = "No ingredient statement reported";
  let ingredientDetail: string | null = null;

  if (hasContaminated || hasUnparseable || hasContradiction) {
    ingredientStatus = "warnings";
    if (hasContaminated) {
      ingredientHeadline = "Ingredient hierarchy contains non-ingredient pack text";
      ingredientDetail = "Percentage estimates withheld; verify against the original statement.";
    } else if (hasUnparseable) {
      ingredientHeadline = "Structured ingredient parsing failed";
      ingredientDetail = "Inspect the preserved raw ingredient statement below.";
    } else {
      ingredientHeadline = "Conflicting upstream ingredient percentages";
      ingredientDetail = "Synthetic percentage estimates at conflicting levels withheld.";
    }
  } else if (hasUnrecognized) {
    ingredientStatus = "warnings";
    ingredientHeadline = "Unrecognized tokens in structured ingredients";
    ingredientDetail = "Some upstream items were not matched in taxonomy and remain verbatim.";
  } else if (hasStructured) {
    ingredientStatus = "clean_tree";
    ingredientHeadline = "Structured ingredient statement parsed";
    ingredientDetail = `${statements.length} language record${statements.length === 1 ? "" : "s"} preserved.`;
  } else if (hasRawOnly) {
    ingredientStatus = "raw_only";
    ingredientHeadline = "Raw ingredient statement preserved";
    ingredientDetail = "No structured tree available; full label text shown below.";
  }

  return {
    containsNames,
    mayContainNames,
    tracesState,
    tracesHeadline,
    hasUnknownAllergens: allergenSummary.hasAnyUnknown,
    allergenConflictCount: allergenSummary.conflicts.length,
    hasInferredTraces: allergenSummary.hasInferredClaims,
    ingredientStatus,
    ingredientHeadline,
    ingredientDetail,
  };
}
