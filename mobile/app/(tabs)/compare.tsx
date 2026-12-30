import { useMemo, useState } from "react";
import {
  ActivityIndicator,
  Pressable,
  ScrollView,
  StyleSheet,
  Text,
  TextInput,
  View,
} from "react-native";
import { useRouter } from "expo-router";
import { SafeAreaView } from "react-native-safe-area-context";
import AlertTriangle from "lucide-react-native/icons/alert-triangle";
import ArrowLeftRight from "lucide-react-native/icons/arrow-left-right";
import Scale from "lucide-react-native/icons/scale";

import { ConsumerWarningsCard } from "../../src/components/ConsumerWarningsCard";
import { useAppState } from "../../src/context/AppStateContext";
import { fetchProductByBarcode } from "../../src/lib/api";
import { safeValidateBarcode } from "../../src/lib/barcode";
import { buildPairwiseComparison } from "../../src/lib/compare";
import {
  GRADE_SCALE_BY_BAND,
  formatDisplayDecimal,
  type FormattedNutritionRow,
} from "../../src/lib/formatters";
import { getProductErrorPresentation } from "../../src/lib/product-view";
import type { ProductResponse } from "../../src/lib/types";
import { buildConsumerWarnings } from "../../src/lib/warnings";

interface SideLoadState {
  loading: boolean;
  product: ProductResponse | null;
  errorTitle: string | null;
  errorDetail: string | null;
}

const INITIAL_SIDE: SideLoadState = {
  loading: false,
  product: null,
  errorTitle: null,
  errorDetail: null,
};

function renderSideValue(row: FormattedNutritionRow | null): string {
  if (!row) return "Information unavailable";
  if (row.isAvailable && row.value !== null) {
    const clean = formatDisplayDecimal(row.value) ?? row.value;
    return `${clean}${row.unit ? ` ${row.unit}` : ""}`;
  }
  return row.consumerUnavailableLabel ?? "Information unavailable";
}

export default function CompareScreen() {
  const router = useRouter();
  const { apiUrlOverride, recentScans, resolvedThemeMode, colors } = useAppState();

  const [leftInput, setLeftInput] = useState("8901058003017");
  const [rightInput, setRightInput] = useState("8901414000056");
  const [leftState, setLeftState] = useState<SideLoadState>(INITIAL_SIDE);
  const [rightState, setRightState] = useState<SideLoadState>(INITIAL_SIDE);

  async function loadSide(
    raw: string,
    setter: (next: SideLoadState) => void
  ): Promise<void> {
    const validation = safeValidateBarcode(raw);
    if (!validation.ok) {
      setter({
        loading: false,
        product: null,
        errorTitle: "Invalid barcode",
        errorDetail: validation.message,
      });
      return;
    }

    setter({ loading: true, product: null, errorTitle: null, errorDetail: null });
    const result = await fetchProductByBarcode(validation.barcode.submitted, {
      baseUrl: apiUrlOverride ?? undefined,
    });
    if (!result.ok) {
      const presentation = getProductErrorPresentation(result);
      setter({
        loading: false,
        product: null,
        errorTitle: presentation.title,
        errorDetail: presentation.description,
      });
      return;
    }
    setter({
      loading: false,
      product: result.product,
      errorTitle: null,
      errorDetail: null,
    });
  }

  function handleComparePair(leftRaw?: string, rightRaw?: string) {
    const l = leftRaw ?? leftInput;
    const r = rightRaw ?? rightInput;
    if (leftRaw) setLeftInput(leftRaw);
    if (rightRaw) setRightInput(rightRaw);
    void Promise.all([loadSide(l, setLeftState), loadSide(r, setRightState)]);
  }

  const comparison = useMemo(
    () => buildPairwiseComparison(leftState.product, rightState.product),
    [leftState.product, rightState.product]
  );

  return (
    <SafeAreaView
      edges={["top"]}
      style={[styles.safe, { backgroundColor: colors.background }]}
    >
      <ScrollView
        contentContainerStyle={styles.content}
        keyboardShouldPersistTaps="handled"
        showsVerticalScrollIndicator={false}
      >
        <View style={styles.headerRow}>
          <View style={styles.titleBlock}>
            <Text style={[styles.title, { color: colors.foreground }]}>
              Compare Foods
            </Text>
            <Text style={[styles.subtitle, { color: colors.mutedForeground }]}>
              See ratings, key nutrients, warnings, and allergens side by side.
            </Text>
          </View>
          <Scale size={22} color={colors.primary} />
        </View>

        <View
          style={[
            styles.card,
            { backgroundColor: colors.surface, borderColor: colors.border },
          ]}
        >
          <View style={styles.inputPair}>
            <View style={styles.inputCol}>
              <Text style={[styles.fieldLabel, { color: colors.mutedForeground }]}>
                Product A Barcode
              </Text>
              <TextInput
                value={leftInput}
                onChangeText={setLeftInput}
                keyboardType="number-pad"
                placeholder="Barcode A"
                placeholderTextColor={colors.mutedForeground}
                style={[
                  styles.input,
                  {
                    backgroundColor: colors.surfaceSubtle,
                    borderColor: colors.border,
                    color: colors.foreground,
                  },
                ]}
              />
            </View>
            <View style={styles.inputCol}>
              <Text style={[styles.fieldLabel, { color: colors.mutedForeground }]}>
                Product B Barcode
              </Text>
              <TextInput
                value={rightInput}
                onChangeText={setRightInput}
                keyboardType="number-pad"
                placeholder="Barcode B"
                placeholderTextColor={colors.mutedForeground}
                style={[
                  styles.input,
                  {
                    backgroundColor: colors.surfaceSubtle,
                    borderColor: colors.border,
                    color: colors.foreground,
                  },
                ]}
              />
            </View>
          </View>

          <Pressable
            onPress={() => handleComparePair()}
            disabled={leftState.loading || rightState.loading}
            style={({ pressed }) => [
              styles.compareBtn,
              {
                backgroundColor: colors.primary,
                opacity: pressed ? 0.85 : 1,
              },
            ]}
          >
            {leftState.loading || rightState.loading ? (
              <ActivityIndicator color={colors.primaryForeground} size="small" />
            ) : (
              <ArrowLeftRight size={17} color={colors.primaryForeground} />
            )}
            <Text style={[styles.compareBtnText, { color: colors.primaryForeground }]}>
              Compare Both Products
            </Text>
          </Pressable>

          {recentScans.length > 0 ? (
            <View style={styles.recentFillRow}>
              <Text style={[styles.recentFillLabel, { color: colors.mutedForeground }]}>
                Fill B from recent:
              </Text>
              <ScrollView horizontal showsHorizontalScrollIndicator={false}>
                <View style={styles.recentFillChips}>
                  {recentScans.slice(0, 4).map((scan) => (
                    <Pressable
                      key={scan.barcode}
                      onPress={() => setRightInput(scan.barcode)}
                      style={[
                        styles.recentChip,
                        {
                          backgroundColor: colors.surfaceSubtle,
                          borderColor: colors.border,
                        },
                      ]}
                    >
                      <Text
                        style={[styles.recentChipText, { color: colors.foreground }]}
                        numberOfLines={1}
                      >
                        {scan.name}
                      </Text>
                    </Pressable>
                  ))}
                </View>
              </ScrollView>
            </View>
          ) : null}
        </View>

        {leftState.errorTitle || rightState.errorTitle ? (
          <View style={styles.errorStack}>
            {leftState.errorTitle ? (
              <View
                style={[
                  styles.alertBox,
                  {
                    backgroundColor: colors.dangerBg,
                    borderColor: colors.dangerBorder,
                  },
                ]}
              >
                <AlertTriangle size={16} color={colors.dangerFg} />
                <View style={styles.alertCopy}>
                  <Text style={[styles.alertTitle, { color: colors.dangerFg }]}>
                    Product A — {leftState.errorTitle}
                  </Text>
                  <Text style={[styles.alertBody, { color: colors.dangerFg }]}>
                    {leftState.errorDetail}
                  </Text>
                </View>
              </View>
            ) : null}
            {rightState.errorTitle ? (
              <View
                style={[
                  styles.alertBox,
                  {
                    backgroundColor: colors.dangerBg,
                    borderColor: colors.dangerBorder,
                  },
                ]}
              >
                <AlertTriangle size={16} color={colors.dangerFg} />
                <View style={styles.alertCopy}>
                  <Text style={[styles.alertTitle, { color: colors.dangerFg }]}>
                    Product B — {rightState.errorTitle}
                  </Text>
                  <Text style={[styles.alertBody, { color: colors.dangerFg }]}>
                    {rightState.errorDetail}
                  </Text>
                </View>
              </View>
            ) : null}
          </View>
        ) : null}

        {comparison ? (
          <>
            {comparison.hasBasisMismatch && comparison.basisMismatchReason ? (
              <View
                style={[
                  styles.alertBox,
                  {
                    backgroundColor: colors.warningBg,
                    borderColor: colors.warningBorder,
                  },
                ]}
              >
                <AlertTriangle size={16} color={colors.warningFg} />
                <View style={styles.alertCopy}>
                  <Text style={[styles.alertTitle, { color: colors.warningFg }]}>
                    Different Measurement Units
                  </Text>
                  <Text style={[styles.alertBody, { color: colors.warningFg }]}>
                    {comparison.basisMismatchReason}
                  </Text>
                </View>
              </View>
            ) : null}

            <View style={styles.summaryPair}>
              {[comparison.left, comparison.right].map((side, idx) => {
                const bandSpec = side.scoring.grade
                  ? GRADE_SCALE_BY_BAND[side.scoring.grade]
                  : null;
                const badgeBg = bandSpec
                  ? resolvedThemeMode === "dark"
                    ? bandSpec.darkStrokeHex
                    : bandSpec.lightStrokeHex
                  : colors.surfaceSubtle;
                return (
                  <Pressable
                    key={`${side.product.gtin14}-${idx}`}
                    onPress={() =>
                      router.push(`/product/${side.product.barcode}`)
                    }
                    style={[
                      styles.sideCard,
                      {
                        backgroundColor: colors.surface,
                        borderColor: colors.border,
                      },
                    ]}
                  >
                    <Text
                      style={[styles.sideTag, { color: colors.mutedForeground }]}
                    >
                      {idx === 0 ? "PRODUCT A" : "PRODUCT B"} ·{" "}
                      {side.primaryBasisLabel ?? "Basis N/A"}
                    </Text>
                    <Text
                      style={[styles.sideName, { color: colors.foreground }]}
                      numberOfLines={2}
                    >
                      {side.product.identity.name?.trim()
                        ? side.product.identity.name.trim().replace(/\b([a-z])/g, (_, ch: string) => ch.toUpperCase())
                        : "Unnamed food product"}
                    </Text>
                    <Text
                      style={[styles.sideBrand, { color: colors.mutedForeground }]}
                      numberOfLines={1}
                    >
                      {side.product.identity.brand?.trim() || "Community listing"}
                    </Text>
                    <View
                      style={[
                        styles.sideGradePill,
                        {
                          backgroundColor: badgeBg,
                          borderColor: colors.border,
                          borderWidth: bandSpec ? 0 : 1,
                        },
                      ]}
                    >
                      <Text
                        style={[
                          styles.sideGradeText,
                          {
                            color: bandSpec
                              ? side.scoring.grade === "C" || side.scoring.grade === "D"
                                ? "#111827"
                                : "#FFFFFF"
                              : colors.mutedForeground,
                          },
                        ]}
                      >
                        {side.scoring.status === "point"
                          ? `${side.scoring.scoreHeadline} · ${side.scoring.gradeHeadline}`
                          : side.scoring.scoreHeadline}
                      </Text>
                    </View>
                    {side.scoring.status !== "unavailable" ? (
                      <>
                        <Text
                          style={[
                            styles.sideMetaNote,
                            {
                              color:
                                side.scoring.scoreabilityTier === "partial" ||
                                side.scoring.isPolicyCappedBelowTopTier
                                  ? colors.warningFg
                                  : colors.mutedForeground,
                            },
                          ]}
                          numberOfLines={2}
                        >
                          {side.scoring.scoreabilityLabel}
                          {side.scoring.rangeHeadline
                            ? ` · Est. ${side.scoring.rangeHeadline}`
                            : ""}
                          {side.scoring.policyCapBadgeLabel
                            ? ` · ${side.scoring.policyCapBadgeLabel}`
                            : ""}
                        </Text>
                        {side.scoring.policyCapNotice ? (
                          <Text
                            style={[
                              styles.sideMetaNote,
                              { color: colors.warningFg, fontWeight: "500" },
                            ]}
                          >
                            {side.scoring.policyCapNotice}
                          </Text>
                        ) : null}
                        {side.scoring.isAiAssisted &&
                        side.scoring.aiEvaluationDisclosure ? (
                          <Text
                            style={[
                              styles.sideMetaNote,
                              { color: colors.mutedForeground },
                            ]}
                          >
                            {side.scoring.aiEvaluationDisclosure}
                          </Text>
                        ) : null}
                      </>
                    ) : null}
                  </Pressable>
                );
              })}
            </View>

            <View
              style={[
                styles.card,
                { backgroundColor: colors.surface, borderColor: colors.border },
              ]}
            >
              <Text style={[styles.sectionTitle, { color: colors.foreground }]}>
                Warnings Comparison
              </Text>
              {[
                { label: "Product A", side: comparison.left },
                { label: "Product B", side: comparison.right },
              ].map((entry) => (
                <View key={entry.label} style={{ gap: 6 }}>
                  <Text style={[styles.fieldLabel, { color: colors.mutedForeground }]}>
                    {entry.label} — {entry.side.product.identity.name ?? entry.side.product.barcode}
                  </Text>
                  <ConsumerWarningsCard
                    warnings={buildConsumerWarnings(entry.side.product)}
                    compact
                  />
                </View>
              ))}
            </View>

            <View
              style={[
                styles.card,
                { backgroundColor: colors.surface, borderColor: colors.border },
              ]}
            >
              <Text style={[styles.sectionTitle, { color: colors.foreground }]}>
                Nutrition overview
              </Text>
              <View style={styles.matrixList}>
                {comparison.nutritionRows.map((row) => {
                  const leftHasConflict =
                    row.left?.isConflicting || row.left?.isInvalid;
                  const rightHasConflict =
                    row.right?.isConflicting || row.right?.isInvalid;
                  return (
                    <View
                      key={row.nutrientKey}
                      style={[
                        styles.matrixRow,
                        { borderBottomColor: colors.border },
                      ]}
                    >
                      <Text
                        style={[styles.matrixLabel, { color: colors.foreground }]}
                      >
                        {row.label}
                      </Text>
                      <View style={styles.matrixCols}>
                        <View style={styles.matrixCol}>
                          <Text
                            style={[
                              styles.matrixVal,
                              {
                                color: leftHasConflict
                                  ? colors.dangerFg
                                  : colors.foreground,
                              },
                            ]}
                          >
                            {renderSideValue(row.left)}
                          </Text>
                          {row.leftPct !== null ? (
                            <View
                              style={[
                                styles.barTrack,
                                { backgroundColor: colors.surfaceSubtle },
                              ]}
                            >
                              <View
                                style={[
                                  styles.barFill,
                                  {
                                    backgroundColor: colors.primary,
                                    width: `${row.leftPct}%`,
                                  },
                                ]}
                              />
                            </View>
                          ) : null}
                        </View>
                        <View style={styles.matrixCol}>
                          <Text
                            style={[
                              styles.matrixVal,
                              {
                                color: rightHasConflict
                                  ? colors.dangerFg
                                  : colors.foreground,
                              },
                            ]}
                          >
                            {renderSideValue(row.right)}
                          </Text>
                          {row.rightPct !== null ? (
                            <View
                              style={[
                                styles.barTrack,
                                { backgroundColor: colors.surfaceSubtle },
                              ]}
                            >
                              <View
                                style={[
                                  styles.barFill,
                                  {
                                    backgroundColor: colors.apricot,
                                    width: `${row.rightPct}%`,
                                  },
                                ]}
                              />
                            </View>
                          ) : null}
                        </View>
                      </View>
                    </View>
                  );
                })}
              </View>
            </View>
          </>
        ) : null}
      </ScrollView>
    </SafeAreaView>
  );
}

const styles = StyleSheet.create({
  safe: { flex: 1 },
  content: { padding: 16, paddingBottom: 32, gap: 14 },
  headerRow: {
    flexDirection: "row",
    justifyContent: "space-between",
    alignItems: "flex-start",
    gap: 12,
  },
  titleBlock: { flex: 1 },
  title: { fontSize: 22, fontWeight: "800" },
  subtitle: { fontSize: 13, lineHeight: 18, marginTop: 2 },
  card: { borderRadius: 18, borderWidth: 1, padding: 16, gap: 12 },
  inputPair: { flexDirection: "row", gap: 10 },
  inputCol: { flex: 1, gap: 4 },
  fieldLabel: { fontSize: 11, fontWeight: "700" },
  input: {
    borderRadius: 12,
    borderWidth: 1,
    paddingHorizontal: 12,
    paddingVertical: 10,
    fontSize: 14,
  },
  compareBtn: {
    flexDirection: "row",
    alignItems: "center",
    justifyContent: "center",
    gap: 8,
    borderRadius: 12,
    paddingVertical: 13,
  },
  compareBtnText: { fontSize: 14, fontWeight: "700" },
  recentFillRow: { gap: 6 },
  recentFillLabel: { fontSize: 11, fontWeight: "600" },
  recentFillChips: { flexDirection: "row", gap: 6 },
  recentChip: {
    borderRadius: 999,
    borderWidth: 1,
    paddingHorizontal: 10,
    paddingVertical: 5,
    maxWidth: 140,
  },
  recentChipText: { fontSize: 11, fontWeight: "600" },
  errorStack: { gap: 8 },
  alertBox: {
    flexDirection: "row",
    alignItems: "flex-start",
    gap: 8,
    borderRadius: 14,
    borderWidth: 1,
    padding: 12,
  },
  alertCopy: { flex: 1, gap: 2 },
  alertTitle: { fontSize: 13, fontWeight: "700" },
  alertBody: { fontSize: 12, lineHeight: 17 },
  summaryPair: { flexDirection: "row", gap: 10 },
  sideCard: {
    flex: 1,
    borderRadius: 16,
    borderWidth: 1,
    padding: 12,
    gap: 5,
  },
  sideTag: { fontSize: 10, fontWeight: "700" },
  sideName: { fontSize: 14, fontWeight: "800", lineHeight: 18 },
  sideBrand: { fontSize: 11 },
  sideGradePill: {
    borderRadius: 8,
    paddingHorizontal: 8,
    paddingVertical: 5,
    marginTop: 4,
  },
  sideGradeText: { fontSize: 11, fontWeight: "700" },
  sideMetaNote: { fontSize: 10, fontWeight: "600", marginTop: 2 },
  sectionTitle: { fontSize: 15, fontWeight: "700" },
  matrixList: { gap: 10 },
  matrixRow: {
    borderBottomWidth: StyleSheet.hairlineWidth,
    paddingBottom: 10,
    gap: 6,
  },
  matrixLabel: { fontSize: 13, fontWeight: "700" },
  matrixCols: { flexDirection: "row", gap: 12 },
  matrixCol: { flex: 1, gap: 4 },
  matrixVal: { fontSize: 12, fontWeight: "600" },
  barTrack: { height: 6, borderRadius: 999, overflow: "hidden" },
  barFill: { height: "100%", borderRadius: 999 },
});
