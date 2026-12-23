"use client";

import { useCallback, useEffect, useState } from "react";
import {
  AlertCircle,
  CalendarDays,
  CheckCircle2,
  RefreshCw,
  TrendingUp,
  Users,
  XCircle,
} from "lucide-react";
import { DashboardShell } from "@/components/dashboard-shell";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import {
  ApiError,
  TrainerDashboardResponse,
  fetchTrainerDashboard,
  markVisitorAttendance,
} from "@/lib/api";

export default function TrainerDashboardPage() {
  const [data, setData] = useState<TrainerDashboardResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [busyCode, setBusyCode] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  const loadData = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const res = await fetchTrainerDashboard();
      setData(res);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load trainer schedule.");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void loadData();
  }, [loadData]);

  async function handleMark(bookingCode: string, status: "attended" | "no_show") {
    setBusyCode(bookingCode);
    setError(null);
    setNotice(null);
    try {
      const res = await markVisitorAttendance(bookingCode, status);
      setNotice(res.message);
      await loadData();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Could not record attendance.");
    } finally {
      setBusyCode(null);
    }
  }

  return (
    <DashboardShell
      allowedRoles={["trainer", "manager"]}
      title={
        data?.scoped_trainer
          ? `${data.scoped_trainer.full_name} — Trainer Portal`
          : "Trainer Portal"
      }
      subtitle={
        data?.scoped_trainer
          ? `Assigned ${data.scoped_trainer.specialization} classes only. Mark visitors Present or No-show.`
          : "Overview of trainer class assignments and attendance marking."
      }
    >
      <div className="mb-6 flex items-center justify-between">
        <Badge variant="default">
          {data?.scoped_trainer
            ? `Isolated View: ${data.scoped_trainer.specialization}`
            : "Manager Oversight View"}
        </Badge>
        <Button size="sm" variant="secondary" onClick={() => void loadData()} disabled={loading}>
          <RefreshCw className={`h-3.5 w-3.5 ${loading ? "animate-spin" : ""}`} />
          Refresh
        </Button>
      </div>

      {error && (
        <div className="mb-4 flex items-center gap-2 rounded-xl border border-rose-500/30 bg-rose-500/10 p-3.5 text-sm text-rose-200">
          <AlertCircle className="h-4 w-4 shrink-0" />
          {error}
        </div>
      )}
      {notice && (
        <div className="mb-4 flex items-center gap-2 rounded-xl border border-emerald-500/30 bg-emerald-500/10 p-3.5 text-sm text-emerald-200">
          <CheckCircle2 className="h-4 w-4 shrink-0" />
          {notice}
        </div>
      )}

      {/* Attendance Summary */}
      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        {[
          { label: "Total Assigned", value: data?.kpis.total_assigned_bookings ?? "—", icon: Users },
          { label: "Attended", value: data?.kpis.attended_count ?? "—", icon: CheckCircle2 },
          { label: "No-Shows", value: data?.kpis.no_show_count ?? "—", icon: XCircle },
          {
            label: "Show-Up Rate",
            value: data ? `${data.kpis.show_up_rate_pct}%` : "—",
            icon: TrendingUp,
          },
        ].map((card) => {
          const Icon = card.icon;
          return (
            <div key={card.label} className="glass-panel rounded-xl p-5">
              <div className="flex items-center justify-between text-xs text-slate-400">
                <span>{card.label}</span>
                <Icon className="h-4 w-4 text-sky-400" />
              </div>
              <p className="mt-2 text-2xl font-bold text-white">{card.value}</p>
            </div>
          );
        })}
      </div>

      {/* Assigned Classes & Visitor Roster */}
      <div className="mt-6 grid gap-4 md:grid-cols-2">
        {data?.upcoming_classes.map((cls) => (
          <div key={cls.schedule_id} className="glass-panel rounded-2xl p-5">
            <div className="flex items-start justify-between gap-2">
              <div>
                <h2 className="text-base font-semibold text-white">{cls.class_name}</h2>
                <p className="mt-0.5 flex items-center gap-1.5 text-xs text-slate-400">
                  <CalendarDays className="h-3.5 w-3.5 text-sky-400" />
                  {cls.session_date} · {cls.start_time}–{cls.end_time}
                </p>
              </div>
              <Badge variant={cls.booked_count >= cls.max_capacity ? "warning" : "success"}>
                {cls.booked_count}/{cls.max_capacity} booked
              </Badge>
            </div>

            <div className="mt-4 space-y-2 border-t border-slate-800/80 pt-3">
              {cls.visitors.length === 0 ? (
                <p className="text-xs text-slate-500">No visitors booked yet for this session.</p>
              ) : (
                cls.visitors.map((v) => (
                  <div
                    key={v.booking_code}
                    className="flex flex-col gap-2 rounded-lg border border-slate-800/60 bg-slate-950/60 px-3 py-2.5 text-xs sm:flex-row sm:items-center sm:justify-between"
                  >
                    <div>
                      <div className="flex items-center gap-2">
                        <p className="font-medium text-slate-100">{v.visitor_name}</p>
                        <span className="font-mono text-[11px] text-sky-300">
                          {v.booking_code}
                        </span>
                      </div>
                      <p className="text-slate-500">
                        Goal: {v.fitness_goal} · Status:{" "}
                        <span className="capitalize text-slate-300">
                          {v.status.replace("_", " ")}
                        </span>
                      </p>
                    </div>

                    {v.status !== "waitlisted" && (
                      <div className="flex shrink-0 gap-1.5">
                        <Button
                          size="sm"
                          variant={v.status === "attended" ? "primary" : "secondary"}
                          disabled={busyCode === v.booking_code || v.status === "attended"}
                          onClick={() => void handleMark(v.booking_code, "attended")}
                        >
                          <CheckCircle2 className="h-3 w-3" />
                          Present
                        </Button>
                        <Button
                          size="sm"
                          variant="ghost"
                          className="text-rose-300 hover:bg-rose-500/15 hover:text-rose-200"
                          disabled={busyCode === v.booking_code || v.status === "no_show"}
                          onClick={() => void handleMark(v.booking_code, "no_show")}
                        >
                          <XCircle className="h-3 w-3" />
                          No-Show
                        </Button>
                      </div>
                    )}
                  </div>
                ))
              )}
            </div>
          </div>
        ))}
      </div>
    </DashboardShell>
  );
}
