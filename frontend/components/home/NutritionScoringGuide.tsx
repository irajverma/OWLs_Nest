import Link from "next/link";
import { ArrowRight, CheckCircle2, Flame, ShieldCheck, ShieldOff } from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { buttonVariants } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";

const ILLUSTRATIVE_GRADES = [
  {
    grade: "A",
    range: "80–100",
    bgClass: "bg-[#15803D]",
    ringClass: "ring-[#15803D]/25",
  },
  {
    grade: "B",
    range: "60–79.99",
    bgClass: "bg-[#65A30D]",
    ringClass: "ring-[#65A30D]/25",
  },
  {
    grade: "C",
    range: "40–59.99",
    bgClass: "bg-[#D97706]",
    ringClass: "ring-[#D97706]/25",
  },
  {
    grade: "D",
    range: "20–39.99",
    bgClass: "bg-[#EA580C]",
    ringClass: "ring-[#EA580C]/25",
  },
  {
    grade: "E",
    range: "0–19.99",
    bgClass: "bg-[#DC2626]",
    ringClass: "ring-[#DC2626]/25",
  },
] as const;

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
              Illustrative A–E Scale
            </Badge>
            <span className="text-xs font-medium text-muted-foreground">
              Provisional v1.0.0 / v1.1.0 Methodology
            </span>
          </div>

          <div className="space-y-2">
            <h2
              id="scoring-guide-heading"
              className="text-2xl font-extrabold tracking-tight text-foreground sm:text-3xl"
            >
              How the A–E Nutrition Score Works
            </h2>
            <p className="max-w-xl text-sm leading-relaxed text-muted-foreground sm:text-base">
              Eligible packaged foods are evaluated on a deterministic{" "}
              <strong className="text-foreground">0–100 scale</strong> using the
              formula{" "}
              <span className="font-mono text-xs text-foreground">
                100 × (40 − (N − P)) / 50
              </span>{" "}
              across solid foods (per 100 g) and non-dairy beverages (per 100 ml).
            </p>
          </div>

          <div
            aria-label="Illustrative A through E score thresholds"
            className="grid grid-cols-2 gap-2.5 sm:grid-cols-5"
          >
            {ILLUSTRATIVE_GRADES.map((band) => (
              <div
                key={band.grade}
                className="flex flex-col items-center rounded-2xl border border-border bg-surface-subtle/70 px-2.5 py-3 text-center"
              >
                <span
                  className={`inline-flex size-10 items-center justify-center rounded-full font-heading text-lg font-extrabold text-white shadow-xs ring-4 ${band.bgClass} ${band.ringClass}`}
                >
                  {band.grade}
                </span>
                <span className="mt-2 whitespace-nowrap font-mono text-[11px] font-semibold text-foreground tabular-nums">
                  {band.range}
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
                  <p className="text-[11px] font-semibold text-warning-fg tabular-nums">
                    N · 0–40 pts
                  </p>
                  <p className="text-xs leading-relaxed text-muted-foreground">
                    Energy (kJ), saturated fat, direct added sugars (crosschecked
                    against total sugars), and sodium.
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
                  <p className="text-[11px] font-semibold text-success-fg tabular-nums">
                    P · 0–10 pts
                  </p>
                  <p className="text-xs leading-relaxed text-muted-foreground">
                    Dietary fiber and protein—with protein points withheld
                    whenever negative points reach N ≥ 11.
                  </p>
                </div>
              </CardContent>
            </Card>
          </div>

          <div className="flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-border bg-surface-subtle/60 px-4 py-3 text-xs">
            <div className="flex items-start gap-2 text-muted-foreground">
              <ShieldOff
                className="mt-0.5 size-4 shrink-0 text-primary"
                aria-hidden="true"
              />
              <span>
                <strong className="text-foreground">Fail-closed rule:</strong>{" "}
                When required data is missing, estimated (~), unverified by
                D-020 provenance, or spans &gt; 10.00 points, scores stay{" "}
                <em>Withheld</em> or <em>Unavailable</em> instead of guessing.
              </span>
            </div>
            <Link
              href="/about/scoring"
              className={buttonVariants({
                variant: "outline",
                size: "sm",
                className: "shrink-0 rounded-full",
              })}
            >
              Read 5-gate methodology
              <ArrowRight className="size-3.5" aria-hidden="true" />
            </Link>
          </div>
        </div>

        <div className="relative min-h-[240px] border-t border-border bg-surface-subtle lg:min-h-full lg:border-t-0 lg:border-l">
          {/* eslint-disable-next-line @next/next/no-img-element -- Static editorial photography bundled in public/images. */}
          <img
            src="/images/editorial-pantry-overhead.jpg"
            alt="Sunlit pantry overhead view with fresh spinach leaves, cherry tomatoes, rolled oats, almonds, olive oil, and packaged food boxes"
            className="h-full w-full object-cover object-right-bottom"
          />
          <div className="pointer-events-none absolute inset-0 bg-gradient-to-t from-black/55 via-black/15 to-transparent lg:bg-gradient-to-r lg:from-background/40 lg:via-transparent lg:to-transparent" />
          <div className="absolute right-4 bottom-4 left-4 rounded-2xl border border-white/25 bg-card/92 p-3.5 backdrop-blur-md dark:bg-card/90">
            <div className="flex items-center gap-2 text-xs font-semibold text-foreground">
              <ShieldCheck className="size-4 shrink-0 text-primary" aria-hidden="true" />
              <span>Grades shown on products only when gates pass</span>
            </div>
            <p className="mt-1 text-[11px] leading-relaxed text-muted-foreground">
              Sample products below remain ungraded until deployment scoring flags
              are enabled and all five quality gates are satisfied.
            </p>
          </div>
        </div>
      </div>
    </section>
  );
}
