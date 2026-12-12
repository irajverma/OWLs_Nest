import test from "node:test";
import assert from "node:assert/strict";
import { BarcodeFormat, BrowserMultiFormatReader } from "@zxing/browser";

import {
  ALLOWED_NATIVE_BARCODE_FORMATS,
  checkCameraEnvironment,
  classifyCameraError,
  configureZxingReader,
  normalizeScannedBarcode,
  probeNativeDecoderCapability,
  selectAllowedNativeFormats,
  shouldThrottleScanHint,
  type BarcodeDetectorConstructorLike,
} from "../lib/scanner";

test("checkCameraEnvironment distinguishes insecure context, missing camera API, and ready", () => {
  assert.equal(
    checkCameraEnvironment({ isSecureContext: false, hasGetUserMedia: true }),
    "insecure_context"
  );
  assert.equal(
    checkCameraEnvironment({ isSecureContext: true, hasGetUserMedia: false }),
    "camera_api_unavailable"
  );
  assert.equal(
    checkCameraEnvironment({ isSecureContext: true, hasGetUserMedia: true }),
    "ready"
  );
});

test("selectAllowedNativeFormats keeps only ean_8, upc_a, and ean_13 and excludes upc_e", () => {
  assert.deepEqual(ALLOWED_NATIVE_BARCODE_FORMATS, ["ean_8", "upc_a", "ean_13"]);
  assert.deepEqual(
    selectAllowedNativeFormats(["qr_code", "upc_e", "EAN_13", "upc_a", "ean_8", "ean_13"]),
    ["ean_13", "upc_a", "ean_8"]
  );
  assert.deepEqual(selectAllowedNativeFormats(["upc_e", "qr_code"]), []);
});

test("probeNativeDecoderCapability handles unavailable, unsupported formats, init failure, and ready", async () => {
  assert.deepEqual(await probeNativeDecoderCapability(null), {
    status: "native_detector_unavailable",
  });

  const unsupportedCtor: BarcodeDetectorConstructorLike = class {
    static async getSupportedFormats() {
      return ["qr_code", "upc_e"];
    }
    async detect() {
      return [];
    }
  };
  assert.deepEqual(await probeNativeDecoderCapability(unsupportedCtor), {
    status: "native_formats_unsupported",
    reportedFormats: ["qr_code", "upc_e"],
  });

  const throwingFormatsCtor: BarcodeDetectorConstructorLike = class {
    static async getSupportedFormats(): Promise<string[]> {
      throw new Error("Hardware backend unavailable");
    }
    async detect() {
      return [];
    }
  };
  const failedFormats = await probeNativeDecoderCapability(throwingFormatsCtor);
  assert.equal(failedFormats.status, "native_init_failed");

  const throwingConstructCtor: BarcodeDetectorConstructorLike = class {
    constructor() {
      throw new Error("Unsupported options");
    }
    async detect() {
      return [];
    }
  };
  const failedConstruct = await probeNativeDecoderCapability(throwingConstructCtor);
  assert.equal(failedConstruct.status, "native_init_failed");

  const readyCtor: BarcodeDetectorConstructorLike = class {
    static async getSupportedFormats() {
      return ["upc_e", "ean_13", "upc_a", "ean_8", "code_128"];
    }
    async detect() {
      return [];
    }
  };
  assert.deepEqual(await probeNativeDecoderCapability(readyCtor), {
    status: "native_ready",
    supportedFormats: ["ean_13", "upc_a", "ean_8"],
  });
});

test("configureZxingReader configures BrowserMultiFormatReader strictly with EAN-8, UPC-A, and EAN-13 only", () => {
  const realReader = new BrowserMultiFormatReader();
  const configured = configureZxingReader(realReader, BarcodeFormat);

  assert.deepEqual(configured, [
    BarcodeFormat.EAN_8,
    BarcodeFormat.UPC_A,
    BarcodeFormat.EAN_13,
  ]);
  assert.equal(configured.includes(BarcodeFormat.UPC_E), false);
  assert.deepEqual(Array.from(realReader.hints.values()).flat(), [
    BarcodeFormat.EAN_8,
    BarcodeFormat.UPC_A,
    BarcodeFormat.EAN_13,
  ]);
});

test("classifyCameraError maps DOMException names accurately", () => {
  const makeErr = (name: string) => Object.assign(new Error("msg"), { name });

  assert.equal(classifyCameraError(makeErr("NotAllowedError")), "permission_denied");
  assert.equal(classifyCameraError(makeErr("PermissionDeniedError")), "permission_denied");
  assert.equal(classifyCameraError(makeErr("NotFoundError")), "no_camera");
  assert.equal(classifyCameraError(makeErr("DevicesNotFoundError")), "no_camera");
  assert.equal(classifyCameraError(makeErr("NotReadableError")), "camera_in_use");
  assert.equal(classifyCameraError(makeErr("AbortError")), "camera_in_use");
  assert.equal(classifyCameraError(makeErr("OverconstrainedError")), "stream_error");
  assert.equal(classifyCameraError(new Error("generic")), "stream_error");
});

test("normalizeScannedBarcode requires valid format metadata and blocks UPC-E, missing, unknown, and unsupported formats", () => {
  // Missing / empty format metadata must fail even for a valid 8-digit EAN-8 string
  for (const missingFormat of [null, undefined, "", "   "]) {
    const res = normalizeScannedBarcode("96385074", missingFormat);
    assert.equal(res.ok, false);
    if (!res.ok) {
      assert.equal(res.reason, "unsupported_format");
    }
  }

  // Unknown or unsupported format metadata rejected before safeValidateBarcode
  for (const badFormat of ["unknown", "qr_code", "code_128", BarcodeFormat.QR_CODE]) {
    const res = normalizeScannedBarcode("3017620422003", badFormat);
    assert.equal(res.ok, false);
    if (!res.ok) {
      assert.equal(res.reason, "unsupported_format");
    }
  }

  // 8-digit UPC-E result MUST NOT slip into EAN-8 lookup
  for (const upceFormat of ["upc_e", "UPC_E", BarcodeFormat.UPC_E]) {
    const res = normalizeScannedBarcode("01234565", upceFormat);
    assert.equal(res.ok, false);
    if (!res.ok) {
      assert.equal(res.reason, "unsupported_format");
    }
  }

  // Format vs length mismatch rejected
  const mismatch = normalizeScannedBarcode("96385074", "upc_a");
  assert.equal(mismatch.ok, false);
  if (!mismatch.ok) {
    assert.equal(mismatch.reason, "unsupported_format");
  }

  // Valid EAN-8, UPC-A, and EAN-13 with explicit format metadata succeed
  const ean8 = normalizeScannedBarcode("96385074", "ean_8");
  assert.equal(ean8.ok, true);
  if (ean8.ok) {
    assert.equal(ean8.barcode.barcodeFormat, "EAN_8");
    assert.equal(ean8.barcode.submitted, "96385074");
    assert.equal(ean8.barcode.gtin14, "00000096385074");
  }

  const upca = normalizeScannedBarcode("012345678905", BarcodeFormat.UPC_A);
  assert.equal(upca.ok, true);
  if (upca.ok) {
    assert.equal(upca.barcode.barcodeFormat, "UPC_A");
    assert.equal(upca.barcode.gtin14, "00012345678905");
  }

  const ean13 = normalizeScannedBarcode("3017620422003", BarcodeFormat.EAN_13);
  assert.equal(ean13.ok, true);
  if (ean13.ok) {
    assert.equal(ean13.barcode.barcodeFormat, "EAN_13");
    assert.equal(ean13.barcode.gtin14, "03017620422003");
  }

  // Invalid check digit or non-digit / non-ASCII values with valid format rejected by safeValidateBarcode
  const badCheck = normalizeScannedBarcode("3017620422000", "ean_13");
  assert.equal(badCheck.ok, false);
  if (!badCheck.ok) {
    assert.equal(badCheck.reason, "invalid_barcode");
  }

  for (const badValue of ["301762042200A", "3017-620422003", "٣٠١٧٦٢٠٤٢٢٠٠٣"]) {
    const res = normalizeScannedBarcode(badValue, "ean_13");
    assert.equal(res.ok, false);
    if (!res.ok) {
      assert.equal(res.reason, "invalid_barcode");
    }
  }
});

test("shouldThrottleScanHint throttles repeated hints within cooldown window", () => {
  assert.equal(shouldThrottleScanHint(null, 1000), false);
  assert.equal(shouldThrottleScanHint(1000, 2000, 1500), true);
  assert.equal(shouldThrottleScanHint(1000, 2500, 1500), false);
});
