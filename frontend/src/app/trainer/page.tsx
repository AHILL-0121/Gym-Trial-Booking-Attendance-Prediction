"use client";

import React, { useCallback, useEffect, useState } from "react";
import { AlertCircle, Calendar, Check, CheckCircle2, Clock, Loader2, MapPin, X } from "lucide-react";
import { Navbar } from "@/components/Navbar";
import { RoleGuard } from "@/components/RoleGuard";
import { AttendanceStatusBadge } from "@/components/StatusBadge";
import { apiRequest, ApiError, formatDate, formatTime } from "@/lib/api";
import { useAuth } from "@/lib/auth-context";
import type { AttendanceStatus, ClassSchedule, TrainerScheduleDetail } from "@/lib/types";

function TrainerDashboardContent() {
  const { user } = useAuth();
  const [schedules, setSchedules] = useState<ClassSchedule[]>([]);
  const [selectedId, setSelectedId] = useState<number | null>(null);
  const [detail, setDetail] = useState<TrainerScheduleDetail | null>(null);
  const [loading, setLoading] = useState(true);
  const [loadingDetail, setLoadingDetail] = useState(false);
  const [busyBookingId, setBusyBookingId] = useState<number | null>(null);
  const [toast, setToast] = useState<{ type: "error" | "success"; text: string } | null>(null);

  const showToast = (type: "error" | "success", text: string) => {
    setToast({ type, text });
    setTimeout(() => setToast(null), 4500);
  };

  const loadSchedules = useCallback(async () => {
    try {
      const list = await apiRequest<ClassSchedule[]>("/trainer/schedules", { auth: true });
      setSchedules(list);
      if (list.length > 0 && selectedId === null) {
        setSelectedId(list[0].id);
      }
    } catch (err) {
      showToast("error", err instanceof ApiError ? err.message : "Unable to load classes.");
    } finally {
      setLoading(false);
    }
  }, [selectedId]);

  const loadDetail = useCallback(async (scheduleId: number) => {
    setLoadingDetail(true);
    try {
      const data = await apiRequest<TrainerScheduleDetail>(`/trainer/schedules/${scheduleId}`, {
        auth: true,
      });
      setDetail(data);
    } catch (err) {
      showToast("error", err instanceof ApiError ? err.message : "Unable to load class roster.");
      setDetail(null);
    } finally {
      setLoadingDetail(false);
    }
  }, []);

  useEffect(() => {
    void loadSchedules();
  }, [loadSchedules]);

  useEffect(() => {
    if (selectedId !== null) {
      void loadDetail(selectedId);
    }
  }, [selectedId, loadDetail]);

  const handleMarkAttendance = async (bookingId: number, status: AttendanceStatus) => {
    if (selectedId === null) return;
    setBusyBookingId(bookingId);
    try {
      const updated = await apiRequest<TrainerScheduleDetail>(
        `/trainer/schedules/${selectedId}/attendance`,
        {
          method: "POST",
          auth: true,
          body: JSON.stringify({ booking_id: bookingId, status }),
        }
      );
      setDetail(updated);
      showToast("success", `Attendance marked as ${status}.`);
    } catch (err) {
      showToast("error", err instanceof ApiError ? err.message : "Failed to save attendance.");
    } finally {
      setBusyBookingId(null);
    }
  };

  return (
    <div className="min-h-screen bg-obsidian-950 text-slate-100">
      <Navbar />

      <main className="mx-auto max-w-7xl px-6 pb-24 pt-28">
        <div className="border-b border-white/10 pb-8">
          <p className="text-[11px] font-medium uppercase tracking-[0.24em] text-electric-400">
            Trainer Portal
          </p>
          <h1 className="mt-2 font-display text-3xl font-semibold text-white sm:text-4xl">
            Coach {user?.full_name}
          </h1>
          <p className="mt-1 text-sm text-slate-400">
            View your assigned classes and record attendance for approved trial visitors.
          </p>
        </div>

        {toast && (
          <div
            className={`mt-6 flex items-center gap-2.5 rounded-xl border p-4 text-sm ${
              toast.type === "error"
                ? "border-rose-500/35 bg-rose-500/10 text-rose-200"
                : "border-emerald-500/35 bg-emerald-500/10 text-emerald-200"
            }`}
          >
            {toast.type === "error" ? (
              <AlertCircle className="h-4 w-4 shrink-0" />
            ) : (
              <CheckCircle2 className="h-4 w-4 shrink-0" />
            )}
            <span>{toast.text}</span>
          </div>
        )}

        {loading ? (
          <div className="mt-16 flex items-center justify-center gap-3 text-sm text-slate-400">
            <Loader2 className="h-5 w-5 animate-spin text-electric-400" />
            Loading assigned sessions...
          </div>
        ) : schedules.length === 0 ? (
          <div className="glass-subtle mt-10 rounded-2xl border border-dashed border-white/15 p-14 text-center">
            <Calendar className="mx-auto mb-3 h-9 w-9 text-slate-500" />
            <p className="text-sm text-slate-300">
              No classes have been assigned to you yet.
            </p>
          </div>
        ) : (
          <div className="mt-8 grid gap-8 lg:grid-cols-12">
            {/* Assigned Classes List */}
            <aside className="space-y-3 lg:col-span-4">
              <h2 className="text-xs font-medium uppercase tracking-[0.2em] text-slate-400">
                Assigned Classes ({schedules.length})
              </h2>
              {schedules.map((s) => {
                const active = selectedId === s.id;
                return (
                  <button
                    key={s.id}
                    onClick={() => setSelectedId(s.id)}
                    className={`w-full rounded-2xl border p-5 text-left transition ${
                      active
                        ? "border-electric-400/50 bg-electric-500/10 shadow-electric"
                        : "border-white/10 bg-obsidian-900/50 hover:border-white/25"
                    }`}
                  >
                    <h3 className="font-display text-lg font-medium text-white">{s.class_name}</h3>
                    <div className="mt-2.5 space-y-1 text-xs text-slate-300">
                      <p className="flex items-center gap-2">
                        <Calendar className="h-3.5 w-3.5 text-electric-400" />
                        {formatDate(s.schedule_date)}
                      </p>
                      <p className="flex items-center gap-2">
                        <Clock className="h-3.5 w-3.5 text-electric-400" />
                        {formatTime(s.start_time)} – {formatTime(s.end_time)}
                      </p>
                      <p className="flex items-center gap-2">
                        <MapPin className="h-3.5 w-3.5 text-electric-400" />
                        {s.room}
                      </p>
                    </div>
                  </button>
                );
              })}
            </aside>

            {/* Attendance Roster */}
            <section className="lg:col-span-8">
              {loadingDetail ? (
                <div className="glass-panel flex h-56 items-center justify-center rounded-2xl text-sm text-slate-400">
                  <Loader2 className="mr-2 h-4 w-4 animate-spin text-electric-400" />
                  Loading class roster...
                </div>
              ) : detail ? (
                <div className="glass-panel rounded-2xl p-6 sm:p-8">
                  <div className="flex flex-wrap items-start justify-between gap-4 border-b border-white/10 pb-5">
                    <div>
                      <h2 className="font-display text-2xl font-medium text-white">
                        {detail.schedule.class_name}
                      </h2>
                      <p className="mt-1 text-xs text-slate-400">
                        {formatDate(detail.schedule.schedule_date)} ·{" "}
                        {formatTime(detail.schedule.start_time)} –{" "}
                        {formatTime(detail.schedule.end_time)} · {detail.schedule.room}
                      </p>
                    </div>
                    <div className="flex gap-3 text-center">
                      <div className="rounded-xl border border-white/10 bg-obsidian-900/70 px-3.5 py-2">
                        <p className="text-[10px] uppercase tracking-wider text-slate-400">
                          Present
                        </p>
                        <p className="font-display text-lg font-semibold text-electric-glow">
                          {detail.present_count}
                        </p>
                      </div>
                      <div className="rounded-xl border border-white/10 bg-obsidian-900/70 px-3.5 py-2">
                        <p className="text-[10px] uppercase tracking-wider text-slate-400">
                          Absent
                        </p>
                        <p className="font-display text-lg font-semibold text-rose-300">
                          {detail.absent_count}
                        </p>
                      </div>
                      <div className="rounded-xl border border-white/10 bg-obsidian-900/70 px-3.5 py-2">
                        <p className="text-[10px] uppercase tracking-wider text-slate-400">
                          Unmarked
                        </p>
                        <p className="font-display text-lg font-semibold text-slate-300">
                          {detail.unmarked_count}
                        </p>
                      </div>
                    </div>
                  </div>

                  {detail.roster.length === 0 ? (
                    <div className="py-14 text-center text-sm text-slate-400">
                      No approved visitors are registered for this session yet.
                    </div>
                  ) : (
                    <div className="mt-6 space-y-3">
                      {detail.roster.map((item) => (
                        <div
                          key={item.booking_id}
                          className="flex flex-col justify-between gap-4 rounded-xl border border-white/[0.08] bg-obsidian-900/60 p-4 sm:flex-row sm:items-center"
                        >
                          <div>
                            <div className="flex items-center gap-3">
                              <span className="font-mono text-xs font-semibold tracking-[0.12em] text-electric-glow">
                                {item.booking_code}
                              </span>
                              <AttendanceStatusBadge status={item.attendance_status} />
                            </div>
                            <p className="mt-1 text-base font-medium text-white">
                              {item.visitor_name}
                            </p>
                            {item.marked_at && (
                              <p className="mt-0.5 text-[11px] text-slate-500">
                                Recorded {new Date(item.marked_at).toLocaleString()}
                                {item.marked_by_name ? ` by ${item.marked_by_name}` : ""}
                              </p>
                            )}
                          </div>

                          <div className="flex items-center gap-2">
                            <button
                              onClick={() => void handleMarkAttendance(item.booking_id, "PRESENT")}
                              disabled={busyBookingId === item.booking_id}
                              className={`inline-flex items-center gap-1.5 rounded-full px-4 py-2 text-xs font-semibold uppercase tracking-wider transition ${
                                item.attendance_status === "PRESENT"
                                  ? "bg-electric-500 text-white shadow-electric"
                                  : "border border-electric-400/35 bg-electric-500/10 text-electric-glow hover:bg-electric-500/20"
                              }`}
                            >
                              <Check className="h-3.5 w-3.5" />
                              Present
                            </button>
                            <button
                              onClick={() => void handleMarkAttendance(item.booking_id, "ABSENT")}
                              disabled={busyBookingId === item.booking_id}
                              className={`inline-flex items-center gap-1.5 rounded-full px-4 py-2 text-xs font-semibold uppercase tracking-wider transition ${
                                item.attendance_status === "ABSENT"
                                  ? "bg-rose-600 text-white"
                                  : "border border-rose-500/35 bg-rose-500/10 text-rose-300 hover:bg-rose-500/20"
                              }`}
                            >
                              <X className="h-3.5 w-3.5" />
                              Absent
                            </button>
                          </div>
                        </div>
                      ))}
                    </div>
                  )}
                </div>
              ) : null}
            </section>
          </div>
        )}
      </main>
    </div>
  );
}

export default function TrainerDashboardPage() {
  return (
    <RoleGuard allowedRoles={["TRAINER"]}>
      <TrainerDashboardContent />
    </RoleGuard>
  );
}
