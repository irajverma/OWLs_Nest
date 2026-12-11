import test from "node:test";
import assert from "node:assert/strict";

import {
  BarcodeValidationError,
  MAX_RAW_BARCODE_LENGTH,
  computeGs1CheckDigit,
  safeValidateBarcode,
  validateBarcode,
} from "../lib/barcode";

test("safeValidateBarcode accepts EAN-8, UPC-A, EAN-13, GTIN-14 and trims whitespace", () => {
  const cases = [
    { input: "96385074", submitted: "96385074", format: "EAN_8", gtin14: "00000096385074" },
    { input: "01234565", submitted: "01234565", format: "EAN_8", gtin14: "00000001234565" },
    { input: "012345678905", submitted: "012345678905", format: "UPC_A", gtin14: "00012345678905" },
    { input: "3017620422003", submitted: "3017620422003", format: "EAN_13", gtin14: "03017620422003" },
    { input: "10012345678902", submitted: "10012345678902", format: "GTIN_14", gtin14: "10012345678902" },
    { input: "  3017620422003\n", submitted: "3017620422003", format: "EAN_13", gtin14: "03017620422003" },
  ] as const;

  for (const tc of cases) {
    const res = safeValidateBarcode(tc.input);
    assert.equal(res.ok, true);
    if (res.ok) {
      assert.equal(res.barcode.rawInput, tc.input);
      assert.equal(res.barcode.submitted, tc.submitted);
      assert.equal(res.barcode.barcodeFormat, tc.format);
      assert.equal(res.barcode.gtin14, tc.gtin14);
    }
  }
});

test("safeValidateBarcode treats 8-digit codes strictly as EAN-8 without UPC-E expansion", () => {
  const res = validateBarcode("01234565");
  assert.equal(res.barcodeFormat, "EAN_8");
  assert.equal(res.submitted, "01234565");
  assert.equal(res.gtin14, "00000001234565");
});

test("safeValidateBarcode rejects invalid lengths, check digits, all-zero, non-ASCII, and >64 chars", () => {
  const badInputs = [
    "",
    "   ",
    "1234567", // 7 digits
    "123456789", // 9 digits
    "1234567890", // 10 digits
    "12345678901", // 11 digits
    "123456789012345", // 15 digits
    "3017 620422003", // embedded space
    "301762042200a", // alpha
    "+3017620422003", // sign
    "301762042200\u0663", // non-ASCII Unicode digit
    "96385075", // bad EAN-8 check digit
    "012345678906", // bad UPC-A check digit
    "3017620422004", // bad EAN-13 check digit
    "10012345678903", // bad GTIN-14 check digit
    "00000000", // all-zero EAN-8
    "000000000000", // all-zero UPC-A
    "0000000000000", // all-zero EAN-13
    "00000000000000", // all-zero GTIN-14
    " ".repeat(MAX_RAW_BARCODE_LENGTH + 1),
    `${" ".repeat(52)}3017620422003`, // whitespace-padded >64 raw length even though trimmed is 13
    `${"0".repeat(52)}3017620422003`, // >64 raw length digits
  ];

  for (const bad of badInputs) {
    const res = safeValidateBarcode(bad);
    assert.equal(res.ok, false, `Expected failure for ${JSON.stringify(bad)}`);
    if (!res.ok) {
      assert.equal(res.code, "INVALID_BARCODE");
      assert.ok(res.message.length > 0);
    }
  }

  assert.throws(() => validateBarcode("3017620422004"), BarcodeValidationError);
  assert.equal(safeValidateBarcode(12345678).ok, false);
});

test("computeGs1CheckDigit calculates expected Mod-10 check digits", () => {
  assert.equal(computeGs1CheckDigit("301762042200"), 3);
  assert.equal(computeGs1CheckDigit("01234567890"), 5);
  assert.equal(computeGs1CheckDigit("9638507"), 4);
});
