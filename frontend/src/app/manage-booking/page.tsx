"use client";

import Link from "next/link";
import { FormEvent, Suspense, useCallback, useEffect, useState } from "react";
import { useSearchParams } from "next/navigation";
import {
  AlertCircle,
  ArrowLeft,
  CalendarClock,
  CheckCircle2,
  Clock,
  History,
  RefreshCw,
  Search,
  XCircle,
} from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import {
  ApiError,
  BookingDetailResponse,
  SlotSummary,
  acceptWaitlistOffer,
  cancelBookingByCode,
  fetchSlots,
  lookupBookingByCode,
  rescheduleBookingByCode,
} from "@/lib/api";

function ManageBookingInner() {
  const searchParams = useSearchParams();
  const initialCode = searchParams.get("code") || "";

  const [codeInput, setCodeInput] = useState(initialCode);
  const [booking, setBooking] = useState<BookingDetailResponse | null>(null);
  const [loading, setLoading] = useState(false);
  const [actionBusy, setActionBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  const [showReschedule, setShowReschedule] = useState(false);
  const [altSlots, setAltSlots] = useState<SlotSummary[]>([]);
  const [selectedNewSlotId, setSelectedNewSlotId] = useState<number | null>(null);

  const doLookup = useCallback(async (rawCode: string) => {
    const trimmed = rawCode.trim().toUpperCase();
    if (!trimmed) return;
    setLoading(true);
    setError(null);
    setNotice(null);
    setShowReschedule(false);
    try {
      const res = await lookupBookingByCode(trimmed);
      setBooking(res);
    } catch (err) {
      setBooking(null);
      setError(err instanceof ApiError ? err.message : "Booking code not found.");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    if (initialCode) {
      void doLookup(initialCode);
    }
  }, [initialCode, doLookup]);

  async function handleSearch(e: FormEvent) {
    e.preventDefault();
    await doLookup(codeInput);
  }

  async function openReschedule() {
    if (!booking) return;
    setError(null);
    try {
      const list = await fetchSlots({ days_ahead: 14 });
      const available = list.filter((s) => !s.is_full && !s.is_holiday && s.id !== booking.schedule_id);
      setAltSlots(available);
      setSelectedNewSlotId(available[0]?.id ?? null);
      setShowReschedule(true);
    } catch {
      setError("Could not load alternative time slots.");
    }
  }

  async function handleReschedule() {
    if (!booking || !selectedNewSlotId) return;
    setActionBusy(true);
    setError(null);
    setNotice(null);
    try {
      const res = await rescheduleBookingByCode(booking.booking_code, selectedNewSlotId);
      setBooking(res.booking);
      setNotice(res.message);
      setShowReschedule(false);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Could not reschedule booking.");
    } finally {
      setActionBusy(false);
    }
  }

  async function handleCancel() {
    if (!booking) return;
    setActionBusy(true);
    setError(null);
    setNotice(null);
    try {
      const res = await cancelBookingByCode(booking.booking_code);
      setBooking(res.booking);
      setNotice(res.message);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Could not cancel booking.");
    } finally {
      setActionBusy(false);
    }
  }

  async function handleAcceptOffer() {
    if (!booking) return;
    setActionBusy(true);
    setError(null);
    setNotice(null);
    try {
      const res = await acceptWaitlistOffer(booking.booking_code);
      setBooking(res.booking);
      setNotice(res.message);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Could not accept waitlist offer.");
      await doLookup(booking.booking_code);
    } finally {
      setActionBusy(false);
    }
  }

  const statusBadgeVariant =
    booking?.status === "confirmed" || booking?.status === "attended"
      ? "success"
      : booking?.status === "waitlisted"
        ? "warning"
        : booking?.status === "cancelled" || booking?.status === "no_show"
          ? "danger"
          : "default";

  return (
    <div className="grid-backdrop min-h-screen px-4 py-10 sm:px-6">
      <div className="mx-auto max-w-3xl">
        <div className="mb-6 flex items-center justify-between">
          <Link
            href="/"
            className="inline-flex items-center gap-2 text-sm text-slate-400 transition hover:text-white"
          >
            <ArrowLeft className="h-4 w-4" />
            Back to Trial Booking
          </Link>
          <Badge variant="default">No Login Required</Badge>
        </div>

        <div className="glass-panel electric-glow rounded-2xl p-6 sm:p-8">
          <h1 className="text-2xl font-bold text-white">Manage Your Trial Booking</h1>
          <p className="mt-1 text-sm text-slate-400">
            Enter your unique booking code (e.g., <code className="text-sky-300">APX-XXXXXX</code>) to view details, reschedule, cancel, or accept a 30-minute waitlist offer.
          </p>

          <form onSubmit={handleSearch} className="mt-5 flex flex-col gap-3 sm:flex-row">
            <div className="relative flex-1">
              <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-500" />
              <input
                type="text"
                value={codeInput}
                onChange={(e) => setCodeInput(e.target.value.toUpperCase())}
                placeholder="APX-XXXXXX"
                className="h-11 w-full rounded-lg border border-slate-700 bg-slate-950/80 pl-10 pr-3 font-mono text-sm uppercase tracking-wider text-white placeholder:text-slate-500 focus:border-sky-500 focus:outline-none"
                required
              />
            </div>
            <Button type="submit" size="lg" disabled={loading}>
              {loading ? "Looking up…" : "Find Booking"}
            </Button>
          </form>

          {error && (
            <div className="mt-5 flex items-start gap-2.5 rounded-xl border border-rose-500/30 bg-rose-500/10 p-4 text-sm text-rose-200">
              <AlertCircle className="mt-0.5 h-4 w-4 shrink-0" />
              <span>{error}</span>
            </div>
          )}

          {notice && (
            <div className="mt-5 flex items-start gap-2.5 rounded-xl border border-emerald-500/30 bg-emerald-500/10 p-4 text-sm text-emerald-200">
              <CheckCircle2 className="mt-0.5 h-4 w-4 shrink-0" />
              <span>{notice}</span>
            </div>
          )}

          {booking && (
            <div className="mt-6 space-y-6 border-t border-slate-800/80 pt-6">
              {/* Header */}
              <div className="flex flex-col gap-3 sm:flex-row sm:items-start sm:justify-between">
                <div>
                  <div className="flex flex-wrap items-center gap-2">
                    <span className="font-mono text-lg font-bold text-sky-300">
                      {booking.booking_code}
                    </span>
                    <Badge variant={statusBadgeVariant} className="capitalize">
                      {booking.status.replace("_", " ")}
                    </Badge>
                  </div>
                  <h2 className="mt-2 text-xl font-bold text-white">{booking.class_name}</h2>
                  <p className="mt-0.5 flex items-center gap-1.5 text-sm text-slate-300">
                    <CalendarClock className="h-4 w-4 text-sky-400" />
                    {booking.session_date} · {booking.start_time}–{booking.end_time} ·{" "}
                    {booking.trainer_name}
                  </p>
                </div>

                <Button
                  size="sm"
                  variant="ghost"
                  onClick={() => void doLookup(booking.booking_code)}
                >
                  <RefreshCw className="h-3.5 w-3.5" />
                  Refresh
                </Button>
              </div>

              {/* Active 30-Minute Waitlist Offer Callout */}
              {booking.waitlist?.status === "offered" && (
                <div className="rounded-xl border border-sky-400/50 bg-sky-500/15 p-5">
                  <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
                    <div>
                      <p className="flex items-center gap-2 text-sm font-bold text-sky-200">
                        <Clock className="h-4 w-4" />
                        A Spot Is Held for You! (FIFO #{booking.waitlist.position})
                      </p>
                      <p className="mt-1 text-xs text-slate-200">
                        Offer expires at{" "}
                        {booking.waitlist.offer_expires_at
                          ? new Date(booking.waitlist.offer_expires_at).toLocaleString()
                          : "shortly"}
                        . Accept now before it passes to the next person.
                      </p>
                    </div>
                    <Button onClick={() => void handleAcceptOffer()} disabled={actionBusy}>
                      {actionBusy ? "Confirming…" : "Accept Spot Now"}
                    </Button>
                  </div>
                </div>
              )}

              {/* Visitor Summary */}
              <div className="grid gap-3 sm:grid-cols-2">
                <div className="rounded-xl border border-slate-800/80 bg-slate-950/60 p-4 text-sm">
                  <p className="text-xs text-slate-400">Visitor</p>
                  <p className="mt-1 font-medium text-white">{booking.visitor_name}</p>
                  <p className="font-mono text-xs text-slate-400">{booking.mobile_number}</p>
                </div>
                <div className="rounded-xl border border-slate-800/80 bg-slate-950/60 p-4 text-sm">
                  <p className="text-xs text-slate-400">Fitness Goal &amp; Reminders</p>
                  <p className="mt-1 font-medium text-white">{booking.fitness_goal}</p>
                  <p className="text-xs text-slate-400">
                    Age: {booking.age_group} · Reminders:{" "}
                    {booking.opt_in_reminders ? "Opted in" : "Opted out"}
                  </p>
                </div>
              </div>

              {/* Cutoff & Actions */}
              <div className="rounded-xl border border-slate-800 bg-slate-950/40 p-4">
                <p className="text-xs text-slate-400">{booking.modify_cutoff_message}</p>
                <div className="mt-3 flex flex-wrap gap-2.5">
                  {booking.status === "confirmed" && booking.can_modify && (
                    <Button size="sm" variant="secondary" onClick={() => void openReschedule()}>
                      <CalendarClock className="h-3.5 w-3.5" />
                      Reschedule Slot
                    </Button>
                  )}
                  {(booking.status === "confirmed" || booking.status === "waitlisted") &&
                    booking.can_modify && (
                      <Button
                        size="sm"
                        variant="ghost"
                        className="text-rose-300 hover:bg-rose-500/15 hover:text-rose-200"
                        onClick={() => void handleCancel()}
                        disabled={actionBusy}
                      >
                        <XCircle className="h-3.5 w-3.5" />
                        {booking.status === "waitlisted" ? "Leave Waitlist" : "Cancel Booking"}
                      </Button>
                    )}
                </div>

                {showReschedule && (
                  <div className="mt-4 space-y-3 border-t border-slate-800 pt-4">
                    <p className="text-xs font-semibold text-white">Choose a New Time Slot</p>
                    {altSlots.length === 0 ? (
                      <p className="text-xs text-slate-400">No other open slots available right now.</p>
                    ) : (
                      <>
                        <select
                          value={selectedNewSlotId ?? ""}
                          onChange={(e) => setSelectedNewSlotId(Number(e.target.value))}
                          className="h-10 w-full rounded-lg border border-slate-700 bg-slate-950 px-3 text-sm text-white focus:border-sky-500 focus:outline-none"
                        >
                          {altSlots.map((s) => (
                            <option key={s.id} value={s.id}>
                              {s.class_name} — {s.session_date} {s.start_time} ({s.available_places} left)
                            </option>
                          ))}
                        </select>
                        <div className="flex gap-2">
                          <Button size="sm" onClick={() => void handleReschedule()} disabled={actionBusy}>
                            {actionBusy ? "Rescheduling…" : "Confirm Reschedule"}
                          </Button>
                          <Button size="sm" variant="secondary" onClick={() => setShowReschedule(false)}>
                            Cancel
                          </Button>
                        </div>
                      </>
                    )}
                  </div>
                )}
              </div>

              {/* Booking History Timeline */}
              <div>
                <h3 className="flex items-center gap-2 text-sm font-semibold text-white">
                  <History className="h-4 w-4 text-sky-400" />
                  Booking History
                </h3>
                <div className="mt-3 space-y-2">
                  {booking.history.map((h) => (
                    <div
                      key={h.id}
                      className="flex items-start justify-between gap-3 rounded-lg border border-slate-800/70 bg-slate-950/60 px-3.5 py-2.5 text-xs"
                    >
                      <div>
                        <p className="font-medium capitalize text-slate-200">
                          {h.from_status ? `${h.from_status} → ` : ""}
                          {h.to_status.replace("_", " ")}
                        </p>
                        <p className="mt-0.5 text-slate-400">{h.note}</p>
                      </div>
                      <span className="shrink-0 text-[11px] text-slate-500">
                        {new Date(h.created_at).toLocaleString()}
                      </span>
                    </div>
                  ))}
                </div>
              </div>
            </div>
          )}
        </div>
      </div>
    </div>
  );
}

export default function ManageBookingPage() {
  return (
    <Suspense
      fallback={
        <div className="flex min-h-screen items-center justify-center bg-[#06070a] text-sm text-slate-400">
          Loading booking lookup…
        </div>
      }
    >
      <ManageBookingInner />
    </Suspense>
  );
}
