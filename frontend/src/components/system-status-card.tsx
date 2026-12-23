"use client";

import { useCallback, useEffect, useState } from "react";
import {
  Activity,
  AlertCircle,
  CheckCircle2,
  Database,
  ExternalLink,
  RefreshCw,
  Server,
  Table2,
} from "lucide-react";
import {
  API_BASE_URL,
  ApiHealthResponse,
  DatabaseHealthResponse,
  fetchApiHealth,
  fetchDatabaseHealth,
} from "@/lib/api";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";

type LoadState = "loading" | "connected" | "error";

export function SystemStatusCard() {
  const [state, setState] = useState<LoadState>("loading");
  const [apiHealth, setApiHealth] = useState<ApiHealthResponse | null>(null);
  const [dbHealth, setDbHealth] = useState<DatabaseHealthResponse | null>(null);
  const [errorMessage, setErrorMessage] = useState<string | null>(null);
  const [lastChecked, setLastChecked] = useState<string>("—");
  const [showAllTables, setShowAllTables] = useState(false);

  const checkHealth = useCallback(async () => {
    setState("loading");
    setErrorMessage(null);
    const controller = new AbortController();
    const timeoutId = setTimeout(() => controller.abort(), 6000);
    try {
      const [api, db] = await Promise.all([
        fetchApiHealth(controller.signal),
        fetchDatabaseHealth(controller.signal),
      ]);
      setApiHealth(api);
      setDbHealth(db);
      setState("connected");
      setLastChecked(new Date().toLocaleTimeString());
    } catch (err) {
      setState("error");
      setErrorMessage(
        err instanceof Error
          ? err.message
          : "Unable to reach the FastAPI backend."
      );
      setLastChecked(new Date().toLocaleTimeString());
    } finally {
      clearTimeout(timeoutId);
    }
  }, []);

  useEffect(() => {
    void checkHealth();
  }, [checkHealth]);

  const tableEntries = dbHealth ? Object.entries(dbHealth.row_counts) : [];
  const visibleTables = showAllTables ? tableEntries : tableEntries.slice(0, 6);

  return (
    <div className="glass-panel electric-glow rounded-2xl p-6 sm:p-7">
      <div className="flex flex-col gap-4 border-b border-slate-800/80 pb-5 sm:flex-row sm:items-center sm:justify-between">
        <div className="space-y-1">
          <div className="flex flex-wrap items-center gap-2.5">
            <h2 className="text-lg font-semibold tracking-tight text-white">
              Live System Diagnostics
            </h2>
            {state === "connected" && (
              <Badge variant="success">
                <CheckCircle2 className="h-3 w-3" />
                Connected
              </Badge>
            )}
            {state === "loading" && (
              <Badge variant="default">
                <Activity className="h-3 w-3 animate-pulse" />
                Checking…
              </Badge>
            )}
            {state === "error" && (
              <Badge variant="danger">
                <AlertCircle className="h-3 w-3" />
                Disconnected
              </Badge>
            )}
          </div>
          <p className="text-sm text-slate-400">
            Real-time health verification between Next.js, FastAPI ({API_BASE_URL}), and the relational database.
          </p>
        </div>

        <div className="flex items-center gap-2.5">
          <a
            href={`${API_BASE_URL}/docs`}
            target="_blank"
            rel="noreferrer"
            className="inline-flex h-8 items-center gap-1.5 rounded-lg border border-slate-700/80 bg-slate-900/70 px-3 text-xs font-medium text-slate-200 transition hover:border-sky-500/50 hover:text-white"
          >
            Swagger Docs
            <ExternalLink className="h-3 w-3" />
          </a>
          <Button
            size="sm"
            variant="secondary"
            onClick={() => void checkHealth()}
            disabled={state === "loading"}
          >
            <RefreshCw className={`h-3.5 w-3.5 ${state === "loading" ? "animate-spin" : ""}`} />
            Re-check
          </Button>
        </div>
      </div>

      {state === "error" && (
        <div className="mt-5 rounded-xl border border-rose-500/30 bg-rose-500/10 p-4 text-sm text-rose-200">
          <p className="font-medium">Backend connection failed</p>
          <p className="mt-1 text-rose-200/80">{errorMessage}</p>
          <p className="mt-2 text-xs text-rose-200/70">
            Ensure FastAPI is running on <code className="rounded bg-rose-950/70 px-1.5 py-0.5">{API_BASE_URL}</code> and CORS allows <code className="rounded bg-rose-950/70 px-1.5 py-0.5">http://localhost:3000</code>.
          </p>
        </div>
      )}

      <div className="mt-5 grid gap-4 sm:grid-cols-3">
        <div className="rounded-xl border border-slate-800/80 bg-slate-950/60 p-4">
          <div className="flex items-center gap-2 text-xs font-medium uppercase tracking-wider text-slate-400">
            <Server className="h-3.5 w-3.5 text-sky-400" />
            Backend API
          </div>
          <p className="mt-2 text-xl font-semibold text-white">
            {apiHealth ? `v${apiHealth.version}` : state === "loading" ? "…" : "Offline"}
          </p>
          <p className="mt-1 text-xs text-slate-400">
            {apiHealth ? `Env: ${apiHealth.environment}` : "FastAPI + Pydantic v2"}
          </p>
        </div>

        <div className="rounded-xl border border-slate-800/80 bg-slate-950/60 p-4">
          <div className="flex items-center gap-2 text-xs font-medium uppercase tracking-wider text-slate-400">
            <Database className="h-3.5 w-3.5 text-sky-400" />
            Database Engine
          </div>
          <p className="mt-2 text-xl font-semibold capitalize text-white">
            {dbHealth ? dbHealth.database_backend : state === "loading" ? "…" : "Unavailable"}
          </p>
          <p className="mt-1 text-xs text-slate-400">
            {dbHealth ? `Ping latency: ${dbHealth.latency_ms} ms` : "PostgreSQL / SQLite WAL"}
          </p>
        </div>

        <div className="rounded-xl border border-slate-800/80 bg-slate-950/60 p-4">
          <div className="flex items-center gap-2 text-xs font-medium uppercase tracking-wider text-slate-400">
            <Table2 className="h-3.5 w-3.5 text-sky-400" />
            Migrated Tables
          </div>
          <p className="mt-2 text-xl font-semibold text-white">
            {dbHealth ? dbHealth.tables_count : state === "loading" ? "…" : "0"}
          </p>
          <p className="mt-1 text-xs text-slate-400">
            Last verified: {lastChecked}
          </p>
        </div>
      </div>

      {dbHealth && tableEntries.length > 0 && (
        <div className="mt-5 rounded-xl border border-slate-800/80 bg-slate-950/50 p-4">
          <div className="flex items-center justify-between gap-2">
            <p className="text-xs font-medium uppercase tracking-wider text-slate-400">
              Schema Inspection (Live Row Counts)
            </p>
            <button
              type="button"
              onClick={() => setShowAllTables((prev) => !prev)}
              className="text-xs font-medium text-sky-400 transition hover:text-sky-300 cursor-pointer"
            >
              {showAllTables ? "Show less" : `Show all ${tableEntries.length} tables`}
            </button>
          </div>
          <div className="mt-3 grid grid-cols-2 gap-2 sm:grid-cols-3 lg:grid-cols-4">
            {visibleTables.map(([table, count]) => (
              <div
                key={table}
                className="flex items-center justify-between rounded-lg border border-slate-800/70 bg-slate-900/50 px-3 py-2 text-xs"
              >
                <span className="truncate font-mono text-slate-300" title={table}>
                  {table}
                </span>
                <span className="ml-2 font-semibold text-sky-300">{count}</span>
              </div>
            ))}
          </div>
        </div>
      )}
    </div>
  );
}
