"use client";

import { FormEvent, useCallback, useEffect, useState } from "react";
import {
  AlertCircle,
  BrainCircuit,
  CheckCircle2,
  PhoneCall,
  RefreshCw,
  Sparkles,
  TrendingUp,
} from "lucide-react";
import { useAuth } from "@/components/auth-provider";
import { DashboardShell } from "@/components/dashboard-shell";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import {
  ApiError,
  EnquiryExtractResponse,
  FeedbackAnalysisResponse,
  NoShowMetricsReport,
  PriorityCallsResponse,
  correctFeedbackCategory,
  extractEnquiryText,
  fetchFeedbackAnalysis,
  fetchNoShowMetrics,
  fetchPriorityCalls,
  logPriorityCall,
  trainNoShowModel,
} from "@/lib/api";

const REASON_CATEGORIES = ["price", "timing", "distance", "crowding", "trainer", "other"];

export default function AiInsightsPage() {
  const { user } = useAuth();
  const [metrics, setMetrics] = useState<NoShowMetricsReport | null>(null);
  const [calls, setCalls] = useState<PriorityCallsResponse | null>(null);
  const [feedback, setFeedback] = useState<FeedbackAnalysisResponse | null>(null);

  const [enquiryText, setEnquiryText] = useState(
    "My wife and I want to try Zumba this weekend, mornings only."
  );
  const [extracted, setExtracted] = useState<EnquiryExtractResponse | null>(null);

  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  const loadAll = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [m, c, f] = await Promise.all([
        fetchNoShowMetrics(),
        fetchPriorityCalls(),
        fetchFeedbackAnalysis(),
      ]);
      setMetrics(m);
      setCalls(c);
      setFeedback(f);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load AI/ML insights.");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void loadAll();
  }, [loadAll]);

  async function handleRetrain() {
    setBusy(true);
    setError(null);
    setNotice(null);
    try {
      const rep = await trainNoShowModel();
      setMetrics(rep);
      setNotice("No-show ML model retrained chronologically on months 1–4 and evaluated on months 5–6.");
      await loadAll();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Retraining failed.");
    } finally {
      setBusy(false);
    }
  }

  async function handleExtract(e: FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      const res = await extractEnquiryText(enquiryText);
      setExtracted(res);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Enquiry extraction failed.");
    } finally {
      setBusy(false);
    }
  }

  async function handleLogCall(code: string, result: string) {
    setBusy(true);
    setError(null);
    setNotice(null);
    try {
      await logPriorityCall(code, result);
      setNotice(`Logged call result '${result}' for ${code}.`);
      await loadAll();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to log call.");
    } finally {
      setBusy(false);
    }
  }

  async function handleReclassify(followupId: number, category: string) {
    setBusy(true);
    try {
      await correctFeedbackCategory(followupId, category);
      setNotice(`Updated feedback #${followupId} classification to '${category}'.`);
      await loadAll();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to update classification.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <DashboardShell
      allowedRoles={["front_desk", "manager"]}
      title="AI & ML Insights"
      subtitle="No-show risk model evaluation, priority calling list, EN/TA enquiry extraction, and feedback reason analysis."
    >
      <div className="mb-6 flex flex-wrap items-center justify-between gap-2">
        <Badge variant="default">
          <BrainCircuit className="h-3.5 w-3.5" />
          Local Scikit-Learn &amp; NLP · Zero Paid APIs
        </Badge>
        <div className="flex gap-2">
          {user?.role === "manager" && (
            <Button size="sm" onClick={() => void handleRetrain()} disabled={busy}>
              <Sparkles className="h-3.5 w-3.5" />
              Retrain ML Model
            </Button>
          )}
          <Button size="sm" variant="secondary" onClick={() => void loadAll()} disabled={loading}>
            <RefreshCw className={`h-3.5 w-3.5 ${loading ? "animate-spin" : ""}`} />
            Refresh
          </Button>
        </div>
      </div>

      {error && (
        <div className="mb-4 flex items-center gap-2 rounded-xl border border-rose-500/30 bg-rose-500/10 p-3.5 text-sm text-rose-200">
          <AlertCircle className="h-4 w-4 shrink-0" />
          {error}
        </div>
      )}
      {notice && (
        <div className="mb-4 flex items-center gap-2 rounded-xl border border-emerald-500/30 bg-emerald-500/10 p-3.5 text-sm text-emerald-200">
          <CheckCircle2 className="h-4 w-4 shrink-0" />
          {notice}
        </div>
      )}

      {/* FEATURE 3: NO-SHOW ML MODEL EVALUATION VS BASELINE */}
      {metrics && (
        <div className="glass-panel rounded-2xl p-6">
          <div className="flex flex-col gap-2 sm:flex-row sm:items-center sm:justify-between">
            <div>
              <h2 className="flex items-center gap-2 text-base font-semibold text-white">
                <TrendingUp className="h-4 w-4 text-sky-400" />
                No-Show Prediction Model vs Baseline
              </h2>
              <p className="text-xs text-slate-400">
                {metrics.split_strategy} · Train: {metrics.train_period.rows} rows ({metrics.train_period.start} → {metrics.train_period.end}) · Test: {metrics.test_period.rows} rows ({metrics.test_period.start} → {metrics.test_period.end})
              </p>
            </div>
            <div className="flex flex-wrap gap-1.5">
              <Badge variant={metrics.acceptance_checks.high_risk_recall_target_60pct ? "success" : "warning"}>
                Recall {(metrics.ml_model_metrics.recall * 100).toFixed(1)}%
              </Badge>
              <Badge variant={metrics.acceptance_checks.high_risk_precision_target_40pct ? "success" : "warning"}>
                Precision {(metrics.ml_model_metrics.precision * 100).toFixed(1)}%
              </Badge>
            </div>
          </div>

          <div className="mt-4 overflow-x-auto">
            <table className="w-full text-left text-sm">
              <thead className="bg-slate-950/60 text-xs uppercase tracking-wider text-slate-400">
                <tr>
                  <th className="px-4 py-2.5">Model / Rule</th>
                  <th className="px-4 py-2.5">Recall (Captured)</th>
                  <th className="px-4 py-2.5">Precision</th>
                  <th className="px-4 py-2.5">F1 Score</th>
                  <th className="px-4 py-2.5">ROC-AUC</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-800/60">
                <tr>
                  <td className="px-4 py-3 font-medium text-sky-300">
                    ML Model ({metrics.model_version})
                  </td>
                  <td className="px-4 py-3 text-white">{(metrics.ml_model_metrics.recall * 100).toFixed(1)}%</td>
                  <td className="px-4 py-3 text-white">{(metrics.ml_model_metrics.precision * 100).toFixed(1)}%</td>
                  <td className="px-4 py-3 font-semibold text-emerald-300">{metrics.ml_model_metrics.f1.toFixed(3)}</td>
                  <td className="px-4 py-3 text-slate-200">{metrics.ml_model_metrics.roc_auc?.toFixed(3) ?? "—"}</td>
                </tr>
                <tr>
                  <td className="px-4 py-3 text-slate-300">Baseline ({metrics.baseline_rule.description})</td>
                  <td className="px-4 py-3 text-slate-300">{(metrics.baseline_rule.metrics.recall * 100).toFixed(1)}%</td>
                  <td className="px-4 py-3 text-slate-300">{(metrics.baseline_rule.metrics.precision * 100).toFixed(1)}%</td>
                  <td className="px-4 py-3 text-slate-300">{metrics.baseline_rule.metrics.f1.toFixed(3)}</td>
                  <td className="px-4 py-3 text-slate-500">N/A</td>
                </tr>
              </tbody>
            </table>
          </div>

          <div className="mt-4 rounded-xl border border-slate-800/80 bg-slate-950/60 p-3.5 text-xs text-slate-400">
            <p className="font-semibold text-slate-200">Documented Model Limitations</p>
            <ul className="mt-1.5 list-disc space-y-1 pl-4">
              {metrics.limitations.map((lim) => (
                <li key={lim}>{lim}</li>
              ))}
            </ul>
          </div>
        </div>
      )}

      {/* FEATURE 4: WHO TO CALL FIRST */}
      <div className="glass-panel mt-6 rounded-2xl p-6">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div>
            <h2 className="flex items-center gap-2 text-base font-semibold text-white">
              <PhoneCall className="h-4 w-4 text-sky-400" />
              Who To Call First (Today &amp; Tomorrow)
            </h2>
            <p className="text-xs text-slate-400">
              Window: {calls?.window ?? "—"} · High: {calls?.risk_distribution.high ?? 0} · Medium:{" "}
              {calls?.risk_distribution.medium ?? 0} · Low: {calls?.risk_distribution.low ?? 0}
            </p>
          </div>
        </div>

        <div className="mt-4 space-y-3">
          {!calls || calls.items.length === 0 ? (
            <p className="text-sm text-slate-400">No upcoming confirmed bookings in today/tomorrow&apos;s window.</p>
          ) : (
            calls.items.slice(0, 10).map((item) => (
              <div
                key={item.booking_code}
                className="rounded-xl border border-slate-800 bg-slate-950/60 p-4"
              >
                <div className="flex flex-col gap-3 sm:flex-row sm:items-start sm:justify-between">
                  <div>
                    <div className="flex flex-wrap items-center gap-2">
                      <span className="font-semibold text-white">{item.visitor_name}</span>
                      <span className="font-mono text-xs text-sky-300">{item.booking_code}</span>
                      <span className="font-mono text-xs text-slate-400">{item.mobile_number}</span>
                      <Badge
                        variant={
                          item.risk_level === "high"
                            ? "danger"
                            : item.risk_level === "medium"
                              ? "warning"
                              : "success"
                        }
                        className="uppercase"
                      >
                        {item.risk_level} ({Math.round(item.risk_score * 100)}%)
                      </Badge>
                    </div>
                    <p className="mt-1 text-xs text-slate-300">
                      {item.class_name} · {item.session_date} at {item.start_time} · Booked {item.lead_time_days}d ahead
                    </p>
                    <p className="mt-1.5 text-xs text-amber-200/90">
                      Reasons: {item.top_reasons.join(" • ")}
                    </p>
                    <p className="mt-1.5 rounded-lg bg-slate-900/90 p-2.5 text-xs italic text-slate-300">
                      Suggested line: &ldquo;{item.suggested_opening_line}&rdquo;
                    </p>
                    {item.last_call && (
                      <p className="mt-1.5 text-[11px] text-emerald-300">
                        Last call logged: {item.last_call.result} ({new Date(item.last_call.logged_at).toLocaleString()})
                      </p>
                    )}
                  </div>
                  <div className="flex shrink-0 flex-wrap gap-1.5">
                    <Button
                      size="sm"
                      variant="secondary"
                      disabled={busy}
                      onClick={() => void handleLogCall(item.booking_code, "Confirmed attending")}
                    >
                      Confirmed
                    </Button>
                    <Button
                      size="sm"
                      variant="ghost"
                      disabled={busy}
                      onClick={() => void handleLogCall(item.booking_code, "No answer")}
                    >
                      No Answer
                    </Button>
                  </div>
                </div>
              </div>
            ))
          )}
        </div>
      </div>

      {/* FEATURE 2: ENQUIRY EXTRACTION */}
      <div className="glass-panel mt-6 rounded-2xl p-6">
        <h2 className="text-base font-semibold text-white">Enquiry Information Extractor (EN / தமிழ் / Tanglish)</h2>
        <form onSubmit={handleExtract} className="mt-3 flex flex-col gap-3 sm:flex-row">
          <input
            type="text"
            value={enquiryText}
            onChange={(e) => setEnquiryText(e.target.value)}
            placeholder="Paste a free-text customer enquiry…"
            className="h-10 flex-1 rounded-lg border border-slate-700 bg-slate-950/90 px-3 text-sm text-white focus:border-sky-500 focus:outline-none"
            required
          />
          <Button type="submit" disabled={busy}>
            Extract &amp; Match Slots
          </Button>
        </form>

        {extracted && (
          <div className="mt-4 grid gap-4 md:grid-cols-2">
            <div className="rounded-xl border border-slate-800 bg-slate-950/60 p-4 text-xs">
              <p className="font-semibold text-sky-300">Extracted Fields ({extracted.extracted.detected_language})</p>
              <dl className="mt-2 grid grid-cols-2 gap-y-1.5 text-slate-300">
                <dt className="text-slate-500">Class</dt><dd>{extracted.extracted.class_type ?? "Not specified"}</dd>
                <dt className="text-slate-500">People</dt><dd>{extracted.extracted.party_size}</dd>
                <dt className="text-slate-500">Preferred Day</dt><dd>{extracted.extracted.preferred_day ?? "Any"}</dd>
                <dt className="text-slate-500">Preferred Time</dt><dd>{extracted.extracted.preferred_time ?? "Any"}</dd>
                <dt className="text-slate-500">Fitness Goal</dt><dd>{extracted.extracted.fitness_goal ?? "General"}</dd>
              </dl>
            </div>
            <div className="rounded-xl border border-slate-800 bg-slate-950/60 p-4 text-xs">
              <p className="font-semibold text-emerald-300">Matched Live Available Slots</p>
              <div className="mt-2 space-y-1.5 text-slate-300">
                {extracted.suggested_slots.length === 0 ? (
                  <p className="text-slate-500">No matching open slots found.</p>
                ) : (
                  extracted.suggested_slots.map((s) => (
                    <p key={s.id}>
                      {s.class_name} — {s.session_date} {s.start_time} ({s.available_places} left)
                    </p>
                  ))
                )}
              </div>
            </div>
          </div>
        )}
      </div>

      {/* FEATURE 6: WHY PEOPLE DON'T JOIN */}
      {feedback && (
        <div className="glass-panel mt-6 rounded-2xl p-6">
          <h2 className="text-base font-semibold text-white">
            Why People Don&apos;t Join ({feedback.total_notes_analyzed} Notes Analyzed)
          </h2>
          <div className="mt-4 grid grid-cols-2 gap-3 sm:grid-cols-3 lg:grid-cols-5">
            {REASON_CATEGORIES.filter((c) => c !== "other").map((cat) => (
              <div key={cat} className="rounded-xl border border-slate-800 bg-slate-950/60 p-4">
                <p className="text-xs capitalize text-slate-400">{cat}</p>
                <p className="mt-1 text-2xl font-bold text-white">{feedback.category_counts[cat] ?? 0}</p>
              </div>
            ))}
          </div>

          <div className="mt-5 space-y-3">
            <p className="text-xs font-semibold uppercase tracking-wider text-slate-400">
              Representative Anonymized Notes (Reclassify if needed)
            </p>
            {Object.entries(feedback.representative_examples).map(([cat, exList]) =>
              exList.slice(0, 1).map((ex) => (
                <div
                  key={ex.followup_id}
                  className="flex flex-col gap-2 rounded-xl border border-slate-800 bg-slate-950/50 p-3.5 text-xs sm:flex-row sm:items-center sm:justify-between"
                >
                  <div>
                    <Badge variant="neutral" className="mr-2 capitalize">{cat}</Badge>
                    <span className="text-slate-300">{ex.note}</span>
                  </div>
                  <select
                    value={cat}
                    onChange={(e) => void handleReclassify(ex.followup_id, e.target.value)}
                    className="h-8 rounded-lg border border-slate-700 bg-slate-900 px-2 text-xs text-white"
                  >
                    {REASON_CATEGORIES.map((rc) => (
                      <option key={rc} value={rc}>{rc}</option>
                    ))}
                  </select>
                </div>
              ))
            )}
          </div>
        </div>
      )}
    </DashboardShell>
  );
}
