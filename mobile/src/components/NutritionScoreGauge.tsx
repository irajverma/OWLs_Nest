import React from "react";
import { StyleSheet, Text, View } from "react-native";
import Svg, { Circle, Defs, Line, LinearGradient, Path, Stop } from "react-native-svg";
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
const STROKE_WIDTH = 18;
const SEGMENT_DIVIDERS = [20, 40, 60, 80] as const;

function polarToCartesian(pct: number, radius: number = R): { x: number; y: number } {
  const clamped = Math.min(100, Math.max(0, pct));
  const angleRad = Math.PI * (1 - clamped / 100);
  return {
    x: CX + radius * Math.cos(angleRad),
    y: CY - radius * Math.sin(angleRad),
  };
}

function buildArcPath(startPct: number, endPct: number, radius: number = R): string {
  const start = polarToCartesian(startPct, radius);
  const end = polarToCartesian(endPct, radius);
  return `M ${start.x.toFixed(2)} ${start.y.toFixed(2)} A ${radius} ${radius} 0 0 1 ${end.x.toFixed(2)} ${end.y.toFixed(2)}`;
}

function gradeBadgeColors(grade: GradeBand | null): { bg: string; fg: string } {
  if (!grade) {
    return { bg: "#E0EDE1", fg: "#26342D" };
  }
  const fg = grade === "B" || grade === "C" || grade === "D" ? "#26342D" : "#FFFFFF";
  return { bg: GRADE_SCALE_BY_BAND[grade].lightStrokeHex, fg };
}

export function NutritionScoreGauge({ model }: NutritionScoreGaugeProps) {
  const { colors, resolvedThemeMode } = useAppState();
  const isDark = resolvedThemeMode === "dark";

  const pointerPos =
    model.scorePercent !== null ? polarToCartesian(model.scorePercent) : null;
  const pointerBase =
    model.scorePercent !== null ? polarToCartesian(model.scorePercent, R - 20) : null;
  const pointerTip =
    model.scorePercent !== null ? polarToCartesian(model.scorePercent, R + 10) : null;
  const intervalStart =
    model.minPercent !== null ? polarToCartesian(model.minPercent) : null;
  const intervalEnd =
    model.maxPercent !== null ? polarToCartesian(model.maxPercent) : null;

  const badgePalette = gradeBadgeColors(model.activeGrade);
  const hasScore = model.mode === "point" || model.mode === "interval";
  const needleColor = isDark ? "#F5F7EF" : "#26342D";

  return (
    <View style={styles.wrapper}>
      <Svg width="100%" height={176} viewBox="0 0 300 164">
        <Defs>
          <LinearGradient
            id="owlMobileScoreGradient"
            gradientUnits="userSpaceOnUse"
            x1={CX - R}
            y1={CY}
            x2={CX + R}
            y2={CY}
          >
            <Stop
              offset="0%"
              stopColor={
                isDark
                  ? GRADE_SCALE_BANDS_E_TO_A[0].darkStrokeHex
                  : GRADE_SCALE_BANDS_E_TO_A[0].lightStrokeHex
              }
            />
            <Stop
              offset="24%"
              stopColor={
                isDark
                  ? GRADE_SCALE_BANDS_E_TO_A[1].darkStrokeHex
                  : GRADE_SCALE_BANDS_E_TO_A[1].lightStrokeHex
              }
            />
            <Stop
              offset="50%"
              stopColor={
                isDark
                  ? GRADE_SCALE_BANDS_E_TO_A[2].darkStrokeHex
                  : GRADE_SCALE_BANDS_E_TO_A[2].lightStrokeHex
              }
            />
            <Stop
              offset="76%"
              stopColor={
                isDark
                  ? GRADE_SCALE_BANDS_E_TO_A[3].darkStrokeHex
                  : GRADE_SCALE_BANDS_E_TO_A[3].lightStrokeHex
              }
            />
            <Stop
              offset="100%"
              stopColor={
                isDark
                  ? GRADE_SCALE_BANDS_E_TO_A[4].darkStrokeHex
                  : GRADE_SCALE_BANDS_E_TO_A[4].lightStrokeHex
              }
            />
          </LinearGradient>
        </Defs>

        {/* Continuous gradient backdrop across the 0 -> 10 arc */}
        <Path
          d={buildArcPath(0, 100)}
          stroke="url(#owlMobileScoreGradient)"
          strokeWidth={STROKE_WIDTH}
          strokeLinecap="round"
          strokeOpacity={hasScore ? 0.3 : 0.22}
          fill="none"
        />

        {model.mode === "point" && model.scorePercent !== null && (
          <Path
            d={buildArcPath(0, Math.max(2, model.scorePercent))}
            stroke="url(#owlMobileScoreGradient)"
            strokeWidth={STROKE_WIDTH}
            strokeLinecap="round"
            strokeOpacity={0.98}
            fill="none"
          />
        )}

        {model.mode === "interval" &&
          model.minPercent !== null &&
          model.maxPercent !== null && (
            <Path
              d={buildArcPath(
                Math.min(model.minPercent, model.maxPercent),
                Math.max(model.minPercent, model.maxPercent)
              )}
              stroke="url(#owlMobileScoreGradient)"
              strokeWidth={STROKE_WIDTH}
              strokeLinecap="butt"
              strokeOpacity={0.98}
              fill="none"
            />
          )}

        {SEGMENT_DIVIDERS.map((dividerPct) => {
          const inner = polarToCartesian(dividerPct, R - STROKE_WIDTH / 2 - 1);
          const outer = polarToCartesian(dividerPct, R + STROKE_WIDTH / 2 + 1);
          return (
            <Line
              key={dividerPct}
              x1={inner.x}
              y1={inner.y}
              x2={outer.x}
              y2={outer.y}
              stroke={colors.surface}
              strokeWidth={2.5}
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
                d={buildArcPath(model.minPercent, model.maxPercent, R + 13)}
                stroke={needleColor}
                strokeWidth={3.5}
                strokeLinecap="round"
                fill="none"
              />
              <Circle
                cx={intervalStart.x}
                cy={intervalStart.y}
                r={5.5}
                fill={colors.surface}
                stroke={needleColor}
                strokeWidth={2.5}
              />
              <Circle
                cx={intervalEnd.x}
                cy={intervalEnd.y}
                r={5.5}
                fill={colors.surface}
                stroke={needleColor}
                strokeWidth={2.5}
              />
            </>
          )}

        {model.mode === "point" && pointerPos && pointerBase && pointerTip && (
          <>
            <Line
              x1={pointerBase.x}
              y1={pointerBase.y}
              x2={pointerTip.x}
              y2={pointerTip.y}
              stroke={needleColor}
              strokeWidth={3.25}
              strokeLinecap="round"
            />
            <Circle
              cx={pointerPos.x}
              cy={pointerPos.y}
              r={7}
              fill={colors.surface}
              stroke={needleColor}
              strokeWidth={3}
            />
            <Circle cx={pointerPos.x} cy={pointerPos.y} r={2.5} fill="#14564A" />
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
