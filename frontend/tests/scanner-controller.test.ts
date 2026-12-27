import test from "node:test";
import assert from "node:assert/strict";
import { BarcodeFormat } from "@zxing/browser";

import {
  createScannerSessionController,
  type MediaStreamLike,
  type ScannerControllerDeps,
  type ScannerEngine,
  type ScannerStatus,
  type VideoElementLike,
  type ZxingControlsLike,
  type ZxingModuleLike,
} from "../lib/scanner-controller";
import type { BarcodeDetectorConstructorLike } from "../lib/scanner";

function createDeferred<T>() {
  let resolve!: (value: T) => void;
  let reject!: (reason?: unknown) => void;
  const promise = new Promise<T>((res, rej) => {
    resolve = res;
    reject = rej;
  });
  return { promise, resolve, reject };
}

function makeFakeStream(
  deviceId = "cam-1",
  extras: { facingMode?: string; label?: string } = {}
): MediaStreamLike & {
  stopCalls: () => number;
} {
  let stopped = 0;
  const track = {
    label: extras.label,
    stop() {
      stopped += 1;
    },
    getSettings() {
      return {
        deviceId,
        ...(extras.facingMode !== undefined
          ? { facingMode: extras.facingMode }
          : {}),
      };
    },
  };
  return {
    getTracks: () => [track],
    getVideoTracks: () => [track],
    stopCalls: () => stopped,
  };
}

function makeFakeVideo(playImpl?: () => Promise<void>): VideoElementLike {
  return {
    srcObject: null,
    readyState: 4,
    play: playImpl ?? (async () => {}),
  };
}

function makeHarness(overrides: Partial<ScannerControllerDeps> = {}) {
  const statuses: ScannerStatus[] = [];
  const engines: Array<ScannerEngine | null> = [];
  const hints: Array<string | null> = [];
  const navigations: string[] = [];
  const frames = new Map<number, (now: number) => void>();
  let nextHandle = 1;
  let cancelledCount = 0;
  const video = makeFakeVideo();

  const deps: ScannerControllerDeps = {
    getVideoElement: () => video,
    checkEnvironment: () => "ready",
    getUserMedia: async () => makeFakeStream(),
    getBarcodeDetectorCtor: () => null,
    loadZxing: async () => {
      throw new Error("ZXing should not be loaded in this test");
    },
    requestFrame: (cb) => {
      const id = nextHandle++;
      frames.set(id, cb);
      return id;
    },
    cancelFrame: (id) => {
      if (frames.delete(id)) {
        cancelledCount += 1;
      }
    },
    onStatusChange: (s) => statuses.push(s),
    onEngineChange: (e) => engines.push(e),
    onHintChange: (h) => hints.push(h),
    onDetected: () => {},
    onDevicesChange: () => {},
    onNavigate: (url) => navigations.push(url),
    ...overrides,
  };

  const controller = createScannerSessionController(deps);

  return {
    controller,
    video,
    statuses,
    engines,
    hints,
    navigations,
    activeFrames: () => frames.size,
    cancelledFrames: () => cancelledCount,
    runNextFrame: async (nowMs: number) => {
      const first = frames.entries().next();
      if (first.done) {
        return false;
      }
      const [id, cb] = first.value;
      frames.delete(id);
      cb(nowMs);
      await new Promise((r) => setTimeout(r, 0));
      return true;
    },
  };
}

test("native video.play() rejection stops stream, clears srcObject, and reports stream_error without scanning", async () => {
  const fakeStream = makeFakeStream();
  let detectCalled = false;

  const detectorCtor: BarcodeDetectorConstructorLike = class {
    static async getSupportedFormats() {
      return ["ean_13"];
    }
    async detect() {
      detectCalled = true;
      return [];
    }
  };

  const unplayableVideo = makeFakeVideo(async () => {
    throw new Error("NotAllowedToPlay");
  });

  const h = makeHarness({
    getVideoElement: () => unplayableVideo,
    getUserMedia: async () => fakeStream,
    getBarcodeDetectorCtor: () => detectorCtor,
  });

  await h.controller.startCamera();

  assert.equal(h.statuses.includes("scanning"), false);
  assert.equal(h.statuses[h.statuses.length - 1], "stream_error");
  assert.equal(fakeStream.stopCalls(), 1);
  assert.equal(unplayableVideo.srcObject, null);
  assert.equal(detectCalled, false);
  assert.equal(h.activeFrames(), 0);
});

test("cancelling while getUserMedia is pending stops late-resolved MediaStream immediately", async () => {
  const deferredStream = createDeferred<ReturnType<typeof makeFakeStream>>();
  let zxingLoaded = false;

  const h = makeHarness({
    getUserMedia: () => deferredStream.promise,
    loadZxing: async () => {
      zxingLoaded = true;
      throw new Error("unreachable");
    },
  });

  const pendingStart = h.controller.startCamera();
  assert.equal(h.statuses[h.statuses.length - 1], "requesting_permission");

  h.controller.stopCamera();
  assert.equal(h.statuses[h.statuses.length - 1], "idle");

  const lateStream = makeFakeStream();
  deferredStream.resolve(lateStream);
  await pendingStart;

  assert.equal(lateStream.stopCalls(), 1);
  assert.equal(zxingLoaded, false);
  assert.equal(h.video.srcObject, null);
});

test("cancelling while ZXing dynamic import is pending aborts fallback and stops stream", async () => {
  const stream = makeFakeStream();
  const deferredZxing = createDeferred<ZxingModuleLike>();
  let decodeFromStreamCalled = false;

  const h = makeHarness({
    getUserMedia: async () => stream,
    getBarcodeDetectorCtor: () => null,
    loadZxing: () => deferredZxing.promise,
  });

  const pendingStart = h.controller.startCamera();
  // Yield microtask so getUserMedia + probeNativeDecoderCapability reach loadZxing()
  await new Promise((r) => setTimeout(r, 0));

  h.controller.stopCamera();
  assert.equal(stream.stopCalls(), 1);

  deferredZxing.resolve({
    BarcodeFormat,
    BrowserMultiFormatReader: class {
      possibleFormats: number[] = [];
      async decodeFromStream() {
        decodeFromStreamCalled = true;
        return { stop() {} };
      }
    },
  });
  await pendingStart;

  assert.equal(decodeFromStreamCalled, false);
  assert.equal(h.statuses.includes("scanning"), false);
});

test("cancelling while ZXing decodeFromStream is pending stops late controls and MediaStream", async () => {
  const stream = makeFakeStream();
  const deferredControls = createDeferred<ZxingControlsLike>();
  let controlsStopped = 0;

  const h = makeHarness({
    getUserMedia: async () => stream,
    getBarcodeDetectorCtor: () => null,
    loadZxing: async () => ({
      BarcodeFormat,
      BrowserMultiFormatReader: class {
        possibleFormats: number[] = [];
        async decodeFromStream() {
          return deferredControls.promise;
        }
      },
    }),
  });

  const pendingStart = h.controller.startCamera();
  await new Promise((r) => setTimeout(r, 0));

  h.controller.stopCamera();
  assert.equal(stream.stopCalls(), 1);

  deferredControls.resolve({
    stop() {
      controlsStopped += 1;
    },
  });
  await pendingStart;

  assert.equal(controlsStopped, 1);
  assert.equal(h.video.srcObject, null);
});

test("camera switching stops previous stream and handles mid-switch cancellation cleanly", async () => {
  const stream1 = makeFakeStream("cam-back");
  const deferredStream2 = createDeferred<ReturnType<typeof makeFakeStream>>();
  let callCount = 0;

  const detectorCtor: BarcodeDetectorConstructorLike = class {
    static async getSupportedFormats() {
      return ["ean_13"];
    }
    async detect() {
      return [];
    }
  };

  const h = makeHarness({
    getPreferredFacingMode: () => "environment",
    getUserMedia: async () => {
      callCount += 1;
      if (callCount === 1) {
        return stream1;
      }
      return deferredStream2.promise;
    },
    enumerateDevices: async () =>
      [
        { kind: "videoinput", deviceId: "cam-back", label: "Back" },
        { kind: "videoinput", deviceId: "cam-front", label: "Front" },
      ] as MediaDeviceInfo[],
    getBarcodeDetectorCtor: () => detectorCtor,
  });

  await h.controller.startCamera();
  assert.equal(h.statuses[h.statuses.length - 1], "scanning");

  const pendingSwitch = h.controller.switchCamera();
  assert.equal(stream1.stopCalls(), 1);

  // Cancel while second camera's getUserMedia is still pending
  h.controller.stopCamera();
  const stream2 = makeFakeStream("cam-front");
  deferredStream2.resolve(stream2);
  await pendingSwitch;

  assert.equal(stream2.stopCalls(), 1);
  assert.equal(h.activeFrames(), 0);
});

test("repeated native detection errors fall back to ZXing on the SAME MediaStream", async () => {
  const stream = makeFakeStream("cam-single");
  let getUserMediaCalls = 0;
  let zxingStreamArg: MediaStreamLike | null = null;
  let zxingConfiguredFormats: number[] = [];
  let zxingControlsStopped = 0;

  const failingDetectorCtor: BarcodeDetectorConstructorLike = class {
    static async getSupportedFormats() {
      return ["ean_13"];
    }
    async detect(): Promise<Array<{ rawValue?: string; format?: string }>> {
      throw new Error("Transient native detector failure");
    }
  };

  const h = makeHarness({
    getUserMedia: async () => {
      getUserMediaCalls += 1;
      return stream;
    },
    getBarcodeDetectorCtor: () => failingDetectorCtor,
    loadZxing: async () => ({
      BarcodeFormat,
      BrowserMultiFormatReader: class {
        possibleFormats: number[] = [];
        async decodeFromStream(s: MediaStreamLike) {
          zxingStreamArg = s;
          zxingConfiguredFormats = [...this.possibleFormats];
          return {
            stop() {
              zxingControlsStopped += 1;
            },
          };
        }
      },
    }),
  });

  await h.controller.startCamera();
  assert.equal(h.engines[h.engines.length - 1], "native");

  // 3 consecutive frame errors trigger fallback to ZXing on the same stream
  await h.runNextFrame(200);
  await h.runNextFrame(400);
  await h.runNextFrame(600);
  await new Promise((r) => setTimeout(r, 0));

  assert.equal(getUserMediaCalls, 1);
  assert.equal(zxingStreamArg, stream);
  assert.deepEqual(zxingConfiguredFormats, [
    BarcodeFormat.EAN_8,
    BarcodeFormat.UPC_A,
    BarcodeFormat.EAN_13,
  ]);
  assert.equal(h.engines[h.engines.length - 1], "zxing");
  assert.equal(h.activeFrames(), 0);

  // Destroy (simulating unmount/visibility cleanup) stops ZXing controls + stream
  h.controller.destroy();
  assert.equal(zxingControlsStopped, 1);
  assert.equal(stream.stopCalls(), 1);
});

test("decoder initialization failure stops stream and sets decoder_unavailable", async () => {
  const stream = makeFakeStream();

  const h = makeHarness({
    getUserMedia: async () => stream,
    getBarcodeDetectorCtor: () => null,
    loadZxing: async () => {
      throw new Error("Chunk load failed");
    },
  });

  await h.controller.startCamera();

  assert.equal(h.statuses[h.statuses.length - 1], "decoder_unavailable");
  assert.equal(stream.stopCalls(), 1);
  assert.equal(h.video.srcObject, null);
});

test("repeated valid detections navigate exactly once and stop camera and RAF loop", async () => {
  const stream = makeFakeStream();

  const detectorCtor: BarcodeDetectorConstructorLike = class {
    static async getSupportedFormats() {
      return ["ean_13"];
    }
    async detect() {
      return [
        { rawValue: "3017620422003", format: "ean_13" },
        { rawValue: "3017620422003", format: "ean_13" },
      ];
    }
  };

  const h = makeHarness({
    getUserMedia: async () => stream,
    getBarcodeDetectorCtor: () => detectorCtor,
  });

  await h.controller.startCamera();
  await h.runNextFrame(200);
  await h.runNextFrame(400);

  assert.deepEqual(h.navigations, ["/product/3017620422003"]);
  assert.equal(h.statuses[h.statuses.length - 1], "detected");
  assert.equal(stream.stopCalls(), 1);
  assert.equal(h.activeFrames(), 0);
});

test("stale Session A resolving video.play() after Session B starts never tears down Session B", async () => {
  const streamA = makeFakeStream("cam-a");
  const streamB = makeFakeStream("cam-b");
  const deferredPlayA = createDeferred<void>();
  let callIdx = 0;

  const detectorCtor: BarcodeDetectorConstructorLike = class {
    static async getSupportedFormats() {
      return ["ean_13"];
    }
    async detect() {
      return [];
    }
  };

  const sharedVideo = makeFakeVideo(() => {
    callIdx += 1;
    if (callIdx === 1) {
      return deferredPlayA.promise;
    }
    return Promise.resolve();
  });

  let streamIdx = 0;
  const h = makeHarness({
    getVideoElement: () => sharedVideo,
    getUserMedia: async () => {
      streamIdx += 1;
      return streamIdx === 1 ? streamA : streamB;
    },
    getBarcodeDetectorCtor: () => detectorCtor,
  });

  const pendingA = h.controller.startCamera();
  await new Promise((r) => setTimeout(r, 0));

  h.controller.stopCamera();
  assert.equal(streamA.stopCalls(), 1);

  await h.controller.startCamera();
  assert.equal(h.statuses[h.statuses.length - 1], "scanning");
  assert.equal(sharedVideo.srcObject, streamB);

  // Now resolve Session A's pending play(); Session B must remain intact
  deferredPlayA.resolve();
  await pendingA;

  assert.equal(streamB.stopCalls(), 0);
  assert.equal(sharedVideo.srcObject, streamB);
  assert.equal(h.statuses[h.statuses.length - 1], "scanning");
  assert.equal(h.activeFrames() > 0, true);
});

test("stale Session A resolving enumerateDevices() after Session B starts leaves Session B active", async () => {
  const streamA = makeFakeStream("cam-a");
  const streamB = makeFakeStream("cam-b");
  const deferredEnumA = createDeferred<MediaDeviceInfo[]>();
  let callIdx = 0;

  const detectorCtor: BarcodeDetectorConstructorLike = class {
    static async getSupportedFormats() {
      return ["ean_13"];
    }
    async detect() {
      return [];
    }
  };

  const h = makeHarness({
    getUserMedia: async () => {
      callIdx += 1;
      return callIdx === 1 ? streamA : streamB;
    },
    enumerateDevices: () => {
      if (callIdx === 1) {
        return deferredEnumA.promise;
      }
      return Promise.resolve([]);
    },
    getBarcodeDetectorCtor: () => detectorCtor,
  });

  const pendingA = h.controller.startCamera();
  await new Promise((r) => setTimeout(r, 0));

  h.controller.stopCamera();
  assert.equal(streamA.stopCalls(), 1);

  await h.controller.startCamera();
  assert.equal(h.statuses[h.statuses.length - 1], "scanning");
  assert.equal(h.video.srcObject, streamB);

  deferredEnumA.resolve([
    { kind: "videoinput", deviceId: "cam-a", label: "A" } as MediaDeviceInfo,
  ]);
  await pendingA;

  assert.equal(streamB.stopCalls(), 0);
  assert.equal(h.video.srcObject, streamB);
  assert.equal(h.statuses[h.statuses.length - 1], "scanning");
});

test("stale Session A resolving native capability probe after Session B starts leaves Session B active", async () => {
  const streamA = makeFakeStream("cam-a");
  const streamB = makeFakeStream("cam-b");
  const deferredProbeA = createDeferred<string[]>();
  let streamCall = 0;
  let probeCall = 0;

  const detectorCtor: BarcodeDetectorConstructorLike = class {
    static getSupportedFormats() {
      probeCall += 1;
      if (probeCall === 1) {
        return deferredProbeA.promise;
      }
      return Promise.resolve(["ean_13"]);
    }
    async detect() {
      return [];
    }
  };

  const h = makeHarness({
    getUserMedia: async () => {
      streamCall += 1;
      return streamCall === 1 ? streamA : streamB;
    },
    getBarcodeDetectorCtor: () => detectorCtor,
  });

  const pendingA = h.controller.startCamera();
  await new Promise((r) => setTimeout(r, 0));

  h.controller.stopCamera();
  assert.equal(streamA.stopCalls(), 1);

  await h.controller.startCamera();
  assert.equal(h.statuses[h.statuses.length - 1], "scanning");
  assert.equal(h.video.srcObject, streamB);

  deferredProbeA.resolve(["ean_13"]);
  await pendingA;

  assert.equal(streamB.stopCalls(), 0);
  assert.equal(h.video.srcObject, streamB);
  assert.equal(h.statuses[h.statuses.length - 1], "scanning");
});

test("stale Session A resolving decodeFromStream() after Session B starts stops only A without clearing B", async () => {
  const streamA = makeFakeStream("cam-a");
  const streamB = makeFakeStream("cam-b");
  const deferredControlsA = createDeferred<ZxingControlsLike>();
  let streamCall = 0;
  let decodeCall = 0;
  let controlsAStopped = 0;
  let controlsBStopped = 0;

  const h = makeHarness({
    getUserMedia: async () => {
      streamCall += 1;
      return streamCall === 1 ? streamA : streamB;
    },
    getBarcodeDetectorCtor: () => null,
    loadZxing: async () => ({
      BarcodeFormat,
      BrowserMultiFormatReader: class {
        possibleFormats: number[] = [];
        async decodeFromStream(s: MediaStreamLike, preview: VideoElementLike) {
          decodeCall += 1;
          preview.srcObject = s;
          if (decodeCall === 1) {
            return deferredControlsA.promise;
          }
          return {
            stop() {
              controlsBStopped += 1;
            },
          };
        }
      },
    }),
  });

  const pendingA = h.controller.startCamera();
  await new Promise((r) => setTimeout(r, 0));

  h.controller.stopCamera();
  assert.equal(streamA.stopCalls(), 1);

  await h.controller.startCamera();
  assert.equal(h.statuses[h.statuses.length - 1], "scanning");
  assert.equal(h.video.srcObject, streamB);

  deferredControlsA.resolve({
    stop() {
      controlsAStopped += 1;
    },
  });
  await pendingA;

  assert.equal(controlsAStopped, 1);
  assert.equal(controlsBStopped, 0);
  assert.equal(streamB.stopCalls(), 0);
  assert.equal(h.video.srcObject, streamB);
  assert.equal(h.statuses[h.statuses.length - 1], "scanning");
});

test("late ZXing decode callback after stopCamera() never navigates", async () => {
  const stream = makeFakeStream();
  type DecodeCb = (result: { getText(): string; getBarcodeFormat(): number } | undefined) => void;
  let capturedCallback: DecodeCb | undefined;

  const h = makeHarness({
    getUserMedia: async () => stream,
    getBarcodeDetectorCtor: () => null,
    loadZxing: async () => ({
      BarcodeFormat,
      BrowserMultiFormatReader: class {
        possibleFormats: number[] = [];
        async decodeFromStream(
          _s: MediaStreamLike,
          _preview: VideoElementLike,
          cb: DecodeCb
        ) {
          capturedCallback = cb;
          return { stop() {} };
        }
      },
    }),
  });

  await h.controller.startCamera();
  if (!capturedCallback) {
    assert.fail("Expected ZXing decodeFromStream callback to be captured");
  }

  h.controller.stopCamera();
  (capturedCallback as DecodeCb)({
    getText: () => "3017620422003",
    getBarcodeFormat: () => BarcodeFormat.EAN_13,
  });

  assert.deepEqual(h.navigations, []);
  assert.equal(h.statuses[h.statuses.length - 1], "idle");
});

test("cancelling pending getUserMedia before OverconstrainedError does not trigger fallback retry", async () => {
  const deferredStream = createDeferred<MediaStreamLike>();
  let getUserMediaCalls = 0;
  let zxingLoaded = false;

  const h = makeHarness({
    getUserMedia: () => {
      getUserMediaCalls += 1;
      return deferredStream.promise;
    },
    loadZxing: async () => {
      zxingLoaded = true;
      throw new Error("unreachable");
    },
  });

  const pendingStart = h.controller.startCamera();
  assert.equal(getUserMediaCalls, 1);

  h.controller.stopCamera();
  assert.equal(h.statuses[h.statuses.length - 1], "idle");

  const overconstrained = Object.assign(new Error("Constraints unsupported"), {
    name: "OverconstrainedError",
  });
  deferredStream.reject(overconstrained);
  await pendingStart;

  assert.equal(getUserMediaCalls, 1);
  assert.equal(zxingLoaded, false);
  assert.equal(h.statuses.includes("scanning"), false);
  assert.equal(h.statuses[h.statuses.length - 1], "idle");
  assert.equal(h.video.srcObject, null);
});

test("mobile requests exact environment camera, avoids silent fallback on OverconstrainedError, and enumerates usable devices", async () => {
  const seenConstraints: MediaStreamConstraints[] = [];
  let reportedDevices: Array<{ deviceId: string; label: string }> = [];

  const h = makeHarness({
    getPreferredFacingMode: () => "environment",
    getUserMedia: async (constraints) => {
      seenConstraints.push(constraints);
      throw Object.assign(new Error("No rear camera"), {
        name: "OverconstrainedError",
      });
    },
    enumerateDevices: async () =>
      [
        { kind: "videoinput", deviceId: "", label: "" },
        { kind: "videoinput", deviceId: "front-id", label: "Front Camera" },
      ] as MediaDeviceInfo[],
    onDevicesChange: (devs) => {
      reportedDevices = devs;
    },
  });

  await h.controller.startCamera();

  assert.equal(seenConstraints.length, 1);
  assert.deepEqual(
    (seenConstraints[0].video as MediaTrackConstraints).facingMode,
    { exact: "environment" }
  );
  assert.equal(
    h.statuses[h.statuses.length - 1],
    "preferred_camera_unavailable"
  );
  assert.deepEqual(reportedDevices, [
    { deviceId: "front-id", label: "Front Camera" },
  ]);
});

test("mobile rejects front-facing or unverified tracks immediately without entering scanning state", async () => {
  for (const trackMeta of [
    { facingMode: "user", label: "Front Camera" },
    { facingMode: undefined, label: "Generic Camera" },
  ]) {
    const stream = makeFakeStream("cam-x", trackMeta);
    let detectorCalled = false;
    const cameras: Array<unknown> = [];

    const h = makeHarness({
      getPreferredFacingMode: () => "environment",
      getUserMedia: async () => stream,
      getBarcodeDetectorCtor: () =>
        class {
          static async getSupportedFormats() {
            return ["ean_13"];
          }
          async detect() {
            detectorCalled = true;
            return [];
          }
        },
      onCameraChange: (c) => cameras.push(c),
    });

    await h.controller.startCamera();

    assert.equal(stream.stopCalls(), 1);
    assert.equal(detectorCalled, false);
    assert.equal(h.statuses.includes("scanning"), false);
    assert.equal(
      h.statuses[h.statuses.length - 1],
      "preferred_camera_unavailable"
    );
    assert.equal(cameras[cameras.length - 1], null);
  }
});

test("desktop retries ideal user once on OverconstrainedError, preserves unverified status for USB webcams, and rejects rear cameras", async () => {
  const seenConstraints: MediaStreamConstraints[] = [];
  const usbStream = makeFakeStream("usb-1", { label: "USB Webcam" });
  const reportedCameras: Array<{
    status: string;
    actualDirection: string;
  } | null> = [];

  const h = makeHarness({
    getPreferredFacingMode: () => "user",
    getUserMedia: async (constraints) => {
      seenConstraints.push(constraints);
      if (seenConstraints.length === 1) {
        throw Object.assign(new Error("Unsupported exact"), {
          name: "OverconstrainedError",
        });
      }
      return usbStream;
    },
    getBarcodeDetectorCtor: () =>
      class {
        static async getSupportedFormats() {
          return ["ean_13"];
        }
        async detect() {
          return [];
        }
      },
    onCameraChange: (c) =>
      reportedCameras.push(
        c ? { status: c.status, actualDirection: c.actualDirection } : null
      ),
  });

  await h.controller.startCamera();

  assert.equal(seenConstraints.length, 2);
  assert.deepEqual(
    (seenConstraints[0].video as MediaTrackConstraints).facingMode,
    { exact: "user" }
  );
  assert.deepEqual(
    (seenConstraints[1].video as MediaTrackConstraints).facingMode,
    { ideal: "user" }
  );
  assert.equal(h.statuses[h.statuses.length - 1], "scanning");
  assert.deepEqual(reportedCameras[reportedCameras.length - 1], {
    status: "unverified",
    actualDirection: "unknown",
  });

  // Now verify desktop rejects rear camera returned by fallback
  const rearStream = makeFakeStream("rear-1", {
    facingMode: "environment",
    label: "Rear Camera",
  });
  const hReject = makeHarness({
    getPreferredFacingMode: () => "user",
    getUserMedia: async () => rearStream,
  });
  await hReject.controller.startCamera();
  assert.equal(rearStream.stopCalls(), 1);
  assert.equal(
    hReject.statuses[hReject.statuses.length - 1],
    "preferred_camera_unavailable"
  );
});

test("explicit selectCamera uses exact deviceId even on mobile and skips retry on permission_denied", async () => {
  const seenConstraints: MediaStreamConstraints[] = [];
  const frontStream = makeFakeStream("front-id", {
    facingMode: "user",
    label: "Front Camera",
  });
  const h = makeHarness({
    getPreferredFacingMode: () => "environment",
    getUserMedia: async (constraints) => {
      seenConstraints.push(constraints);
      return frontStream;
    },
    getBarcodeDetectorCtor: () =>
      class {
        static async getSupportedFormats() {
          return ["ean_13"];
        }
        async detect() {
          return [];
        }
      },
  });

  await h.controller.selectCamera("front-id");

  assert.equal(seenConstraints.length, 1);
  assert.deepEqual(
    (seenConstraints[0].video as MediaTrackConstraints).deviceId,
    { exact: "front-id" }
  );
  assert.equal(h.statuses[h.statuses.length - 1], "scanning");

  // Non-OverconstrainedError does not retry and ignores redacted device IDs
  let deniedCalls = 0;
  let deniedDevices: Array<{ deviceId: string; label: string }> = [
    { deviceId: "stale", label: "stale" },
  ];
  const hDenied = makeHarness({
    getPreferredFacingMode: () => "user",
    getUserMedia: async () => {
      deniedCalls += 1;
      throw Object.assign(new Error("Denied"), { name: "NotAllowedError" });
    },
    enumerateDevices: async () =>
      [
        { kind: "videoinput", deviceId: "", label: "" },
        { kind: "audioinput", deviceId: "mic-1", label: "Mic" },
      ] as MediaDeviceInfo[],
    onDevicesChange: (devs) => {
      deniedDevices = devs;
    },
  });

  await hDenied.controller.startCamera();
  assert.equal(deniedCalls, 1);
  assert.equal(hDenied.statuses[hDenied.statuses.length - 1], "permission_denied");
  assert.deepEqual(deniedDevices, []);
});

test("resetSession clears navigation and detection locks so repeated scan cycles work without refresh", async () => {
  const streams = [
    makeFakeStream("cam-1", { facingMode: "user", label: "Front" }),
    makeFakeStream("cam-2", { facingMode: "user", label: "Front" }),
  ];
  let pauseCalls = 0;
  let streamIdx = 0;
  let currentValue = "8909081007163";

  const video: VideoElementLike = {
    srcObject: null,
    readyState: 4,
    play: async () => {},
    pause: () => {
      pauseCalls += 1;
    },
  };

  const frames = new Map<number, (now: number) => void>();
  let nextHandle = 1;
  const statuses: ScannerStatus[] = [];
  const navigations: string[] = [];

  const controller = createScannerSessionController({
    getVideoElement: () => video,
    checkEnvironment: () => "ready",
    getPreferredFacingMode: () => "user",
    getUserMedia: async () => streams[streamIdx++],
    getBarcodeDetectorCtor: () =>
      class {
        static async getSupportedFormats() {
          return ["ean_13"];
        }
        async detect() {
          return [
            { rawValue: currentValue, format: "ean_13" },
            { rawValue: currentValue, format: "ean_13" },
          ];
        }
      },
    loadZxing: async () => {
      throw new Error("ZXing should not run");
    },
    requestFrame: (cb) => {
      const id = nextHandle++;
      frames.set(id, cb);
      return id;
    },
    cancelFrame: (id) => {
      frames.delete(id);
    },
    onStatusChange: (s) => statuses.push(s),
    onEngineChange: () => {},
    onHintChange: () => {},
    onDetected: () => {},
    onDevicesChange: () => {},
    onNavigate: (url) => navigations.push(url),
  });

  async function flushFrame(nowMs: number) {
    const first = frames.entries().next();
    if (!first.done) {
      const [id, cb] = first.value;
      frames.delete(id);
      cb(nowMs);
      await new Promise((r) => setTimeout(r, 0));
    }
  }

  // First scan session
  await controller.startCamera();
  await flushFrame(200);
  await flushFrame(400);
  assert.deepEqual(navigations, ["/product/8909081007163"]);
  assert.equal(statuses[statuses.length - 1], "detected");
  assert.equal(streams[0].stopCalls(), 1);
  assert.equal(video.srcObject, null);
  assert.equal(pauseCalls, 1);
  assert.equal(frames.size, 0);

  // Without resetSession, startCamera must stay locked while detected/navigating
  await controller.startCamera();
  assert.equal(streamIdx, 1);

  // Simulate returning to /scan or clicking "Scan another product"
  controller.resetSession();
  assert.equal(statuses[statuses.length - 1], "idle");

  currentValue = "8901058003017";
  await controller.startCamera();
  assert.equal(streamIdx, 2);
  await flushFrame(600);
  assert.deepEqual(navigations, [
    "/product/8909081007163",
    "/product/8901058003017",
  ]);
  assert.equal(streams[1].stopCalls(), 1);
  assert.equal(video.srcObject, null);
  assert.equal(pauseCalls, 2);
  assert.equal(frames.size, 0);
});

test("ZXing fallback releases decoder controls on destroy and supports fresh cycle after resetMount", async () => {
  const streams = [
    makeFakeStream("cam-z1", { facingMode: "user", label: "Front" }),
    makeFakeStream("cam-z2", { facingMode: "user", label: "Front" }),
  ];
  let zxingControlStops = 0;
  let zxingSessions = 0;
  const zxingCallbacks: Array<
    (res: { getText(): string; getBarcodeFormat(): number } | undefined) => void
  > = [];

  let streamIdx = 0;
  const h = makeHarness({
    getPreferredFacingMode: () => "user",
    getUserMedia: async () => streams[streamIdx++],
    getBarcodeDetectorCtor: () => null,
    loadZxing: async () => ({
      BarcodeFormat: {
        EAN_8: BarcodeFormat.EAN_8,
        UPC_A: BarcodeFormat.UPC_A,
        EAN_13: BarcodeFormat.EAN_13,
      },
      BrowserMultiFormatReader: class {
        possibleFormats: number[] = [];
        async decodeFromStream(
          _stream: MediaStreamLike,
          _preview: VideoElementLike,
          cb: (res: { getText(): string; getBarcodeFormat(): number } | undefined) => void
        ) {
          zxingSessions += 1;
          zxingCallbacks.push(cb);
          return {
            stop: () => {
              zxingControlStops += 1;
            },
          };
        }
      },
    }),
  });

  // Cycle 1
  await h.controller.startCamera();
  assert.equal(zxingSessions, 1);
  zxingCallbacks[0]({
    getText: () => "8909081007163",
    getBarcodeFormat: () => BarcodeFormat.EAN_13,
  });
  assert.deepEqual(h.navigations, ["/product/8909081007163"]);
  assert.equal(zxingControlStops, 1);
  assert.equal(streams[0].stopCalls(), 1);

  // Unmount/hide then remount/return
  h.controller.destroy();
  h.controller.resetMount();

  // Cycle 2
  await h.controller.startCamera();
  assert.equal(zxingSessions, 2);
  zxingCallbacks[1]({
    getText: () => "89080795",
    getBarcodeFormat: () => BarcodeFormat.EAN_8,
  });
  assert.deepEqual(h.navigations, ["/product/8909081007163", "/product/89080795"]);
  assert.equal(zxingControlStops, 2);
  assert.equal(streams[1].stopCalls(), 1);
});
