"use client";

import { useState, useTransition } from "react";
import { useRouter } from "next/navigation";
import { AlertCircle, ArrowLeftRight, GitCompare, Loader2, X } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { safeValidateBarcode } from "@/lib/barcode";
import { buildCompareUrl } from "@/lib/compare";

interface CompareClientFormProps {
  initialBarcodeA: string | null;
  initialBarcodeB: string | null;
  onSubmitBarcodes?: (
    barcodeA: string | null,
    barcodeB: string | null
  ) => Promise<void> | void;
  externalPending?: boolean;
}

export function CompareClientForm({
  initialBarcodeA,
  initialBarcodeB,
  onSubmitBarcodes,
  externalPending = false,
}: CompareClientFormProps) {
  const router = useRouter();
  const [barcodeA, setBarcodeA] = useState(initialBarcodeA ?? "");
  const [barcodeB, setBarcodeB] = useState(initialBarcodeB ?? "");
  const [errorMsg, setErrorMsg] = useState<string | null>(null);
  const [isTransitionPending, startTransition] = useTransition();

  const isPending = isTransitionPending || externalPending;

  function handleSwap() {
    if (isPending) {
      return;
    }
    setBarcodeA(barcodeB);
    setBarcodeB(barcodeA);
    setErrorMsg(null);
  }

  function handleSubmit(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (isPending) {
      return;
    }

    const trimmedA = barcodeA.trim();
    const trimmedB = barcodeB.trim();
    if (!trimmedA && !trimmedB) {
      setErrorMsg("Enter at least one barcode to start a comparison.");
      return;
    }

    let validatedA: string | null = null;
    if (trimmedA !== "") {
      const checkA = safeValidateBarcode(trimmedA);
      if (!checkA.ok) {
        setErrorMsg(`Product A barcode: ${checkA.message}`);
        return;
      }
      validatedA = checkA.barcode.submitted;
    }

    let validatedB: string | null = null;
    if (trimmedB !== "") {
      const checkB = safeValidateBarcode(trimmedB);
      if (!checkB.ok) {
        setErrorMsg(`Product B barcode: ${checkB.message}`);
        return;
      }
      validatedB = checkB.barcode.submitted;
    }

    setErrorMsg(null);
    if (onSubmitBarcodes) {
      void onSubmitBarcodes(validatedA, validatedB);
      return;
    }
    const targetUrl = buildCompareUrl(validatedA, validatedB);
    startTransition(() => {
      router.push(targetUrl);
    });
  }

  return (
    <form onSubmit={handleSubmit} className="space-y-4" noValidate>
      <div className="grid gap-3 sm:grid-cols-[1fr_auto_1fr] sm:items-end">
        <div className="space-y-1.5">
          <label
            htmlFor="compare-barcode-a"
            className="text-xs font-medium text-muted-foreground"
          >
            Product A barcode
          </label>
          <div className="relative">
            <Input
              id="compare-barcode-a"
              name="barcodeA"
              type="text"
              inputMode="numeric"
              autoComplete="off"
              spellCheck={false}
              placeholder="e.g. 8901058003017"
              value={barcodeA}
              onChange={(e) => {
                setBarcodeA(e.target.value);
                if (errorMsg) setErrorMsg(null);
              }}
              disabled={isPending}
              className="pr-9 font-mono tabular-nums"
            />
            {barcodeA.length > 0 && !isPending && (
              <button
                type="button"
                onClick={() => setBarcodeA("")}
                aria-label="Clear Product A barcode"
                className="absolute top-1/2 right-2.5 inline-flex size-6 -translate-y-1/2 items-center justify-center rounded-md text-muted-foreground hover:bg-muted hover:text-foreground cursor-pointer"
              >
                <X className="size-3.5" aria-hidden="true" />
              </button>
            )}
          </div>
        </div>

        <div className="flex justify-center sm:pb-1">
          <Button
            type="button"
            variant="outline"
            size="sm"
            onClick={handleSwap}
            disabled={isPending}
            aria-label="Swap Product A and Product B barcodes"
            className="h-9 gap-1.5"
          >
            <ArrowLeftRight className="size-3.5" aria-hidden="true" />
            <span className="sm:hidden">Swap barcodes</span>
          </Button>
        </div>

        <div className="space-y-1.5">
          <label
            htmlFor="compare-barcode-b"
            className="text-xs font-medium text-muted-foreground"
          >
            Product B barcode
          </label>
          <div className="relative">
            <Input
              id="compare-barcode-b"
              name="barcodeB"
              type="text"
              inputMode="numeric"
              autoComplete="off"
              spellCheck={false}
              placeholder="e.g. 3017620422003"
              value={barcodeB}
              onChange={(e) => {
                setBarcodeB(e.target.value);
                if (errorMsg) setErrorMsg(null);
              }}
              disabled={isPending}
              className="pr-9 font-mono tabular-nums"
            />
            {barcodeB.length > 0 && !isPending && (
              <button
                type="button"
                onClick={() => setBarcodeB("")}
                aria-label="Clear Product B barcode"
                className="absolute top-1/2 right-2.5 inline-flex size-6 -translate-y-1/2 items-center justify-center rounded-md text-muted-foreground hover:bg-muted hover:text-foreground cursor-pointer"
              >
                <X className="size-3.5" aria-hidden="true" />
              </button>
            )}
          </div>
        </div>
      </div>

      {errorMsg && (
        <div
          role="alert"
          className="flex items-start gap-2 rounded-xl border border-danger-border bg-danger-bg px-3.5 py-2.5 text-xs text-danger-fg"
        >
          <AlertCircle className="mt-0.5 size-3.5 shrink-0" aria-hidden="true" />
          <span>{errorMsg}</span>
        </div>
      )}

      <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
        <div className="flex flex-wrap items-center gap-2 text-xs text-muted-foreground">
          <span>Enter the digits below each barcode.</span>
          <button
            type="button"
            disabled={isPending}
            onClick={() => {
              if (isPending) {
                return;
              }
              setBarcodeA("8901058003017");
              setBarcodeB("3017620422003");
              setErrorMsg(null);
            }}
            className="inline-flex items-center rounded-full border border-border bg-surface-subtle px-2.5 py-1 text-xs font-medium text-foreground transition-colors hover:border-primary/40 hover:bg-accent disabled:pointer-events-none disabled:opacity-50 cursor-pointer"
          >
            Try Pazzta vs. Nutella
          </button>
        </div>

        <Button
          type="submit"
          size="lg"
          disabled={isPending}
          className="w-full gap-2 sm:w-auto"
        >
          {isPending ? (
            <>
              <Loader2 className="size-4 animate-spin" aria-hidden="true" />
              Comparing...
            </>
          ) : (
            <>
              <GitCompare className="size-4" aria-hidden="true" />
              Compare products
            </>
          )}
        </Button>
      </div>
    </form>
  );
}
