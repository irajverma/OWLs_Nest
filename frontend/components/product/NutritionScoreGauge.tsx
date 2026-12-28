import {
  GRADE_SCALE_BANDS_E_TO_A,
  GRADE_SCALE_BY_BAND,
} from "@/lib/formatters";
import type { GaugeDisplayModel } from "@/lib/product-view";
import type { GradeBand } from "@/lib/types";

interface NutritionScoreGaugeProps {
  model: GaugeDisplayModel;
}

const CX = 160;
const CY = 152;
const RADIUS = 108;
const LABEL_RADIUS = 132;
const STROKE_WIDTH = 20;

const BAND_STROKE_CLASSES: Readonly<Record<GradeBand, string>> = {
  E: "stroke-[#DC2626] dark:stroke-[#EF4444]",
  D: "stroke-[#EA580C] dark:stroke-[#F97316]",
  C: "stroke-[#EAB308] dark:stroke-[#FACC15]",
  B: "stroke-[#2563EB] dark:stroke-[#3B82F6]",
  A: "stroke-[#15803D] dark:stroke-[#22C55E]",
};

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

function describeArc(startPercent: number, endPercent: number, radius: number = RADIUS): string {
  const start = pointOnArc(startPercent, radius);
  const end = pointOnArc(endPercent, radius);
  return `M ${start.x} ${start.y} A ${radius} ${radius} 0 0 1 ${end.x} ${end.y}`;
}

export function NutritionScoreGauge({ model }: NutritionScoreGaugeProps) {
  const hasPoint = model.mode === "point" && model.scorePercent !== null;
  const hasInterval =
    model.mode === "interval" &&
    model.minPercent !== null &&
    model.maxPercent !== null;

  const pointMarker = hasPoint ? pointOnArc(model.scorePercent!, RADIUS) : null;
  const pointInner = hasPoint ? pointOnArc(model.scorePercent!, RADIUS - 19) : null;
  const pointOuter = hasPoint ? pointOnArc(model.scorePercent!, RADIUS + 8) : null;

  const intervalMinPt = hasInterval ? pointOnArc(model.minPercent!, RADIUS) : null;
  const intervalMaxPt = hasInterval ? pointOnArc(model.maxPercent!, RADIUS) : null;
  const safeMin = hasInterval ? Math.min(model.minPercent!, model.maxPercent!) : 0;
  const safeMax = hasInterval ? Math.max(model.minPercent!, model.maxPercent!) : 0;

  const ariaLabel =
    model.mode === "point"
      ? `Nutrition score gauge: ${model.centerValueText} out of 100, ${model.gradeText ?? ""}`
      : model.mode === "interval"
        ? `Nutrition score gauge range: ${model.centerValueText} out of 100, ${model.gradeText ?? ""}`
        : model.mode === "withheld"
          ? "Nutrition score gauge: score withheld by quality gates"
          : "Nutrition score gauge: score not available yet";

  const activeGradeSpec = model.activeGrade
    ? GRADE_SCALE_BY_BAND[model.activeGrade]
    : null;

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
          {/* Subtle inner reference halo */}
          <path
            d={describeArc(0, 100, RADIUS - 17)}
            fill="none"
            className="stroke-border/65"
            strokeWidth={1.25}
            strokeDasharray="3 4"
          />

          {/* Five distinct E (Red) -> D (Orange) -> C (Yellow) -> B (Blue) -> A (Green) segments */}
          {GRADE_SCALE_BANDS_E_TO_A.map((band) => {
            const isHighlighted =
              model.mode === "point"
                ? model.activeGrade === band.grade
                : model.mode === "interval"
                  ? model.intervalGrades.includes(band.grade)
                  : false;
            const opacityClass =
              model.mode === "point" || model.mode === "interval"
                ? isHighlighted
                  ? "opacity-100"
                  : "opacity-35"
                : "opacity-28";

            return (
              <path
                key={band.grade}
                d={describeArc(band.arcStart, band.arcEnd)}
                fill="none"
                strokeWidth={isHighlighted ? STROKE_WIDTH + 2 : STROKE_WIDTH}
                strokeLinecap="butt"
                className={`${BAND_STROKE_CLASSES[band.grade]} ${opacityClass} transition-all duration-300`}
              />
            );
          })}

          {/* Interval active span highlight */}
          {hasInterval && safeMax > safeMin && (
            <path
              d={describeArc(safeMin, safeMax, RADIUS + 14)}
              fill="none"
              strokeWidth={4}
              strokeLinecap="round"
              className="stroke-foreground/75"
            />
          )}

          {/* Point score radial pointer tick + arc marker puck */}
          {pointMarker && pointInner && pointOuter && (
            <g>
              <line
                x1={pointInner.x}
                y1={pointInner.y}
                x2={pointOuter.x}
                y2={pointOuter.y}
                strokeWidth={3}
                strokeLinecap="round"
                className="stroke-foreground"
              />
              <circle
                cx={pointMarker.x}
                cy={pointMarker.y}
                r={7}
                className="fill-card stroke-foreground"
                strokeWidth={3}
              />
            </g>
          )}

          {/* Interval dual endpoint markers */}
          {intervalMinPt && intervalMaxPt && (
            <g>
              <circle
                cx={intervalMinPt.x}
                cy={intervalMinPt.y}
                r={5.5}
                className="fill-card stroke-foreground"
                strokeWidth={2.5}
              />
              <circle
                cx={intervalMaxPt.x}
                cy={intervalMaxPt.y}
                r={5.5}
                className="fill-card stroke-foreground"
                strokeWidth={2.5}
              />
            </g>
          )}

          {/* Outer grade letter ticks: E, D, C, B, A */}
          {GRADE_SCALE_BANDS_E_TO_A.map((band) => {
            const mid = pointOnArc((band.min + Math.min(100, band.max)) / 2, LABEL_RADIUS);
            const isCurrent =
              model.activeGrade === band.grade ||
              model.intervalGrades.includes(band.grade);
            return (
              <text
                key={`label-${band.grade}`}
                x={mid.x}
                y={mid.y}
                textAnchor="middle"
                dominantBaseline="central"
                className={`font-heading text-[11px] font-bold ${
                  isCurrent ? "fill-foreground" : "fill-muted-foreground"
                }`}
              >
                {band.grade}
              </text>
            );
          })}

          {/* 0 and 100 scale endpoints */}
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
            100
          </text>
        </svg>

        {/* Centered numeric score, grade pill, or honest withheld/unavailable readout */}
        <div className="pointer-events-none absolute inset-x-10 bottom-6 flex flex-col items-center justify-end text-center">
          {(model.mode === "point" || model.mode === "interval") && (
            <>
              <div className="flex items-baseline justify-center gap-1">
                <span className="font-mono text-2xl font-extrabold tracking-tight text-foreground tabular-nums sm:text-3xl wrap-anywhere">
                  {model.centerValueText}
                </span>
                {model.centerUnitText && (
                  <span className="font-mono text-xs font-semibold text-muted-foreground">
                    {model.centerUnitText}
                  </span>
                )}
              </div>
              {model.gradeText && (
                <span
                  className={`mt-1.5 inline-flex items-center rounded-full px-3 py-0.5 font-heading text-xs font-extrabold shadow-2xs ring-2 ${
                    activeGradeSpec
                      ? `${activeGradeSpec.badgeClass} ${activeGradeSpec.ringClass}`
                      : "bg-primary text-primary-foreground ring-primary/25"
                  }`}
                >
                  {model.gradeText}
                </span>
              )}
            </>
          )}

          {model.mode === "withheld" && (
            <>
              <span className="rounded-full border border-warning-border bg-warning-bg px-3 py-0.5 font-heading text-xs font-bold text-warning-fg">
                Withheld
              </span>
              <span className="mt-1.5 text-[11px] font-medium text-muted-foreground wrap-anywhere">
                Score not issued
              </span>
            </>
          )}

          {model.mode === "unavailable" && (
            <>
              <span className="inline-flex size-10 items-center justify-center rounded-full border border-border bg-card font-heading text-lg font-bold text-muted-foreground">
                —
              </span>
              <span className="mt-1.5 text-xs font-semibold text-muted-foreground wrap-anywhere">
                Score unavailable
              </span>
            </>
          )}
        </div>
      </div>
    </div>
  );
}
