import { useCallback, useEffect, useMemo, useState } from "react";
import {
  ActivityIndicator,
  Image,
  Pressable,
  ScrollView,
  StyleSheet,
  Text,
  View,
} from "react-native";
import { useLocalSearchParams, useRouter } from "expo-router";
import { SafeAreaView } from "react-native-safe-area-context";
import AlertTriangle from "lucide-react-native/icons/alert-triangle";
import CheckCircle2 from "lucide-react-native/icons/check-circle-2";
import ChevronDown from "lucide-react-native/icons/chevron-down";
import ChevronUp from "lucide-react-native/icons/chevron-up";
import Database from "lucide-react-native/icons/database";
import Package from "lucide-react-native/icons/package";
import RefreshCw from "lucide-react-native/icons/refresh-cw";
import ShieldAlert from "lucide-react-native/icons/shield-alert";

import { ConsumerWarningsCard } from "../../src/components/ConsumerWarningsCard";
import { NutritionScoreGauge } from "../../src/components/NutritionScoreGauge";
import { PersonalizedInsightsCard } from "../../src/components/PersonalizedInsightsCard";
import { useAppState } from "../../src/context/AppStateContext";
import { fetchProductByBarcode } from "../../src/lib/api";
import {
  formatAllergensSummary,
  formatCategoryTagsForDisplay,
  formatDataQualitySummary,
  formatDisplayDecimal,
  formatIngredients,
  formatProvenanceSummary,
  formatScoringSummary,
} from "../../src/lib/formatters";
import { buildPersonalizedInsights } from "../../src/lib/personalization";
import {
  buildGaugeDisplayModel,
  buildNutritionBasisSections,
  buildOptionalNutritionHighlights,
  buildScoreInterpretation,
  formatCacheStatusLabel,
  formatIsoTimestamp,
  formatSourceStatusLabel,
  getProductErrorPresentation,
} from "../../src/lib/product-view";
import type { ProductLookupResult } from "../../src/lib/types";
import { isSafeHttpUrl } from "../../src/lib/urls";
import { buildConsumerWarnings, buildPositiveHighlights } from "../../src/lib/warnings";

export default function ProductDetailScreen() {
  const { barcode } = useLocalSearchParams<{ barcode: string }>();
  const router = useRouter();
  const { hydrated, preferences, recordScan, apiUrlOverride, colors } = useAppState();

  const barcodeStr = typeof barcode === "string" ? barcode : "";
  const [loading, setLoading] = useState(true);
  const [result, setResult] = useState<ProductLookupResult | null>(null);
  const [usingFallbackImage, setUsingFallbackImage] = useState(false);
  const [imageFailed, setImageFailed] = useState(false);

  const [showFullNutrition, setShowFullNutrition] = useState(false);
  const [showFullIngredients, setShowFullIngredients] = useState(false);
  const [showTechnicalDiagnostics, setShowTechnicalDiagnostics] = useState(false);

  const loadProduct = useCallback(async () => {
    if (!hydrated || !barcodeStr) return;
    setLoading(true);
    setUsingFallbackImage(false);
    setImageFailed(false);
    const res = await fetchProductByBarcode(barcodeStr, {
      baseUrl: apiUrlOverride ?? undefined,
    });
    setResult(res);
    setLoading(false);

    if (res.ok) {
      setShowFullNutrition(!res.product.scoring?.scoreable);
      const scoringSummary = formatScoringSummary(res.product.scoring);
      await recordScan({
        barcode: res.product.barcode,
        name: res.product.identity.name ?? `Product ${res.product.barcode}`,
        brand: res.product.identity.brand,
        grade: scoringSummary.grade ?? scoringSummary.gradeMin ?? null,
        score: scoringSummary.score ?? scoringSummary.scoreMin ?? null,
        scoreable: res.product.scoring?.scoreable ?? null,
        scannedAt: new Date().toISOString(),
      });
    }
  }, [apiUrlOverride, barcodeStr, hydrated, recordScan]);

  useEffect(() => {
    void loadProduct();
  }, [loadProduct]);

  const product = result?.ok ? result.product : null;
  const derived = useMemo(() => {
    if (!product) {
      return null;
    }
    const scoringSummary = formatScoringSummary(product.scoring);
    const gaugeModel = buildGaugeDisplayModel(scoringSummary);
    const interpretation = buildScoreInterpretation(scoringSummary);
    const nutritionSections = buildNutritionBasisSections(product.nutrition);
    const positiveHighlights = buildPositiveHighlights(product);
    const consumerWarnings = buildConsumerWarnings(product);
    const allergens = formatAllergensSummary(product.allergens);
    const ingredients = formatIngredients(product.ingredients);
    const dataQuality = formatDataQualitySummary(product.data_quality);
    const provenance = formatProvenanceSummary(product.provenance);
    const topInsights = buildPersonalizedInsights(
      product,
      scoringSummary,
      preferences
    );
    const optionalHighlights = buildOptionalNutritionHighlights(
      product.nutrition,
      scoringSummary
    );
    const categoryTags = formatCategoryTagsForDisplay(
      product.identity.categories_tags
    );
    const needsReview =
      dataQuality.errors.length > 0 ||
      provenance.freshnessWarning ||
      product.nutrition.facts.some(
        (f) => f.data_state === "conflicting" || f.data_state === "invalid"
      );
    const mayBeIncomplete = product.nutrition.missing_fields.length > 0;
    return {
      scoringSummary,
      gaugeModel,
      interpretation,
      nutritionSections,
      positiveHighlights,
      consumerWarnings,
      allergens,
      ingredients,
      dataQuality,
      provenance,
      topInsights,
      optionalHighlights,
      categoryTags,
      needsReview,
      mayBeIncomplete,
    };
  }, [product, preferences]);

  if (loading) {
    return (
      <SafeAreaView
        edges={["bottom"]}
        style={[styles.centerSafe, { backgroundColor: colors.background }]}
      >
        <ActivityIndicator size="large" color={colors.primary} />
        <Text style={[styles.loadingTitle, { color: colors.foreground }]}>
          Looking up barcode {barcodeStr}...
        </Text>
        <Text style={[styles.loadingSub, { color: colors.mutedForeground }]}>
          Checking rating out of 10, label warnings, ingredients, and allergens.
        </Text>
      </SafeAreaView>
    );
  }

  if (!result || !result.ok) {
    const err = result
      ? getProductErrorPresentation(result)
      : {
          title: "Product unavailable",
          description: "No lookup response was available.",
          guidance: "Please try again.",
          httpStatusLabel: "Error",
          canRetry: true,
        };
    return (
      <SafeAreaView
        edges={["bottom"]}
        style={[styles.centerSafe, { backgroundColor: colors.background }]}
      >
        <View
          style={[
            styles.errorCard,
            { backgroundColor: colors.surface, borderColor: colors.border },
          ]}
        >
          <View
            style={[
              styles.errorBadge,
              { backgroundColor: colors.warningBg, borderColor: colors.warningBorder },
            ]}
          >
            <AlertTriangle size={16} color={colors.warningFg} />
            <Text style={[styles.errorBadgeText, { color: colors.warningFg }]}>
              {err.httpStatusLabel}
            </Text>
          </View>
          <Text style={[styles.errorTitle, { color: colors.foreground }]}>
            {err.title}
          </Text>
          <Text style={[styles.errorBody, { color: colors.mutedForeground }]}>
            {err.description}
          </Text>
          <Text style={[styles.errorGuidance, { color: colors.foreground }]}>
            {err.guidance}
          </Text>
          <View style={styles.errorActions}>
            {err.canRetry ? (
              <Pressable
                onPress={() => void loadProduct()}
                style={[styles.retryBtn, { backgroundColor: colors.primary }]}
              >
                <RefreshCw size={15} color={colors.primaryForeground} />
                <Text
                  style={[styles.retryBtnText, { color: colors.primaryForeground }]}
                >
                  Try Again
                </Text>
              </Pressable>
            ) : null}
            <Pressable
              onPress={() => router.back()}
              style={[
                styles.backBtn,
                { backgroundColor: colors.surfaceSubtle, borderColor: colors.border },
              ]}
            >
              <Text style={[styles.backBtnText, { color: colors.foreground }]}>
                Go Back
              </Text>
            </Pressable>
          </View>
        </View>
      </SafeAreaView>
    );
  }

  if (!product || !derived) {
    return null;
  }

  const {
    scoringSummary,
    gaugeModel,
    interpretation,
    nutritionSections,
    positiveHighlights,
    consumerWarnings,
    allergens,
    ingredients,
    dataQuality,
    provenance,
    topInsights,
    optionalHighlights,
    categoryTags,
    needsReview,
    mayBeIncomplete,
  } = derived;

  const primaryImageUrl = isSafeHttpUrl(product.identity.image_url)
    ? product.identity.image_url
    : null;
  const fallbackThumbUrl =
    isSafeHttpUrl(product.identity.image_thumb_url) &&
    product.identity.image_thumb_url !== primaryImageUrl
      ? product.identity.image_thumb_url
      : null;
  const safeImageUrl = imageFailed
    ? null
    : usingFallbackImage
      ? fallbackThumbUrl
      : primaryImageUrl ?? fallbackThumbUrl;

  return (
    <SafeAreaView
      edges={["bottom"]}
      style={[styles.safe, { backgroundColor: colors.background }]}
    >
      <ScrollView
        contentContainerStyle={styles.content}
        showsVerticalScrollIndicator={false}
      >
        {/* 1. Product Identity + 0–10 Rating Verdict */}
        <View
          style={[
            styles.card,
            { backgroundColor: colors.surface, borderColor: colors.border },
          ]}
        >
          <View style={styles.identityRow}>
            {safeImageUrl ? (
              <Image
                source={{ uri: safeImageUrl }}
                style={[
                  styles.productThumb,
                  { backgroundColor: colors.surfaceSubtle, borderColor: colors.border },
                ]}
                resizeMode="contain"
                onError={() => {
                  if (
                    !usingFallbackImage &&
                    fallbackThumbUrl &&
                    safeImageUrl === primaryImageUrl
                  ) {
                    setUsingFallbackImage(true);
                    return;
                  }
                  setImageFailed(true);
                }}
              />
            ) : (
              <View
                style={[
                  styles.productThumbPlaceholder,
                  { backgroundColor: colors.surfaceSubtle, borderColor: colors.border },
                ]}
              >
                <Package size={28} color={colors.mutedForeground} />
              </View>
            )}
            <View style={styles.identityCopy}>
              {product.identity.brand ? (
                <Text style={[styles.brandText, { color: colors.primary }]}>
                  {product.identity.brand}
                </Text>
              ) : null}
              <Text style={[styles.productName, { color: colors.foreground }]}>
                {product.identity.name ?? "Unnamed packaged food"}
              </Text>
              <Text style={[styles.metaLine, { color: colors.mutedForeground }]}>
                {product.barcode}
                {product.identity.quantity_text
                  ? ` · ${product.identity.quantity_text}`
                  : ""}
              </Text>
              {categoryTags.length > 0 ? (
                <View style={[styles.coveragePillRow, { justifyContent: "flex-start", marginTop: 4 }]}>
                  {categoryTags.map((cat) => (
                    <View
                      key={cat}
                      style={[
                        styles.provisionalBadge,
                        { backgroundColor: colors.surfaceSubtle, borderColor: colors.border },
                      ]}
                    >
                      <Text style={[styles.provisionalBadgeText, { color: colors.foreground }]}>
                        {cat}
                      </Text>
                    </View>
                  ))}
                </View>
              ) : null}
            </View>
          </View>

          <NutritionScoreGauge model={gaugeModel} />

          {scoringSummary.status !== "unavailable" ? (
            <View style={styles.coveragePillRow}>
              <View
                style={[
                  styles.provisionalBadge,
                  {
                    backgroundColor:
                      scoringSummary.scoreabilityTier === "partial"
                        ? colors.warningBg
                        : scoringSummary.scoreabilityTier === "reliable"
                          ? colors.successBg
                          : colors.surfaceSubtle,
                    borderColor:
                      scoringSummary.scoreabilityTier === "partial"
                        ? colors.warningBorder
                        : scoringSummary.scoreabilityTier === "reliable"
                          ? colors.successBorder
                          : colors.border,
                  },
                ]}
              >
                <Text
                  style={[
                    styles.provisionalBadgeText,
                    {
                      color:
                        scoringSummary.scoreabilityTier === "partial"
                          ? colors.warningFg
                          : scoringSummary.scoreabilityTier === "reliable"
                            ? colors.successFg
                            : colors.mutedForeground,
                    },
                  ]}
                >
                  {scoringSummary.scoreabilityLabel}
                </Text>
              </View>
              {scoringSummary.coverageBadgeLabel ? (
                <View
                  style={[
                    styles.provisionalBadge,
                    {
                      backgroundColor:
                        scoringSummary.isPartialData || scoringSummary.usesProxyData
                          ? colors.warningBg
                          : colors.surfaceSubtle,
                      borderColor:
                        scoringSummary.isPartialData || scoringSummary.usesProxyData
                          ? colors.warningBorder
                          : colors.border,
                    },
                  ]}
                >
                  <Text
                    style={[
                      styles.provisionalBadgeText,
                      {
                        color:
                          scoringSummary.isPartialData || scoringSummary.usesProxyData
                            ? colors.warningFg
                            : colors.foreground,
                      },
                    ]}
                  >
                    {scoringSummary.coverageBadgeLabel}
                  </Text>
                </View>
              ) : null}
              {scoringSummary.rangeHeadline ? (
                <View
                  style={[
                    styles.provisionalBadge,
                    {
                      backgroundColor: colors.surfaceSubtle,
                      borderColor: colors.border,
                    },
                  ]}
                >
                  <Text
                    style={[
                      styles.provisionalBadgeText,
                      { color: colors.foreground },
                    ]}
                  >
                    Est. range {scoringSummary.rangeHeadline}
                  </Text>
                </View>
              ) : null}
              {scoringSummary.policyCapBadgeLabel ? (
                <View
                  style={[
                    styles.provisionalBadge,
                    {
                      backgroundColor: colors.warningBg,
                      borderColor: colors.warningBorder,
                    },
                  ]}
                >
                  <Text
                    style={[
                      styles.provisionalBadgeText,
                      { color: colors.warningFg },
                    ]}
                  >
                    {scoringSummary.policyCapBadgeLabel}
                  </Text>
                </View>
              ) : null}
            </View>
          ) : null}

          <View
            style={[
              styles.interpretationBox,
              { backgroundColor: colors.surfaceSubtle, borderColor: colors.border },
            ]}
          >
            <Text style={[styles.interpHeadline, { color: colors.foreground }]}>
              {interpretation.headline}
            </Text>
            <Text style={[styles.interpBody, { color: colors.mutedForeground }]}>
              {interpretation.body}
            </Text>
            {scoringSummary.isAiAssisted &&
            scoringSummary.aiEvaluationDisclosure ? (
              <Text
                style={[
                  styles.provisionalNote,
                  { color: colors.mutedForeground, marginTop: 4 },
                ]}
              >
                {scoringSummary.aiEvaluationDisclosure}
              </Text>
            ) : null}
          </View>

          <Text style={[styles.provisionalNote, { color: colors.mutedForeground }]}>
            General food guide only — not medical advice or an official pack label.
          </Text>
        </View>

        {/* 2. Positives & What to Watch Out For */}
        <View
          style={[
            styles.card,
            { backgroundColor: colors.surface, borderColor: colors.border },
          ]}
        >
          {positiveHighlights.length > 0 ? (
            <View style={{ gap: 8 }}>
              <Text style={[styles.sectionTitle, { color: colors.foreground }]}>
                What&apos;s Good About It
              </Text>
              {positiveHighlights.map((item) => (
                <View
                  key={item.id}
                  style={[
                    styles.positiveRow,
                    {
                      backgroundColor: colors.successBg,
                      borderColor: colors.successBorder,
                    },
                  ]}
                >
                  <CheckCircle2 size={16} color={colors.successFg} style={{ marginTop: 2 }} />
                  <View style={{ flex: 1, gap: 2 }}>
                    <Text style={[styles.positiveTitle, { color: colors.foreground }]}>
                      {item.title}
                    </Text>
                    <Text style={[styles.positiveDetail, { color: colors.mutedForeground }]}>
                      {item.detail}
                    </Text>
                  </View>
                </View>
              ))}
            </View>
          ) : null}

          <Text style={[styles.sectionTitle, { color: colors.foreground }]}>
            What to Watch Out For
          </Text>
          <ConsumerWarningsCard warnings={consumerWarnings} />
        </View>

        {/* 3. Top Personalized Highlights + Expandable Nutrition Overview */}
        <PersonalizedInsightsCard insights={topInsights} />

        {optionalHighlights.length > 0 ? (
          <View
            style={[
              styles.card,
              { backgroundColor: colors.surface, borderColor: colors.border },
            ]}
          >
            <Text style={[styles.sectionTitle, { color: colors.foreground }]}>
              Additional nutrition details
            </Text>
            <View style={styles.highlightGrid}>
              {optionalHighlights.map((tile) => (
                <View
                  key={tile.nutrientKey}
                  style={[
                    styles.highlightTile,
                    {
                      backgroundColor:
                        tile.tone === "warning" ? colors.warningBg : colors.surfaceSubtle,
                      borderColor:
                        tile.tone === "warning" ? colors.warningBorder : colors.border,
                    },
                  ]}
                >
                  <Text
                    style={[
                      styles.highlightLabel,
                      { color: colors.mutedForeground },
                    ]}
                  >
                    {tile.label}
                  </Text>
                  <Text
                    style={[
                      styles.highlightVal,
                      {
                        color:
                          tile.tone === "warning"
                            ? colors.warningFg
                            : colors.foreground,
                      },
                    ]}
                  >
                    {tile.valueText}
                  </Text>
                  {tile.detailText ? (
                    <Text
                      style={[
                        styles.nutritionOrigin,
                        { color: colors.mutedForeground },
                      ]}
                    >
                      {tile.detailText}
                    </Text>
                  ) : null}
                </View>
              ))}
            </View>
          </View>
        ) : null}

        <View
          style={[
            styles.card,
            { backgroundColor: colors.surface, borderColor: colors.border },
          ]}
        >
          <Pressable
            onPress={() => setShowFullNutrition((v) => !v)}
            style={[
              styles.expandBtn,
              { backgroundColor: colors.surfaceSubtle, borderColor: colors.border },
            ]}
          >
            <Text style={[styles.expandBtnText, { color: colors.primary }]}>
              {showFullNutrition
                ? "Hide nutrition overview"
                : "View nutrition overview"}
            </Text>
            {showFullNutrition ? (
              <ChevronUp size={16} color={colors.primary} />
            ) : (
              <ChevronDown size={16} color={colors.primary} />
            )}
          </Pressable>

          {showFullNutrition ? (
            <View style={styles.expandedSection}>
              {nutritionSections.map((section) => (
                <View key={section.basis} style={styles.nutritionList}>
                  <Text style={[styles.subBasisTitle, { color: colors.foreground }]}>
                    {section.basisLabel}
                  </Text>
                  {section.rows.map((row) => (
                    <View
                      key={`${section.basis}-${row.nutrientKey}`}
                      style={[styles.nutritionRow, { borderBottomColor: colors.border }]}
                    >
                      <View style={styles.nutritionLeft}>
                        <Text
                          style={[styles.nutritionLabel, { color: colors.foreground }]}
                        >
                          {row.label}
                        </Text>
                        {row.issueLabel ? (
                          <Text
                            style={[
                              styles.nutritionOrigin,
                              { color: colors.warningFg },
                            ]}
                          >
                            {row.issueLabel}
                          </Text>
                        ) : row.isZero ? (
                          <Text
                            style={[
                              styles.nutritionOrigin,
                              { color: colors.mutedForeground },
                            ]}
                          >
                            Declared 0
                          </Text>
                        ) : null}
                      </View>
                      <Text
                        style={[
                          styles.nutritionValue,
                          {
                            color:
                              row.isConflicting || row.isInvalid
                                ? colors.dangerFg
                                : row.isAvailable
                                  ? colors.foreground
                                  : colors.mutedForeground,
                          },
                        ]}
                      >
                        {row.isAvailable && row.value !== null
                          ? `${formatDisplayDecimal(row.value) ?? row.value}${
                              row.unit ? ` ${row.unit}` : ""
                            }`
                          : row.consumerUnavailableLabel ?? "Information unavailable"}
                      </Text>
                    </View>
                  ))}
                </View>
              ))}
            </View>
          ) : null}
        </View>

        {/* 4. Ingredients & Allergens */}
        <View
          style={[
            styles.card,
            { backgroundColor: colors.surface, borderColor: colors.border },
          ]}
        >
          <Text style={[styles.sectionTitle, { color: colors.foreground }]}>
            Ingredients &amp; Allergens
          </Text>
          {ingredients.length === 0 ? (
            <Text style={[styles.mutedBody, { color: colors.mutedForeground }]}>
              Ingredient details aren&apos;t available for this product yet.
            </Text>
          ) : (
            ingredients.map((stmt, idx) => (
              <View key={`${stmt.language}-${idx}`} style={styles.ingredientBlock}>
                {stmt.rawText ? (
                  <Text
                    style={[styles.rawIngredientText, { color: colors.foreground }]}
                  >
                    {stmt.rawText}
                  </Text>
                ) : (
                  <Text
                    style={[styles.mutedBody, { color: colors.mutedForeground }]}
                  >
                    Ingredient details unavailable.
                  </Text>
                )}

                {stmt.hasStructuredTree && stmt.nodes.length > 0 ? (
                  <>
                    <Pressable
                      onPress={() => setShowFullIngredients((v) => !v)}
                      style={[
                        styles.expandBtn,
                        {
                          backgroundColor: colors.surfaceSubtle,
                          borderColor: colors.border,
                        },
                      ]}
                    >
                      <Text style={[styles.expandBtnText, { color: colors.primary }]}>
                        {showFullIngredients
                          ? "Hide ingredient breakdown"
                          : `View ingredient breakdown (${stmt.nodes.length} items)`}
                      </Text>
                      {showFullIngredients ? (
                        <ChevronUp size={16} color={colors.primary} />
                      ) : (
                        <ChevronDown size={16} color={colors.primary} />
                      )}
                    </Pressable>
                    {showFullIngredients ? (
                      <View style={styles.treeBox}>
                        {stmt.nodes.map((node) => (
                          <Text
                            key={`${node.position}-${node.text ?? node.id}`}
                            style={[styles.treeLine, { color: colors.mutedForeground }]}
                          >
                            • {node.text ?? node.id ?? "Ingredient item"}
                            {node.percent ? ` (${node.percent}%)` : ""}
                          </Text>
                        ))}
                      </View>
                    ) : null}
                  </>
                ) : null}
              </View>
            ))
          )}

          {allergens.conflicts.length > 0 ? (
            <View
              style={[
                styles.alertBox,
                {
                  backgroundColor: colors.dangerBg,
                  borderColor: colors.dangerBorder,
                },
              ]}
            >
              <ShieldAlert size={16} color={colors.dangerFg} />
              <View style={styles.alertCopy}>
                <Text style={[styles.alertTitle, { color: colors.dangerFg }]}>
                  Conflicting Allergen Info
                </Text>
                {allergens.conflicts.map((conflict) => (
                  <Text
                    key={conflict.allergenTag}
                    style={[styles.alertBody, { color: colors.dangerFg }]}
                  >
                    {conflict.allergenName}: {conflict.statusLabels.join(" vs. ")}
                  </Text>
                ))}
              </View>
            </View>
          ) : null}

          {allergens.contains.length > 0 ? (
            <View style={styles.allergenGroup}>
              <Text style={[styles.allergenHeading, { color: colors.dangerFg }]}>
                Contains
              </Text>
              <View style={styles.chipWrap}>
                {allergens.contains.map((item) => (
                  <View
                    key={`${item.allergenTag}-${item.source}`}
                    style={[
                      styles.allergenChip,
                      {
                        backgroundColor: colors.dangerBg,
                        borderColor: colors.dangerBorder,
                      },
                    ]}
                  >
                    <Text
                      style={[styles.allergenChipText, { color: colors.dangerFg }]}
                    >
                      {item.allergenName}
                      {item.source === "inferred" ? " (From ingredients)" : ""}
                    </Text>
                  </View>
                ))}
              </View>
            </View>
          ) : null}

          {allergens.mayContain.length > 0 ? (
            <View style={styles.allergenGroup}>
              <Text style={[styles.allergenHeading, { color: colors.warningFg }]}>
                May contain traces
              </Text>
              <View style={styles.chipWrap}>
                {allergens.mayContain.map((item) => (
                  <View
                    key={`${item.allergenTag}-${item.source}`}
                    style={[
                      styles.allergenChip,
                      {
                        backgroundColor: colors.warningBg,
                        borderColor: colors.warningBorder,
                      },
                    ]}
                  >
                    <Text
                      style={[styles.allergenChipText, { color: colors.warningFg }]}
                    >
                      {item.allergenName}
                      {item.source === "inferred" ? " (From ingredients)" : ""}
                    </Text>
                  </View>
                ))}
              </View>
            </View>
          ) : null}

          {allergens.contains.length === 0 &&
          allergens.mayContain.length === 0 &&
          allergens.hasAnyUnknown ? (
            <Text style={[styles.mutedBody, { color: colors.mutedForeground }]}>
              Allergen details may be incomplete — always check the physical
              package label before eating.
            </Text>
          ) : null}
        </View>

        {/* 5. Where This Information Comes From */}
        <View
          style={[
            styles.card,
            { backgroundColor: colors.surface, borderColor: colors.border },
          ]}
        >
          <View style={styles.iconTitleRow}>
            <Database size={16} color={colors.primary} />
            <Text style={[styles.sectionTitle, { color: colors.foreground }]}>
              Where this information comes from
            </Text>
          </View>
          <Text style={[styles.mutedBody, { color: colors.foreground }]}>
            Community-reported details from Open Food Facts.
          </Text>
          <Text style={[styles.mutedBody, { color: colors.mutedForeground }]}>
            {needsReview
              ? "Some details need checking against the physical package."
              : mayBeIncomplete
                ? "Some nutrition details are unavailable."
                : "Always check the physical package label before relying on dietary claims."}
          </Text>

          <Pressable
            onPress={() => setShowTechnicalDiagnostics((v) => !v)}
            style={[
              styles.expandBtn,
              { backgroundColor: colors.surfaceSubtle, borderColor: colors.border },
            ]}
          >
            <Text style={[styles.expandBtnText, { color: colors.primary }]}>
              {showTechnicalDiagnostics
                ? "Hide technical details"
                : "View technical details"}
            </Text>
            {showTechnicalDiagnostics ? (
              <ChevronUp size={16} color={colors.primary} />
            ) : (
              <ChevronDown size={16} color={colors.primary} />
            )}
          </Pressable>

          {showTechnicalDiagnostics ? (
            <View style={styles.diagBox}>
              <Text style={[styles.diagLine, { color: colors.mutedForeground }]}>
                Source: {provenance.sourceName} ({provenance.sourceApiVersion}) · ID{" "}
                {provenance.sourceProductId}
              </Text>
              <Text style={[styles.diagLine, { color: colors.mutedForeground }]}>
                Cache: {formatCacheStatusLabel(provenance.cacheStatus)} · Record:{" "}
                {formatSourceStatusLabel(provenance.sourceStatus)}
              </Text>
              <Text style={[styles.diagLine, { color: colors.mutedForeground }]}>
                Retrieved: {formatIsoTimestamp(provenance.retrievedAt) ?? provenance.retrievedAt}
              </Text>
              <Text style={[styles.diagLine, { color: colors.mutedForeground }]}>
                Completeness: {dataQuality.sourceCompletenessPercentLabel ?? "Not reported"}
              </Text>
              {scoringSummary.engineLabel ? (
                <Text style={[styles.diagLine, { color: colors.mutedForeground }]}>
                  Engine: {scoringSummary.engineLabel}
                </Text>
              ) : null}
              {scoringSummary.profileLabel ? (
                <Text style={[styles.diagLine, { color: colors.mutedForeground }]}>
                  Category profile: {scoringSummary.profileLabel}
                </Text>
              ) : null}
              {scoringSummary.engineLabel ? (
                <Text style={[styles.diagLine, { color: colors.mutedForeground }]}>
                  Evaluation pathway:{" "}
                  {scoringSummary.isAiAssisted
                    ? "AI-assisted category recovery (deterministic nutrition scoring)"
                    : "Deterministic"}
                </Text>
              ) : null}
              {scoringSummary.isAiAssisted && scoringSummary.aiMethodologyVersion ? (
                <Text style={[styles.diagLine, { color: colors.mutedForeground }]}>
                  AI methodology: {scoringSummary.aiMethodologyVersion}
                </Text>
              ) : null}
              {scoringSummary.isAiAssisted &&
              scoringSummary.categoryResolutionExplanation ? (
                <Text style={[styles.diagLine, { color: colors.mutedForeground }]}>
                  Category resolution:{" "}
                  {scoringSummary.categoryResolutionExplanation}
                </Text>
              ) : null}
              {scoringSummary.isAiAssisted &&
              scoringSummary.categoryEvidenceCitations.length > 0 ? (
                <>
                  <Text style={[styles.diagLine, { color: colors.foreground, fontWeight: "600" }]}>
                    Verified metadata evidence:
                  </Text>
                  {scoringSummary.categoryEvidenceCitations.map((citation, idx) => (
                    <Text
                      key={`${citation.field}-${idx}`}
                      style={[styles.diagLine, { color: colors.mutedForeground }]}
                    >
                      • {citation.fieldLabel}: &ldquo;{citation.quote}&rdquo;
                    </Text>
                  ))}
                </>
              ) : null}
              {interpretation.withholdingCode ? (
                <Text style={[styles.diagLine, { color: colors.mutedForeground }]}>
                  Withholding code: {interpretation.withholdingCode}
                </Text>
              ) : null}
              <Text style={[styles.diagLine, { color: colors.mutedForeground }]}>
                {provenance.attribution}
              </Text>
            </View>
          ) : null}
        </View>
      </ScrollView>
    </SafeAreaView>
  );
}

const styles = StyleSheet.create({
  safe: { flex: 1 },
  centerSafe: {
    flex: 1,
    alignItems: "center",
    justifyContent: "center",
    padding: 20,
    gap: 10,
  },
  content: { padding: 16, paddingBottom: 36, gap: 14 },
  loadingTitle: { fontSize: 16, fontWeight: "700", marginTop: 8 },
  loadingSub: { fontSize: 13, textAlign: "center" },
  errorCard: {
    width: "100%",
    borderRadius: 18,
    borderWidth: 1,
    padding: 20,
    gap: 10,
  },
  errorBadge: {
    flexDirection: "row",
    alignItems: "center",
    alignSelf: "flex-start",
    gap: 6,
    borderRadius: 999,
    borderWidth: 1,
    paddingHorizontal: 10,
    paddingVertical: 4,
  },
  errorBadgeText: { fontSize: 12, fontWeight: "700" },
  errorTitle: { fontSize: 19, fontWeight: "800" },
  errorBody: { fontSize: 13, lineHeight: 19 },
  errorGuidance: { fontSize: 13, fontWeight: "600" },
  errorActions: { flexDirection: "row", gap: 10, marginTop: 6 },
  retryBtn: {
    flex: 1,
    flexDirection: "row",
    alignItems: "center",
    justifyContent: "center",
    gap: 6,
    borderRadius: 12,
    paddingVertical: 12,
  },
  retryBtnText: { fontSize: 14, fontWeight: "700" },
  backBtn: {
    flex: 1,
    borderRadius: 12,
    borderWidth: 1,
    paddingVertical: 12,
    alignItems: "center",
    justifyContent: "center",
  },
  backBtnText: { fontSize: 14, fontWeight: "700" },
  card: { borderRadius: 18, borderWidth: 1, padding: 16, gap: 12 },
  identityRow: { flexDirection: "row", gap: 14, alignItems: "center" },
  productThumb: {
    width: 84,
    height: 84,
    borderRadius: 14,
    borderWidth: 1,
  },
  productThumbPlaceholder: {
    width: 84,
    height: 84,
    borderRadius: 14,
    borderWidth: 1,
    alignItems: "center",
    justifyContent: "center",
  },
  identityCopy: { flex: 1, gap: 3 },
  brandText: { fontSize: 12, fontWeight: "800", textTransform: "uppercase" },
  productName: { fontSize: 18, fontWeight: "800", lineHeight: 23 },
  metaLine: { fontSize: 12 },
  sectionHeader: {
    flexDirection: "row",
    alignItems: "center",
    justifyContent: "space-between",
  },
  iconTitleRow: { flexDirection: "row", alignItems: "center", gap: 7 },
  sectionTitle: { fontSize: 15, fontWeight: "700" },
  basisLabel: { fontSize: 12, fontWeight: "700" },
  provisionalBadge: {
    borderRadius: 999,
    borderWidth: 1,
    paddingHorizontal: 9,
    paddingVertical: 3,
  },
  provisionalBadgeText: { fontSize: 11, fontWeight: "700" },
  coveragePillRow: {
    flexDirection: "row",
    flexWrap: "wrap",
    justifyContent: "center",
    gap: 6,
  },
  interpretationBox: {
    borderRadius: 12,
    borderWidth: 1,
    padding: 12,
    gap: 4,
  },
  interpHeadline: { fontSize: 14, fontWeight: "700" },
  interpBody: { fontSize: 12, lineHeight: 18 },
  provisionalNote: { fontSize: 11, lineHeight: 16 },
  highlightGrid: {
    flexDirection: "row",
    flexWrap: "wrap",
    gap: 8,
  },
  positiveRow: {
    flexDirection: "row",
    alignItems: "flex-start",
    gap: 10,
    borderRadius: 14,
    borderWidth: 1,
    paddingHorizontal: 12,
    paddingVertical: 10,
  },
  positiveTitle: { fontSize: 13, fontWeight: "700" },
  positiveDetail: { fontSize: 12, lineHeight: 17 },
  highlightTile: {
    width: "48%",
    borderRadius: 12,
    borderWidth: 1,
    padding: 10,
    gap: 2,
  },
  highlightLabel: { fontSize: 11, fontWeight: "600" },
  highlightVal: { fontSize: 14, fontWeight: "800" },
  expandBtn: {
    flexDirection: "row",
    alignItems: "center",
    justifyContent: "space-between",
    borderRadius: 12,
    borderWidth: 1,
    paddingHorizontal: 12,
    paddingVertical: 10,
  },
  expandBtnText: { fontSize: 13, fontWeight: "700" },
  expandedSection: { gap: 12, paddingTop: 4 },
  subBasisTitle: { fontSize: 13, fontWeight: "700", marginBottom: 4 },
  alertBox: {
    flexDirection: "row",
    alignItems: "flex-start",
    gap: 8,
    borderRadius: 14,
    borderWidth: 1,
    padding: 12,
  },
  alertCopy: { flex: 1, gap: 3 },
  alertTitle: { fontSize: 13, fontWeight: "700" },
  alertBody: { fontSize: 12, lineHeight: 17 },
  allergenGroup: { gap: 6 },
  allergenHeading: { fontSize: 12, fontWeight: "700" },
  chipWrap: { flexDirection: "row", flexWrap: "wrap", gap: 6 },
  allergenChip: {
    borderRadius: 999,
    borderWidth: 1,
    paddingHorizontal: 10,
    paddingVertical: 5,
  },
  allergenChipText: { fontSize: 12, fontWeight: "700" },
  mutedBody: { fontSize: 12, lineHeight: 18 },
  ingredientBlock: { gap: 8 },
  rawIngredientText: { fontSize: 13, lineHeight: 19 },
  treeBox: { gap: 4, paddingLeft: 4 },
  treeLine: { fontSize: 12, lineHeight: 17 },
  nutritionList: { gap: 8 },
  nutritionRow: {
    flexDirection: "row",
    alignItems: "center",
    justifyContent: "space-between",
    borderBottomWidth: StyleSheet.hairlineWidth,
    paddingBottom: 8,
    gap: 10,
  },
  nutritionLeft: { flex: 1, gap: 2 },
  nutritionLabel: { fontSize: 13, fontWeight: "700" },
  nutritionOrigin: { fontSize: 11 },
  nutritionValue: { fontSize: 13, fontWeight: "700" },
  diagBox: { gap: 4, paddingTop: 4 },
  diagLine: { fontSize: 11, lineHeight: 16 },
});
