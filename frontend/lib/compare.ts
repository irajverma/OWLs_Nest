/**
 * Pure side-by-side comparison helpers for /compare.
 * Zero React/DOM dependencies; preserves exact Decimal strings and basis safety.
 */

import {
  formatAllergensSummary,
  formatBasisLabel,
  formatDataQualitySummary,
  formatNutritionRow,
  formatProvenanceSummary,
  formatScoringSummary,
  type FormattedAllergensSummary,
  type FormattedDataQualitySummary,
  type FormattedNutritionRow,
  type FormattedProvenanceSummary,
  type FormattedScoringSummary,
} from "./formatters";
import type { FetchProductOptions } from "./api";
import { MAX_RAW_BARCODE_LENGTH, safeValidateBarcode } from "./barcode";
import {
  decodeBarcodeParam,
  getProductErrorPresentation,
  loadProductForRoute,
  type ProductRouteViewModel,
} from "./product-view";
import type {
  NutritionBasis,
  ProductLookupResult,
  ProductResponse,
} from "./types";

const BASIS_PREFERENCE: readonly NutritionBasis[] = ["100g", "100ml", "serving"];

const COMPARE_NUTRIENT_ORDER: readonly string[] = [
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

const COMPARE_NUTRIENT_LABELS: Readonly<Record<string, string>> = {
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

export interface CompareQueryPair {
  barcodeA: string | null;
  barcodeB: string | null;
}

export interface SideComparisonSnapshot {
  product: ProductResponse;
  primaryBasis: NutritionBasis | null;
  primaryBasisLabel: string | null;
  scoring: FormattedScoringSummary;
  allergens: FormattedAllergensSummary;
  dataQuality: FormattedDataQualitySummary;
  provenance: FormattedProvenanceSummary;
}

export interface PairedNutritionRow {
  nutrientKey: string;
  label: string;
  left: FormattedNutritionRow | null;
  right: FormattedNutritionRow | null;
}

export interface PairwiseComparisonSummary {
  left: SideComparisonSnapshot;
  right: SideComparisonSnapshot;
  sameProduct: boolean;
  hasBasisMismatch: boolean;
  basisMismatchReason: string | null;
  bothHaveScoringObject: boolean;
  bothScoreable: boolean;
  scoresDirectlyComparable: boolean;
  nutritionRows: PairedNutritionRow[];
}

function normalizeQuerySlot(raw: string | string[] | undefined): string | null {
  const first = Array.isArray(raw) ? raw[0] : raw;
  if (typeof first !== "string") {
    return null;
  }
  const decoded = decodeBarcodeParam(first);
  return decoded === "" ? null : decoded;
}

export function parseCompareSearchParams(
  params: Record<string, string | string[] | undefined>
): CompareQueryPair {
  return {
    barcodeA: normalizeQuerySlot(params.a),
    barcodeB: normalizeQuerySlot(params.b),
  };
}

export function buildCompareUrl(
  barcodeA: string | null,
  barcodeB: string | null
): string {
  const qs = new URLSearchParams();
  if (barcodeA && barcodeA.trim() !== "") {
    qs.set("a", barcodeA.trim());
  }
  if (barcodeB && barcodeB.trim() !== "") {
    qs.set("b", barcodeB.trim());
  }
  const encoded = qs.toString();
  return encoded === "" ? "/compare" : `/compare?${encoded}`;
}

export function getPrimaryCompareBasis(
  product: ProductResponse
): NutritionBasis | null {
  if (product.scoring?.basis) {
    const scoringBasis = product.scoring.basis;
    if (product.nutrition.facts.some((f) => f.basis === scoringBasis)) {
      return scoringBasis;
    }
  }
  for (const basis of BASIS_PREFERENCE) {
    if (product.nutrition.facts.some((f) => f.basis === basis)) {
      return basis;
    }
  }
  return null;
}

function formatCompareNutrientLabel(nutrientKey: string): string {
  const known = COMPARE_NUTRIENT_LABELS[nutrientKey];
  if (known) {
    return known;
  }
  return nutrientKey
    .split("_")
    .filter(Boolean)
    .map((part) => part.charAt(0).toUpperCase() + part.slice(1))
    .join(" ");
}

function buildSideSnapshot(product: ProductResponse): SideComparisonSnapshot {
  const primaryBasis = getPrimaryCompareBasis(product);
  return {
    product,
    primaryBasis,
    primaryBasisLabel: primaryBasis ? formatBasisLabel(primaryBasis) : null,
    scoring: formatScoringSummary(product.scoring),
    allergens: formatAllergensSummary(product.allergens),
    dataQuality: formatDataQualitySummary(product.data_quality),
    provenance: formatProvenanceSummary(product.provenance),
  };
}

export function isCacheableCompareView(
  view: ProductRouteViewModel | null | undefined
): view is Extract<ProductRouteViewModel, { kind: "ok" }> {
  if (!view || view.kind !== "ok") {
    return false;
  }
  return (
    view.product.provenance.freshness_warning !== true &&
    view.product.provenance.cache_status !== "stale_fallback"
  );
}

/**
 * Updates the in-session comparison cache, retaining only successful lookups
 * without freshness concerns so stale fallbacks always retry on slot edits.
 */
export function updateCompareSessionCache(
  cacheMap: Map<string, ProductRouteViewModel>,
  barcodeA: string | null,
  leftView: ProductRouteViewModel | null,
  barcodeB: string | null,
  rightView: ProductRouteViewModel | null
): void {
  if (barcodeA) {
    if (isCacheableCompareView(leftView)) {
      cacheMap.set(barcodeA, leftView);
    } else {
      cacheMap.delete(barcodeA);
    }
  }
  if (barcodeB && barcodeB !== barcodeA) {
    if (isCacheableCompareView(rightView)) {
      cacheMap.set(barcodeB, rightView);
    } else {
      cacheMap.delete(barcodeB);
    }
  }
}

function sanitizeCompareErrorView(
  submittedBarcode: string,
  failure: Extract<ProductLookupResult, { ok: false }>
): Extract<ProductRouteViewModel, { kind: "error" }> {
  const presentation = getProductErrorPresentation(failure);
  return {
    kind: "error",
    submittedBarcode,
    failure: {
      ok: false,
      status: failure.status,
      kind: failure.kind,
      error: {
        code: presentation.code,
        message: presentation.description,
        details: null,
      },
      retryAfterSeconds: presentation.retryAfterSeconds,
    },
    presentation,
  };
}

/**
 * Server-action boundary helper for `/compare`: enforces string typing and
 * strict GS1 validation before contacting the backend, and strips raw error
 * messages/details before returning across the wire.
 */
export async function executeCompareSlotLookup(
  rawBarcode: unknown,
  loader: (
    barcode: string,
    options?: FetchProductOptions
  ) => Promise<ProductRouteViewModel> = loadProductForRoute,
  options?: FetchProductOptions
): Promise<ProductRouteViewModel> {
  if (typeof rawBarcode !== "string") {
    return sanitizeCompareErrorView("", {
      ok: false,
      status: 422,
      kind: "invalid_barcode",
      error: {
        code: "INVALID_BARCODE",
        message: "Barcode must be a string.",
        details: null,
      },
      retryAfterSeconds: null,
    });
  }

  const normalized = decodeBarcodeParam(rawBarcode);
  const boundedSubmitted =
    normalized.length > MAX_RAW_BARCODE_LENGTH
      ? normalized.slice(0, MAX_RAW_BARCODE_LENGTH)
      : normalized;

  const check = safeValidateBarcode(normalized);
  if (!check.ok) {
    return sanitizeCompareErrorView(boundedSubmitted, {
      ok: false,
      status: 422,
      kind: "invalid_barcode",
      error: {
        code: check.code,
        message: check.message,
        details: null,
      },
      retryAfterSeconds: null,
    });
  }

  const view = await loader(check.barcode.submitted, options);
  if (view.kind === "ok") {
    return view;
  }
  return sanitizeCompareErrorView(check.barcode.submitted, view.failure);
}

export function buildPairwiseComparison(
  leftView: ProductRouteViewModel | null,
  rightView: ProductRouteViewModel | null
): PairwiseComparisonSummary | null {
  if (leftView?.kind !== "ok" || rightView?.kind !== "ok") {
    return null;
  }

  const left = buildSideSnapshot(leftView.product);
  const right = buildSideSnapshot(rightView.product);

  const sameProduct = left.product.gtin14 === right.product.gtin14;

  const nutritionBasisMismatch =
    left.primaryBasis !== null &&
    right.primaryBasis !== null &&
    left.primaryBasis !== right.primaryBasis;
  const scoringBasisMismatch =
    left.scoring.basis !== null &&
    right.scoring.basis !== null &&
    left.scoring.basis !== right.scoring.basis;
  const hasBasisMismatch = nutritionBasisMismatch || scoringBasisMismatch;

  const basisMismatchReason = hasBasisMismatch
    ? `Product A is measured ${left.primaryBasisLabel?.toLowerCase() ?? "without a clear unit"} while Product B is measured ${right.primaryBasisLabel?.toLowerCase() ?? "without a clear unit"}. Amounts and ratings cannot be compared directly across different measurement units.`
    : null;

  const leftRowsMap = new Map<string, FormattedNutritionRow>();
  if (left.primaryBasis !== null) {
    for (const fact of left.product.nutrition.facts) {
      if (fact.basis === left.primaryBasis) {
        leftRowsMap.set(fact.nutrient_key, formatNutritionRow(fact));
      }
    }
  }

  const rightRowsMap = new Map<string, FormattedNutritionRow>();
  if (right.primaryBasis !== null) {
    for (const fact of right.product.nutrition.facts) {
      if (fact.basis === right.primaryBasis) {
        rightRowsMap.set(fact.nutrient_key, formatNutritionRow(fact));
      }
    }
  }

  const extraKeys = new Set<string>([
    ...leftRowsMap.keys(),
    ...rightRowsMap.keys(),
  ]);
  for (const coreKey of COMPARE_NUTRIENT_ORDER) {
    extraKeys.delete(coreKey);
  }
  const orderedKeys = [
    ...COMPARE_NUTRIENT_ORDER,
    ...Array.from(extraKeys).sort(),
  ];

  const nutritionRows: PairedNutritionRow[] = orderedKeys.map((key) => ({
    nutrientKey: key,
    label: formatCompareNutrientLabel(key),
    left: leftRowsMap.get(key) ?? null,
    right: rightRowsMap.get(key) ?? null,
  }));

  const bothHaveScoringObject =
    left.product.scoring !== null && right.product.scoring !== null;
  const bothScoreable =
    (left.scoring.status === "point" || left.scoring.status === "interval") &&
    (right.scoring.status === "point" || right.scoring.status === "interval");

  return {
    left,
    right,
    sameProduct,
    hasBasisMismatch,
    basisMismatchReason,
    bothHaveScoringObject,
    bothScoreable,
    scoresDirectlyComparable: bothScoreable && !hasBasisMismatch,
    nutritionRows,
  };
}
