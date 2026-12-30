"use client";

import { useEffect, useState } from "react";
import { RefreshCw } from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import {
  checkProxyHealth,
  checkProxyHealthWithSessionCache,
  clearHealthSessionCache,
  getHealthConnectionState,
  writeHealthSessionCache,
  type HealthBadgeKind,
  type ProxyHealthResponse,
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
  connected: "bg-emerald-600 dark:bg-emerald-400",
  disconnected: "bg-destructive",
};

interface HealthStatusIndicatorProps {
  compact?: boolean;
}

export function HealthStatusIndicator({
  compact = false,
}: HealthStatusIndicatorProps) {
  const [health, setHealth] = useState<ProxyHealthResponse | null>(null);
  const [loading, setLoading] = useState<boolean>(true);
  const [error, setError] = useState<string | null>(null);

  const recheckHealth = () => {
    setLoading(true);
    setError(null);
    clearHealthSessionCache();
    checkProxyHealth()
      .then((data) => {
        writeHealthSessionCache(data);
        setHealth(data);
      })
      .catch((err: unknown) => {
        clearHealthSessionCache();
        setError(
          err instanceof Error ? err.message : "Lookup service check failed"
        );
        setHealth(null);
      })
      .finally(() => {
        setLoading(false);
      });
  };

  useEffect(() => {
    let ignore = false;
    checkProxyHealthWithSessionCache()
      .then((data) => {
        if (!ignore) {
          setHealth(data);
          setLoading(false);
        }
      })
      .catch((err: unknown) => {
        if (!ignore) {
          setError(
            err instanceof Error ? err.message : "Lookup service check failed"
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
  const displayLabel =
    connection.badge === "connected"
      ? "Service online"
      : connection.badge === "loading"
        ? "Checking status..."
        : "Service unavailable";

  const statusTooltip =
    connection.badge === "connected"
      ? "Product lookup service is available."
      : connection.badge === "loading"
        ? "Checking lookup service availability."
        : "Product lookup service is currently unavailable.";

  if (compact) {
    return (
      <div
        role="status"
        aria-label="Lookup service status"
        className="flex flex-wrap items-center gap-2 text-xs"
      >
        <Badge
          variant={BADGE_VARIANTS[connection.badge]}
          className="h-6 px-2.5 text-[11px]"
          title={statusTooltip}
        >
          <span
            aria-hidden="true"
            className={`size-1.5 rounded-full ${DOT_CLASSES[connection.badge]}`}
          />
          {displayLabel}
        </Badge>
        <Button
          type="button"
          variant="ghost"
          size="xs"
          onClick={recheckHealth}
          disabled={loading}
          aria-label="Recheck lookup service status"
          className="h-6 px-2 text-[11px] text-muted-foreground"
        >
          <RefreshCw
            className={loading ? "size-3 animate-spin" : "size-3"}
            aria-hidden="true"
          />
          <span>{loading ? "Checking" : "Recheck"}</span>
        </Button>
      </div>
    );
  }

  return (
    <section
      aria-label="Lookup service status"
      className="rounded-xl border border-border bg-surface-subtle px-4 py-3 text-xs"
    >
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex flex-wrap items-center gap-2.5">
          <span className="font-medium text-foreground">Lookup service</span>
          <Badge variant={BADGE_VARIANTS[connection.badge]} title={statusTooltip}>
            <span
              aria-hidden="true"
              className={`size-1.5 rounded-full ${DOT_CLASSES[connection.badge]}`}
            />
            {displayLabel}
          </Badge>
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
          <span>{loading ? "Checking..." : "Recheck"}</span>
        </Button>
      </div>
    </section>
  );
}
