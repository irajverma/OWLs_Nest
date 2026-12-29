import type {
  PersonalizedInsight,
  ProductResponse,
  UserInterestId,
  UserPreferences,
} from "./types";
import {
  formatAllergensSummary,
  formatDisplayDecimal,
  formatIngredients,
  formatNutritionRow,
  formatProvenanceSummary,
  type FormattedScoringSummary,
} from "./formatters";

export interface InterestProfileMeta {
  id: UserInterestId;
  label: string;
  shortLabel: string;
  tagline: string;
  highlightSummary: string;
}

export const INTEREST_OPTIONS: readonly InterestProfileMeta[] = [
  {
    id: "fitness_gym",
    label: "Fitness & Gym",
    shortLabel: "Fitness",
    tagline: "Protein density, energy load & training fuel",
    highlightSummary: "Prioritizes protein, calories, saturated fat, and sugars.",
  },
  {
    id: "foodie",
    label: "Foodie & Culinary",
    shortLabel: "Foodie",
    tagline: "Real ingredients, allergens & culinary origin",
    highlightSummary: "Prioritizes ingredient breakdown, allergen safety, macros, and origin.",
  },
  {
    id: "health_conscious",
    label: "Health-Conscious",
    shortLabel: "Health",
    tagline: "Added sugars, sodium limits & dietary fiber",
    highlightSummary: "Prioritizes added sugars, sodium, fiber, and saturated fat.",
  },
  {
    id: "caffeine_conscious",
    label: "Caffeine & Beverage-Conscious",
    shortLabel: "Beverage & Sweeteners",
    tagline: "Non-nutritive sweeteners, energy per serving & quality alerts",
    highlightSummary: "Prioritizes sweetener/NNS exclusions, sugars, serving energy, and label warnings.",
  },
] as const;

export const DEFAULT_USER_PREFERENCES: UserPreferences = {
  onboardingCompleted: false,
  interests: [],
  updatedAt: null,
};

const INTEREST_METRIC_WEIGHTS: Readonly<
  Record<UserInterestId | "balanced", Readonly<Record<string, number>>>
> = {
  fitness_gym: {
    protein: 100,
    energy: 90,
    saturated_fat: 80,
    sugars: 70,
    fiber: 50,
    sodium: 40,
    ingredients: 30,
    allergens: 25,
    sweeteners_alerts: 20,
    origin: 10,
  },
  foodie: {
    ingredients: 100,
    allergens: 90,
    carbs_fat_balance: 80,
    origin: 70,
    protein: 60,
    sugars: 50,
    energy: 40,
    sodium: 30,
    sweeteners_alerts: 20,
  },
  health_conscious: {
    added_sugars: 100,
    sodium: 90,
    fiber: 80,
    saturated_fat: 70,
    sugars: 60,
    allergens: 50,
    protein: 40,
    ingredients: 35,
    cholesterol: 65,
    caffeine: 45,
    sweeteners_alerts: 25,
    energy: 20,
  },
  caffeine_conscious: {
    sweeteners_alerts: 100,
    caffeine: 95,
    added_sugars: 90,
    sugars: 85,
    serving_energy: 75,
    ingredients: 65,
    sodium: 50,
    allergens: 40,
    protein: 30,
  },
  balanced: {
    energy: 95,
    sugars: 90,
    protein: 85,
    allergens: 80,
    sodium: 70,
    fiber: 60,
    ingredients: 50,
    caffeine: 45,
    saturated_fat: 40,
    cholesterol: 35,
    added_sugars: 35,
    sweeteners_alerts: 20,
  },
};

function selectActiveBasis(
  product: ProductResponse,
  scoringSummary: FormattedScoringSummary
): "100g" | "100ml" | "serving" | null {
  if (scoringSummary.basis) {
    return scoringSummary.basis;
  }
  const order: readonly ("100g" | "100ml" | "serving")[] = ["100g", "100ml", "serving"];
  for (const basis of order) {
    if (product.nutrition.facts.some((f) => f.basis === basis)) {
      return basis;
    }
  }
  return null;
}

function formatNutrientValue(
  product: ProductResponse,
  basis: "100g" | "100ml" | "serving" | null,
  nutrientKey: string
): {
  text: string;
  subText: string;
  tone: PersonalizedInsight["tone"];
} {
  const row = basis
    ? product.nutrition.facts.find(
        (f) => f.basis === basis && f.nutrient_key === nutrientKey
      )
    : undefined;
  if (!row) {
    return {
      text: "Information unavailable",
      subText: basis ? `Per ${basis}` : "No nutrition details listed",
      tone: "muted",
    };
  }
  const formatted = formatNutritionRow(row);
  if (formatted.isAvailable && formatted.value !== null) {
    const clean = formatDisplayDecimal(formatted.value) ?? formatted.value;
    const unit = formatted.unit ? ` ${formatted.unit}` : "";
    return {
      text: `${clean}${unit}`,
      subText: formatted.isZero
        ? `Declared 0 · per ${basis}`
        : `Per ${basis}`,
      tone: "normal",
    };
  }
  if (formatted.isConflicting) {
    return {
      text: "Conflicting info",
      subText: formatted.issueLabel ?? "Numbers disagree — check the pack",
      tone: "warning",
    };
  }
  if (formatted.isInvalid) {
    return {
      text: "Not accepted",
      subText: formatted.issueLabel ?? "Value couldn't be verified",
      tone: "danger",
    };
  }
  return {
    text: "Information unavailable",
    subText: basis ? `Per ${basis}` : "Information unavailable",
    tone: "muted",
  };
}

function formatCountryTag(tag: string): string {
  const trimmed = tag.trim();
  const idx = trimmed.indexOf(":");
  const body = idx > 0 && idx <= 4 ? trimmed.slice(idx + 1) : trimmed;
  return body
    .split(/[-_]+/)
    .filter(Boolean)
    .map((p) => p.charAt(0).toUpperCase() + p.slice(1))
    .join(" ");
}

/**
 * Computes the personalized TOP 4 product insight cards strictly from the user's
 * selected onboarding interests.
 *
 * INVARIANT: Never alters or overrides `product.scoring` (score, grade, N/P points,
 * or withholding reason). Personalization affects insight ordering only.
 */
export function buildPersonalizedInsights(
  product: ProductResponse,
  scoringSummary: FormattedScoringSummary,
  preferences: UserPreferences
): PersonalizedInsight[] {
  const basis = selectActiveBasis(product, scoringSummary);
  const servingAvailable = product.nutrition.facts.some((f) => f.basis === "serving");
  const allergens = formatAllergensSummary(product.allergens);
  const ingredients = formatIngredients(product.ingredients);
  const provenance = formatProvenanceSummary(product.provenance);

  const protein = formatNutrientValue(product, basis, "proteins");
  const kcal = formatNutrientValue(product, basis, "energy_kcal");
  const kj = formatNutrientValue(product, basis, "energy_kj");
  const energy = kcal.text !== "Information unavailable" ? kcal : kj;
  const satFat = formatNutrientValue(product, basis, "saturated_fat");
  const sugars = formatNutrientValue(product, basis, "sugars");
  const addedSugars = formatNutrientValue(product, basis, "added_sugars");
  const sodium = formatNutrientValue(product, basis, "sodium");
  const fiber = formatNutrientValue(product, basis, "fiber");
  const carbs = formatNutrientValue(product, basis, "carbohydrates");
  const caffeine = formatNutrientValue(product, basis, "caffeine");
  const cholesterol = formatNutrientValue(product, basis, "cholesterol");
  const servingEnergy = servingAvailable
    ? formatNutrientValue(product, "serving", "energy_kcal")
    : energy;

  const isNnsWithheld =
    scoringSummary.withholding?.code === "non_nutritive_sweeteners_not_scored";
  const hasNnsPenalty = scoringSummary.warnings.includes("nns_penalty_applied");
  const hasNnsSignal = isNnsWithheld || hasNnsPenalty;
  const hasQualityAlerts =
    product.data_quality.errors.length > 0 || product.data_quality.warnings.length > 0;

  const firstStmt = ingredients[0];
  let ingredientText = "Information unavailable";
  let ingredientDetail = "Ingredient details aren't available yet.";
  let ingredientTone: PersonalizedInsight["tone"] = "muted";
  if (firstStmt?.rawText) {
    ingredientText =
      firstStmt.rawText.length > 46
        ? `${firstStmt.rawText.slice(0, 44).trimEnd()}…`
        : firstStmt.rawText;
    ingredientDetail = firstStmt.hasContaminatedNodes
      ? "Shown directly from package text; percentages unavailable."
      : firstStmt.hasStructuredTree
        ? `${firstStmt.nodes.length} main ingredients listed`
        : "From the package label";
    ingredientTone = firstStmt.hasQualityWarnings ? "warning" : "normal";
  }

  let allergenText = "May be incomplete";
  let allergenDetail = "Always check the physical package before eating.";
  let allergenTone: PersonalizedInsight["tone"] = "warning";
  if (allergens.conflicts.length > 0) {
    allergenText = `${allergens.conflicts.length} allergen conflict(s)`;
    allergenDetail = "Allergen details disagree — check the package.";
    allergenTone = "danger";
  } else if (allergens.contains.length > 0) {
    allergenText = allergens.contains.map((a) => a.allergenName).join(", ");
    allergenDetail =
      allergens.mayContain.length > 0
        ? `May also contain: ${allergens.mayContain.map((a) => a.allergenName).join(", ")}`
        : "Listed as an allergen";
    allergenTone = "danger";
  } else if (allergens.mayContain.length > 0) {
    allergenText = `Traces: ${allergens.mayContain.map((a) => a.allergenName).join(", ")}`;
    allergenDetail = "May contain traces.";
    allergenTone = "warning";
  } else if (allergens.isSafeToTreatAsFreeFrom) {
    allergenText = "Declared free-from";
    allergenDetail = "Free-from claim listed on the label.";
    allergenTone = "positive";
  }

  const candidatePool: Array<{
    key: string;
    insight: Omit<PersonalizedInsight, "matchedInterest">;
  }> = [
    {
      key: "protein",
      insight: {
        id: "protein",
        categoryLabel: "Macronutrient",
        title: "Protein",
        valueText: protein.text,
        detailText: scoringSummary.proteinCapped
          ? `${protein.subText} · High salt or sugar lowered rating`
          : protein.subText,
        tone: protein.tone,
      },
    },
    {
      key: "energy",
      insight: {
        id: "energy",
        categoryLabel: "Energy",
        title: "Calories / Energy",
        valueText: energy.text,
        detailText: energy.subText,
        tone: energy.tone,
      },
    },
    {
      key: "added_sugars",
      insight: {
        id: "added_sugars",
        categoryLabel: "Sugars",
        title: "Added sugars",
        valueText:
          addedSugars.text === "Information unavailable" &&
          scoringSummary.sugarBasis === "bounded_total_sugars_interval"
            ? "Estimated from sugars"
            : addedSugars.text,
        detailText:
          scoringSummary.sugarBasis === "bounded_total_sugars_interval"
            ? "Total sugars used to estimate range"
            : addedSugars.subText,
        tone:
          scoringSummary.sugarBasis === "bounded_total_sugars_interval"
            ? "warning"
            : addedSugars.tone,
      },
    },
    {
      key: "sugars",
      insight: {
        id: "sugars",
        categoryLabel: "Sugars",
        title: "Total sugars",
        valueText: sugars.text,
        detailText: sugars.subText,
        tone: sugars.tone,
      },
    },
    {
      key: "sodium",
      insight: {
        id: "sodium",
        categoryLabel: "Minerals",
        title: "Sodium",
        valueText: sodium.text,
        detailText: sodium.subText,
        tone: sodium.tone,
      },
    },
    {
      key: "fiber",
      insight: {
        id: "fiber",
        categoryLabel: "Beneficial",
        title: "Dietary fiber",
        valueText: fiber.text,
        detailText: fiber.subText,
        tone: fiber.tone,
      },
    },
    {
      key: "saturated_fat",
      insight: {
        id: "saturated_fat",
        categoryLabel: "Lipids",
        title: "Saturated fat",
        valueText: satFat.text,
        detailText: satFat.subText,
        tone: satFat.tone,
      },
    },
    {
      key: "ingredients",
      insight: {
        id: "ingredients",
        categoryLabel: "Culinary",
        title: "Ingredients list",
        valueText: ingredientText,
        detailText: ingredientDetail,
        tone: ingredientTone,
      },
    },
    {
      key: "allergens",
      insight: {
        id: "allergens",
        categoryLabel: "Safety",
        title: "Allergens & traces",
        valueText: allergenText,
        detailText: allergenDetail,
        tone: allergenTone,
      },
    },
    {
      key: "carbs_fat_balance",
      insight: {
        id: "carbs_fat_balance",
        categoryLabel: "Culinary profile",
        title: "Carbohydrates",
        valueText: carbs.text,
        detailText: carbs.subText,
        tone: carbs.tone,
      },
    },
    {
      key: "origin",
      insight: {
        id: "origin",
        categoryLabel: "Source",
        title: "Where it comes from",
        valueText: "Open Food Facts",
        detailText:
          product.identity.countries_tags.length > 0
            ? `Sold in: ${product.identity.countries_tags.slice(0, 2).map(formatCountryTag).join(", ")}`
            : "Community food listing",
        tone: provenance.freshnessWarning ? "warning" : "normal",
      },
    },
    {
      key: "sweeteners_alerts",
      insight: {
        id: "sweeteners_alerts",
        categoryLabel: "Beverage & additives",
        title: "Sweeteners & alerts",
        valueText: hasNnsSignal
          ? "Non-nutritive sweeteners"
          : hasQualityAlerts
            ? `${product.data_quality.errors.length + product.data_quality.warnings.length} label alert(s)`
            : "No sweetener alerts",
        detailText: isNnsWithheld
          ? "Artificially sweetened drinks are kept unrated."
          : hasNnsPenalty
            ? "Contains non-nutritive sweeteners (factored into nutrition score)."
            : hasQualityAlerts
              ? "Review the label alerts and ingredients below."
              : "Check the pack for caffeine or sweeteners.",
        tone: hasNnsSignal || hasQualityAlerts ? "warning" : "normal",
      },
    },
    ...(caffeine.text !== "Information unavailable"
      ? [
          {
            key: "caffeine",
            insight: {
              id: "caffeine",
              categoryLabel: "Stimulants",
              title: "Caffeine",
              valueText: caffeine.text,
              detailText: caffeine.subText,
              tone: caffeine.tone,
            },
          },
        ]
      : []),
    ...(cholesterol.text !== "Information unavailable"
      ? [
          {
            key: "cholesterol",
            insight: {
              id: "cholesterol",
              categoryLabel: "Lipids",
              title: "Cholesterol",
              valueText: cholesterol.text,
              detailText: cholesterol.subText,
              tone: cholesterol.tone,
            },
          },
        ]
      : []),
    {
      key: "serving_energy",
      insight: {
        id: "serving_energy",
        categoryLabel: "Portion check",
        title: product.identity.serving_size_text
          ? `Serving (${product.identity.serving_size_text})`
          : "Per-serving check",
        valueText: servingEnergy.text,
        detailText: servingAvailable
          ? servingEnergy.subText
          : `No serving size listed · ${servingEnergy.subText}`,
        tone: servingEnergy.tone,
      },
    },
  ];

  const activeInterests: readonly (UserInterestId | "balanced")[] =
    preferences.interests.length > 0 ? preferences.interests : ["balanced"];

  const scored = candidatePool.map((item, originalIndex) => {
    let bestWeight = 0;
    let bestInterest: UserInterestId | "balanced" = activeInterests[0];
    for (const interest of activeInterests) {
      const weight = INTEREST_METRIC_WEIGHTS[interest][item.key] ?? 0;
      if (weight > bestWeight) {
        bestWeight = weight;
        bestInterest = interest;
      }
    }
    return {
      originalIndex,
      bestWeight,
      result: {
        ...item.insight,
        matchedInterest: bestInterest,
      } satisfies PersonalizedInsight,
    };
  });

  scored.sort((a, b) => {
    if (b.bestWeight !== a.bestWeight) {
      return b.bestWeight - a.bestWeight;
    }
    return a.originalIndex - b.originalIndex;
  });

  return scored.slice(0, 4).map((entry) => entry.result);
}

export function getInterestLabel(interest: UserInterestId | "balanced"): string {
  if (interest === "balanced") {
    return "Balanced default";
  }
  return INTEREST_OPTIONS.find((o) => o.id === interest)?.shortLabel ?? interest;
}
