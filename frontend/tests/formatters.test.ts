import test from "node:test";
import assert from "node:assert/strict";

import {
  formatAllergensSummary,
  formatDataQualitySummary,
  formatIngredients,
  formatNutritionRow,
  formatProvenanceSummary,
  groupMissingFieldsByBasis,
  groupNutritionByBasis,
} from "../lib/formatters";
import type {
  DataQualityResponse,
  NutritionValueResponse,
  ProductAllergensResponse,
  ProductIngredientResponse,
  ProductNutritionResponse,
  ProvenanceResponse,
} from "../lib/types";

test("nutrition formatting preserves '0.0000' zero vs null unknown across states", () => {
  const saltZero: NutritionValueResponse = {
    nutrient_key: "salt",
    basis: "100g",
    value: "0.0000",
    reported_value: null,
    unit: "g",
    data_state: "known",
    value_origin: "inferred",
    source_name: "open_food_facts",
    raw_value_text: "0",
    raw_unit: "g",
    issue: null,
  };
  const fiberUnknown: NutritionValueResponse = {
    nutrient_key: "fiber",
    basis: "100g",
    value: null,
    reported_value: null,
    unit: null,
    data_state: "unknown",
    value_origin: "none",
    source_name: "open_food_facts",
    raw_value_text: null,
    raw_unit: null,
    issue: null,
  };
  const sugarsConflicting: NutritionValueResponse = {
    nutrient_key: "sugars",
    basis: "100g",
    value: null,
    reported_value: "58.0000",
    unit: "g",
    data_state: "conflicting",
    value_origin: "inferred",
    source_name: "open_food_facts",
    raw_value_text: "58",
    raw_unit: "g",
    issue: "sugars exceeds carbohydrates beyond 0.5 g tolerance",
  };
  const fatInvalid: NutritionValueResponse = {
    nutrient_key: "fat",
    basis: "100g",
    value: null,
    reported_value: null,
    unit: null,
    data_state: "invalid",
    value_origin: "inferred",
    source_name: "open_food_facts",
    raw_value_text: "-5",
    raw_unit: "g",
    issue: "negative_value",
  };
  const sodiumNotDeclared: NutritionValueResponse = {
    nutrient_key: "sodium",
    basis: "100g",
    value: null,
    reported_value: null,
    unit: null,
    data_state: "not_declared",
    value_origin: "none",
    source_name: "open_food_facts",
    raw_value_text: null,
    raw_unit: null,
    issue: null,
  };
  const alcoholNotApplicable: NutritionValueResponse = {
    nutrient_key: "alcohol",
    basis: "100g",
    value: null,
    reported_value: null,
    unit: null,
    data_state: "not_applicable",
    value_origin: "none",
    source_name: "open_food_facts",
    raw_value_text: null,
    raw_unit: null,
    issue: null,
  };

  const zeroRow = formatNutritionRow(saltZero);
  assert.equal(zeroRow.value, "0.0000");
  assert.equal(zeroRow.isZero, true);
  assert.equal(zeroRow.isAvailable, true);
  assert.equal(zeroRow.unavailableLabel, null);
  assert.equal(zeroRow.originLabel, "Crowdsourced (unverified)");

  const unknownRow = formatNutritionRow(fiberUnknown);
  assert.equal(unknownRow.value, null);
  assert.equal(unknownRow.isZero, false);
  assert.equal(unknownRow.isMissingOrUnavailable, true);
  assert.equal(unknownRow.unavailableLabel, "Unknown");
  assert.equal(unknownRow.originLabel, "Not provided");

  const conflictRow = formatNutritionRow(sugarsConflicting);
  assert.equal(conflictRow.value, null);
  assert.equal(conflictRow.reportedValue, "58.0000");
  assert.equal(conflictRow.isConflicting, true);
  assert.equal(conflictRow.isAvailable, false);
  assert.equal(conflictRow.issue, "sugars exceeds carbohydrates beyond 0.5 g tolerance");

  const invalidRow = formatNutritionRow(fatInvalid);
  assert.equal(invalidRow.value, null);
  assert.equal(invalidRow.reportedValue, null);
  assert.equal(invalidRow.isInvalid, true);
  assert.equal(invalidRow.rawValueText, "-5");
  assert.equal(invalidRow.issue, "negative_value");

  const notDeclaredRow = formatNutritionRow(sodiumNotDeclared);
  assert.equal(notDeclaredRow.value, null);
  assert.equal(notDeclaredRow.unavailableLabel, "Not declared");

  const notApplicableRow = formatNutritionRow(alcoholNotApplicable);
  assert.equal(notApplicableRow.value, null);
  assert.equal(notApplicableRow.unavailableLabel, "Not applicable");
});

test("groupNutritionByBasis separates 100g, 100ml, and serving bases and missing_fields", () => {
  const nutrition: ProductNutritionResponse = {
    facts: [
      {
        nutrient_key: "proteins",
        basis: "serving",
        value: null,
        reported_value: null,
        unit: null,
        data_state: "unknown",
        value_origin: "none",
        source_name: "open_food_facts",
        raw_value_text: null,
        raw_unit: null,
        issue: null,
      },
      {
        nutrient_key: "energy_kcal",
        basis: "100ml",
        value: "42.0000",
        reported_value: null,
        unit: "kcal",
        data_state: "known",
        value_origin: "derived",
        source_name: "open_food_facts",
        raw_value_text: null,
        raw_unit: null,
        issue: null,
      },
      {
        nutrient_key: "vitamin_c",
        basis: "100g",
        value: "0.0150",
        reported_value: null,
        unit: "g",
        data_state: "known",
        value_origin: "declared",
        source_name: "open_food_facts",
        raw_value_text: "15",
        raw_unit: "mg",
        issue: null,
      },
      {
        nutrient_key: "fiber",
        basis: "100g",
        value: null,
        reported_value: null,
        unit: null,
        data_state: "unknown",
        value_origin: "none",
        source_name: "open_food_facts",
        raw_value_text: null,
        raw_unit: null,
        issue: null,
      },
    ],
    missing_fields: ["100g:fiber", "100ml:calcium", "serving:proteins"],
  };

  assert.deepEqual(groupMissingFieldsByBasis(nutrition.missing_fields), {
    "100g": ["fiber"],
    "100ml": ["calcium"],
    serving: ["proteins"],
  });

  const groups = groupNutritionByBasis(nutrition);
  assert.deepEqual(
    groups.map((g) => g.basis),
    ["100g", "100ml", "serving"]
  );
  assert.equal(groups[0].basisLabel, "Per 100 g");
  assert.equal(groups[0].rows[0].nutrientKey, "fiber"); // core sorted before optional vitamin_c
  assert.equal(groups[0].rows[1].label, "Vitamin C");
  assert.equal(groups[0].rows[1].originLabel, "Label-declared");
  assert.equal(groups[1].rows[0].originLabel, "Calculated");
  assert.deepEqual(groups[2].missingKeys, ["proteins"]);
});

test("formatAllergensSummary handles __all__ unknown fallback and conflicts safely", () => {
  const unknownFallback: ProductAllergensResponse = {
    items: [
      {
        allergen_tag: "__all__",
        allergen_name: "Allergen information unknown",
        status: "unknown",
        source: "off_tag",
        raw_tag: null,
      },
    ],
    conflicts: [],
  };
  const fallbackSummary = formatAllergensSummary(unknownFallback);
  assert.equal(fallbackSummary.hasUnknownFallback, true);
  assert.equal(fallbackSummary.hasAnyUnknown, true);
  assert.equal(fallbackSummary.hasDeclaredFreeFromItems, false);
  assert.equal(fallbackSummary.isSafeToTreatAsFreeFrom, false);
  assert.equal(fallbackSummary.freeFrom.length, 0);
  assert.equal(fallbackSummary.unknown.length, 1);

  const mixedContains: ProductAllergensResponse = {
    items: [
      {
        allergen_tag: "en:gluten",
        allergen_name: "Gluten",
        status: "free_from",
        source: "declared",
        raw_tag: "declared:gluten-free",
      },
      {
        allergen_tag: "en:peanuts",
        allergen_name: "Peanuts",
        status: "contains",
        source: "off_tag",
        raw_tag: "en:peanuts",
      },
    ],
    conflicts: [],
  };
  const mixedContainsSummary = formatAllergensSummary(mixedContains);
  assert.equal(mixedContainsSummary.hasDeclaredFreeFromItems, true);
  assert.equal(mixedContainsSummary.isSafeToTreatAsFreeFrom, false);

  const mixedMayContain: ProductAllergensResponse = {
    items: [
      {
        allergen_tag: "en:gluten",
        allergen_name: "Gluten",
        status: "free_from",
        source: "declared",
        raw_tag: "declared:gluten-free",
      },
      {
        allergen_tag: "en:milk",
        allergen_name: "Milk",
        status: "may_contain",
        source: "off_tag",
        raw_tag: "en:milk",
      },
    ],
    conflicts: [],
  };
  const mixedMayContainSummary = formatAllergensSummary(mixedMayContain);
  assert.equal(mixedMayContainSummary.hasDeclaredFreeFromItems, true);
  assert.equal(mixedMayContainSummary.isSafeToTreatAsFreeFrom, false);

  const declaredFreeOnly: ProductAllergensResponse = {
    items: [
      {
        allergen_tag: "en:gluten",
        allergen_name: "Gluten",
        status: "free_from",
        source: "declared",
        raw_tag: "declared:gluten-free",
      },
    ],
    conflicts: [],
  };
  const declaredFreeOnlySummary = formatAllergensSummary(declaredFreeOnly);
  assert.equal(declaredFreeOnlySummary.hasDeclaredFreeFromItems, true);
  assert.equal(declaredFreeOnlySummary.isSafeToTreatAsFreeFrom, true);

  const conflicting: ProductAllergensResponse = {
    items: [
      {
        allergen_tag: "en:milk",
        allergen_name: "Milk",
        status: "contains",
        source: "inferred",
        raw_tag: "milk",
      },
      {
        allergen_tag: "en:milk",
        allergen_name: "Milk",
        status: "may_contain",
        source: "off_tag",
        raw_tag: "en:milk",
      },
      {
        allergen_tag: "en:gluten",
        allergen_name: "Gluten",
        status: "free_from",
        source: "declared",
        raw_tag: "declared:gluten-free",
      },
    ],
    conflicts: [
      {
        allergen_tag: "en:milk",
        allergen_name: "Milk",
        statuses: ["contains", "may_contain"],
        sources: ["inferred", "off_tag"],
      },
    ],
  };

  const conflictSummary = formatAllergensSummary(conflicting);
  assert.equal(conflictSummary.contains.length, 1);
  assert.equal(conflictSummary.mayContain.length, 1);
  assert.equal(conflictSummary.freeFrom.length, 1);
  assert.equal(conflictSummary.conflicts.length, 1);
  assert.equal(conflictSummary.hasDeclaredFreeFromItems, true);
  assert.equal(conflictSummary.isSafeToTreatAsFreeFrom, false);
  assert.deepEqual(conflictSummary.conflicts[0].statusLabels, [
    "Contains",
    "May contain traces",
  ]);
});

test("formatIngredients preserves nested tree, raw_only, unparseable, and unknown", () => {
  const statements: ProductIngredientResponse[] = [
    {
      language: "en",
      raw_text: "Sugar, Hazelnuts (13%)",
      parse_status: "parsed",
      source_name: "open_food_facts",
      parsed_items: [
        {
          position: 1,
          id: "en:sugar",
          text: "Sugar",
          percent: null,
          percent_estimate: null,
          percent_min: null,
          percent_max: null,
          raw_percentages: {},
          vegan: "yes",
          vegetarian: "yes",
          from_palm_oil: "no",
          sub_ingredients: [],
        },
        {
          position: 2,
          id: "en:hazelnuts",
          text: "Hazelnuts",
          percent: "13",
          percent_estimate: null,
          percent_min: null,
          percent_max: null,
          raw_percentages: { percent: "13" },
          vegan: "yes",
          vegetarian: "yes",
          from_palm_oil: "no",
          sub_ingredients: [
            {
              position: 1,
              id: "en:roasted-hazelnuts",
              text: "Roasted Hazelnuts",
              percent: null,
              percent_estimate: null,
              percent_min: null,
              percent_max: null,
              raw_percentages: {},
              vegan: null,
              vegetarian: null,
              from_palm_oil: null,
              sub_ingredients: [],
            },
          ],
        },
      ],
    },
    {
      language: "fr",
      raw_text: "Sucre, noisettes",
      parse_status: "raw_only",
      source_name: "open_food_facts",
      parsed_items: null,
    },
    {
      language: "de",
      raw_text: "???",
      parse_status: "unparseable",
      source_name: "open_food_facts",
      parsed_items: null,
    },
    {
      language: "und",
      raw_text: null,
      parse_status: "unknown",
      source_name: "open_food_facts",
      parsed_items: null,
    },
  ];

  const formatted = formatIngredients(statements);
  assert.equal(formatted[0].hasStructuredTree, true);
  assert.equal(formatted[0].nodes[1].percent, "13");
  assert.equal(formatted[0].nodes[1].subIngredients[0].text, "Roasted Hazelnuts");
  assert.equal(formatted[1].isRawOnly, true);
  assert.equal(formatted[1].nodes.length, 0);
  assert.equal(formatted[2].isUnparseable, true);
  assert.equal(formatted[3].isUnknown, true);
});

test("formatDataQualitySummary and formatProvenanceSummary preserve OFF attribution without confidence scoring", () => {
  const dq: DataQualityResponse = {
    source_completeness_score: "0.8750",
    source_completeness_origin: "open_food_facts_checklist",
    field_states: { nutrition: "partial", allergens: "unknown" },
    warnings: ["missing_nutrition_basis_defaults_100g"],
    errors: [],
  };
  const dqSummary = formatDataQualitySummary(dq);
  assert.equal(dqSummary.sourceCompletenessScore, "0.8750");
  assert.equal(dqSummary.sourceCompletenessPercentLabel, "87.5%");
  assert.ok(
    dqSummary.sourceCompletenessNotice
      .toLowerCase()
      .includes("not an owl's nest confidence")
  );
  assert.equal(dqSummary.hasIssues, true);

  const missingDq = formatDataQualitySummary({
    source_completeness_score: null,
    source_completeness_origin: null,
    field_states: {},
    warnings: [],
    errors: [],
  });
  assert.equal(missingDq.sourceCompletenessScore, null);
  assert.equal(missingDq.sourceCompletenessPercentLabel, null);

  const prov: ProvenanceResponse = {
    source_name: "open_food_facts",
    source_api_version: "v3",
    source_product_id: "3017620422003",
    source_schema_version: 1004,
    source_language: "en",
    source_last_modified_at: null,
    retrieved_at: "2026-12-10T18:00:00Z",
    normalized_at: "2026-12-10T18:00:00Z",
    expires_at: "2027-01-09T18:00:00Z",
    source_status: "active",
    last_refresh_status: "failed_timeout",
    cache_status: "stale_fallback",
    freshness_warning: true,
    stale_reason: "upstream_timeout",
    attribution:
      "Product data sourced from Open Food Facts (ODbL 1.0 / DbCL 1.0; images CC-BY-SA).",
    disclaimer:
      "Crowdsourced product information is not automatically manufacturer-verified.",
  };

  const provSummary = formatProvenanceSummary(prov);
  assert.equal(provSummary.freshnessWarning, true);
  assert.ok(provSummary.staleMessage?.includes("timed out"));
});

test("proposal-a: distinguishes declared zero from fine-precision nonzero nutrition strings", () => {
  const zeroItem: NutritionValueResponse = {
    nutrient_key: "vitamin_d",
    basis: "100g",
    value: "0.0000",
    reported_value: null,
    unit: "g",
    data_state: "known",
    value_origin: "declared",
    source_name: "open_food_facts",
    raw_value_text: "0",
    raw_unit: "g",
    issue: null,
  };
  const zeroRow = formatNutritionRow(zeroItem);
  assert.equal(zeroRow.isZero, true);
  assert.equal(zeroRow.isAvailable, true);
  assert.equal(zeroRow.value, "0.0000");

  for (const raw of ["0.00000357", "0.00000000357"] as const) {
    const fineItem: NutritionValueResponse = {
      nutrient_key: "vitamin_d",
      basis: "100g",
      value: raw,
      reported_value: null,
      unit: "g",
      data_state: "known",
      value_origin: "inferred",
      source_name: "open_food_facts",
      raw_value_text: raw,
      raw_unit: "g",
      issue: null,
    };
    const formatted = formatNutritionRow(fineItem);
    assert.equal(formatted.isZero, false);
    assert.equal(formatted.isAvailable, true);
    assert.equal(formatted.value, raw);
    assert.equal(formatted.unit, "g");
  }
});
