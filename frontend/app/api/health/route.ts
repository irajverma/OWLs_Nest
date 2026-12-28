import { NextResponse } from "next/server";
import { parseHealthResponse, resolveApiBaseUrl } from "@/lib/api";

const HEALTH_PROXY_TIMEOUT_MS = 8000;

export interface ProxyHealthSuccessPayload {
  status: "ok";
  backend: "reachable";
  database: "not_checked";
  service: string;
  version: string;
  note: string;
}

export interface ProxyHealthErrorPayload {
  status: "unavailable";
  backend: "unreachable" | "timeout";
  database: "not_checked";
  error: string;
}

/**
 * Same-origin backend liveness check restricted exclusively to GET ${apiBaseUrl}/health.
 * Explicitly distinguishes backend HTTP liveness from database readiness (/health/ready).
 */
export async function GET() {
  const apiBaseUrl = resolveApiBaseUrl();
  const targetUrl = `${apiBaseUrl}/health`;

  try {
    const res = await fetch(targetUrl, {
      method: "GET",
      headers: {
        Accept: "application/json",
      },
      cache: "no-store",
      signal: AbortSignal.timeout(HEALTH_PROXY_TIMEOUT_MS),
    });

    if (!res.ok) {
      const payload: ProxyHealthErrorPayload = {
        status: "unavailable",
        backend: "unreachable",
        database: "not_checked",
        error: `Backend health check returned HTTP ${res.status}`,
      };
      return NextResponse.json(payload, {
        status: 503,
        headers: { "Cache-Control": "no-store" },
      });
    }

    let rawJson: unknown;
    try {
      rawJson = await res.json();
    } catch {
      const payload: ProxyHealthErrorPayload = {
        status: "unavailable",
        backend: "unreachable",
        database: "not_checked",
        error: "Backend health check returned an invalid JSON payload",
      };
      return NextResponse.json(payload, {
        status: 502,
        headers: { "Cache-Control": "no-store" },
      });
    }

    const verified = parseHealthResponse(rawJson);
    const payload: ProxyHealthSuccessPayload = {
      status: "ok",
      backend: "reachable",
      database: "not_checked",
      service: verified.service,
      version: verified.version,
      note: "Backend HTTP liveness verified via /health; database readiness is evaluated separately via /health/ready.",
    };
    return NextResponse.json(payload, {
      status: 200,
      headers: { "Cache-Control": "no-store" },
    });
  } catch (err: unknown) {
    const isTimeout =
      err instanceof Error &&
      (err.name === "TimeoutError" || err.name === "AbortError");
    const payload: ProxyHealthErrorPayload = {
      status: "unavailable",
      backend: isTimeout ? "timeout" : "unreachable",
      database: "not_checked",
      error: isTimeout
        ? "Backend health check timed out"
        : "Backend liveness service is currently unreachable",
    };
    return NextResponse.json(payload, {
      status: isTimeout ? 504 : 503,
      headers: { "Cache-Control": "no-store" },
    });
  }
}
