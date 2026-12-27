import Link from "next/link";
import { AlertCircle, ArrowLeft, SearchX, WifiOff } from "lucide-react";
import { BarcodeEntryForm } from "@/components/lookup/BarcodeEntryForm";
import { ProductRetryButton } from "@/components/product/ProductRetryButton";
import { Badge } from "@/components/ui/badge";
import { buttonVariants } from "@/components/ui/button";
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";
import type { ProductErrorPresentation } from "@/lib/product-view";

interface ProductErrorViewProps {
  submittedBarcode: string;
  presentation: ProductErrorPresentation;
}

function renderStatusIcon(kind: ProductErrorPresentation["kind"]) {
  if (kind === "not_found" || kind === "non_food") {
    return <SearchX className="size-5 text-muted-foreground" aria-hidden="true" />;
  }
  if (
    kind === "network_error" ||
    kind === "upstream_timeout" ||
    kind === "upstream_unavailable"
  ) {
    return <WifiOff className="size-5 text-amber-700" aria-hidden="true" />;
  }
  return <AlertCircle className="size-5 text-destructive" aria-hidden="true" />;
}

export function ProductErrorView({
  submittedBarcode,
  presentation,
}: ProductErrorViewProps) {
  return (
    <div className="mx-auto flex w-full max-w-3xl flex-col gap-6">
      <div>
        <Link
          href="/"
          className={buttonVariants({ variant: "outline", size: "sm" })}
        >
          <ArrowLeft className="size-3.5" aria-hidden="true" />
          Back to barcode lookup
        </Link>
      </div>

      <Card>
        <CardHeader className="space-y-3">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div className="flex items-center gap-2.5">
              <div className="inline-flex size-9 items-center justify-center rounded-lg border border-border bg-muted/40">
                {renderStatusIcon(presentation.kind)}
              </div>
              <h1 className="text-xl font-semibold leading-snug tracking-tight">
                {presentation.title}
              </h1>
            </div>

            <div className="flex flex-wrap items-center gap-2">
              <Badge variant={presentation.tone}>
                {presentation.httpStatusLabel}
              </Badge>
              <Badge variant="outline" className="font-mono text-[11px]">
                {presentation.code}
              </Badge>
            </div>
          </div>

          {submittedBarcode && (
            <p className="text-xs text-muted-foreground">
              Requested barcode:{" "}
              <span className="font-mono font-medium text-foreground">
                {submittedBarcode}
              </span>
            </p>
          )}
        </CardHeader>

        <CardContent className="space-y-4">
          <div className="space-y-2 text-sm leading-relaxed text-foreground">
            <p>{presentation.description}</p>
            <p className="text-muted-foreground">{presentation.guidance}</p>
          </div>

          {presentation.retryAfterSeconds !== null && (
            <p className="rounded-lg border border-amber-600/30 bg-amber-500/10 px-3 py-2 text-xs font-medium text-amber-950">
              Suggested wait window: {presentation.retryAfterSeconds} second
              {presentation.retryAfterSeconds === 1 ? "" : "s"}.
            </p>
          )}

          <div className="flex flex-wrap items-center gap-3 pt-1">
            <Link
              href="/"
              className={buttonVariants({ variant: "default", size: "lg" })}
            >
              Return to barcode lookup
            </Link>
            {presentation.canRetry && <ProductRetryButton />}
          </div>
        </CardContent>
      </Card>

      <Card>
        <CardHeader>
          <CardTitle className="text-base">Try another barcode</CardTitle>
          <CardDescription>
            Enter an EAN-8, UPC-A, EAN-13, or GTIN-14 barcode to inspect another
            packaged food item.
          </CardDescription>
        </CardHeader>
        <CardContent>
          <BarcodeEntryForm />
        </CardContent>
      </Card>
    </div>
  );
}
