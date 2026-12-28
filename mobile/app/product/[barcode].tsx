import { useCallback, useState, useEffect } from "react";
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
import {
  AlertTriangle,
  ChevronDown,
  ChevronUp,
  Database,
  Package,
  RefreshCw,
  ShieldAlert,
  ShieldCheck,
} from "lucide-react-native";

import { ConsumerWarningsCard } from "../../src/components/ConsumerWarningsCard";
import { NutritionScoreGauge } from "../../src/components/NutritionScoreGauge";
import { PersonalizedInsightsCard } from "../../src/components/PersonalizedInsightsCard";
import { useAppState } from "../../src/context/AppStateContext";
import { fetchProductByBarcode } from "../../src/lib/api";
import {
  formatAllergensSummary,
  formatDataQualitySummary,
  formatDisplayDecimal,
  formatIngredients,
  formatNutritionRow,
  formatProvenanceSummary,
  formatScoringSummary,
} from "../../src/lib/formatters";
import { buildPersonalizedInsights } from "../../src/lib/personalization";
import {
  buildGaugeDisplayModel,
  buildNutritionBasisSections,
  buildScoreInterpretation,
  formatCacheStatusLabel,
  formatIsoTimestamp,
  formatSourceStatusLabel,
  getProductErrorPresentation,
} from "../../src/lib/product-view";
import type { NutritionBasis, ProductLookupResult, ProductResponse } from "../../src/lib/types";
import { isSafeHttpUrl } from "../../src/lib/urls";
import { buildConsumerWarnings } from "../../src/lib/warnings";

function buildQuickHighlightMetrics(product: ProductResponse) {
  const basisCandidates: readonly NutritionBasis[] = ["100g", "100ml"];
  const preferred = product.scoring?.basis;
  const basis =
    preferred && product.nutrition.facts.some((f) => f.basis === preferred)
      ? preferred
      : basisCandidates.find((b) =>
          product.nutrition.facts.some((f) => f.basis === b)
        ) ?? null;

  const lookup = (key: string) => {
    if (!basis) return null;
    const raw = product.nutrition.facts.find(
      (f) => f.basis === basis && f.nutrient_key === key
    );
    return raw ? formatNutritionRow(raw) : null;
  };

  const formatCell = (label: string, key: string) => {
    const row = lookup(key);
    if (!row) return { label, value: "Not reported", isAlert: false };
    if (row.isAvailable && row.value !== null) {
      const clean = formatDisplayDecimal(row.value) ?? row.value;
      return {
        label,
        value: `${clean}${row.unit ? ` ${row.unit}` : ""}`,
        isAlert: false,
      };
    }
    if (row.isConflicting || row.isInvalid) {
      return { label, value: row.isConflicting ? "Conflicting" : "Invalid", isAlert: true };
    }
    return { label, value: row.unavailableLabel ?? "Unknown", isAlert: false };
  };

  return {
    basisLabel: basis === "100ml" ? "Per 100 ml" : basis === "100g" ? "Per 100 g" : null,
    items: [
      formatCell("Energy", "energy_kcal"),
      formatCell("Sugars", "sugars"),
      formatCell("Added sugar", "added_sugars"),
      formatCell("Saturated fat", "saturated_fat"),
      formatCell("Sodium", "sodium"),
      formatCell("Protein", "proteins"),
    ],
  };
}

export default function ProductDetailScreen() {
  const { barcode } = useLocalSearchParams<{ barcode: string }>();
  const router = useRouter();
  const { preferences, recordScan, apiUrlOverride, colors } = useAppState();

  const barcodeStr = typeof barcode === "string" ? barcode : "";
  const [loading, setLoading] = useState(true);
  const [result, setResult] = useState<ProductLookupResult | null>(null);
  const [imageFailed, setImageFailed] = useState(false);

  const [showFullNutrition, setShowFullNutrition] = useState(false);
  const [showFullIngredients, setShowFullIngredients] = useState(false);
  const [showTechnicalDiagnostics, setShowTechnicalDiagnostics] = useState(false);

  const loadProduct = useCallback(async () => {
    if (!barcodeStr) return;
    setLoading(true);
    setImageFailed(false);
    const res = await fetchProductByBarcode(barcodeStr, {
      baseUrl: apiUrlOverride ?? undefined,
    });
    setResult(res);
    setLoading(false);

    if (res.ok) {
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
  }, [apiUrlOverride, barcodeStr, recordScan]);

  useEffect(() => {
    void loadProduct();
  }, [loadProduct]);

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

  const product = result.product;
  const scoringSummary = formatScoringSummary(product.scoring);
  const gaugeModel = buildGaugeDisplayModel(scoringSummary);
  const interpretation = buildScoreInterpretation(scoringSummary);
  const nutritionSections = buildNutritionBasisSections(product.nutrition);
  const highlights = buildQuickHighlightMetrics(product);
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

  const needsReview =
    dataQuality.errors.length > 0 ||
    provenance.freshnessWarning ||
    product.nutrition.facts.some(
      (f) => f.data_state === "conflicting" || f.data_state === "invalid"
    );
  const mayBeIncomplete = product.nutrition.missing_fields.length > 0;

  const rawImageUrl =
    product.identity.image_url ?? product.identity.image_thumb_url;
  const safeImageUrl =
    !imageFailed && isSafeHttpUrl(rawImageUrl) ? rawImageUrl : null;

  return (
    <SafeAreaView
      edges={["bottom"]}
      style={[styles.safe, { backgroundColor: colors.background }]}
    >
      <ScrollView
        contentContainerStyle={styles.content}
        showsVerticalScrollIndicator={false}
      >
        {/* 1. Product Identity */}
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
                onError={() => setImageFailed(true)}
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
                Barcode {product.barcode}
                {product.identity.quantity_text
                  ? ` · ${product.identity.quantity_text}`
                  : ""}
              </Text>
            </View>
          </View>
        </View>

        {/* 2. Score out of 10 + Short Interpretation */}
        <View
          style={[
            styles.card,
            { backgroundColor: colors.surface, borderColor: colors.border },
          ]}
        >
          <View style={styles.sectionHeader}>
            <Text style={[styles.sectionTitle, { color: colors.foreground }]}>
              OWL Nutrition Score
            </Text>
            <View
              style={[
                styles.provisionalBadge,
                { backgroundColor: colors.surfaceSubtle, borderColor: colors.border },
              ]}
            >
              <Text style={[styles.provisionalBadgeText, { color: colors.mutedForeground }]}>
                0–10 scale
              </Text>
            </View>
          </View>

          <NutritionScoreGauge model={gaugeModel} />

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
          </View>

          <Text style={[styles.provisionalNote, { color: colors.mutedForeground }]}>
            Provisional rating for general guidance only — not medical advice or an
            official front-of-pack label.
          </Text>
        </View>

        {/* 3. Evidence-based Warnings */}
        <View
          style={[
            styles.card,
            { backgroundColor: colors.surface, borderColor: colors.border },
          ]}
        >
          <Text style={[styles.sectionTitle, { color: colors.foreground }]}>
            Important Warnings &amp; Cautions
          </Text>
          <ConsumerWarningsCard warnings={consumerWarnings} />
        </View>

        {/* 4. Top-4 Personalized Highlights (mobile-only preference ordering) */}
        <PersonalizedInsightsCard insights={topInsights} />

        {/* 5. Key Nutrition Highlights + Expandable Full Table */}
        <View
          style={[
            styles.card,
            { backgroundColor: colors.surface, borderColor: colors.border },
          ]}
        >
          <View style={styles.sectionHeader}>
            <Text style={[styles.sectionTitle, { color: colors.foreground }]}>
              Key Nutrition Highlights
            </Text>
            {highlights.basisLabel ? (
              <Text style={[styles.basisLabel, { color: colors.primary }]}>
                {highlights.basisLabel}
              </Text>
            ) : null}
          </View>

          <View style={styles.highlightGrid}>
            {highlights.items.map((item) => (
              <View
                key={item.label}
                style={[
                  styles.highlightTile,
                  {
                    backgroundColor: colors.surfaceSubtle,
                    borderColor: item.isAlert ? colors.warningBorder : colors.border,
                  },
                ]}
              >
                <Text style={[styles.highlightLabel, { color: colors.mutedForeground }]}>
                  {item.label}
                </Text>
                <Text
                  style={[
                    styles.highlightVal,
                    { color: item.isAlert ? colors.warningFg : colors.foreground },
                  ]}
                >
                  {item.value}
                </Text>
              </View>
            ))}
          </View>

          <Pressable
            onPress={() => setShowFullNutrition((v) => !v)}
            style={[
              styles.expandBtn,
              { backgroundColor: colors.surfaceSubtle, borderColor: colors.border },
            ]}
          >
            <Text style={[styles.expandBtnText, { color: colors.primary }]}>
              {showFullNutrition
                ? "Hide full nutrition details"
                : "View full nutrition details"}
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
                        <Text
                          style={[
                            styles.nutritionOrigin,
                            { color: colors.mutedForeground },
                          ]}
                        >
                          {row.originLabel}
                          {row.issueLabel ? ` · ${row.issueLabel}` : ""}
                        </Text>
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
                          : row.unavailableLabel ?? row.stateLabel}
                      </Text>
                    </View>
                  ))}
                </View>
              ))}
            </View>
          ) : null}
        </View>

        {/* 6. Ingredients (readable statement upfront, noisy tree expandable) */}
        <View
          style={[
            styles.card,
            { backgroundColor: colors.surface, borderColor: colors.border },
          ]}
        >
          <Text style={[styles.sectionTitle, { color: colors.foreground }]}>
            Ingredients
          </Text>
          {ingredients.length === 0 ? (
            <Text style={[styles.mutedBody, { color: colors.mutedForeground }]}>
              No ingredient statement was listed for this item.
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
                    Ingredient text unavailable.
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
                          ? "Hide structured ingredient list"
                          : `View structured breakdown (${stmt.nodes.length} items)`}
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
        </View>

        {/* 7. Allergens (always clear & never hidden) */}
        <View
          style={[
            styles.card,
            { backgroundColor: colors.surface, borderColor: colors.border },
          ]}
        >
          <Text style={[styles.sectionTitle, { color: colors.foreground }]}>
            Allergens &amp; Traces
          </Text>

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
                      {item.source === "inferred" ? " (Inferred)" : ""}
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
                      {item.source === "inferred" ? " (Inferred)" : ""}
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
              Allergen details may be incomplete — always inspect the physical
              package label before eating.
            </Text>
          ) : null}
        </View>

        {/* 8. Simple Source & Data Quality Summary + Expandable Diagnostics */}
        <View
          style={[
            styles.card,
            { backgroundColor: colors.surface, borderColor: colors.border },
          ]}
        >
          <View style={styles.iconTitleRow}>
            <Database size={16} color={colors.primary} />
            <Text style={[styles.sectionTitle, { color: colors.foreground }]}>
              Source &amp; Reliability
            </Text>
          </View>
          <Text style={[styles.mutedBody, { color: colors.foreground }]}>
            • Community-reported information (Open Food Facts)
          </Text>
          <Text style={[styles.mutedBody, { color: colors.mutedForeground }]}>
            •{" "}
            {needsReview
              ? "Source information needs review due to flagged values or age"
              : mayBeIncomplete
                ? "Some information may be incomplete"
                : "No conflicting listing signals detected"}
          </Text>
          <Text style={[styles.mutedBody, { color: colors.mutedForeground }]}>
            • Check the original packaging before relying on dietary claims.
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
                ? "Hide technical source diagnostics"
                : "View technical source diagnostics"}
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
