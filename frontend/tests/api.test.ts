import test from "node:test";
import assert from "node:assert/strict";

import {
  checkBackendHealth,
  getHealthConnectionState,
  parseHealthResponse,
} from "../lib/api";

function makeResponse(
  body: unknown,
  init: { status?: number; rawText?: string } = {}
): Response {
  const status = init.status ?? 200;
  const text = init.rawText ?? JSON.stringify(body);
  return new Response(text, {
    status,
    headers: { "Content-Type": "application/json" },
  });
}

test("parseHealthResponse accepts valid OWL's Nest FastAPI response", () => {
  const parsed = parseHealthResponse({
    status: "ok",
    service: "owls-nest-backend",
    version: "0.1.0",
  });

  assert.deepEqual(parsed, {
    status: "ok",
    service: "owls-nest-backend",
    version: "0.1.0",
  });

  const uiState = getHealthConnectionState(parsed, null, false);
  assert.deepEqual(uiState, {
    badge: "connected",
    label: "Connected (200 OK)",
  });
});

test("parseHealthResponse rejects foreign service payload without service/version", () => {
  const foreignPayload = {
    status: "healthy",
    timestamp: "2026-12-03T07:21:54Z",
    last_event_timestamps: {
      STORE_BLR_002: "2026-12-03T07:21:53Z",
    },
    warnings: [],
  };

  assert.throws(
    () => parseHealthResponse(foreignPayload),
    /missing or invalid 'service' field/
  );
});

test("parseHealthResponse rejects wrong service identifier or non-ok status", () => {
  assert.throws(
    () =>
      parseHealthResponse({
        status: "ok",
        service: "other-service",
        version: "0.1.0",
      }),
    /expected service 'owls-nest-backend', received 'other-service'/
  );

  assert.throws(
    () =>
      parseHealthResponse({
        status: "healthy",
        service: "owls-nest-backend",
        version: "0.1.0",
      }),
    /expected status 'ok', received 'healthy'/
  );
});

test("parseHealthResponse rejects unexpected or malformed shapes", () => {
  assert.throws(() => parseHealthResponse(null), /expected a JSON object/);
  assert.throws(() => parseHealthResponse(["ok"]), /expected a JSON object/);
  assert.throws(() => parseHealthResponse({}), /missing or invalid 'service'/);
  assert.throws(
    () =>
      parseHealthResponse({
        status: "ok",
        service: "owls-nest-backend",
      }),
    /missing or invalid 'version'/
  );
  assert.throws(
    () =>
      parseHealthResponse({
        status: "ok",
        service: "owls-nest-backend",
        version: "",
      }),
    /missing or invalid 'version'/
  );
  assert.throws(
    () =>
      parseHealthResponse({
        status: "",
        service: "owls-nest-backend",
        version: "0.1.0",
      }),
    /missing or invalid 'status'/
  );
});

test("getHealthConnectionState reflects loading and error states", () => {
  assert.deepEqual(getHealthConnectionState(null, null, true), {
    badge: "loading",
    label: "Connecting...",
  });
  assert.deepEqual(getHealthConnectionState(null, "Network failure", false), {
    badge: "disconnected",
    label: "Disconnected",
  });
  assert.deepEqual(getHealthConnectionState(null, null, false), {
    badge: "disconnected",
    label: "Disconnected",
  });
});

test("checkBackendHealth succeeds on valid HTTP 200 contract", async () => {
  const fakeFetch: typeof fetch = async () =>
    makeResponse({
      status: "ok",
      service: "owls-nest-backend",
      version: "0.1.0",
    });

  const res = await checkBackendHealth(fakeFetch);
  assert.deepEqual(res, {
    status: "ok",
    service: "owls-nest-backend",
    version: "0.1.0",
  });
});

test("checkBackendHealth rejects mismatched HTTP 200 payload, non-200, invalid JSON, and network failure", async () => {
  await assert.rejects(
    () =>
      checkBackendHealth(async () =>
        makeResponse({
          status: "healthy",
          timestamp: "2026-12-03T07:21:54Z",
          warnings: [],
        })
      ),
    /missing or invalid 'service'/
  );

  await assert.rejects(
    () => checkBackendHealth(async () => makeResponse({}, { status: 503 })),
    /status: 503/
  );

  await assert.rejects(
    () =>
      checkBackendHealth(async () =>
        makeResponse(null, { status: 200, rawText: "not-json" })
      ),
    /invalid JSON body/
  );

  await assert.rejects(
    () =>
      checkBackendHealth(async () => {
        throw new Error("ECONNREFUSED");
      }),
    /ECONNREFUSED/
  );
});
