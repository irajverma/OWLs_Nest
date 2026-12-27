"use client";

import { useEffect, useId, useRef, useState, useTransition } from "react";
import { useRouter } from "next/navigation";
import { AlertCircle, ArrowRight, Loader2, Search } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { safeValidateBarcode } from "@/lib/barcode";

const SAMPLE_BARCODES: readonly { code: string; label: string }[] = [
  { code: "8901058003017", label: "EAN-13 (8901058003017)" },
  { code: "3017620422003", label: "EAN-13 (3017620422003)" },
  { code: "89080795", label: "EAN-8 (89080795)" },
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
              placeholder="e.g. 3017620422003"
              value={rawBarcode}
              onChange={(event) => handleChange(event.target.value)}
              disabled={isBusy}
              aria-invalid={validationError !== null}
              aria-describedby={describedBy}
              className="pl-10 font-mono tracking-wide"
            />
          </div>

          <Button
            type="submit"
            disabled={isBusy}
            size="lg"
            className="h-11 shrink-0 px-5 cursor-pointer"
          >
            {isBusy ? (
              <>
                <Loader2 className="size-4 animate-spin" aria-hidden="true" />
                <span>Looking up...</span>
              </>
            ) : (
              <>
                <span>Look up product</span>
                <ArrowRight className="size-4" aria-hidden="true" />
              </>
            )}
          </Button>
        </div>

        <p id={helpId} className="text-xs text-muted-foreground leading-relaxed">
          Enter an 8, 12, 13, or 14 digit GS1 barcode (EAN-8, UPC-A, EAN-13, or
          GTIN-14). Spaces around the number are trimmed automatically.
        </p>

        {validationError !== null && (
          <div
            id={errorId}
            role="alert"
            aria-live="polite"
            className="flex items-start gap-2 rounded-lg border border-destructive/30 bg-destructive/10 px-3 py-2.5 text-sm text-destructive"
          >
            <AlertCircle className="mt-0.5 size-4 shrink-0" aria-hidden="true" />
            <span>{validationError}</span>
          </div>
        )}
      </div>

      <div className="flex flex-wrap items-center gap-2 pt-1">
        <span className="text-xs text-muted-foreground">Try an example:</span>
        {SAMPLE_BARCODES.map((sample) => (
          <Button
            key={sample.code}
            type="button"
            variant="outline"
            size="xs"
            disabled={isBusy}
            onClick={() => handleSampleSelect(sample.code)}
            className="font-mono cursor-pointer"
          >
            {sample.label}
          </Button>
        ))}
      </div>
    </form>
  );
}
