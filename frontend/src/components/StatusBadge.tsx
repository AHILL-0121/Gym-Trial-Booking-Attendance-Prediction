"use client";

import React from "react";
import type { AttendanceStatus, BookingStatus } from "@/lib/types";

const BOOKING_STYLES: Record<BookingStatus, string> = {
  PENDING: "border-amber-400/35 bg-amber-500/10 text-amber-300",
  APPROVED: "border-emerald-400/35 bg-emerald-500/10 text-emerald-300",
  REJECTED: "border-rose-400/35 bg-rose-500/10 text-rose-300",
  CANCELLED: "border-slate-500/35 bg-slate-500/10 text-slate-300",
};

const ATTENDANCE_STYLES: Record<AttendanceStatus, string> = {
  PRESENT: "border-electric-400/40 bg-electric-500/15 text-electric-glow",
  ABSENT: "border-rose-400/35 bg-rose-500/10 text-rose-300",
};

export function BookingStatusBadge({ status }: { status: BookingStatus }) {
  return (
    <span
      className={`inline-flex items-center rounded-full border px-3 py-1 text-[11px] font-semibold uppercase tracking-[0.14em] ${BOOKING_STYLES[status]}`}
    >
      {status}
    </span>
  );
}

export function AttendanceStatusBadge({ status }: { status: AttendanceStatus | null }) {
  if (!status) {
    return (
      <span className="inline-flex items-center rounded-full border border-white/10 bg-white/[0.03] px-3 py-1 text-[11px] font-medium uppercase tracking-[0.14em] text-slate-400">
        UNMARKED
      </span>
    );
  }
  return (
    <span
      className={`inline-flex items-center rounded-full border px-3 py-1 text-[11px] font-semibold uppercase tracking-[0.14em] ${ATTENDANCE_STYLES[status]}`}
    >
      {status}
    </span>
  );
}
