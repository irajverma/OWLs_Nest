"use client";

import { useSyncExternalStore } from "react";
import Link from "next/link";
import { ArrowRight, History } from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { buttonVariants } from "@/components/ui/button";
import {
  getRecentScanSnapshot,
  type RecentScanRecord,
  subscribeRecentScan,
} from "@/lib/scanner";

export function RecentScanStrip() {
  const recentScan = useSyncExternalStore<RecentScanRecord | null>(
    subscribeRecentScan,
    getRecentScanSnapshot,
    () => null
  );

  if (recentScan === null) {
    return null;
  }

  return (
    <div
      aria-label="Recent barcode scan"
      className="flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-border bg-card px-4 py-3 shadow-2xs"
    >
      <div className="flex min-w-0 items-center gap-3">
        <span className="inline-flex size-8 shrink-0 items-center justify-center rounded-lg bg-accent text-accent-foreground">
          <History className="size-4" aria-hidden="true" />
        </span>
        <div className="min-w-0">
          <p className="text-[11px] font-medium tracking-wide text-muted-foreground uppercase">
            Last scanned in this session
          </p>
          <div className="flex flex-wrap items-center gap-2">
            <span className="font-mono text-sm font-semibold text-foreground wrap-anywhere">
              {recentScan.barcode}
            </span>
            <Badge variant="outline" className="text-[11px]">
              {recentScan.barcodeFormat}
            </Badge>
          </div>
        </div>
      </div>

      <Link
        href={`/product/${encodeURIComponent(recentScan.barcode)}`}
        className={buttonVariants({ variant: "outline", size: "sm" })}
      >
        Open report
        <ArrowRight className="size-3.5" aria-hidden="true" />
      </Link>
    </div>
  );
}
