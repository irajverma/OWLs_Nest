"use client";

import { useEffect, useState } from "react";
import {
  checkBackendHealth,
  getHealthConnectionState,
  type HealthBadgeKind,
  type HealthResponse,
} from "@/lib/api";

const BADGE_STYLES: Record<
  HealthBadgeKind,
  { container: string; dot: string }
> = {
  loading: {
    container: "bg-amber-500/10 text-amber-400 border border-amber-500/20",
    dot: "bg-amber-400 animate-pulse",
  },
  connected: {
    container:
      "bg-emerald-500/10 text-emerald-400 border border-emerald-500/20",
    dot: "bg-emerald-400",
  },
  disconnected: {
    container: "bg-rose-500/10 text-rose-400 border border-rose-500/20",
    dot: "bg-rose-400",
  },
};

export default function Home() {
  const [health, setHealth] = useState<HealthResponse | null>(null);
  const [loading, setLoading] = useState<boolean>(true);
  const [error, setError] = useState<string | null>(null);

  const fetchHealth = () => {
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
  const badgeStyle = BADGE_STYLES[connection.badge];

  return (
    <main className="min-h-screen bg-slate-950 text-slate-100 flex flex-col items-center justify-center p-6">
      <div className="max-w-xl w-full space-y-8 bg-slate-900 border border-slate-800 rounded-2xl p-8 shadow-2xl">
        <div className="space-y-2 text-center">
          <div className="inline-flex items-center justify-center w-14 h-14 rounded-full bg-emerald-500/10 text-3xl border border-emerald-500/20 mb-2">
            🦉
          </div>
          <h1 className="text-3xl font-bold tracking-tight text-white">
            OWL&apos;s Nest
          </h1>
          <p className="text-slate-400 text-sm">
            Global nutrition intelligence platform — Milestone 0: Foundation
          </p>
        </div>

        <div className="border border-slate-800 rounded-xl p-5 bg-slate-950/60 space-y-4">
          <div className="flex items-center justify-between">
            <span className="text-sm font-medium text-slate-300">
              FastAPI Backend Status
            </span>
            <span
              className={`inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full text-xs font-medium ${badgeStyle.container}`}
            >
              <span className={`w-1.5 h-1.5 rounded-full ${badgeStyle.dot}`} />
              {connection.label}
            </span>
          </div>

          {health && (
            <div className="space-y-1.5 pt-2 border-t border-slate-800/80 text-xs font-mono text-slate-400">
              <div className="flex justify-between">
                <span>Service:</span>
                <span className="text-slate-200">{health.service}</span>
              </div>
              <div className="flex justify-between">
                <span>Version:</span>
                <span className="text-slate-200">{health.version}</span>
              </div>
              <div className="flex justify-between">
                <span>Status:</span>
                <span className="text-emerald-400">{health.status}</span>
              </div>
            </div>
          )}

          {error && (
            <div className="p-3 rounded-lg bg-rose-500/10 border border-rose-500/20 text-rose-400 text-xs font-mono">
              {error}
            </div>
          )}

          <button
            onClick={fetchHealth}
            disabled={loading}
            className="w-full py-2 px-4 rounded-lg bg-slate-800 hover:bg-slate-700 disabled:opacity-50 text-white text-xs font-medium transition cursor-pointer"
          >
            {loading ? "Testing connection..." : "Re-test /health connection"}
          </button>
        </div>

        <div className="text-xs text-slate-500 text-center space-y-1">
          <p>Local communication: Next.js dev server → FastAPI (port 8000)</p>
          <p>No product or scoring features are active in Milestone 0.</p>
        </div>
      </div>
    </main>
  );
}
