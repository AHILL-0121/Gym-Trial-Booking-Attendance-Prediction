"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { FormEvent, useEffect, useState } from "react";
import { z } from "zod";
import {
  AlertCircle,
  ArrowLeft,
  Dumbbell,
  KeyRound,
  Lock,
  Mail,
  ShieldCheck,
} from "lucide-react";
import { useAuth } from "@/components/auth-provider";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import {
  ApiError,
  DemoAccountInfo,
  fetchAuthMeta,
  formatRoleLabel,
  roleHomePath,
} from "@/lib/api";

const loginSchema = z.object({
  email: z.string().trim().email("Enter a valid staff email address."),
  password: z.string().min(6, "Password must be at least 6 characters."),
});

const DEMO_PASSWORDS: Record<string, string> = {
  manager: "Manager@123",
  front_desk: "FrontDesk@123",
  trainer: "Trainer@123",
};

export default function LoginPage() {
  const { user, loading, login } = useAuth();
  const router = useRouter();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [demoAccounts, setDemoAccounts] = useState<DemoAccountInfo[]>([]);

  useEffect(() => {
    if (!loading && user) {
      router.replace(roleHomePath(user.role));
    }
  }, [loading, user, router]);

  useEffect(() => {
    let active = true;
    fetchAuthMeta()
      .then((meta) => {
        if (active) setDemoAccounts(meta.demo_accounts);
      })
      .catch(() => {
        if (active) setDemoAccounts([]);
      });
    return () => {
      active = false;
    };
  }, []);

  async function handleSubmit(event: FormEvent) {
    event.preventDefault();
    setError(null);
    const parsed = loginSchema.safeParse({ email, password });
    if (!parsed.success) {
      setError(parsed.error.issues[0]?.message || "Please check your credentials.");
      return;
    }

    setSubmitting(true);
    try {
      const profile = await login(parsed.data.email, parsed.data.password);
      router.push(roleHomePath(profile.role));
    } catch (err) {
      setError(
        err instanceof ApiError
          ? err.message
          : "Unable to connect to the authentication server."
      );
    } finally {
      setSubmitting(false);
    }
  }

  function applyDemoAccount(account: DemoAccountInfo) {
    setEmail(account.email);
    setPassword(DEMO_PASSWORDS[account.role] || "");
    setError(null);
  }

  return (
    <div className="grid-backdrop flex min-h-screen flex-col items-center justify-center px-4 py-10">
      <div className="w-full max-w-4xl">
        <div className="mb-6 flex items-center justify-between">
          <Link
            href="/"
            className="inline-flex items-center gap-2 text-sm text-slate-400 transition hover:text-white"
          >
            <ArrowLeft className="h-4 w-4" />
            Back to Public Site
          </Link>
          <Badge variant="default">
            <ShieldCheck className="h-3.5 w-3.5" />
            Argon2id + HttpOnly JWT
          </Badge>
        </div>

        <div className="grid gap-6 lg:grid-cols-5">
          {/* Login Card */}
          <div className="glass-panel electric-glow rounded-2xl p-7 lg:col-span-3">
            <div className="flex items-center gap-3">
              <span className="flex h-10 w-10 items-center justify-center rounded-xl bg-gradient-to-br from-blue-600 to-sky-400">
                <Dumbbell className="h-5 w-5 text-white" />
              </span>
              <div>
                <h1 className="text-xl font-bold text-white">Staff Sign In</h1>
                <p className="text-xs text-slate-400">
                  Access Front Desk, Trainer, or Manager workspace
                </p>
              </div>
            </div>

            <form onSubmit={handleSubmit} className="mt-6 space-y-4">
              {error && (
                <div className="flex items-start gap-2.5 rounded-xl border border-rose-500/30 bg-rose-500/10 p-3.5 text-sm text-rose-200">
                  <AlertCircle className="mt-0.5 h-4 w-4 shrink-0" />
                  <span>{error}</span>
                </div>
              )}

              <div>
                <label
                  htmlFor="email"
                  className="mb-1.5 block text-xs font-medium uppercase tracking-wider text-slate-300"
                >
                  Staff Email
                </label>
                <div className="relative">
                  <Mail className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-500" />
                  <input
                    id="email"
                    type="email"
                    autoComplete="email"
                    value={email}
                    onChange={(e) => setEmail(e.target.value)}
                    placeholder="manager@apexpulse.local"
                    className="h-11 w-full rounded-lg border border-slate-700/80 bg-slate-950/80 pl-10 pr-3 text-sm text-white placeholder:text-slate-500 focus:border-sky-500 focus:outline-none focus:ring-2 focus:ring-sky-500/25"
                    required
                  />
                </div>
              </div>

              <div>
                <label
                  htmlFor="password"
                  className="mb-1.5 block text-xs font-medium uppercase tracking-wider text-slate-300"
                >
                  Password
                </label>
                <div className="relative">
                  <Lock className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-500" />
                  <input
                    id="password"
                    type="password"
                    autoComplete="current-password"
                    value={password}
                    onChange={(e) => setPassword(e.target.value)}
                    placeholder="Enter your password"
                    className="h-11 w-full rounded-lg border border-slate-700/80 bg-slate-950/80 pl-10 pr-3 text-sm text-white placeholder:text-slate-500 focus:border-sky-500 focus:outline-none focus:ring-2 focus:ring-sky-500/25"
                    required
                  />
                </div>
              </div>

              <Button type="submit" size="lg" className="w-full" disabled={submitting}>
                <KeyRound className="h-4 w-4" />
                {submitting ? "Signing in…" : "Sign In Securely"}
              </Button>
            </form>

            <p className="mt-5 text-xs text-slate-500">
              Visitors booking a free trial do not need an account. Public booking flow connects in Phase 3.
            </p>
          </div>

          {/* Local Demo Accounts Panel */}
          <div className="glass-panel rounded-2xl p-6 lg:col-span-2">
            <h2 className="text-sm font-semibold text-white">Local Demo Accounts</h2>
            <p className="mt-1 text-xs text-slate-400">
              Click any role below to fill credentials for local development testing.
            </p>

            <div className="mt-4 space-y-2.5">
              {demoAccounts.length === 0 ? (
                <p className="text-xs text-slate-500">
                  Demo accounts are unavailable or backend is offline.
                </p>
              ) : (
                demoAccounts.map((acc) => (
                  <button
                    key={acc.email}
                    type="button"
                    onClick={() => applyDemoAccount(acc)}
                    className="w-full rounded-xl border border-slate-800 bg-slate-950/60 p-3 text-left transition hover:border-sky-500/50 hover:bg-slate-900/90 cursor-pointer"
                  >
                    <div className="flex items-center justify-between gap-2">
                      <span className="text-xs font-semibold text-white">{acc.full_name}</span>
                      <Badge variant="default">{formatRoleLabel(acc.role)}</Badge>
                    </div>
                    <p className="mt-1 font-mono text-[11px] text-sky-300">{acc.email}</p>
                    <p className="mt-1 text-[11px] text-slate-400">{acc.note}</p>
                  </button>
                ))
              )}
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}
