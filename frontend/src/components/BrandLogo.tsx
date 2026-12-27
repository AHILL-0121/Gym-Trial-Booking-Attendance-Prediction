"use client";

import React from "react";

export function BrandLogo({ size = "md" }: { size?: "sm" | "md" | "lg" }) {
  const textSize =
    size === "lg"
      ? "text-3xl tracking-[0.28em]"
      : size === "sm"
      ? "text-sm tracking-[0.22em]"
      : "text-base tracking-[0.24em]";

  return (
    <span className={`inline-flex items-center gap-3 font-display font-semibold uppercase text-white ${textSize}`}>
      <span className="relative flex h-7 w-7 items-center justify-center rounded-md border border-electric-400/50 bg-obsidian-900/90 shadow-electric">
        <span className="h-3.5 w-[2px] bg-electric-400" />
        <span className="mx-[2px] h-5 w-[2px] bg-white" />
        <span className="h-3.5 w-[2px] bg-electric-400" />
      </span>
      <span>MONOLITH</span>
    </span>
  );
}
