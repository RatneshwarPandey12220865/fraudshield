import type { HTMLAttributes } from "react";
import { cn } from "../../lib/utils";

const tones = {
  gray: "bg-slate-100 text-slate-700",
  blue: "bg-blue-100 text-blue-700",
  green: "bg-emerald-100 text-emerald-700",
  yellow: "bg-amber-100 text-amber-800",
  red: "bg-red-100 text-red-700",
  purple: "bg-violet-100 text-violet-700",
} as const;

export type Tone = keyof typeof tones;

export function Badge({ tone = "gray", className, ...props }: HTMLAttributes<HTMLSpanElement> & { tone?: Tone }) {
  return (
    <span
      className={cn("inline-flex items-center rounded-full px-2 py-0.5 text-xs font-medium", tones[tone], className)}
      {...props}
    />
  );
}

/** Map common status / severity strings to a colour. */
export function toneFor(value: string): Tone {
  const v = value.toLowerCase();
  if (["completed", "processed", "resolved", "confirmed", "approved", "paid", "low", "active", "closed"].includes(v)) return "green";
  if (["failed", "rejected", "high", "overdue", "confirmed_fraud", "defaulted"].includes(v)) return "red";
  if (["running", "investigating", "under_review", "medium", "partially_paid", "submitted"].includes(v)) return "yellow";
  if (["queued", "pending", "open", "auto"].includes(v)) return "blue";
  return "gray";
}
