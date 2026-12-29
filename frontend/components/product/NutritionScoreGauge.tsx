import { useId } from "react";
import {
  GRADE_SCALE_BANDS_E_TO_A,
  GRADE_SCALE_BY_BAND,
} from "@/lib/formatters";
import type { GaugeDisplayModel } from "@/lib/product-view";

interface NutritionScoreGaugeProps {
  model: GaugeDisplayModel;
}

const CX = 160;
const CY = 152;
const RADIUS = 108;
const STROKE_WIDTH = 22;
const SEGMENT_DIVIDERS = [20, 40, 60, 80] as const;

function pointOnArc(
  scorePercent: number,
  radius: number = RADIUS
): { x: number; y: number; theta: number } {
  const clamped = Math.min(100, Math.max(0, scorePercent));
  const theta = Math.PI * (1 - clamped / 100);
  return {
    x: Number((CX + radius * Math.cos(theta)).toFixed(2)),
    y: Number((CY - radius * Math.sin(theta)).toFixed(2)),
    theta,
  };
}

function describeArc(
  startPercent: number,
  endPercent: number,
  radius: number = RADIUS
): string {
  const start = pointOnArc(startPercent, radius);
  const end = pointOnArc(endPercent, radius);
  return `M ${start.x} ${start.y} A ${radius} ${radius} 0 0 1 ${end.x} ${end.y}`;
}

export function NutritionScoreGauge({ model }: NutritionScoreGaugeProps) {
  const rawGradientId = useId();
  const gradientId = `owl-score-arc-${rawGradientId.replace(/[^a-zA-Z0-9_-]/g, "")}`;

  const hasPoint = model.mode === "point" && model.scorePercent !== null;
  const hasInterval =
    model.mode === "interval" &&
    model.minPercent !== null &&
    model.maxPercent !== null;

  const pointMarker = hasPoint ? pointOnArc(model.scorePercent!, RADIUS) : null;
  const pointBase = hasPoint ? pointOnArc(model.scorePercent!, RADIUS - 24) : null;
  const pointTip = hasPoint ? pointOnArc(model.scorePercent!, RADIUS + 12) : null;

  const intervalMinPt = hasInterval ? pointOnArc(model.minPercent!, RADIUS) : null;
  const intervalMaxPt = hasInterval ? pointOnArc(model.maxPercent!, RADIUS) : null;
  const safeMin = hasInterval ? Math.min(model.minPercent!, model.maxPercent!) : 0;
  const safeMax = hasInterval ? Math.max(model.minPercent!, model.maxPercent!) : 0;

  const ariaLabel =
    model.mode === "point"
      ? `Nutrition rating: ${model.centerValueText} out of 10, ${model.gradeText ?? ""}`
      : model.mode === "interval"
        ? `Nutrition rating range: ${model.centerValueText} out of 10, ${model.gradeText ?? ""}`
        : "Nutrition rating: Not enough reliable data to rate";

  const activeBandSpec = model.activeGrade
    ? GRADE_SCALE_BY_BAND[model.activeGrade]
    : null;

  const hasScore = model.mode === "point" || model.mode === "interval";
  const trackOpacity = hasScore ? 0.3 : 0.2;

  return (
    <div className="min-w-0 flex flex-col items-center">
      <div
        role="img"
        aria-label={ariaLabel}
        className="relative mx-auto w-full max-w-[330px] select-none"
      >
        <svg
          viewBox="0 0 320 186"
          className="block h-auto w-full overflow-visible"
          aria-hidden="true"
        >
          <defs>
            <linearGradient
              id={gradientId}
              gradientUnits="userSpaceOnUse"
              x1={CX - RADIUS}
              y1={CY}
              x2={CX + RADIUS}
              y2={CY}
            >
              <stop offset="0%" stopColor={GRADE_SCALE_BANDS_E_TO_A[0].lightStrokeHex} />
              <stop offset="24%" stopColor={GRADE_SCALE_BANDS_E_TO_A[1].lightStrokeHex} />
              <stop offset="50%" stopColor={GRADE_SCALE_BANDS_E_TO_A[2].lightStrokeHex} />
              <stop offset="76%" stopColor={GRADE_SCALE_BANDS_E_TO_A[3].lightStrokeHex} />
              <stop offset="100%" stopColor={GRADE_SCALE_BANDS_E_TO_A[4].lightStrokeHex} />
            </linearGradient>
          </defs>

          {/* Subtle inner reference halo */}
          <path
            d={describeArc(0, 100, RADIUS - 19)}
            fill="none"
            className="stroke-border/70"
            strokeWidth={1.25}
            strokeDasharray="3 4"
          />

          {/* Continuous gradient backdrop across the 0 -> 10 arc */}
          <path
            d={describeArc(0, 100)}
            fill="none"
            stroke={`url(#${gradientId})`}
            strokeWidth={STROKE_WIDTH}
            strokeLinecap="round"
            opacity={trackOpacity}
          />

          {/* Emphasized active arc region (point fill up to score, or active bands / interval) */}
          {model.mode === "point" && model.scorePercent !== null && (
            <path
              d={describeArc(0, Math.max(2, model.scorePercent))}
              fill="none"
              stroke={`url(#${gradientId})`}
              strokeWidth={STROKE_WIDTH}
              strokeLinecap="round"
              opacity={0.98}
            />
          )}

          {model.mode === "interval" &&
            (safeMax > safeMin ? (
              <path
                d={describeArc(safeMin, safeMax)}
                fill="none"
                stroke={`url(#${gradientId})`}
                strokeWidth={STROKE_WIDTH + 1}
                strokeLinecap="butt"
                opacity={0.98}
              />
            ) : (
              GRADE_SCALE_BANDS_E_TO_A.filter((band) =>
                model.intervalGrades.includes(band.grade)
              ).map((band) => (
                <path
                  key={band.grade}
                  d={describeArc(band.min, band.max)}
                  fill="none"
                  stroke={`url(#${gradientId})`}
                  strokeWidth={STROKE_WIDTH + 1}
                  strokeLinecap="butt"
                  opacity={0.98}
                />
              ))
            ))}

          {/* Clean white separators marking the 2, 4, 6, 8 thresholds */}
          {SEGMENT_DIVIDERS.map((dividerPct) => {
            const inner = pointOnArc(dividerPct, RADIUS - STROKE_WIDTH / 2 - 1);
            const outer = pointOnArc(dividerPct, RADIUS + STROKE_WIDTH / 2 + 1);
            return (
              <line
                key={dividerPct}
                x1={inner.x}
                y1={inner.y}
                x2={outer.x}
                y2={outer.y}
                strokeWidth={2.5}
                className="stroke-card"
              />
            );
          })}

          {hasInterval && safeMax > safeMin && (
            <path
              d={describeArc(safeMin, safeMax, RADIUS + 15)}
              fill="none"
              strokeWidth={3.5}
              strokeLinecap="round"
              className="stroke-[#26342D]/80 dark:stroke-[#F5F7EF]/85"
            />
          )}

          {pointMarker && pointBase && pointTip && (
            <g>
              <line
                x1={pointBase.x}
                y1={pointBase.y}
                x2={pointTip.x}
                y2={pointTip.y}
                strokeWidth={3.5}
                strokeLinecap="round"
                className="stroke-[#26342D] dark:stroke-[#F5F7EF]"
              />
              <circle
                cx={pointMarker.x}
                cy={pointMarker.y}
                r={7}
                className="fill-card stroke-[#26342D] dark:stroke-[#F5F7EF]"
                strokeWidth={3.25}
              />
              <circle
                cx={pointMarker.x}
                cy={pointMarker.y}
                r={2.5}
                className="fill-[#14564A] dark:fill-[#9AC5AD]"
              />
            </g>
          )}

          {intervalMinPt && intervalMaxPt && (
            <g>
              <circle
                cx={intervalMinPt.x}
                cy={intervalMinPt.y}
                r={5.5}
                className="fill-card stroke-[#26342D] dark:stroke-[#F5F7EF]"
                strokeWidth={2.5}
              />
              <circle
                cx={intervalMaxPt.x}
                cy={intervalMaxPt.y}
                r={5.5}
                className="fill-card stroke-[#26342D] dark:stroke-[#F5F7EF]"
                strokeWidth={2.5}
              />
            </g>
          )}

          {/* 0 and 10 scale endpoints */}
          <text
            x={CX - RADIUS}
            y={CY + 24}
            textAnchor="middle"
            className="font-mono text-[11px] font-semibold fill-muted-foreground"
          >
            0
          </text>
          <text
            x={CX + RADIUS}
            y={CY + 24}
            textAnchor="middle"
            className="font-mono text-[11px] font-semibold fill-muted-foreground"
          >
            10
          </text>
        </svg>

        {/* Centered 0–10 score readout or clear neutral unrated state */}
        <div className="pointer-events-none absolute inset-x-8 bottom-6 flex flex-col items-center justify-end text-center">
          {(model.mode === "point" || model.mode === "interval") && (
            <>
              <div className="flex items-baseline justify-center gap-1">
                <span className="font-mono text-3xl font-extrabold tracking-tight text-foreground tabular-nums sm:text-4xl wrap-anywhere">
                  {model.centerValueText}
                </span>
                {model.centerUnitText && (
                  <span className="font-mono text-sm font-bold text-muted-foreground">
                    {model.centerUnitText}
                  </span>
                )}
              </div>
              {model.gradeText && (
                <span
                  className={`mt-1.5 inline-flex items-center rounded-full px-3 py-0.5 font-heading text-xs font-extrabold shadow-2xs ring-2 ${
                    activeBandSpec
                      ? `${activeBandSpec.badgeClass} ${activeBandSpec.ringClass}`
                      : "bg-primary text-primary-foreground ring-primary/25"
                  }`}
                >
                  {model.gradeText}
                </span>
              )}
            </>
          )}

          {(model.mode === "withheld" || model.mode === "unavailable") && (
            <>
              <span className="rounded-full border border-border bg-card px-3.5 py-1 font-heading text-xs font-bold text-foreground shadow-2xs">
                {model.centerValueText}
              </span>
              <span className="mt-1.5 max-w-[190px] text-[11px] font-medium leading-tight text-muted-foreground wrap-anywhere">
                {model.gradeText}
              </span>
            </>
          )}
        </div>
      </div>
    </div>
  );
}
