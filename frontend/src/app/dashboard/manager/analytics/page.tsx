"use client";

import { useCallback, useEffect, useState } from "react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  Legend,
  Line,
  LineChart,
  Pie,
  PieChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { AlertCircle, Filter, RefreshCw } from "lucide-react";
import { DashboardShell } from "@/components/dashboard-shell";
import { Button } from "@/components/ui/button";
import { AnalyticsOverviewResponse, fetchAnalyticsOverview } from "@/lib/api";

const PIE_COLORS = ["#34d399", "#f43f5e", "#94a3b8", "#38bdf8"];

const TOOLTIP_STYLE = {
  backgroundColor: "#0d1220",
  border: "1px solid rgba(56, 189, 248, 0.35)",
  borderRadius: "10px",
  color: "#f8fafc",
  fontSize: "12px",
};

export default function ManagerAnalyticsPage() {
  const [data, setData] = useState<AnalyticsOverviewResponse | null>(null);
  const [dateFrom, setDateFrom] = useState("");
  const [dateTo, setDateTo] = useState("");
  const [classSlug, setClassSlug] = useState("");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const loadData = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const res = await fetchAnalyticsOverview({
        date_from: dateFrom || undefined,
        date_to: dateTo || undefined,
        class_slug: classSlug || undefined,
      });
      setData(res);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load analytics.");
    } finally {
      setLoading(false);
    }
  }, [dateFrom, dateTo, classSlug]);

  useEffect(() => {
    void loadData();
  }, [loadData]);

  function resetFilters() {
    setDateFrom("");
    setDateTo("");
    setClassSlug("");
  }

  return (
    <DashboardShell
      allowedRoles={["manager"]}
      title="Interactive Analytics Dashboard"
      subtitle="Live Recharts visualizations powered by real SQL aggregates across bookings, attendance, waitlists, and outcomes."
    >
      {/* Filters */}
      <div className="glass-panel mb-6 flex flex-col gap-3 rounded-2xl p-4 sm:flex-row sm:items-end">
        <div className="flex items-center gap-2 text-xs font-semibold uppercase tracking-wider text-sky-400 sm:pb-2.5">
          <Filter className="h-4 w-4" />
          Filters
        </div>
        <div className="flex-1">
          <label className="mb-1 block text-[11px] text-slate-400">From Date</label>
          <input
            type="date"
            value={dateFrom}
            onChange={(e) => setDateFrom(e.target.value)}
            className="h-9 w-full rounded-lg border border-slate-700 bg-slate-950 px-3 text-xs text-white focus:border-sky-500 focus:outline-none"
          />
        </div>
        <div className="flex-1">
          <label className="mb-1 block text-[11px] text-slate-400">To Date</label>
          <input
            type="date"
            value={dateTo}
            onChange={(e) => setDateTo(e.target.value)}
            className="h-9 w-full rounded-lg border border-slate-700 bg-slate-950 px-3 text-xs text-white focus:border-sky-500 focus:outline-none"
          />
        </div>
        <div className="flex-1">
          <label className="mb-1 block text-[11px] text-slate-400">Trial Class</label>
          <select
            value={classSlug}
            onChange={(e) => setClassSlug(e.target.value)}
            className="h-9 w-full rounded-lg border border-slate-700 bg-slate-950 px-3 text-xs text-white focus:border-sky-500 focus:outline-none"
          >
            <option value="">All Classes</option>
            {data?.available_classes.map((c) => (
              <option key={c.slug} value={c.slug}>
                {c.name}
              </option>
            ))}
          </select>
        </div>
        <div className="flex gap-2">
          <Button size="sm" variant="secondary" onClick={resetFilters}>
            Reset
          </Button>
          <Button size="sm" onClick={() => void loadData()} disabled={loading}>
            <RefreshCw className={`h-3.5 w-3.5 ${loading ? "animate-spin" : ""}`} />
            Refresh
          </Button>
        </div>
      </div>

      {error && (
        <div className="mb-6 flex items-center gap-2 rounded-xl border border-rose-500/30 bg-rose-500/10 p-4 text-sm text-rose-200">
          <AlertCircle className="h-4 w-4 shrink-0" />
          {error}
        </div>
      )}

      {/* Summary KPIs */}
      {data && (
        <div className="mb-6 grid grid-cols-2 gap-3 sm:grid-cols-4 lg:grid-cols-7">
          {[
            { label: "Total Bookings", value: data.summary.total_bookings.toLocaleString() },
            { label: "Attended", value: data.summary.attended.toLocaleString() },
            { label: "No-Shows", value: data.summary.no_shows.toLocaleString() },
            { label: "Cancelled", value: data.summary.cancelled.toLocaleString() },
            { label: "Show-Up Rate", value: `${data.summary.show_up_rate_pct}%` },
            { label: "Conversion", value: `${data.summary.conversion_rate_pct}%` },
            { label: "Waitlist Entries", value: data.summary.waitlist_total },
          ].map((k) => (
            <div key={k.label} className="glass-panel rounded-xl p-3.5">
              <p className="text-[11px] text-slate-400">{k.label}</p>
              <p className="mt-1 text-xl font-bold text-white">{k.value}</p>
            </div>
          ))}
        </div>
      )}

      {loading && !data ? (
        <div className="glass-panel rounded-2xl p-10 text-center text-sm text-slate-400">
          Loading analytics datasets…
        </div>
      ) : data && data.summary.total_bookings === 0 ? (
        <div className="glass-panel rounded-2xl p-10 text-center text-sm text-slate-400">
          No bookings match the selected filters. Try widening the date range or resetting filters.
        </div>
      ) : (
        data && (
          <div className="grid gap-6 lg:grid-cols-2">
            {/* 1. Bookings by Month */}
            <div className="glass-panel rounded-2xl p-5">
              <h2 className="mb-4 text-sm font-semibold text-white">Bookings by Month</h2>
              <div className="h-64 w-full">
                <ResponsiveContainer width="100%" height="100%">
                  <LineChart data={data.bookings_by_month}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
                    <XAxis dataKey="month" stroke="#94a3b8" fontSize={11} />
                    <YAxis stroke="#94a3b8" fontSize={11} />
                    <Tooltip contentStyle={TOOLTIP_STYLE} />
                    <Legend wrapperStyle={{ fontSize: "11px" }} />
                    <Line type="monotone" dataKey="total" name="Total" stroke="#38bdf8" strokeWidth={2} />
                    <Line type="monotone" dataKey="attended" name="Attended" stroke="#34d399" strokeWidth={2} />
                    <Line type="monotone" dataKey="no_show" name="No-Show" stroke="#f43f5e" strokeWidth={2} />
                  </LineChart>
                </ResponsiveContainer>
              </div>
            </div>

            {/* 2. Attendance vs No-Show */}
            <div className="glass-panel rounded-2xl p-5">
              <h2 className="mb-4 text-sm font-semibold text-white">Attendance vs No-Shows</h2>
              <div className="h-64 w-full">
                <ResponsiveContainer width="100%" height="100%">
                  <PieChart>
                    <Pie
                      data={data.attendance_vs_no_show.filter((d) => d.value > 0)}
                      dataKey="value"
                      nameKey="name"
                      cx="50%"
                      cy="50%"
                      outerRadius={88}
                      label
                    >
                      {data.attendance_vs_no_show.map((_, idx) => (
                        <Cell key={idx} fill={PIE_COLORS[idx % PIE_COLORS.length]} />
                      ))}
                    </Pie>
                    <Tooltip contentStyle={TOOLTIP_STYLE} />
                    <Legend wrapperStyle={{ fontSize: "11px" }} />
                  </PieChart>
                </ResponsiveContainer>
              </div>
            </div>

            {/* 3. Show-Up Rate by Class */}
            <div className="glass-panel rounded-2xl p-5">
              <h2 className="mb-4 text-sm font-semibold text-white">Show-Up Rate by Class (%)</h2>
              <div className="h-64 w-full">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={data.show_up_by_class}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
                    <XAxis dataKey="class_name" stroke="#94a3b8" fontSize={10} />
                    <YAxis domain={[0, 100]} stroke="#94a3b8" fontSize={11} />
                    <Tooltip contentStyle={TOOLTIP_STYLE} />
                    <Bar dataKey="show_up_rate_pct" name="Show-Up %" fill="#38bdf8" radius={[6, 6, 0, 0]} />
                  </BarChart>
                </ResponsiveContainer>
              </div>
            </div>

            {/* 4. Trial-to-Member Conversion */}
            <div className="glass-panel rounded-2xl p-5">
              <h2 className="mb-4 text-sm font-semibold text-white">Trial-to-Member Conversion by Class (%)</h2>
              <div className="h-64 w-full">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={data.conversion_by_class}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
                    <XAxis dataKey="class_name" stroke="#94a3b8" fontSize={10} />
                    <YAxis domain={[0, 100]} stroke="#94a3b8" fontSize={11} />
                    <Tooltip contentStyle={TOOLTIP_STYLE} />
                    <Bar dataKey="conversion_rate_pct" name="Conversion %" fill="#34d399" radius={[6, 6, 0, 0]} />
                  </BarChart>
                </ResponsiveContainer>
              </div>
            </div>

            {/* 5. Bookings by Weekday */}
            <div className="glass-panel rounded-2xl p-5">
              <h2 className="mb-4 text-sm font-semibold text-white">Bookings by Weekday</h2>
              <div className="h-64 w-full">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={data.bookings_by_weekday}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
                    <XAxis dataKey="weekday" stroke="#94a3b8" fontSize={11} />
                    <YAxis stroke="#94a3b8" fontSize={11} />
                    <Tooltip contentStyle={TOOLTIP_STYLE} />
                    <Legend wrapperStyle={{ fontSize: "11px" }} />
                    <Bar dataKey="attended" name="Attended" stackId="a" fill="#2563eb" />
                    <Bar dataKey="no_show" name="No-Show" stackId="a" fill="#f43f5e" radius={[6, 6, 0, 0]} />
                  </BarChart>
                </ResponsiveContainer>
              </div>
            </div>

            {/* 6. Bookings by Time of Day */}
            <div className="glass-panel rounded-2xl p-5">
              <h2 className="mb-4 text-sm font-semibold text-white">Bookings by Time of Day</h2>
              <div className="h-64 w-full">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={data.bookings_by_time_of_day}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
                    <XAxis dataKey="bucket" stroke="#94a3b8" fontSize={10} />
                    <YAxis stroke="#94a3b8" fontSize={11} />
                    <Tooltip contentStyle={TOOLTIP_STYLE} />
                    <Bar dataKey="total" name="Bookings" fill="#a78bfa" radius={[6, 6, 0, 0]} />
                  </BarChart>
                </ResponsiveContainer>
              </div>
            </div>

            {/* 7. Lead-Time Show-Up Analysis */}
            <div className="glass-panel rounded-2xl p-5">
              <h2 className="mb-4 text-sm font-semibold text-white">Show-Up Rate by Booking Lead Time (%)</h2>
              <div className="h-64 w-full">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={data.lead_time_analysis}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
                    <XAxis dataKey="bucket" stroke="#94a3b8" fontSize={11} />
                    <YAxis domain={[0, 100]} stroke="#94a3b8" fontSize={11} />
                    <Tooltip contentStyle={TOOLTIP_STYLE} />
                    <Bar dataKey="show_up_rate_pct" name="Show-Up %" fill="#f59e0b" radius={[6, 6, 0, 0]} />
                  </BarChart>
                </ResponsiveContainer>
              </div>
            </div>

            {/* 8. Waitlist Demand */}
            <div className="glass-panel rounded-2xl p-5">
              <h2 className="mb-4 text-sm font-semibold text-white">Waitlist Demand by Class</h2>
              <div className="h-64 w-full">
                {data.waitlist_demand.length === 0 ? (
                  <div className="flex h-full items-center justify-center text-xs text-slate-500">
                    No waitlist entries recorded yet.
                  </div>
                ) : (
                  <ResponsiveContainer width="100%" height="100%">
                    <BarChart data={data.waitlist_demand}>
                      <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
                      <XAxis dataKey="class_name" stroke="#94a3b8" fontSize={10} />
                      <YAxis allowDecimals={false} stroke="#94a3b8" fontSize={11} />
                      <Tooltip contentStyle={TOOLTIP_STYLE} />
                      <Bar dataKey="total" name="Waitlist Total" fill="#0ea5e9" radius={[6, 6, 0, 0]} />
                    </BarChart>
                  </ResponsiveContainer>
                )}
              </div>
            </div>

            {/* 9. Monthly Follow-Up Outcomes */}
            <div className="glass-panel rounded-2xl p-5">
              <h2 className="mb-4 text-sm font-semibold text-white">Monthly Follow-Up Outcomes</h2>
              <div className="h-64 w-full">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={data.monthly_follow_up_outcomes}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
                    <XAxis dataKey="month" stroke="#94a3b8" fontSize={11} />
                    <YAxis stroke="#94a3b8" fontSize={11} />
                    <Tooltip contentStyle={TOOLTIP_STYLE} />
                    <Legend wrapperStyle={{ fontSize: "11px" }} />
                    <Bar dataKey="joined" name="Joined" fill="#34d399" />
                    <Bar dataKey="thinking" name="Thinking" fill="#f59e0b" />
                    <Bar dataKey="not_interested" name="Not Interested" fill="#f43f5e" />
                  </BarChart>
                </ResponsiveContainer>
              </div>
            </div>

            {/* 10. Reasons Visitors Do Not Join */}
            <div className="glass-panel rounded-2xl p-5">
              <h2 className="mb-4 text-sm font-semibold text-white">Reasons Visitors Do Not Join</h2>
              <div className="h-64 w-full">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={data.not_joining_reasons} layout="vertical">
                    <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
                    <XAxis type="number" allowDecimals={false} stroke="#94a3b8" fontSize={11} />
                    <YAxis type="category" dataKey="reason" stroke="#94a3b8" fontSize={11} width={80} />
                    <Tooltip contentStyle={TOOLTIP_STYLE} />
                    <Bar dataKey="count" name="Notes" fill="#f43f5e" radius={[0, 6, 6, 0]} />
                  </BarChart>
                </ResponsiveContainer>
              </div>
            </div>
          </div>
        )
      )}
    </DashboardShell>
  );
}
