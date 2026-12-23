"use client";

import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useEffect } from "react";
import {
  BarChart3,
  BrainCircuit,
  ClipboardCheck,
  Dumbbell,
  Home,
  Inbox,
  LayoutDashboard,
  LogOut,
  MessageSquareText,
  Settings2,
  ShieldAlert,
  UserCheck,
} from "lucide-react";
import { useAuth } from "@/components/auth-provider";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { UserRole, formatRoleLabel, roleHomePath } from "@/lib/api";

interface DashboardShellProps {
  allowedRoles: UserRole[];
  title: string;
  subtitle: string;
  children: React.ReactNode;
}

const NAV_ITEMS: {
  href: string;
  label: string;
  roles: UserRole[];
  icon: typeof LayoutDashboard;
}[] = [
  {
    href: "/dashboard/front-desk",
    label: "Front Desk",
    roles: ["front_desk", "manager"],
    icon: ClipboardCheck,
  },
  {
    href: "/dashboard/front-desk/outbox",
    label: "Message Outbox",
    roles: ["front_desk", "manager"],
    icon: Inbox,
  },
  {
    href: "/dashboard/followups",
    label: "Outcomes & Follow-Ups",
    roles: ["front_desk", "manager"],
    icon: MessageSquareText,
  },
  {
    href: "/dashboard/ai-insights",
    label: "AI Insights",
    roles: ["front_desk", "manager"],
    icon: BrainCircuit,
  },
  {
    href: "/dashboard/trainer",
    label: "Trainer Portal",
    roles: ["trainer", "manager"],
    icon: UserCheck,
  },
  {
    href: "/dashboard/manager",
    label: "Manager HQ",
    roles: ["manager"],
    icon: BarChart3,
  },
  {
    href: "/dashboard/manager/analytics",
    label: "Analytics Charts",
    roles: ["manager"],
    icon: LayoutDashboard,
  },
  {
    href: "/dashboard/manager/operations",
    label: "Gym Operations",
    roles: ["manager"],
    icon: Settings2,
  },
];

export function DashboardShell({
  allowedRoles,
  title,
  subtitle,
  children,
}: DashboardShellProps) {
  const { user, loading, logout } = useAuth();
  const router = useRouter();
  const pathname = usePathname();

  useEffect(() => {
    if (!loading && !user) {
      router.replace("/login");
    }
  }, [loading, user, router]);

  if (loading) {
    return (
      <div className="flex min-h-screen items-center justify-center bg-[#06070a] text-slate-300">
        <div className="glass-panel rounded-xl px-6 py-4 text-sm">
          Verifying secure session…
        </div>
      </div>
    );
  }

  if (!user) {
    return null;
  }

  const isAuthorized = allowedRoles.includes(user.role);

  if (!isAuthorized) {
    return (
      <div className="flex min-h-screen items-center justify-center p-6">
        <div className="glass-panel max-w-md rounded-2xl p-8 text-center">
          <div className="mx-auto flex h-12 w-12 items-center justify-center rounded-xl border border-rose-500/30 bg-rose-500/10 text-rose-400">
            <ShieldAlert className="h-6 w-6" />
          </div>
          <h1 className="mt-4 text-xl font-semibold text-white">Access Restricted</h1>
          <p className="mt-2 text-sm text-slate-400">
            Your account role ({formatRoleLabel(user.role)}) does not have permission to view this dashboard.
          </p>
          <div className="mt-6 flex justify-center gap-3">
            <Link
              href={roleHomePath(user.role)}
              className="inline-flex h-10 items-center rounded-lg bg-sky-600 px-4 text-sm font-medium text-white transition hover:bg-sky-500"
            >
              Go to My Dashboard
            </Link>
            <Button
              variant="secondary"
              onClick={async () => {
                await logout();
                router.push("/login");
              }}
            >
              Sign Out
            </Button>
          </div>
        </div>
      </div>
    );
  }

  const visibleNav = NAV_ITEMS.filter((item) => item.roles.includes(user.role));

  return (
    <div className="min-h-screen lg:flex">
      {/* Sidebar */}
      <aside className="border-b border-slate-800/80 bg-[#080a10]/95 lg:sticky lg:top-0 lg:flex lg:h-screen lg:w-64 lg:flex-col lg:border-b-0 lg:border-r">
        <div className="flex items-center justify-between px-5 py-4 lg:border-b lg:border-slate-800/80">
          <Link href="/" className="flex items-center gap-2.5 text-white">
            <span className="flex h-9 w-9 items-center justify-center rounded-xl bg-gradient-to-br from-blue-600 to-sky-400">
              <Dumbbell className="h-5 w-5 text-white" />
            </span>
            <div className="leading-tight">
              <span className="block text-sm font-bold tracking-wide">APEX PULSE</span>
              <span className="block text-[10px] font-medium uppercase tracking-widest text-sky-400">
                Staff Console
              </span>
            </div>
          </Link>
          <Badge variant="default" className="lg:hidden">
            {formatRoleLabel(user.role)}
          </Badge>
        </div>

        <nav className="flex gap-2 overflow-x-auto px-4 py-3 lg:flex-1 lg:flex-col lg:py-5">
          {visibleNav.map((item) => {
            const Icon = item.icon;
            const active = pathname === item.href;
            return (
              <Link
                key={item.href}
                href={item.href}
                className={`flex shrink-0 items-center gap-2.5 rounded-lg px-3 py-2.5 text-sm font-medium transition ${
                  active
                    ? "border border-sky-500/30 bg-sky-500/15 text-sky-200"
                    : "text-slate-400 hover:bg-slate-800/60 hover:text-white"
                }`}
              >
                <Icon className="h-4 w-4" />
                {item.label}
              </Link>
            );
          })}

          <Link
            href="/"
            className="flex shrink-0 items-center gap-2.5 rounded-lg px-3 py-2.5 text-sm font-medium text-slate-400 transition hover:bg-slate-800/60 hover:text-white"
          >
            <Home className="h-4 w-4" />
            Public Site
          </Link>
        </nav>

        <div className="hidden border-t border-slate-800/80 p-4 lg:block">
          <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-3">
            <div className="flex items-center justify-between gap-2">
              <p className="truncate text-sm font-medium text-white">{user.full_name}</p>
              <Badge variant="success">{formatRoleLabel(user.role)}</Badge>
            </div>
            <p className="mt-0.5 truncate text-xs text-slate-400">{user.email}</p>
            <Button
              size="sm"
              variant="secondary"
              className="mt-3 w-full"
              onClick={async () => {
                await logout();
                router.push("/login");
              }}
            >
              <LogOut className="h-3.5 w-3.5" />
              Sign Out
            </Button>
          </div>
        </div>
      </aside>

      {/* Main Content */}
      <main className="flex-1">
        <header className="border-b border-slate-800/70 bg-[#06070a]/75 px-4 py-5 backdrop-blur-xl sm:px-8">
          <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
            <div>
              <h1 className="text-2xl font-bold tracking-tight text-white">{title}</h1>
              <p className="mt-0.5 text-sm text-slate-400">{subtitle}</p>
            </div>
            <div className="flex items-center gap-2.5">
              <Badge variant="default" className="hidden lg:inline-flex">
                Signed in as {formatRoleLabel(user.role)}
              </Badge>
              <Button
                size="sm"
                variant="secondary"
                className="lg:hidden"
                onClick={async () => {
                  await logout();
                  router.push("/login");
                }}
              >
                <LogOut className="h-3.5 w-3.5" />
                Sign Out
              </Button>
            </div>
          </div>
        </header>

        <div className="px-4 py-6 sm:px-8">{children}</div>
      </main>
    </div>
  );
}
