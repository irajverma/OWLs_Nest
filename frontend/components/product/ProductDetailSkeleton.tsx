import { Card, CardContent, CardHeader } from "@/components/ui/card";

export function ProductDetailSkeleton() {
  return (
    <div
      role="status"
      aria-label="Loading product details"
      className="flex flex-col gap-6"
    >
      <span className="sr-only">Loading product information...</span>

      <div className="flex items-center justify-between">
        <div className="flex gap-2">
          <div className="h-8 w-24 animate-pulse rounded-full bg-muted" />
          <div className="h-8 w-24 animate-pulse rounded-full bg-muted" />
        </div>
        <div className="flex gap-2">
          <div className="h-6 w-20 animate-pulse rounded-full bg-muted" />
          <div className="h-6 w-32 animate-pulse rounded-full bg-muted" />
        </div>
      </div>

      {/* Full-width ProductIdentityCard placeholder */}
      <Card>
        <CardHeader className="pb-4">
          <div className="flex flex-col gap-5 sm:flex-row sm:items-center">
            <div className="mx-auto aspect-square w-full max-w-44 animate-pulse rounded-2xl bg-muted sm:mx-0" />
            <div className="flex-1 space-y-3">
              <div className="h-4 w-28 animate-pulse rounded bg-muted" />
              <div className="h-8 w-3/4 animate-pulse rounded bg-muted" />
              <div className="h-4 w-1/2 animate-pulse rounded bg-muted" />
              <div className="flex gap-4 pt-1">
                <div className="h-4 w-32 animate-pulse rounded bg-muted" />
                <div className="h-4 w-36 animate-pulse rounded bg-muted" />
              </div>
            </div>
          </div>
        </CardHeader>
        <CardContent className="grid grid-cols-2 gap-4 border-t border-border pt-4 lg:grid-cols-4">
          <div className="h-10 animate-pulse rounded-lg bg-muted" />
          <div className="h-10 animate-pulse rounded-lg bg-muted" />
          <div className="h-10 animate-pulse rounded-lg bg-muted" />
          <div className="h-10 animate-pulse rounded-lg bg-muted" />
        </CardContent>
      </Card>

      {/* Unified LabelVerificationSummary placeholder */}
      <Card>
        <CardHeader className="space-y-2 border-b border-border/80 pb-4">
          <div className="h-3.5 w-40 animate-pulse rounded bg-muted" />
          <div className="h-6 w-64 animate-pulse rounded bg-muted" />
        </CardHeader>
        <CardContent className="space-y-6 pt-6">
          <div className="grid gap-6 lg:grid-cols-[minmax(290px,0.92fr)_1.28fr]">
            <div className="space-y-4 rounded-2xl border border-border p-5">
              <div className="mx-auto h-40 w-64 animate-pulse rounded-t-full bg-muted" />
              <div className="h-20 animate-pulse rounded-xl bg-muted" />
            </div>
            <div className="space-y-4">
              <div className="grid grid-cols-2 gap-3 sm:grid-cols-3">
                <div className="h-20 animate-pulse rounded-2xl bg-muted" />
                <div className="h-20 animate-pulse rounded-2xl bg-muted" />
                <div className="h-20 animate-pulse rounded-2xl bg-muted" />
                <div className="h-20 animate-pulse rounded-2xl bg-muted" />
                <div className="h-20 animate-pulse rounded-2xl bg-muted" />
                <div className="h-20 animate-pulse rounded-2xl bg-muted" />
              </div>
              <div className="grid gap-3 sm:grid-cols-2">
                <div className="h-28 animate-pulse rounded-2xl bg-muted" />
                <div className="h-28 animate-pulse rounded-2xl bg-muted" />
              </div>
            </div>
          </div>
        </CardContent>
      </Card>
    </div>
  );
}
