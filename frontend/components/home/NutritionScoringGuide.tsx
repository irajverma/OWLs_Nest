import Link from "next/link";
import { ArrowRight, CheckCircle2, Flame, ShieldCheck, ShieldOff } from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { buttonVariants } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import { GRADE_SCALE_BANDS_A_TO_E } from "@/lib/formatters";

export function NutritionScoringGuide() {
  return (
    <section
      id="scoring-guide"
      aria-labelledby="scoring-guide-heading"
      className="relative overflow-hidden rounded-3xl border border-border bg-card shadow-[0_6px_24px_-8px_rgba(20,86,74,0.09)]"
    >
      <div className="grid min-w-0 lg:grid-cols-[1.15fr_0.85fr]">
        <div className="min-w-0 space-y-5 p-5 sm:p-8">
          <div className="flex flex-wrap items-center gap-2">
            <Badge
              variant="secondary"
              className="border-primary/20 bg-accent text-accent-foreground"
            >
              0–10 Nutrition Scale
            </Badge>
            <span className="text-xs font-medium text-muted-foreground">
              Provisional Launch Methodology
            </span>
          </div>

          <div className="space-y-2">
            <h2
              id="scoring-guide-heading"
              className="text-2xl font-extrabold tracking-tight text-foreground sm:text-3xl"
            >
              How the 0–10 Nutrition Score Works
            </h2>
            <p className="max-w-xl text-sm leading-relaxed text-muted-foreground sm:text-base">
              Eligible packaged foods receive a simple{" "}
              <strong className="text-foreground">rating out of 10</strong>{" "}
              computed from verified per-100 g or per-100 ml label nutrients. If
              required data is incomplete or conflicting, OWL displays{" "}
              <strong className="text-foreground">
                &ldquo;Not enough reliable data to rate&rdquo;
              </strong>{" "}
              instead of guessing.
            </p>
          </div>

          <div
            aria-label="Illustrative 0 through 10 score thresholds"
            className="grid grid-cols-2 gap-2.5 sm:grid-cols-5"
          >
            {GRADE_SCALE_BANDS_A_TO_E.map((band) => (
              <div
                key={band.grade}
                className="flex flex-col items-center rounded-2xl border border-border bg-surface-subtle/70 px-2.5 py-3 text-center"
              >
                <span
                  className={`inline-flex h-9 items-center justify-center rounded-full px-3 font-mono text-xs font-extrabold shadow-xs ring-4 ${band.badgeClass} ${band.ringClass}`}
                >
                  {band.range10Label}
                </span>
                <span className="mt-2 text-[11px] font-semibold text-foreground wrap-anywhere">
                  {band.consumerLabel}
                </span>
              </div>
            ))}
          </div>

          <div className="grid gap-3 sm:grid-cols-2">
            <Card className="border-border/80 bg-background/70 shadow-none">
              <CardContent className="flex items-start gap-3 p-4">
                <span className="inline-flex size-8 shrink-0 items-center justify-center rounded-xl bg-warning-bg text-warning-fg">
                  <Flame className="size-4" aria-hidden="true" />
                </span>
                <div className="space-y-1">
                  <h3 className="text-xs font-bold tracking-wide text-foreground uppercase">
                    Nutrients to Limit
                  </h3>
                  <p className="text-xs leading-relaxed text-muted-foreground">
                    Energy density, saturated fat, added sugars, and sodium reduce
                    the rating when high.
                  </p>
                </div>
              </CardContent>
            </Card>

            <Card className="border-border/80 bg-background/70 shadow-none">
              <CardContent className="flex items-start gap-3 p-4">
                <span className="inline-flex size-8 shrink-0 items-center justify-center rounded-xl bg-success-bg text-success-fg">
                  <CheckCircle2 className="size-4" aria-hidden="true" />
                </span>
                <div className="space-y-1">
                  <h3 className="text-xs font-bold tracking-wide text-foreground uppercase">
                    Beneficial Nutrients
                  </h3>
                  <p className="text-xs leading-relaxed text-muted-foreground">
                    Dietary fiber and protein improve the rating when limit
                    nutrients stay moderate.
                  </p>
                </div>
              </CardContent>
            </Card>
          </div>
        </div>

        <div className="flex flex-col justify-between gap-4 border-t border-border bg-surface-subtle/60 p-5 sm:p-8 lg:border-t-0 lg:border-l">
          <div className="space-y-4">
            <div className="flex items-start gap-3">
              <span className="inline-flex size-9 shrink-0 items-center justify-center rounded-xl bg-card text-primary shadow-2xs ring-1 ring-border">
                <ShieldCheck className="size-4" aria-hidden="true" />
              </span>
              <div className="space-y-1">
                <h3 className="text-sm font-bold text-foreground">
                  Provenance &amp; Evidence First
                </h3>
                <p className="text-xs leading-relaxed text-muted-foreground">
                  Missing nutrients are never turned into zero, and conflicting
                  values trigger clear warnings rather than hidden guesses.
                </p>
              </div>
            </div>

            <div className="flex items-start gap-3">
              <span className="inline-flex size-9 shrink-0 items-center justify-center rounded-xl bg-card text-primary shadow-2xs ring-1 ring-border">
                <ShieldOff className="size-4" aria-hidden="true" />
              </span>
              <div className="space-y-1">
                <h3 className="text-sm font-bold text-foreground">
                  Honest Unrated Products
                </h3>
                <p className="text-xs leading-relaxed text-muted-foreground">
                  Non-food items, pet foods, diet sweetener drinks, and incomplete
                  records stay unrated rather than inventing a low score.
                </p>
              </div>
            </div>
          </div>

          <Link
            href="/about/scoring"
            className={buttonVariants({
              variant: "outline",
              size: "default",
              className: "w-full justify-between rounded-2xl bg-card",
            })}
          >
            <span>Read full methodology &amp; safeguards</span>
            <ArrowRight className="size-4" aria-hidden="true" />
          </Link>
        </div>
      </div>
    </section>
  );
}
