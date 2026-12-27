"use client";

import React, { Suspense, useCallback, useEffect, useState } from "react";
import { useSearchParams } from "next/navigation";
import Link from "next/link";
import { motion } from "framer-motion";
import { AlertCircle, Calendar, Clock, Loader2, Search } from "lucide-react";
import { Navbar } from "@/components/Navbar";
import { BookingStatusBadge } from "@/components/StatusBadge";
import { apiRequest, ApiError, formatDate } from "@/lib/api";
import type { PublicBookingStatus } from "@/lib/types";

function StatusSearchContent() {
  const searchParams = useSearchParams();
  const initialCode = searchParams.get("code") || "";

  const [code, setCode] = useState(initialCode);
  const [result, setResult] = useState<PublicBookingStatus | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);

  const performLookup = useCallback(async (rawCode: string) => {
    const trimmed = rawCode.trim().toUpperCase();
    if (!trimmed) {
      setError("Please enter your booking code.");
      return;
    }
    setLoading(true);
    setError(null);
    setResult(null);
    try {
      const res = await apiRequest<PublicBookingStatus>(
        `/bookings/status/${encodeURIComponent(trimmed)}`
      );
      setResult(res);
    } catch (err) {
      setError(
        err instanceof ApiError ? err.message : "Unable to check booking status right now."
      );
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    if (initialCode) {
      void performLookup(initialCode);
    }
  }, [initialCode, performLookup]);

  return (
    <main className="mx-auto flex min-h-screen max-w-2xl flex-col justify-center px-6 pb-20 pt-28">
      <motion.div
        initial={{ opacity: 0, y: 18 }}
        animate={{ opacity: 1, y: 0 }}
        transition={{ duration: 0.5 }}
        className="text-center"
      >
        <p className="text-[11px] font-medium uppercase tracking-[0.26em] text-electric-400">
          Status Lookup
        </p>
        <h1 className="mt-3 font-display text-3xl font-semibold text-white sm:text-4xl">
          Track Your Booking
        </h1>
        <p className="mt-3 text-sm text-slate-400">
          Enter your unique booking code to view your live trial request status. No personal details are displayed publicly.
        </p>
      </motion.div>

      <motion.form
        initial={{ opacity: 0, y: 18 }}
        animate={{ opacity: 1, y: 0 }}
        transition={{ duration: 0.5, delay: 0.1 }}
        onSubmit={(e) => {
          e.preventDefault();
          void performLookup(code);
        }}
        className="glass-panel mt-8 flex flex-col gap-3 rounded-2xl p-5 sm:flex-row"
      >
        <input
          type="text"
          value={code}
          onChange={(e) => setCode(e.target.value.toUpperCase())}
          placeholder="GYM-8K29P4"
          className="input-luxury font-mono uppercase tracking-[0.18em]"
          aria-label="Booking code"
        />
        <button type="submit" disabled={loading} className="btn-primary shrink-0">
          {loading ? (
            <Loader2 className="h-4 w-4 animate-spin" />
          ) : (
            <Search className="h-4 w-4" />
          )}
          Search
        </button>
      </motion.form>

      {error && (
        <motion.div
          initial={{ opacity: 0, y: 10 }}
          animate={{ opacity: 1, y: 0 }}
          className="mt-6 flex items-center gap-3 rounded-2xl border border-rose-500/30 bg-rose-500/10 p-4 text-sm text-rose-200"
        >
          <AlertCircle className="h-5 w-5 shrink-0 text-rose-400" />
          <span>{error}</span>
        </motion.div>
      )}

      {result && (
        <motion.div
          initial={{ opacity: 0, y: 14 }}
          animate={{ opacity: 1, y: 0 }}
          className="glass-panel mt-6 rounded-2xl p-6 sm:p-8"
        >
          <div className="flex flex-wrap items-center justify-between gap-4 border-b border-white/10 pb-5">
            <div>
              <p className="text-[11px] uppercase tracking-[0.2em] text-slate-400">
                Booking Code
              </p>
              <p className="mt-1 font-mono text-2xl font-semibold tracking-[0.14em] text-white">
                {result.booking_code}
              </p>
            </div>
            <BookingStatusBadge status={result.status} />
          </div>

          <p className="mt-5 text-base font-medium text-slate-100">{result.status_message}</p>

          <div className="mt-6 grid gap-4 rounded-xl border border-white/[0.06] bg-obsidian-900/70 p-4 sm:grid-cols-3">
            <div>
              <p className="text-[10px] uppercase tracking-[0.18em] text-slate-500">Class</p>
              <p className="mt-1 text-sm font-medium text-white">{result.class_name}</p>
            </div>
            <div>
              <p className="flex items-center gap-1.5 text-[10px] uppercase tracking-[0.18em] text-slate-500">
                <Calendar className="h-3 w-3 text-electric-400" />
                Date
              </p>
              <p className="mt-1 text-sm font-medium text-white">
                {formatDate(result.booking_date)}
              </p>
            </div>
            <div>
              <p className="flex items-center gap-1.5 text-[10px] uppercase tracking-[0.18em] text-slate-500">
                <Clock className="h-3 w-3 text-electric-400" />
                Time
              </p>
              <p className="mt-1 text-sm font-medium text-white">{result.booking_time}</p>
            </div>
          </div>

          <div className="mt-6 flex items-center justify-between text-xs text-slate-400">
            <span>Have an account?</span>
            <Link href="/login" className="text-electric-400 transition hover:text-electric-glow">
              Sign in to view full history →
            </Link>
          </div>
        </motion.div>
      )}
    </main>
  );
}

export default function StatusPage() {
  return (
    <div className="min-h-screen bg-obsidian-950 text-slate-100">
      <Navbar />
      <Suspense
        fallback={
          <div className="flex min-h-screen items-center justify-center text-sm text-slate-400">
            Loading status lookup...
          </div>
        }
      >
        <StatusSearchContent />
      </Suspense>
    </div>
  );
}
