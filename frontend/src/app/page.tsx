"use client";

import React, { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import { AnimatePresence, motion } from "framer-motion";
import { ArrowRight, Calendar, ChevronDown, Clock, MapPin, Search, Users } from "lucide-react";
import { Navbar } from "@/components/Navbar";
import { BrandLogo } from "@/components/BrandLogo";
import { apiRequest, formatDate, formatTime } from "@/lib/api";
import { useAuth } from "@/lib/auth-context";
import type { ClassSchedule, GymClass } from "@/lib/types";

export default function LandingPage() {
  const { user } = useAuth();
  const [showIntro, setShowIntro] = useState(true);
  const [classes, setClasses] = useState<GymClass[]>([]);
  const [schedules, setSchedules] = useState<ClassSchedule[]>([]);
  const [loadingData, setLoadingData] = useState(true);
  const [statusCode, setStatusCode] = useState("");

  useEffect(() => {
    const timer = setTimeout(() => setShowIntro(false), 1450);
    return () => clearTimeout(timer);
  }, []);

  const fetchLiveData = useCallback(async () => {
    const [cls, sched] = await Promise.all([
      apiRequest<GymClass[]>("/classes").catch(() => []),
      apiRequest<ClassSchedule[]>("/schedules").catch(() => []),
    ]);
    setClasses(cls);
    setSchedules(sched);
    setLoadingData(false);
  }, []);

  useEffect(() => {
    void fetchLiveData();
    const interval = setInterval(() => {
      void fetchLiveData();
    }, 20000);
    const onFocus = () => {
      void fetchLiveData();
    };
    const onVisibility = () => {
      if (document.visibilityState === "visible") void fetchLiveData();
    };
    window.addEventListener("focus", onFocus);
    document.addEventListener("visibilitychange", onVisibility);
    return () => {
      clearInterval(interval);
      window.removeEventListener("focus", onFocus);
      document.removeEventListener("visibilitychange", onVisibility);
    };
  }, [fetchLiveData]);

  const bookHref = user ? (user.role === "VISITOR" ? "/dashboard" : "/login") : "/register";

  return (
    <div className="relative min-h-screen bg-obsidian-950 text-slate-100">
      {/* Cinematic Opening Reveal */}
      <AnimatePresence>
        {showIntro && (
          <motion.div
            initial={{ opacity: 1 }}
            exit={{ opacity: 0, transition: { duration: 0.65, ease: [0.22, 1, 0.36, 1] } }}
            className="fixed inset-0 z-50 flex flex-col items-center justify-center bg-obsidian-950"
          >
            <motion.div
              initial={{ opacity: 0, scale: 0.94, letterSpacing: "0.4em" }}
              animate={{ opacity: 1, scale: 1, letterSpacing: "0.26em" }}
              transition={{ duration: 0.85, ease: [0.22, 1, 0.36, 1] }}
              className="flex flex-col items-center gap-5"
            >
              <BrandLogo size="lg" />
              <motion.div
                initial={{ scaleX: 0 }}
                animate={{ scaleX: 1 }}
                transition={{ duration: 0.9, delay: 0.2, ease: [0.22, 1, 0.36, 1] }}
                className="h-px w-48 origin-center bg-gradient-to-r from-transparent via-electric-400 to-transparent"
              />
              <motion.p
                initial={{ opacity: 0, y: 8 }}
                animate={{ opacity: 0.7, y: 0 }}
                transition={{ duration: 0.6, delay: 0.35 }}
                className="text-[11px] uppercase tracking-[0.34em] text-slate-400"
              >
                Athletic Club
              </motion.p>
            </motion.div>
            <button
              onClick={() => setShowIntro(false)}
              className="absolute bottom-8 text-[11px] uppercase tracking-[0.22em] text-slate-500 transition hover:text-slate-200"
            >
              Skip
            </button>
          </motion.div>
        )}
      </AnimatePresence>

      <Navbar transparent />

      {/* Hero Section */}
      <section className="relative flex min-h-screen items-center justify-center overflow-hidden pt-20">
        {/* Background Image */}
        <motion.div
          initial={{ scale: 1.08, opacity: 0.5 }}
          animate={{ scale: 1, opacity: 1 }}
          transition={{ duration: 1.6, ease: [0.22, 1, 0.36, 1] }}
          className="absolute inset-0 bg-cover bg-center"
          style={{ backgroundImage: "url('/images/studio-cardio.jpg')" }}
        />
        {/* Cinematic Dark Overlays */}
        <div className="absolute inset-0 bg-gradient-to-b from-obsidian-950/80 via-obsidian-950/55 to-obsidian-950" />
        <div className="absolute inset-0 bg-gradient-to-r from-obsidian-950/85 via-transparent to-obsidian-950/75" />
        {/* Subtle Electric Blue Ambient Glow */}
        <div className="pointer-events-none absolute -top-32 left-1/2 h-[520px] w-[720px] -translate-x-1/2 rounded-full bg-electric-500/15 blur-[140px]" />

        <div className="relative z-10 mx-auto flex max-w-5xl flex-col items-center px-6 text-center">
          <motion.p
            initial={{ opacity: 0, y: 16 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ duration: 0.7, delay: 0.15 }}
            className="mb-6 inline-flex items-center gap-2 rounded-full border border-electric-400/30 bg-electric-500/10 px-4 py-1.5 text-[11px] font-medium uppercase tracking-[0.22em] text-electric-glow backdrop-blur-md"
          >
            International Luxury Athletic Club
          </motion.p>

          <motion.h1
            initial={{ opacity: 0, y: 24 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ duration: 0.85, delay: 0.28, ease: [0.22, 1, 0.36, 1] }}
            className="font-display text-5xl font-semibold leading-[1.04] tracking-tight text-white sm:text-6xl md:text-7xl lg:text-8xl"
          >
            BUILT IN SHADOW.
            <br />
            <span className="text-electric-400">DEFINED IN MOTION.</span>
          </motion.h1>

          <motion.p
            initial={{ opacity: 0, y: 18 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ duration: 0.8, delay: 0.44 }}
            className="mt-7 max-w-xl text-base font-light leading-relaxed text-slate-300 sm:text-lg"
          >
            Architectural training spaces, elite coaching, and focused performance disciplines under one roof.
          </motion.p>

          <motion.div
            initial={{ opacity: 0, y: 18 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ duration: 0.8, delay: 0.58 }}
            className="mt-10 flex flex-col items-center gap-4 sm:flex-row"
          >
            <Link href={bookHref} className="btn-primary !px-8 !py-3.5 !text-sm">
              Book Your Class
              <ArrowRight className="h-4 w-4" />
            </Link>
            <Link href="/status" className="btn-secondary !px-8 !py-3.5 !text-sm">
              <Search className="h-4 w-4" />
              Check Booking Status
            </Link>
          </motion.div>
        </div>

        <motion.a
          href="#spaces"
          initial={{ opacity: 0 }}
          animate={{ opacity: 0.7 }}
          transition={{ delay: 1.2 }}
          className="absolute bottom-8 left-1/2 flex -translate-x-1/2 flex-col items-center gap-2 text-[10px] uppercase tracking-[0.26em] text-slate-400 transition hover:text-white"
        >
          <span>Explore</span>
          <ChevronDown className="h-4 w-4 animate-bounce" />
        </motion.a>
      </section>

      {/* Atmosphere & Spaces Gallery */}
      <section id="spaces" className="relative border-t border-white/[0.06] py-28">
        <div className="mx-auto max-w-7xl px-6">
          <div className="mb-14 flex flex-col justify-between gap-4 md:flex-row md:items-end">
            <div>
              <p className="text-[11px] font-medium uppercase tracking-[0.26em] text-electric-400">
                The Architecture
              </p>
              <h2 className="mt-3 font-display text-3xl font-semibold tracking-tight text-white sm:text-5xl">
                Spaces Engineered for Focus
              </h2>
            </div>
            <p className="max-w-sm text-sm leading-relaxed text-slate-400">
              Dark stone, brushed steel, and calibrated lighting create an atmosphere stripped of distraction.
            </p>
          </div>

          <div className="grid gap-6 md:grid-cols-12">
            <motion.div
              initial={{ opacity: 0, y: 24 }}
              whileInView={{ opacity: 1, y: 0 }}
              viewport={{ once: true, amount: 0.25 }}
              transition={{ duration: 0.7 }}
              className="group relative overflow-hidden rounded-3xl border border-white/10 md:col-span-7"
            >
              <div className="aspect-[16/10] w-full overflow-hidden">
                <img
                  src="/images/studio-cardio.jpg"
                  alt="MONOLITH Conditioning Floor"
                  className="h-full w-full object-cover transition duration-700 group-hover:scale-105"
                />
              </div>
              <div className="absolute inset-0 bg-gradient-to-t from-obsidian-950/90 via-obsidian-950/15 to-transparent" />
              <div className="absolute bottom-6 left-6 right-6">
                <p className="text-[11px] uppercase tracking-[0.24em] text-electric-glow">
                  Zone 01
                </p>
                <h3 className="mt-1 font-display text-2xl font-medium text-white">
                  Conditioning &amp; Performance Lab
                </h3>
              </div>
            </motion.div>

            <motion.div
              initial={{ opacity: 0, y: 24 }}
              whileInView={{ opacity: 1, y: 0 }}
              viewport={{ once: true, amount: 0.25 }}
              transition={{ duration: 0.7, delay: 0.12 }}
              className="group relative overflow-hidden rounded-3xl border border-white/10 md:col-span-5"
            >
              <div className="aspect-[16/10] h-full w-full overflow-hidden md:aspect-auto">
                <img
                  src="/images/mind-body.jpg"
                  alt="MONOLITH Recovery & Yoga Sanctuary"
                  className="h-full w-full object-cover transition duration-700 group-hover:scale-105"
                />
              </div>
              <div className="absolute inset-0 bg-gradient-to-t from-obsidian-950/90 via-obsidian-950/15 to-transparent" />
              <div className="absolute bottom-6 left-6 right-6">
                <p className="text-[11px] uppercase tracking-[0.24em] text-electric-glow">
                  Zone 02
                </p>
                <h3 className="mt-1 font-display text-2xl font-medium text-white">
                  Mobility &amp; Recovery Studio
                </h3>
              </div>
            </motion.div>
          </div>
        </div>
      </section>

      {/* Class Showcase (Real DB Data) */}
      <section id="classes" className="relative border-t border-white/[0.06] bg-obsidian-900/40 py-28">
        <div className="mx-auto max-w-7xl px-6">
          <div className="mb-14 flex flex-col justify-between gap-4 md:flex-row md:items-end">
            <div>
              <p className="text-[11px] font-medium uppercase tracking-[0.26em] text-electric-400">
                Disciplines
              </p>
              <h2 className="mt-3 font-display text-3xl font-semibold tracking-tight text-white sm:text-5xl">
                Signature Classes
              </h2>
            </div>
            <Link
              href={bookHref}
              className="inline-flex items-center gap-2 text-xs font-medium uppercase tracking-[0.18em] text-electric-400 transition hover:text-electric-glow"
            >
              Reserve a Trial
              <ArrowRight className="h-4 w-4" />
            </Link>
          </div>

          <div className="grid gap-6 sm:grid-cols-2 lg:grid-cols-3">
            {classes.map((cls, index) => (
              <motion.article
                key={cls.id}
                initial={{ opacity: 0, y: 20 }}
                whileInView={{ opacity: 1, y: 0 }}
                viewport={{ once: true, amount: 0.2 }}
                transition={{ duration: 0.55, delay: index * 0.06 }}
                className="group glass-subtle flex flex-col overflow-hidden rounded-2xl transition-all duration-300 hover:border-electric-400/35"
              >
                <div className="relative aspect-[16/9] overflow-hidden">
                  <img
                    src={cls.image_url || "/images/studio-cardio.jpg"}
                    alt={cls.name}
                    className="h-full w-full object-cover transition duration-700 group-hover:scale-105"
                  />
                  <div className="absolute inset-0 bg-gradient-to-t from-obsidian-950/90 via-transparent to-transparent" />
                  <span className="absolute left-4 top-4 rounded-full border border-white/15 bg-obsidian-950/75 px-3 py-1 text-[10px] font-medium uppercase tracking-[0.18em] text-slate-200 backdrop-blur-md">
                    {cls.category}
                  </span>
                </div>
                <div className="flex flex-1 flex-col p-6">
                  <div className="flex items-center justify-between gap-2">
                    <h3 className="font-display text-xl font-medium text-white">{cls.name}</h3>
                    <span className="text-[11px] font-medium text-electric-400">
                      {cls.duration_minutes} min
                    </span>
                  </div>
                  <p className="mt-2.5 flex-1 text-sm leading-relaxed text-slate-400">
                    {cls.description}
                  </p>
                  <div className="mt-5 flex items-center justify-between border-t border-white/[0.06] pt-4 text-[11px] uppercase tracking-[0.16em] text-slate-400">
                    <span>{cls.intensity} Intensity</span>
                    <Link
                      href={bookHref}
                      className="inline-flex items-center gap-1 text-white transition hover:text-electric-400"
                    >
                      Explore
                      <ArrowRight className="h-3.5 w-3.5" />
                    </Link>
                  </div>
                </div>
              </motion.article>
            ))}
          </div>

          {/* Upcoming Live Schedules Preview */}
          <div className="mt-20">
            <div className="mb-8 flex items-center justify-between">
              <h3 className="font-display text-2xl font-medium text-white">Upcoming Sessions</h3>
              <span className="text-xs uppercase tracking-[0.18em] text-slate-500">
                Live Schedule
              </span>
            </div>

            {loadingData ? (
              <div className="glass-subtle rounded-2xl p-8 text-center text-sm text-slate-400">
                Loading live schedule...
              </div>
            ) : schedules.length === 0 ? (
              <div className="glass-subtle rounded-2xl border border-dashed border-white/15 p-10 text-center">
                <Calendar className="mx-auto mb-3 h-8 w-8 text-slate-500" />
                <p className="text-sm font-medium text-slate-200">
                  No classes are currently available. Please check again later.
                </p>
              </div>
            ) : (
              <div className="grid gap-4 md:grid-cols-2 lg:grid-cols-3">
                {schedules.slice(0, 6).map((s) => (
                  <div
                    key={s.id}
                    className="glass-subtle flex flex-col justify-between rounded-2xl p-5 transition hover:border-electric-400/30"
                  >
                    <div>
                      <div className="flex items-start justify-between gap-2">
                        <h4 className="font-display text-lg font-medium text-white">
                          {s.class_name}
                        </h4>
                        <span
                          className={`rounded-full px-2.5 py-0.5 text-[10px] font-semibold uppercase tracking-wider ${
                            s.available_spots > 0
                              ? "bg-emerald-500/15 text-emerald-300"
                              : "bg-rose-500/15 text-rose-300"
                          }`}
                        >
                          {s.available_spots > 0 ? `${s.available_spots} open` : "Full"}
                        </span>
                      </div>
                      <p className="mt-1 text-xs text-slate-400">Coach {s.trainer_name}</p>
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
                      </div>
                    </div>
                    <div className="mt-5 flex items-center justify-between border-t border-white/[0.06] pt-3.5">
                      <span className="flex items-center gap-1.5 text-[11px] text-slate-400">
                        <Users className="h-3.5 w-3.5" />
                        {s.available_spots} / {s.capacity} available
                      </span>
                      {s.available_spots > 0 ? (
                        <Link
                          href={bookHref}
                          className="btn-primary !px-4 !py-1.5 !text-[11px]"
                        >
                          Book Your Class
                        </Link>
                      ) : (
                        <span className="rounded-full border border-rose-500/30 bg-rose-500/10 px-3.5 py-1 text-[11px] font-medium uppercase tracking-wider text-rose-300">
                          Full
                        </span>
                      )}
                    </div>
                  </div>
                ))}
              </div>
            )}
          </div>
        </div>
      </section>

      {/* Quick Booking Status Strip */}
      <section className="border-t border-white/[0.06] py-16">
        <div className="mx-auto max-w-4xl px-6">
          <form
            action={`/status`}
            onSubmit={(e) => {
              e.preventDefault();
              const trimmed = statusCode.trim().toUpperCase();
              window.location.href = trimmed
                ? `/status?code=${encodeURIComponent(trimmed)}`
                : "/status";
            }}
            className="glass-panel flex flex-col items-stretch gap-3 rounded-2xl p-4 sm:flex-row sm:items-center sm:p-5"
          >
            <div className="flex flex-1 items-center gap-3 px-2">
              <Search className="h-4 w-4 shrink-0 text-electric-400" />
              <input
                type="text"
                value={statusCode}
                onChange={(e) => setStatusCode(e.target.value)}
                placeholder="Track your booking code (e.g. GYM-8K29P4)"
                className="w-full bg-transparent font-mono text-sm uppercase tracking-wider text-white placeholder-slate-500 outline-none"
              />
            </div>
            <button type="submit" className="btn-secondary !px-6 !py-2.5 !text-xs">
              Check Status
            </button>
          </form>
        </div>
      </section>

      {/* Final Call to Action */}
      <section className="relative overflow-hidden border-t border-white/[0.06] py-32">
        <div className="pointer-events-none absolute inset-0 hairline-grid opacity-50" />
        <div className="pointer-events-none absolute left-1/2 top-1/2 h-[420px] w-[620px] -translate-x-1/2 -translate-y-1/2 rounded-full bg-electric-500/15 blur-[130px]" />

        <div className="relative z-10 mx-auto max-w-4xl px-6 text-center">
          <motion.h2
            initial={{ opacity: 0, y: 20 }}
            whileInView={{ opacity: 1, y: 0 }}
            viewport={{ once: true, amount: 0.4 }}
            transition={{ duration: 0.7 }}
            className="font-display text-4xl font-semibold tracking-tight text-white sm:text-5xl md:text-6xl"
          >
            READY TO START YOUR FITNESS JOURNEY?
          </motion.h2>
          <motion.div
            initial={{ opacity: 0, y: 16 }}
            whileInView={{ opacity: 1, y: 0 }}
            viewport={{ once: true, amount: 0.4 }}
            transition={{ duration: 0.7, delay: 0.14 }}
            className="mt-10"
          >
            <Link href={bookHref} className="btn-primary !px-10 !py-4 !text-sm !tracking-[0.14em] uppercase">
              BOOK YOUR CLASS
              <ArrowRight className="h-4 w-4" />
            </Link>
          </motion.div>
        </div>
      </section>

      {/* Minimal Footer */}
      <footer className="border-t border-white/[0.06] bg-obsidian-950 py-10">
        <div className="mx-auto flex max-w-7xl flex-col items-center justify-between gap-4 px-6 sm:flex-row">
          <BrandLogo size="sm" />
          <div className="flex items-center gap-6 text-xs uppercase tracking-[0.16em] text-slate-500">
            <Link href="/status" className="transition hover:text-slate-300">
              Booking Status
            </Link>
            <Link href="/login" className="transition hover:text-slate-300">
              Member Sign In
            </Link>
            <Link href="/register" className="transition hover:text-slate-300">
              Register
            </Link>
          </div>
          <p className="text-xs text-slate-600">© {new Date().getFullYear()} MONOLITH Club</p>
        </div>
      </footer>
    </div>
  );
}
