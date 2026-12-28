import React from "react";
import { StyleSheet, Text, View } from "react-native";
import Svg, { Circle, Path } from "react-native-svg";
import { useAppState } from "../context/AppStateContext";
import {
  GRADE_SCALE_BANDS_E_TO_A,
  GRADE_SCALE_BY_BAND,
} from "../lib/formatters";
import type { GaugeDisplayModel } from "../lib/product-view";
import type { GradeBand } from "../lib/types";

interface NutritionScoreGaugeProps {
  model: GaugeDisplayModel;
}

const CX = 150;
const CY = 136;
const R = 104;

function polarToCartesian(pct: number, radius: number = R): { x: number; y: number } {
  const clamped = Math.min(100, Math.max(0, pct));
  const angleRad = Math.PI * (1 - clamped / 100);
  return {
    x: CX + radius * Math.cos(angleRad),
    y: CY - radius * Math.sin(angleRad),
  };
}

function buildArcPath(startPct: number, endPct: number): string {
  const start = polarToCartesian(startPct);
  const end = polarToCartesian(endPct);
  return `M ${start.x.toFixed(2)} ${start.y.toFixed(2)} A ${R} ${R} 0 0 1 ${end.x.toFixed(2)} ${end.y.toFixed(2)}`;
}

function gradeBadgeColors(grade: GradeBand | null): { bg: string; fg: string } {
  if (!grade) {
    return { bg: "#E0EDE1", fg: "#26342D" };
  }
  const fg = grade === "C" || grade === "D" ? "#111827" : "#FFFFFF";
  return { bg: GRADE_SCALE_BY_BAND[grade].lightStrokeHex, fg };
}

export function NutritionScoreGauge({ model }: NutritionScoreGaugeProps) {
  const { colors, resolvedThemeMode } = useAppState();
  const isDark = resolvedThemeMode === "dark";

  const pointerPos =
    model.scorePercent !== null ? polarToCartesian(model.scorePercent) : null;
  const intervalStart =
    model.minPercent !== null ? polarToCartesian(model.minPercent) : null;
  const intervalEnd =
    model.maxPercent !== null ? polarToCartesian(model.maxPercent) : null;

  const badgePalette = gradeBadgeColors(model.activeGrade);

  return (
    <View style={styles.wrapper}>
      <Svg width="100%" height={176} viewBox="0 0 300 164">
        {GRADE_SCALE_BANDS_E_TO_A.map((band) => {
          const isHighlighted =
            model.activeGrade === band.grade ||
            model.intervalGrades.includes(band.grade);
          const stroke = isDark ? band.darkStrokeHex : band.lightStrokeHex;
          const opacity =
            model.mode === "withheld" || model.mode === "unavailable"
              ? 0.25
              : isHighlighted
                ? 1
                : 0.45;
          return (
            <Path
              key={band.grade}
              d={buildArcPath(band.arcStart, band.arcEnd)}
              stroke={stroke}
              strokeWidth={isHighlighted ? 18 : 14}
              strokeLinecap="round"
              strokeOpacity={opacity}
              fill="none"
            />
          );
        })}

        {model.mode === "interval" &&
          model.minPercent !== null &&
          model.maxPercent !== null &&
          intervalStart &&
          intervalEnd && (
            <>
              <Path
                d={buildArcPath(model.minPercent, model.maxPercent)}
                stroke={colors.foreground}
                strokeWidth={5}
                strokeLinecap="round"
                fill="none"
              />
              <Circle
                cx={intervalStart.x}
                cy={intervalStart.y}
                r={6}
                fill={colors.surface}
                stroke={colors.foreground}
                strokeWidth={2.5}
              />
              <Circle
                cx={intervalEnd.x}
                cy={intervalEnd.y}
                r={6}
                fill={colors.surface}
                stroke={colors.foreground}
                strokeWidth={2.5}
              />
            </>
          )}

        {model.mode === "point" && pointerPos && (
          <>
            <Circle
              cx={pointerPos.x}
              cy={pointerPos.y}
              r={10}
              fill={colors.surface}
              stroke={colors.foreground}
              strokeWidth={3}
            />
            <Circle cx={pointerPos.x} cy={pointerPos.y} r={4} fill={colors.foreground} />
          </>
        )}
      </Svg>

      <View style={styles.centerOverlay} pointerEvents="none">
        <Text
          style={[
            styles.centerValue,
            {
              color:
                model.mode === "withheld" || model.mode === "unavailable"
                  ? colors.mutedForeground
                  : colors.foreground,
              fontSize:
                model.mode === "interval"
                  ? 22
                  : model.mode === "withheld" || model.mode === "unavailable"
                    ? 18
                    : 34,
            },
          ]}
        >
          {model.centerValueText}
        </Text>
        {model.centerUnitText && (
          <Text style={[styles.centerUnit, { color: colors.mutedForeground }]}>
            {model.centerUnitText}
          </Text>
        )}
        {model.gradeText && (
          <View
            style={[
              styles.gradePill,
              {
                backgroundColor:
                  model.activeGrade !== null ? badgePalette.bg : colors.surfaceSubtle,
                borderColor: colors.border,
              },
            ]}
          >
            <Text
              style={[
                styles.gradePillText,
                {
                  color:
                    model.activeGrade !== null ? badgePalette.fg : colors.foreground,
                },
              ]}
            >
              {model.gradeText}
            </Text>
          </View>
        )}
      </View>

      <View style={styles.endpointsRow}>
        <Text style={[styles.endpointText, { color: colors.mutedForeground }]}>
          0 (Low)
        </Text>
        <Text style={[styles.endpointText, { color: colors.mutedForeground }]}>
          10 (Strong)
        </Text>
      </View>
    </View>
  );
}

const styles = StyleSheet.create({
  wrapper: {
    alignItems: "center",
    position: "relative",
    width: "100%",
  },
  centerOverlay: {
    position: "absolute",
    top: 62,
    alignItems: "center",
    justifyContent: "center",
  },
  centerValue: {
    fontWeight: "800",
    letterSpacing: -0.5,
  },
  centerUnit: {
    fontSize: 12,
    fontWeight: "600",
    marginTop: 1,
  },
  gradePill: {
    marginTop: 6,
    paddingHorizontal: 12,
    paddingVertical: 4,
    borderRadius: 999,
    borderWidth: 1,
  },
  gradePillText: {
    fontSize: 12,
    fontWeight: "800",
  },
  endpointsRow: {
    width: "100%",
    flexDirection: "row",
    justifyContent: "space-between",
    paddingHorizontal: 18,
    marginTop: -6,
  },
  endpointText: {
    fontSize: 11,
    fontWeight: "600",
  },
});
