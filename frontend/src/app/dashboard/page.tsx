"use client";

import React, { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import { AnimatePresence, motion } from "framer-motion";
import {
  AlertCircle,
  Bell,
  Calendar,
  CheckCheck,
  CheckCircle2,
  Clock,
  Loader2,
  MapPin,
  Users,
  X,
  XCircle,
} from "lucide-react";
import { Navbar } from "@/components/Navbar";
import { RoleGuard } from "@/components/RoleGuard";
import { AttendanceStatusBadge, BookingStatusBadge } from "@/components/StatusBadge";
import { apiRequest, ApiError, formatDate, formatTime } from "@/lib/api";
import { useAuth } from "@/lib/auth-context";
import type {
  Booking,
  ClassSchedule,
  GymClass,
  NotificationListResponse,
} from "@/lib/types";

type Tab = "browse" | "bookings" | "notifications";

function VisitorDashboardContent() {
  const { user } = useAuth();
  const [tab, setTab] = useState<Tab>("browse");
  const [classes, setClasses] = useState<GymClass[]>([]);
  const [schedules, setSchedules] = useState<ClassSchedule[]>([]);
  const [bookings, setBookings] = useState<Booking[]>([]);
  const [notifications, setNotifications] = useState<NotificationListResponse>({
    unread_count: 0,
    items: [],
  });
  const [classFilter, setClassFilter] = useState<string>("ALL");
  const [loading, setLoading] = useState(true);
  const [busyId, setBusyId] = useState<number | null>(null);
  const [toast, setToast] = useState<{ type: "error" | "success"; text: string } | null>(null);
  const [confirmedBooking, setConfirmedBooking] = useState<Booking | null>(null);
  const [cancelTarget, setCancelTarget] = useState<Booking | null>(null);
  const [cancelReason, setCancelReason] = useState("");

  const showToast = (type: "error" | "success", text: string) => {
    setToast({ type, text });
    setTimeout(() => setToast(null), 5000);
  };

  const loadAll = useCallback(async () => {
    try {
      const [cls, sched, myBookings, notifs] = await Promise.all([
        apiRequest<GymClass[]>("/classes"),
        apiRequest<ClassSchedule[]>("/schedules"),
        apiRequest<Booking[]>("/bookings/my", { auth: true }),
        apiRequest<NotificationListResponse>("/notifications", { auth: true }),
      ]);
      setClasses(cls);
      setSchedules(sched);
      setBookings(myBookings);
      setNotifications(notifs);
    } catch (err) {
      showToast("error", err instanceof ApiError ? err.message : "Failed to load dashboard data.");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void loadAll();
  }, [loadAll]);

  const handleBook = async (scheduleId: number) => {
    setBusyId(scheduleId);
    try {
      const created = await apiRequest<Booking>("/bookings", {
        method: "POST",
        auth: true,
        body: JSON.stringify({ schedule_id: scheduleId }),
      });
      setConfirmedBooking(created);
      await loadAll();
    } catch (err) {
      showToast("error", err instanceof ApiError ? err.message : "Could not submit booking.");
    } finally {
      setBusyId(null);
    }
  };

  const handleConfirmCancel = async () => {
    if (!cancelTarget) return;
    setBusyId(cancelTarget.id);
    try {
      await apiRequest<Booking>(`/bookings/${cancelTarget.id}/cancel`, {
        method: "POST",
        auth: true,
        body: JSON.stringify({ reason: cancelReason.trim() || null }),
      });
      showToast("success", `Booking ${cancelTarget.booking_code} has been cancelled.`);
      setCancelTarget(null);
      setCancelReason("");
      await loadAll();
    } catch (err) {
      showToast("error", err instanceof ApiError ? err.message : "Cancellation failed.");
    } finally {
      setBusyId(null);
    }
  };

  const handleMarkRead = async (id: number) => {
    try {
      await apiRequest(`/notifications/${id}/read`, { method: "POST", auth: true });
      await loadAll();
    } catch {
      // silent
    }
  };

  const handleMarkAllRead = async () => {
    try {
      await apiRequest("/notifications/read-all", { method: "POST", auth: true });
      await loadAll();
    } catch {
      // silent
    }
  };

  const filteredSchedules =
    classFilter === "ALL"
      ? schedules
      : schedules.filter((s) => String(s.class_id) === classFilter);

  const activeBookedScheduleIds = new Set(
    bookings
      .filter((b) => b.status === "PENDING" || b.status === "APPROVED")
      .map((b) => b.schedule_id)
  );

  return (
    <div className="min-h-screen bg-obsidian-950 text-slate-100">
      <Navbar />

      <main className="mx-auto max-w-7xl px-6 pb-24 pt-28">
        {/* Header */}
        <div className="flex flex-col justify-between gap-4 border-b border-white/10 pb-8 md:flex-row md:items-end">
          <div>
            <p className="text-[11px] font-medium uppercase tracking-[0.24em] text-electric-400">
              Visitor Dashboard
            </p>
            <h1 className="mt-2 font-display text-3xl font-semibold text-white sm:text-4xl">
              Welcome, {user?.full_name}
            </h1>
            <p className="mt-1 text-sm text-slate-400">
              Browse live sessions, submit trial requests, and track approval updates.
            </p>
          </div>
          <div className="flex items-center gap-3">
            <button
              onClick={() => setTab("notifications")}
              className="btn-secondary relative !px-4 !py-2.5 !text-xs"
            >
              <Bell className="h-4 w-4 text-electric-400" />
              Notifications
              {notifications.unread_count > 0 && (
                <span className="ml-1 inline-flex h-5 min-w-5 items-center justify-center rounded-full bg-electric-500 px-1.5 text-[10px] font-semibold text-white">
                  {notifications.unread_count}
                </span>
              )}
            </button>
          </div>
        </div>

        {/* Toast */}
        <AnimatePresence>
          {toast && (
            <motion.div
              initial={{ opacity: 0, y: -10 }}
              animate={{ opacity: 1, y: 0 }}
              exit={{ opacity: 0, y: -10 }}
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
            </motion.div>
          )}
        </AnimatePresence>

        {/* Tabs */}
        <div className="mt-8 flex flex-wrap gap-2">
          {(
            [
              { id: "browse", label: "Book a Class" },
              { id: "bookings", label: `My Bookings (${bookings.length})` },
              {
                id: "notifications",
                label: `Notifications (${notifications.unread_count} unread)`,
              },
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
            Loading live data...
          </div>
        ) : (
          <>
            {/* Browse Tab */}
            {tab === "browse" && (
              <section className="mt-8">
                <div className="mb-6 flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
                  <h2 className="font-display text-xl font-medium text-white">
                    Available Class Schedules
                  </h2>
                  <select
                    value={classFilter}
                    onChange={(e) => setClassFilter(e.target.value)}
                    className="input-luxury sm:w-64"
                    aria-label="Filter by class"
                  >
                    <option value="ALL">All Class Types</option>
                    {classes.map((cls) => (
                      <option key={cls.id} value={String(cls.id)}>
                        {cls.name}
                      </option>
                    ))}
                  </select>
                </div>

                {filteredSchedules.length === 0 ? (
                  <div className="glass-subtle rounded-2xl border border-dashed border-white/15 p-14 text-center">
                    <Calendar className="mx-auto mb-3 h-9 w-9 text-slate-500" />
                    <p className="text-sm font-medium text-slate-200">
                      No classes are currently available. Please check again later.
                    </p>
                  </div>
                ) : (
                  <div className="grid gap-5 md:grid-cols-2 lg:grid-cols-3">
                    {filteredSchedules.map((s) => {
                      const alreadyBooked = activeBookedScheduleIds.has(s.id);
                      const isFull = s.available_spots <= 0;
                      return (
                        <article
                          key={s.id}
                          className="glass-subtle flex flex-col overflow-hidden rounded-2xl transition hover:border-electric-400/35"
                        >
                          <div className="relative aspect-[16/9] overflow-hidden">
                            <img
                              src={s.class_image_url || "/images/studio-cardio.jpg"}
                              alt={s.class_name}
                              className="h-full w-full object-cover"
                            />
                            <div className="absolute inset-0 bg-gradient-to-t from-obsidian-950/90 via-transparent to-transparent" />
                            <span
                              className={`absolute right-3 top-3 rounded-full px-3 py-1 text-[10px] font-semibold uppercase tracking-wider backdrop-blur-md ${
                                isFull
                                  ? "bg-rose-500/25 text-rose-200"
                                  : "bg-emerald-500/25 text-emerald-200"
                              }`}
                            >
                              {isFull ? "Full" : `${s.available_spots} spots left`}
                            </span>
                          </div>
                          <div className="flex flex-1 flex-col p-5">
                            <p className="text-[10px] uppercase tracking-[0.2em] text-electric-400">
                              {s.class_category}
                            </p>
                            <h3 className="mt-1 font-display text-xl font-medium text-white">
                              {s.class_name}
                            </h3>
                            <p className="mt-1 text-xs text-slate-400">
                              Coach {s.trainer_name}
                            </p>
                            <p className="mt-3 line-clamp-2 text-xs leading-relaxed text-slate-400">
                              {s.class_description}
                            </p>

                            <div className="mt-4 space-y-1.5 text-xs text-slate-300">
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
                              <p className="flex items-center gap-2">
                                <Users className="h-3.5 w-3.5 text-electric-400" />
                                {s.reserved_count} / {s.capacity} reserved
                              </p>
                            </div>

                            <div className="mt-5 pt-2">
                              {alreadyBooked ? (
                                <button
                                  disabled
                                  className="btn-secondary w-full !py-2.5 !text-xs opacity-70"
                                >
                                  Already Requested
                                </button>
                              ) : (
                                <button
                                  onClick={() => void handleBook(s.id)}
                                  disabled={isFull || busyId === s.id}
                                  className="btn-primary w-full !py-2.5 !text-xs"
                                >
                                  {busyId === s.id ? (
                                    <Loader2 className="h-4 w-4 animate-spin" />
                                  ) : isFull ? (
                                    "Class Full"
                                  ) : (
                                    "Request Trial Booking"
                                  )}
                                </button>
                              )}
                            </div>
                          </div>
                        </article>
                      );
                    })}
                  </div>
                )}
              </section>
            )}

            {/* My Bookings Tab */}
            {tab === "bookings" && (
              <section className="mt-8 space-y-4">
                {bookings.length === 0 ? (
                  <div className="glass-subtle rounded-2xl border border-dashed border-white/15 p-14 text-center">
                    <p className="text-sm text-slate-300">
                      You have not submitted any trial bookings yet.
                    </p>
                    <button onClick={() => setTab("browse")} className="btn-primary mt-5">
                      Browse Classes
                    </button>
                  </div>
                ) : (
                  bookings.map((b) => {
                    const canCancel = b.status === "PENDING" || b.status === "APPROVED";
                    return (
                      <div key={b.id} className="glass-panel rounded-2xl p-6">
                        <div className="flex flex-wrap items-start justify-between gap-4">
                          <div>
                            <div className="flex flex-wrap items-center gap-3">
                              <span className="font-mono text-lg font-semibold tracking-[0.14em] text-electric-glow">
                                {b.booking_code}
                              </span>
                              <BookingStatusBadge status={b.status} />
                              {b.attendance_status && (
                                <AttendanceStatusBadge status={b.attendance_status} />
                              )}
                            </div>
                            <h3 className="mt-2 font-display text-xl font-medium text-white">
                              {b.class_name}
                            </h3>
                            <p className="mt-1 text-xs text-slate-400">
                              Coach {b.trainer_name} · {b.room}
                            </p>
                            <div className="mt-3 flex flex-wrap gap-4 text-xs text-slate-300">
                              <span className="flex items-center gap-1.5">
                                <Calendar className="h-3.5 w-3.5 text-electric-400" />
                                {formatDate(b.schedule_date)}
                              </span>
                              <span className="flex items-center gap-1.5">
                                <Clock className="h-3.5 w-3.5 text-electric-400" />
                                {formatTime(b.start_time)} – {formatTime(b.end_time)}
                              </span>
                            </div>
                          </div>

                          <div className="flex items-center gap-2">
                            <Link
                              href={`/status?code=${encodeURIComponent(b.booking_code)}`}
                              className="btn-secondary !px-4 !py-2 !text-xs"
                            >
                              Status Page
                            </Link>
                            {canCancel && (
                              <button
                                onClick={() => setCancelTarget(b)}
                                className="inline-flex items-center gap-1.5 rounded-full border border-rose-500/35 bg-rose-500/10 px-4 py-2 text-xs font-medium text-rose-300 transition hover:bg-rose-500/20"
                              >
                                <XCircle className="h-3.5 w-3.5" />
                                Cancel
                              </button>
                            )}
                          </div>
                        </div>

                        {b.decision_note && (
                          <p className="mt-4 rounded-xl border border-white/[0.06] bg-obsidian-900/70 px-4 py-2.5 text-xs text-slate-300">
                            Manager note: {b.decision_note}
                          </p>
                        )}
                        {b.cancellation_reason && (
                          <p className="mt-3 rounded-xl border border-white/[0.06] bg-obsidian-900/70 px-4 py-2.5 text-xs text-slate-400">
                            Cancellation reason: {b.cancellation_reason}
                          </p>
                        )}
                      </div>
                    );
                  })
                )}
              </section>
            )}

            {/* Notifications Tab */}
            {tab === "notifications" && (
              <section className="mt-8">
                <div className="mb-5 flex items-center justify-between">
                  <h2 className="font-display text-xl font-medium text-white">
                    In-App Notifications
                  </h2>
                  {notifications.unread_count > 0 && (
                    <button
                      onClick={() => void handleMarkAllRead()}
                      className="inline-flex items-center gap-1.5 text-xs font-medium text-electric-400 transition hover:text-electric-glow"
                    >
                      <CheckCheck className="h-4 w-4" />
                      Mark all read
                    </button>
                  )}
                </div>

                {notifications.items.length === 0 ? (
                  <div className="glass-subtle rounded-2xl border border-dashed border-white/15 p-14 text-center text-sm text-slate-400">
                    No notifications yet.
                  </div>
                ) : (
                  <div className="space-y-3">
                    {notifications.items.map((n) => (
                      <div
                        key={n.id}
                        className={`rounded-2xl border p-5 transition ${
                          n.is_read
                            ? "border-white/[0.07] bg-obsidian-900/40"
                            : "border-electric-400/35 bg-electric-500/[0.08]"
                        }`}
                      >
                        <div className="flex items-start justify-between gap-4">
                          <div>
                            <div className="flex items-center gap-2">
                              {!n.is_read && (
                                <span className="h-2 w-2 rounded-full bg-electric-400" />
                              )}
                              <h3 className="text-sm font-semibold text-white">{n.title}</h3>
                            </div>
                            <p className="mt-1.5 text-xs leading-relaxed text-slate-300">
                              {n.message}
                            </p>
                            <p className="mt-2 text-[11px] text-slate-500">
                              {new Date(n.created_at).toLocaleString()}
                            </p>
                          </div>
                          {!n.is_read && (
                            <button
                              onClick={() => void handleMarkRead(n.id)}
                              className="shrink-0 rounded-full border border-white/15 px-3 py-1 text-[11px] text-slate-300 hover:border-electric-400/50 hover:text-white"
                            >
                              Mark read
                            </button>
                          )}
                        </div>
                      </div>
                    ))}
                  </div>
                )}
              </section>
            )}
          </>
        )}
      </main>

      {/* Booking Confirmation Modal */}
      <AnimatePresence>
        {confirmedBooking && (
          <motion.div
            initial={{ opacity: 0 }}
            animate={{ opacity: 1 }}
            exit={{ opacity: 0 }}
            className="fixed inset-0 z-50 flex items-center justify-center bg-black/75 p-6 backdrop-blur-sm"
          >
            <motion.div
              initial={{ opacity: 0, scale: 0.94, y: 12 }}
              animate={{ opacity: 1, scale: 1, y: 0 }}
              exit={{ opacity: 0, scale: 0.94 }}
              className="glass-panel relative w-full max-w-md rounded-3xl p-8 text-center"
            >
              <button
                onClick={() => setConfirmedBooking(null)}
                className="absolute right-4 top-4 rounded-lg p-1.5 text-slate-400 hover:text-white"
                aria-label="Close"
              >
                <X className="h-4 w-4" />
              </button>
              <CheckCircle2 className="mx-auto mb-3 h-11 w-11 text-electric-400" />
              <h2 className="font-display text-2xl font-semibold text-white">
                Booking Request Submitted
              </h2>
              <p className="mt-2 text-sm text-slate-400">
                Your booking is currently <strong className="text-amber-300">PENDING</strong> manager approval. Save your unique code below.
              </p>

              <div className="my-6 rounded-2xl border border-electric-400/40 bg-electric-500/10 py-5">
                <p className="text-[10px] uppercase tracking-[0.22em] text-electric-glow">
                  Your Booking Code
                </p>
                <p className="mt-1 font-mono text-3xl font-bold tracking-[0.18em] text-white">
                  {confirmedBooking.booking_code}
                </p>
              </div>

              <div className="space-y-1 text-xs text-slate-300">
                <p className="font-medium text-white">{confirmedBooking.class_name}</p>
                <p>
                  {formatDate(confirmedBooking.schedule_date)} ·{" "}
                  {formatTime(confirmedBooking.start_time)} – {formatTime(confirmedBooking.end_time)}
                </p>
              </div>

              <div className="mt-7 flex flex-col gap-2.5 sm:flex-row">
                <Link
                  href={`/status?code=${encodeURIComponent(confirmedBooking.booking_code)}`}
                  className="btn-secondary flex-1 !py-2.5 !text-xs"
                >
                  Track Status
                </Link>
                <button
                  onClick={() => {
                    setConfirmedBooking(null);
                    setTab("bookings");
                  }}
                  className="btn-primary flex-1 !py-2.5 !text-xs"
                >
                  View My Bookings
                </button>
              </div>
            </motion.div>
          </motion.div>
        )}
      </AnimatePresence>

      {/* Cancel Confirmation Modal */}
      <AnimatePresence>
        {cancelTarget && (
          <motion.div
            initial={{ opacity: 0 }}
            animate={{ opacity: 1 }}
            exit={{ opacity: 0 }}
            className="fixed inset-0 z-50 flex items-center justify-center bg-black/75 p-6 backdrop-blur-sm"
          >
            <motion.div
              initial={{ opacity: 0, scale: 0.95 }}
              animate={{ opacity: 1, scale: 1 }}
              exit={{ opacity: 0, scale: 0.95 }}
              className="glass-panel w-full max-w-md rounded-3xl p-7"
            >
              <h2 className="font-display text-xl font-semibold text-white">
                Cancel Booking {cancelTarget.booking_code}
              </h2>
              <p className="mt-2 text-xs text-slate-400">
                {cancelTarget.class_name} on {formatDate(cancelTarget.schedule_date)}. Your reserved spot will be released.
              </p>
              <div className="mt-4">
                <label className="label-luxury">Reason (optional)</label>
                <textarea
                  rows={3}
                  value={cancelReason}
                  onChange={(e) => setCancelReason(e.target.value)}
                  placeholder="Schedule conflict..."
                  className="input-luxury resize-none"
                />
              </div>
              <div className="mt-6 flex justify-end gap-3">
                <button
                  onClick={() => {
                    setCancelTarget(null);
                    setCancelReason("");
                  }}
                  className="btn-secondary !px-5 !py-2 !text-xs"
                >
                  Keep Booking
                </button>
                <button
                  onClick={() => void handleConfirmCancel()}
                  disabled={busyId === cancelTarget.id}
                  className="inline-flex items-center gap-2 rounded-full bg-rose-600 px-5 py-2 text-xs font-medium text-white transition hover:bg-rose-700 disabled:opacity-50"
                >
                  {busyId === cancelTarget.id ? (
                    <Loader2 className="h-3.5 w-3.5 animate-spin" />
                  ) : (
                    "Confirm Cancellation"
                  )}
                </button>
              </div>
            </motion.div>
          </motion.div>
        )}
      </AnimatePresence>
    </div>
  );
}

export default function VisitorDashboardPage() {
  return (
    <RoleGuard allowedRoles={["VISITOR"]}>
      <VisitorDashboardContent />
    </RoleGuard>
  );
}
