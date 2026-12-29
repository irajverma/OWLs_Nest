import test from "node:test";
import assert from "node:assert/strict";

import { formatNutritionRow } from "../lib/formatters";
import {
  parsePackageQuantity,
  resolveServingNutrientValue,
  resolveServingPlan,
} from "../lib/serving";
import type {
  NutritionValueResponse,
  ProductIdentityResponse,
  ProductNutritionResponse,
} from "../lib/types";

function makeFact(
  nutrient_key: string,
  value: string | null,
  unit: string | null = "g",
  basis: "100g" | "100ml" | "serving" = "100g",
  data_state: NutritionValueResponse["data_state"] = value === null ? "unknown" : "known"
): NutritionValueResponse {
  return {
    nutrient_key,
    basis,
    value,
    reported_value: null,
    unit,
    data_state,
    value_origin: data_state === "known" ? "declared" : "none",
    source_name: "open_food_facts",
    raw_value_text: value,
    raw_unit: unit,
    issue: null,
  };
}

function makeIdentity(
  overrides: Partial<ProductIdentityResponse> = {}
): ProductIdentityResponse {
  return {
    name: "Sample Product",
    brand: "Brand",
    generic_name: null,
    quantity_text: null,
    serving_size_text: null,
    serving_quantity: null,
    serving_quantity_unit: null,
    image_url: null,
    image_thumb_url: null,
    primary_lang: "en",
    countries_tags: ["en:india"],
    languages_tags: ["en:english"],
    categories_tags: [],
    ...overrides,
  };
}

test("parsePackageQuantity parses single pack and explicit multipack formats without inventing counts", () => {
  const single = parsePackageQuantity("70 g");
  assert.equal(single.isMultipack, false);
  assert.equal(single.totalQuantityGOrMl, 70);
  assert.equal(single.baseUnit, "g");
  assert.equal(single.totalDisplayLabel, "70 g");

  const multipack = parsePackageQuantity("280 g (4 x 70 g)");
  assert.equal(multipack.isMultipack, true);
  assert.equal(multipack.packCount, 4);
  assert.equal(multipack.unitPackQuantityGOrMl, 70);
  assert.equal(multipack.totalQuantityGOrMl, 280);
  assert.equal(multipack.totalDisplayLabel, "280 g");
  assert.equal(multipack.unitPackDisplayLabel, "70 g");
  assert.equal(multipack.multipackCountLabel, "4 packets of 70 g");

  const conflictingMultipack = parsePackageQuantity("200 g (4 x 70 g)");
  assert.equal(conflictingMultipack.isMultipack, false);
  assert.equal(conflictingMultipack.multipackInconsistent, true);
});

test("Maggi single pack estimates 1 packet practical portion only when single-serve pack evidence holds", () => {
  const identity = makeIdentity({
    name: "Maggi Masala Noodles",
    quantity_text: "70 g",
    categories_tags: ["en:instant-noodles"],
  });
  const nutrition: ProductNutritionResponse = {
    facts: [
      makeFact("energy_kcal", "427", "kcal"),
      makeFact("proteins", "8.0", "g"),
      makeFact("carbohydrates", "63.5", "g"),
      makeFact("fat", "15.7", "g"),
      makeFact("sugars", "1.5", "g"),
      makeFact("sodium", "0.86", "g"),
    ],
    missing_fields: [],
  };

  const plan = resolveServingPlan(identity, nutrition, null);
  assert.equal(plan.source, "owl_estimated");
  assert.equal(plan.servingWeightGOrMl, 70);
  assert.equal(plan.servingLabel, "1 packet (70 g)");
  assert.equal(plan.servingsPerPackText, "Approx. 1 serving per pack");

  const energy = resolveServingNutrientValue(
    formatNutritionRow(nutrition.facts[0]),
    plan.servingWeightGOrMl
  );
  assert.equal(energy.valueText, "299\u00A0kcal");
  assert.equal(energy.isCalculatedFromPer100, true);

  const protein = resolveServingNutrientValue(
    formatNutritionRow(nutrition.facts[1]),
    plan.servingWeightGOrMl
  );
  assert.equal(protein.valueText, "5.6\u00A0g");
});

test("Maggi multipack of 4 distinguishes 280 g total from 70 g individual packet and calculates 1 packet", () => {
  const identity = makeIdentity({
    name: "Maggi 4-Pack Masala Noodles",
    quantity_text: "280 g (4 x 70 g)",
    categories_tags: ["en:instant-noodles"],
  });
  const nutrition: ProductNutritionResponse = {
    facts: [
      makeFact("energy_kcal", "400", "kcal"),
      makeFact("proteins", "8.0", "g"),
      makeFact("sodium", "0.90", "g"),
    ],
    missing_fields: ["100g:added_sugars"],
  };

  const plan = resolveServingPlan(identity, nutrition, null);
  assert.equal(plan.packageSummary.isMultipack, true);
  assert.equal(plan.packageSummary.packCount, 4);
  assert.equal(plan.packageSummary.totalDisplayLabel, "280 g");
  assert.equal(plan.packageSummary.unitPackDisplayLabel, "70 g");
  assert.equal(plan.source, "owl_estimated");
  assert.equal(plan.servingWeightGOrMl, 70);
  assert.equal(plan.servingLabel, "1 packet (70 g)");
  assert.equal(plan.servingsPerPackText, "Approx. 4 servings (4 packets)");

  const energy = resolveServingNutrientValue(
    formatNutritionRow(nutrition.facts[0]),
    plan.servingWeightGOrMl
  );
  assert.equal(energy.valueText, "280\u00A0kcal");

  // Missing added_sugars must NEVER be calculated into 0
  const missingAddedSugar = resolveServingNutrientValue(
    undefined,
    plan.servingWeightGOrMl
  );
  assert.equal(missingAddedSugar.valueText, "Information unavailable");
  assert.equal(missingAddedSugar.tone, "muted");
});

test("Little Hearts uses declared 6 biscuits (25 g) serving when present, and refuses to invent when missing", () => {
  const declaredIdentity = makeIdentity({
    name: "Britannia Little Hearts",
    quantity_text: "75 g",
    serving_size_text: "6 biscuits (25 g)",
    serving_quantity: "25.000",
    serving_quantity_unit: "g",
    categories_tags: ["en:biscuits"],
  });
  const nutrition: ProductNutritionResponse = {
    facts: [
      makeFact("energy_kcal", "488", "kcal"),
      makeFact("sugars", "30", "g"),
      makeFact("fat", "20", "g"),
    ],
    missing_fields: [],
  };

  const declaredPlan = resolveServingPlan(declaredIdentity, nutrition, null);
  assert.equal(declaredPlan.source, "declared");
  assert.equal(declaredPlan.servingLabel, "6 biscuits (25 g)");
  assert.equal(declaredPlan.servingWeightGOrMl, 25);
  assert.equal(declaredPlan.servingsPerPackText, "Approx. 3 servings per pack");

  const energy = resolveServingNutrientValue(
    formatNutritionRow(nutrition.facts[0]),
    declaredPlan.servingWeightGOrMl
  );
  assert.equal(energy.valueText, "122\u00A0kcal");

  // Without declared serving info on a multi-serve biscuit bag, NEVER invent "6 biscuits" or "25 g"
  const undeclaredIdentity = makeIdentity({
    name: "Britannia Little Hearts",
    quantity_text: "75 g",
    categories_tags: ["en:biscuits"],
  });
  const undeclaredPlan = resolveServingPlan(undeclaredIdentity, nutrition, null);
  assert.equal(undeclaredPlan.source, "unavailable");
  assert.equal(undeclaredPlan.servingWeightGOrMl, null);
  assert.equal(undeclaredPlan.canCalculatePerServing, false);
});

test("resolveServingNutrientValue preserves direct OFF serving rows, declared zero, and unit-mismatch safety", () => {
  const per100Zero = formatNutritionRow(makeFact("sugars", "0.0000", "g", "100g", "known"));
  const scaledZero = resolveServingNutrientValue(per100Zero, 70);
  assert.equal(scaledZero.valueText, "0\u00A0g");
  assert.equal(scaledZero.tone, "zero");

  const directServing = formatNutritionRow(makeFact("energy_kcal", "150", "kcal", "serving", "known"));
  const per100Energy = formatNutritionRow(makeFact("energy_kcal", "400", "kcal", "100g", "known"));
  const preferredDirect = resolveServingNutrientValue(per100Energy, 40, directServing);
  assert.equal(preferredDirect.valueText, "150\u00A0kcal");
  assert.equal(preferredDirect.isCalculatedFromPer100, false);

  // Unit mismatch: gram serving cannot scale 100ml beverage nutrition
  const mlIdentity = makeIdentity({
    quantity_text: "250 ml",
    serving_size_text: "25 g",
    serving_quantity: "25",
    serving_quantity_unit: "g",
    categories_tags: ["en:beverages"],
  });
  const mlNutrition: ProductNutritionResponse = {
    facts: [makeFact("energy_kcal", "45", "kcal", "100ml", "known")],
    missing_fields: [],
  };
  const mismatchPlan = resolveServingPlan(mlIdentity, mlNutrition, null);
  assert.equal(mismatchPlan.source, "declared");
  assert.equal(mismatchPlan.canCalculatePerServing, false);
});
