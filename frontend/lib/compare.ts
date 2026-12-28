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
import { decodeBarcodeParam, type ProductRouteViewModel } from "./product-view";
import type { NutritionBasis, ProductResponse } from "./types";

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
