"use client";

import { useEffect, useState } from "react";
import { RefreshCw } from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import {
  checkBackendHealth,
  getHealthConnectionState,
  type HealthBadgeKind,
  type HealthResponse,
} from "@/lib/api";

const BADGE_VARIANTS: Record<
  HealthBadgeKind,
  "warning" | "success" | "destructive"
> = {
  loading: "warning",
  connected: "success",
  disconnected: "destructive",
};

const DOT_CLASSES: Record<HealthBadgeKind, string> = {
  loading: "bg-amber-600 animate-pulse",
  connected: "bg-emerald-600",
  disconnected: "bg-destructive",
};

export function HealthStatusIndicator() {
  const [health, setHealth] = useState<HealthResponse | null>(null);
  const [loading, setLoading] = useState<boolean>(true);
  const [error, setError] = useState<string | null>(null);

  const recheckHealth = () => {
    setLoading(true);
    setError(null);
    checkBackendHealth()
      .then((data) => {
        setHealth(data);
      })
      .catch((err: unknown) => {
        setError(
          err instanceof Error ? err.message : "Failed to connect to backend"
        );
        setHealth(null);
      })
      .finally(() => {
        setLoading(false);
      });
  };

  useEffect(() => {
    let ignore = false;
    checkBackendHealth()
      .then((data) => {
        if (!ignore) {
          setHealth(data);
          setLoading(false);
        }
      })
      .catch((err: unknown) => {
        if (!ignore) {
          setError(
            err instanceof Error ? err.message : "Failed to connect to backend"
          );
          setHealth(null);
          setLoading(false);
        }
      });

    return () => {
      ignore = true;
    };
  }, []);

  const connection = getHealthConnectionState(health, error, loading);

  return (
    <section
      aria-label="Backend API service status"
      className="rounded-xl border border-border bg-muted/40 px-4 py-3 text-xs"
    >
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex flex-wrap items-center gap-2.5">
          <span className="font-medium text-foreground">API status</span>
          <Badge variant={BADGE_VARIANTS[connection.badge]}>
            <span
              aria-hidden="true"
              className={`size-1.5 rounded-full ${DOT_CLASSES[connection.badge]}`}
            />
            {connection.label}
          </Badge>
          {health && (
            <span className="font-mono text-muted-foreground">
              {health.service} v{health.version}
            </span>
          )}
        </div>

        <Button
          type="button"
          variant="outline"
          size="xs"
          onClick={recheckHealth}
          disabled={loading}
          className="cursor-pointer"
        >
          <RefreshCw
            className={loading ? "animate-spin" : undefined}
            aria-hidden="true"
          />
          <span>{loading ? "Checking..." : "Check /health"}</span>
        </Button>
      </div>

      {error && (
        <p
          role="status"
          className="mt-2 font-mono text-destructive wrap-break-word"
        >
          {error}
        </p>
      )}
    </section>
  );
}
