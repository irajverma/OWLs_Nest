import Link from "next/link";
import { ArrowLeft, CheckCircle2, Info, Scale, ShieldAlert, XCircle } from "lucide-react";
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
  PROVISIONAL_SCORING_DISCLOSURE,
} from "@/lib/formatters";
import type { GradeBand } from "@/lib/types";

export const metadata = {
  title: "How It Works",
  description:
    "How OWL's Nest calculates simple 0–10 nutrition ratings, highlights label warnings, and handles missing or conflicting product information.",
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
      "Evaluates packaged food and beverage categories — including grains, snacks, biscuits, sweets, yogurts, cheeses, dairy & plant milks, oils, nuts & seeds, meats & fish, prepared meals, soups & sauces, culinary sweeteners, NNS-penalized drinks, and verified as-prepared mixes — while keeping baby food, medical nutrition, alcohol, and dry unprepared mixes unrated.",
  },
  {
    step: 3,
    gate: "Category & Source Provenance",
    summary:
      "Accepts contributor, manufacturer, and packaging category tags (with guarded OFF v3 fallback only when v3.6 nutrition is empty) while blocking unverified automated rules or ML-guessed categories.",
  },
  {
    step: 4,
    gate: "Available-Data & Mandatory Anchors",
    summary:
      "Evaluates valid available nutrients without assuming missing fields are zero, requires category-critical nutrients (such as sodium for snacks or sugars for drinks) plus >= 50% core coverage, and fails closed on conflicting labels.",
  },
  {
    step: 5,
    gate: "Conservative Shrinkage, Bounds & Disclosure",
    summary:
      "Applies conservative risk weighting on missing negative dimensions, grants bonus points only for declared fiber/protein, caps incomplete labels below Grade A, and reports coverage % plus an honest estimated range.",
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
            Back to home
          </Link>
        </div>

        <section className="space-y-3">
          <p className="text-xs font-semibold tracking-wider text-primary uppercase">
            How OWL&apos;s Nest Works
          </p>
          <h1 className="text-2xl font-bold tracking-tight text-foreground sm:text-3xl">
            How Your 0–10 Nutrition Rating Works
          </h1>
          <p className="max-w-2xl text-base leading-relaxed text-muted-foreground">
            OWL&apos;s Nest turns nutrition facts from food packages into an easy{" "}
            <strong className="text-foreground">rating out of 10</strong>. When
            key details are missing or numbers conflict, we show{" "}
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
                Provisional Guidance Only — Not Medical Advice or Nutri-Score
              </p>
              <p className="text-xs leading-relaxed text-foreground/85">
                {PROVISIONAL_SCORING_DISCLOSURE}
              </p>
            </div>
          </CardContent>
        </Card>

        <div className="grid gap-4 sm:grid-cols-2">
          <Card>
            <CardHeader>
              <CardTitle className="flex items-center gap-2 text-base">
                <Scale className="size-4 text-primary" aria-hidden="true" />
                What Shapes the Score
              </CardTitle>
              <CardDescription>
                Higher ratings mean better overall balance per 100 g (or 100 ml for drinks).
              </CardDescription>
            </CardHeader>
            <CardContent className="space-y-3 text-xs leading-relaxed text-muted-foreground">
              <p>
                <strong className="text-foreground">What lowers a score:</strong>{" "}
                High calories, saturated fat, added sugars, and salt or sodium.
              </p>
              <p>
                <strong className="text-foreground">What helps a score:</strong>{" "}
                Dietary fiber and protein, as long as sugar, salt, and saturated
                fat aren&apos;t already very high.
              </p>
              <p>
                <strong className="text-foreground">Plain drinking water:</strong>{" "}
                Gets a clean-hydration baseline of{" "}
                <span className="font-mono font-semibold text-foreground">8.0 / 10</span>{" "}
                when sodium is low.
              </p>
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
          title="View technical scoring details & formula"
          subtitle="Formula, quality gates, and engine version (OWL v2.0.0)"
          defaultOpen={false}
        >
          <div className="space-y-3 pt-1">
            <div className="space-y-2 rounded-xl border border-border bg-card p-3.5 text-xs text-muted-foreground">
              <p className="font-semibold text-foreground">Formula</p>
              <div className="rounded-lg border border-border bg-surface-subtle p-2.5 font-mono text-foreground">
                internal_100 = clamp(100 × (40 − (N − P)) / 50, 0, 100)
                <br />
                display_10 = internal_100 ÷ 10
              </div>
              <p>
                Negative points (N): 0–40 across energy (kJ), saturated fat,
                added sugars, and sodium. Positive points (P): 0–10 across fiber
                and protein (protein capped when N ≥ 11).
              </p>
            </div>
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
            All calculations follow transparent, consistent rules.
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
