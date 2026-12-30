import React from "react";
import { StyleSheet, Text, View } from "react-native";
import AlertTriangle from "lucide-react-native/icons/alert-triangle";
import CheckCircle2 from "lucide-react-native/icons/check-circle-2";
import Info from "lucide-react-native/icons/info";
import ShieldAlert from "lucide-react-native/icons/shield-alert";
import { useAppState } from "../context/AppStateContext";
import type { ConsumerWarning } from "../lib/warnings";

interface ConsumerWarningsCardProps {
  warnings: readonly ConsumerWarning[];
  compact?: boolean;
}

export function ConsumerWarningsCard({
  warnings,
  compact = false,
}: ConsumerWarningsCardProps) {
  const { colors } = useAppState();

  if (warnings.length === 0) {
    return (
      <View
        style={[
          styles.emptyRow,
          { backgroundColor: colors.successBg, borderColor: colors.successBorder },
        ]}
      >
        <CheckCircle2 size={16} color={colors.successFg} />
        <View style={styles.copy}>
          <Text style={[styles.title, { color: colors.foreground }]}>
            No major label warnings detected
          </Text>
          <Text style={[styles.detail, { color: colors.mutedForeground }]}>
            Available fields did not trigger high sodium, sugar, saturated fat,
            allergen, or data conflict alerts. Always verify the package label.
          </Text>
        </View>
      </View>
    );
  }

  return (
    <View style={styles.list}>
      {warnings.map((warning) => {
        const isHigh = warning.severity === "high";
        const isMedium = warning.severity === "medium";
        const bg = isHigh
          ? colors.dangerBg
          : isMedium
            ? colors.warningBg
            : colors.surfaceSubtle;
        const border = isHigh
          ? colors.dangerBorder
          : isMedium
            ? colors.warningBorder
            : colors.border;
        const iconColor = isHigh
          ? colors.dangerFg
          : isMedium
            ? colors.warningFg
            : colors.primary;

        return (
          <View
            key={warning.id}
            style={[
              styles.itemRow,
              {
                backgroundColor: bg,
                borderColor: border,
                paddingVertical: compact ? 9 : 11,
              },
            ]}
          >
            {isHigh ? (
              <ShieldAlert size={16} color={iconColor} style={styles.icon} />
            ) : isMedium ? (
              <AlertTriangle size={16} color={iconColor} style={styles.icon} />
            ) : (
              <Info size={16} color={iconColor} style={styles.icon} />
            )}
            <View style={styles.copy}>
              <View style={styles.titleRow}>
                <Text style={[styles.title, { color: colors.foreground }]}>
                  {warning.title}
                </Text>
                <View
                  style={[
                    styles.evidencePill,
                    {
                      backgroundColor: colors.surface,
                      borderColor: colors.border,
                    },
                  ]}
                >
                  <Text style={[styles.evidenceText, { color: colors.mutedForeground }]}>
                    {warning.evidenceLabel}
                  </Text>
                </View>
              </View>
              {!compact && (
                <Text style={[styles.detail, { color: colors.mutedForeground }]}>
                  {warning.detail}
                </Text>
              )}
            </View>
          </View>
        );
      })}
    </View>
  );
}

const styles = StyleSheet.create({
  list: { gap: 8 },
  emptyRow: {
    flexDirection: "row",
    alignItems: "flex-start",
    gap: 10,
    borderRadius: 14,
    borderWidth: 1,
    padding: 12,
  },
  itemRow: {
    flexDirection: "row",
    alignItems: "flex-start",
    gap: 10,
    borderRadius: 14,
    borderWidth: 1,
    paddingHorizontal: 12,
  },
  icon: { marginTop: 2 },
  copy: { flex: 1, gap: 4 },
  titleRow: {
    flexDirection: "row",
    flexWrap: "wrap",
    alignItems: "center",
    justifyContent: "space-between",
    gap: 6,
  },
  title: { flexShrink: 1, fontSize: 13, fontWeight: "700" },
  evidencePill: {
    borderRadius: 999,
    borderWidth: 1,
    paddingHorizontal: 8,
    paddingVertical: 2,
  },
  evidenceText: { fontSize: 10, fontWeight: "700" },
  detail: { fontSize: 12, lineHeight: 17 },
});
