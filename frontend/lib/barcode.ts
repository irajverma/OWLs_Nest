/**
 * Client-side strict GS1 barcode validator matching backend D-M1-03 rules.
 * Supports EAN-8, UPC-A, EAN-13, and GTIN-14 only. Does NOT expand UPC-E.
 */

import type { BarcodeFormat } from "./types";

export const MAX_RAW_BARCODE_LENGTH = 64;

const LENGTH_TO_FORMAT: Readonly<Record<number, BarcodeFormat>> = {
  8: "EAN_8",
  12: "UPC_A",
  13: "EAN_13",
  14: "GTIN_14",
};

export interface ValidatedBarcode {
  rawInput: string;
  submitted: string;
  barcodeFormat: BarcodeFormat;
  gtin14: string;
}

export type BarcodeValidationResult =
  | {
      ok: true;
      barcode: ValidatedBarcode;
    }
  | {
      ok: false;
      code: "INVALID_BARCODE";
      message: string;
    };

export class BarcodeValidationError extends Error {
  readonly code = "INVALID_BARCODE" as const;

  constructor(message: string) {
    super(message);
    this.name = "BarcodeValidationError";
  }
}

export function computeGs1CheckDigit(bodyDigits: string): number {
  let total = 0;
  for (let offset = 0; offset < bodyDigits.length; offset += 1) {
    const ch = bodyDigits.charAt(bodyDigits.length - 1 - offset);
    const weight = offset % 2 === 0 ? 3 : 1;
    total += Number(ch) * weight;
  }
  return (10 - (total % 10)) % 10;
}

export function safeValidateBarcode(rawBarcode: unknown): BarcodeValidationResult {
  if (typeof rawBarcode !== "string") {
    return {
      ok: false,
      code: "INVALID_BARCODE",
      message: "Barcode must be a string.",
    };
  }

  const cleaned = rawBarcode.trim();
  if (cleaned.length === 0) {
    return {
      ok: false,
      code: "INVALID_BARCODE",
      message: "Barcode must not be empty.",
    };
  }

  if (rawBarcode.length > MAX_RAW_BARCODE_LENGTH) {
    return {
      ok: false,
      code: "INVALID_BARCODE",
      message: `Barcode input exceeds maximum supported length of ${MAX_RAW_BARCODE_LENGTH}.`,
    };
  }

  if (!/^[0-9]+$/.test(cleaned)) {
    return {
      ok: false,
      code: "INVALID_BARCODE",
      message:
        "Barcode must contain ASCII digits only (surrounding whitespace allowed).",
    };
  }

  const barcodeFormat = LENGTH_TO_FORMAT[cleaned.length];
  if (!barcodeFormat) {
    return {
      ok: false,
      code: "INVALID_BARCODE",
      message: `Unsupported barcode length ${cleaned.length}; allowed lengths are 8, 12, 13, or 14.`,
    };
  }

  if (/^0+$/.test(cleaned)) {
    return {
      ok: false,
      code: "INVALID_BARCODE",
      message: "All-zero barcodes are not valid GS1 identifiers.",
    };
  }

  const expectedCheck = computeGs1CheckDigit(cleaned.slice(0, -1));
  const actualCheck = Number(cleaned.charAt(cleaned.length - 1));
  if (actualCheck !== expectedCheck) {
    return {
      ok: false,
      code: "INVALID_BARCODE",
      message: "Invalid GS1 check digit.",
    };
  }

  return {
    ok: true,
    barcode: {
      rawInput: rawBarcode,
      submitted: cleaned,
      barcodeFormat,
      gtin14: cleaned.padStart(14, "0"),
    },
  };
}

export function validateBarcode(rawBarcode: string): ValidatedBarcode {
  const result = safeValidateBarcode(rawBarcode);
  if (!result.ok) {
    throw new BarcodeValidationError(result.message);
  }
  return result.barcode;
}
