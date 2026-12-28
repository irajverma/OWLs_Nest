import Link from "next/link";
import { ArrowLeft, FileQuestion } from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { buttonVariants } from "@/components/ui/button";
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
} from "@/components/ui/card";

export default function NotFound() {
  return (
    <main className="mx-auto flex w-full max-w-3xl flex-col gap-6 px-4 py-10 sm:px-6 sm:py-14">
      <Card>
        <CardHeader className="space-y-3">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div className="flex items-center gap-3">
              <div className="inline-flex size-10 items-center justify-center rounded-xl border border-border bg-surface-subtle">
                <FileQuestion className="size-5 text-primary" aria-hidden="true" />
              </div>
              <h1 className="text-xl font-bold tracking-tight text-foreground">
                Page not found
              </h1>
            </div>
            <Badge variant="outline">HTTP 404</Badge>
          </div>
          <CardDescription>
            The requested OWL&apos;s Nest route does not exist or has moved.
          </CardDescription>
        </CardHeader>

        <CardContent className="space-y-4">
          <p className="text-sm leading-relaxed text-muted-foreground">
            Return to the barcode lookup page to inspect a packaged food
            product by EAN-8, UPC-A, EAN-13, or GTIN-14 barcode.
          </p>

          <div>
            <Link
              href="/"
              className={buttonVariants({ variant: "default", size: "lg" })}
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
