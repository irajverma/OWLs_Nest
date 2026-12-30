import { useState } from "react";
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
import CheckCircle2 from "lucide-react-native/icons/check-circle-2";
import ChevronDown from "lucide-react-native/icons/chevron-down";
import ChevronUp from "lucide-react-native/icons/chevron-up";
import Server from "lucide-react-native/icons/server";
import ShieldAlert from "lucide-react-native/icons/shield-alert";
import SlidersHorizontal from "lucide-react-native/icons/sliders-horizontal";
import SunMoon from "lucide-react-native/icons/sun-moon";

import { useAppState } from "../../src/context/AppStateContext";
import {
  checkBackendHealth,
  resolveMobileApiBaseUrl,
  type MobileHealthCheckResult,
} from "../../src/lib/api";
import { GRADE_SCALE_BANDS_A_TO_E } from "../../src/lib/formatters";
import { getInterestLabel } from "../../src/lib/personalization";

const THEME_CHOICES = [
  { id: "system", label: "System" },
  { id: "light", label: "Light" },
  { id: "dark", label: "Dark" },
] as const;

export default function MethodologyScreen() {
  const router = useRouter();
  const {
    preferences,
    apiUrlOverride,
    updateApiUrlOverride,
    colorSchemePreference,
    setColorSchemePreference,
    resolvedThemeMode,
    colors,
  } = useAppState();

  const [urlDraft, setUrlDraft] = useState(
    apiUrlOverride ?? resolveMobileApiBaseUrl(null)
  );
  const [showAdvancedApi, setShowAdvancedApi] = useState(false);
  const [testingHealth, setTestingHealth] = useState(false);
  const [healthResult, setHealthResult] = useState<MobileHealthCheckResult | null>(
    null
  );
  const [savedNote, setSavedNote] = useState<string | null>(null);

  async function handleSaveAndTestApi() {
    const trimmed = urlDraft.trim();
    const nextOverride = trimmed.length > 0 ? trimmed : null;
    await updateApiUrlOverride(nextOverride);
    setTestingHealth(true);
    setSavedNote(null);
    try {
      const res = await checkBackendHealth({ baseUrl: nextOverride ?? undefined });
      setHealthResult(res);
      setSavedNote("API configuration updated.");
    } finally {
      setTestingHealth(false);
    }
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
        <Text style={[styles.title, { color: colors.foreground }]}>
          Guide &amp; Settings
        </Text>
        <Text style={[styles.subtitle, { color: colors.mutedForeground }]}>
          How OWL&apos;s Nest nutrition ratings work, your scan priorities, and app
          theme.
        </Text>

        <View
          style={[
            styles.alertBox,
            { backgroundColor: colors.infoBg, borderColor: colors.infoBorder },
          ]}
        >
          <ShieldAlert size={18} color={colors.infoFg} />
          <View style={styles.alertCopy}>
            <Text style={[styles.alertTitle, { color: colors.infoFg }]}>
              Provisional Food Guide — Not Medical Advice
            </Text>
            <Text style={[styles.alertBody, { color: colors.infoFg }]}>
              OWL&apos;s 0–10 rating summarizes calories, saturated fat, sugars,
              sodium, and applicable fiber/protein using category-specific provisional
              engineering rules (not clinically or independently validated, and not
              equivalent to Nutri-Score).
            </Text>
          </View>
        </View>

        <View
          style={[
            styles.card,
            { backgroundColor: colors.surface, borderColor: colors.border },
          ]}
        >
          <Text style={[styles.sectionTitle, { color: colors.foreground }]}>
            0–10 Rating Guide
          </Text>
          <View style={styles.gradeList}>
            {GRADE_SCALE_BANDS_A_TO_E.map((band) => {
              const bg =
                resolvedThemeMode === "dark"
                  ? band.darkStrokeHex
                  : band.lightStrokeHex;
              return (
                <View key={band.grade} style={styles.gradeLine}>
                  <View style={[styles.gradePill, { backgroundColor: bg, width: 58 }]}>
                    <Text
                      style={[
                        styles.gradeLetter,
                        { color: band.grade === "C" || band.grade === "D" ? "#111827" : "#FFFFFF", fontSize: 12 },
                      ]}
                    >
                      {band.range10Label}
                    </Text>
                  </View>
                  <Text style={[styles.gradeName, { color: colors.foreground }]}>
                    {band.consumerLabel}
                  </Text>
                  <Text
                    style={[styles.gradeRange, { color: colors.mutedForeground }]}
                  >
                    {band.range10Label} / 10
                  </Text>
                </View>
              );
            })}
          </View>
          <Text style={[styles.mutedBody, { color: colors.mutedForeground }]}>
            Covers 8 category-aware food and drink groups: everyday solids &amp;
            yogurts, beverages &amp; water, dairy &amp; plant milks, cheeses, oils
            &amp; nuts/seeds (oils max 8.0 / 10), meats &amp; plant proteins,
            prepared meals &amp; sauces/rehydrated mixes (requiring verified prepared
            data), and culinary sweeteners (capped at 3.9 / 10 or below).
          </Text>
          <Text style={[styles.mutedBody, { color: colors.mutedForeground }]}>
            Drinks with non-nutritive sweeteners receive a score penalty and stay
            below the top tier. Incomplete negative nutrition data,
            carb-estimated dairy lactose proxies, and AI-assisted category
            recoveries (when product metadata resolves missing category tags
            without altering nutrition facts or scoring rules) stay capped at
            79.99/100 (Grade B), while baby food, medical items, alcohol, single
            spices, and dry-only mixes remain unrated.
          </Text>
        </View>

        <View
          style={[
            styles.card,
            { backgroundColor: colors.surface, borderColor: colors.border },
          ]}
        >
          <View style={styles.sectionHeader}>
            <View style={styles.iconTitleRow}>
              <SlidersHorizontal size={16} color={colors.primary} />
              <Text style={[styles.sectionTitle, { color: colors.foreground }]}>
                Your Scan Priorities
              </Text>
            </View>
            <Pressable onPress={() => router.push("/onboarding")}>
              <Text style={[styles.linkText, { color: colors.primary }]}>
                Change
              </Text>
            </Pressable>
          </View>
          <Text style={[styles.mutedBody, { color: colors.mutedForeground }]}>
            Active:{" "}
            {preferences.interests.length > 0
              ? preferences.interests.map(getInterestLabel).join(", ")
              : "Balanced view"}
            . Your choices reorder your top highlights only — ratings and safety
            alerts stay the same.
          </Text>
        </View>

        <View
          style={[
            styles.card,
            { backgroundColor: colors.surface, borderColor: colors.border },
          ]}
        >
          <View style={styles.iconTitleRow}>
            <SunMoon size={16} color={colors.primary} />
            <Text style={[styles.sectionTitle, { color: colors.foreground }]}>
              Appearance
            </Text>
          </View>
          <View style={styles.themeRow}>
            {THEME_CHOICES.map((choice) => {
              const active = colorSchemePreference === choice.id;
              return (
                <Pressable
                  key={choice.id}
                  onPress={() => void setColorSchemePreference(choice.id)}
                  style={[
                    styles.themeChip,
                    {
                      backgroundColor: active
                        ? colors.primary
                        : colors.surfaceSubtle,
                      borderColor: active ? colors.primary : colors.border,
                    },
                  ]}
                >
                  <Text
                    style={[
                      styles.themeChipText,
                      {
                        color: active
                          ? colors.primaryForeground
                          : colors.foreground,
                      },
                    ]}
                  >
                    {choice.label}
                  </Text>
                </Pressable>
              );
            })}
          </View>
        </View>

        <View
          style={[
            styles.card,
            { backgroundColor: colors.surface, borderColor: colors.border },
          ]}
        >
          <Pressable
            onPress={() => setShowAdvancedApi((v) => !v)}
            style={styles.sectionHeader}
          >
            <View style={styles.iconTitleRow}>
              <Server size={16} color={colors.primary} />
              <Text style={[styles.sectionTitle, { color: colors.foreground }]}>
                Advanced Connection Settings
              </Text>
            </View>
            {showAdvancedApi ? (
              <ChevronUp size={18} color={colors.mutedForeground} />
            ) : (
              <ChevronDown size={18} color={colors.mutedForeground} />
            )}
          </Pressable>
          {showAdvancedApi ? (
            <>
              <Text style={[styles.mutedBody, { color: colors.mutedForeground }]}>
                For local testing or custom servers (default emulator URL:
                http://10.0.2.2:8000).
              </Text>
              <TextInput
                value={urlDraft}
                onChangeText={setUrlDraft}
                autoCapitalize="none"
                autoCorrect={false}
                placeholder="https://api.example.com"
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
              <Pressable
                onPress={() => void handleSaveAndTestApi()}
                disabled={testingHealth}
                style={[styles.saveBtn, { backgroundColor: colors.primary }]}
              >
                {testingHealth ? (
                  <ActivityIndicator size="small" color={colors.primaryForeground} />
                ) : (
                  <CheckCircle2 size={16} color={colors.primaryForeground} />
                )}
                <Text style={[styles.saveBtnText, { color: colors.primaryForeground }]}>
                  Save &amp; Test Connection
                </Text>
              </Pressable>
              {savedNote ? (
                <Text style={[styles.caption, { color: colors.mutedForeground }]}>
                  {savedNote}
                </Text>
              ) : null}
              {healthResult ? (
                <Text
                  style={[
                    styles.healthLine,
                    {
                      color: healthResult.reachable
                        ? colors.successFg
                        : colors.dangerFg,
                    },
                  ]}
                >
                  {healthResult.reachable
                    ? `Connected (${healthResult.service ?? "api"}, database: ${healthResult.database})`
                    : `Connection failed: ${healthResult.errorMessage ?? "Unreachable"}`}
                </Text>
              ) : null}
            </>
          ) : (
            <Text style={[styles.mutedBody, { color: colors.mutedForeground }]}>
              Tap to configure a custom server URL for testing.
            </Text>
          )}
        </View>
      </ScrollView>
    </SafeAreaView>
  );
}

const styles = StyleSheet.create({
  safe: { flex: 1 },
  content: { padding: 16, paddingBottom: 32, gap: 14 },
  title: { fontSize: 22, fontWeight: "800" },
  subtitle: { fontSize: 13, lineHeight: 19 },
  alertBox: {
    flexDirection: "row",
    alignItems: "flex-start",
    gap: 10,
    borderRadius: 14,
    borderWidth: 1,
    padding: 12,
  },
  alertCopy: { flex: 1, gap: 3 },
  alertTitle: { fontSize: 13, fontWeight: "700" },
  alertBody: { fontSize: 12, lineHeight: 17 },
  card: { borderRadius: 18, borderWidth: 1, padding: 16, gap: 10 },
  sectionHeader: {
    flexDirection: "row",
    alignItems: "center",
    justifyContent: "space-between",
  },
  iconTitleRow: { flexDirection: "row", alignItems: "center", gap: 8 },
  sectionTitle: { fontSize: 15, fontWeight: "700" },
  linkText: { fontSize: 13, fontWeight: "700" },
  mutedBody: { fontSize: 12, lineHeight: 18 },
  gradeList: { gap: 8 },
  gradeLine: { flexDirection: "row", alignItems: "center", gap: 10 },
  gradePill: {
    width: 30,
    height: 30,
    borderRadius: 8,
    alignItems: "center",
    justifyContent: "center",
  },
  gradeLetter: { fontSize: 14, fontWeight: "800" },
  gradeName: { flex: 1, fontSize: 13, fontWeight: "700" },
  gradeRange: { fontSize: 12, fontWeight: "600" },
  themeRow: { flexDirection: "row", gap: 8 },
  themeChip: {
    flex: 1,
    borderRadius: 10,
    borderWidth: 1,
    paddingVertical: 10,
    alignItems: "center",
  },
  themeChipText: { fontSize: 13, fontWeight: "700" },
  input: {
    borderRadius: 12,
    borderWidth: 1,
    paddingHorizontal: 12,
    paddingVertical: 11,
    fontSize: 13,
  },
  saveBtn: {
    flexDirection: "row",
    alignItems: "center",
    justifyContent: "center",
    gap: 8,
    borderRadius: 12,
    paddingVertical: 12,
  },
  saveBtnText: { fontSize: 14, fontWeight: "700" },
  caption: { fontSize: 11 },
  healthLine: { fontSize: 12, fontWeight: "700" },
});
