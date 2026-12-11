"use client";
import {
  Bar, BarChart, CartesianGrid, Legend, Line, LineChart, ReferenceLine, ResponsiveContainer, Tooltip, XAxis, YAxis,
} from "recharts";
import { formatDate, formatINR, formatINRCompact, formatPct } from "@/lib/inr";

// Validated categorical palette (reference instance, light mode), fixed order.
export const SERIES = ["#257de0", "#f47230", "#00b894", "#f2a600", "#6a4ce2"];
export const PRIMARY = "#166534"; // brand deep green for single-series price lines

type LineSpec = { key: string; name: string; color: string; dashed?: boolean };

const axisTick = { fontSize: 11, fill: "#525252" };

export function TimeLineChart({ data, lines, xKey = "arrival_date", unit = "inr", height = 260 }: {
  data: Record<string, unknown>[]; lines: LineSpec[]; xKey?: string; unit?: "inr" | "pct" | "index"; height?: number;
}) {
  const fmtY = (v: number) => (unit === "inr" ? formatINRCompact(v) : unit === "pct" ? `${v.toFixed(0)}%` : v.toFixed(0));
  const fmtTip = (v: number) => (unit === "inr" ? formatINR(v) : unit === "pct" ? formatPct(v) : v.toFixed(1));
  return (
    <div style={{ height }} className="w-full">
      <ResponsiveContainer>
        <LineChart data={data} margin={{ top: 8, right: 8, left: 0, bottom: 0 }}>
          <CartesianGrid stroke="#ececec" vertical={false} />
          <XAxis dataKey={xKey} tick={axisTick} tickFormatter={(d) => String(d).slice(0, 7)} minTickGap={40} />
          <YAxis tick={axisTick} tickFormatter={fmtY} width={unit === "inr" ? 78 : 44} domain={["auto", "auto"]} />
          {unit === "index" && <ReferenceLine y={100} stroke="#a3a3a3" strokeDasharray="4 4" />}
          <Tooltip
            formatter={(v, n) => [typeof v === "number" ? fmtTip(v) : "—", n]}
            labelFormatter={(l) => formatDate(String(l))}
            contentStyle={{ fontSize: 12, borderRadius: 8 }}
          />
          {lines.length > 1 && <Legend wrapperStyle={{ fontSize: 12 }} />}
          {lines.map((l) => (
            <Line key={l.key} dataKey={l.key} name={l.name} stroke={l.color} strokeWidth={2} dot={false}
              strokeDasharray={l.dashed ? "5 4" : undefined} connectNulls={false} isAnimationActive={false} />
          ))}
        </LineChart>
      </ResponsiveContainer>
    </div>
  );
}

export function HBarChart({ data, xKey, yKey, unit = "inr", height }: {
  data: Record<string, unknown>[]; xKey: string; yKey: string; unit?: "inr" | "pct" | "index"; height?: number;
}) {
  const fmt = (v: number) => (unit === "inr" ? formatINR(v) : unit === "pct" ? formatPct(v) : v.toFixed(1));
  return (
    <div style={{ height: height ?? Math.max(160, data.length * 30 + 40) }} className="w-full">
      <ResponsiveContainer>
        <BarChart data={data} layout="vertical" margin={{ top: 4, right: 12, left: 4, bottom: 4 }}>
          <CartesianGrid stroke="#ececec" horizontal={false} />
          <XAxis type="number" tick={axisTick} tickFormatter={(v) => (unit === "inr" ? formatINRCompact(v) : String(Math.round(v)))} />
          <YAxis type="category" dataKey={yKey} tick={axisTick} width={110} />
          <Tooltip formatter={(v) => [typeof v === "number" ? fmt(v) : "—", ""]} contentStyle={{ fontSize: 12, borderRadius: 8 }} />
          <Bar dataKey={xKey} fill={PRIMARY} radius={[0, 4, 4, 0]} isAnimationActive={false} />
        </BarChart>
      </ResponsiveContainer>
    </div>
  );
}
