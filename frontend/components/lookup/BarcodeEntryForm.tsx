"use client";

import { useEffect, useId, useRef, useState, useTransition } from "react";
import { useRouter } from "next/navigation";
import { AlertCircle, ArrowRight, Loader2, Search, X } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { safeValidateBarcode } from "@/lib/barcode";

const SAMPLE_BARCODES: readonly { code: string; name: string; format: string }[] = [
  { code: "8901058003017", name: "Maggi Pazzta Masala Penne", format: "EAN-13" },
  { code: "3017620422003", name: "Nutella Hazelnut Spread", format: "EAN-13" },
  { code: "89080795", name: "Maggi Masala Magic", format: "EAN-8" },
];

export function BarcodeEntryForm() {
  const router = useRouter();
  const inputId = useId();
  const helpId = useId();
  const errorId = useId();

  const [rawBarcode, setRawBarcode] = useState("");
  const [validationError, setValidationError] = useState<string | null>(null);
  const [isNavigating, setIsNavigating] = useState(false);
  const [isPending, startTransition] = useTransition();
  const submittingRef = useRef(false);
  const inputRef = useRef<HTMLInputElement>(null);

  // Reset navigation lock when Next.js 16 <Activity> hides/unmounts this route.
  useEffect(() => {
    return () => {
      submittingRef.current = false;
      setIsNavigating(false);
    };
  }, []);

  const isBusy = isNavigating || isPending;

  function handleChange(value: string) {
    setRawBarcode(value);
    if (validationError !== null) {
      setValidationError(null);
    }
  }

  function handleClear() {
    if (isBusy) {
      return;
    }
    setRawBarcode("");
    setValidationError(null);
    inputRef.current?.focus();
  }

  function handleSampleSelect(code: string) {
    if (isBusy) {
      return;
    }
    setRawBarcode(code);
    setValidationError(null);
    inputRef.current?.focus();
  }

  function handleSubmit(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (isBusy || submittingRef.current) {
      return;
    }

    const result = safeValidateBarcode(rawBarcode);
    if (!result.ok) {
      setValidationError(result.message);
      inputRef.current?.focus();
      return;
    }

    submittingRef.current = true;
    setValidationError(null);
    setIsNavigating(true);

    const targetPath = `/product/${encodeURIComponent(result.barcode.submitted)}`;
    startTransition(() => {
      router.push(targetPath);
    });
  }

  const describedBy = validationError ? `${helpId} ${errorId}` : helpId;

  return (
    <form
      onSubmit={handleSubmit}
      noValidate
      aria-busy={isBusy}
      className="space-y-4"
      aria-label="Product barcode lookup form"
    >
      <div className="space-y-2">
        <label
          htmlFor={inputId}
          className="block text-sm font-medium text-foreground"
        >
          Barcode number
        </label>

        <div className="flex flex-col gap-2.5 sm:flex-row">
          <div className="relative flex-1">
            <Search
              aria-hidden="true"
              className="pointer-events-none absolute top-1/2 left-3.5 size-4 -translate-y-1/2 text-muted-foreground"
            />
            <Input
              ref={inputRef}
              id={inputId}
              name="barcode"
              type="text"
              inputMode="numeric"
              autoComplete="off"
              autoCorrect="off"
              spellCheck={false}
              placeholder="Enter 8, 12, 13, or 14 digit barcode (e.g. 8901058003017)"
              value={rawBarcode}
              onChange={(event) => handleChange(event.target.value)}
              disabled={isBusy}
              aria-invalid={validationError !== null}
              aria-describedby={describedBy}
              className="pr-10 pl-10 font-mono tracking-wide tabular-nums"
            />
            {rawBarcode.length > 0 && !isBusy && (
              <button
                type="button"
                onClick={handleClear}
                aria-label="Clear barcode input"
                className="absolute top-1/2 right-2.5 inline-flex size-6 -translate-y-1/2 items-center justify-center rounded-md text-muted-foreground transition-colors hover:bg-muted hover:text-foreground focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring cursor-pointer"
              >
                <X className="size-3.5" aria-hidden="true" />
              </button>
            )}
          </div>

          <Button
            type="submit"
            disabled={isBusy}
            size="lg"
            className="h-11 w-full shrink-0 px-5 sm:w-auto"
          >
            {isBusy ? (
              <>
                <Loader2 className="size-4 animate-spin" aria-hidden="true" />
                <span>Looking up...</span>
              </>
            ) : (
              <>
                <span>Inspect product</span>
                <ArrowRight className="size-4" aria-hidden="true" />
              </>
            )}
          </Button>
        </div>

        <p id={helpId} className="text-xs text-muted-foreground leading-relaxed">
          Supports GS1 EAN-8, UPC-A, EAN-13, and GTIN-14 barcodes. Verified locally
          before querying the product cache and Open Food Facts v3.
        </p>

        {validationError !== null && (
          <div
            id={errorId}
            role="alert"
            aria-live="polite"
            className="flex items-start gap-2 rounded-xl border border-danger-border bg-danger-bg px-3.5 py-2.5 text-sm text-danger-fg"
          >
            <AlertCircle className="mt-0.5 size-4 shrink-0" aria-hidden="true" />
            <span>{validationError}</span>
          </div>
        )}
      </div>

      <div className="space-y-1.5 pt-1">
        <p className="text-xs font-medium text-muted-foreground">
          Try a sample product:
        </p>
        <div className="flex flex-wrap items-center gap-2">
          {SAMPLE_BARCODES.map((sample) => (
            <button
              key={sample.code}
              type="button"
              disabled={isBusy}
              onClick={() => handleSampleSelect(sample.code)}
              className="inline-flex items-center gap-2 rounded-full border border-border bg-surface-subtle px-3 py-1 text-xs transition-colors hover:border-primary/40 hover:bg-accent hover:text-accent-foreground focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring disabled:pointer-events-none disabled:opacity-50 cursor-pointer"
            >
              <span className="font-medium text-foreground">{sample.name}</span>
              <span className="font-mono text-[11px] text-muted-foreground tabular-nums">
                {sample.code}
              </span>
            </button>
          ))}
        </div>
      </div>
    </form>
  );
}
