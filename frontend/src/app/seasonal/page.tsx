"use client";
import { useEffect, useState } from "react";
import { api, seriesParams } from "@/lib/api";
import { formatDate, formatINR, formatPct } from "@/lib/inr";
import { SeriesSelect, useSeries } from "@/components/SeriesPicker";
import { PRIMARY, SERIES, TimeLineChart } from "@/components/charts";
import { Card, Empty, ErrorBox, Loading, PageTitle, Stat } from "@/components/ui";
import { Bar, BarChart, CartesianGrid, ReferenceLine, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";

const MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
type Resp = {
  seasonal_index: { month: number; seasonal_index: number; years: number }[];
  monthly: { month: string; avg_price: number; mom_pct: number | null; yoy_pct: number | null }[];
  extremes: { max_price?: number; max_date?: string; min_price?: number; min_date?: string };
};

export default function Seasonal() {
  const ser = useSeries();
  const s = ser.series;
  const [data, setData] = useState<Resp | null>(null);
  const [vol, setVol] = useState<{ series: Record<string, number | string | null>[] } | null>(null);
  const [error, setError] = useState<unknown>(null);
  useEffect(() => {
    if (!s) return;
    setData(null);
    api<Resp>("/api/analytics/seasonality", { ...seriesParams(s), period: "all" }).then(setData).catch(setError);
    api<{ series: Record<string, number | string | null>[] }>("/api/analytics/volatility", { ...seriesParams(s), period: "all", window: 30 }).then(setVol).catch(setError);
  }, [s]);

  const idx = (data?.seasonal_index ?? []).map((r) => ({ ...r, name: MONTHS[r.month - 1] }));
  return (
    <div className="space-y-4">
      <PageTitle title="Seasonal Analysis" desc="Seasonal index: each month's average as % of that year's average, averaged across years (100 = typical)." />
      <SeriesSelect state={ser} />
      {error ? <ErrorBox error={error} /> : null}
      {s && !data && !error && <Loading />}
      {data && (data.monthly.length < 13 ? <Empty>Seasonality needs more than a year of data for this product.</Empty> : (
        <>
          <div className="grid grid-cols-2 gap-3">
            <Stat label="All-time high" value={formatINR(data.extremes.max_price)} sub={formatDate(data.extremes.max_date)} />
            <Stat label="All-time low" value={formatINR(data.extremes.min_price)} sub={formatDate(data.extremes.min_date)} />
          </div>
          <Card title="Monthly seasonal index (100 = annual average)">
            <div className="h-64">
              <ResponsiveContainer>
                <BarChart data={idx}>
                  <CartesianGrid stroke="#ececec" vertical={false} />
                  <XAxis dataKey="name" tick={{ fontSize: 11 }} />
                  <YAxis domain={["auto", "auto"]} tick={{ fontSize: 11 }} width={40} />
                  <ReferenceLine y={100} stroke="#a3a3a3" strokeDasharray="4 4" />
                  <Tooltip formatter={(v, _n, p) => [`${Number(v).toFixed(1)} (${(p.payload as { years: number }).years} yrs)`, "Index"]} />
                  <Bar dataKey="seasonal_index" fill={PRIMARY} radius={[4, 4, 0, 0]} isAnimationActive={false} />
                </BarChart>
              </ResponsiveContainer>
            </div>
          </Card>
          <Card title="Year-on-year and month-on-month change (%)">
            <TimeLineChart data={data.monthly} xKey="month" unit="pct" lines={[
              { key: "yoy_pct", name: "Year-on-year", color: SERIES[0] },
              { key: "mom_pct", name: "Month-on-month", color: SERIES[1] },
            ]} />
          </Card>
          {vol && (
            <Card title="Rolling volatility (30 observations, %)">
              <TimeLineChart data={vol.series} unit="pct" lines={[{ key: "volatility_30", name: "Volatility", color: PRIMARY }]} />
            </Card>
          )}
          <Card title="Monthly averages">
            <div className="max-h-80 overflow-auto"><table className="data"><thead><tr><th>Month</th><th className="num">Average</th><th className="num">MoM</th><th className="num">YoY</th></tr></thead>
              <tbody>{[...data.monthly].reverse().map((m) => <tr key={m.month}><td>{m.month.slice(0, 7)}</td><td className="num">{formatINR(m.avg_price)}</td><td className="num">{formatPct(m.mom_pct)}</td><td className="num">{formatPct(m.yoy_pct)}</td></tr>)}</tbody></table></div>
          </Card>
        </>
      ))}
    </div>
  );
}
