import { useEffect, useState } from "react";
import {
  Pressable,
  ScrollView,
  StyleSheet,
  Text,
  TextInput,
  View,
} from "react-native";
import { useRouter } from "expo-router";
import { SafeAreaView } from "react-native-safe-area-context";
import {
  ArrowRight,
  Camera,
  Clock,
  Search,
  SlidersHorizontal,
  Wifi,
  WifiOff,
} from "lucide-react-native";

import { BrandMark } from "../../src/components/BrandMark";
import { useAppState } from "../../src/context/AppStateContext";
import {
  checkBackendHealth,
  type MobileHealthCheckResult,
} from "../../src/lib/api";
import { safeValidateBarcode } from "../../src/lib/barcode";
import {
  GRADE_SCALE_BANDS_A_TO_E,
  GRADE_SCALE_BY_BAND,
  formatScoreOutOf10,
} from "../../src/lib/formatters";
import { getInterestLabel } from "../../src/lib/personalization";

const SAMPLE_BARCODES = [
  {
    barcode: "8901058003017",
    label: "Maggi Pazzta Masala",
    note: "Solid food example",
  },
  {
    barcode: "89080795",
    label: "Maggi Masala Magic",
    note: "Withheld / pending review",
  },
  {
    barcode: "8901414000056",
    label: "Aloo Bhujia",
    note: "Incomplete classification",
  },
] as const;

export default function HomeScreen() {
  const router = useRouter();
  const {
    preferences,
    recentScans,
    apiUrlOverride,
    resolvedThemeMode,
    colors,
  } = useAppState();

  const [barcodeInput, setBarcodeInput] = useState("");
  const [inputError, setInputError] = useState<string | null>(null);
  const [health, setHealth] = useState<MobileHealthCheckResult | null>(null);

  useEffect(() => {
    let active = true;
    void checkBackendHealth({ baseUrl: apiUrlOverride ?? undefined }).then((res) => {
      if (active) {
        setHealth(res);
      }
    });
    return () => {
      active = false;
    };
  }, [apiUrlOverride]);

  function handleLookup(rawBarcode?: string) {
    const candidate = rawBarcode ?? barcodeInput;
    const validation = safeValidateBarcode(candidate);
    if (!validation.ok) {
      setInputError(validation.message);
      return;
    }
    setInputError(null);
    router.push(`/product/${validation.barcode.submitted}`);
  }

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
          <BrandMark />
          <Pressable
            onPress={() => router.push("/onboarding")}
            accessibilityRole="button"
            accessibilityLabel="Edit insight preferences"
            style={({ pressed }) => [
              styles.prefChip,
              {
                backgroundColor: colors.surface,
                borderColor: colors.border,
                opacity: pressed ? 0.8 : 1,
              },
            ]}
          >
            <SlidersHorizontal size={14} color={colors.primary} />
            <Text style={[styles.prefChipText, { color: colors.foreground }]}>
              {preferences.interests.length > 0
                ? `${preferences.interests.length} focus`
                : "Interests"}
            </Text>
          </Pressable>
        </View>

        <View
          style={[
            styles.heroCard,
            { backgroundColor: colors.surface, borderColor: colors.border },
          ]}
        >
          <View
            style={[
              styles.statusPill,
              {
                backgroundColor: health?.reachable
                  ? colors.successBg
                  : colors.surfaceSubtle,
                borderColor: health?.reachable
                  ? colors.successBorder
                  : colors.border,
              },
            ]}
          >
            {health?.reachable ? (
              <Wifi size={12} color={colors.successFg} />
            ) : (
              <WifiOff size={12} color={colors.mutedForeground} />
            )}
            <Text
              style={[
                styles.statusText,
                {
                  color: health?.reachable
                    ? colors.successFg
                    : colors.mutedForeground,
                },
              ]}
            >
              {health === null
                ? "Checking nutrition API..."
                : health.reachable
                  ? health.database === "reachable"
                    ? "API & Database Ready"
                    : "API Online (Database Check Pending)"
                  : "API Offline — Check Settings in Scoring Tab"}
            </Text>
          </View>

          <Text style={[styles.heroTitle, { color: colors.foreground }]}>
            Scan food labels with verified safety & transparency.
          </Text>
          <Text style={[styles.heroBody, { color: colors.mutedForeground }]}>
            Instant barcode scan, simple nutrition score out of 10, clear label
            warnings, and honest ingredient &amp; allergen checks.
          </Text>

          <Pressable
            onPress={() => router.push("/(tabs)/scan")}
            accessibilityRole="button"
            style={({ pressed }) => [
              styles.scanCta,
              { backgroundColor: colors.primary, opacity: pressed ? 0.88 : 1 },
            ]}
          >
            <Camera size={20} color={colors.primaryForeground} />
            <Text style={[styles.scanCtaText, { color: colors.primaryForeground }]}>
              Scan Barcode with Camera
            </Text>
          </Pressable>

          <View style={styles.lookupBlock}>
            <Text style={[styles.inputLabel, { color: colors.foreground }]}>
              Or enter barcode digits manually
            </Text>
            <View style={styles.inputRow}>
              <TextInput
                value={barcodeInput}
                onChangeText={(txt) => {
                  setBarcodeInput(txt);
                  if (inputError) setInputError(null);
                }}
                placeholder="e.g. 8901058003017"
                placeholderTextColor={colors.mutedForeground}
                keyboardType="number-pad"
                returnKeyType="search"
                onSubmitEditing={() => handleLookup()}
                style={[
                  styles.input,
                  {
                    backgroundColor: colors.surfaceSubtle,
                    borderColor: inputError ? colors.dangerBorder : colors.border,
                    color: colors.foreground,
                  },
                ]}
              />
              <Pressable
                onPress={() => handleLookup()}
                accessibilityRole="button"
                accessibilityLabel="Search barcode"
                style={({ pressed }) => [
                  styles.goButton,
                  {
                    backgroundColor: colors.apricot,
                    opacity: pressed ? 0.85 : 1,
                  },
                ]}
              >
                <Search size={18} color="#FFFFFF" />
              </Pressable>
            </View>
            {inputError ? (
              <Text style={[styles.errorText, { color: colors.dangerFg }]}>
                {inputError}
              </Text>
            ) : null}
          </View>
        </View>

        <View
          style={[
            styles.card,
            { backgroundColor: colors.surface, borderColor: colors.border },
          ]}
        >
          <View style={styles.sectionHeader}>
            <Text style={[styles.sectionTitle, { color: colors.foreground }]}>
              Your Top-4 Insights Filter
            </Text>
            <Pressable onPress={() => router.push("/onboarding")}>
              <Text style={[styles.linkText, { color: colors.primary }]}>
                {preferences.onboardingCompleted ? "Edit" : "Set up"}
              </Text>
            </Pressable>
          </View>
          {preferences.interests.length > 0 ? (
            <View style={styles.chipsRow}>
              {preferences.interests.map((interest) => (
                <View
                  key={interest}
                  style={[
                    styles.interestTag,
                    {
                      backgroundColor: colors.accentSoft,
                      borderColor: colors.border,
                    },
                  ]}
                >
                  <Text style={[styles.interestTagText, { color: colors.primary }]}>
                    {getInterestLabel(interest)}
                  </Text>
                </View>
              ))}
            </View>
          ) : (
            <Text style={[styles.mutedBody, { color: colors.mutedForeground }]}>
              Balanced default active. Tap Set up to tailor top insights for
              Fitness, Foodie, Health, or Beverage & Sweetener checks.
            </Text>
          )}
        </View>

        <View
          style={[
            styles.card,
            { backgroundColor: colors.surface, borderColor: colors.border },
          ]}
        >
          <View style={styles.sectionHeader}>
            <Text style={[styles.sectionTitle, { color: colors.foreground }]}>
              0–10 Nutrition Scale
            </Text>
            <Pressable onPress={() => router.push("/(tabs)/methodology")}>
              <Text style={[styles.linkText, { color: colors.primary }]}>
                How it works
              </Text>
            </Pressable>
          </View>
          <View style={styles.gradeRow}>
            {GRADE_SCALE_BANDS_A_TO_E.map((band) => {
              const bg =
                resolvedThemeMode === "dark"
                  ? band.darkStrokeHex
                  : band.lightStrokeHex;
              return (
                <View
                  key={band.grade}
                  style={[styles.gradePill, { backgroundColor: bg }]}
                >
                  <Text
                    style={[
                      styles.gradePillLetter,
                      { color: band.grade === "C" || band.grade === "D" ? "#111827" : "#FFFFFF" },
                    ]}
                  >
                    {band.range10Label}
                  </Text>
                  <Text
                    style={[
                      styles.gradePillRange,
                      { color: band.grade === "C" || band.grade === "D" ? "#111827" : "#FFFFFF" },
                    ]}
                    numberOfLines={1}
                  >
                    {band.consumerLabel}
                  </Text>
                </View>
              );
            })}
          </View>
          <Text style={[styles.caption, { color: colors.mutedForeground }]}>
            Provisional OWL 0–10 rating. Items with incomplete or conflicting data
            show &ldquo;Not enough reliable data to rate&rdquo; instead of guessing.
          </Text>
        </View>

        <View
          style={[
            styles.card,
            { backgroundColor: colors.surface, borderColor: colors.border },
          ]}
        >
          <Text style={[styles.sectionTitle, { color: colors.foreground }]}>
            Quick Sample Lookups
          </Text>
          <View style={styles.samplesList}>
            {SAMPLE_BARCODES.map((sample) => (
              <Pressable
                key={sample.barcode}
                onPress={() => handleLookup(sample.barcode)}
                style={({ pressed }) => [
                  styles.sampleRow,
                  {
                    backgroundColor: colors.surfaceSubtle,
                    borderColor: colors.border,
                    opacity: pressed ? 0.8 : 1,
                  },
                ]}
              >
                <View style={styles.sampleCopy}>
                  <Text style={[styles.sampleName, { color: colors.foreground }]}>
                    {sample.label}
                  </Text>
                  <Text
                    style={[styles.sampleMeta, { color: colors.mutedForeground }]}
                  >
                    {sample.barcode} · {sample.note}
                  </Text>
                </View>
                <ArrowRight size={16} color={colors.primary} />
              </Pressable>
            ))}
          </View>
        </View>

        {recentScans.length > 0 ? (
          <View
            style={[
              styles.card,
              { backgroundColor: colors.surface, borderColor: colors.border },
            ]}
          >
            <View style={styles.sectionHeader}>
              <View style={styles.recentHeaderLeft}>
                <Clock size={15} color={colors.primary} />
                <Text style={[styles.sectionTitle, { color: colors.foreground }]}>
                  Recent Scans
                </Text>
              </View>
            </View>
            <View style={styles.samplesList}>
              {recentScans.slice(0, 5).map((entry) => {
                const bandSpec = entry.grade
                  ? GRADE_SCALE_BY_BAND[entry.grade]
                  : null;
                const badgeBg = bandSpec
                  ? resolvedThemeMode === "dark"
                    ? bandSpec.darkStrokeHex
                    : bandSpec.lightStrokeHex
                  : colors.surfaceSubtle;
                return (
                  <Pressable
                    key={entry.barcode}
                    onPress={() => handleLookup(entry.barcode)}
                    style={({ pressed }) => [
                      styles.sampleRow,
                      {
                        backgroundColor: colors.surfaceSubtle,
                        borderColor: colors.border,
                        opacity: pressed ? 0.8 : 1,
                      },
                    ]}
                  >
                    <View style={styles.sampleCopy}>
                      <Text
                        style={[styles.sampleName, { color: colors.foreground }]}
                        numberOfLines={1}
                      >
                        {entry.name}
                      </Text>
                      <Text
                        style={[
                          styles.sampleMeta,
                          { color: colors.mutedForeground },
                        ]}
                        numberOfLines={1}
                      >
                        {entry.brand ? `${entry.brand} · ` : ""}
                        {entry.barcode}
                      </Text>
                    </View>
                    <View
                      style={[
                        styles.recentGradeBadge,
                        {
                          backgroundColor: badgeBg,
                          borderColor: colors.border,
                          borderWidth: bandSpec ? 0 : 1,
                        },
                      ]}
                    >
                      <Text
                        style={[
                          styles.recentGradeText,
                          {
                            color: bandSpec
                              ? entry.grade === "C" || entry.grade === "D"
                                ? "#111827"
                                : "#FFFFFF"
                              : colors.mutedForeground,
                          },
                        ]}
                      >
                        {entry.score
                          ? `${formatScoreOutOf10(entry.score) ?? "?"} / 10`
                          : "No rating"}
                      </Text>
                    </View>
                  </Pressable>
                );
              })}
            </View>
          </View>
        ) : null}
      </ScrollView>
    </SafeAreaView>
  );
}

const styles = StyleSheet.create({
  safe: {
    flex: 1,
  },
  content: {
    padding: 16,
    paddingBottom: 32,
    gap: 14,
  },
  headerRow: {
    flexDirection: "row",
    alignItems: "center",
    justifyContent: "space-between",
  },
  prefChip: {
    flexDirection: "row",
    alignItems: "center",
    gap: 6,
    borderWidth: 1,
    borderRadius: 999,
    paddingHorizontal: 12,
    paddingVertical: 7,
  },
  prefChipText: {
    fontSize: 12,
    fontWeight: "700",
  },
  heroCard: {
    borderRadius: 20,
    borderWidth: 1,
    padding: 18,
    gap: 12,
  },
  statusPill: {
    flexDirection: "row",
    alignItems: "center",
    alignSelf: "flex-start",
    gap: 6,
    borderRadius: 999,
    borderWidth: 1,
    paddingHorizontal: 10,
    paddingVertical: 4,
  },
  statusText: {
    fontSize: 11,
    fontWeight: "700",
  },
  heroTitle: {
    fontSize: 22,
    fontWeight: "800",
    lineHeight: 28,
  },
  heroBody: {
    fontSize: 13,
    lineHeight: 19,
  },
  scanCta: {
    flexDirection: "row",
    alignItems: "center",
    justifyContent: "center",
    gap: 10,
    borderRadius: 14,
    paddingVertical: 15,
    marginTop: 2,
  },
  scanCtaText: {
    fontSize: 15,
    fontWeight: "800",
  },
  lookupBlock: {
    gap: 6,
    marginTop: 4,
  },
  inputLabel: {
    fontSize: 12,
    fontWeight: "700",
  },
  inputRow: {
    flexDirection: "row",
    gap: 8,
  },
  input: {
    flex: 1,
    borderRadius: 12,
    borderWidth: 1,
    paddingHorizontal: 14,
    paddingVertical: 11,
    fontSize: 15,
  },
  goButton: {
    width: 48,
    borderRadius: 12,
    alignItems: "center",
    justifyContent: "center",
  },
  errorText: {
    fontSize: 12,
    fontWeight: "600",
  },
  card: {
    borderRadius: 18,
    borderWidth: 1,
    padding: 16,
    gap: 10,
  },
  sectionHeader: {
    flexDirection: "row",
    alignItems: "center",
    justifyContent: "space-between",
  },
  recentHeaderLeft: {
    flexDirection: "row",
    alignItems: "center",
    gap: 6,
  },
  sectionTitle: {
    fontSize: 15,
    fontWeight: "700",
  },
  linkText: {
    fontSize: 13,
    fontWeight: "700",
  },
  chipsRow: {
    flexDirection: "row",
    flexWrap: "wrap",
    gap: 8,
  },
  interestTag: {
    borderRadius: 999,
    borderWidth: 1,
    paddingHorizontal: 11,
    paddingVertical: 5,
  },
  interestTagText: {
    fontSize: 12,
    fontWeight: "700",
  },
  mutedBody: {
    fontSize: 13,
    lineHeight: 19,
  },
  gradeRow: {
    flexDirection: "row",
    gap: 6,
  },
  gradePill: {
    flex: 1,
    borderRadius: 10,
    paddingVertical: 8,
    paddingHorizontal: 4,
    alignItems: "center",
    gap: 2,
  },
  gradePillLetter: {
    fontSize: 14,
    fontWeight: "800",
  },
  gradePillRange: {
    fontSize: 9,
    fontWeight: "700",
  },
  caption: {
    fontSize: 11,
    lineHeight: 16,
  },
  samplesList: {
    gap: 8,
  },
  sampleRow: {
    flexDirection: "row",
    alignItems: "center",
    justifyContent: "space-between",
    borderRadius: 12,
    borderWidth: 1,
    paddingHorizontal: 12,
    paddingVertical: 11,
    gap: 10,
  },
  sampleCopy: {
    flex: 1,
    gap: 2,
  },
  sampleName: {
    fontSize: 14,
    fontWeight: "700",
  },
  sampleMeta: {
    fontSize: 12,
  },
  recentGradeBadge: {
    borderRadius: 999,
    paddingHorizontal: 10,
    paddingVertical: 4,
  },
  recentGradeText: {
    fontSize: 12,
    fontWeight: "700",
  },
});
