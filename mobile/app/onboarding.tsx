import { useEffect, useState } from "react";
import {
  Pressable,
  ScrollView,
  StyleSheet,
  Text,
  View,
} from "react-native";
import { useRouter } from "expo-router";
import { SafeAreaView } from "react-native-safe-area-context";
import Check from "lucide-react-native/icons/check";
import Coffee from "lucide-react-native/icons/coffee";
import Dumbbell from "lucide-react-native/icons/dumbbell";
import HeartPulse from "lucide-react-native/icons/heart-pulse";
import ShieldCheck from "lucide-react-native/icons/shield-check";
import Sparkles from "lucide-react-native/icons/sparkles";
import UtensilsCrossed from "lucide-react-native/icons/utensils-crossed";

import { BrandMark } from "../src/components/BrandMark";
import { useAppState } from "../src/context/AppStateContext";
import { INTEREST_OPTIONS } from "../src/lib/personalization";
import type { UserInterestId } from "../src/lib/types";

function renderInterestIcon(id: UserInterestId, color: string) {
  switch (id) {
    case "fitness_gym":
      return <Dumbbell size={20} color={color} />;
    case "foodie":
      return <UtensilsCrossed size={20} color={color} />;
    case "health_conscious":
      return <HeartPulse size={20} color={color} />;
    case "caffeine_conscious":
      return <Coffee size={20} color={color} />;
  }
}

export default function OnboardingScreen() {
  const router = useRouter();
  const { preferences, updatePreferences, colors } = useAppState();
  const [selected, setSelected] = useState<UserInterestId[]>(preferences.interests);
  const [saving, setSaving] = useState(false);

  useEffect(() => {
    setSelected(preferences.interests);
  }, [preferences.interests]);

  function toggleInterest(id: UserInterestId) {
    setSelected((prev) =>
      prev.includes(id) ? prev.filter((item) => item !== id) : [...prev, id]
    );
  }

  async function finishOnboarding(interestsToSave: UserInterestId[]) {
    setSaving(true);
    try {
      await updatePreferences(interestsToSave, true);
      if (router.canGoBack()) {
        router.back();
      } else {
        router.replace("/(tabs)");
      }
    } finally {
      setSaving(false);
    }
  }

  return (
    <SafeAreaView
      edges={["bottom"]}
      style={[styles.safe, { backgroundColor: colors.background }]}
    >
      <ScrollView
        contentContainerStyle={styles.content}
        showsVerticalScrollIndicator={false}
      >
        <View style={styles.topRow}>
          <BrandMark compact />
          <Pressable
            onPress={() => void finishOnboarding([])}
            disabled={saving}
            accessibilityRole="button"
            accessibilityLabel="Skip personalization onboarding"
            style={styles.skipButton}
          >
            <Text style={[styles.skipText, { color: colors.mutedForeground }]}>
              Skip
            </Text>
          </Pressable>
        </View>

        <View
          style={[
            styles.badge,
            { backgroundColor: colors.accentSoft, borderColor: colors.border },
          ]}
        >
          <Sparkles size={14} color={colors.primary} />
          <Text style={[styles.badgeText, { color: colors.primary }]}>
            Tailored Post-Scan Highlights
          </Text>
        </View>

        <Text style={[styles.title, { color: colors.foreground }]}>
          What matters most to you?
        </Text>
        <Text style={[styles.subtitle, { color: colors.mutedForeground }]}>
          Pick one or more priorities so we highlight those facts first when
          you scan. You can change this anytime in the Guide tab.
        </Text>

        <View style={styles.cardList}>
          {INTEREST_OPTIONS.map((option) => {
            const isSelected = selected.includes(option.id);
            return (
              <Pressable
                key={option.id}
                onPress={() => toggleInterest(option.id)}
                accessibilityRole="checkbox"
                accessibilityState={{ checked: isSelected }}
                accessibilityLabel={option.label}
                style={({ pressed }) => [
                  styles.optionCard,
                  {
                    backgroundColor: isSelected ? colors.accentSoft : colors.surface,
                    borderColor: isSelected ? colors.primary : colors.border,
                    opacity: pressed ? 0.85 : 1,
                  },
                ]}
              >
                <View style={styles.optionHeader}>
                  <View
                    style={[
                      styles.iconWrap,
                      {
                        backgroundColor: isSelected
                          ? colors.primary
                          : colors.surfaceSubtle,
                      },
                    ]}
                  >
                    {renderInterestIcon(
                      option.id,
                      isSelected ? colors.primaryForeground : colors.primary
                    )}
                  </View>
                  <View style={styles.optionCopy}>
                    <Text style={[styles.optionTitle, { color: colors.foreground }]}>
                      {option.label}
                    </Text>
                    <Text
                      style={[styles.optionTagline, { color: colors.mutedForeground }]}
                    >
                      {option.tagline}
                    </Text>
                  </View>
                  <View
                    style={[
                      styles.checkCircle,
                      {
                        backgroundColor: isSelected
                          ? colors.primary
                          : colors.surfaceSubtle,
                        borderColor: isSelected ? colors.primary : colors.border,
                      },
                    ]}
                  >
                    {isSelected ? (
                      <Check size={14} color={colors.primaryForeground} strokeWidth={3} />
                    ) : null}
                  </View>
                </View>
                <Text
                  style={[styles.optionSummary, { color: colors.mutedForeground }]}
                >
                  {option.highlightSummary}
                </Text>
              </Pressable>
            );
          })}
        </View>

        <View
          style={[
            styles.disclaimerBox,
            { backgroundColor: colors.infoBg, borderColor: colors.infoBorder },
          ]}
        >
          <ShieldCheck size={18} color={colors.infoFg} style={styles.disclaimerIcon} />
          <View style={styles.disclaimerTextWrap}>
            <Text style={[styles.disclaimerTitle, { color: colors.infoFg }]}>
              Ratings Stay Consistent
            </Text>
            <Text style={[styles.disclaimerBody, { color: colors.infoFg }]}>
              Your priorities only change which highlights appear first. Food
              ratings, warnings, and allergen alerts remain unchanged.
            </Text>
          </View>
        </View>

        <Pressable
          onPress={() => void finishOnboarding(selected)}
          disabled={saving}
          accessibilityRole="button"
          style={({ pressed }) => [
            styles.primaryButton,
            {
              backgroundColor: colors.primary,
              opacity: pressed || saving ? 0.85 : 1,
            },
          ]}
        >
          <Text style={[styles.primaryButtonText, { color: colors.primaryForeground }]}>
            {saving
              ? "Saving preferences..."
              : selected.length > 0
                ? `Continue with ${selected.length} ${selected.length === 1 ? "priority" : "priorities"}`
                : "Continue with Balanced View"}
          </Text>
        </Pressable>

        {selected.length > 0 ? (
          <Pressable
            onPress={() => setSelected([])}
            disabled={saving}
            accessibilityRole="button"
            style={styles.clearButton}
          >
            <Text style={[styles.clearText, { color: colors.mutedForeground }]}>
              Clear selections (use balanced insights)
            </Text>
          </Pressable>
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
    padding: 20,
    paddingBottom: 36,
    gap: 14,
  },
  topRow: {
    flexDirection: "row",
    alignItems: "center",
    justifyContent: "space-between",
  },
  skipButton: {
    paddingVertical: 6,
    paddingHorizontal: 10,
  },
  skipText: {
    fontSize: 14,
    fontWeight: "600",
  },
  badge: {
    flexDirection: "row",
    alignItems: "center",
    alignSelf: "flex-start",
    gap: 6,
    paddingHorizontal: 10,
    paddingVertical: 5,
    borderRadius: 999,
    borderWidth: 1,
  },
  badgeText: {
    fontSize: 12,
    fontWeight: "700",
  },
  title: {
    fontSize: 24,
    fontWeight: "800",
    lineHeight: 30,
  },
  subtitle: {
    fontSize: 14,
    lineHeight: 20,
  },
  cardList: {
    gap: 10,
    marginTop: 4,
  },
  optionCard: {
    borderRadius: 16,
    borderWidth: 1.5,
    padding: 14,
    gap: 8,
  },
  optionHeader: {
    flexDirection: "row",
    alignItems: "center",
    gap: 12,
  },
  iconWrap: {
    width: 40,
    height: 40,
    borderRadius: 12,
    alignItems: "center",
    justifyContent: "center",
  },
  optionCopy: {
    flex: 1,
    gap: 2,
  },
  optionTitle: {
    fontSize: 15,
    fontWeight: "700",
  },
  optionTagline: {
    fontSize: 12,
    lineHeight: 16,
  },
  checkCircle: {
    width: 24,
    height: 24,
    borderRadius: 12,
    borderWidth: 1.5,
    alignItems: "center",
    justifyContent: "center",
  },
  optionSummary: {
    fontSize: 12,
    lineHeight: 17,
    paddingLeft: 52,
  },
  disclaimerBox: {
    flexDirection: "row",
    alignItems: "flex-start",
    gap: 10,
    borderRadius: 14,
    borderWidth: 1,
    padding: 12,
    marginTop: 4,
  },
  disclaimerIcon: {
    marginTop: 2,
  },
  disclaimerTextWrap: {
    flex: 1,
    gap: 3,
  },
  disclaimerTitle: {
    fontSize: 13,
    fontWeight: "700",
  },
  disclaimerBody: {
    fontSize: 12,
    lineHeight: 17,
  },
  primaryButton: {
    borderRadius: 14,
    paddingVertical: 15,
    alignItems: "center",
    justifyContent: "center",
    marginTop: 4,
  },
  primaryButtonText: {
    fontSize: 15,
    fontWeight: "700",
  },
  clearButton: {
    alignItems: "center",
    paddingVertical: 8,
  },
  clearText: {
    fontSize: 13,
    fontWeight: "600",
  },
});
