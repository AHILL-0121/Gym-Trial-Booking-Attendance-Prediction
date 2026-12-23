import Link from "next/link";
import {
  BrainCircuit,
  CalendarClock,
  Dumbbell,
  Flame,
  HeartPulse,
  ShieldCheck,
  Sparkles,
  Users,
  Zap,
} from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { BookingChatbot } from "@/components/booking-chatbot";
import { BookingPortal } from "@/components/booking-portal";
import { SystemStatusCard } from "@/components/system-status-card";

const TRIAL_CLASSES = [
  {
    name: "Strength Training",
    description: "Guided barbell & dumbbell fundamentals focused on form and progressive overload.",
    duration: "60 min",
    icon: Dumbbell,
  },
  {
    name: "Cardio",
    description: "High-energy endurance conditioning with treadmills, rowers, and interval circuits.",
    duration: "45 min",
    icon: HeartPulse,
  },
  {
    name: "Yoga",
    description: "Mobility, breathing, and posture-building sessions suitable for beginners and intermediates.",
    duration: "60 min",
    icon: Sparkles,
  },
  {
    name: "Zumba",
    description: "Upbeat dance-fitness sessions designed to burn calories while keeping energy high.",
    duration: "45 min",
    icon: Flame,
  },
  {
    name: "Functional Training",
    description: "Full-body kettlebell, core, and agility movements for everyday strength.",
    duration: "50 min",
    icon: Zap,
  },
];

const PHASES = [
  {
    phase: "Phase 1",
    title: "Foundation & Schema",
    status: "Done",
    detail: "FastAPI backend, Next.js frontend, 17-table relational schema, Alembic migration, live health diagnostics.",
  },
  {
    phase: "Phase 2",
    title: "Auth, RBAC & Seed Data",
    status: "Done",
    detail: "Argon2id + JWT cookies, role guards, 6-month synthetic dataset (3,646 bookings, 220 enquiries, 220 notes).",
  },
  {
    phase: "Phase 3",
    title: "Booking & Waitlist Engine",
    status: "Active",
    detail: "Overbooking-safe transactions, unique booking codes, 2-hour cutoff, FIFO waitlist with 30-min hold expiry.",
  },
  {
    phase: "Phase 4",
    title: "Attendance & Outbox",
    status: "Next",
    detail: "Check-in by code, trainer attendance, APScheduler no-show sweep, deduplicated message outbox.",
  },
  {
    phase: "Phase 5",
    title: "Role Dashboards & Ops",
    status: "Planned",
    detail: "Dedicated Front Desk, Trainer, and Manager portals with holiday closures, timetables & offers.",
  },
  {
    phase: "Phase 6",
    title: "AI/ML & Analytics",
    status: "Planned",
    detail: "EN/TA chatbot, enquiry extraction, no-show ML model, priority calls, follow-up drafts & reason analysis.",
  },
];

export default function HomePage() {
  return (
    <div className="min-h-screen">
      {/* Top Navigation */}
      <header className="sticky top-0 z-30 border-b border-slate-800/70 bg-[#06070a]/80 backdrop-blur-xl">
        <div className="mx-auto flex h-16 max-w-6xl items-center justify-between px-4 sm:px-6">
          <a href="#top" className="flex items-center gap-2.5 text-white">
            <span className="flex h-9 w-9 items-center justify-center rounded-xl bg-gradient-to-br from-blue-600 to-sky-400 shadow-lg shadow-sky-900/40">
              <Dumbbell className="h-5 w-5 text-white" />
            </span>
            <div className="leading-tight">
              <span className="block text-sm font-bold tracking-wide">APEX PULSE</span>
              <span className="block text-[10px] font-medium uppercase tracking-widest text-sky-400">
                Trial Intelligence
              </span>
            </div>
          </a>

          <nav className="hidden items-center gap-6 text-sm text-slate-300 md:flex">
            <a href="#book" className="transition hover:text-white">
              Book Free Trial
            </a>
            <Link href="/manage-booking" className="transition hover:text-white">
              Manage Booking
            </Link>
            <a href="#classes" className="transition hover:text-white">
              Classes
            </a>
            <a href="#status" className="transition hover:text-white">
              System Status
            </a>
          </nav>

          <div className="flex items-center gap-2">
            <Link
              href="/manage-booking"
              className="hidden h-9 items-center rounded-lg border border-slate-700/80 bg-slate-900/70 px-3 text-xs font-medium text-slate-200 transition hover:border-sky-500/50 hover:text-white sm:inline-flex"
            >
              Find Booking
            </Link>
            <Link
              href="/login"
              className="inline-flex h-9 items-center rounded-lg bg-gradient-to-r from-[#2563eb] to-[#0ea5e9] px-3.5 text-xs font-semibold text-white shadow-lg shadow-sky-900/40 transition hover:brightness-110"
            >
              Staff Login
            </Link>
          </div>
        </div>
      </header>

      <main id="top" className="grid-backdrop">
        {/* Hero Section */}
        <section className="mx-auto max-w-6xl px-4 pb-10 pt-14 sm:px-6 sm:pt-20">
          <div className="max-w-3xl">
            <Badge variant="default" className="mb-5">
              BUILSTRY Services · Problem Statement #18 · Live Trial Booking
            </Badge>
            <h1 className="text-4xl font-bold tracking-tight text-white sm:text-5xl lg:text-6xl">
              Book Your Free{" "}
              <span className="bg-gradient-to-r from-blue-400 via-sky-300 to-cyan-300 bg-clip-text text-transparent">
                Gym Trial Class
              </span>{" "}
              in Seconds
            </h1>
            <p className="mt-5 text-base leading-relaxed text-slate-300 sm:text-lg">
              Choose from five coach-led programs with real-time slot capacity, zero overbooking, instant booking codes, flexible 2-hour rescheduling, and automatic FIFO waitlists.
            </p>

            <div className="mt-8 flex flex-wrap gap-3">
              <a
                href="#book"
                className="inline-flex h-11 items-center gap-2 rounded-lg bg-gradient-to-r from-[#2563eb] to-[#0ea5e9] px-5 text-sm font-semibold text-white shadow-lg shadow-sky-900/40 transition hover:brightness-110"
              >
                <CalendarClock className="h-4 w-4" />
                Browse Live Slots
              </a>
              <Link
                href="/manage-booking"
                className="inline-flex h-11 items-center gap-2 rounded-lg border border-slate-700/80 bg-slate-900/70 px-5 text-sm font-semibold text-slate-200 transition hover:border-sky-500/50 hover:text-white"
              >
                <ShieldCheck className="h-4 w-4" />
                Manage Existing Booking
              </Link>
            </div>
          </div>
        </section>

        {/* Interactive Live Booking Portal */}
        <section id="book" className="mx-auto max-w-6xl px-4 py-8 sm:px-6">
          <div className="mb-6 flex flex-col gap-2 sm:flex-row sm:items-end sm:justify-between">
            <div>
              <p className="text-xs font-semibold uppercase tracking-widest text-sky-400">
                No Account Required
              </p>
              <h2 className="mt-1 text-2xl font-bold tracking-tight text-white sm:text-3xl">
                Upcoming Trial Slots
              </h2>
            </div>
            <p className="max-w-md text-xs text-slate-400">
              One upcoming trial per 10-digit mobile number. Full classes offer FIFO waitlisting with a 30-minute hold when a spot opens.
            </p>
          </div>
          <BookingPortal />
        </section>

        {/* Trial Classes Overview */}
        <section id="classes" className="mx-auto max-w-6xl px-4 py-14 sm:px-6">
          <div className="mb-8 flex flex-col gap-2 sm:flex-row sm:items-end sm:justify-between">
            <div>
              <p className="text-xs font-semibold uppercase tracking-widest text-sky-400">
                Supported Trial Programs
              </p>
              <h2 className="mt-1 text-2xl font-bold tracking-tight text-white sm:text-3xl">
                Five Core Trial Class Types
              </h2>
            </div>
            <div className="flex gap-3 text-xs text-slate-400">
              <span className="inline-flex items-center gap-1.5">
                <Users className="h-3.5 w-3.5 text-sky-400" />
                4 Roles
              </span>
              <span className="inline-flex items-center gap-1.5">
                <BrainCircuit className="h-3.5 w-3.5 text-sky-400" />
                6 AI Modules
              </span>
            </div>
          </div>

          <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
            {TRIAL_CLASSES.map((item) => {
              const Icon = item.icon;
              return (
                <div
                  key={item.name}
                  className="glass-panel group rounded-xl p-5 transition duration-200 hover:border-sky-500/40"
                >
                  <div className="flex items-center justify-between">
                    <span className="flex h-10 w-10 items-center justify-center rounded-lg border border-sky-500/20 bg-sky-500/10 text-sky-400">
                      <Icon className="h-5 w-5" />
                    </span>
                    <Badge variant="neutral">{item.duration}</Badge>
                  </div>
                  <h3 className="mt-4 text-base font-semibold text-white">{item.name}</h3>
                  <p className="mt-1.5 text-sm leading-relaxed text-slate-400">
                    {item.description}
                  </p>
                </div>
              );
            })}
          </div>
        </section>

        {/* Live Diagnostics Section (Phase 1 Preserved) */}
        <section id="status" className="mx-auto max-w-6xl px-4 py-10 sm:px-6">
          <SystemStatusCard />
        </section>

        {/* Roadmap Section */}
        <section id="roadmap" className="mx-auto max-w-6xl px-4 pb-20 pt-8 sm:px-6">
          <div className="mb-8">
            <p className="text-xs font-semibold uppercase tracking-widest text-sky-400">
              Incremental Implementation
            </p>
            <h2 className="mt-1 text-2xl font-bold tracking-tight text-white sm:text-3xl">
              Development Roadmap
            </h2>
          </div>

          <div className="grid gap-4 md:grid-cols-2 lg:grid-cols-3">
            {PHASES.map((item) => (
              <div key={item.phase} className="glass-panel rounded-xl p-5">
                <div className="flex items-center justify-between gap-2">
                  <span className="text-xs font-semibold uppercase tracking-wider text-slate-400">
                    {item.phase}
                  </span>
                  <Badge
                    variant={
                      item.status === "Done" || item.status === "Active"
                        ? "success"
                        : item.status === "Next"
                          ? "default"
                          : "neutral"
                    }
                  >
                    {item.status}
                  </Badge>
                </div>
                <h3 className="mt-3 text-base font-semibold text-white">{item.title}</h3>
                <p className="mt-1.5 text-sm leading-relaxed text-slate-400">
                  {item.detail}
                </p>
              </div>
            ))}
          </div>
        </section>
      </main>

      <footer className="border-t border-slate-800/70 bg-[#050609]">
        <div className="mx-auto flex max-w-6xl flex-col items-center justify-between gap-2 px-4 py-6 text-xs text-slate-500 sm:flex-row sm:px-6">
          <p>APEX PULSE · Gym Trial Booking &amp; Attendance Prediction (Local Build)</p>
          <p>BUILSTRY Services Student Empowerment Technical Simulation · PS #18</p>
        </div>
      </footer>
      <BookingChatbot />
    </div>
  );
}
