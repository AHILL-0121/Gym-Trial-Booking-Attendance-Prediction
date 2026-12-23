"use client";

import Link from "next/link";
import { FormEvent, useCallback, useEffect, useState } from "react";
import {
  AlertCircle,
  CalendarClock,
  CheckCircle2,
  Edit3,
  MessageSquarePlus,
  RefreshCw,
  Search,
} from "lucide-react";
import { DashboardShell } from "@/components/dashboard-shell";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import {
  ApiError,
  FollowUpItem,
  OfferItem,
  OutcomeCandidateItem,
  TrialClassInfo,
  createFollowUp,
  fetchFollowUps,
  fetchOffers,
  fetchOutcomeCandidates,
  fetchTrialClasses,
  prepareFollowUpMessage,
  updateFollowUp,
} from "@/lib/api";

export default function FollowUpsPage() {
  const [followUps, setFollowUps] = useState<FollowUpItem[]>([]);
  const [candidates, setCandidates] = useState<OutcomeCandidateItem[]>([]);
  const [validOffers, setValidOffers] = useState<OfferItem[]>([]);
  const [classes, setClasses] = useState<TrialClassInfo[]>([]);

  const [outcomeFilter, setOutcomeFilter] = useState("");
  const [classFilter, setClassFilter] = useState("");
  const [dateFilter, setDateFilter] = useState("");
  const [query, setQuery] = useState("");

  const [bookingCode, setBookingCode] = useState("");
  const [outcome, setOutcome] = useState<"joined" | "thinking" | "not_interested">("thinking");
  const [reason, setReason] = useState("");
  const [followUpDate, setFollowUpDate] = useState("");
  const [notes, setNotes] = useState("");
  const [selectedOfferId, setSelectedOfferId] = useState<string>("");

  const [editingId, setEditingId] = useState<number | null>(null);
  const [editNotes, setEditNotes] = useState("");
  const [editDate, setEditDate] = useState("");

  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  const loadData = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [fu, cand, off, cls] = await Promise.all([
        fetchFollowUps({
          outcome: outcomeFilter || undefined,
          class_slug: classFilter || undefined,
          follow_up_date: dateFilter || undefined,
          q: query.trim() || undefined,
        }),
        fetchOutcomeCandidates(),
        fetchOffers(true),
        fetchTrialClasses(),
      ]);
      setFollowUps(fu);
      setCandidates(cand);
      setValidOffers(off);
      setClasses(cls);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load follow-up records.");
    } finally {
      setLoading(false);
    }
  }, [outcomeFilter, classFilter, dateFilter, query]);

  useEffect(() => {
    void loadData();
  }, [loadData]);

  async function handleRecordOutcome(e: FormEvent) {
    e.preventDefault();
    setError(null);
    setNotice(null);
    setBusy(true);
    try {
      await createFollowUp({
        booking_code: bookingCode.trim().toUpperCase(),
        outcome,
        not_interested_reason: outcome === "not_interested" ? reason : undefined,
        notes,
        next_follow_up_date: followUpDate || undefined,
        offer_id: selectedOfferId ? Number(selectedOfferId) : undefined,
      });
      setNotice(`Recorded '${outcome.replace("_", " ")}' outcome for ${bookingCode.toUpperCase()}.`);
      setBookingCode("");
      setReason("");
      setNotes("");
      setFollowUpDate("");
      setSelectedOfferId("");
      await loadData();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to record outcome.");
    } finally {
      setBusy(false);
    }
  }

  async function handleSaveEdit(id: number) {
    setBusy(true);
    setError(null);
    setNotice(null);
    try {
      await updateFollowUp(id, {
        notes: editNotes,
        next_follow_up_date: editDate || undefined,
      });
      setEditingId(null);
      setNotice("Follow-up updated.");
      await loadData();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to update follow-up.");
    } finally {
      setBusy(false);
    }
  }

  async function handlePrepareMessage(item: FollowUpItem) {
    setBusy(true);
    setError(null);
    setNotice(null);
    try {
      const res = await prepareFollowUpMessage(item.id);
      setNotice(res.message);
      await loadData();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Could not prepare follow-up message.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <DashboardShell
      allowedRoles={["front_desk", "manager"]}
      title="Post-Trial Outcomes & Follow-Ups"
      subtitle="Record trial outcomes, schedule follow-ups, attach active manager-approved offers, and queue drafts in Message Outbox."
    >
      {/* Record Outcome Form */}
      <form onSubmit={handleRecordOutcome} className="glass-panel rounded-2xl p-6">
        <div className="mb-4 flex flex-col gap-1 sm:flex-row sm:items-center sm:justify-between">
          <div>
            <h2 className="text-base font-semibold text-white">Record Trial Outcome</h2>
            <p className="text-xs text-slate-400">
              Only currently active, non-expired manager-approved offers can be attached.
            </p>
          </div>
          <Link
            href="/dashboard/front-desk/outbox"
            className="text-xs font-medium text-sky-400 hover:text-sky-300"
          >
            Review Queued Drafts in Outbox →
          </Link>
        </div>

        <div className="grid gap-3 md:grid-cols-2 lg:grid-cols-4">
          <div>
            <label className="mb-1 block text-xs text-slate-300">Attended Booking Code</label>
            <input
              list="candidate-codes"
              value={bookingCode}
              onChange={(e) => setBookingCode(e.target.value.toUpperCase())}
              placeholder="APX-XXXXXX"
              className="h-10 w-full rounded-lg border border-slate-700 bg-slate-950/90 px-3 font-mono text-sm text-white focus:border-sky-500 focus:outline-none"
              required
            />
            <datalist id="candidate-codes">
              {candidates.map((c) => (
                <option key={c.booking_code} value={c.booking_code}>
                  {c.visitor_name} ({c.class_name})
                </option>
              ))}
            </datalist>
          </div>

          <div>
            <label className="mb-1 block text-xs text-slate-300">Outcome</label>
            <select
              value={outcome}
              onChange={(e) => setOutcome(e.target.value as "joined" | "thinking" | "not_interested")}
              className="h-10 w-full rounded-lg border border-slate-700 bg-slate-950/90 px-3 text-sm text-white focus:border-sky-500 focus:outline-none"
            >
              <option value="thinking">Thinking</option>
              <option value="joined">Joined</option>
              <option value="not_interested">Not Interested</option>
            </select>
          </div>

          <div>
            <label className="mb-1 block text-xs text-slate-300">Next Follow-Up Date</label>
            <input
              type="date"
              value={followUpDate}
              onChange={(e) => setFollowUpDate(e.target.value)}
              className="h-10 w-full rounded-lg border border-slate-700 bg-slate-950/90 px-3 text-sm text-white focus:border-sky-500 focus:outline-none"
            />
          </div>

          <div>
            <label className="mb-1 block text-xs text-slate-300">Active Offer (Optional)</label>
            <select
              value={selectedOfferId}
              onChange={(e) => setSelectedOfferId(e.target.value)}
              className="h-10 w-full rounded-lg border border-slate-700 bg-slate-950/90 px-3 text-sm text-white focus:border-sky-500 focus:outline-none"
            >
              <option value="">No offer attached</option>
              {validOffers.map((o) => (
                <option key={o.id} value={o.id}>
                  {o.title} (until {o.valid_until})
                </option>
              ))}
            </select>
          </div>
        </div>

        {outcome === "not_interested" && (
          <div className="mt-3">
            <label className="mb-1 block text-xs text-slate-300">Reason for Not Joining (Required)</label>
            <input
              type="text"
              value={reason}
              onChange={(e) => setReason(e.target.value)}
              placeholder="e.g., Price, timing clash, distance, crowding, trainer fit"
              className="h-10 w-full rounded-lg border border-slate-700 bg-slate-950/90 px-3 text-sm text-white focus:border-sky-500 focus:outline-none"
              required
            />
          </div>
        )}

        <div className="mt-3 flex flex-col gap-3 sm:flex-row sm:items-end">
          <div className="flex-1">
            <label className="mb-1 block text-xs text-slate-300">Staff Notes</label>
            <input
              type="text"
              value={notes}
              onChange={(e) => setNotes(e.target.value)}
              placeholder="Add conversation notes or preferences…"
              className="h-10 w-full rounded-lg border border-slate-700 bg-slate-950/90 px-3 text-sm text-white focus:border-sky-500 focus:outline-none"
            />
          </div>
          <Button type="submit" disabled={busy}>
            Save Outcome
          </Button>
        </div>
      </form>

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

      {/* Filters */}
      <div className="mt-6 flex flex-col gap-3 lg:flex-row lg:items-center">
        <div className="relative flex-1">
          <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-500" />
          <input
            type="text"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder="Search visitor name, booking code, mobile, or note…"
            className="h-10 w-full rounded-lg border border-slate-700 bg-slate-950/70 pl-10 pr-3 text-sm text-white focus:border-sky-500 focus:outline-none"
          />
        </div>
        <select
          value={outcomeFilter}
          onChange={(e) => setOutcomeFilter(e.target.value)}
          className="h-10 rounded-lg border border-slate-700 bg-slate-950/70 px-3 text-sm text-white focus:border-sky-500 focus:outline-none"
        >
          <option value="">All Outcomes</option>
          <option value="thinking">Thinking</option>
          <option value="joined">Joined</option>
          <option value="not_interested">Not Interested</option>
        </select>
        <select
          value={classFilter}
          onChange={(e) => setClassFilter(e.target.value)}
          className="h-10 rounded-lg border border-slate-700 bg-slate-950/70 px-3 text-sm text-white focus:border-sky-500 focus:outline-none"
        >
          <option value="">All Classes</option>
          {classes.map((c) => (
            <option key={c.slug} value={c.slug}>
              {c.name}
            </option>
          ))}
        </select>
        <input
          type="date"
          value={dateFilter}
          onChange={(e) => setDateFilter(e.target.value)}
          className="h-10 rounded-lg border border-slate-700 bg-slate-950/70 px-3 text-sm text-white focus:border-sky-500 focus:outline-none"
        />
        <Button size="sm" variant="secondary" onClick={() => void loadData()} disabled={loading}>
          <RefreshCw className={`h-3.5 w-3.5 ${loading ? "animate-spin" : ""}`} />
          Refresh
        </Button>
      </div>

      {/* Follow-Up Records */}
      <div className="mt-5 space-y-3">
        {followUps.map((f) => (
          <div key={f.id} className="glass-panel rounded-2xl p-5">
            <div className="flex flex-col gap-3 sm:flex-row sm:items-start sm:justify-between">
              <div>
                <div className="flex flex-wrap items-center gap-2">
                  <span className="font-semibold text-white">{f.visitor_name}</span>
                  <span className="font-mono text-xs text-sky-300">{f.booking_code}</span>
                  <Badge
                    variant={
                      f.outcome === "joined"
                        ? "success"
                        : f.outcome === "thinking"
                          ? "warning"
                          : "danger"
                    }
                    className="capitalize"
                  >
                    {f.outcome.replace("_", " ")}
                  </Badge>
                  {f.not_interested_reason && (
                    <Badge variant="neutral">Reason: {f.not_interested_reason}</Badge>
                  )}
                </div>
                <p className="mt-1 flex flex-wrap items-center gap-2 text-xs text-slate-400">
                  <span>{f.class_name} ({f.session_date})</span>
                  <span>· Goal: {f.fitness_goal}</span>
                  {f.next_follow_up_date && (
                    <span className="inline-flex items-center gap-1 text-sky-300">
                      <CalendarClock className="h-3.5 w-3.5" />
                      Follow up: {f.next_follow_up_date}
                    </span>
                  )}
                </p>
                {f.offer_title && f.offer_is_valid && (
                  <p className="mt-1 text-xs text-emerald-300">
                    Offer: {f.offer_title} — {f.offer_discount_text}
                  </p>
                )}
              </div>

              <div className="flex flex-wrap gap-2">
                {editingId !== f.id && (
                  <Button
                    size="sm"
                    variant="secondary"
                    onClick={() => {
                      setEditingId(f.id);
                      setEditNotes(f.notes);
                      setEditDate(f.next_follow_up_date || "");
                    }}
                  >
                    <Edit3 className="h-3.5 w-3.5" />
                    Edit
                  </Button>
                )}
                <Button
                  size="sm"
                  disabled={busy}
                  onClick={() => void handlePrepareMessage(f)}
                >
                  <MessageSquarePlus className="h-3.5 w-3.5" />
                  Draft to Outbox
                </Button>
              </div>
            </div>

            {editingId === f.id ? (
              <div className="mt-3 grid gap-2 sm:grid-cols-4">
                <input
                  type="text"
                  value={editNotes}
                  onChange={(e) => setEditNotes(e.target.value)}
                  className="h-9 rounded-lg border border-sky-500/40 bg-slate-950 px-3 text-sm text-white sm:col-span-2 focus:outline-none"
                />
                <input
                  type="date"
                  value={editDate}
                  onChange={(e) => setEditDate(e.target.value)}
                  className="h-9 rounded-lg border border-sky-500/40 bg-slate-950 px-3 text-sm text-white focus:outline-none"
                />
                <div className="flex gap-2">
                  <Button size="sm" onClick={() => void handleSaveEdit(f.id)} disabled={busy}>
                    Save
                  </Button>
                  <Button size="sm" variant="secondary" onClick={() => setEditingId(null)}>
                    Cancel
                  </Button>
                </div>
              </div>
            ) : (
              <p className="mt-2.5 text-sm text-slate-300">{f.notes || "No notes recorded."}</p>
            )}
          </div>
        ))}
      </div>
    </DashboardShell>
  );
}
