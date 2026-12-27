"use client";

import React, { useCallback, useEffect, useState } from "react";
import {
  AlertCircle,
  Calendar,
  Check,
  CheckCircle2,
  Loader2,
  Plus,
  Search,
  Trash2,
  X,
} from "lucide-react";
import { Navbar } from "@/components/Navbar";
import { RoleGuard } from "@/components/RoleGuard";
import { AttendanceStatusBadge, BookingStatusBadge } from "@/components/StatusBadge";
import { apiRequest, ApiError, formatDate, formatTime } from "@/lib/api";
import type {
  AttendanceSummaryRow,
  ClassSchedule,
  GymClass,
  ManagerBooking,
  ManagerOverview,
  TrainerRosterItem,
  TrainerSummary,
} from "@/lib/types";

type Tab = "bookings" | "schedules" | "classes" | "attendance";

function ManagerDashboardContent() {
  const [tab, setTab] = useState<Tab>("bookings");
  const [overview, setOverview] = useState<ManagerOverview | null>(null);
  const [bookings, setBookings] = useState<ManagerBooking[]>([]);
  const [schedules, setSchedules] = useState<ClassSchedule[]>([]);
  const [classes, setClasses] = useState<GymClass[]>([]);
  const [trainers, setTrainers] = useState<TrainerSummary[]>([]);
  const [attendanceRows, setAttendanceRows] = useState<AttendanceSummaryRow[]>([]);
  const [selectedRoster, setSelectedRoster] = useState<{
    row: AttendanceSummaryRow;
    items: TrainerRosterItem[];
  } | null>(null);

  const [search, setSearch] = useState("");
  const [statusFilter, setStatusFilter] = useState("");
  const [classFilter, setClassFilter] = useState("");
  const [dateFilter, setDateFilter] = useState("");

  const [loading, setLoading] = useState(true);
  const [busyKey, setBusyKey] = useState<string | null>(null);
  const [toast, setToast] = useState<{ type: "error" | "success"; text: string } | null>(null);

  const [scheduleError, setScheduleError] = useState<string | null>(null);

  const getLocalDateIso = (offsetDays = 0) => {
    const d = new Date();
    d.setDate(d.getDate() + offsetDays);
    const y = d.getFullYear();
    const m = String(d.getMonth() + 1).padStart(2, "0");
    const day = String(d.getDate()).padStart(2, "0");
    return `${y}-${m}-${day}`;
  };
  const todayIso = getLocalDateIso(0);

  // Schedule create form (default to tomorrow so initial submit is always in the future)
  const [newSchedule, setNewSchedule] = useState({
    class_id: "",
    trainer_id: "",
    schedule_date: getLocalDateIso(1),
    start_time: "09:00",
    end_time: "10:00",
    room: "Main Studio",
    capacity: "12",
  });

  // Class create form
  const [newClass, setNewClass] = useState({
    name: "",
    category: "Strength",
    description: "",
    duration_minutes: "60",
    intensity: "High",
    image_url: "/images/studio-cardio.jpg",
  });

  const showToast = (type: "error" | "success", text: string) => {
    setToast({ type, text });
    setTimeout(() => setToast(null), 5000);
  };

  const loadBookings = useCallback(async () => {
    const params = new URLSearchParams();
    if (search.trim()) params.set("search", search.trim());
    if (statusFilter) params.set("status", statusFilter);
    if (classFilter) params.set("class_id", classFilter);
    if (dateFilter) params.set("schedule_date", dateFilter);
    const qs = params.toString() ? `?${params.toString()}` : "";
    const data = await apiRequest<ManagerBooking[]>(`/manager/bookings${qs}`, { auth: true });
    setBookings(data);
  }, [search, statusFilter, classFilter, dateFilter]);

  const loadAll = useCallback(async () => {
    try {
      const [ov, cls, trs, sched, att] = await Promise.all([
        apiRequest<ManagerOverview>("/manager/overview", { auth: true }),
        apiRequest<GymClass[]>("/manager/classes", { auth: true }),
        apiRequest<TrainerSummary[]>("/manager/trainers", { auth: true }),
        apiRequest<ClassSchedule[]>("/manager/schedules", { auth: true }),
        apiRequest<AttendanceSummaryRow[]>("/manager/attendance", { auth: true }),
      ]);
      setOverview(ov);
      setClasses(cls);
      setTrainers(trs);
      setSchedules(sched);
      setAttendanceRows(att);
      setNewSchedule((prev) => ({
        ...prev,
        class_id: prev.class_id || (cls[0] ? String(cls[0].id) : ""),
        trainer_id: prev.trainer_id || (trs[0] ? String(trs[0].id) : ""),
      }));
      await loadBookings();
    } catch (err) {
      showToast("error", err instanceof ApiError ? err.message : "Failed to load manager data.");
    } finally {
      setLoading(false);
    }
  }, [loadBookings]);

  useEffect(() => {
    void loadAll();
  }, [loadAll]);

  const handleDecision = async (bookingId: number, action: "approve" | "reject") => {
    setBusyKey(`${action}-${bookingId}`);
    try {
      await apiRequest<ManagerBooking>(`/manager/bookings/${bookingId}/${action}`, {
        method: "POST",
        auth: true,
        body: JSON.stringify({ note: null }),
      });
      showToast(
        "success",
        action === "approve" ? "Booking approved and visitor notified." : "Booking rejected and seat released."
      );
      await loadAll();
    } catch (err) {
      showToast("error", err instanceof ApiError ? err.message : "Decision failed.");
    } finally {
      setBusyKey(null);
    }
  };

  const handleCreateSchedule = async (e: React.FormEvent) => {
    e.preventDefault();
    setScheduleError(null);

    if (!newSchedule.class_id || !newSchedule.trainer_id) {
      setScheduleError("Please select both a class and a trainer.");
      return;
    }
    if (!newSchedule.schedule_date) {
      setScheduleError("Please select a future date.");
      return;
    }
    if (newSchedule.end_time <= newSchedule.start_time) {
      setScheduleError("End time must be later than start time.");
      return;
    }
    if (Number(newSchedule.capacity) <= 0 || Number.isNaN(Number(newSchedule.capacity))) {
      setScheduleError("Capacity must be a positive number.");
      return;
    }

    setBusyKey("create-schedule");
    try {
      await apiRequest<ClassSchedule>("/manager/schedules", {
        method: "POST",
        auth: true,
        body: JSON.stringify({
          class_id: Number(newSchedule.class_id),
          trainer_id: Number(newSchedule.trainer_id),
          schedule_date: newSchedule.schedule_date,
          start_time: newSchedule.start_time,
          end_time: newSchedule.end_time,
          room: newSchedule.room.trim(),
          capacity: Number(newSchedule.capacity),
          is_active: true,
        }),
      });
      setScheduleError(null);
      showToast("success", "Class schedule created and published to Upcoming Sessions.");
      await loadAll();
    } catch (err) {
      const msg = err instanceof ApiError ? err.message : "Failed to create schedule.";
      setScheduleError(msg);
      showToast("error", msg);
    } finally {
      setBusyKey(null);
    }
  };

  const handleDeactivateSchedule = async (id: number) => {
    setBusyKey(`del-sched-${id}`);
    try {
      await apiRequest(`/manager/schedules/${id}`, { method: "DELETE", auth: true });
      showToast("success", "Schedule deactivated.");
      await loadAll();
    } catch (err) {
      showToast("error", err instanceof ApiError ? err.message : "Failed to deactivate schedule.");
    } finally {
      setBusyKey(null);
    }
  };

  const handleCreateClass = async (e: React.FormEvent) => {
    e.preventDefault();
    setBusyKey("create-class");
    try {
      await apiRequest<GymClass>("/manager/classes", {
        method: "POST",
        auth: true,
        body: JSON.stringify({
          ...newClass,
          duration_minutes: Number(newClass.duration_minutes),
        }),
      });
      setNewClass({
        name: "",
        category: "Strength",
        description: "",
        duration_minutes: "60",
        intensity: "High",
        image_url: "/images/studio-cardio.jpg",
      });
      showToast("success", "Class created.");
      await loadAll();
    } catch (err) {
      showToast("error", err instanceof ApiError ? err.message : "Failed to create class.");
    } finally {
      setBusyKey(null);
    }
  };

  const handleViewRoster = async (row: AttendanceSummaryRow) => {
    try {
      const items = await apiRequest<TrainerRosterItem[]>(`/manager/attendance/${row.schedule_id}`, {
        auth: true,
      });
      setSelectedRoster({ row, items });
    } catch (err) {
      showToast("error", err instanceof ApiError ? err.message : "Unable to load roster.");
    }
  };

  const statCards = overview
    ? [
        { label: "Total Requests", value: overview.total_bookings, accent: "text-white" },
        { label: "Pending", value: overview.pending_bookings, accent: "text-amber-300" },
        { label: "Approved", value: overview.approved_bookings, accent: "text-emerald-300" },
        { label: "Rejected", value: overview.rejected_bookings, accent: "text-rose-300" },
        { label: "Cancelled", value: overview.cancelled_bookings, accent: "text-slate-300" },
        { label: "Upcoming Classes", value: overview.upcoming_classes, accent: "text-electric-glow" },
        { label: "Marked Present", value: overview.total_present, accent: "text-electric-400" },
        { label: "Marked Absent", value: overview.total_absent, accent: "text-rose-300" },
      ]
    : [];

  return (
    <div className="min-h-screen bg-obsidian-950 text-slate-100">
      <Navbar />

      <main className="mx-auto max-w-7xl px-6 pb-24 pt-28">
        <div className="border-b border-white/10 pb-8">
          <p className="text-[11px] font-medium uppercase tracking-[0.24em] text-electric-400">
            Manager Command
          </p>
          <h1 className="mt-2 font-display text-3xl font-semibold text-white sm:text-4xl">
            Operations Dashboard
          </h1>
          <p className="mt-1 text-sm text-slate-400">
            Live database metrics, booking approvals, class scheduling, and attendance oversight.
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

        {/* Overview Metrics */}
        {overview && (
          <div className="mt-8 grid grid-cols-2 gap-3 sm:grid-cols-4">
            {statCards.map((s) => (
              <div key={s.label} className="glass-subtle rounded-2xl p-4 sm:p-5">
                <p className="text-[10px] font-medium uppercase tracking-[0.18em] text-slate-400">
                  {s.label}
                </p>
                <p className={`mt-2 font-display text-3xl font-semibold ${s.accent}`}>{s.value}</p>
              </div>
            ))}
          </div>
        )}

        {/* Tabs */}
        <div className="mt-8 flex flex-wrap gap-2">
          {(
            [
              { id: "bookings", label: "Bookings & Approvals" },
              { id: "schedules", label: "Schedules" },
              { id: "classes", label: "Classes" },
              { id: "attendance", label: "Attendance" },
            ] as const
          ).map((item) => (
            <button
              key={item.id}
              onClick={() => setTab(item.id)}
              className={`rounded-full px-5 py-2.5 text-xs font-medium uppercase tracking-[0.14em] transition ${
                tab === item.id
                  ? "bg-electric-500 text-white shadow-electric"
                  : "border border-white/10 bg-white/[0.03] text-slate-300 hover:border-white/25 hover:text-white"
              }`}
            >
              {item.label}
            </button>
          ))}
        </div>

        {loading ? (
          <div className="mt-16 flex items-center justify-center gap-3 text-sm text-slate-400">
            <Loader2 className="h-5 w-5 animate-spin text-electric-400" />
            Loading operations data...
          </div>
        ) : (
          <>
            {/* Bookings & Approvals */}
            {tab === "bookings" && (
              <section className="mt-8">
                <form
                  onSubmit={(e) => {
                    e.preventDefault();
                    void loadBookings();
                  }}
                  className="glass-subtle mb-6 grid gap-3 rounded-2xl p-4 sm:grid-cols-2 lg:grid-cols-5"
                >
                  <div className="relative lg:col-span-2">
                    <Search className="pointer-events-none absolute left-3.5 top-3.5 h-4 w-4 text-slate-500" />
                    <input
                      type="text"
                      value={search}
                      onChange={(e) => setSearch(e.target.value)}
                      placeholder="Search code, name, or email..."
                      className="input-luxury pl-10"
                    />
                  </div>
                  <select
                    value={statusFilter}
                    onChange={(e) => setStatusFilter(e.target.value)}
                    className="input-luxury"
                  >
                    <option value="">All Statuses</option>
                    <option value="PENDING">PENDING</option>
                    <option value="APPROVED">APPROVED</option>
                    <option value="REJECTED">REJECTED</option>
                    <option value="CANCELLED">CANCELLED</option>
                  </select>
                  <select
                    value={classFilter}
                    onChange={(e) => setClassFilter(e.target.value)}
                    className="input-luxury"
                  >
                    <option value="">All Classes</option>
                    {classes.map((c) => (
                      <option key={c.id} value={String(c.id)}>
                        {c.name}
                      </option>
                    ))}
                  </select>
                  <div className="flex gap-2">
                    <input
                      type="date"
                      value={dateFilter}
                      onChange={(e) => setDateFilter(e.target.value)}
                      className="input-luxury flex-1"
                    />
                    <button type="submit" className="btn-primary !px-4 !py-2 !text-xs">
                      Filter
                    </button>
                  </div>
                </form>

                {bookings.length === 0 ? (
                  <div className="glass-subtle rounded-2xl border border-dashed border-white/15 p-12 text-center text-sm text-slate-400">
                    No bookings match the current filter.
                  </div>
                ) : (
                  <div className="space-y-4">
                    {bookings.map((b) => (
                      <div key={b.id} className="glass-panel rounded-2xl p-6">
                        <div className="flex flex-col justify-between gap-4 lg:flex-row lg:items-center">
                          <div>
                            <div className="flex flex-wrap items-center gap-3">
                              <span className="font-mono text-base font-semibold tracking-[0.12em] text-electric-glow">
                                {b.booking_code}
                              </span>
                              <BookingStatusBadge status={b.status} />
                              {b.attendance_status && (
                                <AttendanceStatusBadge status={b.attendance_status} />
                              )}
                            </div>
                            <h3 className="mt-2 font-display text-lg font-medium text-white">
                              {b.class_name} ·{" "}
                              <span className="text-slate-300">
                                {formatDate(b.schedule_date)} ({formatTime(b.start_time)} –{" "}
                                {formatTime(b.end_time)})
                              </span>
                            </h3>
                            <p className="mt-1 text-xs text-slate-400">
                              Visitor: <span className="text-slate-200">{b.visitor_name}</span> ·{" "}
                              {b.visitor_email} · {b.visitor_mobile}
                            </p>
                            {b.cancellation_reason && (
                              <p className="mt-1 text-xs text-amber-300/80">
                                Cancellation reason: {b.cancellation_reason}
                              </p>
                            )}
                          </div>

                          {b.status === "PENDING" ? (
                            <div className="flex shrink-0 items-center gap-2.5">
                              <button
                                onClick={() => void handleDecision(b.id, "approve")}
                                disabled={busyKey === `approve-${b.id}`}
                                className="inline-flex items-center gap-1.5 rounded-full bg-emerald-600 px-5 py-2.5 text-xs font-semibold uppercase tracking-wider text-white transition hover:bg-emerald-500 disabled:opacity-50"
                              >
                                <Check className="h-3.5 w-3.5" />
                                Approve
                              </button>
                              <button
                                onClick={() => void handleDecision(b.id, "reject")}
                                disabled={busyKey === `reject-${b.id}`}
                                className="inline-flex items-center gap-1.5 rounded-full border border-rose-500/40 bg-rose-500/15 px-5 py-2.5 text-xs font-semibold uppercase tracking-wider text-rose-200 transition hover:bg-rose-500/25 disabled:opacity-50"
                              >
                                <X className="h-3.5 w-3.5" />
                                Reject
                              </button>
                            </div>
                          ) : (
                            <div className="text-right text-xs text-slate-500">
                              {b.decided_by_name && <p>By {b.decided_by_name}</p>}
                            </div>
                          )}
                        </div>
                      </div>
                    ))}
                  </div>
                )}
              </section>
            )}

            {/* Schedules Tab */}
            {tab === "schedules" && (
              <section className="mt-8 grid gap-8 lg:grid-cols-12">
                <form
                  onSubmit={handleCreateSchedule}
                  className="glass-panel h-fit space-y-4 rounded-2xl p-6 lg:col-span-4"
                >
                  <h2 className="flex items-center gap-2 font-display text-lg font-medium text-white">
                    <Plus className="h-4 w-4 text-electric-400" />
                    Create Schedule
                  </h2>
                  {scheduleError && (
                    <div className="flex items-start gap-2 rounded-xl border border-rose-500/35 bg-rose-500/10 p-3 text-xs leading-relaxed text-rose-200">
                      <AlertCircle className="mt-0.5 h-4 w-4 shrink-0 text-rose-400" />
                      <span>{scheduleError}</span>
                    </div>
                  )}
                  <div>
                    <label className="label-luxury">Class</label>
                    <select
                      required
                      value={newSchedule.class_id}
                      onChange={(e) =>
                        setNewSchedule({ ...newSchedule, class_id: e.target.value })
                      }
                      className="input-luxury"
                    >
                      {classes
                        .filter((c) => c.is_active)
                        .map((c) => (
                          <option key={c.id} value={String(c.id)}>
                            {c.name}
                          </option>
                        ))}
                    </select>
                  </div>
                  <div>
                    <label className="label-luxury">Trainer</label>
                    <select
                      required
                      value={newSchedule.trainer_id}
                      onChange={(e) =>
                        setNewSchedule({ ...newSchedule, trainer_id: e.target.value })
                      }
                      className="input-luxury"
                    >
                      {trainers
                        .filter((t) => t.is_active)
                        .map((t) => (
                          <option key={t.id} value={String(t.id)}>
                            {t.full_name}
                          </option>
                        ))}
                    </select>
                  </div>
                  <div>
                    <label className="label-luxury">Date</label>
                    <input
                      type="date"
                      required
                      min={todayIso}
                      value={newSchedule.schedule_date}
                      onChange={(e) => {
                        setScheduleError(null);
                        setNewSchedule({ ...newSchedule, schedule_date: e.target.value });
                      }}
                      className="input-luxury"
                    />
                  </div>
                  <div className="grid grid-cols-2 gap-3">
                    <div>
                      <label className="label-luxury">Start</label>
                      <input
                        type="time"
                        required
                        value={newSchedule.start_time}
                        onChange={(e) =>
                          setNewSchedule({ ...newSchedule, start_time: e.target.value })
                        }
                        className="input-luxury"
                      />
                    </div>
                    <div>
                      <label className="label-luxury">End</label>
                      <input
                        type="time"
                        required
                        value={newSchedule.end_time}
                        onChange={(e) =>
                          setNewSchedule({ ...newSchedule, end_time: e.target.value })
                        }
                        className="input-luxury"
                      />
                    </div>
                  </div>
                  <div className="grid grid-cols-2 gap-3">
                    <div>
                      <label className="label-luxury">Room</label>
                      <input
                        type="text"
                        required
                        value={newSchedule.room}
                        onChange={(e) =>
                          setNewSchedule({ ...newSchedule, room: e.target.value })
                        }
                        className="input-luxury"
                      />
                    </div>
                    <div>
                      <label className="label-luxury">Capacity</label>
                      <input
                        type="number"
                        min={1}
                        max={200}
                        required
                        value={newSchedule.capacity}
                        onChange={(e) =>
                          setNewSchedule({ ...newSchedule, capacity: e.target.value })
                        }
                        className="input-luxury"
                      />
                    </div>
                  </div>
                  <button
                    type="submit"
                    disabled={busyKey === "create-schedule"}
                    className="btn-primary w-full"
                  >
                    {busyKey === "create-schedule" ? (
                      <Loader2 className="h-4 w-4 animate-spin" />
                    ) : (
                      "Publish Schedule"
                    )}
                  </button>
                </form>

                <div className="space-y-3 lg:col-span-8">
                  {schedules.length === 0 ? (
                    <div className="glass-subtle rounded-2xl border border-dashed border-white/15 p-12 text-center text-sm text-slate-400">
                      <Calendar className="mx-auto mb-3 h-8 w-8 text-slate-500" />
                      No schedules created yet. Use the form on the left to publish a real session.
                    </div>
                  ) : (
                    schedules.map((s) => (
                      <div
                        key={s.id}
                        className="glass-subtle flex flex-wrap items-center justify-between gap-4 rounded-2xl p-5"
                      >
                        <div>
                          <div className="flex items-center gap-2.5">
                            <h3 className="font-display text-lg font-medium text-white">
                              {s.class_name}
                            </h3>
                            <span
                              className={`rounded-full px-2.5 py-0.5 text-[10px] font-semibold uppercase tracking-wider ${
                                s.is_active
                                  ? "bg-emerald-500/15 text-emerald-300"
                                  : "bg-slate-500/20 text-slate-400"
                              }`}
                            >
                              {s.is_active ? "Active" : "Inactive"}
                            </span>
                          </div>
                          <p className="mt-1 text-xs text-slate-400">
                            {formatDate(s.schedule_date)} · {formatTime(s.start_time)} –{" "}
                            {formatTime(s.end_time)} · Coach {s.trainer_name} · {s.room}
                          </p>
                          <p className="mt-1 text-xs text-electric-400">
                            {s.reserved_count} / {s.capacity} reserved
                          </p>
                        </div>
                        {s.is_active && (
                          <button
                            onClick={() => void handleDeactivateSchedule(s.id)}
                            disabled={busyKey === `del-sched-${s.id}`}
                            className="inline-flex items-center gap-1.5 rounded-full border border-rose-500/30 px-3.5 py-1.5 text-xs text-rose-300 hover:bg-rose-500/15"
                          >
                            <Trash2 className="h-3.5 w-3.5" />
                            Deactivate
                          </button>
                        )}
                      </div>
                    ))
                  )}
                </div>
              </section>
            )}

            {/* Classes Tab */}
            {tab === "classes" && (
              <section className="mt-8 grid gap-8 lg:grid-cols-12">
                <form
                  onSubmit={handleCreateClass}
                  className="glass-panel h-fit space-y-4 rounded-2xl p-6 lg:col-span-4"
                >
                  <h2 className="flex items-center gap-2 font-display text-lg font-medium text-white">
                    <Plus className="h-4 w-4 text-electric-400" />
                    Add Class Type
                  </h2>
                  <div>
                    <label className="label-luxury">Class Name</label>
                    <input
                      type="text"
                      required
                      value={newClass.name}
                      onChange={(e) => setNewClass({ ...newClass, name: e.target.value })}
                      placeholder="Kettlebell Lab"
                      className="input-luxury"
                    />
                  </div>
                  <div className="grid grid-cols-2 gap-3">
                    <div>
                      <label className="label-luxury">Category</label>
                      <input
                        type="text"
                        required
                        value={newClass.category}
                        onChange={(e) => setNewClass({ ...newClass, category: e.target.value })}
                        className="input-luxury"
                      />
                    </div>
                    <div>
                      <label className="label-luxury">Duration (min)</label>
                      <input
                        type="number"
                        min={15}
                        max={240}
                        required
                        value={newClass.duration_minutes}
                        onChange={(e) =>
                          setNewClass({ ...newClass, duration_minutes: e.target.value })
                        }
                        className="input-luxury"
                      />
                    </div>
                  </div>
                  <div>
                    <label className="label-luxury">Intensity</label>
                    <select
                      value={newClass.intensity}
                      onChange={(e) => setNewClass({ ...newClass, intensity: e.target.value })}
                      className="input-luxury"
                    >
                      <option value="Low">Low</option>
                      <option value="Moderate">Moderate</option>
                      <option value="High">High</option>
                      <option value="All Levels">All Levels</option>
                      <option value="Custom">Custom</option>
                    </select>
                  </div>
                  <div>
                    <label className="label-luxury">Description</label>
                    <textarea
                      rows={3}
                      value={newClass.description}
                      onChange={(e) =>
                        setNewClass({ ...newClass, description: e.target.value })
                      }
                      className="input-luxury resize-none"
                    />
                  </div>
                  <button
                    type="submit"
                    disabled={busyKey === "create-class"}
                    className="btn-primary w-full"
                  >
                    Create Class
                  </button>
                </form>

                <div className="grid gap-4 sm:grid-cols-2 lg:col-span-8">
                  {classes.map((c) => (
                    <div key={c.id} className="glass-subtle rounded-2xl p-5">
                      <div className="flex items-start justify-between gap-2">
                        <div>
                          <p className="text-[10px] uppercase tracking-[0.2em] text-electric-400">
                            {c.category}
                          </p>
                          <h3 className="mt-1 font-display text-lg font-medium text-white">
                            {c.name}
                          </h3>
                        </div>
                        <span
                          className={`rounded-full px-2.5 py-0.5 text-[10px] font-semibold uppercase ${
                            c.is_active
                              ? "bg-emerald-500/15 text-emerald-300"
                              : "bg-slate-500/20 text-slate-400"
                          }`}
                        >
                          {c.is_active ? "Active" : "Inactive"}
                        </span>
                      </div>
                      <p className="mt-2 text-xs leading-relaxed text-slate-400">
                        {c.description}
                      </p>
                      <p className="mt-3 text-[11px] text-slate-500">
                        {c.duration_minutes} min · {c.intensity}
                      </p>
                    </div>
                  ))}
                </div>
              </section>
            )}

            {/* Attendance Tab */}
            {tab === "attendance" && (
              <section className="mt-8 space-y-4">
                {attendanceRows.length === 0 ? (
                  <div className="glass-subtle rounded-2xl border border-dashed border-white/15 p-12 text-center text-sm text-slate-400">
                    No schedules recorded yet.
                  </div>
                ) : (
                  <div className="overflow-x-auto rounded-2xl border border-white/10">
                    <table className="w-full text-left text-sm">
                      <thead className="bg-obsidian-900 text-[11px] uppercase tracking-[0.16em] text-slate-400">
                        <tr>
                          <th className="px-5 py-3.5">Class</th>
                          <th className="px-5 py-3.5">Trainer</th>
                          <th className="px-5 py-3.5">Date &amp; Time</th>
                          <th className="px-5 py-3.5">Approved</th>
                          <th className="px-5 py-3.5">Present</th>
                          <th className="px-5 py-3.5">Absent</th>
                          <th className="px-5 py-3.5">Action</th>
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-white/[0.06] bg-obsidian-950/60">
                        {attendanceRows.map((row) => (
                          <tr key={row.schedule_id} className="hover:bg-white/[0.02]">
                            <td className="px-5 py-4 font-medium text-white">{row.class_name}</td>
                            <td className="px-5 py-4 text-slate-300">{row.trainer_name}</td>
                            <td className="px-5 py-4 text-xs text-slate-300">
                              {formatDate(row.schedule_date)} · {formatTime(row.start_time)}
                            </td>
                            <td className="px-5 py-4 text-slate-300">{row.approved_count}</td>
                            <td className="px-5 py-4 font-semibold text-electric-glow">
                              {row.present_count}
                            </td>
                            <td className="px-5 py-4 font-semibold text-rose-300">
                              {row.absent_count}
                            </td>
                            <td className="px-5 py-4">
                              <button
                                onClick={() => void handleViewRoster(row)}
                                className="text-xs font-medium text-electric-400 hover:text-electric-glow"
                              >
                                View Roster
                              </button>
                            </td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                )}

                {selectedRoster && (
                  <div className="glass-panel mt-6 rounded-2xl p-6">
                    <div className="mb-4 flex items-center justify-between">
                      <div>
                        <h3 className="font-display text-lg font-medium text-white">
                          {selectedRoster.row.class_name} — Attendance Roster
                        </h3>
                        <p className="text-xs text-slate-400">
                          {formatDate(selectedRoster.row.schedule_date)} · Coach{" "}
                          {selectedRoster.row.trainer_name}
                        </p>
                      </div>
                      <button
                        onClick={() => setSelectedRoster(null)}
                        className="rounded-lg p-1.5 text-slate-400 hover:text-white"
                      >
                        <X className="h-4 w-4" />
                      </button>
                    </div>
                    {selectedRoster.items.length === 0 ? (
                      <p className="text-xs text-slate-400">
                        No approved bookings for this session.
                      </p>
                    ) : (
                      <div className="space-y-2.5">
                        {selectedRoster.items.map((item) => (
                          <div
                            key={item.booking_id}
                            className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-white/[0.07] bg-obsidian-900/60 px-4 py-3"
                          >
                            <div>
                              <span className="font-mono text-xs text-electric-glow">
                                {item.booking_code}
                              </span>
                              <p className="text-sm font-medium text-white">{item.visitor_name}</p>
                            </div>
                            <AttendanceStatusBadge status={item.attendance_status} />
                          </div>
                        ))}
                      </div>
                    )}
                  </div>
                )}
              </section>
            )}
          </>
        )}
      </main>
    </div>
  );
}

export default function ManagerDashboardPage() {
  return (
    <RoleGuard allowedRoles={["MANAGER"]}>
      <ManagerDashboardContent />
    </RoleGuard>
  );
}
