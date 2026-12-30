"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { RotateCw } from "lucide-react";
import { loadCompareSlotAction } from "@/app/compare/actions";
import { CompareClientForm } from "@/components/compare/CompareClientForm";
import { ProductComparisonView } from "@/components/compare/ProductComparisonView";
import { Button } from "@/components/ui/button";
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";
import {
  buildCompareUrl,
  parseCompareSearchParams,
  updateCompareSessionCache,
} from "@/lib/compare";
import type { ProductRouteViewModel } from "@/lib/product-view";

interface CompareWorkspaceProps {
  initialBarcodeA: string | null;
  initialBarcodeB: string | null;
  initialLeft: ProductRouteViewModel | null;
  initialRight: ProductRouteViewModel | null;
}

function createInitialSessionSlots(
  initialBarcodeA: string | null,
  initialLeft: ProductRouteViewModel | null,
  initialBarcodeB: string | null,
  initialRight: ProductRouteViewModel | null
): Map<string, ProductRouteViewModel> {
  const map = new Map<string, ProductRouteViewModel>();
  updateCompareSessionCache(
    map,
    initialBarcodeA,
    initialLeft,
    initialBarcodeB,
    initialRight
  );
  return map;
}

export function CompareWorkspace({
  initialBarcodeA,
  initialBarcodeB,
  initialLeft,
  initialRight,
}: CompareWorkspaceProps) {
  const sessionSlotsRef = useRef<Map<string, ProductRouteViewModel> | null>(
    null
  );
  if (sessionSlotsRef.current === null) {
    sessionSlotsRef.current = createInitialSessionSlots(
      initialBarcodeA,
      initialLeft,
      initialBarcodeB,
      initialRight
    );
  }
  const requestSeqRef = useRef(0);

  const [barcodeA, setBarcodeA] = useState<string | null>(initialBarcodeA);
  const [barcodeB, setBarcodeB] = useState<string | null>(initialBarcodeB);
  const [leftView, setLeftView] = useState<ProductRouteViewModel | null>(
    initialLeft
  );
  const [rightView, setRightView] = useState<ProductRouteViewModel | null>(
    initialRight
  );
  const [reusedInSession, setReusedInSession] = useState(false);
  const [isUpdating, setIsUpdating] = useState(false);

  const applySelection = useCallback(
    async (
      nextA: string | null,
      nextB: string | null,
      options: { pushHistory: boolean; forceRefresh: boolean }
    ) => {
      const seq = ++requestSeqRef.current;
      const cacheMap = sessionSlotsRef.current!;

      if (options.forceRefresh) {
        if (nextA) cacheMap.delete(nextA);
        if (nextB) cacheMap.delete(nextB);
      }

      const cachedA = nextA ? cacheMap.get(nextA) ?? null : null;
      const cachedB = nextB ? cacheMap.get(nextB) ?? null : null;

      const needFetchA = nextA !== null && cachedA === null;
      const needFetchB = nextB !== null && cachedB === null && nextB !== nextA;

      const usedCachedSlot =
        !options.forceRefresh &&
        ((nextA !== null && cachedA !== null) ||
          (nextB !== null && (cachedB !== null || nextB === nextA)));

      if (!needFetchA && !needFetchB) {
        setBarcodeA(nextA);
        setBarcodeB(nextB);
        setLeftView(cachedA);
        setRightView(nextB === nextA ? cachedA : cachedB);
        setReusedInSession(usedCachedSlot);
        setIsUpdating(false);
        if (options.pushHistory && typeof window !== "undefined") {
          const targetUrl = buildCompareUrl(nextA, nextB);
          const currentPath = `${window.location.pathname}${window.location.search}`;
          if (currentPath !== targetUrl) {
            window.history.pushState(null, "", targetUrl);
          }
        }
        return;
      }

      setIsUpdating(true);
      try {
        const [fetchedA, fetchedB] = await Promise.all([
          needFetchA && nextA
            ? loadCompareSlotAction(nextA)
            : Promise.resolve(cachedA),
          needFetchB && nextB
            ? loadCompareSlotAction(nextB)
            : Promise.resolve(cachedB),
        ]);

        if (requestSeqRef.current !== seq) {
          return;
        }

        const resolvedLeft = nextA === null ? null : fetchedA;
        const resolvedRight =
          nextB === null ? null : nextB === nextA ? resolvedLeft : fetchedB;

        updateCompareSessionCache(
          cacheMap,
          nextA,
          resolvedLeft,
          nextB,
          resolvedRight
        );

        setBarcodeA(nextA);
        setBarcodeB(nextB);
        setLeftView(resolvedLeft);
        setRightView(resolvedRight);
        setReusedInSession(usedCachedSlot);

        if (options.pushHistory && typeof window !== "undefined") {
          const targetUrl = buildCompareUrl(nextA, nextB);
          const currentPath = `${window.location.pathname}${window.location.search}`;
          if (currentPath !== targetUrl) {
            window.history.pushState(null, "", targetUrl);
          }
        }
      } finally {
        if (requestSeqRef.current === seq) {
          setIsUpdating(false);
        }
      }
    },
    []
  );

  // Restore comparison state when browser Back/Forward traverses pushState URLs.
  useEffect(() => {
    if (typeof window === "undefined") {
      return;
    }
    const handlePopState = () => {
      const qs = new URLSearchParams(window.location.search);
      const { barcodeA: popA, barcodeB: popB } = parseCompareSearchParams({
        a: qs.get("a") ?? undefined,
        b: qs.get("b") ?? undefined,
      });
      void applySelection(popA, popB, {
        pushHistory: false,
        forceRefresh: false,
      });
    };
    window.addEventListener("popstate", handlePopState);
    return () => {
      window.removeEventListener("popstate", handlePopState);
    };
  }, [applySelection]);

  const hasFreshnessConcern =
    (leftView?.kind === "ok" && leftView.product.provenance.freshness_warning) ||
    (rightView?.kind === "ok" && rightView.product.provenance.freshness_warning);

  return (
    <>
      <Card>
        <CardHeader className="pb-4">
          <CardTitle className="text-base">Enter two product barcodes</CardTitle>
          <CardDescription>
            Compare any two packaged food products side by side.
          </CardDescription>
        </CardHeader>
        <CardContent>
          <CompareClientForm
            key={`${barcodeA ?? ""}|${barcodeB ?? ""}`}
            initialBarcodeA={barcodeA}
            initialBarcodeB={barcodeB}
            externalPending={isUpdating}
            onSubmitBarcodes={(nextA, nextB) =>
              applySelection(nextA, nextB, {
                pushHistory: true,
                forceRefresh: false,
              })
            }
          />
        </CardContent>
      </Card>

      {(barcodeA !== null || barcodeB !== null) && (
        <div className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-border/80 bg-surface-subtle/70 px-3.5 py-2 text-xs text-muted-foreground">
          <span>
            {reusedInSession
              ? hasFreshnessConcern
                ? "Showing session-loaded product details (one or more items carry an age notice)."
                : "Reusing loaded product details from this comparison session."
              : "Loaded live product records."}
          </span>
          <Button
            type="button"
            variant="ghost"
            size="xs"
            disabled={isUpdating}
            onClick={() =>
              void applySelection(barcodeA, barcodeB, {
                pushHistory: false,
                forceRefresh: true,
              })
            }
            aria-label="Refresh product comparison data"
            className="h-7 gap-1.5 px-2.5 text-xs text-foreground"
          >
            <RotateCw
              className={isUpdating ? "size-3 animate-spin" : "size-3"}
              aria-hidden="true"
            />
            <span>{isUpdating ? "Refreshing..." : "Refresh comparison"}</span>
          </Button>
        </div>
      )}

      <ProductComparisonView left={leftView} right={rightView} />
    </>
  );
}
