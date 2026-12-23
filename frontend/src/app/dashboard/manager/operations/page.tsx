"use client";

import { FormEvent, useCallback, useEffect, useState } from "react";
import {
  AlertCircle,
  CalendarOff,
  CheckCircle2,
  Clock,
  Dumbbell,
  Tag,
  Trash2,
} from "lucide-react";
import { DashboardShell } from "@/components/dashboard-shell";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import {
  ApiError,
  HolidayItem,
  ManagerClassItem,
  ManagerTrainerItem,
  OfferItem,
  TimetableTemplateItem,
  createManagerTimetable,
  createManagerTrainer,
  createOffer,
  declareManagerHoliday,
  deleteManagerHoliday,
  deleteManagerTimetable,
  fetchManagerClasses,
  fetchManagerHolidays,
  fetchManagerTimetable,
  fetchManagerTrainers,
  fetchOffers,
  updateManagerClass,
  updateManagerTrainer,
  updateOffer,
} from "@/lib/api";

type Tab = "timetable" | "classes" | "holidays" | "offers";

const DAYS = [
  "Monday",
  "Tuesday",
  "Wednesday",
  "Thursday",
  "Friday",
  "Saturday",
  "Sunday",
];

export default function ManagerOperationsPage() {
  const [tab, setTab] = useState<Tab>("timetable");
  const [timetable, setTimetable] = useState<TimetableTemplateItem[]>([]);
  const [classes, setClasses] = useState<ManagerClassItem[]>([]);
  const [trainers, setTrainers] = useState<ManagerTrainerItem[]>([]);
  const [holidays, setHolidays] = useState<HolidayItem[]>([]);
  const [offers, setOffers] = useState<OfferItem[]>([]);

  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  // Timetable form
  const [ttClassId, setTtClassId] = useState<number>(1);
  const [ttTrainerId, setTtTrainerId] = useState<number>(1);
  const [ttDay, setTtDay] = useState<number>(0);
  const [ttStart, setTtStart] = useState("10:00");
  const [ttEnd, setTtEnd] = useState("11:00");
  const [ttCap, setTtCap] = useState(12);

  // Trainer form
  const [trName, setTrName] = useState("");
  const [trSpec, setTrSpec] = useState("Strength Training");
  const [trPhone, setTrPhone] = useState("");

  // Holiday form
  const [hDate, setHDate] = useState("");
  const [hTitle, setHTitle] = useState("");
  const [hReason, setHReason] = useState("");

  // Offer form
  const [oTitle, setOTitle] = useState("");
  const [oDiscount, setODiscount] = useState("");
  const [oFrom, setOFrom] = useState("");
  const [oUntil, setOUntil] = useState("");

  const loadAll = useCallback(async () => {
    setError(null);
    try {
      const [tt, cls, tr, hol, off] = await Promise.all([
        fetchManagerTimetable(),
        fetchManagerClasses(),
        fetchManagerTrainers(),
        fetchManagerHolidays(),
        fetchOffers(false),
      ]);
      setTimetable(tt);
      setClasses(cls);
      setTrainers(tr);
      setHolidays(hol);
      setOffers(off);
      if (cls.length && !cls.some((c) => c.id === ttClassId)) setTtClassId(cls[0].id);
      if (tr.length && !tr.some((t) => t.id === ttTrainerId)) setTtTrainerId(tr[0].id);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load manager operations.");
    }
  }, [ttClassId, ttTrainerId]);

  useEffect(() => {
    void loadAll();
  }, [loadAll]);

  async function handleAddTimetable(e: FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError(null);
    setNotice(null);
    try {
      await createManagerTimetable({
        trial_class_id: ttClassId,
        trainer_id: ttTrainerId,
        day_of_week: ttDay,
        start_time: ttStart,
        end_time: ttEnd,
        max_capacity: ttCap,
      });
      setNotice("Weekly schedule entry added.");
      await loadAll();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Could not add schedule.");
    } finally {
      setBusy(false);
    }
  }

  async function handleDeleteTimetable(id: number) {
    setBusy(true);
    setError(null);
    try {
      await deleteManagerTimetable(id);
      setNotice("Schedule entry deleted.");
      await loadAll();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Could not delete schedule.");
    } finally {
      setBusy(false);
    }
  }

  async function handleAddTrainer(e: FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError(null);
    setNotice(null);
    try {
      await createManagerTrainer({
        full_name: trName,
        specialization: trSpec,
        bio: `${trSpec} coach`,
        phone: trPhone || undefined,
      });
      setTrName("");
      setTrPhone("");
      setNotice("Trainer added.");
      await loadAll();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Could not add trainer.");
    } finally {
      setBusy(false);
    }
  }

  async function handleDeclareHoliday(e: FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError(null);
    setNotice(null);
    try {
      const res = await declareManagerHoliday({ closure_date: hDate, title: hTitle, reason: hReason });
      setHDate("");
      setHTitle("");
      setHReason("");
      setNotice(
        `Holiday declared for ${res.closure_date}. Cancelled ${res.affected_bookings_count} booking(s) and prepared ${res.messages_prepared ?? 0} outbox draft(s).`
      );
      await loadAll();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Could not declare holiday.");
    } finally {
      setBusy(false);
    }
  }

  async function handleCreateOffer(e: FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError(null);
    setNotice(null);
    try {
      await createOffer({
        title: oTitle,
        description: oDiscount,
        discount_text: oDiscount,
        valid_from: oFrom,
        valid_until: oUntil,
        is_active: true,
      });
      setOTitle("");
      setODiscount("");
      setOFrom("");
      setOUntil("");
      setNotice("Offer created and activated.");
      await loadAll();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Could not create offer.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <DashboardShell
      allowedRoles={["manager"]}
      title="Gym Operations & Configuration"
      subtitle="Manage weekly recurring timetables, classes, trainers, holiday closures, and approved promotional offers."
    >
      {/* Tabs */}
      <div className="mb-6 flex flex-wrap gap-2">
        {[
          { id: "timetable", label: "Timetable", icon: Clock },
          { id: "classes", label: "Classes & Trainers", icon: Dumbbell },
          { id: "holidays", label: "Holiday Closures", icon: CalendarOff },
          { id: "offers", label: "Offers", icon: Tag },
        ].map((item) => {
          const Icon = item.icon;
          return (
            <button
              key={item.id}
              type="button"
              onClick={() => setTab(item.id as Tab)}
              className={`inline-flex items-center gap-2 rounded-lg border px-4 py-2 text-sm font-medium transition cursor-pointer ${
                tab === item.id
                  ? "border-sky-400 bg-sky-500/20 text-sky-200"
                  : "border-slate-800 bg-slate-950/70 text-slate-400 hover:text-white"
              }`}
            >
              <Icon className="h-4 w-4" />
              {item.label}
            </button>
          );
        })}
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

      {/* TAB 1: TIMETABLE */}
      {tab === "timetable" && (
        <div className="space-y-6">
          <form onSubmit={handleAddTimetable} className="glass-panel rounded-2xl p-5">
            <h2 className="text-base font-semibold text-white">Add Weekly Schedule Entry</h2>
            <p className="mt-0.5 text-xs text-slate-400">
              Trainer overlaps on the same day are automatically rejected.
            </p>
            <div className="mt-4 grid gap-3 sm:grid-cols-3 lg:grid-cols-6">
              <select value={ttClassId} onChange={(e) => setTtClassId(Number(e.target.value))} className="h-10 rounded-lg border border-slate-700 bg-slate-950 px-3 text-sm text-white">
                {classes.map((c) => <option key={c.id} value={c.id}>{c.name}</option>)}
              </select>
              <select value={ttTrainerId} onChange={(e) => setTtTrainerId(Number(e.target.value))} className="h-10 rounded-lg border border-slate-700 bg-slate-950 px-3 text-sm text-white">
                {trainers.map((t) => <option key={t.id} value={t.id}>{t.full_name}</option>)}
              </select>
              <select value={ttDay} onChange={(e) => setTtDay(Number(e.target.value))} className="h-10 rounded-lg border border-slate-700 bg-slate-950 px-3 text-sm text-white">
                {DAYS.map((d, i) => <option key={d} value={i}>{d}</option>)}
              </select>
              <input type="time" value={ttStart} onChange={(e) => setTtStart(e.target.value)} className="h-10 rounded-lg border border-slate-700 bg-slate-950 px-3 text-sm text-white" required />
              <input type="time" value={ttEnd} onChange={(e) => setTtEnd(e.target.value)} className="h-10 rounded-lg border border-slate-700 bg-slate-950 px-3 text-sm text-white" required />
              <input type="number" min={1} max={100} value={ttCap} onChange={(e) => setTtCap(Number(e.target.value))} className="h-10 rounded-lg border border-slate-700 bg-slate-950 px-3 text-sm text-white" required />
            </div>
            <Button type="submit" className="mt-4" disabled={busy}>Add Schedule Slot</Button>
          </form>

          <div className="glass-panel overflow-hidden rounded-2xl">
            <div className="overflow-x-auto">
              <table className="w-full text-left text-sm">
                <thead className="bg-slate-950/60 text-xs uppercase tracking-wider text-slate-400">
                  <tr>
                    <th className="px-5 py-3">Day</th>
                    <th className="px-5 py-3">Time</th>
                    <th className="px-5 py-3">Class</th>
                    <th className="px-5 py-3">Trainer</th>
                    <th className="px-5 py-3">Capacity</th>
                    <th className="px-5 py-3 text-right">Action</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-800/60">
                  {timetable.map((t) => (
                    <tr key={t.id} className="hover:bg-slate-900/40">
                      <td className="px-5 py-3 text-white">{t.day_name}</td>
                      <td className="px-5 py-3 font-mono text-xs text-sky-300">{t.start_time}–{t.end_time}</td>
                      <td className="px-5 py-3 text-slate-200">{t.class_name}</td>
                      <td className="px-5 py-3 text-slate-300">{t.trainer_name}</td>
                      <td className="px-5 py-3 text-slate-300">{t.max_capacity}</td>
                      <td className="px-5 py-3 text-right">
                        <Button size="sm" variant="ghost" className="text-rose-300" onClick={() => void handleDeleteTimetable(t.id)} disabled={busy}>
                          <Trash2 className="h-3.5 w-3.5" />
                        </Button>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        </div>
      )}

      {/* TAB 2: CLASSES & TRAINERS */}
      {tab === "classes" && (
        <div className="grid gap-6 lg:grid-cols-2">
          <div className="glass-panel rounded-2xl p-5">
            <h2 className="text-base font-semibold text-white">Trial Classes</h2>
            <div className="mt-4 space-y-3">
              {classes.map((c) => (
                <div key={c.id} className="flex items-center justify-between rounded-xl border border-slate-800 bg-slate-950/60 p-3.5">
                  <div>
                    <p className="font-semibold text-white">{c.name}</p>
                    <p className="text-xs text-slate-400">{c.default_duration_minutes} min · Default cap: {c.default_capacity}</p>
                  </div>
                  <Button
                    size="sm"
                    variant="secondary"
                    onClick={async () => {
                      await updateManagerClass(c.id, { default_capacity: c.default_capacity + 1 });
                      setNotice(`Increased ${c.name} default capacity.`);
                      await loadAll();
                    }}
                  >
                    +1 Cap
                  </Button>
                </div>
              ))}
            </div>
          </div>

          <div className="space-y-4">
            <form onSubmit={handleAddTrainer} className="glass-panel rounded-2xl p-5">
              <h2 className="text-base font-semibold text-white">Add Trainer</h2>
              <div className="mt-3 grid gap-2.5 sm:grid-cols-3">
                <input value={trName} onChange={(e) => setTrName(e.target.value)} placeholder="Full name" className="h-10 rounded-lg border border-slate-700 bg-slate-950 px-3 text-sm text-white" required />
                <input value={trSpec} onChange={(e) => setTrSpec(e.target.value)} placeholder="Specialization" className="h-10 rounded-lg border border-slate-700 bg-slate-950 px-3 text-sm text-white" required />
                <input value={trPhone} onChange={(e) => setTrPhone(e.target.value)} placeholder="Phone (optional)" className="h-10 rounded-lg border border-slate-700 bg-slate-950 px-3 text-sm text-white" />
              </div>
              <Button type="submit" size="sm" className="mt-3" disabled={busy}>Add Trainer</Button>
            </form>

            <div className="glass-panel rounded-2xl p-5">
              <h2 className="text-base font-semibold text-white">Trainer Roster</h2>
              <div className="mt-3 space-y-2.5">
                {trainers.map((t) => (
                  <div key={t.id} className="flex items-center justify-between rounded-xl border border-slate-800 bg-slate-950/60 p-3">
                    <div>
                      <p className="text-sm font-medium text-white">{t.full_name}</p>
                      <p className="text-xs text-slate-400">{t.specialization}</p>
                    </div>
                    <Button
                      size="sm"
                      variant="secondary"
                      onClick={async () => {
                        await updateManagerTrainer(t.id, { is_active: !t.is_active });
                        await loadAll();
                      }}
                    >
                      {t.is_active ? "Active" : "Inactive"}
                    </Button>
                  </div>
                ))}
              </div>
            </div>
          </div>
        </div>
      )}

      {/* TAB 3: HOLIDAYS */}
      {tab === "holidays" && (
        <div className="space-y-6">
          <form onSubmit={handleDeclareHoliday} className="glass-panel rounded-2xl p-5">
            <h2 className="text-base font-semibold text-white">Declare Holiday / Closure</h2>
            <p className="mt-0.5 text-xs text-slate-400">
              Automatically cancels affected bookings, releases seats, and queues cancellation drafts in Message Outbox.
            </p>
            <div className="mt-4 grid gap-3 sm:grid-cols-3">
              <input type="date" value={hDate} onChange={(e) => setHDate(e.target.value)} className="h-10 rounded-lg border border-slate-700 bg-slate-950 px-3 text-sm text-white" required />
              <input type="text" value={hTitle} onChange={(e) => setHTitle(e.target.value)} placeholder="Holiday title (e.g., Pongal)" className="h-10 rounded-lg border border-slate-700 bg-slate-950 px-3 text-sm text-white" required />
              <input type="text" value={hReason} onChange={(e) => setHReason(e.target.value)} placeholder="Reason / note" className="h-10 rounded-lg border border-slate-700 bg-slate-950 px-3 text-sm text-white" />
            </div>
            <Button type="submit" className="mt-4" disabled={busy}>Declare Closure</Button>
          </form>

          <div className="grid gap-3 md:grid-cols-2">
            {holidays.map((h) => (
              <div key={h.id} className="glass-panel flex items-start justify-between rounded-xl p-4">
                <div>
                  <p className="font-semibold text-white">{h.title}</p>
                  <p className="font-mono text-xs text-sky-300">{h.closure_date}</p>
                  <p className="mt-1 text-xs text-slate-400">{h.reason}</p>
                  <p className="mt-1 text-[11px] text-amber-300">Affected bookings: {h.affected_bookings_count}</p>
                </div>
                <Button size="sm" variant="ghost" className="text-rose-300" onClick={async () => { await deleteManagerHoliday(h.id); await loadAll(); }}>
                  <Trash2 className="h-3.5 w-3.5" />
                </Button>
              </div>
            ))}
          </div>
        </div>
      )}

      {/* TAB 4: OFFERS */}
      {tab === "offers" && (
        <div className="space-y-6">
          <form onSubmit={handleCreateOffer} className="glass-panel rounded-2xl p-5">
            <h2 className="text-base font-semibold text-white">Create Approved Offer</h2>
            <p className="mt-0.5 text-xs text-slate-400">
              Only active, non-expired offers can be included in follow-up drafts.
            </p>
            <div className="mt-4 grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
              <input value={oTitle} onChange={(e) => setOTitle(e.target.value)} placeholder="Offer title" className="h-10 rounded-lg border border-slate-700 bg-slate-950 px-3 text-sm text-white" required />
              <input value={oDiscount} onChange={(e) => setODiscount(e.target.value)} placeholder="Discount text" className="h-10 rounded-lg border border-slate-700 bg-slate-950 px-3 text-sm text-white" required />
              <input type="date" value={oFrom} onChange={(e) => setOFrom(e.target.value)} className="h-10 rounded-lg border border-slate-700 bg-slate-950 px-3 text-sm text-white" required />
              <input type="date" value={oUntil} onChange={(e) => setOUntil(e.target.value)} className="h-10 rounded-lg border border-slate-700 bg-slate-950 px-3 text-sm text-white" required />
            </div>
            <Button type="submit" className="mt-4" disabled={busy}>Create Offer</Button>
          </form>

          <div className="grid gap-3 md:grid-cols-2">
            {offers.map((o) => (
              <div key={o.id} className="glass-panel flex items-start justify-between gap-3 rounded-xl p-4">
                <div>
                  <div className="flex flex-wrap items-center gap-2">
                    <p className="font-semibold text-white">{o.title}</p>
                    <Badge variant={o.is_currently_valid ? "success" : o.is_expired ? "danger" : "neutral"}>
                      {o.is_currently_valid ? "Active & Valid" : o.is_expired ? "Expired" : "Inactive"}
                    </Badge>
                  </div>
                  <p className="mt-1 text-xs text-sky-300">{o.discount_text}</p>
                  <p className="mt-1 text-[11px] text-slate-500">{o.valid_from} → {o.valid_until}</p>
                </div>
                <Button
                  size="sm"
                  variant="secondary"
                  onClick={async () => {
                    await updateOffer(o.id, { is_active: !o.is_active });
                    await loadAll();
                  }}
                >
                  {o.is_active ? "Deactivate" : "Activate"}
                </Button>
              </div>
            ))}
          </div>
        </div>
      )}
    </DashboardShell>
  );
}
