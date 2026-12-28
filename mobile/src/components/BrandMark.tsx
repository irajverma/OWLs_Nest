import React from "react";
import { Image, StyleSheet, Text, View } from "react-native";
import { useAppState } from "../context/AppStateContext";

export function BrandMark({ compact = false }: { compact?: boolean }) {
  const { colors } = useAppState();
  return (
    <View style={styles.row}>
      <Image
        source={require("../../assets/icon.png")}
        style={compact ? styles.iconCompact : styles.icon}
        accessibilityLabel="OWL's Nest emblem"
      />
      <View>
        <Text style={[styles.wordmark, { color: colors.primary }]}>
          OWL’s <Text style={{ color: colors.apricot }}>NEST</Text>
        </Text>
        {!compact && (
          <Text style={[styles.tagline, { color: colors.mutedForeground }]}>
            Nutrition &amp; Label Intelligence
          </Text>
        )}
      </View>
    </View>
  );
}

const styles = StyleSheet.create({
  row: {
    flexDirection: "row",
    alignItems: "center",
    gap: 10,
  },
  icon: {
    width: 38,
    height: 38,
    borderRadius: 10,
  },
  iconCompact: {
    width: 28,
    height: 28,
    borderRadius: 8,
  },
  wordmark: {
    fontSize: 17,
    fontWeight: "900",
    letterSpacing: -0.3,
  },
  tagline: {
    fontSize: 11,
    fontWeight: "600",
  },
});
