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
  loading: "bg-amber-500 animate-pulse",
  connected: "bg-emerald-500",
  disconnected: "bg-destructive",
};

interface HealthStatusIndicatorProps {
  compact?: boolean;
}

export function HealthStatusIndicator({
  compact = false,
}: HealthStatusIndicatorProps) {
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

  if (compact) {
    return (
      <div
        role="status"
        aria-label="Backend API service status"
        className="flex flex-wrap items-center gap-2 text-xs"
      >
        <span className="text-muted-foreground">System status:</span>
        <Badge variant={BADGE_VARIANTS[connection.badge]} className="h-6 px-2 text-[11px]">
          <span
            aria-hidden="true"
            className={`size-1.5 rounded-full ${DOT_CLASSES[connection.badge]}`}
          />
          {connection.label}
        </Badge>
        {health && (
          <span className="font-mono text-[11px] text-muted-foreground">
            {health.service} v{health.version}
          </span>
        )}
        <Button
          type="button"
          variant="ghost"
          size="xs"
          onClick={recheckHealth}
          disabled={loading}
          aria-label="Recheck backend API health"
          className="h-6 px-2 text-[11px] text-muted-foreground"
        >
          <RefreshCw
            className={loading ? "size-3 animate-spin" : "size-3"}
            aria-hidden="true"
          />
          <span>{loading ? "Checking" : "Recheck"}</span>
        </Button>
        {error && (
          <span className="font-mono text-[11px] text-danger-fg wrap-anywhere">
            ({error})
          </span>
        )}
      </div>
    );
  }

  return (
    <section
      aria-label="Backend API service status"
      className="rounded-xl border border-border bg-surface-subtle px-4 py-3 text-xs"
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
          className="mt-2 font-mono text-danger-fg wrap-anywhere"
        >
          {error}
        </p>
      )}
    </section>
  );
}
