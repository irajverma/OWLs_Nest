import Link from "next/link";
import {
  Camera,
  FileSearch,
  GitCompare,
  Globe2,
  Leaf,
  Scale,
  ShieldAlert,
  Zap,
} from "lucide-react";
import { NutritionScoringGuide } from "@/components/home/NutritionScoringGuide";
import { SampleProductCards } from "@/components/home/SampleProductCards";
import { BarcodeEntryForm } from "@/components/lookup/BarcodeEntryForm";
import { RecentScanStrip } from "@/components/lookup/RecentScanStrip";
import { buttonVariants } from "@/components/ui/button";

const GRADE_PILLS = [
  { letter: "A", bg: "bg-[#15803D]" },
  { letter: "B", bg: "bg-[#65A30D]" },
  { letter: "C", bg: "bg-[#D97706]" },
  { letter: "D", bg: "bg-[#EA580C]" },
  { letter: "E", bg: "bg-[#DC2626]" },
] as const;

const TRUST_STRIP = [
  {
    icon: Globe2,
    title: "Open Food Facts",
    subtitle: "Open-licensed product records",
  },
  {
    icon: Scale,
    title: "Missing ≠ Zero",
    subtitle: "Unknown values never faked",
  },
  {
    icon: ShieldAlert,
    title: "Allergen Honesty",
    subtitle: "Conservative uncertainty notices",
  },
  {
    icon: Zap,
    title: "On-Device Camera",
    subtitle: "Frames never leave your browser",
  },
] as const;

export default function HomePage() {
  return (
    <main className="mx-auto flex w-full max-w-6xl flex-col gap-10 px-4 py-6 sm:px-6 sm:py-10">
      {/* Hero Split Section */}
      <section
        aria-label="Barcode lookup and camera scanner"
        className="relative overflow-hidden rounded-3xl border border-border bg-gradient-to-br from-card via-background to-surface-subtle p-4 shadow-[0_12px_36px_-14px_rgba(20,34,27,0.12)] sm:p-8 lg:p-10"
      >
        <div className="grid min-w-0 items-center gap-6 lg:grid-cols-[1.15fr_0.85fr] lg:gap-8">
          <div className="flex min-w-0 flex-col gap-5">
            <div className="inline-flex w-fit items-center gap-2 rounded-full border border-primary/20 bg-accent px-3.5 py-1 text-xs font-bold text-accent-foreground">
              <Leaf className="size-3.5 text-primary" aria-hidden="true" />
              <span>Your Transparent Nutrition Companion</span>
            </div>

            <div className="space-y-3">
              <h1 className="text-4xl font-extrabold tracking-tight text-foreground sm:text-5xl lg:leading-[1.06]">
                Scan. Discover.{" "}
                <span className="text-primary">Know Your Food.</span>
              </h1>
              <p className="max-w-xl text-base leading-relaxed text-muted-foreground sm:text-lg">
                Inspect packaged food labels in seconds—get normalized nutrition
                facts, original ingredient text, allergen safety notices, and
                fail-closed A–E scoring transparency.
              </p>
            </div>

            {/* Co-equal Scan with Camera + Barcode Search */}
            <div className="flex flex-col gap-3 rounded-2xl border border-border/90 bg-card/90 p-4 shadow-xs backdrop-blur-xs">
              <div className="flex flex-col gap-2.5 sm:flex-row sm:items-center">
                <Link
                  href="/scan"
                  className={buttonVariants({
                    variant: "default",
                    size: "lg",
                    className:
                      "h-12 w-full rounded-full px-6 text-sm font-bold shadow-sm sm:w-auto",
                  })}
                >
                  <Camera className="size-4.5" aria-hidden="true" />
                  Scan with Camera
                </Link>

                <Link
                  href="/compare"
                  className={buttonVariants({
                    variant: "outline",
                    size: "lg",
                    className:
                      "h-12 w-full rounded-full bg-surface-subtle/60 px-5 text-sm font-semibold sm:w-auto",
                  })}
                >
                  <GitCompare className="size-4" aria-hidden="true" />
                  Compare two products
                </Link>
              </div>

              <div className="relative flex items-center py-0.5">
                <div className="h-px flex-1 bg-border" />
                <span className="px-3 text-[11px] font-semibold tracking-wider text-muted-foreground uppercase">
                  or look up barcode number
                </span>
                <div className="h-px flex-1 bg-border" />
              </div>

              <BarcodeEntryForm compactHero />
            </div>
          </div>

          {/* Editorial Owl + Fresh Food Hero Visual */}
          <div className="relative mx-auto w-full min-w-0 max-w-md lg:max-w-none">
            <div className="relative aspect-[4/3] overflow-hidden rounded-3xl border border-border/90 bg-[#F7F5EE] shadow-md">
              {/* eslint-disable-next-line @next/next/no-img-element -- Bundled static hero food & owl artwork. */}
              <img
                src="/images/hero-owl-pantry.jpg"
                alt="Friendly OWL's Nest owl beside a woven basket of fresh apples, citrus, leafy greens, cherry tomatoes, avocado, oats, and pantry jars"
                className="h-full w-full object-cover object-[22%_55%] scale-[1.08]"
              />
              <div className="pointer-events-none absolute inset-0 bg-gradient-to-t from-black/35 via-transparent to-transparent" />
              <div className="absolute right-3.5 bottom-3.5 left-3.5 flex flex-wrap items-center justify-between gap-2 rounded-2xl border border-white/30 bg-card/92 px-3.5 py-2.5 text-xs backdrop-blur-md">
                <div className="flex items-center gap-2">
                  <FileSearch
                    className="size-4 shrink-0 text-primary"
                    aria-hidden="true"
                  />
                  <span className="font-semibold text-foreground">
                    Visible source provenance
                  </span>
                </div>
                <span className="rounded-full bg-accent px-2.5 py-0.5 font-semibold text-accent-foreground">
                  Open Food Facts v3
                </span>
              </div>
            </div>
          </div>
        </div>

        {/* 3-Column Visual Summary Anchor Bar */}
        <div className="mt-7 grid gap-3 rounded-2xl border border-border bg-card/95 p-4 shadow-xs sm:grid-cols-3 sm:divide-x sm:divide-border">
          <a
            href="#scoring-guide"
            className="flex items-center gap-3 rounded-xl px-2 py-1 transition-colors hover:bg-surface-subtle/60"
          >
            <span className="inline-flex size-10 shrink-0 items-center justify-center rounded-full bg-[#15803D] font-heading text-base font-extrabold text-white shadow-2xs">
              A
            </span>
            <div>
              <p className="text-sm font-bold text-foreground">Nutrition Score</p>
              <p className="text-xs text-muted-foreground">
                0–100 provisional quality rating
              </p>
            </div>
          </a>

          <a
            href="#scoring-guide"
            className="flex items-center gap-3 rounded-xl px-2 py-1 transition-colors hover:bg-surface-subtle/60 sm:pl-5"
          >
            <div className="flex items-center gap-1" aria-hidden="true">
              {GRADE_PILLS.map((g) => (
                <span
                  key={g.letter}
                  className={`inline-flex size-6 items-center justify-center rounded-full font-heading text-[11px] font-extrabold text-white ${g.bg}`}
                >
                  {g.letter}
                </span>
              ))}
            </div>
            <div>
              <p className="text-sm font-bold text-foreground">A–E Grading</p>
              <p className="text-xs text-muted-foreground">
                Illustrative A–E scale
              </p>
            </div>
          </a>

          <div className="flex items-center gap-3 px-2 py-1 sm:pl-5">
            <span className="inline-flex size-10 shrink-0 items-center justify-center rounded-full bg-accent text-primary">
              <Globe2 className="size-5" aria-hidden="true" />
            </span>
            <div>
              <p className="text-sm font-bold text-foreground">
                Powered by Open Food Facts
              </p>
              <p className="text-xs text-muted-foreground">
                Freshness &amp; source transparency
              </p>
            </div>
          </div>
        </div>
      </section>

      <RecentScanStrip />

      <NutritionScoringGuide />

      <SampleProductCards />

      {/* Bottom 4-Tile Transparency Principles Strip */}
      <section
        aria-label="Data transparency guarantees"
        className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4"
      >
        {TRUST_STRIP.map((item) => {
          const Icon = item.icon;
          return (
            <div
              key={item.title}
              className="flex items-center gap-3 rounded-2xl border border-border bg-card px-4 py-3.5 shadow-2xs"
            >
              <span className="inline-flex size-9 shrink-0 items-center justify-center rounded-xl bg-accent text-primary">
                <Icon className="size-4" aria-hidden="true" />
              </span>
              <div className="min-w-0">
                <p className="text-xs font-bold text-foreground">{item.title}</p>
                <p className="text-xs text-muted-foreground">{item.subtitle}</p>
              </div>
            </div>
          );
        })}
      </section>
    </main>
  );
}
