import Link from "next/link";
import {
  Camera,
  FileSearch,
  GitCompare,
  Scale,
  ShieldAlert,
  Sparkles,
} from "lucide-react";
import { BarcodeEntryForm } from "@/components/lookup/BarcodeEntryForm";
import { RecentScanStrip } from "@/components/lookup/RecentScanStrip";
import { Badge } from "@/components/ui/badge";
import { buttonVariants } from "@/components/ui/button";
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";

const TRUST_PILLARS = [
  {
    icon: Scale,
    title: "Honest nutrition reporting",
    description:
      "Missing nutrients stay explicitly unknown rather than zero, and conflicting readings are disclosed instead of silently replaced.",
  },
  {
    icon: ShieldAlert,
    title: "Conservative allergen safety",
    description:
      "Unverified or absent allergen tags are surfaced as unknown and are never presented as certified allergen-free.",
  },
  {
    icon: FileSearch,
    title: "Visible provenance & freshness",
    description:
      "See whether values are declared, calculated, or crowdsourced, and check cache freshness timestamps at a glance.",
  },
] as const;

export default function HomePage() {
  return (
    <main className="mx-auto w-full max-w-6xl px-4 py-8 sm:px-6 sm:py-12">
      <div className="mx-auto flex max-w-4xl flex-col gap-8">
        <section className="space-y-4">
          <Badge variant="secondary" className="border-primary/20 bg-accent text-accent-foreground">
            <Sparkles className="size-3" aria-hidden="true" />
            Packaged Food Label Intelligence
          </Badge>

          <div className="space-y-3">
            <h1 className="text-3xl font-extrabold tracking-tight text-foreground sm:text-4xl lg:text-[2.65rem] lg:leading-[1.12]">
              Inspect food labels by barcode—without hidden guesses
            </h1>
            <p className="max-w-2xl text-base leading-relaxed text-muted-foreground">
              Enter or scan any packaged food barcode to inspect normalized
              nutrition facts, original ingredient text, allergen uncertainty,
              and Open Food Facts source provenance.
            </p>
          </div>
        </section>

        <Card className="border-border/90 shadow-sm">
          <CardHeader className="flex flex-col gap-3 border-b border-border/70 pb-4 sm:flex-row sm:items-center sm:justify-between">
            <div className="space-y-0.5">
              <CardTitle>Look up a packaged product</CardTitle>
              <CardDescription>
                Instant GS1 check-digit validation, normalized nutrition bases,
                and source transparency.
              </CardDescription>
            </div>
            <div className="flex flex-wrap items-center gap-2 shrink-0">
              <Link
                href="/scan"
                className={buttonVariants({
                  variant: "secondary",
                  size: "default",
                  className: "gap-2",
                })}
              >
                <Camera className="size-4" aria-hidden="true" />
                Scan with camera
              </Link>
              <Link
                href="/compare"
                className={buttonVariants({
                  variant: "outline",
                  size: "default",
                  className: "gap-2",
                })}
              >
                <GitCompare className="size-4" aria-hidden="true" />
                Compare
              </Link>
            </div>
          </CardHeader>
          <CardContent className="pt-5">
            <BarcodeEntryForm />
          </CardContent>
        </Card>

        <RecentScanStrip />

        <section
          aria-label="Data transparency principles"
          className="grid gap-4 sm:grid-cols-3"
        >
          {TRUST_PILLARS.map((pillar) => {
            const Icon = pillar.icon;
            return (
              <Card key={pillar.title} className="bg-card/85">
                <CardHeader className="gap-2.5 p-5">
                  <div className="inline-flex size-9 items-center justify-center rounded-xl border border-primary/15 bg-accent text-primary">
                    <Icon className="size-4" aria-hidden="true" />
                  </div>
                  <CardTitle className="text-sm font-semibold">
                    {pillar.title}
                  </CardTitle>
                  <CardDescription className="text-xs leading-relaxed">
                    {pillar.description}
                  </CardDescription>
                </CardHeader>
              </Card>
            );
          })}
        </section>
      </div>
    </main>
  );
}
