/**
 * Pure presentation helpers and route-level loader for /product/[barcode].
 * Zero React/DOM dependencies; reuses Stage 1 API client and formatters.
 */

import { type FetchProductOptions, fetchProductByBarcode } from "./api";
import {
  formatBasisLabel,
  groupMissingFieldsByBasis,
  groupNutritionByBasis,
  type NutritionBasisGroup,
} from "./formatters";
import type {
  LookupCacheStatus,
  NutritionBasis,
  ProductLookupErrorKind,
  ProductLookupResult,
  ProductNutritionResponse,
  ProductResponse,
  SourceRecordStatus,
  SourceRefreshStatus,
} from "./types";

export { isSafeHttpUrl } from "./urls";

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
        title: "Invalid barcode format",
        description:
          "The submitted barcode did not pass GS1 validation. Supported formats are 8-digit EAN-8, 12-digit UPC-A, 13-digit EAN-13, and 14-digit GTIN-14 with a valid check digit.",
        guidance:
          "Check the digits printed below the package barcode and try looking it up again.",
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
          "No food product matching this barcode was found in the local OWL's Nest cache or Open Food Facts.",
        guidance:
          "Confirm every digit of the barcode, or try another packaged food item.",
        canRetry: false,
        retryAfterSeconds: null,
        tone: "secondary",
      };

    case "non_food":
      return {
        kind: failure.kind,
        code: failure.error.code,
        httpStatusLabel: `HTTP ${failure.status ?? 404}`,
        title: "Non-food product excluded",
        description:
          "Open Food Facts identifies this barcode as a non-food item, which is outside OWL's Nest packaged-food nutrition scope.",
        guidance:
          "Enter a barcode for a packaged food or beverage product instead.",
        canRetry: false,
        retryAfterSeconds: null,
        tone: "secondary",
      };

    case "http_rate_limited":
      return {
        kind: failure.kind,
        code: failure.error.code,
        httpStatusLabel: `HTTP ${failure.status ?? 429}`,
        title: "Too many lookup requests",
        description:
          "You have sent too many product lookup requests in a short window.",
        guidance: `Request throttling is temporary.${retryHint}`,
        canRetry: true,
        retryAfterSeconds,
        tone: "warning",
      };

    case "local_rate_limited":
      return {
        kind: failure.kind,
        code: failure.error.code,
        httpStatusLabel: `HTTP ${failure.status ?? 503}`,
        title: "Upstream lookup rate limit reached",
        description:
          "OWL's Nest temporarily paused new uncached Open Food Facts requests to stay within its shared API request budget.",
        guidance: `Previously cached products remain fast; for this uncached barcode,${retryHint.toLowerCase()}`,
        canRetry: true,
        retryAfterSeconds,
        tone: "warning",
      };

    case "upstream_rate_limited":
      return {
        kind: failure.kind,
        code: failure.error.code,
        httpStatusLabel: `HTTP ${failure.status ?? 503}`,
        title: "Open Food Facts rate limit exceeded",
        description:
          "Open Food Facts temporarily throttled product requests from the lookup service.",
        guidance: `This condition is temporary.${retryHint}`,
        canRetry: true,
        retryAfterSeconds,
        tone: "warning",
      };

    case "upstream_timeout":
      return {
        kind: failure.kind,
        code: failure.error.code,
        httpStatusLabel: `HTTP ${failure.status ?? 503}`,
        title: "Open Food Facts timed out",
        description:
          "The upstream Open Food Facts request did not complete within the allowed time window.",
        guidance: `Upstream latency is usually brief.${retryHint}`,
        canRetry: true,
        retryAfterSeconds,
        tone: "warning",
      };

    case "upstream_unavailable":
      return {
        kind: failure.kind,
        code: failure.error.code,
        httpStatusLabel: `HTTP ${failure.status ?? 503}`,
        title: "Open Food Facts temporarily unavailable",
        description:
          "The lookup service could not obtain fresh product data from Open Food Facts right now.",
        guidance: `Try refreshing this page shortly.${retryHint}`,
        canRetry: true,
        retryAfterSeconds,
        tone: "warning",
      };

    case "upstream_malformed":
      return {
        kind: failure.kind,
        code: failure.error.code,
        httpStatusLabel: `HTTP ${failure.status ?? 502}`,
        title: "Malformed upstream product data",
        description:
          "Open Food Facts returned a product payload that failed safety and schema validation, so it was not displayed as valid nutrition data.",
        guidance:
          "Try again later, or verify the product directly against its physical packaging.",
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
        title: "Unreadable product API response",
        description:
          "The frontend received a response from the product API that did not match the expected contract.",
        guidance: "Please retry the lookup or return to the home search page.",
        canRetry: true,
        retryAfterSeconds,
        tone: "destructive",
      };

    case "network_error":
      return {
        kind: failure.kind,
        code: "NETWORK_ERROR",
        httpStatusLabel: "Connection error",
        title: "Unable to reach lookup service",
        description:
          "The product lookup backend could not be reached right now.",
        guidance:
          "Confirm the backend service is running and try again shortly.",
        canRetry: true,
        retryAfterSeconds: null,
        tone: "destructive",
      };

    case "internal_error":
      return {
        kind: failure.kind,
        code: failure.error.code,
        httpStatusLabel: `HTTP ${failure.status ?? 500}`,
        title: "Unexpected lookup error",
        description:
          "The product lookup service encountered an unexpected error while processing this barcode.",
        guidance: "Please retry in a moment or return to the barcode lookup page.",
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
