/**
 * Pure frontend helpers for realistic serving-size display, multipack
 * disambiguation, and verified per-serving nutrition scaling.
 *
 * Strictly display-only: never modifies backend scoring formulas, inputs, or
 * eligibility rules, and never fabricates missing counts, weights, or values.
 */

import {
  formatDisplayDecimal,
  type FormattedNutritionRow,
} from "./formatters";
import type {
  ProductIdentityResponse,
  ProductNutritionResponse,
  ProductScoringResponse,
} from "./types";

export type BaseMassVolumeUnit = "g" | "ml";
export type ServingSourceKind = "declared" | "owl_estimated" | "unavailable";

export interface PackageQuantitySummary {
  rawText: string | null;
  totalQuantityGOrMl: number | null;
  baseUnit: BaseMassVolumeUnit | null;
  isMultipack: boolean;
  packCount: number | null;
  unitPackQuantityGOrMl: number | null;
  multipackInconsistent: boolean;
  totalDisplayLabel: string | null;
  unitPackDisplayLabel: string | null;
  multipackCountLabel: string | null;
}

export interface ResolvedServingPlan {
  source: ServingSourceKind;
  sourceLabel: string;
  per100Basis: "100g" | "100ml" | null;
  hasDirectServingFacts: boolean;
  servingLabel: string | null;
  servingWeightGOrMl: number | null;
  servingUnit: BaseMassVolumeUnit | null;
  servingsPerPackText: string | null;
  unavailableReason: string | null;
  canCalculatePerServing: boolean;
  packageSummary: PackageQuantitySummary;
}

export interface ScaledServingValue {
  valueText: string;
  unitText: string | null;
  tone: "normal" | "zero" | "warning" | "danger" | "muted";
  originLabel: string | null;
  isCalculatedFromPer100: boolean;
}

const SINGLE_SERVE_SOLID_CATEGORY_PATTERNS = [
  /instant-noodles/,
  /noodle-soups/,
  /\bramen\b/,
  /chocolate-bars/,
  /cereal-bars/,
  /energy-bars/,
  /protein-bars/,
  /yogurts/,
  /fermented-milks/,
  /ice-cream-bars/,
  /single-serving/,
];

const SINGLE_SERVE_BEVERAGE_CATEGORY_PATTERNS = [
  /beverages/,
  /sodas/,
  /soft-drinks/,
  /fruit-juices/,
  /waters/,
  /iced-teas/,
  /energy-drinks/,
  /coffee-drinks/,
  /dairy-drinks/,
  /plant-milks/,
];

function normalizeUnitToBase(
  rawUnit: string | null | undefined,
  value: number
): { value: number; unit: BaseMassVolumeUnit } | null {
  if (!rawUnit || !Number.isFinite(value) || value <= 0) {
    return null;
  }
  const unit = rawUnit.trim().toLowerCase();
  if (unit === "g" || unit === "gr" || unit === "gm" || unit === "gms" || unit === "gram" || unit === "grams") {
    return { value, unit: "g" };
  }
  if (unit === "kg" || unit === "kgs" || unit === "kilogram" || unit === "kilograms") {
    return { value: value * 1000, unit: "g" };
  }
  if (unit === "ml" || unit === "milliliter" || unit === "milliliters" || unit === "millilitre" || unit === "millilitres") {
    return { value, unit: "ml" };
  }
  if (unit === "l" || unit === "lt" || unit === "liter" || unit === "liters" || unit === "litre" || unit === "litres") {
    return { value: value * 1000, unit: "ml" };
  }
  if (unit === "cl") {
    return { value: value * 10, unit: "ml" };
  }
  if (unit === "dl") {
    return { value: value * 100, unit: "ml" };
  }
  return null;
}

export function formatBaseQuantity(value: number, unit: BaseMassVolumeUnit): string {
  const rounded = Number(value.toFixed(1));
  const display = Number.isInteger(rounded) ? String(rounded) : rounded.toFixed(1);
  return `${display} ${unit}`;
}

/**
 * Parses `identity.quantity_text` into normalized total weight/volume and
 * verified multipack structure when explicitly stated (e.g., `280 g (4 x 70 g)`).
 * Never guesses packet counts from bulk weight alone.
 */
export function parsePackageQuantity(
  quantityText: string | null | undefined
): PackageQuantitySummary {
  const raw = quantityText?.trim() || null;
  if (!raw) {
    return {
      rawText: null,
      totalQuantityGOrMl: null,
      baseUnit: null,
      isMultipack: false,
      packCount: null,
      unitPackQuantityGOrMl: null,
      multipackInconsistent: false,
      totalDisplayLabel: null,
      unitPackDisplayLabel: null,
      multipackCountLabel: null,
    };
  }

  // Pattern 1: Explicit multipack (e.g. "280 g (4 x 70 g)", "4 x 70 g", "4 packets x 70g")
  const multipackMatch = raw.match(
    /(\d{1,3})\s*(?:packets?|packs?|pouches?|sachets?|units?|pcs?|bars?|cans?|bottles?)?\s*[x×*]\s*(\d+(?:[.,]\d+)?)\s*(kg|g|gr|gm|gms|ml|l|lt|cl|dl)\b/i
  );

  let packCount: number | null = null;
  let unitBase: { value: number; unit: BaseMassVolumeUnit } | null = null;
  if (multipackMatch) {
    const parsedCount = Number(multipackMatch[1]);
    const parsedUnitVal = Number(multipackMatch[2].replace(",", "."));
    const normalized = normalizeUnitToBase(multipackMatch[3], parsedUnitVal);
    if (
      Number.isInteger(parsedCount) &&
      parsedCount >= 2 &&
      parsedCount <= 200 &&
      normalized
    ) {
      packCount = parsedCount;
      unitBase = normalized;
    }
  }

  // Strip parenthetical multipack expression when looking for outer declared total
  const withoutMultipackExpr = multipackMatch
    ? raw.replace(multipackMatch[0], " ").trim()
    : raw;
  const totalMatch = withoutMultipackExpr.match(
    /(\d+(?:[.,]\d+)?)\s*(kg|g|gr|gm|gms|ml|l|lt|cl|dl)\b/i
  );
  const declaredTotalBase = totalMatch
    ? normalizeUnitToBase(totalMatch[2], Number(totalMatch[1].replace(",", ".")))
    : null;

  if (packCount !== null && unitBase !== null) {
    const computedTotal = unitBase.value * packCount;
    let inconsistent = false;
    if (declaredTotalBase !== null) {
      if (declaredTotalBase.unit !== unitBase.unit) {
        inconsistent = true;
      } else {
        const tolerance = Math.max(2, computedTotal * 0.03);
        if (Math.abs(declaredTotalBase.value - computedTotal) > tolerance) {
          inconsistent = true;
        }
      }
    }

    const totalVal =
      !inconsistent && declaredTotalBase
        ? declaredTotalBase.value
        : !inconsistent
          ? computedTotal
          : declaredTotalBase?.value ?? null;
    const totalUnit =
      !inconsistent ? unitBase.unit : declaredTotalBase?.unit ?? unitBase.unit;

    return {
      rawText: raw,
      totalQuantityGOrMl: totalVal,
      baseUnit: totalUnit,
      isMultipack: !inconsistent,
      packCount: inconsistent ? null : packCount,
      unitPackQuantityGOrMl: inconsistent ? null : unitBase.value,
      multipackInconsistent: inconsistent,
      totalDisplayLabel:
        totalVal !== null ? formatBaseQuantity(totalVal, totalUnit) : raw,
      unitPackDisplayLabel: inconsistent
        ? null
        : formatBaseQuantity(unitBase.value, unitBase.unit),
      multipackCountLabel: inconsistent
        ? null
        : `${packCount} packets of ${formatBaseQuantity(unitBase.value, unitBase.unit)}`,
    };
  }

  if (declaredTotalBase) {
    return {
      rawText: raw,
      totalQuantityGOrMl: declaredTotalBase.value,
      baseUnit: declaredTotalBase.unit,
      isMultipack: false,
      packCount: 1,
      unitPackQuantityGOrMl: declaredTotalBase.value,
      multipackInconsistent: false,
      totalDisplayLabel: formatBaseQuantity(
        declaredTotalBase.value,
        declaredTotalBase.unit
      ),
      unitPackDisplayLabel: null,
      multipackCountLabel: null,
    };
  }

  return {
    rawText: raw,
    totalQuantityGOrMl: null,
    baseUnit: null,
    isMultipack: false,
    packCount: null,
    unitPackQuantityGOrMl: null,
    multipackInconsistent: false,
    totalDisplayLabel: raw,
    unitPackDisplayLabel: null,
    multipackCountLabel: null,
  };
}

function parseServingWeightFromText(
  servingText: string | null | undefined
): { value: number; unit: BaseMassVolumeUnit } | null {
  if (!servingText) {
    return null;
  }
  // Prefer parenthetical weight like "6 biscuits (25 g)" or "1 packet (70g)", else inline "25 g"
  const parenMatch = servingText.match(
    /\((\d+(?:[.,]\d+)?)\s*(kg|g|gr|gm|gms|ml|l|lt|cl|dl)\)/i
  );
  if (parenMatch) {
    return normalizeUnitToBase(
      parenMatch[2],
      Number(parenMatch[1].replace(",", "."))
    );
  }
  const inlineMatch = servingText.match(
    /(\d+(?:[.,]\d+)?)\s*(kg|g|gr|gm|gms|ml|l|lt|cl|dl)\b/i
  );
  if (inlineMatch) {
    return normalizeUnitToBase(
      inlineMatch[2],
      Number(inlineMatch[1].replace(",", "."))
    );
  }
  return null;
}

function isPlausibleSingleServePack(
  identity: ProductIdentityResponse,
  quantityGOrMl: number,
  unit: BaseMassVolumeUnit
): boolean {
  const tags = (identity.categories_tags ?? []).join(" ").toLowerCase();
  const descriptor = `${identity.quantity_text ?? ""} ${identity.generic_name ?? ""}`.toLowerCase();

  const hasExplicitSinglePackCue =
    /\b(single\s*pack|single\s*serve|individual\s*pack|1\s*pack(?:et)?|instant\s*noodles?)\b/i.test(
      descriptor
    );

  if (unit === "g") {
    if (quantityGOrMl <= 0 || quantityGOrMl > 125) {
      return false;
    }
    if (hasExplicitSinglePackCue) {
      return true;
    }
    return SINGLE_SERVE_SOLID_CATEGORY_PATTERNS.some((re) => re.test(tags));
  }

  if (quantityGOrMl <= 0 || quantityGOrMl > 500) {
    return false;
  }
  if (hasExplicitSinglePackCue) {
    return true;
  }
  return SINGLE_SERVE_BEVERAGE_CATEGORY_PATTERNS.some((re) => re.test(tags));
}

function resolvePer100Basis(
  nutrition: ProductNutritionResponse,
  scoring: ProductScoringResponse | null
): "100g" | "100ml" | null {
  const scoringBasis = scoring?.basis;
  if (
    (scoringBasis === "100g" || scoringBasis === "100ml") &&
    nutrition.facts.some((f) => f.basis === scoringBasis)
  ) {
    return scoringBasis;
  }
  if (nutrition.facts.some((f) => f.basis === "100g")) {
    return "100g";
  }
  if (nutrition.facts.some((f) => f.basis === "100ml")) {
    return "100ml";
  }
  return null;
}

function formatServingsPerPack(
  totalGOrMl: number | null,
  totalUnit: BaseMassVolumeUnit | null,
  servingWeightGOrMl: number | null,
  servingUnit: BaseMassVolumeUnit | null,
  isEstimatedPortion: boolean
): string | null {
  if (
    totalGOrMl === null ||
    servingWeightGOrMl === null ||
    totalUnit === null ||
    servingUnit === null ||
    totalUnit !== servingUnit ||
    servingWeightGOrMl <= 0
  ) {
    return null;
  }
  const ratio = totalGOrMl / servingWeightGOrMl;
  if (!Number.isFinite(ratio) || ratio < 0.5) {
    return null;
  }
  if (Math.abs(ratio - 1) <= 0.08) {
    return isEstimatedPortion
      ? "Approx. 1 serving per pack"
      : "1 serving per pack";
  }
  const roundedInt = Math.round(ratio);
  if (Math.abs(ratio - roundedInt) <= 0.08) {
    return `Approx. ${roundedInt} servings per pack`;
  }
  return `Approx. ${ratio.toFixed(1)} servings per pack`;
}

/**
 * Resolves the active serving-size model for a product without inventing
 * counts, packet weights, or nutrient values.
 */
export function resolveServingPlan(
  identity: ProductIdentityResponse,
  nutrition: ProductNutritionResponse,
  scoring: ProductScoringResponse | null
): ResolvedServingPlan {
  const packageSummary = parsePackageQuantity(identity.quantity_text);
  const per100Basis = resolvePer100Basis(nutrition, scoring);
  const expectedUnit: BaseMassVolumeUnit | null =
    per100Basis === "100g" ? "g" : per100Basis === "100ml" ? "ml" : null;

  const hasDirectServingFacts = nutrition.facts.some(
    (f) => f.basis === "serving" && f.data_state === "known"
  );

  // 1. Tier 1: Label-declared serving size & weight/volume
  const parsedFromNumeric =
    identity.serving_quantity !== null
      ? normalizeUnitToBase(
          identity.serving_quantity_unit,
          Number(identity.serving_quantity)
        )
      : null;
  const parsedFromText = parseServingWeightFromText(identity.serving_size_text);
  const declaredWeight = parsedFromNumeric ?? parsedFromText;
  const rawServingText = identity.serving_size_text?.trim() || null;

  if (declaredWeight || rawServingText) {
    const unitCompatible =
      declaredWeight !== null &&
      (expectedUnit === null || declaredWeight.unit === expectedUnit);
    const weightMatchesMultipackUnit =
      packageSummary.isMultipack &&
      packageSummary.unitPackQuantityGOrMl !== null &&
      declaredWeight !== null &&
      packageSummary.baseUnit === declaredWeight.unit &&
      Math.abs(packageSummary.unitPackQuantityGOrMl - declaredWeight.value) <= 1;

    const formattedWeight = declaredWeight
      ? formatBaseQuantity(declaredWeight.value, declaredWeight.unit)
      : null;

    let servingLabel = rawServingText ?? formattedWeight;
    if (
      weightMatchesMultipackUnit &&
      servingLabel &&
      !/pack|packet|sachet|pouch|unit|bar|can|bottle/i.test(servingLabel)
    ) {
      servingLabel = `1 packet (${servingLabel})`;
    } else if (
      packageSummary.packCount === 1 &&
      packageSummary.totalQuantityGOrMl !== null &&
      declaredWeight !== null &&
      Math.abs(packageSummary.totalQuantityGOrMl - declaredWeight.value) <= 1 &&
      servingLabel &&
      !/pack|packet|sachet|pouch|unit|bar|can|bottle/i.test(servingLabel) &&
      isPlausibleSingleServePack(identity, declaredWeight.value, declaredWeight.unit)
    ) {
      servingLabel = `1 packet (${servingLabel})`;
    }

    const canScaleFromPer100 = Boolean(per100Basis && unitCompatible && declaredWeight);
    const incompatibleReason =
      declaredWeight && expectedUnit && declaredWeight.unit !== expectedUnit
        ? `Label serving (${declaredWeight.unit}) cannot be converted cleanly to ${per100Basis}.`
        : !declaredWeight && !hasDirectServingFacts
          ? "Serving text has no numeric gram/ml weight for scaling."
          : null;

    return {
      source: "declared",
      sourceLabel: hasDirectServingFacts
        ? "Label declared (per serving)"
        : canScaleFromPer100
          ? "Label declared (calculated from per 100)"
          : "Label declared",
      per100Basis,
      hasDirectServingFacts,
      servingLabel,
      servingWeightGOrMl: declaredWeight?.value ?? null,
      servingUnit: declaredWeight?.unit ?? null,
      servingsPerPackText: formatServingsPerPack(
        packageSummary.totalQuantityGOrMl,
        packageSummary.baseUnit,
        declaredWeight?.value ?? null,
        declaredWeight?.unit ?? null,
        false
      ),
      unavailableReason: incompatibleReason,
      canCalculatePerServing: hasDirectServingFacts || canScaleFromPer100,
      packageSummary,
    };
  }

  // 2. Tier 2: OWL-estimated practical portion (strictly grounded in pack structure)
  if (
    packageSummary.isMultipack &&
    packageSummary.packCount !== null &&
    packageSummary.unitPackQuantityGOrMl !== null &&
    packageSummary.baseUnit !== null &&
    per100Basis !== null &&
    packageSummary.baseUnit === expectedUnit
  ) {
    const unitWeightLabel = formatBaseQuantity(
      packageSummary.unitPackQuantityGOrMl,
      packageSummary.baseUnit
    );
    return {
      source: "owl_estimated",
      sourceLabel: "OWL estimate (1 individual unit)",
      per100Basis,
      hasDirectServingFacts,
      servingLabel: `1 packet (${unitWeightLabel})`,
      servingWeightGOrMl: packageSummary.unitPackQuantityGOrMl,
      servingUnit: packageSummary.baseUnit,
      servingsPerPackText: `Approx. ${packageSummary.packCount} servings (${packageSummary.packCount} packets)`,
      unavailableReason: null,
      canCalculatePerServing: true,
      packageSummary,
    };
  }

  if (
    !packageSummary.isMultipack &&
    packageSummary.totalQuantityGOrMl !== null &&
    packageSummary.baseUnit !== null &&
    per100Basis !== null &&
    packageSummary.baseUnit === expectedUnit &&
    isPlausibleSingleServePack(
      identity,
      packageSummary.totalQuantityGOrMl,
      packageSummary.baseUnit
    )
  ) {
    const packLabel = formatBaseQuantity(
      packageSummary.totalQuantityGOrMl,
      packageSummary.baseUnit
    );
    const unitNoun = packageSummary.baseUnit === "ml" ? "1 pack/bottle" : "1 packet";
    return {
      source: "owl_estimated",
      sourceLabel: "OWL estimate (whole single pack)",
      per100Basis,
      hasDirectServingFacts,
      servingLabel: `${unitNoun} (${packLabel})`,
      servingWeightGOrMl: packageSummary.totalQuantityGOrMl,
      servingUnit: packageSummary.baseUnit,
      servingsPerPackText: "Approx. 1 serving per pack",
      unavailableReason: null,
      canCalculatePerServing: true,
      packageSummary,
    };
  }

  // 3. Tier 3: Serving information unavailable (retain honest per-100g/ml display)
  return {
    source: "unavailable",
    sourceLabel: "Serving info unavailable",
    per100Basis,
    hasDirectServingFacts,
    servingLabel: null,
    servingWeightGOrMl: null,
    servingUnit: null,
    servingsPerPackText: null,
    unavailableReason: hasDirectServingFacts
      ? null
      : "Serving size was not declared on the label; showing verified per-100 nutrition.",
    canCalculatePerServing: hasDirectServingFacts,
    packageSummary,
  };
}

function formatScaledNumber(rawScaled: number): string {
  if (!Number.isFinite(rawScaled) || rawScaled < 0) {
    return "0";
  }
  if (rawScaled === 0) {
    return "0";
  }
  const abs = Math.abs(rawScaled);
  if (abs >= 100) {
    return String(Math.round(rawScaled));
  }
  if (abs >= 10) {
    return String(Number(rawScaled.toFixed(1)));
  }
  if (abs >= 0.05) {
    return String(Number(rawScaled.toFixed(2)));
  }
  return String(Number(rawScaled.toFixed(3)));
}

/**
 * Formats a single nutrient row for a serving/portion basis. Prefers direct
 * OFF `basis === "serving"` facts when available; otherwise mathematically
 * scales verified `100g`/`100ml` facts without inventing missing nutrients.
 */
export function resolveServingNutrientValue(
  per100Row: FormattedNutritionRow | undefined,
  servingWeightGOrMl: number | null,
  directServingRow?: FormattedNutritionRow | undefined
): ScaledServingValue {
  if (directServingRow) {
    if (directServingRow.isAvailable && directServingRow.value !== null) {
      const clean =
        formatDisplayDecimal(directServingRow.value) ?? directServingRow.value;
      return {
        valueText: `${clean}${directServingRow.unit ? `\u00A0${directServingRow.unit}` : ""}`,
        unitText: directServingRow.unit,
        tone: directServingRow.isZero ? "zero" : "normal",
        originLabel: directServingRow.isZero
          ? "Declared 0"
          : directServingRow.originLabel,
        isCalculatedFromPer100: false,
      };
    }
    if (directServingRow.isConflicting) {
      return {
        valueText: "Conflicting",
        unitText: directServingRow.unit,
        tone: "warning",
        originLabel: "Needs review",
        isCalculatedFromPer100: false,
      };
    }
    if (directServingRow.isInvalid) {
      return {
        valueText: "Rejected",
        unitText: directServingRow.unit,
        tone: "danger",
        originLabel: "Invalid value",
        isCalculatedFromPer100: false,
      };
    }
  }

  if (!per100Row) {
    return {
      valueText: "Information unavailable",
      unitText: null,
      tone: "muted",
      originLabel: null,
      isCalculatedFromPer100: false,
    };
  }

  if (per100Row.isConflicting) {
    return {
      valueText: "Conflicting",
      unitText: per100Row.unit,
      tone: "warning",
      originLabel: "Needs review",
      isCalculatedFromPer100: false,
    };
  }

  if (per100Row.isInvalid) {
    return {
      valueText: "Rejected",
      unitText: per100Row.unit,
      tone: "danger",
      originLabel: "Invalid value",
      isCalculatedFromPer100: false,
    };
  }

  if (
    !per100Row.isAvailable ||
    per100Row.value === null ||
    servingWeightGOrMl === null ||
    servingWeightGOrMl <= 0
  ) {
    return {
      valueText: "Information unavailable",
      unitText: null,
      tone: "muted",
      originLabel: null,
      isCalculatedFromPer100: false,
    };
  }

  if (per100Row.isZero) {
    return {
      valueText: `0${per100Row.unit ? `\u00A0${per100Row.unit}` : ""}`,
      unitText: per100Row.unit,
      tone: "zero",
      originLabel: "Declared 0",
      isCalculatedFromPer100: true,
    };
  }

  const numericPer100 = Number(per100Row.value);
  if (!Number.isFinite(numericPer100)) {
    return {
      valueText: "Information unavailable",
      unitText: null,
      tone: "muted",
      originLabel: null,
      isCalculatedFromPer100: false,
    };
  }

  const scaled = (numericPer100 * servingWeightGOrMl) / 100;
  const formatted = formatScaledNumber(scaled);
  return {
    valueText: `${formatted}${per100Row.unit ? `\u00A0${per100Row.unit}` : ""}`,
    unitText: per100Row.unit,
    tone: "normal",
    originLabel: "Scaled from 100g/ml",
    isCalculatedFromPer100: true,
  };
}
