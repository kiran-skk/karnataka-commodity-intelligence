"use client";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { COMMODITIES, useCommodity } from "./CommodityContext";

const PAGES = [
  { href: "/", label: "Overview" },
  { href: "/history", label: "History" },
  { href: "/compare", label: "Markets" },
  { href: "/varieties", label: "Varieties" },
  { href: "/seasonal", label: "Seasonal" },
  { href: "/cross", label: "Cross-commodity" },
  { href: "/explorer", label: "Data Explorer" },
  { href: "/health", label: "Data Health" },
];

export default function Nav() {
  const path = usePathname();
  const { commodity, setCommodity } = useCommodity();
  return (
    <header className="sticky top-0 z-20 border-b border-neutral-200 bg-white/95 backdrop-blur">
      <div className="mx-auto max-w-6xl px-4 pt-3">
        <div className="flex items-start justify-between gap-3">
          <div>
            <h1 className="text-[15px] font-bold leading-tight tracking-tight text-neutral-900 sm:text-lg">
              KARNATAKA AGRICULTURAL COMMODITY INTELLIGENCE
            </h1>
            <p className="text-xs text-neutral-500">Daily Prices | Historical Trends | Market Analytics</p>
          </div>
        </div>
        <div className="mt-3 flex gap-2 overflow-x-auto pb-2 no-scrollbar" role="tablist" aria-label="Commodity">
          {COMMODITIES.map((c) => (
            <button
              key={c.slug}
              onClick={() => setCommodity(c.slug)}
              className={`shrink-0 rounded-full border px-3 py-1.5 text-sm ${
                commodity === c.slug
                  ? "border-emerald-800 bg-emerald-800 text-white"
                  : "border-neutral-300 bg-white text-neutral-700"
              }`}
            >
              {c.name}
            </button>
          ))}
        </div>
        <nav className="-mb-px flex gap-4 overflow-x-auto no-scrollbar text-sm">
          {PAGES.map((p) => (
            <Link
              key={p.href}
              href={p.href}
              className={`shrink-0 border-b-2 py-2 ${
                path === p.href ? "border-emerald-800 font-semibold text-emerald-900" : "border-transparent text-neutral-600"
              }`}
            >
              {p.label}
            </Link>
          ))}
        </nav>
      </div>
    </header>
  );
}
