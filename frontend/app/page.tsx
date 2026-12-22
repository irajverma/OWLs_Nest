import Link from "next/link";
import { AlertTriangle, Camera, FileText, GitCompare, Scale } from "lucide-react";
import { BarcodeEntryForm } from "@/components/lookup/BarcodeEntryForm";
import { HealthStatusIndicator } from "@/components/lookup/HealthStatusIndicator";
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
      "Missing nutrients stay unknown rather than zero, and conflicting numbers are disclosed instead of hidden.",
  },
  {
    icon: AlertTriangle,
    title: "Conservative allergen safety",
    description:
      "Unverified or missing allergen tags are marked unknown and are never presented as free-from.",
  },
  {
    icon: FileText,
    title: "Visible provenance & freshness",
    description:
      "See whether values are crowdsourced or derived and whether cached records need an upstream refresh.",
  },
] as const;

export default function HomePage() {
  return (
    <main className="mx-auto flex w-full max-w-4xl flex-col gap-8 px-4 py-8 sm:px-6 sm:py-12">
      <section className="space-y-3">
        <p className="text-xs font-semibold tracking-wider text-muted-foreground uppercase">
          Packaged food transparency
        </p>
        <h1 className="text-3xl font-bold tracking-tight text-foreground sm:text-4xl">
          Inspect food labels by barcode
        </h1>
        <p className="max-w-2xl text-base text-muted-foreground leading-relaxed">
          Enter a product barcode to retrieve normalized nutrition values,
          ingredient statements, allergen disclosures, and source freshness
          status from Open Food Facts.
        </p>
      </section>

      <Card>
        <CardHeader className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
          <div className="space-y-1">
            <CardTitle>Look up a product</CardTitle>
            <CardDescription>
              Validated locally before querying the backend cache and Open Food
              Facts API v3.
            </CardDescription>
          </div>
          <div className="flex flex-wrap items-center gap-2 shrink-0">
            <Link
              href="/compare"
              className={buttonVariants({
                variant: "outline",
                size: "lg",
                className: "h-10 gap-2 px-4",
              })}
            >
              <GitCompare className="size-4" aria-hidden="true" />
              Compare
            </Link>
            <Link
              href="/scan"
              className={buttonVariants({
                variant: "outline",
                size: "lg",
                className: "h-10 gap-2 px-4",
              })}
            >
              <Camera className="size-4" aria-hidden="true" />
              Scan with camera
            </Link>
          </div>
        </CardHeader>
        <CardContent>
          <BarcodeEntryForm />
        </CardContent>
      </Card>

      <section
        aria-label="Data transparency principles"
        className="grid gap-4 sm:grid-cols-3"
      >
        {TRUST_PILLARS.map((pillar) => {
          const Icon = pillar.icon;
          return (
            <Card key={pillar.title} className="bg-muted/20">
              <CardHeader className="gap-2 p-4 sm:p-5">
                <div className="inline-flex size-8 items-center justify-center rounded-lg border border-border bg-background text-foreground">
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

      <HealthStatusIndicator />
    </main>
  );
}
