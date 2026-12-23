"use client";

import { useCallback, useEffect, useState } from "react";
import {
  AlertCircle,
  CheckCircle2,
  Edit3,
  Inbox,
  RefreshCw,
  Search,
  Send,
  XCircle,
} from "lucide-react";
import { DashboardShell } from "@/components/dashboard-shell";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import {
  ApiError,
  OutboxListResponse,
  OutboxMessageItem,
  approveOutboxMessage,
  editOutboxMessage,
  fetchOutboxMessages,
  markOutboxMessageSent,
  rejectOutboxMessage,
} from "@/lib/api";

const STATUS_OPTIONS = [
  { value: "", label: "All Statuses" },
  { value: "pending_review", label: "Pending Review" },
  { value: "approved", label: "Approved" },
  { value: "sent", label: "Sent" },
  { value: "rejected", label: "Rejected" },
  { value: "skipped_opt_out", label: "Skipped (Opt-Out)" },
];

const TYPE_OPTIONS = [
  { value: "", label: "All Types" },
  { value: "booking_confirmation", label: "Booking Confirmation" },
  { value: "reminder_1_day", label: "Day-Before Reminder" },
  { value: "reminder_3_hours", label: "3-Hour Reminder" },
  { value: "waitlist_offer", label: "Waitlist Offer" },
  { value: "holiday_cancellation", label: "Holiday Cancellation" },
  { value: "post_trial_followup", label: "Post-Trial Follow-Up" },
];

export default function MessageOutboxPage() {
  const [data, setData] = useState<OutboxListResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [statusFilter, setStatusFilter] = useState("");
  const [typeFilter, setTypeFilter] = useState("");
  const [query, setQuery] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  const [editingId, setEditingId] = useState<number | null>(null);
  const [editText, setEditText] = useState("");
  const [busyId, setBusyId] = useState<number | null>(null);

  const loadData = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const res = await fetchOutboxMessages({
        status: statusFilter || undefined,
        message_type: typeFilter || undefined,
        q: query.trim() || undefined,
      });
      setData(res);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load message outbox.");
    } finally {
      setLoading(false);
    }
  }, [statusFilter, typeFilter, query]);

  useEffect(() => {
    void loadData();
  }, [loadData]);

  function startEdit(msg: OutboxMessageItem) {
    setEditingId(msg.id);
    setEditText(msg.approved_body || msg.draft_body);
  }

  async function saveEdit(id: number) {
    setBusyId(id);
    setError(null);
    setNotice(null);
    try {
      await editOutboxMessage(id, editText);
      setEditingId(null);
      setNotice("Message draft updated.");
      await loadData();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Could not save edit.");
    } finally {
      setBusyId(null);
    }
  }

  async function handleApprove(msg: OutboxMessageItem) {
    setBusyId(msg.id);
    setError(null);
    setNotice(null);
    try {
      const override = editingId === msg.id ? editText : undefined;
      await approveOutboxMessage(msg.id, override);
      setEditingId(null);
      setNotice(`Approved message #${msg.id} for ${msg.recipient_name}.`);
      await loadData();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Could not approve message.");
    } finally {
      setBusyId(null);
    }
  }

  async function handleReject(msg: OutboxMessageItem) {
    setBusyId(msg.id);
    setError(null);
    setNotice(null);
    try {
      await rejectOutboxMessage(msg.id);
      setNotice(`Rejected message #${msg.id}.`);
      await loadData();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Could not reject message.");
    } finally {
      setBusyId(null);
    }
  }

  async function handleMarkSent(msg: OutboxMessageItem) {
    setBusyId(msg.id);
    setError(null);
    setNotice(null);
    try {
      await markOutboxMessageSent(msg.id);
      setNotice(`Message #${msg.id} manually logged as SENT.`);
      await loadData();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Could not mark message as sent.");
    } finally {
      setBusyId(null);
    }
  }

  function statusVariant(s: string) {
    if (s === "sent" || s === "logged_sent") return "success";
    if (s === "approved") return "default";
    if (s === "pending_review") return "warning";
    if (s === "rejected") return "danger";
    return "neutral";
  }

  return (
    <DashboardShell
      allowedRoles={["front_desk", "manager"]}
      title="Message Outbox & Approval"
      subtitle="Internal draft preparation, editing, approval, and manual sent logging — no external SMS or WhatsApp delivery."
    >
      {/* Status Summary Cards */}
      <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-5">
        {[
          { label: "Pending Review", value: data?.stats.pending_review ?? "—", filter: "pending_review" },
          { label: "Approved", value: data?.stats.approved ?? "—", filter: "approved" },
          { label: "Sent", value: data?.stats.sent ?? "—", filter: "sent" },
          { label: "Rejected", value: data?.stats.rejected ?? "—", filter: "rejected" },
          { label: "Skipped (Opt-Out)", value: data?.stats.skipped_opt_out ?? "—", filter: "skipped_opt_out" },
        ].map((card) => (
          <button
            key={card.label}
            type="button"
            onClick={() => setStatusFilter(statusFilter === card.filter ? "" : card.filter)}
            className={`glass-panel rounded-xl p-4 text-left transition cursor-pointer ${
              statusFilter === card.filter ? "border-sky-400 bg-sky-500/15" : "hover:border-slate-600"
            }`}
          >
            <p className="text-xs text-slate-400">{card.label}</p>
            <p className="mt-1.5 text-2xl font-bold text-white">{card.value}</p>
          </button>
        ))}
      </div>

      {/* Filters */}
      <div className="mt-6 flex flex-col gap-3 lg:flex-row lg:items-center">
        <div className="relative flex-1">
          <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-500" />
          <input
            type="text"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder="Search visitor name, mobile, or message text…"
            className="h-10 w-full rounded-lg border border-slate-700/80 bg-slate-950/70 pl-10 pr-3 text-sm text-white placeholder:text-slate-500 focus:border-sky-500 focus:outline-none"
          />
        </div>
        <select
          value={statusFilter}
          onChange={(e) => setStatusFilter(e.target.value)}
          className="h-10 rounded-lg border border-slate-700/80 bg-slate-950/70 px-3 text-sm text-white focus:border-sky-500 focus:outline-none"
        >
          {STATUS_OPTIONS.map((o) => (
            <option key={o.value} value={o.value}>
              {o.label}
            </option>
          ))}
        </select>
        <select
          value={typeFilter}
          onChange={(e) => setTypeFilter(e.target.value)}
          className="h-10 rounded-lg border border-slate-700/80 bg-slate-950/70 px-3 text-sm text-white focus:border-sky-500 focus:outline-none"
        >
          {TYPE_OPTIONS.map((o) => (
            <option key={o.value} value={o.value}>
              {o.label}
            </option>
          ))}
        </select>
        <Button size="sm" variant="secondary" onClick={() => void loadData()} disabled={loading}>
          <RefreshCw className={`h-3.5 w-3.5 ${loading ? "animate-spin" : ""}`} />
          Refresh
        </Button>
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

      {/* Messages List */}
      <div className="mt-6 space-y-3">
        {loading && !data ? (
          <div className="glass-panel rounded-2xl p-8 text-center text-sm text-slate-400">
            Loading message outbox…
          </div>
        ) : data && data.messages.length === 0 ? (
          <div className="glass-panel rounded-2xl p-8 text-center text-sm text-slate-400">
            <Inbox className="mx-auto mb-2 h-6 w-6 text-slate-500" />
            No messages match your current filters.
          </div>
        ) : (
          data?.messages.map((msg) => (
            <div key={msg.id} className="glass-panel rounded-2xl p-5">
              <div className="flex flex-col gap-3 sm:flex-row sm:items-start sm:justify-between">
                <div>
                  <div className="flex flex-wrap items-center gap-2">
                    <span className="text-sm font-semibold text-white">{msg.recipient_name}</span>
                    <span className="font-mono text-xs text-slate-400">{msg.recipient_mobile}</span>
                    {msg.booking_code && (
                      <span className="rounded bg-slate-800 px-2 py-0.5 font-mono text-[11px] text-sky-300">
                        {msg.booking_code}
                      </span>
                    )}
                    <Badge variant={statusVariant(msg.status)} className="capitalize">
                      {msg.status.replaceAll("_", " ")}
                    </Badge>
                    <Badge variant="neutral" className="capitalize">
                      {msg.message_type.replaceAll("_", " ")}
                    </Badge>
                  </div>
                  <p className="mt-1 text-[11px] text-slate-500">
                    {msg.class_name ? `${msg.class_name} (${msg.session_date}) · ` : ""}
                    Created {new Date(msg.created_at).toLocaleString()}
                    {msg.approved_at ? ` · Approved ${new Date(msg.approved_at).toLocaleString()}` : ""}
                    {msg.logged_sent_at ? ` · Sent ${new Date(msg.logged_sent_at).toLocaleString()}` : ""}
                  </p>
                </div>

                {/* Action Controls */}
                <div className="flex flex-wrap gap-2">
                  {(msg.status === "pending_review" || msg.status === "approved") &&
                    editingId !== msg.id && (
                      <Button size="sm" variant="secondary" onClick={() => startEdit(msg)}>
                        <Edit3 className="h-3.5 w-3.5" />
                        Edit
                      </Button>
                    )}
                  {msg.status === "pending_review" && (
                    <Button
                      size="sm"
                      disabled={busyId === msg.id}
                      onClick={() => void handleApprove(msg)}
                    >
                      <CheckCircle2 className="h-3.5 w-3.5" />
                      Approve
                    </Button>
                  )}
                  {msg.status === "approved" && (
                    <Button
                      size="sm"
                      disabled={busyId === msg.id}
                      onClick={() => void handleMarkSent(msg)}
                    >
                      <Send className="h-3.5 w-3.5" />
                      Mark Sent
                    </Button>
                  )}
                  {(msg.status === "pending_review" || msg.status === "approved") && (
                    <Button
                      size="sm"
                      variant="ghost"
                      className="text-rose-300 hover:bg-rose-500/15 hover:text-rose-200"
                      disabled={busyId === msg.id}
                      onClick={() => void handleReject(msg)}
                    >
                      <XCircle className="h-3.5 w-3.5" />
                      Reject
                    </Button>
                  )}
                </div>
              </div>

              {editingId === msg.id ? (
                <div className="mt-3 space-y-2.5">
                  <textarea
                    rows={3}
                    value={editText}
                    onChange={(e) => setEditText(e.target.value)}
                    className="w-full rounded-xl border border-sky-500/40 bg-slate-950/90 p-3 text-sm text-white focus:border-sky-400 focus:outline-none"
                  />
                  <div className="flex gap-2">
                    <Button size="sm" onClick={() => void saveEdit(msg.id)} disabled={busyId === msg.id}>
                      Save Draft
                    </Button>
                    <Button size="sm" variant="secondary" onClick={() => setEditingId(null)}>
                      Cancel
                    </Button>
                  </div>
                </div>
              ) : (
                <p className="mt-3 rounded-xl border border-slate-800/70 bg-slate-950/60 p-3.5 text-sm leading-relaxed text-slate-200">
                  {msg.approved_body || msg.draft_body}
                </p>
              )}
            </div>
          ))
        )}
      </div>
    </DashboardShell>
  );
}
