import test from "node:test";
import assert from "node:assert/strict";

import {
  AI_CATEGORY_EVALUATION_DISCLOSURE,
  AI_CATEGORY_POLICY_CAP_DISCLOSURE,
  AI_CATEGORY_POLICY_CAP_WARNING,
  AI_CATEGORY_RESOLUTION_WARNING,
  COMBINED_POLICY_CAP_DISCLOSURE,
  PARTIAL_NEGATIVE_POLICY_CAP_BADGE_LABEL,
  PARTIAL_NEGATIVE_POLICY_CAP_DISCLOSURE,
  PARTIAL_NEGATIVE_POLICY_CAP_WARNING,
  PROVISIONAL_SCORING_DISCLOSURE,
  WITHHOLDING_REASON_EXPLANATIONS,
  formatAllergensSummary,
  formatDataQualitySummary,
  formatDataQualityWarningLabel,
  formatDisplayDecimal,
  formatIngredients,
  formatNutritionIssueLabel,
  formatNutritionRawSourceLabel,
  formatNutritionRow,
  formatProvenanceSummary,
  formatScoreOutOf10,
  formatScoringSummary,
  getWithholdingReasonExplanation,
  groupMissingFieldsByBasis,
  groupNutritionByBasis,
  resolveComparisonScoreBadgeClass,
  splitDataQualityWarnings,
} from "../lib/formatters";
import type {
  DataQualityResponse,
  NutritionValueResponse,
  ProductAllergensResponse,
  ProductIngredientResponse,
  ProductNutritionResponse,
  ProductScoringResponse,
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

test("stage4: formatScoringSummary covers null unavailable, point, interval, and all 24 withholding codes", () => {
  const unavailable = formatScoringSummary(null);
  assert.equal(unavailable.status, "unavailable");
  assert.equal(unavailable.scoreHeadline, "Not enough reliable data to rate");
  // Constraint #6: must not misrepresent scoring=null as proof scoring is disabled globally
  assert.ok(
    !unavailable.unavailableReasonNotice?.toLowerCase().includes("scoring is disabled")
  );

  const allCodes = [
    "animal_pet_food",
    "non_food_product",
    "conflicting_product_classification",
    "insufficient_classification_evidence",
    "unsupported_product_type",
    "unsupported_source_schema_version",
    "malformed_categories_tags",
    "missing_categories_tags",
    "missing_or_invalid_nutriments",
    "missing_or_invalid_v36_nutrition",
    "unsupported_nutrition_preparation",
    "excluded_human_category",
    "category_pending_scientific_review",
    "unsupported_category",
    "missing_required_basis_nutrition",
    "non_nutritive_sweeteners_not_scored",
    "out_of_profile_coverage",
    "ambiguous_category",
    "unknown_category_provenance_source",
    "invalid_or_conflicting_required_nutrient",
    "not_applicable_required_nutrient",
    "conflicting_or_invalid_total_sugars",
    "invalid_or_conflicting_positive_nutrient",
    "not_applicable_positive_nutrient",
    "ineligible_value_origin",
    "mismatched_nutrient_basis",
    "unsupported_nutrient_unit",
    "ineligible_numeric_value",
    "ineligible_derived_nutrient",
    "missing_required_negative_nutrient",
    "missing_or_ineligible_added_sugars",
    "added_sugars_exceeds_total_sugars",
    "withheld_insufficient_positive_data",
    "withheld_uncertainty_interval_too_wide",
    "conflicting_nutrition_data",
    "invalid_nutrient_value",
    "missing_mandatory_category_nutrient",
    "insufficient_available_nutrients",
    "no_verified_nutrition_facts",
    "only_estimated_nutrition_available",
  ] as const;

  assert.equal(Object.keys(WITHHOLDING_REASON_EXPLANATIONS).length, 40);
  for (const code of allCodes) {
    const exp = getWithholdingReasonExplanation(code);
    assert.equal(exp.code, code);
    assert.ok(exp.title.trim().length > 0);
    assert.ok(exp.description.trim().length > 0);
  }

  const v2Water = formatScoringSummary({
    engine_version: "v2.0.0",
    scoreable: true,
    profile: "plain_drinking_water_100ml",
    basis: "100ml",
    sugar_basis: "water_zero_declared",
    is_interval: false,
    score: "80.00",
    score_min: null,
    score_max: null,
    grade: "A",
    grade_min: null,
    grade_max: null,
    withholding_reason: null,
    missing_inputs: [],
    warnings: ["plain_water_reference_profile"],
    negative_points: 0,
    positive_points_min: 0,
    positive_points_max: 0,
    protein_capped: false,
    classification_domain: "human_edible",
    category_id: "provisional_plain_drinking_waters_100ml",
    policy_status: "provisional_launch",
    computed_at: "2026-12-28T12:00:00Z",
    disclaimer: "Provisional OWL disclaimer.",
  });
  assert.equal(v2Water.isProvisionalLaunch, true);
  assert.equal(v2Water.sugarBasis, "water_zero_declared");
  assert.equal(v2Water.profileLabel, "Plain drinking water");

  const fallback = getWithholdingReasonExplanation("future_gate_code");
  assert.equal(fallback.code, "future_gate_code");
  assert.equal(fallback.title, "Not enough reliable data to rate");
  assert.ok(!fallback.description.includes("future_gate_code"));

  const intervalScoring: ProductScoringResponse = {
    engine_version: "v1.1.0",
    scoreable: true,
    profile: "general_solid_foods_100g",
    basis: "100g",
    sugar_basis: "added_sugars",
    is_interval: true,
    score: null,
    score_min: "70.00",
    score_max: "80.00",
    grade: null,
    grade_min: "B",
    grade_max: "A",
    withholding_reason: null,
    missing_inputs: ["100g:fiber"],
    warnings: ["protein_capped_high_negative_points"],
    negative_points: 10,
    positive_points_min: 5,
    positive_points_max: 10,
    protein_capped: false,
    computed_at: "2026-12-22T12:00:00Z",
    disclaimer: "Provisional disclaimer.",
  };
  const formattedInterval = formatScoringSummary(intervalScoring);
  assert.equal(formattedInterval.status, "interval");
  assert.equal(formattedInterval.scoreHeadline, "7.0–8.0 / 10");
  assert.equal(formattedInterval.gradeHeadline, "Balanced overall to strong nutrition");
  assert.deepEqual(formattedInterval.missingInputLabels, ["Fiber (per 100 g)"]);

  const singleBandInterval = formatScoringSummary({
    ...intervalScoring,
    score_min: "64.00",
    score_max: "74.00",
    grade: "B",
    grade_min: "B",
    grade_max: "B",
  });
  assert.equal(singleBandInterval.status, "interval");
  assert.equal(singleBandInterval.scoreHeadline, "6.4–7.4 / 10");
  assert.equal(singleBandInterval.gradeHeadline, "Balanced overall");

  const insufficientPosExp = getWithholdingReasonExplanation(
    "withheld_insufficient_positive_data"
  );
  assert.equal(insufficientPosExp.title, "Missing fiber or protein details");
  assert.equal(insufficientPosExp.description.includes("three or more grade"), false);

  const withheldSummary = formatScoringSummary({
    ...intervalScoring,
    scoreable: false,
    is_interval: false,
    score_min: null,
    score_max: null,
    grade_min: null,
    grade_max: null,
    withholding_reason: "unknown_category_provenance_source",
  });
  assert.equal(withheldSummary.status, "withheld");
  assert.equal(
    withheldSummary.withholding?.title,
    "Unverified category source"
  );
});

test("allergen summary detects missing trace coverage and inferred claims alongside contains", () => {
  const confirmedOnlyMissingTraces: ProductAllergensResponse = {
    items: [
      {
        allergen_tag: "en:gluten",
        allergen_name: "Gluten",
        status: "contains",
        source: "off_tag",
        raw_tag: "en:gluten",
      },
      {
        allergen_tag: "en:milk",
        allergen_name: "Milk",
        status: "contains",
        source: "off_tag",
        raw_tag: "en:milk",
      },
    ],
    conflicts: [],
  };
  const missingSummary = formatAllergensSummary(confirmedOnlyMissingTraces);
  assert.equal(missingSummary.hasMissingTraceCoverage, true);
  assert.equal(missingSummary.hasInferredClaims, false);
  assert.equal(missingSummary.isSafeToTreatAsFreeFrom, false);

  const pazztaWithInferredTraces: ProductAllergensResponse = {
    items: [
      ...confirmedOnlyMissingTraces.items,
      {
        allergen_tag: "en:mustard",
        allergen_name: "Mustard",
        status: "may_contain",
        source: "inferred",
        raw_tag: "Mustard",
      },
      {
        allergen_tag: "en:soybeans",
        allergen_name: "Soybeans",
        status: "may_contain",
        source: "inferred",
        raw_tag: "Soy",
      },
    ],
    conflicts: [],
  };
  const pazztaSummary = formatAllergensSummary(pazztaWithInferredTraces);
  assert.equal(pazztaSummary.hasMissingTraceCoverage, false);
  assert.equal(pazztaSummary.hasInferredClaims, true);
  assert.equal(pazztaSummary.mayContain.length, 2);
  assert.equal(pazztaSummary.isSafeToTreatAsFreeFrom, false);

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
  const freeSummary = formatAllergensSummary(declaredFreeOnly);
  assert.equal(freeSummary.isSafeToTreatAsFreeFrom, true);
  assert.equal(freeSummary.hasMissingTraceCoverage, false);
});

test("ingredient formatter neutralizes zero percent_estimate and flags taxonomy and percentage contradictions", () => {
  const statements: ProductIngredientResponse[] = [
    {
      language: "en",
      raw_text:
        "Semolina (Wheat) (100%). Creative visualization. Mixed spices (21.7%), Green peas (67%), Flavour enhancer (635)",
      parse_status: "parsed",
      source_name: "open_food_facts",
      parsed_items: [
        {
          position: 1,
          id: "en:semolina",
          text: "Semolina",
          percent: null,
          percent_estimate: "54.51",
          percent_min: null,
          percent_max: null,
          raw_percentages: { percent_estimate: "54.51" },
          vegan: null,
          vegetarian: null,
          from_palm_oil: null,
          is_in_taxonomy: true,
          sub_ingredients: [],
        },
        {
          position: 2,
          id: "en:Creative visualization",
          text: "Creative visualization",
          percent: null,
          percent_estimate: "8.42",
          percent_min: null,
          percent_max: null,
          raw_percentages: { percent_estimate: "8.42" },
          vegan: null,
          vegetarian: null,
          from_palm_oil: null,
          is_in_taxonomy: false,
          sub_ingredients: [],
        },
        {
          position: 3,
          id: "en:Refer pack for more details Mixed spices",
          text: "Refer pack for more details Mixed spices",
          percent: "21.7",
          percent_estimate: "5.16",
          percent_min: null,
          percent_max: null,
          raw_percentages: { percent: "21.7", percent_estimate: "5.16" },
          vegan: null,
          vegetarian: null,
          from_palm_oil: null,
          is_in_taxonomy: false,
          sub_ingredients: [],
        },
        {
          position: 4,
          id: "en:green-peas",
          text: "Green peas",
          percent: "67",
          percent_estimate: "1.59",
          percent_min: null,
          percent_max: null,
          raw_percentages: { percent: "67", percent_estimate: "1.59" },
          vegan: null,
          vegetarian: null,
          from_palm_oil: null,
          is_in_taxonomy: true,
          sub_ingredients: [],
        },
        {
          position: 5,
          id: "en:flavour-enhancer",
          text: "Flavour enhancer",
          percent: null,
          percent_estimate: "0.0000",
          percent_min: null,
          percent_max: null,
          raw_percentages: { percent_estimate: "0" },
          vegan: null,
          vegetarian: null,
          from_palm_oil: null,
          quantity: "635",
          is_in_taxonomy: true,
          sub_ingredients: [],
        },
      ],
    },
  ];

  const [formatted] = formatIngredients(statements);
  assert.equal(formatted.hasUnrecognizedNodes, true);
  assert.equal(formatted.hasPercentContradiction, true);
  assert.equal(formatted.hasUnallocatedZeroEstimates, true);
  assert.equal(formatted.hasQualityWarnings, true);
  assert.equal(formatted.nodes[1].isInTaxonomy, false);
  assert.equal(formatted.nodes[2].hasPercentConflict, true);
  assert.equal(formatted.nodes[3].hasPercentConflict, true);
  assert.equal(formatted.nodes[0].hasContradictorySiblingGroup, true);
  assert.equal(formatted.nodes[4].percentEstimate, null);
  assert.equal(formatted.nodes[4].isUnallocatedZeroEstimate, true);
  assert.equal(formatted.nodes[4].quantity, "635");
});

test("invalid nutrition values and OFF v3 sub-gram display units format clearly", () => {
  const rejectedSalt: NutritionValueResponse = {
    nutrient_key: "salt",
    basis: "100g",
    value: null,
    reported_value: null,
    unit: null,
    data_state: "invalid",
    value_origin: "inferred",
    source_name: "open_food_facts",
    raw_value_text: "1831.5",
    raw_unit: "g",
    issue: "exceeds_100g_physical_limit",
  };
  const saltRow = formatNutritionRow(rejectedSalt);
  assert.equal(saltRow.isInvalid, true);
  assert.equal(saltRow.isAvailable, false);
  assert.equal(saltRow.value, null);
  assert.equal(saltRow.issue, "exceeds_100g_physical_limit");
  assert.ok(saltRow.issueLabel?.includes("100 g physical limit"));
  assert.ok(saltRow.issueLabel?.includes("wasn't shown"));
  assert.equal(saltRow.rawSourceLabel, "Upstream reported (rejected): 1831.5 g");

  const rejectedSodium: NutritionValueResponse = {
    nutrient_key: "sodium",
    basis: "100g",
    value: null,
    reported_value: null,
    unit: null,
    data_state: "invalid",
    value_origin: "inferred",
    source_name: "open_food_facts",
    raw_value_text: "732.6",
    raw_unit: "g",
    issue: "exceeds_100g_physical_limit",
  };
  const sodiumRow = formatNutritionRow(rejectedSodium);
  assert.equal(sodiumRow.rawSourceLabel, "Upstream reported (rejected): 732.6 g");

  // Consistent _value + mg unit shows mg cleanly
  const validMgRow = formatNutritionRow({
    nutrient_key: "sodium",
    basis: "100g",
    value: "0.7326",
    reported_value: null,
    unit: "g",
    data_state: "known",
    value_origin: "inferred",
    source_name: "open_food_facts",
    raw_value_text: "732.6",
    raw_unit: "mg",
    issue: null,
  });
  assert.equal(validMgRow.rawSourceLabel, "Raw: 732.6 mg");

  // Canonical _100g value paired with sub-gram label display unit never prints "0.05 µg"
  const canonicalWithDisplayUnit = formatNutritionRow({
    nutrient_key: "vitamin_c",
    basis: "100g",
    value: "0.0500",
    reported_value: null,
    unit: "g",
    data_state: "known",
    value_origin: "inferred",
    source_name: "open_food_facts",
    raw_value_text: "0.05 g",
    raw_unit: "\u00b5g",
    issue: null,
  });
  assert.equal(
    canonicalWithDisplayUnit.rawSourceLabel,
    "Raw: 0.05 g (label display unit: \u00b5g)"
  );

  // Legacy cached row compatibility: bare canonical gram string matching normalized value
  const legacyCachedMismatch = formatNutritionRow({
    nutrient_key: "vitamin_c",
    basis: "100g",
    value: "0.0500",
    reported_value: null,
    unit: "g",
    data_state: "known",
    value_origin: "inferred",
    source_name: "open_food_facts",
    raw_value_text: "0.05",
    raw_unit: "\u00b5g",
    issue: null,
  });
  assert.equal(
    legacyCachedMismatch.rawSourceLabel,
    "Raw: 0.05 g (label display unit: \u00b5g)"
  );

  assert.equal(
    formatNutritionIssueLabel("negative_value"),
    "Negative nutrition value isn't valid and wasn't shown."
  );
  assert.equal(
    formatNutritionIssueLabel("non_numeric_value"),
    "Reported value wasn't a valid number."
  );
  assert.equal(
    formatNutritionIssueLabel(
      "duplicate_canonical_key_consistent;sugars_exceeds_carbohydrates"
    ),
    "Matching duplicate entries combined cleanly. Sugar is listed higher than total carbs — check the package."
  );
  assert.equal(formatNutritionIssueLabel(null), null);
  assert.equal(
    formatNutritionRawSourceLabel({
      isInvalid: true,
      isAvailable: false,
      value: null,
      unit: null,
      rawValueText: "732.6 g (_value: 732.6 mg)",
      rawUnit: "mg",
      issue: "exceeds_100g_physical_limit",
    }),
    "Upstream reported (rejected): 732.6 g (_value: 732.6 mg)"
  );

  // Legacy invalid cached row with >100g physical rejection and sub-gram _unit clarifies canonical grams.
  const legacyInvalidSubgram = formatNutritionRow({
    nutrient_key: "sodium",
    basis: "100g",
    value: null,
    reported_value: null,
    unit: null,
    data_state: "invalid",
    value_origin: "inferred",
    source_name: "open_food_facts",
    raw_value_text: "732.6",
    raw_unit: "mg",
    issue: "exceeds_100g_physical_limit",
  });
  assert.equal(legacyInvalidSubgram.isInvalid, true);
  assert.equal(legacyInvalidSubgram.isAvailable, false);
  assert.equal(legacyInvalidSubgram.value, null);
  assert.equal(
    legacyInvalidSubgram.rawSourceLabel,
    "Upstream reported (rejected): 732.6 g (label display unit: mg)"
  );

  // Conflicting row keeps value null while disclosing reported_value and issue explanation.
  const conflictingRow = formatNutritionRow({
    nutrient_key: "salt",
    basis: "100g",
    value: null,
    reported_value: "5.0000",
    unit: "g",
    data_state: "conflicting",
    value_origin: "inferred",
    source_name: "open_food_facts",
    raw_value_text: "5",
    raw_unit: "g",
    issue: "salt_sodium_mismatch",
  });
  assert.equal(conflictingRow.isConflicting, true);
  assert.equal(conflictingRow.isAvailable, false);
  assert.equal(conflictingRow.value, null);
  assert.equal(conflictingRow.reportedValue, "5.0000");
  assert.equal(conflictingRow.rawSourceLabel, "Raw: 5 g");
  assert.ok(conflictingRow.issueLabel?.includes("disagree"));

  // Empty, whitespace, and null raw_value_text are handled safely.
  assert.equal(
    formatNutritionRawSourceLabel({
      isInvalid: false,
      isAvailable: false,
      value: null,
      unit: null,
      rawValueText: "",
      rawUnit: "g",
    }),
    null
  );
  assert.equal(
    formatNutritionRawSourceLabel({
      isInvalid: false,
      isAvailable: false,
      value: null,
      unit: null,
      rawValueText: "   ",
      rawUnit: "g",
    }),
    null
  );
  assert.equal(
    formatNutritionRawSourceLabel({
      isInvalid: false,
      isAvailable: false,
      value: null,
      unit: null,
      rawValueText: null,
      rawUnit: null,
    }),
    null
  );
});

test("ingredient formatter withholds percent_estimate on cached contaminated trees while preserving valid unrecognized foods", () => {
  const cachedContaminated = formatIngredients([
    {
      language: "en",
      raw_text:
        "CARBONATED WATER, SUGAR, MARKETED BY: RELIANCE CONSUMER PRODUCTS LIMITED, FLOOR-4, MAHARASHTRA-400002",
      parse_status: "parsed",
      source_name: "open_food_facts",
      parsed_items: [
        {
          position: 1,
          id: "en:carbonated-water",
          text: "CARBONATED WATER",
          percent: null,
          percent_estimate: "54.65",
          percent_min: null,
          percent_max: null,
          raw_percentages: { percent_estimate: "54.65" },
          vegan: "yes",
          vegetarian: "yes",
          from_palm_oil: null,
          quantity: null,
          is_in_taxonomy: true,
          sub_ingredients: [],
        },
        {
          position: 2,
          id: "en:FLOOR-4",
          text: "FLOOR-4",
          percent: null,
          percent_estimate: "1.73",
          percent_min: null,
          percent_max: null,
          raw_percentages: { percent_estimate: "1.73" },
          vegan: null,
          vegetarian: null,
          from_palm_oil: null,
          quantity: null,
          is_in_taxonomy: false,
          sub_ingredients: [],
        },
      ],
    },
  ]);

  assert.equal(cachedContaminated[0].hasContaminatedNodes, true);
  assert.equal(cachedContaminated[0].hasQualityWarnings, true);
  assert.equal(cachedContaminated[0].nodes[0].percentEstimate, null);
  assert.equal(cachedContaminated[0].nodes[1].percentEstimate, null);

  // Genuine unrecognized food names (e.g. Aloo Bhujia) retain coherent estimates.
  const validUnrecognized = formatIngredients([
    {
      language: "en",
      raw_text: "Refined Ricebran Oil, Husked Dew Moth Bean Flour",
      parse_status: "parsed",
      source_name: "open_food_facts",
      parsed_items: [
        {
          position: 1,
          id: "en:Refined Ricebran Oil",
          text: "Refined Ricebran Oil",
          percent: null,
          percent_estimate: "53.97",
          percent_min: null,
          percent_max: null,
          raw_percentages: { percent_estimate: "53.97" },
          vegan: null,
          vegetarian: null,
          from_palm_oil: null,
          quantity: null,
          is_in_taxonomy: false,
          sub_ingredients: [],
        },
        {
          position: 2,
          id: "en:Husked Dew Moth Bean Flour",
          text: "Husked Dew Moth Bean Flour",
          percent: null,
          percent_estimate: "46.03",
          percent_min: null,
          percent_max: null,
          raw_percentages: { percent_estimate: "46.03" },
          vegan: null,
          vegetarian: null,
          from_palm_oil: null,
          quantity: null,
          is_in_taxonomy: false,
          sub_ingredients: [],
        },
      ],
    },
  ]);

  assert.equal(validUnrecognized[0].hasContaminatedNodes, false);
  assert.equal(validUnrecognized[0].nodes[0].percentEstimate, "53.97");
});

test("formatDisplayDecimal trims insignificant trailing zeros while preserving null and significant digits", () => {
  assert.equal(formatDisplayDecimal(null), null);
  assert.equal(formatDisplayDecimal("0.0000"), "0");
  assert.equal(formatDisplayDecimal("-0.0000"), "0");
  assert.equal(formatDisplayDecimal("279.0000"), "279");
  assert.equal(formatDisplayDecimal("6.9000"), "6.9");
  assert.equal(formatDisplayDecimal("2.0075"), "2.0075");
  assert.equal(formatDisplayDecimal("0.0009"), "0.0009");
  assert.equal(formatDisplayDecimal("100"), "100");
  assert.equal(formatDisplayDecimal("N/A"), "N/A");
});

test("splitDataQualityWarnings separates actionable alerts from OFF editorial checklist tags", () => {
  const result = splitDataQualityWarnings([
    "off_state:en:nutrition-facts-completed",
    "unrecognized_ingredient_taxonomy_nodes",
    "off_dq_warning:en:environmental-score-packaging-unspecified-material",
    "conflicting_ingredient_percentages",
    "off_allergens_from_user_unverified",
  ]);

  assert.deepEqual(result.actionable, [
    "unrecognized_ingredient_taxonomy_nodes",
    "conflicting_ingredient_percentages",
    "off_allergens_from_user_unverified",
  ]);
  assert.deepEqual(result.offChecklist, [
    "off_state:en:nutrition-facts-completed",
    "off_dq_warning:en:environmental-score-packaging-unspecified-material",
  ]);
  assert.match(
    formatDataQualityWarningLabel("off_allergens_from_user_unverified"),
    /not manufacturer-verified/i
  );
  assert.equal(
    formatDataQualityWarningLabel("off_state:en:nutrition-facts-completed"),
    "nutrition facts completed"
  );
});

test("resolveComparisonScoreBadgeClass maps point and interval scores without hardcoded green fallback", () => {
  const baseV2: ProductScoringResponse = {
    engine_version: "v2.0.0",
    scoreable: true,
    profile: "general_solid_foods_100g",
    basis: "100g",
    sugar_basis: "added_sugars",
    is_interval: false,
    score: "60.00",
    score_min: null,
    score_max: null,
    grade: "B",
    grade_min: null,
    grade_max: null,
    withholding_reason: null,
    missing_inputs: [],
    warnings: [],
    negative_points: 13,
    positive_points_min: 3,
    positive_points_max: 3,
    protein_capped: true,
    classification_domain: "human_edible",
    category_id: "provisional_staple_solids_100g",
    policy_status: "provisional_launch",
    computed_at: "2026-12-28T12:00:00Z",
    disclaimer: PROVISIONAL_SCORING_DISCLOSURE,
  };

  // Maggi Pazzta v2.0.0 point score (60.00 -> 6.0 / 10, Grade B Lime-Sage)
  const pazztaSummary = formatScoringSummary(baseV2);
  assert.equal(pazztaSummary.score10, "6.0");
  assert.equal(pazztaSummary.scoreHeadline, "6.0 / 10");
  assert.equal(pazztaSummary.isProvisionalLaunch, true);
  assert.match(resolveComparisonScoreBadgeClass(pazztaSummary) ?? "", /#9BCB35/);

  // Low-scoring Grade E single-band interval must use Grade E Coral-Red (#F04438), not green
  const lowInterval = formatScoringSummary({
    ...baseV2,
    is_interval: true,
    score: null,
    score_min: "10.00",
    score_max: "16.00",
    grade: "E",
    grade_min: "E",
    grade_max: "E",
  });
  assert.match(resolveComparisonScoreBadgeClass(lowInterval) ?? "", /#F04438/);

  // Multi-band interval uses neutral pill styling rather than hardcoded green
  const multiBandInterval = formatScoringSummary({
    ...baseV2,
    is_interval: true,
    score: null,
    score_min: "76.00",
    score_max: "82.00",
    grade: null,
    grade_min: "B",
    grade_max: "A",
  });
  assert.equal(
    resolveComparisonScoreBadgeClass(multiBandInterval),
    "border border-border bg-surface-subtle text-foreground"
  );

  // Unavailable and withheld ratings return null
  assert.equal(resolveComparisonScoreBadgeClass(formatScoringSummary(null)), null);
  assert.equal(
    resolveComparisonScoreBadgeClass(
      formatScoringSummary({
        ...baseV2,
        scoreable: false,
        score: null,
        grade: null,
        withholding_reason: "insufficient_classification_evidence",
      })
    ),
    null
  );

  assert.match(PROVISIONAL_SCORING_DISCLOSURE, /provisional/i);
  assert.match(PROVISIONAL_SCORING_DISCLOSURE, /not yet independently or clinically validated/i);
  assert.match(PROVISIONAL_SCORING_DISCLOSURE, /Nutri-Score/);

  const v3PartialSummary = formatScoringSummary({
    engine_version: "v3.0.0",
    scoreable: true,
    profile: "general_solid_foods_100g",
    engine_family: "solid_core",
    scoreability_tier: "partial",
    basis: "100g",
    sugar_basis: "total_sugars_fallback",
    is_interval: false,
    score: "26.00",
    score_min: null,
    score_max: null,
    grade: "D",
    grade_min: null,
    grade_max: null,
    withholding_reason: null,
    missing_inputs: ["100g:fiber"],
    warnings: ["total_sugars_proxy_substituted"],
    negative_points: 27,
    positive_points_min: 0,
    positive_points_max: 5,
    protein_capped: true,
    classification_domain: "human_edible",
    category_id: "provisional_biscuits_and_cookies_100g",
    policy_status: "provisional_launch",
    direct_coverage_percent: "66.67",
    effective_coverage_percent: "83.33",
    coverage_tier: "high_partial",
    available_dimensions_count: 5,
    total_dimensions_count: 6,
    dimension_breakdown: {
      energy: "derived_from_label",
      saturated_fat: "direct_label",
      sugars_metric: "proxy_substituted",
      sodium: "direct_label",
      fiber: "missing",
      proteins: "direct_label",
    },
    score_floor: "26.00",
    score_ceiling: "36.00",
    explanation_summary: "Calculated from 5 of 6 core nutrients.",
    computed_at: "2026-12-29T12:00:00Z",
    disclaimer: PROVISIONAL_SCORING_DISCLOSURE,
  });
  assert.equal(v3PartialSummary.isPartialData, true);
  assert.equal(v3PartialSummary.usesProxyData, true);
  assert.equal(v3PartialSummary.scoreabilityTier, "partial");
  assert.equal(v3PartialSummary.scoreabilityLabel, "Partial-Data Score");
  assert.equal(v3PartialSummary.engineFamily, "solid_core");
  assert.equal(v3PartialSummary.coverageBadgeLabel, "Partial label data (5/6)");
  assert.equal(v3PartialSummary.rangeHeadline, "2.6–3.6 / 10");

  // Legacy v2.0.0 score without scoreability_tier must NEVER default to "reliable"
  const legacyV2Summary = formatScoringSummary({
    engine_version: "v2.0.0",
    scoreable: true,
    profile: "general_solid_foods_100g",
    engine_family: null,
    scoreability_tier: null,
    basis: "100g",
    sugar_basis: "added_sugars",
    is_interval: false,
    score: "60.00",
    score_min: null,
    score_max: null,
    grade: "B",
    grade_min: null,
    grade_max: null,
    withholding_reason: null,
    missing_inputs: [],
    warnings: [],
    negative_points: 10,
    positive_points_min: 2,
    positive_points_max: 2,
    protein_capped: false,
    classification_domain: "human_edible",
    category_id: "provisional_staple_solids_100g",
    policy_status: "provisional_launch",
    direct_coverage_percent: null,
    effective_coverage_percent: null,
    coverage_tier: null,
    available_dimensions_count: null,
    total_dimensions_count: null,
    dimension_breakdown: {},
    score_floor: null,
    score_ceiling: null,
    explanation_summary: null,
    computed_at: "2026-12-29T12:00:00Z",
    disclaimer: PROVISIONAL_SCORING_DISCLOSURE,
  });
  assert.equal(legacyV2Summary.score10, "6.0");
  assert.equal(legacyV2Summary.scoreabilityTier, null);
  assert.equal(legacyV2Summary.scoreabilityLabel, "Legacy OWL Score");

  const v3ReliableSummary = formatScoringSummary({
    engine_version: "v3.0.0",
    scoreable: true,
    profile: "general_solid_foods_100g",
    engine_family: "solid_core",
    scoreability_tier: "reliable",
    basis: "100g",
    sugar_basis: "added_sugars",
    is_interval: false,
    score: "84.00",
    score_min: null,
    score_max: null,
    grade: "A",
    grade_min: null,
    grade_max: null,
    withholding_reason: null,
    missing_inputs: [],
    warnings: [],
    negative_points: 4,
    positive_points_min: 4,
    positive_points_max: 4,
    protein_capped: false,
    computed_at: "2026-12-29T12:00:00Z",
    disclaimer: PROVISIONAL_SCORING_DISCLOSURE,
  });
  assert.equal(v3ReliableSummary.scoreabilityTier, "reliable");
  assert.equal(v3ReliableSummary.scoreabilityLabel, "Reliable Score");

  const v3MissingTierSummary = formatScoringSummary({
    engine_version: "v3.0.0",
    scoreable: true,
    profile: "general_solid_foods_100g",
    engine_family: "solid_core",
    scoreability_tier: null,
    basis: "100g",
    sugar_basis: "added_sugars",
    is_interval: false,
    score: "70.00",
    score_min: null,
    score_max: null,
    grade: "B",
    grade_min: null,
    grade_max: null,
    withholding_reason: null,
    missing_inputs: [],
    warnings: [],
    negative_points: 8,
    positive_points_min: 2,
    positive_points_max: 2,
    protein_capped: false,
    computed_at: "2026-12-29T12:00:00Z",
    disclaimer: PROVISIONAL_SCORING_DISCLOSURE,
  });
  assert.equal(v3MissingTierSummary.scoreabilityTier, null);
  assert.equal(v3MissingTierSummary.scoreabilityLabel, "Scoreability details unavailable");

  const v3InsufficientSummary = formatScoringSummary({
    engine_version: "v3.0.0",
    scoreable: false,
    profile: "general_solid_foods_100g",
    engine_family: "solid_core",
    scoreability_tier: "insufficient",
    basis: "100g",
    sugar_basis: null,
    is_interval: false,
    score: null,
    score_min: null,
    score_max: null,
    grade: null,
    grade_min: null,
    grade_max: null,
    withholding_reason: "insufficient_available_nutrients",
    missing_inputs: ["100g:energy_kj"],
    warnings: [],
    negative_points: null,
    positive_points_min: null,
    positive_points_max: null,
    protein_capped: false,
    computed_at: "2026-12-29T12:00:00Z",
    disclaimer: PROVISIONAL_SCORING_DISCLOSURE,
  });
  assert.equal(v3InsufficientSummary.score10, null);
  assert.equal(v3InsufficientSummary.scoreabilityTier, "insufficient");
  assert.equal(v3InsufficientSummary.scoreabilityLabel, "Insufficient Evidence");

  const v3DeferredSummary = formatScoringSummary({
    engine_version: "v3.0.0",
    scoreable: false,
    profile: null,
    engine_family: null,
    scoreability_tier: "insufficient",
    basis: null,
    sugar_basis: null,
    is_interval: false,
    score: null,
    score_min: null,
    score_max: null,
    grade: null,
    grade_min: null,
    grade_max: null,
    withholding_reason: "category_pending_scientific_review",
    missing_inputs: [],
    warnings: [],
    negative_points: null,
    positive_points_min: null,
    positive_points_max: null,
    protein_capped: false,
    computed_at: "2026-12-29T12:00:00Z",
    disclaimer: PROVISIONAL_SCORING_DISCLOSURE,
  });
  assert.equal(v3DeferredSummary.score10, null);
  assert.equal(v3DeferredSummary.scoreHeadline, "Not rated");
  assert.equal(v3DeferredSummary.scoreabilityTier, "insufficient");
});

test("formatScoringSummary formats AI-assisted category disclosures, citations, and Grade B cap combinations", () => {
  const aiCappedOnly = formatScoringSummary({
    engine_version: "v3.0.0",
    scoreable: true,
    profile: "chips_savoury_snacks_100g",
    engine_family: "solid_core",
    scoreability_tier: "reliable",
    basis: "100g",
    sugar_basis: "added_sugars",
    is_interval: false,
    score: "79.99",
    score_min: null,
    score_max: null,
    grade: "B",
    grade_min: null,
    grade_max: null,
    withholding_reason: null,
    missing_inputs: [],
    warnings: [AI_CATEGORY_RESOLUTION_WARNING, AI_CATEGORY_POLICY_CAP_WARNING],
    negative_points: 8,
    positive_points_min: 3,
    positive_points_max: 3,
    protein_capped: false,
    evaluation_pathway: "ai_assisted",
    ai_methodology_version: "ai-fallback-v1.0.0",
    category_resolution_explanation: "Matched savoury snack from ingredients.",
    category_evidence_citations: [
      { field: "product_name", quote: "Masala Peanuts" },
      { field: "tags_sources_tags", quote: "en:snacks" },
    ],
    computed_at: "2026-12-30T12:00:00Z",
    disclaimer: PROVISIONAL_SCORING_DISCLOSURE,
  });

  assert.equal(aiCappedOnly.evaluationPathway, "ai_assisted");
  assert.equal(aiCappedOnly.isAiAssisted, true);
  assert.equal(aiCappedOnly.aiMethodologyVersion, "ai-fallback-v1.0.0");
  assert.equal(
    aiCappedOnly.aiEvaluationDisclosure,
    AI_CATEGORY_EVALUATION_DISCLOSURE
  );
  assert.equal(aiCappedOnly.isPolicyCappedBelowTopTier, true);
  assert.equal(aiCappedOnly.isAiCategoryCapped, true);
  assert.equal(aiCappedOnly.isPartialNegativeCapped, false);
  assert.equal(
    aiCappedOnly.policyCapBadgeLabel,
    PARTIAL_NEGATIVE_POLICY_CAP_BADGE_LABEL
  );
  assert.equal(aiCappedOnly.policyCapNotice, AI_CATEGORY_POLICY_CAP_DISCLOSURE);
  assert.match(aiCappedOnly.policyCapNotice ?? "", /79\.99\/100 maximum \(Grade B\)/);
  assert.deepEqual(aiCappedOnly.categoryEvidenceCitations, [
    { field: "product_name", fieldLabel: "Product name", quote: "Masala Peanuts" },
    { field: "tags_sources_tags", fieldLabel: "Tag sources", quote: "en:snacks" },
  ]);

  const combinedCapped = formatScoringSummary({
    engine_version: "v3.0.0",
    scoreable: true,
    profile: "chips_savoury_snacks_100g",
    engine_family: "solid_core",
    scoreability_tier: "partial",
    basis: "100g",
    sugar_basis: "added_sugars",
    is_interval: false,
    score: "79.99",
    score_min: null,
    score_max: null,
    grade: "B",
    grade_min: null,
    grade_max: null,
    withholding_reason: null,
    missing_inputs: ["100g:saturated_fat"],
    warnings: [
      PARTIAL_NEGATIVE_POLICY_CAP_WARNING,
      AI_CATEGORY_RESOLUTION_WARNING,
      AI_CATEGORY_POLICY_CAP_WARNING,
    ],
    negative_points: 4,
    positive_points_min: 1,
    positive_points_max: 1,
    protein_capped: false,
    evaluation_pathway: "ai_assisted",
    ai_methodology_version: "ai-fallback-v1.0.0",
    category_resolution_explanation: null,
    category_evidence_citations: [],
    computed_at: "2026-12-30T12:00:00Z",
    disclaimer: PROVISIONAL_SCORING_DISCLOSURE,
  });

  assert.equal(combinedCapped.isPolicyCappedBelowTopTier, true);
  assert.equal(combinedCapped.isPartialNegativeCapped, true);
  assert.equal(combinedCapped.isAiCategoryCapped, true);
  assert.equal(combinedCapped.policyCapNotice, COMBINED_POLICY_CAP_DISCLOSURE);
  assert.deepEqual(combinedCapped.categoryEvidenceCitations, []);

  // Deterministic partial-negative cap stays verbatim unchanged
  const deterministicPartialCap = formatScoringSummary({
    engine_version: "v3.0.0",
    scoreable: true,
    profile: "general_solid_foods_100g",
    engine_family: "solid_core",
    scoreability_tier: "partial",
    basis: "100g",
    sugar_basis: "added_sugars",
    is_interval: false,
    score: "79.99",
    score_min: null,
    score_max: null,
    grade: "B",
    grade_min: null,
    grade_max: null,
    withholding_reason: null,
    missing_inputs: ["100g:saturated_fat"],
    warnings: [PARTIAL_NEGATIVE_POLICY_CAP_WARNING],
    negative_points: 4,
    positive_points_min: 1,
    positive_points_max: 1,
    protein_capped: false,
    computed_at: "2026-12-30T12:00:00Z",
    disclaimer: PROVISIONAL_SCORING_DISCLOSURE,
  });
  assert.equal(deterministicPartialCap.evaluationPathway, "deterministic");
  assert.equal(deterministicPartialCap.isAiAssisted, false);
  assert.equal(
    deterministicPartialCap.policyCapNotice,
    PARTIAL_NEGATIVE_POLICY_CAP_DISCLOSURE
  );
});

test("formatScoreOutOf10 always uses exactly one decimal place and never crosses grade boundaries", () => {
  assert.equal(formatScoreOutOf10("79.99"), "7.9");
  assert.equal(formatScoreOutOf10("79.999"), "7.9");
  assert.equal(formatScoreOutOf10("79.95"), "7.9");
  assert.equal(formatScoreOutOf10("79.90"), "7.9");
  assert.equal(formatScoreOutOf10("79.50"), "7.9");
  assert.equal(formatScoreOutOf10("79.49"), "7.9");
  assert.equal(formatScoreOutOf10("80.00"), "8.0");
  assert.equal(formatScoreOutOf10("59.99"), "5.9");
  assert.equal(formatScoreOutOf10("59.50"), "5.9");
  assert.equal(formatScoreOutOf10("60.00"), "6.0");
  assert.equal(formatScoreOutOf10("39.99"), "3.9");
  assert.equal(formatScoreOutOf10("40.00"), "4.0");
  assert.equal(formatScoreOutOf10("19.99"), "1.9");
  assert.equal(formatScoreOutOf10("20.00"), "2.0");
  assert.equal(formatScoreOutOf10("69.99"), "7.0");
  assert.equal(formatScoreOutOf10("71.00"), "7.1");
  assert.equal(formatScoreOutOf10("89.00"), "8.9");
  assert.equal(formatScoreOutOf10("81.00"), "8.1");
  assert.equal(formatScoreOutOf10("90.00"), "9.0");
  assert.equal(formatScoreOutOf10("45.00"), "4.5");
  assert.equal(formatScoreOutOf10("99.99"), "10.0");
});
