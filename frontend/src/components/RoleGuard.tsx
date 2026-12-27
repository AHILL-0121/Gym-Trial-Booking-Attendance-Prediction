"use client";

import React, { useEffect } from "react";
import { useRouter } from "next/navigation";
import { Loader2, ShieldAlert } from "lucide-react";
import { dashboardPathForRole, useAuth } from "@/lib/auth-context";
import type { RoleName } from "@/lib/types";
import Link from "next/link";

export function RoleGuard({
  allowedRoles,
  children,
}: {
  allowedRoles: RoleName[];
  children: React.ReactNode;
}) {
  const { user, loading } = useAuth();
  const router = useRouter();

  useEffect(() => {
    if (!loading && !user) {
      router.replace("/login");
    }
  }, [loading, user, router]);

  if (loading || !user) {
    return (
      <div className="flex min-h-screen items-center justify-center bg-obsidian-950">
        <div className="flex items-center gap-3 text-sm tracking-wide text-slate-400">
          <Loader2 className="h-5 w-5 animate-spin text-electric-400" />
          <span>Verifying session...</span>
        </div>
      </div>
    );
  }

  if (!allowedRoles.includes(user.role)) {
    return (
      <div className="flex min-h-screen items-center justify-center bg-obsidian-950 px-6">
        <div className="glass-panel max-w-md rounded-2xl p-8 text-center">
          <ShieldAlert className="mx-auto mb-4 h-10 w-10 text-rose-400" />
          <h1 className="font-display text-xl font-semibold text-white">Access Restricted</h1>
          <p className="mt-2 text-sm text-slate-400">
            Your account role ({user.role}) does not have permission to view this workspace.
          </p>
          <Link href={dashboardPathForRole(user.role)} className="btn-primary mt-6 w-full">
            Return to Your Dashboard
          </Link>
        </div>
      </div>
    );
  }

  return <>{children}</>;
}
