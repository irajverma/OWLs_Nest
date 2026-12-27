"use client";

import { useState, useTransition } from "react";
import { useRouter } from "next/navigation";
import { AlertCircle, ArrowLeftRight, GitCompare, Loader2 } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { safeValidateBarcode } from "@/lib/barcode";
import { buildCompareUrl } from "@/lib/compare";

interface CompareClientFormProps {
  initialBarcodeA: string | null;
  initialBarcodeB: string | null;
}

export function CompareClientForm({
  initialBarcodeA,
  initialBarcodeB,
}: CompareClientFormProps) {
  const router = useRouter();
  const [barcodeA, setBarcodeA] = useState(initialBarcodeA ?? "");
  const [barcodeB, setBarcodeB] = useState(initialBarcodeB ?? "");
  const [errorMsg, setErrorMsg] = useState<string | null>(null);
  const [isPending, startTransition] = useTransition();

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
            className="font-mono"
          />
        </div>

        <div className="flex justify-center sm:pb-0.5">
          <Button
            type="button"
            variant="outline"
            size="sm"
            onClick={handleSwap}
            disabled={isPending}
            aria-label="Swap Product A and Product B barcodes"
            className="gap-1.5"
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
            className="font-mono"
          />
        </div>
      </div>

      {errorMsg && (
        <div
          role="alert"
          className="flex items-start gap-2 rounded-lg border border-destructive/30 bg-destructive/10 px-3 py-2 text-xs text-destructive"
        >
          <AlertCircle className="mt-0.5 size-3.5 shrink-0" aria-hidden="true" />
          <span>{errorMsg}</span>
        </div>
      )}

      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex flex-wrap items-center gap-2 text-xs text-muted-foreground">
          <span>Supports EAN-8, UPC-A, EAN-13, and GTIN-14.</span>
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
            className="font-medium text-foreground underline underline-offset-4 hover:text-primary disabled:pointer-events-none disabled:opacity-50"
          >
            Fill sample barcodes
          </button>
        </div>

        <Button type="submit" disabled={isPending} className="gap-2">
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
