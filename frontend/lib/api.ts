/**
 * OWL's Nest API client.
 * Milestone 0: health check call only.
 */

export const EXPECTED_SERVICE_NAME = "owls-nest-backend";

export interface HealthResponse {
  status: "ok";
  service: string;
  version: string;
}

export type HealthBadgeKind = "loading" | "connected" | "disconnected";

export interface HealthConnectionState {
  badge: HealthBadgeKind;
  label: string;
}

const API_BASE_URL =
  process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";

function isPlainObject(value: unknown): value is Record<string, unknown> {
  return value !== null && typeof value === "object" && !Array.isArray(value);
}

/**
 * Strictly validates a parsed JSON payload against the authoritative
 * OWL's Nest GET /health contract:
 * { status: "ok", service: "owls-nest-backend", version: string }.
 */
export function parseHealthResponse(payload: unknown): HealthResponse {
  if (!isPlainObject(payload)) {
    throw new Error("Unexpected health response: expected a JSON object");
  }

  const receivedKeys = Object.keys(payload).join(", ") || "none";

  if (typeof payload.service !== "string" || payload.service.trim() === "") {
    throw new Error(
      `Unexpected health response: missing or invalid 'service' field ` +
        `(expected '${EXPECTED_SERVICE_NAME}'; received keys: ${receivedKeys})`
    );
  }

  if (payload.service !== EXPECTED_SERVICE_NAME) {
    throw new Error(
      `Unexpected health response: expected service '${EXPECTED_SERVICE_NAME}', ` +
        `received '${payload.service}'`
    );
  }

  if (typeof payload.version !== "string" || payload.version.trim() === "") {
    throw new Error(
      "Unexpected health response: missing or invalid 'version' field"
    );
  }

  if (typeof payload.status !== "string" || payload.status.trim() === "") {
    throw new Error(
      "Unexpected health response: missing or invalid 'status' field"
    );
  }

  if (payload.status !== "ok") {
    throw new Error(
      `Unexpected health response: expected status 'ok', received '${payload.status}'`
    );
  }

  return {
    status: "ok",
    service: payload.service,
    version: payload.version,
  };
}

/**
 * Derives UI connection state from the current fetch lifecycle and validated health payload.
 */
export function getHealthConnectionState(
  health: HealthResponse | null,
  error: string | null,
  loading: boolean
): HealthConnectionState {
  if (loading) {
    return {
      badge: "loading",
      label: "Connecting...",
    };
  }

  if (error !== null || health === null) {
    return {
      badge: "disconnected",
      label: "Disconnected",
    };
  }

  return {
    badge: "connected",
    label: "Connected (200 OK)",
  };
}

export async function checkBackendHealth(
  fetchImpl: typeof fetch = fetch
): Promise<HealthResponse> {
  const res = await fetchImpl(`${API_BASE_URL}/health`, {
    method: "GET",
    headers: {
      Accept: "application/json",
    },
    cache: "no-store",
  });

  if (!res.ok) {
    throw new Error(`Health check failed with status: ${res.status}`);
  }

  let data: unknown;
  try {
    data = await res.json();
  } catch {
    throw new Error("Unexpected health response: invalid JSON body");
  }

  return parseHealthResponse(data);
}
