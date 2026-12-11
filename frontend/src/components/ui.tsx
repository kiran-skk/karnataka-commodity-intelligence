"use client";
import { ReactNode } from "react";

export function Card({ title, children, note }: { title?: string; children: ReactNode; note?: ReactNode }) {
  return (
    <section className="min-w-0 overflow-hidden rounded-xl border border-neutral-200 bg-white p-4 shadow-sm">
      {title && <h2 className="mb-3 text-sm font-semibold text-neutral-800">{title}</h2>}
      {children}
      {note && <p className="mt-2 text-xs text-neutral-500">{note}</p>}
    </section>
  );
}

export function Stat({ label, value, sub, tone }: { label: string; value: ReactNode; sub?: ReactNode; tone?: "up" | "down" }) {
  return (
    <div className="rounded-xl border border-neutral-200 bg-white p-3">
      <div className="text-xs text-neutral-500">{label}</div>
      <div className={`mt-1 text-lg font-semibold tabular-nums ${tone === "up" ? "text-emerald-700" : tone === "down" ? "text-red-700" : "text-neutral-900"}`}>
        {value}
      </div>
      {sub && <div className="mt-0.5 text-xs text-neutral-500">{sub}</div>}
    </div>
  );
}

export function Loading() {
  return <div className="py-8 text-center text-sm text-neutral-500">Loading…</div>;
}

export function Empty({ children }: { children: ReactNode }) {
  return <div className="rounded-lg border border-dashed border-neutral-300 p-6 text-center text-sm text-neutral-600">{children}</div>;
}

export function ErrorBox({ error }: { error: unknown }) {
  const msg = error instanceof Error ? error.message : String(error);
  return <div className="rounded-lg border border-red-200 bg-red-50 p-3 text-sm text-red-800">{msg}</div>;
}

export function Select({ label, value, onChange, options }: {
  label: string; value: string; onChange: (v: string) => void; options: { value: string; label: string }[];
}) {
  return (
    <label className="flex min-w-0 flex-col gap-1 text-xs text-neutral-600">
      {label}
      <select value={value} onChange={(e) => onChange(e.target.value)}
        className="w-full rounded-lg border border-neutral-300 bg-white px-2 py-2 text-sm text-neutral-900">
        {options.map((o) => <option key={o.value} value={o.value}>{o.label}</option>)}
      </select>
    </label>
  );
}

export const PERIODS = [
  { value: "1y", label: "1 year" },
  { value: "3y", label: "3 years" },
  { value: "5y", label: "5 years" },
  { value: "all", label: "All available history" },
];

export function PageTitle({ title, desc }: { title: string; desc?: string }) {
  return (
    <div className="mb-4">
      <h2 className="text-xl font-semibold text-neutral-900">{title}</h2>
      {desc && <p className="text-sm text-neutral-600">{desc}</p>}
    </div>
  );
}
