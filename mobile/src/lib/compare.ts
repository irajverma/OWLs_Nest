import {
  formatAllergensSummary,
  formatBasisLabel,
  formatDataQualitySummary,
  formatNutrientLabel,
  formatNutritionRow,
  formatProvenanceSummary,
  formatScoringSummary,
  type FormattedAllergensSummary,
  type FormattedDataQualitySummary,
  type FormattedNutritionRow,
  type FormattedProvenanceSummary,
  type FormattedScoringSummary,
} from "./formatters";
import type { NutritionBasis, ProductResponse } from "./types";

const BASIS_PRIORITY: readonly NutritionBasis[] = ["100g", "100ml", "serving"];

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

export interface ComparisonSideSnapshot {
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
  leftPct: number | null;
  rightPct: number | null;
}

export interface PairwiseComparisonSummary {
  left: ComparisonSideSnapshot;
  right: ComparisonSideSnapshot;
  sameProduct: boolean;
  hasBasisMismatch: boolean;
  basisMismatchReason: string | null;
  bothHaveScoringObject: boolean;
  bothScoreable: boolean;
  scoresDirectlyComparable: boolean;
  nutritionRows: PairedNutritionRow[];
}

function selectPrimaryBasis(product: ProductResponse): NutritionBasis | null {
  const scoringBasis = product.scoring?.basis;
  if (
    scoringBasis &&
    product.nutrition.facts.some((f) => f.basis === scoringBasis)
  ) {
    return scoringBasis;
  }
  for (const basis of BASIS_PRIORITY) {
    if (product.nutrition.facts.some((f) => f.basis === basis)) {
      return basis;
    }
  }
  return null;
}

function buildSideSnapshot(product: ProductResponse): ComparisonSideSnapshot {
  const primaryBasis = selectPrimaryBasis(product);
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

function computeBarPcts(
  left: FormattedNutritionRow | null,
  right: FormattedNutritionRow | null
): { leftPct: number | null; rightPct: number | null } {
  if (!left?.isAvailable || !right?.isAvailable || left.value === null || right.value === null) {
    return { leftPct: null, rightPct: null };
  }
  const lv = Number(left.value);
  const rv = Number(right.value);
  if (!Number.isFinite(lv) || !Number.isFinite(rv) || lv < 0 || rv < 0) {
    return { leftPct: null, rightPct: null };
  }
  const max = Math.max(lv, rv);
  if (max <= 0) {
    return { leftPct: null, rightPct: null };
  }
  return {
    leftPct: lv === 0 ? 0 : Math.max(4, Math.round((lv / max) * 100)),
    rightPct: rv === 0 ? 0 : Math.max(4, Math.round((rv / max) * 100)),
  };
}

export function buildPairwiseComparison(
  leftProduct: ProductResponse | null,
  rightProduct: ProductResponse | null
): PairwiseComparisonSummary | null {
  if (!leftProduct || !rightProduct) {
    return null;
  }

  const left = buildSideSnapshot(leftProduct);
  const right = buildSideSnapshot(rightProduct);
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

  const leftMap = new Map<string, FormattedNutritionRow>();
  if (left.primaryBasis !== null) {
    for (const fact of left.product.nutrition.facts) {
      if (fact.basis === left.primaryBasis) {
        leftMap.set(fact.nutrient_key, formatNutritionRow(fact));
      }
    }
  }
  const rightMap = new Map<string, FormattedNutritionRow>();
  if (right.primaryBasis !== null) {
    for (const fact of right.product.nutrition.facts) {
      if (fact.basis === right.primaryBasis) {
        rightMap.set(fact.nutrient_key, formatNutritionRow(fact));
      }
    }
  }

  const extraKeys = new Set<string>([...leftMap.keys(), ...rightMap.keys()]);
  for (const key of COMPARE_NUTRIENT_ORDER) {
    extraKeys.delete(key);
  }
  const orderedKeys = [
    ...COMPARE_NUTRIENT_ORDER.filter((k) => leftMap.has(k) || rightMap.has(k)),
    ...Array.from(extraKeys).sort(),
  ];

  const nutritionRows: PairedNutritionRow[] = orderedKeys.map((key) => {
    const l = leftMap.get(key) ?? null;
    const r = rightMap.get(key) ?? null;
    const bars = hasBasisMismatch ? { leftPct: null, rightPct: null } : computeBarPcts(l, r);
    return {
      nutrientKey: key,
      label: formatNutrientLabel(key),
      left: l,
      right: r,
      leftPct: bars.leftPct,
      rightPct: bars.rightPct,
    };
  });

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
