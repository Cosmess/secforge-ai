import type { ReactNode } from "react";

import { cn } from "../../lib/cn";

export type Tone = "neutral" | "good" | "bad" | "warn" | "info" | "muted";

const TONES: Record<Tone, string> = {
  neutral: "border-zinc-600 bg-zinc-800 text-zinc-200",
  good: "border-emerald-700 bg-emerald-950 text-emerald-300",
  bad: "border-red-700 bg-red-950 text-red-300",
  warn: "border-amber-700 bg-amber-950 text-amber-300",
  info: "border-sky-700 bg-sky-950 text-sky-300",
  muted: "border-zinc-700 bg-zinc-900 text-zinc-400",
};

export function Badge({ tone = "neutral", children }: { tone?: Tone; children: ReactNode }) {
  return (
    <span
      className={cn(
        "inline-flex items-center rounded border px-1.5 py-0.5 font-mono text-[11px] uppercase",
        "tracking-wide",
        TONES[tone],
      )}
    >
      {children}
    </span>
  );
}
