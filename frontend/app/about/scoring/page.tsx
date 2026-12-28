import Link from "next/link";
import { ArrowLeft, CheckCircle2, Info, Scale, ShieldAlert, XCircle } from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { buttonVariants } from "@/components/ui/button";
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";
import {
  GRADE_SCALE_BANDS_A_TO_E,
  GRADE_SCALE_BANDS_E_TO_A,
  GRADE_SCALE_BY_BAND,
} from "@/lib/formatters";
import type { GradeBand } from "@/lib/types";

export const metadata = {
  title: "Scoring Methodology",
  description:
    "How OWL's Nest evaluates provisional v1.0.0 and v1.1.0 nutrition scores, withholding gates, intervals, and D-020 provenance protections.",
};

const GRADE_TONE_CLASSES: Readonly<Record<GradeBand, string>> = {
  A: "border-success-border bg-success-bg text-success-fg",
  B: "border-blue-600/30 bg-blue-600/10 text-blue-800 dark:border-blue-400/30 dark:bg-blue-500/15 dark:text-blue-300",
  C: "border-yellow-500/40 bg-yellow-400/15 text-yellow-900 dark:border-yellow-400/35 dark:bg-yellow-400/15 dark:text-yellow-300",
  D: "border-orange-500/30 bg-orange-500/10 text-orange-800 dark:text-orange-300",
  E: "border-danger-border bg-danger-bg text-danger-fg",
};

const QUALITY_GATES = [
  {
    step: 1,
    gate: "Product & Snapshot Contract",
    summary:
      "Verifies food product_type, exact Open Food Facts schema_version (1004), category tags presence, and (for v1.1.0 / OFF v3.6) a valid aggregated_set reported as_sold.",
  },
  {
    step: 2,
    gate: "Profile & Exclusion Taxonomy",
    summary:
      "Routes items into either Solid Foods (per 100 g) or Non-Dairy Beverages (per 100 ml). Intentionally withholds dairy milk drinks, infant formula, medical foods, alcohol, and multi-item meal kits.",
  },
  {
    step: 3,
    gate: "Category Provenance (D-020)",
    summary:
      "Only user, packager, or category_properties attributions authorize scoring. Manufacturer, packaging, rules, ML, or unrecognized category source keys fail closed so unverified guesses are never scored.",
  },
  {
    step: 4,
    gate: "Required Negative Nutrients",
    summary:
      "Requires valid, non-conflicting energy (kJ), saturated fat, direct added sugars (crosschecked against total sugars), and sodium (declared or derived from salt). Unverified ~ / < / > estimates are rejected.",
  },
  {
    step: 5,
    gate: "Optional Positive Nutrients & Interval Width",
    summary:
      "Evaluates fiber and proteins (with proteins capped whenever negative points N ≥ 11). Missing fiber or protein produces an exact bounded interval only when score_max − score_min ≤ 10.00 points, and withholds whenever the interval exceeds 10.00 points.",
  },
] as const;

export default function ScoringMethodologyPage() {
  return (
    <main className="mx-auto w-full max-w-6xl px-4 py-8 sm:px-6 sm:py-10">
      <div className="mx-auto flex max-w-4xl flex-col gap-6">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <Link
            href="/"
            className={buttonVariants({ variant: "outline", size: "sm" })}
          >
            <ArrowLeft className="size-3.5" aria-hidden="true" />
            Back to lookup
          </Link>
          <div className="flex flex-wrap items-center gap-2">
            <Badge variant="secondary" className="font-mono">
              v1.0.0 (OFF v3)
            </Badge>
            <Badge variant="secondary" className="font-mono">
              v1.1.0 (OFF v3.6)
            </Badge>
          </div>
        </div>

        <section className="space-y-3">
          <p className="text-xs font-semibold tracking-wider text-primary uppercase">
            OWL&apos;s Nest Methodology
          </p>
          <h1 className="text-2xl font-bold tracking-tight text-foreground sm:text-3xl">
            How Nutrition Scoring &amp; Withholding Work
          </h1>
          <p className="max-w-2xl text-base leading-relaxed text-muted-foreground">
            OWL&apos;s Nest computes a deterministic, provisional 0–100 nutrition
            score only when source provenance and nutrient quality pass five
            fail-closed gates. When data is incomplete, estimated, or
            unverified, we withhold the score instead of guessing.
          </p>
        </section>

        <Card className="border-warning-border bg-warning-bg/70">
          <CardContent className="flex items-start gap-3 p-4 text-sm">
            <ShieldAlert
              className="mt-0.5 size-4 shrink-0 text-warning-fg"
              aria-hidden="true"
            />
            <div className="space-y-1">
              <p className="font-semibold text-foreground">
                Provisional Scope &amp; Non-Clinical Notice (D-015)
              </p>
              <p className="text-xs leading-relaxed text-foreground/85">
                Scores reflect a limited set of label nutrients (energy, saturated
                fat, direct added sugars, sodium, fiber, and protein) under explicit
                Open Food Facts provenance rules. They are not dietary, medical, or
                clinical advice and are not an official front-of-pack label.
              </p>
            </div>
          </CardContent>
        </Card>

        <div className="grid gap-4 sm:grid-cols-2">
          <Card>
            <CardHeader>
              <CardTitle className="flex items-center gap-2 text-base">
                <Scale className="size-4 text-primary" aria-hidden="true" />
                Point Scale &amp; Formula
              </CardTitle>
              <CardDescription>
                Higher numbers represent stronger nutritional profiles within the
                supported category.
              </CardDescription>
            </CardHeader>
            <CardContent className="space-y-3 text-sm">
              <div className="rounded-xl border border-border bg-surface-subtle p-3 font-mono text-xs text-foreground">
                score = clamp(100 × (40 − (N − P)) / 50, 0, 100)
              </div>
              <ul className="space-y-2 text-xs text-muted-foreground">
                <li>
                  <strong className="text-foreground">Negative points (N):</strong>{" "}
                  up to 40 total across energy (kJ), saturated fat, added sugars, and
                  sodium (0–10 each).
                </li>
                <li>
                  <strong className="text-foreground">Positive points (P):</strong>{" "}
                  up to 10 total across fiber (0–5) and proteins (0–5).
                </li>
                <li>
                  <strong className="text-foreground">Protein cap rule:</strong> if{" "}
                  <span className="font-mono">N ≥ 11</span>, protein positive points
                  are withheld so high-sodium, high-saturated-fat, or high-added-sugar
                  items cannot offset negatives with added protein.
                </li>
              </ul>
            </CardContent>
          </Card>

          <Card>
            <CardHeader>
              <CardTitle className="text-base">Grade Bands (A–E)</CardTitle>
              <CardDescription>
                Scores map deterministically onto five bands anchored at exact
                Decimal boundaries.
              </CardDescription>
            </CardHeader>
            <CardContent className="space-y-3">
              <div className="space-y-1">
                <div className="flex justify-between font-mono text-[10px] text-muted-foreground tabular-nums">
                  <span>0 (E)</span>
                  <span>Score spectrum</span>
                  <span>100 (A)</span>
                </div>
                <div
                  aria-hidden="true"
                  className="grid h-2.5 w-full grid-cols-5 overflow-hidden rounded-full border border-border/60"
                >
                  {GRADE_SCALE_BANDS_E_TO_A.map((band) => (
                    <div key={band.grade} className={band.badgeClass} />
                  ))}
                </div>
              </div>
              <div className="space-y-2">
                {GRADE_SCALE_BANDS_A_TO_E.map((band) => {
                  const palette = GRADE_SCALE_BY_BAND[band.grade];
                  return (
                    <div
                      key={band.grade}
                      className={`flex items-center justify-between rounded-xl border px-3 py-2 text-xs font-medium ${GRADE_TONE_CLASSES[band.grade]}`}
                    >
                      <span className="inline-flex items-center gap-2 font-bold">
                        <span
                          aria-hidden="true"
                          className={`inline-flex size-5 items-center justify-center rounded-full font-heading text-[11px] font-extrabold ${palette.badgeClass}`}
                        >
                          {band.grade}
                        </span>
                        {band.label}
                      </span>
                      <span className="font-mono tabular-nums">
                        {band.min.toFixed(2)} – {band.max.toFixed(2)}
                      </span>
                    </div>
                  );
                })}
              </div>
            </CardContent>
          </Card>
        </div>

        <Card>
          <CardHeader>
            <CardTitle className="text-lg">Five Fail-Closed Quality Gates</CardTitle>
            <CardDescription>
              Evaluated in strict sequence; every failure withholds scoring with a
              specific machine and human-readable reason.
            </CardDescription>
          </CardHeader>
          <CardContent className="space-y-3">
            {QUALITY_GATES.map((item) => (
              <div
                key={item.step}
                className="flex items-start gap-3 rounded-xl border border-border bg-surface-subtle/70 p-3.5"
              >
                <span className="inline-flex size-6 shrink-0 items-center justify-center rounded-full bg-accent font-mono text-xs font-bold text-primary">
                  {item.step}
                </span>
                <div className="min-w-0 space-y-1">
                  <p className="text-sm font-semibold text-foreground">
                    {item.gate}
                  </p>
                  <p className="text-xs leading-relaxed text-muted-foreground">
                    {item.summary}
                  </p>
                </div>
              </div>
            ))}
          </CardContent>
        </Card>

        <div className="grid gap-4 sm:grid-cols-2">
          <Card>
            <CardHeader>
              <CardTitle className="flex items-center gap-2 text-base">
                <CheckCircle2 className="size-4 text-success-fg" aria-hidden="true" />
                Point vs. Interval Scores
              </CardTitle>
            </CardHeader>
            <CardContent className="space-y-2 text-xs leading-relaxed text-muted-foreground">
              <p>
                When all four required negative nutrients plus fiber and protein are
                valid, OWL&apos;s Nest emits an exact point score and single grade.
              </p>
              <p>
                When fiber and/or protein are missing or marked unknown, the engine
                computes every admissible combination (0–5 points per missing
                positive nutrient). If the uncertainty interval stays within 10.00
                points (score_max − score_min ≤ 10.00), OWL&apos;s Nest shows the
                exact bounded interval in ascending order (for example, Grade B–A,
                or single-band Grade B). Whenever missing positive data leaves a
                span wider than 10.00 points, the score is withheld.
              </p>
            </CardContent>
          </Card>

          <Card>
            <CardHeader>
              <CardTitle className="flex items-center gap-2 text-base">
                <XCircle className="size-4 text-warning-fg" aria-hidden="true" />
                Why Many Products Show Withheld or Unavailable
              </CardTitle>
            </CardHeader>
            <CardContent className="space-y-2 text-xs leading-relaxed text-muted-foreground">
              <p>
                Most public Open Food Facts records either do not declare added sugars
                separately from total sugars, rely on automated ML/rules category
                inferences, or carry approximate (<span className="font-mono">~</span>)
                or inequality (<span className="font-mono">&lt;</span> /{" "}
                <span className="font-mono">&gt;</span>) modifiers.
              </p>
              <p>
                When a record shows <em>Score not available yet</em>, no score is
                attached to that response (for example, cached before scoring ran or
                with public score display disabled). That state is distinct from
                verified withholding.
              </p>
            </CardContent>
          </Card>
        </div>

        <div className="flex flex-wrap items-center justify-between gap-4 border-t border-border pt-4 text-xs text-muted-foreground">
          <span className="inline-flex items-center gap-1.5">
            <Info className="size-3.5" aria-hidden="true" />
            Legacy OFF v3 payloads continue using frozen v1.0.0; OFF v3.6 uses v1.1.0.
          </span>
          <Link
            href="/compare"
            className="font-medium text-foreground underline underline-offset-4 hover:text-primary"
          >
            Compare products
          </Link>
        </div>
      </div>
    </main>
  );
}
