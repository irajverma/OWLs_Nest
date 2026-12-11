"use client";

import Link from "next/link";
import { AlertTriangle, ArrowLeft, RotateCw } from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Button, buttonVariants } from "@/components/ui/button";
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";

export default function ProductRouteError({
  reset,
}: {
  error: Error & { digest?: string };
  reset: () => void;
}) {
  return (
    <main className="mx-auto flex w-full max-w-3xl flex-col gap-6 px-4 py-10 sm:px-6 sm:py-14">
      <Card>
        <CardHeader className="space-y-3">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div className="flex items-center gap-2.5">
              <div className="inline-flex size-9 items-center justify-center rounded-lg border border-destructive/30 bg-destructive/10">
                <AlertTriangle className="size-5 text-destructive" aria-hidden="true" />
              </div>
              <CardTitle className="text-xl">
                Unable to display this product page
              </CardTitle>
            </div>
            <Badge variant="destructive">Render error</Badge>
          </div>
          <CardDescription>
            An unexpected display error prevented this product page from
            rendering completely.
          </CardDescription>
        </CardHeader>

        <CardContent className="space-y-4">
          <p className="text-sm leading-relaxed text-muted-foreground">
            You can retry loading this product view, or return to the main
            barcode lookup page. Internal diagnostics are hidden to protect
            system integrity.
          </p>

          <div className="flex flex-wrap items-center gap-3">
            <Button
              type="button"
              variant="default"
              size="lg"
              className="h-9 gap-2 px-4"
              onClick={() => reset()}
            >
              <RotateCw className="size-4" aria-hidden="true" />
              Try again
            </Button>
            <Link
              href="/"
              className={buttonVariants({ variant: "outline", size: "lg" })}
            >
              <ArrowLeft className="size-4" aria-hidden="true" />
              Back to barcode lookup
            </Link>
          </div>
        </CardContent>
      </Card>
    </main>
  );
}
