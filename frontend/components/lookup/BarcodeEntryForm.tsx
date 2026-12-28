"use client";

import { useEffect, useId, useRef, useState, useTransition } from "react";
import { useRouter } from "next/navigation";
import { AlertCircle, ArrowRight, Loader2, Search, X } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { safeValidateBarcode } from "@/lib/barcode";

const SAMPLE_BARCODES: readonly { code: string; name: string }[] = [
  { code: "8901058003017", name: "Maggi Pazzta Masala Penne" },
  { code: "89080795", name: "Maggi masala magic" },
  { code: "8901414000056", name: "Aloo bhujia" },
];

interface BarcodeEntryFormProps {
  compactHero?: boolean;
}

export function BarcodeEntryForm({ compactHero = false }: BarcodeEntryFormProps) {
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
      className={compactHero ? "space-y-2.5" : "space-y-4"}
      aria-label="Product barcode lookup form"
    >
      <div className="space-y-2">
        <label
          htmlFor={inputId}
          className={
            compactHero
              ? "sr-only"
              : "block text-sm font-medium text-foreground"
          }
        >
          Barcode number
        </label>

        <div
          className={`flex flex-col gap-2 rounded-2xl border p-1.5 shadow-xs focus-within:ring-3 sm:flex-row sm:items-center sm:rounded-full ${
            compactHero
              ? "border-[#8FB7A1] bg-[#FFFFFF] focus-within:border-[#348474] focus-within:ring-[#348474]/20 dark:border-[#385247] dark:bg-[#20312A] dark:focus-within:border-[#9AC5AD] dark:focus-within:ring-[#9AC5AD]/25"
              : "border-input bg-card focus-within:border-ring focus-within:ring-ring/25"
          }`}
        >
          <div className="relative min-w-0 flex-1">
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
              placeholder="Enter barcode number"
              value={rawBarcode}
              onChange={(event) => handleChange(event.target.value)}
              disabled={isBusy}
              aria-invalid={validationError !== null}
              aria-describedby={describedBy}
              className={`h-10 border-0 bg-transparent pl-10 font-mono text-sm tracking-wide tabular-nums shadow-none placeholder:font-sans placeholder:tracking-normal focus-visible:ring-0 sm:h-9 ${
                rawBarcode.length > 0 && !isBusy ? "pr-9" : "pr-3"
              }`}
            />
            {rawBarcode.length > 0 && !isBusy && (
              <button
                type="button"
                onClick={handleClear}
                aria-label="Clear barcode input"
                className="absolute top-1/2 right-2 inline-flex size-6 -translate-y-1/2 items-center justify-center rounded-full text-muted-foreground transition-colors hover:bg-muted hover:text-foreground focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring cursor-pointer"
              >
                <X className="size-3.5" aria-hidden="true" />
              </button>
            )}
          </div>

          <Button
            type="submit"
            disabled={isBusy}
            size="lg"
            aria-label={isBusy ? "Looking up product" : "Look up barcode"}
            className={`h-10 w-full shrink-0 rounded-xl px-4 font-semibold sm:h-9 sm:w-auto sm:rounded-full ${
              compactHero
                ? "bg-[#D98260] text-[#26342D] hover:bg-[#CF7552] dark:bg-[#D98260] dark:text-[#101A16] dark:hover:bg-[#E49373]"
                : ""
            }`}
          >
            {isBusy ? (
              <>
                <Loader2 className="size-4 animate-spin" aria-hidden="true" />
                <span className="hidden sm:inline">Looking up...</span>
              </>
            ) : (
              <>
                <span>Inspect</span>
                <ArrowRight className="size-4" aria-hidden="true" />
              </>
            )}
          </Button>
        </div>

        <p id={helpId} className="px-2 text-xs text-muted-foreground leading-relaxed">
          Validates EAN-8, UPC-A, EAN-13, and GTIN-14 barcodes locally before
          querying the backend cache and Open Food Facts.
        </p>

        {validationError !== null && (
          <div
            id={errorId}
            role="alert"
            aria-live="polite"
            className="flex items-start gap-2 rounded-2xl border border-danger-border bg-danger-bg px-3.5 py-2.5 text-sm text-danger-fg"
          >
            <AlertCircle className="mt-0.5 size-4 shrink-0" aria-hidden="true" />
            <span>{validationError}</span>
          </div>
        )}
      </div>

      {!compactHero && (
        <div className="space-y-1.5 pt-1">
          <p className="text-xs font-medium text-muted-foreground">
            Quick-fill example barcodes:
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
      )}
    </form>
  );
}
