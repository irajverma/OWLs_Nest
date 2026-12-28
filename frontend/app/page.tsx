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
        className="relative w-full overflow-hidden border-b border-[#E3D7C4] bg-[#F7F1E4] dark:border-[#3A291F] dark:bg-[#19110C]"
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
          className="pointer-events-none absolute inset-0 bg-[linear-gradient(180deg,rgba(34,22,16,0.06)_0%,rgba(247,241,228,0.48)_200px,#F7F1E4_310px,#F7F1E4_100%)] dark:bg-[linear-gradient(180deg,rgba(25,17,12,0.10)_0%,rgba(25,17,12,0.68)_200px,#19110C_310px,#19110C_100%)] sm:hidden"
        />

        {/* Desktop/Tablet directional warm ivory / dark espresso scrim */}
        <div
          aria-hidden="true"
          className="pointer-events-none absolute inset-0 hidden sm:block sm:bg-[linear-gradient(96deg,rgba(251,247,239,0.97)_0%,rgba(249,243,231,0.92)_40%,rgba(247,241,228,0.62)_58%,rgba(34,22,16,0.14)_100%)] dark:sm:bg-[linear-gradient(96deg,rgba(25,17,12,0.96)_0%,rgba(25,17,12,0.90)_42%,rgba(25,17,12,0.62)_62%,rgba(25,17,12,0.22)_100%)]"
        />

        {/* Subtle warm butter-to-terracotta top illumination band */}
        <div
          aria-hidden="true"
          className="pointer-events-none absolute inset-x-0 top-0 h-20 bg-gradient-to-b from-[#FBF7EF]/55 to-transparent dark:from-[#19110C]/65"
        />

        {/* Aligned Foreground Container */}
        <div className="relative z-10 mx-auto flex w-full max-w-6xl flex-col gap-6 px-4 pt-44 pb-7 sm:px-6 sm:py-10 lg:py-12">
          <div className="max-w-xl space-y-5">
            <div className="space-y-3">
              <p className="inline-flex items-center rounded-full border border-[#D8B88A]/80 bg-[#FBF3DC]/90 px-3.5 py-1 text-[11px] font-bold tracking-[0.08em] text-[#7A3516] uppercase shadow-2xs backdrop-blur-xs dark:border-[#6A4A33] dark:bg-[#2B1D14]/90 dark:text-[#F4CA7A]">
                Packaged-Food Label Intelligence
              </p>

              <h1 className="text-4xl font-extrabold tracking-tight text-[#221610] sm:text-5xl lg:text-[3.25rem] lg:leading-[1.06] dark:text-[#FBF7EF]">
                Scan. Discover.{" "}
                <span className="text-[#A9411A] dark:text-[#E88C57]">
                  Know Your Food.
                </span>
              </h1>

              <p className="max-w-lg text-base leading-relaxed text-[#4E3B30] sm:text-lg dark:text-[#DFD2C3]">
                Inspect packaged food labels in seconds—get normalized nutrition
                facts, original ingredient text, allergen safety notices, and
                fail-closed A–E scoring transparency.
              </p>
            </div>

            {/* Frosted Warm Ivory / Espresso Action Surface */}
            <div className="flex flex-col gap-3 rounded-2xl border border-[#DFD1BC]/95 bg-[#FBF8F1]/92 p-4 shadow-[0_18px_40px_-16px_rgba(34,22,16,0.22)] backdrop-blur-md dark:border-[#493529] dark:bg-[#201610]/90">
              <div className="flex flex-col gap-2.5 sm:flex-row sm:items-center">
                <Link
                  href="/scan"
                  className={cn(
                    buttonVariants({ variant: "default", size: "lg" }),
                    "h-12 w-full rounded-full bg-[#A9411A] px-6 text-sm font-bold text-white shadow-sm hover:bg-[#8E3513] sm:w-auto dark:bg-[#C85A2B] dark:text-[#FFFDF8] dark:hover:bg-[#D96B3A]"
                  )}
                >
                  <Camera className="size-4.5" aria-hidden="true" />
                  Scan with Camera
                </Link>

                <Link
                  href="/compare"
                  className={cn(
                    buttonVariants({ variant: "outline", size: "lg" }),
                    "h-12 w-full rounded-full border-[#D6C6B0] bg-[#FFFDF8]/90 px-5 text-sm font-semibold text-[#221610] hover:bg-[#F5E6C4]/75 sm:w-auto dark:border-[#4A3529] dark:bg-[#2B1D15]/90 dark:text-[#FBF7EF] dark:hover:bg-[#3A271C]"
                  )}
                >
                  <GitCompare className="size-4" aria-hidden="true" />
                  Compare two products
                </Link>
              </div>

              <div className="relative flex items-center py-0.5">
                <div className="h-px flex-1 bg-[#DFD1BC] dark:bg-[#453226]" />
                <span className="px-3 text-[11px] font-semibold tracking-wider text-[#6E5647] uppercase dark:text-[#BCAE9E]">
                  or look up barcode number
                </span>
                <div className="h-px flex-1 bg-[#DFD1BC] dark:bg-[#453226]" />
              </div>

              <BarcodeEntryForm compactHero />
            </div>
          </div>

          {/* 3-Column Visual Summary Anchor Bar */}
          <div className="grid gap-3 rounded-2xl border border-[#DFD1BC]/95 bg-[#FBF8F1]/92 p-4 shadow-sm backdrop-blur-md sm:grid-cols-3 sm:divide-x sm:divide-[#DFD1BC] dark:border-[#493529] dark:bg-[#201610]/90 dark:sm:divide-[#453226]">
            <a
              href="#scoring-guide"
              className="flex items-center gap-3 rounded-xl px-2 py-1 transition-colors hover:bg-[#F5E9CE]/55 dark:hover:bg-[#2D2018]"
            >
              <span className="inline-flex size-10 shrink-0 items-center justify-center rounded-full bg-[#15803D] font-heading text-base font-extrabold text-white shadow-2xs">
                A
              </span>
              <div>
                <p className="text-sm font-bold text-[#221610] dark:text-[#FBF7EF]">
                  Nutrition Score
                </p>
                <p className="text-xs text-[#6B5445] dark:text-[#BEB0A0]">
                  0–100 provisional quality rating
                </p>
              </div>
            </a>

            <a
              href="#scoring-guide"
              className="flex items-center gap-3 rounded-xl px-2 py-1 transition-colors hover:bg-[#F5E9CE]/55 sm:pl-5 dark:hover:bg-[#2D2018]"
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
                <p className="text-sm font-bold text-[#221610] dark:text-[#FBF7EF]">
                  A–E Grading
                </p>
                <p className="text-xs text-[#6B5445] dark:text-[#BEB0A0]">
                  Illustrative A–E scale
                </p>
              </div>
            </a>

            <div className="flex items-center gap-3 px-2 py-1 sm:pl-5">
              <span className="inline-flex size-10 shrink-0 items-center justify-center rounded-full bg-[#F6E6BC] text-[#9F3B15] dark:bg-[#3A271A] dark:text-[#F4CA7A]">
                <Globe2 className="size-5" aria-hidden="true" />
              </span>
              <div>
                <p className="text-sm font-bold text-[#221610] dark:text-[#FBF7EF]">
                  Powered by Open Food Facts
                </p>
                <p className="text-xs text-[#6B5445] dark:text-[#BEB0A0]">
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
