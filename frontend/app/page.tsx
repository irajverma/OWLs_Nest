import Link from "next/link";
import { cn } from "cn";
import {
  Camera,
  GitCompare,
  Globe2,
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
    <main className="flex w-full flex-col">
      {/* Immersive Full-Width Editorial Food Photography Hero (Composition A) */}
      <section
        aria-label="Barcode lookup and camera scanner"
        className="relative w-full overflow-hidden border-b border-border bg-[#FFF9ED] dark:bg-[#1C1511]"
      >
        {/* Full-bleed edge-to-edge food photography backdrop */}
        {/* eslint-disable-next-line @next/next/no-img-element -- Bundled static full-width hero food photograph. */}
        <img
          src="/images/hero-food-backdrop.jpg"
          alt="Sunlit kitchen table arranged with vine tomatoes, lemons, fresh herbs, sweet corn, roasted almonds, olive oil, oats, lentils, and unbranded pantry cartons"
          className="pointer-events-none absolute inset-x-0 top-0 h-[320px] w-full object-cover object-[74%_24%] sm:inset-0 sm:h-full sm:object-[68%_45%]"
        />

        {/* Mobile vertical food-to-ivory/espresso fade */}
        <div
          aria-hidden="true"
          className="pointer-events-none absolute inset-0 bg-[linear-gradient(180deg,rgba(53,42,35,0.06)_0%,rgba(255,249,237,0.52)_200px,#FFF9ED_310px,#FFF9ED_100%)] dark:bg-[linear-gradient(180deg,rgba(28,21,17,0.12)_0%,rgba(28,21,17,0.70)_200px,#1C1511_310px,#1C1511_100%)] sm:hidden"
        />

        {/* Desktop/Tablet directional warm ivory / dark espresso scrim */}
        <div
          aria-hidden="true"
          className="pointer-events-none absolute inset-0 hidden sm:block sm:bg-[linear-gradient(96deg,rgba(255,249,237,0.97)_0%,rgba(255,249,237,0.92)_40%,rgba(255,249,237,0.62)_58%,rgba(53,42,35,0.14)_100%)] dark:sm:bg-[linear-gradient(96deg,rgba(28,21,17,0.96)_0%,rgba(28,21,17,0.90)_42%,rgba(28,21,17,0.62)_62%,rgba(28,21,17,0.22)_100%)]"
        />

        {/* Subtle warm ivory-to-transparent top edge wash */}
        <div
          aria-hidden="true"
          className="pointer-events-none absolute inset-x-0 top-0 h-20 bg-gradient-to-b from-[#FFF9ED]/55 to-transparent dark:from-[#1C1511]/65"
        />

        {/* Aligned Foreground Container */}
        <div className="relative z-10 mx-auto flex w-full max-w-6xl flex-col gap-6 px-4 pt-44 pb-7 sm:px-6 sm:py-10 lg:py-12">
          <div className="max-w-xl space-y-5">
            <div className="space-y-3">
              <p className="inline-flex items-center rounded-full border border-[#F3D878]/85 bg-[#FBF0C9]/92 px-3.5 py-1 text-[11px] font-bold tracking-[0.08em] text-[#8C3D26] uppercase shadow-2xs backdrop-blur-xs dark:border-[#C96B32]/40 dark:bg-[#352A23]/92 dark:text-[#F3D878]">
                Packaged-Food Label Intelligence
              </p>

              <h1 className="text-4xl font-extrabold tracking-tight text-[#352A23] sm:text-5xl lg:text-[3.25rem] lg:leading-[1.06] dark:text-[#FFF9ED]">
                Scan. Discover.{" "}
                <span className="text-[#A94F35] dark:text-[#E08248]">
                  Know Your Food.
                </span>
              </h1>

              <p className="max-w-lg text-base leading-relaxed text-[#57453A] sm:text-lg dark:text-[#DECFC0]">
                Inspect packaged food labels in seconds—get normalized nutrition
                facts, original ingredient text, allergen safety notices, and
                fail-closed A–E scoring transparency.
              </p>
            </div>

            {/* Frosted Warm Ivory / Espresso Action Surface */}
            <div className="flex flex-col gap-3 rounded-2xl border border-[#E5D7C1]/95 bg-[#FFF9ED]/92 p-4 shadow-[0_18px_40px_-16px_rgba(53,42,35,0.22)] backdrop-blur-md dark:border-[#4B3A2F] dark:bg-[#251C17]/92">
              <div className="flex flex-col gap-2.5 sm:flex-row sm:items-center">
                <Link
                  href="/scan"
                  className={cn(
                    buttonVariants({ variant: "default", size: "lg" }),
                    "h-12 w-full rounded-full bg-[#A94F35] px-6 text-sm font-bold text-[#FFF9ED] shadow-sm hover:bg-[#91412A] sm:w-auto dark:bg-[#E08248] dark:text-[#221813] dark:hover:bg-[#EA945D]"
                  )}
                >
                  <Camera className="size-4.5" aria-hidden="true" />
                  Scan with Camera
                </Link>

                <Link
                  href="/compare"
                  className={cn(
                    buttonVariants({ variant: "outline", size: "lg" }),
                    "h-12 w-full rounded-full border-[#DECDB4] bg-[#FFFFFF]/92 px-5 text-sm font-semibold text-[#352A23] hover:bg-[#F3D878]/35 sm:w-auto dark:border-[#4B3A2F] dark:bg-[#352A23]/92 dark:text-[#FFF9ED] dark:hover:bg-[#46382E]"
                  )}
                >
                  <GitCompare className="size-4" aria-hidden="true" />
                  Compare two products
                </Link>
              </div>

              <div className="relative flex items-center py-0.5">
                <div className="h-px flex-1 bg-[#E5D7C1] dark:bg-[#4B3A2F]" />
                <span className="px-3 text-[11px] font-semibold tracking-wider text-[#6B584B] uppercase dark:text-[#CBBAA9]">
                  or look up barcode number
                </span>
                <div className="h-px flex-1 bg-[#E5D7C1] dark:bg-[#4B3A2F]" />
              </div>

              <BarcodeEntryForm compactHero />
            </div>
          </div>

          {/* 3-Column Visual Summary Anchor Bar */}
          <div className="grid gap-3 rounded-2xl border border-[#E5D7C1]/95 bg-[#FFF9ED]/92 p-4 shadow-sm backdrop-blur-md sm:grid-cols-3 sm:divide-x sm:divide-[#E5D7C1] dark:border-[#4B3A2F] dark:bg-[#251C17]/92 dark:sm:divide-[#4B3A2F]">
            <a
              href="#scoring-guide"
              className="flex items-center gap-3 rounded-xl px-2 py-1 transition-colors hover:bg-[#F3D878]/30 dark:hover:bg-[#352A23]"
            >
              <span className="inline-flex size-10 shrink-0 items-center justify-center rounded-full bg-[#15803D] font-heading text-base font-extrabold text-white shadow-2xs">
                A
              </span>
              <div>
                <p className="text-sm font-bold text-[#352A23] dark:text-[#FFF9ED]">
                  Nutrition Score
                </p>
                <p className="text-xs text-[#6B584B] dark:text-[#CBBAA9]">
                  0–100 provisional quality rating
                </p>
              </div>
            </a>

            <a
              href="#scoring-guide"
              className="flex items-center gap-3 rounded-xl px-2 py-1 transition-colors hover:bg-[#F3D878]/30 sm:pl-5 dark:hover:bg-[#352A23]"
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
                <p className="text-sm font-bold text-[#352A23] dark:text-[#FFF9ED]">
                  A–E Grading
                </p>
                <p className="text-xs text-[#6B584B] dark:text-[#CBBAA9]">
                  Illustrative A–E scale
                </p>
              </div>
            </a>

            <div className="flex items-center gap-3 px-2 py-1 sm:pl-5">
              <span className="inline-flex size-10 shrink-0 items-center justify-center rounded-full bg-[#F3D878]/55 text-[#A94F35] dark:bg-[#3E3026] dark:text-[#F3D878]">
                <Globe2 className="size-5" aria-hidden="true" />
              </span>
              <div>
                <p className="text-sm font-bold text-[#352A23] dark:text-[#FFF9ED]">
                  Powered by Open Food Facts
                </p>
                <p className="text-xs text-[#6B584B] dark:text-[#CBBAA9]">
                  Freshness &amp; source transparency
                </p>
              </div>
            </div>
          </div>
        </div>
      </section>

      <div className="mx-auto flex w-full max-w-6xl flex-col gap-10 px-4 py-8 sm:px-6 sm:py-10">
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
      </div>
    </main>
  );
}
