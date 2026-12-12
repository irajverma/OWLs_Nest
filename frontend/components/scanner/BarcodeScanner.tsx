"use client";

import {
  AlertCircle,
  Camera,
  CameraOff,
  CheckCircle2,
  Loader2,
  RefreshCw,
  ShieldCheck,
  VideoOff,
} from "lucide-react";
import { BarcodeEntryForm } from "@/components/lookup/BarcodeEntryForm";
import {
  type ScannerStatus,
  useBarcodeDetector,
} from "@/components/scanner/useBarcodeDetector";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";

interface StatusMessageCopy {
  title: string;
  description: string;
  canRetry: boolean;
  tone: "warning" | "destructive" | "secondary";
}

const ERROR_COPY: Readonly<
  Partial<Record<ScannerStatus, StatusMessageCopy>>
> = {
  insecure_context: {
    title: "HTTPS connection required for camera access",
    description:
      "Browsers block camera access on insecure HTTP origins (except localhost). Open OWL's Nest over HTTPS, or enter the barcode manually below.",
    canRetry: false,
    tone: "warning",
  },
  camera_api_unavailable: {
    title: "Camera scanning is not supported in this browser",
    description:
      "This browser or environment does not expose the media-capture API needed for live camera scanning. Enter the barcode manually below instead.",
    canRetry: false,
    tone: "secondary",
  },
  permission_denied: {
    title: "Camera permission was denied",
    description:
      "Allow camera access in your browser site settings and click Try camera again, or enter the barcode manually below.",
    canRetry: true,
    tone: "warning",
  },
  no_camera: {
    title: "No camera device found",
    description:
      "No active camera was detected on this device. Connect a camera or enter the barcode manually below.",
    canRetry: true,
    tone: "secondary",
  },
  camera_in_use: {
    title: "Camera is currently unavailable",
    description:
      "Another application or browser tab may be using the camera. Close it and click Try camera again, or use manual entry below.",
    canRetry: true,
    tone: "warning",
  },
  stream_error: {
    title: "Unable to start camera stream",
    description:
      "The camera stream could not be initialized cleanly. Try again, or enter the barcode manually below.",
    canRetry: true,
    tone: "destructive",
  },
  decoder_unavailable: {
    title: "Barcode decoder could not be initialized",
    description:
      "Neither native barcode detection nor the fallback decoder could run in this browser session. Enter the barcode manually below.",
    canRetry: true,
    tone: "destructive",
  },
};

export function BarcodeScanner() {
  const {
    videoRef,
    status,
    engine,
    hintMessage,
    detectedBarcode,
    videoDevices,
    isBusy,
    startCamera,
    stopCamera,
    switchCamera,
  } = useBarcodeDetector();

  const isScanning = status === "scanning";
  const isRequesting = status === "requesting_permission";
  const isDetected = status === "detected";
  const errorInfo = ERROR_COPY[status] ?? null;

  return (
    <div className="flex flex-col gap-6">
      <Card>
        <CardHeader>
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div className="flex items-center gap-2">
              <Camera className="size-4 text-muted-foreground" aria-hidden="true" />
              <CardTitle>Camera barcode scanner</CardTitle>
            </div>

            <div className="flex flex-wrap items-center gap-2">
              {isScanning && engine === "native" && (
                <Badge variant="success">Native BarcodeDetector</Badge>
              )}
              {isScanning && engine === "zxing" && (
                <Badge variant="secondary">ZXing Fallback</Badge>
              )}
              <Badge variant="outline">EAN-8 · UPC-A · EAN-13</Badge>
            </div>
          </div>

          <CardDescription>
            Point your device camera at a packaged food barcode. Frames are
            decoded strictly on-device and are never uploaded.
          </CardDescription>
        </CardHeader>

        <CardContent className="space-y-4">
          <div className="relative flex aspect-video w-full items-center justify-center overflow-hidden rounded-xl border border-border bg-muted/40">
            <video
              ref={videoRef}
              playsInline
              muted
              autoPlay
              aria-label="Live camera barcode viewfinder"
              className={
                isScanning
                  ? "h-full w-full object-cover"
                  : "pointer-events-none h-full w-full object-cover opacity-0"
              }
            />

            {isScanning && (
              <div
                aria-hidden="true"
                className="pointer-events-none absolute inset-0 flex items-center justify-center p-6"
              >
                <div className="h-28 w-full max-w-sm rounded-xl border-2 border-primary/80 bg-background/5 shadow-sm" />
              </div>
            )}

            {status === "idle" && (
              <div className="absolute inset-0 flex flex-col items-center justify-center gap-3 p-6 text-center">
                <div className="inline-flex size-12 items-center justify-center rounded-full border border-border bg-background text-foreground shadow-xs">
                  <Camera className="size-5" aria-hidden="true" />
                </div>
                <div className="space-y-1">
                  <p className="text-sm font-medium text-foreground">
                    Camera is off
                  </p>
                  <p className="max-w-sm text-xs text-muted-foreground">
                    Click Start camera to grant permission and scan EAN-8,
                    UPC-A, or EAN-13 food barcodes.
                  </p>
                </div>
              </div>
            )}

            {isRequesting && (
              <div className="absolute inset-0 flex flex-col items-center justify-center gap-2 bg-background/80 p-6 text-center">
                <Loader2
                  className="size-6 animate-spin text-foreground"
                  aria-hidden="true"
                />
                <p className="text-sm font-medium text-foreground">
                  Requesting camera access...
                </p>
              </div>
            )}

            {isDetected && detectedBarcode && (
              <div className="absolute inset-0 flex flex-col items-center justify-center gap-2 bg-background/90 p-6 text-center">
                <CheckCircle2
                  className="size-8 text-emerald-700"
                  aria-hidden="true"
                />
                <p className="text-sm font-semibold text-foreground">
                  Barcode detected
                </p>
                <p className="font-mono text-sm text-muted-foreground">
                  {detectedBarcode.submitted} ({detectedBarcode.barcodeFormat})
                </p>
              </div>
            )}

            {errorInfo !== null && (
              <div className="absolute inset-0 flex flex-col items-center justify-center gap-2 p-6 text-center">
                <div className="inline-flex size-11 items-center justify-center rounded-full border border-border bg-background text-muted-foreground">
                  {status === "camera_api_unavailable" || status === "no_camera" ? (
                    <VideoOff className="size-5" aria-hidden="true" />
                  ) : (
                    <CameraOff className="size-5" aria-hidden="true" />
                  )}
                </div>
                <p className="text-sm font-medium text-foreground">
                  {errorInfo.title}
                </p>
              </div>
            )}
          </div>

          <div aria-live="polite" className="space-y-3">
            {errorInfo !== null && (
              <div
                role="alert"
                className="flex items-start gap-2.5 rounded-xl border border-border bg-muted/35 px-4 py-3 text-sm"
              >
                <AlertCircle
                  className="mt-0.5 size-4 shrink-0 text-amber-700"
                  aria-hidden="true"
                />
                <div className="space-y-1">
                  <p className="font-medium text-foreground">{errorInfo.title}</p>
                  <p className="text-xs leading-relaxed text-muted-foreground">
                    {errorInfo.description}
                  </p>
                </div>
              </div>
            )}

            {isScanning && hintMessage !== null && (
              <p className="rounded-lg border border-border bg-muted/30 px-3 py-2 text-xs text-muted-foreground">
                {hintMessage}
              </p>
            )}
          </div>

          <div className="flex flex-wrap items-center gap-3">
            {!isScanning && !isRequesting && !isDetected && (
              <Button
                type="button"
                size="lg"
                disabled={
                  isBusy ||
                  status === "insecure_context" ||
                  status === "camera_api_unavailable"
                }
                onClick={() => void startCamera()}
                className="h-10 gap-2 px-4 cursor-pointer"
              >
                <Camera className="size-4" aria-hidden="true" />
                {errorInfo?.canRetry ? "Try camera again" : "Start camera"}
              </Button>
            )}

            {(isScanning || isRequesting) && (
              <Button
                type="button"
                variant="outline"
                size="lg"
                onClick={stopCamera}
                className="h-10 gap-2 px-4 cursor-pointer"
              >
                <CameraOff className="size-4" aria-hidden="true" />
                Stop camera
              </Button>
            )}

            {isScanning && videoDevices.length > 1 && (
              <Button
                type="button"
                variant="outline"
                size="lg"
                onClick={() => void switchCamera()}
                className="h-10 gap-2 px-4 cursor-pointer"
              >
                <RefreshCw className="size-4" aria-hidden="true" />
                Switch camera ({videoDevices.length})
              </Button>
            )}
          </div>

          <p className="flex items-center gap-1.5 text-xs text-muted-foreground">
            <ShieldCheck className="size-3.5 shrink-0" aria-hidden="true" />
            On-device processing only — video frames never leave your browser.
          </p>
        </CardContent>
      </Card>

      <Card>
        <CardHeader>
          <CardTitle className="text-base">
            {errorInfo !== null
              ? "Manual barcode lookup (fallback)"
              : "Or enter barcode manually"}
          </CardTitle>
          <CardDescription>
            Prefer typing or pasting the number? Enter an EAN-8, UPC-A, EAN-13,
            or GTIN-14 barcode below.
          </CardDescription>
        </CardHeader>
        <CardContent>
          <BarcodeEntryForm />
        </CardContent>
      </Card>
    </div>
  );
}
