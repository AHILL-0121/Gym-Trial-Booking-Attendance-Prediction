"use client";

import React, { useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { LogOut, Menu, X } from "lucide-react";
import { BrandLogo } from "./BrandLogo";
import { dashboardPathForRole, useAuth } from "@/lib/auth-context";

export function Navbar({ transparent = false }: { transparent?: boolean }) {
  const { user, logout } = useAuth();
  const router = useRouter();
  const [mobileOpen, setMobileOpen] = useState(false);

  const handleLogout = async () => {
    await logout();
    router.push("/");
  };

  return (
    <header
      className={`fixed inset-x-0 top-0 z-40 transition-all duration-300 ${
        transparent
          ? "border-b border-white/[0.06] bg-obsidian-950/65 backdrop-blur-xl"
          : "border-b border-white/10 bg-obsidian-950/90 backdrop-blur-xl"
      }`}
    >
      <div className="mx-auto flex h-20 max-w-7xl items-center justify-between px-6">
        <Link href="/" className="shrink-0">
          <BrandLogo size="sm" />
        </Link>

        <nav className="hidden items-center gap-8 text-xs font-medium uppercase tracking-[0.16em] text-slate-300 md:flex">
          <Link href="/#spaces" className="transition hover:text-white">
            Spaces
          </Link>
          <Link href="/#classes" className="transition hover:text-white">
            Classes
          </Link>
          <Link href="/status" className="transition hover:text-white">
            Booking Status
          </Link>
          {user ? (
            <>
              <Link
                href={dashboardPathForRole(user.role)}
                className="text-electric-400 transition hover:text-electric-glow"
              >
                Dashboard
              </Link>
              <button
                onClick={handleLogout}
                className="inline-flex items-center gap-1.5 rounded-full border border-white/15 px-4 py-2 text-[11px] font-medium text-slate-200 transition hover:border-white/35 hover:text-white"
              >
                <LogOut className="h-3.5 w-3.5" />
                Sign Out
              </button>
            </>
          ) : (
            <div className="flex items-center gap-3">
              <Link
                href="/login"
                className="px-3 py-2 text-slate-300 transition hover:text-white"
              >
                Sign In
              </Link>
              <Link href="/register" className="btn-primary !px-5 !py-2.5 !text-xs">
                Book a Class
              </Link>
            </div>
          )}
        </nav>

        <button
          onClick={() => setMobileOpen((prev) => !prev)}
          className="rounded-lg border border-white/10 p-2 text-slate-200 md:hidden"
          aria-label="Toggle navigation menu"
        >
          {mobileOpen ? <X className="h-5 w-5" /> : <Menu className="h-5 w-5" />}
        </button>
      </div>

      {mobileOpen && (
        <div className="border-t border-white/10 bg-obsidian-950/95 px-6 py-5 md:hidden">
          <div className="flex flex-col gap-4 text-xs font-medium uppercase tracking-[0.16em] text-slate-300">
            <Link href="/#spaces" onClick={() => setMobileOpen(false)}>
              Spaces
            </Link>
            <Link href="/#classes" onClick={() => setMobileOpen(false)}>
              Classes
            </Link>
            <Link href="/status" onClick={() => setMobileOpen(false)}>
              Booking Status
            </Link>
            {user ? (
              <>
                <Link
                  href={dashboardPathForRole(user.role)}
                  onClick={() => setMobileOpen(false)}
                  className="text-electric-400"
                >
                  Dashboard ({user.role})
                </Link>
                <button
                  onClick={handleLogout}
                  className="mt-2 inline-flex items-center justify-center gap-2 rounded-full border border-white/15 px-4 py-2.5 text-white"
                >
                  <LogOut className="h-3.5 w-3.5" />
                  Sign Out
                </button>
              </>
            ) : (
              <div className="mt-2 flex flex-col gap-3">
                <Link
                  href="/login"
                  onClick={() => setMobileOpen(false)}
                  className="btn-secondary w-full"
                >
                  Sign In
                </Link>
                <Link
                  href="/register"
                  onClick={() => setMobileOpen(false)}
                  className="btn-primary w-full"
                >
                  Book a Class
                </Link>
              </div>
            )}
          </div>
        </div>
      )}
    </header>
  );
}
