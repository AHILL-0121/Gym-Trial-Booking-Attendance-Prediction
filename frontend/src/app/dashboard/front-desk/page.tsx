"use client";

import Link from "next/link";
import { FormEvent, useCallback, useEffect, useState } from "react";
import {
  AlertCircle,
  CalendarCheck2,
  CheckCircle2,
  Clock,
  Inbox,
  MessageSquareText,
  RefreshCw,
  Search,
  UserCheck,
  Users,
} from "lucide-react";
import { DashboardShell } from "@/components/dashboard-shell";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import {
  ApiError,
  AttendanceTodayResponse,
  FrontDeskDashboardResponse,
  checkInVisitorByCode,
  fetchAttendanceToday,
  fetchFrontDeskDashboard,
} from "@/lib/api";

export default function FrontDeskDashboardPage() {
  const [summary, setSummary] = useState<FrontDeskDashboardResponse | null>(null);
  const [attendance, setAttendance] = useState<AttendanceTodayResponse | null>(null);
  const [scope, setScope] = useState<"today" | "upcoming">("upcoming");
  const [query, setQuery] = useState("");
  const [quickCode, setQuickCode] = useState("");
  const [loading, setLoading] = useState(true);
  const [busyCode, setBusyCode] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  const loadData = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [sum, att] = await Promise.all([
        fetchFrontDeskDashboard(),
        fetchAttendanceToday({ scope, q: query.trim() || undefined }),
      ]);
      setSummary(sum);
      setAttendance(att);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load front desk data.");
    } finally {
      setLoading(false);
    }
  }, [scope, query]);

  useEffect(() => {
    void loadData();
  }, [loadData]);

  async function doCheckIn(code: string) {
    const clean = code.trim().toUpperCase();
    if (!clean) return;
    setBusyCode(clean);
    setError(null);
    setNotice(null);
    try {
      const res = await checkInVisitorByCode(clean);
      setNotice(res.message);
      setQuickCode("");
      await loadData();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Check-in failed.");
    } finally {
      setBusyCode(null);
    }
  }

  async function handleQuickCheckIn(e: FormEvent) {
    e.preventDefault();
    await doCheckIn(quickCode);
  }

  return (
    <DashboardShell
      allowedRoles={["front_desk", "manager"]}
      title="Front Desk Operations"
      subtitle="Live check-ins by booking code, today's bookings, waitlist counts, and message outbox approval queue."
    >
      {/* KPI Cards */}
      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-6">
        {[
          { label: "Today", value: summary?.kpis.today_bookings ?? "—", icon: CalendarCheck2 },
          { label: "Tomorrow", value: summary?.kpis.tomorrow_bookings ?? "—", icon: Clock },
          { label: "Waitlist Active", value: summary?.kpis.waitlist_active ?? "—", icon: Users },
          {
            label: "Pending Outbox",
            value: attendance?.pending_outbox_count ?? summary?.kpis.pending_outbox_messages ?? "—",
            icon: Inbox,
            href: "/dashboard/front-desk/outbox",
          },
          { label: "Thinking Follow-Ups", value: summary?.kpis.open_thinking_followups ?? "—", icon: MessageSquareText },
          { label: "Total Enquiries", value: summary?.kpis.total_enquiries ?? "—", icon: Search },
        ].map((card) => {
          const Icon = card.icon;
          const body = (
            <div className="glass-panel rounded-xl p-4 transition hover:border-sky-500/40">
              <div className="flex items-center justify-between text-xs text-slate-400">
                <span>{card.label}</span>
                <Icon className="h-4 w-4 text-sky-400" />
              </div>
              <p className="mt-2 text-2xl font-bold text-white">{card.value}</p>
            </div>
          );
          return card.href ? (
            <Link key={card.label} href={card.href}>
              {body}
            </Link>
          ) : (
            <div key={card.label}>{body}</div>
          );
        })}
      </div>

      {/* Quick Check-In Bar + Outbox Link */}
      <div className="mt-6 grid gap-4 lg:grid-cols-3">
        <form
          onSubmit={handleQuickCheckIn}
          className="glass-panel electric-glow flex flex-col gap-3 rounded-2xl p-5 sm:flex-row sm:items-center lg:col-span-2"
        >
          <div className="flex-1">
            <label className="mb-1 block text-xs font-medium uppercase tracking-wider text-slate-400">
              Quick Check-In by Booking Code
            </label>
            <input
              type="text"
              value={quickCode}
              onChange={(e) => setQuickCode(e.target.value.toUpperCase())}
              placeholder="Enter APX-XXXXXX"
              className="h-10 w-full rounded-lg border border-slate-700 bg-slate-950/80 px-3 font-mono text-sm uppercase tracking-wider text-white placeholder:text-slate-500 focus:border-sky-500 focus:outline-none"
              required
            />
          </div>
          <Button
            type="submit"
            className="sm:mt-5"
            disabled={busyCode !== null || !quickCode.trim()}
          >
            <UserCheck className="h-4 w-4" />
            {busyCode ? "Checking In…" : "Check In Visitor"}
          </Button>
        </form>

        <Link
          href="/dashboard/front-desk/outbox"
          className="glass-panel flex items-center justify-between rounded-2xl p-5 transition hover:border-sky-400/50"
        >
          <div>
            <p className="text-xs font-medium uppercase tracking-wider text-sky-400">
              Message Outbox
            </p>
            <p className="mt-1 text-lg font-bold text-white">
              {attendance?.pending_outbox_count ?? 0} Pending Review
            </p>
            <p className="mt-0.5 text-xs text-slate-400">Edit, approve, reject &amp; log sent</p>
          </div>
          <Inbox className="h-7 w-7 text-sky-400" />
        </Link>
      </div>

      {error && (
        <div className="mt-4 flex items-center gap-2 rounded-xl border border-rose-500/30 bg-rose-500/10 p-3.5 text-sm text-rose-200">
          <AlertCircle className="h-4 w-4 shrink-0" />
          {error}
        </div>
      )}
      {notice && (
        <div className="mt-4 flex items-center gap-2 rounded-xl border border-emerald-500/30 bg-emerald-500/10 p-3.5 text-sm text-emerald-200">
          <CheckCircle2 className="h-4 w-4 shrink-0" />
          {notice}
        </div>
      )}

      {/* Search & Scope Controls */}
      <div className="mt-6 flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
        <div className="flex flex-1 flex-col gap-3 sm:flex-row sm:items-center">
          <div className="relative max-w-md flex-1">
            <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-500" />
            <input
              type="text"
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              placeholder="Search booking code, mobile, or visitor name…"
              className="h-10 w-full rounded-lg border border-slate-700/80 bg-slate-950/70 pl-10 pr-3 text-sm text-white placeholder:text-slate-500 focus:border-sky-500 focus:outline-none"
            />
          </div>
          <div className="inline-flex rounded-lg border border-slate-800 bg-slate-950/70 p-1">
            {(["today", "upcoming"] as const).map((s) => (
              <button
                key={s}
                type="button"
                onClick={() => setScope(s)}
                className={`rounded-md px-3 py-1.5 text-xs font-medium capitalize transition cursor-pointer ${
                  scope === s ? "bg-sky-500/20 text-sky-200" : "text-slate-400 hover:text-white"
                }`}
              >
                {s}
              </button>
            ))}
          </div>
        </div>
        <Button size="sm" variant="secondary" onClick={() => void loadData()} disabled={loading}>
          <RefreshCw className={`h-3.5 w-3.5 ${loading ? "animate-spin" : ""}`} />
          Refresh
        </Button>
      </div>

      {/* Bookings & Check-In Table */}
      <div className="glass-panel mt-4 overflow-hidden rounded-2xl">
        <div className="overflow-x-auto">
          <table className="w-full text-left text-sm">
            <thead className="bg-slate-950/60 text-xs uppercase tracking-wider text-slate-400">
              <tr>
                <th className="px-5 py-3">Code</th>
                <th className="px-5 py-3">Visitor</th>
                <th className="px-5 py-3">Mobile</th>
                <th className="px-5 py-3">Class &amp; Trainer</th>
                <th className="px-5 py-3">Schedule</th>
                <th className="px-5 py-3">Status</th>
                <th className="px-5 py-3 text-right">Action</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-800/60">
              {!attendance || attendance.bookings.length === 0 ? (
                <tr>
                  <td colSpan={7} className="px-5 py-8 text-center text-sm text-slate-500">
                    {loading ? "Loading live bookings…" : "No bookings found for this view."}
                  </td>
                </tr>
              ) : (
                attendance.bookings.map((b) => (
                  <tr key={b.id} className="transition hover:bg-slate-900/40">
                    <td className="px-5 py-3 font-mono text-xs text-sky-300">{b.booking_code}</td>
                    <td className="px-5 py-3 font-medium text-white">{b.visitor_name}</td>
                    <td className="px-5 py-3 font-mono text-xs text-slate-300">{b.mobile_number}</td>
                    <td className="px-5 py-3">
                      <p className="text-slate-200">{b.class_name}</p>
                      <p className="text-xs text-slate-500">{b.trainer_name}</p>
                    </td>
                    <td className="px-5 py-3 text-xs text-slate-300">
                      {b.session_date} · {b.start_time}
                    </td>
                    <td className="px-5 py-3">
                      <Badge
                        variant={
                          b.status === "checked_in" || b.status === "attended"
                            ? "success"
                            : b.status === "no_show"
                              ? "danger"
                              : b.status === "waitlisted"
                                ? "warning"
                                : "default"
                        }
                        className="capitalize"
                      >
                        {b.status.replace("_", " ")}
                      </Badge>
                    </td>
                    <td className="px-5 py-3 text-right">
                      {b.status === "confirmed" ? (
                        <Button
                          size="sm"
                          disabled={busyCode === b.booking_code}
                          onClick={() => void doCheckIn(b.booking_code)}
                        >
                          {busyCode === b.booking_code ? "…" : "Check In"}
                        </Button>
                      ) : b.status === "checked_in" ? (
                        <span className="text-xs font-medium text-emerald-400">Checked in</span>
                      ) : (
                        <span className="text-xs text-slate-500">—</span>
                      )}
                    </td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>
      </div>
    </DashboardShell>
  );
}
