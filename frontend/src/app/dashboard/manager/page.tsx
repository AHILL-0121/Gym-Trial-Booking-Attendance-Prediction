"use client";

import Link from "next/link";
import { useCallback, useEffect, useState } from "react";
import {
  Activity,
  CheckCircle2,
  ClipboardList,
  Clock,
  Inbox,
  Play,
  RefreshCw,
  ShieldCheck,
  Tag,
  TrendingUp,
  UserPlus,
} from "lucide-react";
import { DashboardShell } from "@/components/dashboard-shell";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import {
  AttendanceOverviewResponse,
  JobsStatusResponse,
  ManagerDashboardResponse,
  fetchAttendanceOverview,
  fetchJobsStatus,
  fetchManagerDashboard,
  runBackgroundJobNow,
} from "@/lib/api";

export default function ManagerDashboardPage() {
  const [data, setData] = useState<ManagerDashboardResponse | null>(null);
  const [overview, setOverview] = useState<AttendanceOverviewResponse | null>(null);
  const [jobs, setJobs] = useState<JobsStatusResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [runningJob, setRunningJob] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  const loadData = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [mgr, ov, jb] = await Promise.all([
        fetchManagerDashboard(),
        fetchAttendanceOverview(),
        fetchJobsStatus(),
      ]);
      setData(mgr);
      setOverview(ov);
      setJobs(jb);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load manager metrics.");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void loadData();
  }, [loadData]);

  async function handleRunJob(jobName: string) {
    setRunningJob(jobName);
    setError(null);
    setNotice(null);
    try {
      const res = await runBackgroundJobNow(jobName);
      setNotice(res.message);
      await loadData();
    } catch (err) {
      setError(err instanceof Error ? err.message : `Failed to run job ${jobName}.`);
    } finally {
      setRunningJob(null);
    }
  }

  return (
    <DashboardShell
      allowedRoles={["manager"]}
      title="Manager Command Center"
      subtitle="Attendance overview, message approval statistics, APScheduler background jobs, offers, and audit logs."
    >
      <div className="mb-6 flex flex-wrap items-center justify-between gap-2">
        <div className="flex items-center gap-2">
          <Badge variant="success">
            {data ? `${data.kpis.total_bookings.toLocaleString()} DB bookings` : "Loading…"}
          </Badge>
          <Badge variant={jobs?.scheduler_running ? "success" : "warning"}>
            <Clock className="h-3 w-3" />
            Scheduler: {jobs?.scheduler_running ? "Running" : "Idle / Disabled"}
          </Badge>
        </div>
        <Button size="sm" variant="secondary" onClick={() => void loadData()} disabled={loading}>
          <RefreshCw className={`h-3.5 w-3.5 ${loading ? "animate-spin" : ""}`} />
          Refresh
        </Button>
      </div>

      {error && (
        <div className="mb-4 rounded-xl border border-rose-500/30 bg-rose-500/10 p-3.5 text-sm text-rose-200">
          {error}
        </div>
      )}
      {notice && (
        <div className="mb-4 rounded-xl border border-emerald-500/30 bg-emerald-500/10 p-3.5 text-sm text-emerald-200">
          {notice}
        </div>
      )}

      {/* Top KPI Grid */}
      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-6">
        {[
          { label: "Total Bookings", value: data?.kpis.total_bookings.toLocaleString() ?? "—", icon: ClipboardList },
          { label: "Attended", value: overview?.attendance.attended.toLocaleString() ?? "—", icon: CheckCircle2 },
          { label: "No-Shows", value: overview?.attendance.no_show.toLocaleString() ?? "—", icon: Activity },
          { label: "Show-Up Rate", value: overview ? `${overview.attendance.show_up_rate_pct}%` : "—", icon: TrendingUp },
          { label: "Joined Members", value: data?.kpis.joined_count.toLocaleString() ?? "—", icon: UserPlus },
          { label: "Conversion Rate", value: data ? `${data.kpis.conversion_rate_pct}%` : "—", icon: Tag },
        ].map((card) => {
          const Icon = card.icon;
          return (
            <div key={card.label} className="glass-panel rounded-xl p-4">
              <div className="flex items-center justify-between text-xs text-slate-400">
                <span>{card.label}</span>
                <Icon className="h-4 w-4 text-sky-400" />
              </div>
              <p className="mt-2 text-2xl font-bold text-white">{card.value}</p>
            </div>
          );
        })}
      </div>

      {/* Message Delivery/Approval Stats */}
      <div className="glass-panel mt-6 rounded-2xl p-5">
        <div className="flex flex-col gap-2 sm:flex-row sm:items-center sm:justify-between">
          <div className="flex items-center gap-2">
            <Inbox className="h-4 w-4 text-sky-400" />
            <h2 className="text-base font-semibold text-white">Message Outbox Statistics</h2>
          </div>
          <Link
            href="/dashboard/front-desk/outbox"
            className="text-xs font-medium text-sky-400 hover:text-sky-300"
          >
            Open Outbox Approval Queue →
          </Link>
        </div>
        <div className="mt-4 grid grid-cols-2 gap-3 sm:grid-cols-5">
          {[
            { label: "Pending Review", value: overview?.messages.pending_review ?? 0, tone: "text-amber-300" },
            { label: "Approved", value: overview?.messages.approved ?? 0, tone: "text-sky-300" },
            { label: "Sent (Logged)", value: overview?.messages.sent ?? 0, tone: "text-emerald-300" },
            { label: "Rejected", value: overview?.messages.rejected ?? 0, tone: "text-rose-300" },
            { label: "Skipped Opt-Out", value: overview?.messages.skipped_opt_out ?? 0, tone: "text-slate-300" },
          ].map((m) => (
            <div key={m.label} className="rounded-xl border border-slate-800/80 bg-slate-950/60 p-3.5">
              <p className="text-xs text-slate-400">{m.label}</p>
              <p className={`mt-1 text-xl font-bold ${m.tone}`}>{m.value}</p>
            </div>
          ))}
        </div>
      </div>

      {/* Background Jobs Panel */}
      <div className="glass-panel mt-6 rounded-2xl p-5">
        <div className="flex items-center justify-between gap-2">
          <div>
            <h2 className="text-base font-semibold text-white">Background Jobs (APScheduler)</h2>
            <p className="text-xs text-slate-400">
              Reminders, auto no-show sweep, waitlist offer expiry, and daily priority preparation.
            </p>
          </div>
        </div>
        <div className="mt-4 grid gap-3 md:grid-cols-2 lg:grid-cols-3">
          {jobs?.jobs.map((job) => (
            <div
              key={job.name}
              className="flex flex-col justify-between rounded-xl border border-slate-800/80 bg-slate-950/60 p-4"
            >
              <div>
                <div className="flex items-center justify-between gap-2">
                  <p className="text-sm font-semibold text-white">{job.label}</p>
                  <Badge
                    variant={
                      job.last_status === "ok"
                        ? "success"
                        : job.last_status === "error"
                          ? "danger"
                          : "neutral"
                    }
                  >
                    {job.last_status}
                  </Badge>
                </div>
                <p className="mt-1 text-[11px] font-medium text-sky-400">{job.schedule}</p>
                <p className="mt-1.5 text-xs text-slate-400">{job.description}</p>
                <p className="mt-2 text-[11px] text-slate-500">
                  Runs: {job.run_count}
                  {job.last_run_at ? ` · Last: ${new Date(job.last_run_at).toLocaleTimeString()}` : ""}
                </p>
                {job.last_result && (
                  <pre className="mt-2 overflow-x-auto rounded-lg bg-slate-900/90 p-2 font-mono text-[10px] text-emerald-300">
                    {JSON.stringify(job.last_result)}
                  </pre>
                )}
              </div>
              <Button
                size="sm"
                variant="secondary"
                className="mt-3 w-full"
                disabled={runningJob === job.name}
                onClick={() => void handleRunJob(job.name)}
              >
                <Play className="h-3 w-3" />
                {runningJob === job.name ? "Running…" : "Run Now"}
              </Button>
            </div>
          ))}
        </div>
      </div>

      {/* Class Breakdown & Offers */}
      <div className="mt-6 grid gap-6 lg:grid-cols-5">
        <div className="glass-panel overflow-hidden rounded-2xl lg:col-span-3">
          <div className="border-b border-slate-800/80 px-5 py-4">
            <h2 className="text-base font-semibold text-white">6-Month Performance by Class Type</h2>
          </div>
          <div className="overflow-x-auto">
            <table className="w-full text-left text-sm">
              <thead className="bg-slate-950/60 text-xs uppercase tracking-wider text-slate-400">
                <tr>
                  <th className="px-5 py-3">Class</th>
                  <th className="px-5 py-3">Total</th>
                  <th className="px-5 py-3">Attended</th>
                  <th className="px-5 py-3">No-Show</th>
                  <th className="px-5 py-3">Joined</th>
                  <th className="px-5 py-3">Show-Up %</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-800/60">
                {data?.class_breakdown.map((row) => (
                  <tr key={row.class_name} className="hover:bg-slate-900/40">
                    <td className="px-5 py-3 font-medium text-white">{row.class_name}</td>
                    <td className="px-5 py-3 text-slate-300">{row.total}</td>
                    <td className="px-5 py-3 text-emerald-300">{row.attended}</td>
                    <td className="px-5 py-3 text-rose-300">{row.no_show}</td>
                    <td className="px-5 py-3 text-sky-300">{row.joined}</td>
                    <td className="px-5 py-3 font-semibold text-white">{row.show_up_rate_pct}%</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>

        <div className="glass-panel rounded-2xl p-5 lg:col-span-2">
          <h2 className="text-base font-semibold text-white">Approved Offers</h2>
          <div className="mt-4 space-y-3">
            {data?.active_offers.map((offer) => (
              <div
                key={offer.id}
                className="rounded-xl border border-slate-800/80 bg-slate-950/60 p-3.5"
              >
                <div className="flex items-center justify-between gap-2">
                  <p className="text-sm font-semibold text-white">{offer.title}</p>
                  <Badge variant={offer.is_active ? "success" : "neutral"}>
                    {offer.is_active ? "Active" : "Expired"}
                  </Badge>
                </div>
                <p className="mt-1 text-xs text-sky-300">{offer.discount_text}</p>
                <p className="mt-1 text-[11px] text-slate-500">Valid until {offer.valid_until}</p>
              </div>
            ))}
          </div>
        </div>
      </div>

      {/* Audit Logs */}
      <div className="glass-panel mt-6 overflow-hidden rounded-2xl">
        <div className="flex items-center gap-2 border-b border-slate-800/80 px-5 py-4">
          <ShieldCheck className="h-4 w-4 text-sky-400" />
          <h2 className="text-base font-semibold text-white">Recent Security &amp; System Audit Logs</h2>
        </div>
        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead className="bg-slate-950/60 uppercase tracking-wider text-slate-400">
              <tr>
                <th className="px-5 py-3">Action</th>
                <th className="px-5 py-3">Actor Role</th>
                <th className="px-5 py-3">Entity</th>
                <th className="px-5 py-3">Timestamp</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-800/60">
              {data?.recent_audit_logs.map((log) => (
                <tr key={log.id} className="hover:bg-slate-900/40">
                  <td className="px-5 py-2.5 font-mono text-sky-300">{log.action}</td>
                  <td className="px-5 py-2.5 capitalize text-slate-300">
                    {log.actor_role.replace("_", " ")}
                  </td>
                  <td className="px-5 py-2.5 text-slate-400">
                    {log.entity_type} {log.entity_id ? `#${log.entity_id}` : ""}
                  </td>
                  <td className="px-5 py-2.5 text-slate-500">
                    {new Date(log.created_at).toLocaleString()}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
    </DashboardShell>
  );
}
