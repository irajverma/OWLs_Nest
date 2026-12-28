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
import { DisclosureSection } from "@/components/ui/disclosure";
import {
  GRADE_SCALE_BANDS_A_TO_E,
  GRADE_SCALE_BANDS_E_TO_A,
  GRADE_SCALE_BY_BAND,
} from "@/lib/formatters";
import type { GradeBand } from "@/lib/types";

export const metadata = {
  title: "Scoring Methodology",
  description:
    "How OWL's Nest evaluates provisional 0–10 nutrition ratings, evidence-based label warnings, and when items show Not enough reliable data to rate.",
};

const BAND_TONE_CLASSES: Readonly<Record<GradeBand, string>> = {
  A: "border-success-border bg-success-bg text-success-fg",
  B: "border-blue-600/30 bg-blue-600/10 text-blue-800 dark:border-blue-400/30 dark:bg-blue-500/15 dark:text-blue-300",
  C: "border-yellow-500/40 bg-yellow-400/15 text-yellow-900 dark:border-yellow-400/35 dark:bg-yellow-400/15 dark:text-yellow-300",
  D: "border-orange-500/30 bg-orange-500/10 text-orange-800 dark:text-orange-300",
  E: "border-danger-border bg-danger-bg text-danger-fg",
};

const QUALITY_GATES = [
  {
    step: 1,
    gate: "Product Classification & Record Check",
    summary:
      "Gate 0 separates human-edible packaged foods from animal/pet food, non-food items, and ambiguous listings before checking Open Food Facts v3.6 fields.",
  },
  {
    step: 2,
    gate: "Category Eligibility",
    summary:
      "Evaluates active Wave-1 staples (solid foods per 100 g, non-dairy sweetened beverages per 100 ml without NNS sweeteners E950–E969, and plain drinking water per 100 ml). Unapproved categories stay safely unrated.",
  },
  {
    step: 3,
    gate: "Category & Source Provenance",
    summary:
      "Accepts contributor, manufacturer, and packaging category tags while blocking unverified automated rules or ML-guessed categories.",
  },
  {
    step: 4,
    gate: "Required Label Nutrients",
    summary:
      "Requires valid, non-conflicting energy (kJ), saturated fat, sodium (or salt), and added sugars (or a conservative [0, total sugars] range). Plain drinking water anchors at 8.0 / 10 unless sodium exceeds 90 mg/100 ml.",
  },
  {
    step: 5,
    gate: "Positive Nutrients & Uncertainty Guard",
    summary:
      "Evaluates fiber and protein (capping protein credit when negative points reach N ≥ 11). If missing data leaves an uncertainty span above 1.0 point on the 0–10 scale, OWL withholds the score cleanly.",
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
          <Badge variant="secondary">Provisional OWL v2.0.0</Badge>
        </div>

        <section className="space-y-3">
          <p className="text-xs font-semibold tracking-wider text-primary uppercase">
            OWL&apos;s Nest Methodology
          </p>
          <h1 className="text-2xl font-bold tracking-tight text-foreground sm:text-3xl">
            How the 0–10 Nutrition Score &amp; Warnings Work
          </h1>
          <p className="max-w-2xl text-base leading-relaxed text-muted-foreground">
            OWL&apos;s Nest turns verified label nutrition into a clear rating out
            of 10. When source data is missing, conflicting, or unverified, we show{" "}
            <strong className="text-foreground">
              &ldquo;Not enough reliable data to rate&rdquo;
            </strong>{" "}
            instead of guessing.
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
                Provisional Non-Clinical Guidance
              </p>
              <p className="text-xs leading-relaxed text-foreground/85">
                Ratings are OWL&apos;s own provisional metric calculated from
                available Open Food Facts nutrients (calories, saturated fat, added
                sugars, sodium, fiber, and protein). This system is for general
                consumer comparison only—not dietary or medical advice, and not an
                official front-of-pack label such as Nutri-Score.
              </p>
            </div>
          </CardContent>
        </Card>

        <div className="grid gap-4 sm:grid-cols-2">
          <Card>
            <CardHeader>
              <CardTitle className="flex items-center gap-2 text-base">
                <Scale className="size-4 text-primary" aria-hidden="true" />
                How 0–10 Scores Are Calculated
              </CardTitle>
              <CardDescription>
                Higher scores out of 10 indicate stronger overall nutritional balance
                within eligible packaged foods.
              </CardDescription>
            </CardHeader>
            <CardContent className="space-y-3 text-sm">
              <p className="text-xs leading-relaxed text-muted-foreground">
                The backend computes an internal 0–100 score from negative nutrients
                (energy, saturated fat, added sugars, sodium) minus positive
                nutrients (fiber and protein), and displays it cleanly as a simple{" "}
                <strong className="text-foreground">0.0 to 10.0</strong> rating.
              </p>
              <DisclosureSection
                title="View mathematical formula & point rules"
                defaultOpen={false}
              >
                <div className="space-y-2.5 text-xs text-muted-foreground">
                  <div className="rounded-lg border border-border bg-card p-2.5 font-mono text-foreground">
                    internal_100 = clamp(100 × (40 − (N − P)) / 50, 0, 100)
                    <br />
                    display_10 = internal_100 ÷ 10
                  </div>
                  <p>
                    <strong className="text-foreground">Negative points (N):</strong>{" "}
                    0–40 points across energy (kJ), saturated fat, added sugars, and
                    sodium.
                  </p>
                  <p>
                    <strong className="text-foreground">Positive points (P):</strong>{" "}
                    0–10 points across fiber and protein. Protein credit is withheld
                    whenever <span className="font-mono">N ≥ 11</span>.
                  </p>
                </div>
              </DisclosureSection>
            </CardContent>
          </Card>

          <Card>
            <CardHeader>
              <CardTitle className="text-base">0–10 Score Spectrum</CardTitle>
              <CardDescription>
                Five intuitive color tiers help interpret ratings from 0.0 to 10.0
                at a glance.
              </CardDescription>
            </CardHeader>
            <CardContent className="space-y-3">
              <div className="space-y-1">
                <div className="flex justify-between font-mono text-[10px] text-muted-foreground tabular-nums">
                  <span>0.0 (Low)</span>
                  <span>Score scale</span>
                  <span>10.0 (Strong)</span>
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
                      className={`flex items-center justify-between rounded-xl border px-3 py-2 text-xs font-medium ${BAND_TONE_CLASSES[band.grade]}`}
                    >
                      <span className="inline-flex items-center gap-2 font-bold">
                        <span
                          aria-hidden="true"
                          className={`inline-flex h-6 items-center justify-center rounded-full px-2 font-mono text-[11px] font-extrabold ${palette.badgeClass}`}
                        >
                          {band.range10Label}
                        </span>
                        {band.consumerLabel}
                      </span>
                      <span className="font-mono text-[11px] tabular-nums">
                        {band.range10Label} / 10
                      </span>
                    </div>
                  );
                })}
              </div>
            </CardContent>
          </Card>
        </div>

        <div className="grid gap-4 sm:grid-cols-2">
          <Card>
            <CardHeader>
              <CardTitle className="flex items-center gap-2 text-base">
                <CheckCircle2 className="size-4 text-success-fg" aria-hidden="true" />
                Evidence-Based Label Warnings
              </CardTitle>
            </CardHeader>
            <CardContent className="space-y-2 text-xs leading-relaxed text-muted-foreground">
              <p>
                Every product screen surfaces alerts for high sodium, high added or
                total sugars, high saturated fat, caffeine, artificial sweeteners,
                confirmed allergens, possible allergen traces, and conflicting
                source values.
              </p>
              <p>
                Each alert explicitly states whether it comes from a{" "}
                <strong className="text-foreground">declared label field</strong>,{" "}
                <strong className="text-foreground">community-reported tag</strong>,
                or <strong className="text-foreground">ingredient text cue</strong>—never
                guessing high nutrients from missing or conflicting data.
              </p>
            </CardContent>
          </Card>

          <Card>
            <CardHeader>
              <CardTitle className="flex items-center gap-2 text-base">
                <XCircle className="size-4 text-warning-fg" aria-hidden="true" />
                Unrated vs. Low Scores
              </CardTitle>
            </CardHeader>
            <CardContent className="space-y-2 text-xs leading-relaxed text-muted-foreground">
              <p>
                A low score (such as <span className="font-mono">1.5 / 10</span>)
                only appears when verified nutrition values are present.
              </p>
              <p>
                Products missing required nutrients, category proof, or consistent
                measurements show{" "}
                <strong className="text-foreground">
                  &ldquo;Not enough reliable data to rate&rdquo;
                </strong>{" "}
                in a neutral unrated state so incomplete records are never mistaken
                for poor nutrition.
              </p>
            </CardContent>
          </Card>
        </div>

        <DisclosureSection
          title="View five-gate quality & technical methodology rules"
          subtitle="Detailed engineering safeguards preserved from OWL's Nest v2.0.0"
          defaultOpen={false}
        >
          <div className="space-y-3 pt-1">
            {QUALITY_GATES.map((item) => (
              <div
                key={item.step}
                className="flex items-start gap-3 rounded-xl border border-border bg-card p-3.5"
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
          </div>
        </DisclosureSection>

        <div className="flex flex-wrap items-center justify-between gap-4 border-t border-border pt-4 text-xs text-muted-foreground">
          <span className="inline-flex items-center gap-1.5">
            <Info className="size-3.5" aria-hidden="true" />
            All calculations run deterministically on the backend under OWL v2.0.0.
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
