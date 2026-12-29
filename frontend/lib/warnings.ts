/**
 * Evidence-based consumer nutrition, allergen, and ingredient warnings.
 * Shared semantics across Web & Android:
 *  - Never claims a nutrient is "High" when data is missing, conflicting, or invalid.
 *  - Never presents inferred allergens as confirmed label declarations.
 *  - Preserves transparent provenance distinguishing declared, source-reported, and inferred signals.
 */

import {
  formatAllergensSummary,
  formatDisplayDecimal,
  formatIngredients,
  formatNutrientLabel,
} from "./formatters";
import type {
  IngredientNodeResponse,
  NutritionBasis,
  NutritionValueResponse,
  ProductResponse,
} from "./types";

export type ConsumerWarningCategory =
  | "allergen"
  | "nutrient"
  | "ingredient"
  | "data_quality";

export type ConsumerWarningSeverity = "high" | "medium" | "info";

export type ConsumerWarningEvidenceType =
  | "confirmed"
  | "source_reported"
  | "inferred"
  | "incomplete_data";

export interface ConsumerWarning {
  id: string;
  category: ConsumerWarningCategory;
  severity: ConsumerWarningSeverity;
  title: string;
  detail: string;
  evidenceType: ConsumerWarningEvidenceType;
  evidenceLabel: string;
}

export interface PositiveHighlight {
  id: string;
  title: string;
  detail: string;
}

const BASIS_PRIORITY: readonly NutritionBasis[] = ["100g", "100ml"];

const NNS_PATTERN =
  /\b(?:e\s*95[01245]|e\s*96[012]|acesulfame|aspartame|cyclamate|saccharin|sucralose|stevia|steviol|neotame|advantame)\b/i;

const CAFFEINE_INGREDIENT_PATTERN =
  /\b(?:caffeine|guarana|yerba\s+mate|taurine|coffee\s+extract|green\s+tea\s+extract)\b/i;

const PALM_OIL_PATTERN = /\b(?:palm\s+oil|palmolein|palm\s+fat)\b/i;

function evidenceTypeFromNutrition(
  fact: NutritionValueResponse
): { type: ConsumerWarningEvidenceType; label: string } {
  if (fact.value_origin === "declared" || fact.value_origin === "derived") {
    return { type: "confirmed", label: "From nutrition label" };
  }
  return { type: "source_reported", label: "Community-reported" };
}

function selectActiveNutritionBasis(product: ProductResponse): NutritionBasis | null {
  const scoringBasis = product.scoring?.basis;
  if (
    (scoringBasis === "100g" || scoringBasis === "100ml") &&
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

function flattenNodes(nodes: readonly IngredientNodeResponse[] | null): IngredientNodeResponse[] {
  if (!nodes) return [];
  const out: IngredientNodeResponse[] = [];
  for (const node of nodes) {
    out.push(node);
    if (node.sub_ingredients.length > 0) {
      out.push(...flattenNodes(node.sub_ingredients));
    }
  }
  return out;
}

function numericKnownValue(fact: NutritionValueResponse | undefined): number | null {
  if (!fact || fact.data_state !== "known" || fact.value === null) {
    return null;
  }
  const n = Number(fact.value);
  return Number.isFinite(n) && n >= 0 ? n : null;
}

export function buildConsumerWarnings(product: ProductResponse): ConsumerWarning[] {
  const warnings: ConsumerWarning[] = [];

  // 1. Allergens & traces (highest priority for safety)
  const allergens = formatAllergensSummary(product.allergens);
  if (allergens.conflicts.length > 0) {
    const names = allergens.conflicts.map((c) => c.allergenName).join(", ");
    warnings.push({
      id: "allergen-conflict",
      category: "allergen",
      severity: "high",
      title: `Conflicting allergen info: ${names}`,
      detail:
        "Different fields on Open Food Facts disagree about this allergen. Check the physical package label before eating.",
      evidenceType: "incomplete_data",
      evidenceLabel: "Conflicting source signals",
    });
  }

  const confirmedContains = allergens.contains.filter((i) => i.source === "declared");
  const reportedContains = allergens.contains.filter((i) => i.source === "off_tag");
  const inferredContains = allergens.contains.filter((i) => i.source === "inferred");

  if (confirmedContains.length > 0) {
    warnings.push({
      id: "allergen-contains-declared",
      category: "allergen",
      severity: "high",
      title: `Contains ${confirmedContains.map((a) => a.allergenName).join(", ")}`,
      detail: "Manufacturer-declared allergens on the label.",
      evidenceType: "confirmed",
      evidenceLabel: "Declared on label",
    });
  }
  if (reportedContains.length > 0) {
    warnings.push({
      id: "allergen-contains-reported",
      category: "allergen",
      severity: "high",
      title: `Contains ${reportedContains.map((a) => a.allergenName).join(", ")}`,
      detail: "Listed in Open Food Facts allergen tags.",
      evidenceType: "source_reported",
      evidenceLabel: "Community-reported",
    });
  }
  if (inferredContains.length > 0) {
    warnings.push({
      id: "allergen-contains-inferred",
      category: "allergen",
      severity: "medium",
      title: `Possible allergen in ingredients: ${inferredContains.map((a) => a.allergenName).join(", ")}`,
      detail:
        "Matched from ingredient wording rather than a verified allergen declaration.",
      evidenceType: "inferred",
      evidenceLabel: "Inferred from ingredients",
    });
  }

  const declaredTraces = allergens.mayContain.filter((i) => i.source !== "inferred");
  const inferredTraces = allergens.mayContain.filter((i) => i.source === "inferred");

  if (declaredTraces.length > 0) {
    const anyConfirmed = declaredTraces.some((i) => i.source === "declared");
    warnings.push({
      id: "allergen-traces-reported",
      category: "allergen",
      severity: "medium",
      title: `May contain traces of ${declaredTraces.map((a) => a.allergenName).join(", ")}`,
      detail: "Cross-contact or trace warning listed in the product record.",
      evidenceType: anyConfirmed ? "confirmed" : "source_reported",
      evidenceLabel: anyConfirmed ? "Declared on label" : "Community-reported",
    });
  }
  if (inferredTraces.length > 0) {
    warnings.push({
      id: "allergen-traces-inferred",
      category: "allergen",
      severity: "medium",
      title: `Possible traces noted: ${inferredTraces.map((a) => a.allergenName).join(", ")}`,
      detail: "Detected from precautionary wording inside the ingredient statement.",
      evidenceType: "inferred",
      evidenceLabel: "Inferred from ingredients",
    });
  }

  // 2. Evidence-based nutrient warnings (strictly known & valid on 100g / 100ml only)
  const basis = selectActiveNutritionBasis(product);
  if (basis !== null) {
    const isLiquid = basis === "100ml";
    const basisText = isLiquid ? "100 ml" : "100 g";
    const map = new Map<string, NutritionValueResponse>();
    for (const fact of product.nutrition.facts) {
      if (fact.basis === basis) {
        map.set(fact.nutrient_key, fact);
      }
    }

    // Sodium (or derived from known salt only when sodium itself isn't conflicting/invalid)
    const sodiumFact = map.get("sodium");
    const saltFact = map.get("salt");
    const sodiumG = numericKnownValue(sodiumFact);
    const saltG = numericKnownValue(saltFact);
    const sodiumLimit = isLiquid ? 0.3 : 0.6; // 300mg / 600mg sodium per 100ml / 100g
    const saltLimit = isLiquid ? 0.75 : 1.5;

    if (sodiumFact && sodiumG !== null && sodiumG >= sodiumLimit) {
      const ev = evidenceTypeFromNutrition(sodiumFact);
      const mg = Math.round(sodiumG * 1000);
      warnings.push({
        id: "nutrient-high-sodium",
        category: "nutrient",
        severity: "medium",
        title: "High sodium",
        detail: `${mg} mg sodium per ${basisText}.`,
        evidenceType: ev.type,
        evidenceLabel: ev.label,
      });
    } else if (
      (!sodiumFact || sodiumFact.data_state === "unknown" || sodiumFact.data_state === "not_declared") &&
      saltFact &&
      saltG !== null &&
      saltG >= saltLimit
    ) {
      const ev = evidenceTypeFromNutrition(saltFact);
      const cleanSalt = formatDisplayDecimal(saltFact.value) ?? saltFact.value;
      warnings.push({
        id: "nutrient-high-salt",
        category: "nutrient",
        severity: "medium",
        title: "High sodium / salt",
        detail: `${cleanSalt} g salt per ${basisText}.`,
        evidenceType: ev.type,
        evidenceLabel: ev.label,
      });
    }

    // Added sugar (or total sugars if added_sugars unavailable)
    const addedSugarFact = map.get("added_sugars");
    const totalSugarFact = map.get("sugars");
    const addedSugarG = numericKnownValue(addedSugarFact);
    const totalSugarG = numericKnownValue(totalSugarFact);
    const addedLimit = isLiquid ? 6.25 : 12.5;
    const totalLimit = isLiquid ? 11.25 : 22.5;

    if (addedSugarFact && addedSugarG !== null && addedSugarG >= addedLimit) {
      const ev = evidenceTypeFromNutrition(addedSugarFact);
      const clean = formatDisplayDecimal(addedSugarFact.value) ?? addedSugarFact.value;
      warnings.push({
        id: "nutrient-high-added-sugar",
        category: "nutrient",
        severity: "medium",
        title: "High added sugar",
        detail: `${clean} g added sugar per ${basisText}.`,
        evidenceType: ev.type,
        evidenceLabel: ev.label,
      });
    } else if (
      (!addedSugarFact || addedSugarFact.data_state !== "conflicting" && addedSugarFact.data_state !== "invalid") &&
      addedSugarG === null &&
      totalSugarFact &&
      totalSugarG !== null &&
      totalSugarG >= totalLimit
    ) {
      const ev = evidenceTypeFromNutrition(totalSugarFact);
      const clean = formatDisplayDecimal(totalSugarFact.value) ?? totalSugarFact.value;
      warnings.push({
        id: "nutrient-high-total-sugars",
        category: "nutrient",
        severity: "medium",
        title: "High total sugars",
        detail: `${clean} g total sugars per ${basisText} (added sugar not listed separately).`,
        evidenceType: ev.type,
        evidenceLabel: ev.label,
      });
    }

    // Saturated fat
    const satFatFact = map.get("saturated_fat");
    const satFatG = numericKnownValue(satFatFact);
    const satFatLimit = isLiquid ? 2.5 : 5.0;
    if (satFatFact && satFatG !== null && satFatG >= satFatLimit) {
      const ev = evidenceTypeFromNutrition(satFatFact);
      const clean = formatDisplayDecimal(satFatFact.value) ?? satFatFact.value;
      warnings.push({
        id: "nutrient-high-saturated-fat",
        category: "nutrient",
        severity: "medium",
        title: "High saturated fat",
        detail: `${clean} g saturated fat per ${basisText}.`,
        evidenceType: ev.type,
        evidenceLabel: ev.label,
      });
    }

    // Total fat
    const fatFact = map.get("fat");
    const fatG = numericKnownValue(fatFact);
    const fatLimit = isLiquid ? 8.75 : 17.5;
    if (fatFact && fatG !== null && fatG >= fatLimit) {
      const ev = evidenceTypeFromNutrition(fatFact);
      const clean = formatDisplayDecimal(fatFact.value) ?? fatFact.value;
      warnings.push({
        id: "nutrient-high-fat",
        category: "nutrient",
        severity: "info",
        title: "High total fat",
        detail: `${clean} g total fat per ${basisText}.`,
        evidenceType: ev.type,
        evidenceLabel: ev.label,
      });
    }

    // Quantified caffeine
    const caffeineFact = map.get("caffeine");
    const caffeineG = numericKnownValue(caffeineFact);
    const caffeineLimitG = isLiquid ? 0.015 : 0.03; // 15 mg/100ml or 30 mg/100g
    if (caffeineFact && caffeineG !== null && caffeineG >= caffeineLimitG) {
      const ev = evidenceTypeFromNutrition(caffeineFact);
      const mg = Math.round(caffeineG * 1000);
      warnings.push({
        id: "nutrient-high-caffeine",
        category: "nutrient",
        severity: "medium",
        title: "High caffeine",
        detail: `${mg} mg caffeine per ${basisText}.`,
        evidenceType: ev.type,
        evidenceLabel: ev.label,
      });
    }
  }

  // 3. Evidence-based ingredient cues
  const allNodes = product.ingredients.flatMap((stmt) =>
    flattenNodes(stmt.parsed_items)
  );
  const combinedRawIngredients = product.ingredients
    .map((s) => s.raw_text ?? "")
    .join(" ");
  const nodeSearchText = allNodes
    .map((n) => `${n.id ?? ""} ${n.text ?? ""}`)
    .join(" ");
  const searchCorpus = `${combinedRawIngredients} ${nodeSearchText}`;

  const hasNnsScoringSignal =
    product.scoring?.withholding_reason === "non_nutritive_sweeteners_not_scored" ||
    (product.scoring?.warnings?.includes("nns_penalty_applied") ?? false);

  if (hasNnsScoringSignal || NNS_PATTERN.test(searchCorpus)) {
    warnings.push({
      id: "ingredient-artificial-sweeteners",
      category: "ingredient",
      severity: "info",
      title: "Artificial or non-nutritive sweeteners",
      detail:
        "Contains non-nutritive sweeteners (such as E950–E969, sucralose, aspartame, or steviol glycosides).",
      evidenceType: hasNnsScoringSignal ? "source_reported" : "inferred",
      evidenceLabel: hasNnsScoringSignal
        ? "Community-reported"
        : "Detected in ingredients",
    });
  }

  if (
    !warnings.some((w) => w.id === "nutrient-high-caffeine") &&
    CAFFEINE_INGREDIENT_PATTERN.test(searchCorpus)
  ) {
    warnings.push({
      id: "ingredient-caffeine-mentioned",
      category: "ingredient",
      severity: "info",
      title: "Contains caffeine source",
      detail:
        "Ingredients reference caffeine, coffee extract, guarana, or taurine (amount not declared numerically).",
      evidenceType: "inferred",
      evidenceLabel: "Detected in ingredients",
    });
  }

  if (
    allNodes.some((n) => n.from_palm_oil === "yes") ||
    PALM_OIL_PATTERN.test(combinedRawIngredients)
  ) {
    const taxConfirmed = allNodes.some((n) => n.from_palm_oil === "yes");
    warnings.push({
      id: "ingredient-palm-oil",
      category: "ingredient",
      severity: "info",
      title: "Contains palm oil",
      detail: "Palm oil or palm-derived fat is listed in the ingredients.",
      evidenceType: taxConfirmed ? "source_reported" : "inferred",
      evidenceLabel: taxConfirmed
        ? "Community-reported"
        : "Detected in ingredients",
    });
  }

  // 4. Data reliability & incomplete/conflicting label warnings
  const conflictingOrInvalid = product.nutrition.facts.filter(
    (f) => f.data_state === "conflicting" || f.data_state === "invalid"
  );
  if (conflictingOrInvalid.length > 0) {
    const uniqueLabels = Array.from(
      new Set(conflictingOrInvalid.map((f) => formatNutrientLabel(f.nutrient_key)))
    );
    warnings.push({
      id: "dq-conflicting-nutrition",
      category: "data_quality",
      severity: "medium",
      title: "Some nutrition values conflict or look unreliable",
      detail: `${uniqueLabels.join(", ")} readings disagreed or failed checks, so questionable numbers were hidden. Check the physical label.`,
      evidenceType: "incomplete_data",
      evidenceLabel: "Source info needs review",
    });
  }

  const hasUpstreamEnergyError = product.data_quality.errors.some((e) =>
    e.toLowerCase().includes("energy")
  );
  const hasModifierExcluded = product.data_quality.warnings.some((w) =>
    w.startsWith("v36_modifier_excluded:")
  );
  if (
    product.data_quality.errors.length > 0 ||
    hasModifierExcluded
  ) {
    warnings.push({
      id: "dq-source-quality-errors",
      category: "data_quality",
      severity: "medium",
      title: hasUpstreamEnergyError
        ? "Reported energy or nutrition figures need review"
        : "Source nutrition listing flagged for quality review",
      detail:
        "Open Food Facts flagged an internal nutrition discrepancy or approximate modifier (~ / < / >) on this product. Verify values against the physical label.",
      evidenceType: "incomplete_data",
      evidenceLabel: "Source info needs review",
    });
  }

  if (
    allergens.hasUnknownFallback ||
    (allergens.contains.length === 0 &&
      allergens.mayContain.length === 0 &&
      !allergens.isSafeToTreatAsFreeFrom)
  ) {
    warnings.push({
      id: "dq-incomplete-allergens",
      category: "data_quality",
      severity: "info",
      title: "Allergen information may be incomplete",
      detail:
        "No verified allergen-free confirmation is available. Always read the physical packaging if you have food allergies.",
      evidenceType: "incomplete_data",
      evidenceLabel: "Incomplete source data",
    });
  }

  const formattedStatements = formatIngredients(product.ingredients);
  if (
    formattedStatements.some(
      (s) => s.hasContaminatedNodes || s.hasPercentContradiction
    )
  ) {
    warnings.push({
      id: "dq-noisy-ingredients",
      category: "data_quality",
      severity: "info",
      title: "Exact ingredient percentages aren't available",
      detail:
        "Estimated percentages are hidden because the source list couldn't be matched cleanly; the full ingredient list from the package is still shown.",
      evidenceType: "incomplete_data",
      evidenceLabel: "Source info needs review",
    });
  }

  return warnings;
}

/**
 * Extracts strictly evidence-based positive nutrition highlights from known,
 * valid 100 g / 100 ml facts. Never invents benefits from missing/conflicting fields.
 */
export function buildPositiveHighlights(product: ProductResponse): PositiveHighlight[] {
  const highlights: PositiveHighlight[] = [];
  const basis = selectActiveNutritionBasis(product);

  if (product.scoring?.sugar_basis === "water_zero_declared") {
    highlights.push({
      id: "positive-plain-water",
      title: "Zero calories & no added sugar",
      detail: "Clean everyday hydration with no added sugars.",
    });
  }

  if (basis === null) {
    return highlights;
  }

  const isLiquid = basis === "100ml";
  const basisText = isLiquid ? "100 ml" : "100 g";
  const map = new Map<string, NutritionValueResponse>();
  for (const fact of product.nutrition.facts) {
    if (fact.basis === basis) {
      map.set(fact.nutrient_key, fact);
    }
  }

  const proteinFact = map.get("proteins");
  const proteinG = numericKnownValue(proteinFact);
  if (proteinFact && proteinG !== null && proteinG >= (isLiquid ? 4.0 : 8.0)) {
    const clean = formatDisplayDecimal(proteinFact.value) ?? proteinFact.value;
    highlights.push({
      id: "positive-protein",
      title: "Good source of protein",
      detail: `${clean} g protein per ${basisText}.`,
    });
  }

  const fiberFact = map.get("fiber");
  const fiberG = numericKnownValue(fiberFact);
  if (fiberFact && fiberG !== null && fiberG >= (isLiquid ? 1.5 : 3.0)) {
    const clean = formatDisplayDecimal(fiberFact.value) ?? fiberFact.value;
    highlights.push({
      id: "positive-fiber",
      title: "Good source of fiber",
      detail: `${clean} g fiber per ${basisText}.`,
    });
  }

  if (product.scoring?.sugar_basis !== "water_zero_declared") {
    const addedSugarFact = map.get("added_sugars");
    const totalSugarFact = map.get("sugars");
    const addedG = numericKnownValue(addedSugarFact);
    const totalG = numericKnownValue(totalSugarFact);

    if (addedSugarFact && addedG !== null && addedG <= (isLiquid ? 1.25 : 2.5)) {
      const clean = formatDisplayDecimal(addedSugarFact.value) ?? addedSugarFact.value;
      highlights.push({
        id: "positive-low-added-sugar",
        title: addedG === 0 ? "No added sugar declared" : "Low in added sugar",
        detail: `${clean} g added sugar per ${basisText}.`,
      });
    } else if (
      (!addedSugarFact || (addedSugarFact.data_state !== "conflicting" && addedSugarFact.data_state !== "invalid")) &&
      addedG === null &&
      totalSugarFact &&
      totalG !== null &&
      totalG <= (isLiquid ? 2.5 : 5.0)
    ) {
      const clean = formatDisplayDecimal(totalSugarFact.value) ?? totalSugarFact.value;
      highlights.push({
        id: "positive-low-total-sugar",
        title: totalG === 0 ? "Zero sugars declared" : "Low in sugar",
        detail: `${clean} g total sugars per ${basisText}.`,
      });
    }
  }

  const satFatFact = map.get("saturated_fat");
  const satFatG = numericKnownValue(satFatFact);
  if (satFatFact && satFatG !== null && satFatG <= (isLiquid ? 0.75 : 1.5)) {
    const clean = formatDisplayDecimal(satFatFact.value) ?? satFatFact.value;
    highlights.push({
      id: "positive-low-sat-fat",
      title: "Low in saturated fat",
      detail: `${clean} g saturated fat per ${basisText}.`,
    });
  }

  const sodiumFact = map.get("sodium");
  const saltFact = map.get("salt");
  const sodiumG = numericKnownValue(sodiumFact);
  const saltG = numericKnownValue(saltFact);
  if (sodiumFact && sodiumG !== null && sodiumG <= (isLiquid ? 0.06 : 0.12)) {
    const mg = Math.round(sodiumG * 1000);
    highlights.push({
      id: "positive-low-sodium",
      title: "Low in sodium",
      detail: `${mg} mg sodium per ${basisText}.`,
    });
  } else if (
    (!sodiumFact || sodiumFact.data_state === "unknown" || sodiumFact.data_state === "not_declared") &&
    saltFact &&
    saltG !== null &&
    saltG <= (isLiquid ? 0.15 : 0.3)
  ) {
    const clean = formatDisplayDecimal(saltFact.value) ?? saltFact.value;
    highlights.push({
      id: "positive-low-salt",
      title: "Low in salt",
      detail: `${clean} g salt per ${basisText}.`,
    });
  }

  return highlights.slice(0, 4);
}
