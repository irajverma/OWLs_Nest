import React from "react";
import { Pressable, StyleSheet, Text, View } from "react-native";
import { useRouter } from "expo-router";
import { SlidersHorizontal, Sparkles } from "lucide-react-native";
import { useAppState } from "../context/AppStateContext";
import { getInterestLabel } from "../lib/personalization";
import type { PersonalizedInsight } from "../lib/types";

interface PersonalizedInsightsCardProps {
  insights: PersonalizedInsight[];
}

export function PersonalizedInsightsCard({
  insights,
}: PersonalizedInsightsCardProps) {
  const router = useRouter();
  const { colors, preferences } = useAppState();

  return (
    <View
      style={[
        styles.card,
        { backgroundColor: colors.surface, borderColor: colors.border },
      ]}
    >
      <View style={styles.headerRow}>
        <View style={styles.titleRow}>
          <Sparkles size={16} color={colors.primary} />
          <Text style={[styles.sectionTitle, { color: colors.foreground }]}>
            Your Top 4 Insights
          </Text>
        </View>
        <Pressable
          onPress={() => router.push("/onboarding")}
          style={[
            styles.editChip,
            { backgroundColor: colors.accentSoft, borderColor: colors.border },
          ]}
        >
          <SlidersHorizontal size={12} color={colors.primary} />
          <Text style={[styles.editChipText, { color: colors.primary }]}>
            {preferences.interests.length > 0 ? "Tailored" : "Personalize"}
          </Text>
        </Pressable>
      </View>

      <Text style={[styles.subCaption, { color: colors.mutedForeground }]}>
        Prioritized for{" "}
        {preferences.interests.length > 0
          ? preferences.interests.map((id) => getInterestLabel(id)).join(" + ")
          : "balanced nutrition"}
        . Preferences reorder mobile highlights only and never alter OWL&apos;s
        0–10 nutrition ratings.
      </Text>

      <View style={styles.grid}>
        {insights.map((item) => {
          const borderColor =
            item.tone === "danger"
              ? colors.dangerBorder
              : item.tone === "warning"
                ? colors.warningBorder
                : item.tone === "positive"
                  ? colors.successBorder
                  : colors.border;
          const bgColor =
            item.tone === "danger"
              ? colors.dangerBg
              : item.tone === "warning"
                ? colors.warningBg
                : item.tone === "positive"
                  ? colors.successBg
                  : colors.surfaceSubtle;
          const valueColor =
            item.tone === "danger"
              ? colors.dangerFg
              : item.tone === "warning"
                ? colors.warningFg
                : item.tone === "positive"
                  ? colors.successFg
                  : item.tone === "muted"
                    ? colors.mutedForeground
                    : colors.foreground;

          return (
            <View
              key={item.id}
              style={[
                styles.tile,
                { backgroundColor: bgColor, borderColor },
              ]}
            >
              <View style={styles.tileHeader}>
                <Text style={[styles.tileCategory, { color: colors.mutedForeground }]}>
                  {item.categoryLabel}
                </Text>
                <Text
                  style={[styles.matchTag, { color: colors.primary }]}
                  numberOfLines={1}
                >
                  {getInterestLabel(item.matchedInterest)}
                </Text>
              </View>
              <Text style={[styles.tileTitle, { color: colors.foreground }]}>
                {item.title}
              </Text>
              <Text
                style={[styles.tileValue, { color: valueColor }]}
                numberOfLines={2}
              >
                {item.valueText}
              </Text>
              <Text
                style={[styles.tileDetail, { color: colors.mutedForeground }]}
                numberOfLines={2}
              >
                {item.detailText}
              </Text>
            </View>
          );
        })}
      </View>
    </View>
  );
}

const styles = StyleSheet.create({
  card: {
    borderRadius: 20,
    borderWidth: 1,
    padding: 16,
    gap: 10,
  },
  headerRow: {
    flexDirection: "row",
    alignItems: "center",
    justifyContent: "space-between",
    gap: 8,
  },
  titleRow: {
    flexDirection: "row",
    alignItems: "center",
    gap: 6,
  },
  sectionTitle: {
    fontSize: 16,
    fontWeight: "800",
  },
  editChip: {
    flexDirection: "row",
    alignItems: "center",
    gap: 4,
    paddingHorizontal: 10,
    paddingVertical: 5,
    borderRadius: 999,
    borderWidth: 1,
  },
  editChipText: {
    fontSize: 11,
    fontWeight: "700",
  },
  subCaption: {
    fontSize: 12,
    lineHeight: 17,
  },
  grid: {
    flexDirection: "row",
    flexWrap: "wrap",
    gap: 10,
    marginTop: 2,
  },
  tile: {
    width: "48%",
    flexGrow: 1,
    borderRadius: 14,
    borderWidth: 1,
    padding: 12,
    gap: 4,
  },
  tileHeader: {
    flexDirection: "row",
    justifyContent: "space-between",
    gap: 4,
  },
  tileCategory: {
    fontSize: 10,
    fontWeight: "700",
    textTransform: "uppercase",
  },
  matchTag: {
    fontSize: 10,
    fontWeight: "700",
    maxWidth: "52%",
  },
  tileTitle: {
    fontSize: 12,
    fontWeight: "700",
  },
  tileValue: {
    fontSize: 15,
    fontWeight: "800",
  },
  tileDetail: {
    fontSize: 11,
    lineHeight: 15,
  },
});
