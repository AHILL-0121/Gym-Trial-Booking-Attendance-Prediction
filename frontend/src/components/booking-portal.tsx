"use client";

import Link from "next/link";
import { FormEvent, useCallback, useEffect, useState } from "react";
import { z } from "zod";
import {
  AlertCircle,
  CalendarClock,
  Check,
  CheckCircle2,
  Clock,
  Copy,
  RefreshCw,
  User,
  Users,
  X,
} from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import {
  ApiError,
  BookingDetailResponse,
  SlotSummary,
  TrialClassInfo,
  WaitlistJoinResponse,
  createBooking,
  fetchSlots,
  fetchTrialClasses,
  joinWaitlist,
} from "@/lib/api";

const bookingSchema = z.object({
  visitor_name: z.string().trim().min(2, "Please enter your full name."),
  mobile_number: z
    .string()
    .transform((v) => v.replace(/\D/g, ""))
    .refine((v) => v.length === 10 || (v.length === 12 && v.startsWith("91")), {
      message: "Enter a valid 10-digit mobile number.",
    }),
  age_group: z.enum(["18-24", "25-34", "35-44", "45+"]),
  fitness_goal: z.string().trim().min(2, "Tell us your fitness goal."),
  opt_in_reminders: z.boolean(),
});

const AGE_GROUPS = ["18-24", "25-34", "35-44", "45+"] as const;

export function BookingPortal() {
  const [classes, setClasses] = useState<TrialClassInfo[]>([]);
  const [slots, setSlots] = useState<SlotSummary[]>([]);
  const [selectedSlug, setSelectedSlug] = useState<string>("");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const [activeSlot, setActiveSlot] = useState<SlotSummary | null>(null);
  const [visitorName, setVisitorName] = useState("");
  const [mobile, setMobile] = useState("");
  const [ageGroup, setAgeGroup] = useState<(typeof AGE_GROUPS)[number]>("25-34");
  const [goal, setGoal] = useState("");
  const [optIn, setOptIn] = useState(true);
  const [submitting, setSubmitting] = useState(false);
  const [formError, setFormError] = useState<string | null>(null);

  const [confirmedBooking, setConfirmedBooking] = useState<BookingDetailResponse | null>(null);
  const [waitlistReceipt, setWaitlistReceipt] = useState<WaitlistJoinResponse | null>(null);
  const [copied, setCopied] = useState(false);

  const loadData = useCallback(async (slug: string) => {
    setLoading(true);
    setError(null);
    try {
      const [clsList, slotList] = await Promise.all([
        fetchTrialClasses(),
        fetchSlots({ class_slug: slug || undefined, days_ahead: 10 }),
      ]);
      setClasses(clsList);
      setSlots(slotList);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load trial schedules.");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void loadData(selectedSlug);
  }, [selectedSlug, loadData]);

  function openSlot(slot: SlotSummary) {
    setActiveSlot(slot);
    setFormError(null);
    setConfirmedBooking(null);
    setWaitlistReceipt(null);
  }

  function closeModal() {
    setActiveSlot(null);
    setFormError(null);
  }

  async function handleSubmit(e: FormEvent) {
    e.preventDefault();
    if (!activeSlot) return;
    setFormError(null);

    const parsed = bookingSchema.safeParse({
      visitor_name: visitorName,
      mobile_number: mobile,
      age_group: ageGroup,
      fitness_goal: goal,
      opt_in_reminders: optIn,
    });
    if (!parsed.success) {
      setFormError(parsed.error.issues[0]?.message || "Check the booking form fields.");
      return;
    }

    const cleanMobile =
      parsed.data.mobile_number.length === 12
        ? parsed.data.mobile_number.slice(2)
        : parsed.data.mobile_number;

    setSubmitting(true);
    try {
      if (activeSlot.is_full) {
        const res = await joinWaitlist({
          schedule_id: activeSlot.id,
          visitor_name: parsed.data.visitor_name,
          mobile_number: cleanMobile,
          age_group: parsed.data.age_group,
          fitness_goal: parsed.data.fitness_goal,
          opt_in_reminders: parsed.data.opt_in_reminders,
        });
        setWaitlistReceipt(res);
      } else {
        const res = await createBooking({
          schedule_id: activeSlot.id,
          visitor_name: parsed.data.visitor_name,
          mobile_number: cleanMobile,
          age_group: parsed.data.age_group,
          fitness_goal: parsed.data.fitness_goal,
          opt_in_reminders: parsed.data.opt_in_reminders,
        });
        setConfirmedBooking(res.booking);
      }
      setActiveSlot(null);
      setVisitorName("");
      setMobile("");
      setGoal("");
      await loadData(selectedSlug);
    } catch (err) {
      setFormError(
        err instanceof ApiError
          ? err.message
          : "Could not complete your request. Please try again."
      );
      await loadData(selectedSlug);
    } finally {
      setSubmitting(false);
    }
  }

  async function copyCode(code: string) {
    try {
      await navigator.clipboard.writeText(code);
      setCopied(true);
      setTimeout(() => setCopied(false), 1800);
    } catch {
      // ignore clipboard restrictions
    }
  }

  return (
    <div className="space-y-6">
      {/* Confirmation Banner */}
      {confirmedBooking && (
        <div className="glass-panel electric-glow rounded-2xl border-emerald-500/40 bg-emerald-500/10 p-6">
          <div className="flex flex-col gap-4 sm:flex-row sm:items-center sm:justify-between">
            <div className="space-y-1.5">
              <Badge variant="success">
                <CheckCircle2 className="h-3.5 w-3.5" />
                Trial Confirmed
              </Badge>
              <h3 className="text-xl font-bold text-white">
                {confirmedBooking.class_name} — {confirmedBooking.session_date} at{" "}
                {confirmedBooking.start_time}
              </h3>
              <p className="text-sm text-slate-300">
                Trainer: {confirmedBooking.trainer_name} · Reminders:{" "}
                {confirmedBooking.opt_in_reminders ? "Drafted in outbox" : "Opted out"}
              </p>
            </div>
            <div className="flex flex-col items-start gap-2 sm:items-end">
              <div className="flex items-center gap-2 rounded-xl border border-sky-500/40 bg-slate-950/90 px-4 py-2">
                <span className="font-mono text-lg font-bold tracking-wider text-sky-300">
                  {confirmedBooking.booking_code}
                </span>
                <button
                  type="button"
                  onClick={() => void copyCode(confirmedBooking.booking_code)}
                  className="text-slate-400 transition hover:text-white cursor-pointer"
                  aria-label="Copy booking code"
                >
                  {copied ? <Check className="h-4 w-4 text-emerald-400" /> : <Copy className="h-4 w-4" />}
                </button>
              </div>
              <Link
                href={`/manage-booking?code=${encodeURIComponent(confirmedBooking.booking_code)}`}
                className="text-xs font-medium text-sky-300 underline-offset-4 hover:underline"
              >
                Manage, reschedule, or cancel →
              </Link>
            </div>
          </div>
        </div>
      )}

      {/* Waitlist Receipt Banner */}
      {waitlistReceipt && (
        <div className="glass-panel rounded-2xl border-amber-500/40 bg-amber-500/10 p-6">
          <div className="flex flex-col gap-4 sm:flex-row sm:items-center sm:justify-between">
            <div className="space-y-1.5">
              <Badge variant="warning">
                <Clock className="h-3.5 w-3.5" />
                Waitlist Position #{waitlistReceipt.position}
              </Badge>
              <h3 className="text-lg font-bold text-white">
                {waitlistReceipt.class_name} — {waitlistReceipt.session_date} at{" "}
                {waitlistReceipt.start_time}
              </h3>
              <p className="text-sm text-slate-300">
                If a place opens up, we&apos;ll hold it for you for 30 minutes. Track your offer using your code.
              </p>
            </div>
            <div className="flex flex-col items-start gap-2 sm:items-end">
              <span className="rounded-xl border border-amber-500/40 bg-slate-950/90 px-4 py-2 font-mono text-lg font-bold text-amber-300">
                {waitlistReceipt.booking_code}
              </span>
              <Link
                href={`/manage-booking?code=${encodeURIComponent(waitlistReceipt.booking_code)}`}
                className="text-xs font-medium text-amber-200 underline-offset-4 hover:underline"
              >
                Check waitlist status →
              </Link>
            </div>
          </div>
        </div>
      )}

      {/* Filter Bar */}
      <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
        <div className="flex flex-wrap gap-2">
          <button
            type="button"
            onClick={() => setSelectedSlug("")}
            className={`rounded-full border px-3.5 py-1.5 text-xs font-medium transition cursor-pointer ${
              selectedSlug === ""
                ? "border-sky-400 bg-sky-500/20 text-sky-200"
                : "border-slate-700/80 bg-slate-900/60 text-slate-300 hover:border-slate-500"
            }`}
          >
            All Classes
          </button>
          {classes.map((tc) => (
            <button
              key={tc.slug}
              type="button"
              onClick={() => setSelectedSlug(tc.slug)}
              className={`rounded-full border px-3.5 py-1.5 text-xs font-medium transition cursor-pointer ${
                selectedSlug === tc.slug
                  ? "border-sky-400 bg-sky-500/20 text-sky-200"
                  : "border-slate-700/80 bg-slate-900/60 text-slate-300 hover:border-slate-500"
              }`}
            >
              {tc.name}
            </button>
          ))}
        </div>

        <Button
          size="sm"
          variant="secondary"
          onClick={() => void loadData(selectedSlug)}
          disabled={loading}
        >
          <RefreshCw className={`h-3.5 w-3.5 ${loading ? "animate-spin" : ""}`} />
          Refresh Live Spots
        </Button>
      </div>

      {error && (
        <div className="rounded-xl border border-rose-500/30 bg-rose-500/10 p-4 text-sm text-rose-200">
          {error}
        </div>
      )}

      {/* Slots Grid */}
      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
        {loading && slots.length === 0 ? (
          <div className="col-span-full py-12 text-center text-sm text-slate-400">
            Loading live trial slots from database…
          </div>
        ) : slots.length === 0 ? (
          <div className="col-span-full rounded-xl border border-slate-800 bg-slate-950/60 p-8 text-center text-sm text-slate-400">
            No upcoming trial slots available for this filter.
          </div>
        ) : (
          slots.slice(0, 12).map((slot) => {
            const pct = Math.min(100, Math.round((slot.booked_count / slot.max_capacity) * 100));
            return (
              <div
                key={slot.id}
                className="glass-panel flex flex-col justify-between rounded-2xl p-5 transition hover:border-sky-500/40"
              >
                <div>
                  <div className="flex items-start justify-between gap-2">
                    <div>
                      <h3 className="text-base font-semibold text-white">{slot.class_name}</h3>
                      <p className="mt-0.5 flex items-center gap-1.5 text-xs text-slate-400">
                        <User className="h-3.5 w-3.5 text-sky-400" />
                        {slot.trainer_name}
                      </p>
                    </div>
                    {slot.is_holiday ? (
                      <Badge variant="danger">Holiday</Badge>
                    ) : slot.is_full ? (
                      <Badge variant="warning">Full · Waitlist</Badge>
                    ) : (
                      <Badge variant="success">{slot.available_places} left</Badge>
                    )}
                  </div>

                  <div className="mt-4 flex items-center gap-2 text-xs text-slate-300">
                    <CalendarClock className="h-3.5 w-3.5 text-sky-400" />
                    <span>
                      {slot.session_date} · {slot.start_time}–{slot.end_time}
                    </span>
                  </div>

                  {/* Capacity Bar */}
                  <div className="mt-3">
                    <div className="mb-1 flex justify-between text-[11px] text-slate-400">
                      <span className="flex items-center gap-1">
                        <Users className="h-3 w-3" />
                        {slot.booked_count}/{slot.max_capacity} booked
                      </span>
                      {slot.waitlist_count > 0 && (
                        <span className="text-amber-300">{slot.waitlist_count} waiting</span>
                      )}
                    </div>
                    <div className="h-1.5 w-full overflow-hidden rounded-full bg-slate-800">
                      <div
                        className={`h-full rounded-full transition-all ${
                          slot.is_full ? "bg-amber-400" : "bg-gradient-to-r from-blue-500 to-sky-400"
                        }`}
                        style={{ width: `${pct}%` }}
                      />
                    </div>
                  </div>
                </div>

                <Button
                  size="sm"
                  variant={slot.is_full ? "secondary" : "primary"}
                  className="mt-5 w-full"
                  disabled={slot.is_holiday}
                  onClick={() => openSlot(slot)}
                >
                  {slot.is_holiday
                    ? "Closed (Holiday)"
                    : slot.is_full
                      ? "Join Waitlist"
                      : "Book Free Trial"}
                </Button>
              </div>
            );
          })
        )}
      </div>

      {/* Booking / Waitlist Modal */}
      {activeSlot && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/75 p-4 backdrop-blur-sm">
          <div className="glass-panel electric-glow relative w-full max-w-md rounded-2xl p-6">
            <button
              type="button"
              onClick={closeModal}
              className="absolute right-4 top-4 rounded-lg p-1 text-slate-400 hover:bg-slate-800 hover:text-white cursor-pointer"
              aria-label="Close booking dialog"
            >
              <X className="h-5 w-5" />
            </button>

            <Badge variant={activeSlot.is_full ? "warning" : "default"}>
              {activeSlot.is_full ? "Waitlist Registration" : "Free Trial Booking"}
            </Badge>
            <h3 className="mt-3 text-xl font-bold text-white">{activeSlot.class_name}</h3>
            <p className="mt-0.5 text-xs text-slate-400">
              {activeSlot.session_date} · {activeSlot.start_time}–{activeSlot.end_time} ·{" "}
              {activeSlot.trainer_name}
            </p>

            <form onSubmit={handleSubmit} className="mt-5 space-y-3.5">
              {formError && (
                <div className="flex items-start gap-2 rounded-xl border border-rose-500/30 bg-rose-500/10 p-3 text-xs text-rose-200">
                  <AlertCircle className="mt-0.5 h-4 w-4 shrink-0" />
                  <span>{formError}</span>
                </div>
              )}

              <div>
                <label className="mb-1 block text-xs font-medium text-slate-300">Full Name</label>
                <input
                  type="text"
                  value={visitorName}
                  onChange={(e) => setVisitorName(e.target.value)}
                  placeholder="Enter your name"
                  className="h-10 w-full rounded-lg border border-slate-700 bg-slate-950/90 px-3 text-sm text-white placeholder:text-slate-500 focus:border-sky-500 focus:outline-none"
                  required
                />
              </div>

              <div className="grid grid-cols-2 gap-3">
                <div>
                  <label className="mb-1 block text-xs font-medium text-slate-300">
                    10-Digit Mobile
                  </label>
                  <input
                    type="tel"
                    value={mobile}
                    onChange={(e) => setMobile(e.target.value)}
                    placeholder="9876543210"
                    className="h-10 w-full rounded-lg border border-slate-700 bg-slate-950/90 px-3 text-sm text-white placeholder:text-slate-500 focus:border-sky-500 focus:outline-none"
                    required
                  />
                </div>
                <div>
                  <label className="mb-1 block text-xs font-medium text-slate-300">Age Group</label>
                  <select
                    value={ageGroup}
                    onChange={(e) => setAgeGroup(e.target.value as (typeof AGE_GROUPS)[number])}
                    className="h-10 w-full rounded-lg border border-slate-700 bg-slate-950/90 px-3 text-sm text-white focus:border-sky-500 focus:outline-none"
                  >
                    {AGE_GROUPS.map((g) => (
                      <option key={g} value={g}>
                        {g}
                      </option>
                    ))}
                  </select>
                </div>
              </div>

              <div>
                <label className="mb-1 block text-xs font-medium text-slate-300">Fitness Goal</label>
                <input
                  type="text"
                  value={goal}
                  onChange={(e) => setGoal(e.target.value)}
                  placeholder="e.g., Weight loss, muscle gain, flexibility"
                  className="h-10 w-full rounded-lg border border-slate-700 bg-slate-950/90 px-3 text-sm text-white placeholder:text-slate-500 focus:border-sky-500 focus:outline-none"
                  required
                />
              </div>

              <label className="flex cursor-pointer items-start gap-2.5 rounded-lg border border-slate-800 bg-slate-950/60 p-3 text-xs text-slate-300">
                <input
                  type="checkbox"
                  checked={optIn}
                  onChange={(e) => setOptIn(e.target.checked)}
                  className="mt-0.5 h-4 w-4 accent-sky-500"
                />
                <span>
                  I agree to receive trial confirmation and reminder message drafts (logged by front desk; no spam).
                </span>
              </label>

              <div className="flex gap-2.5 pt-2">
                <Button type="button" variant="secondary" className="flex-1" onClick={closeModal}>
                  Cancel
                </Button>
                <Button type="submit" className="flex-1" disabled={submitting}>
                  {submitting
                    ? "Submitting…"
                    : activeSlot.is_full
                      ? "Join Waitlist"
                      : "Confirm Free Trial"}
                </Button>
              </div>
            </form>
          </div>
        </div>
      )}
    </div>
  );
}
