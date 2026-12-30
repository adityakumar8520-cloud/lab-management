// Interactive dashboard KPI card with full-card click navigation.

import { Link } from "react-router-dom";
import type { LucideIcon } from "lucide-react";

interface StatCardProps {
  label: string;
  value: string | number;
  hint?: string;
  to?: string;
  icon?: LucideIcon;
  tone?: "navy" | "teal" | "amber" | "emerald" | "slate";
}

const ACCENT_BORDER: Record<NonNullable<StatCardProps["tone"]>, string> = {
  navy: "border-t-navy-900",
  teal: "border-t-teal-600",
  amber: "border-t-amber-500",
  emerald: "border-t-emerald-600",
  slate: "border-t-slate-500",
};

export default function StatCard({
  label,
  value,
  hint,
  to,
  tone = "teal",
}: StatCardProps) {
  const cardBody = (
    <div
      className={`h-full rounded-lg border border-t-4 border-slate-200 bg-white p-4 shadow-sm transition-all ${
        ACCENT_BORDER[tone]
      } ${
        to
          ? "cursor-pointer hover:border-teal-500 hover:bg-slate-50/70 hover:shadow-md"
          : ""
      }`}
    >
      <div className="flex items-center justify-between gap-2">
        <span className="text-xs font-semibold uppercase tracking-wide text-slate-600">
          {label}
        </span>
        {to && (
          <span className="text-[11px] font-semibold text-teal-700 opacity-80">
            Open →
          </span>
        )}
      </div>
      <div className="mt-2 text-2xl font-bold tracking-tight text-navy-900 sm:text-3xl">
        {value}
      </div>
      {hint && <div className="mt-1.5 text-xs text-slate-500">{hint}</div>}
    </div>
  );

  if (to) {
    return (
      <Link to={to} className="block focus:outline-none focus:ring-2 focus:ring-teal-500 rounded-lg">
        {cardBody}
      </Link>
    );
  }

  return cardBody;
}
