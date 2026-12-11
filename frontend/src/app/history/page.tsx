"use client";
import { useEffect, useState } from "react";
import { api, seriesParams } from "@/lib/api";
import { formatDate, formatINR, formatPct, UNIT_LABEL } from "@/lib/inr";
import { SeriesSelect, useSeries } from "@/components/SeriesPicker";
import { PRIMARY, SERIES, TimeLineChart } from "@/components/charts";
import { Card, Empty, ErrorBox, Loading, PageTitle, PERIODS, Select, Stat } from "@/components/ui";

type Resp = {
  series: Record<string, number | string | null>[];
  monthly: { month: string; avg_price: number; observations: number; mom_pct: number | null; yoy_pct: number | null }[];
  annual: { year: number; avg_price: number; min_price: number; max_price: number; observations: number }[];
  extremes: { max_price?: number; max_date?: string; min_price?: number; min_date?: string };
};
type Market = { market_name: string; district: string };

export default function History() {
  const ser = useSeries();
  const [period, setPeriod] = useState("5y");
  const [district, setDistrict] = useState("");
  const [market, setMarket] = useState("");
  const [markets, setMarkets] = useState<Market[]>([]);
  const [data, setData] = useState<Resp | null>(null);
  const [error, setError] = useState<unknown>(null);
  const s = ser.series;

  useEffect(() => {
    if (s) api<Market[]>("/api/markets", { commodity: s.commodity }).then(setMarkets).catch(setError);
  }, [s]);
  useEffect(() => {
    if (!s) return;
    setData(null);
    setError(null);
    api<Resp>("/api/analytics/moving-averages", { ...seriesParams(s), period, district, market }).then(setData).catch(setError);
  }, [s, period, district, market]);

  const districts = [...new Set(markets.map((m) => m.district))].filter(Boolean).sort();
  const mkts = [...new Set(markets.filter((m) => !district || m.district === district).map((m) => m.market_name))].sort();
  const unit = s ? UNIT_LABEL[s.normalised_unit] : "";

  return (
    <div className="space-y-4">
      <PageTitle title="Historical Price Analysis" desc="Moving averages count reported trading observations, not calendar days." />
      <SeriesSelect state={ser} />
      <div className="grid grid-cols-2 gap-3 md:grid-cols-3">
        <Select label="Date range" value={period} onChange={setPeriod} options={PERIODS} />
        <Select label="District" value={district} onChange={(v) => { setDistrict(v); setMarket(""); }}
          options={[{ value: "", label: "All districts" }, ...districts.map((d) => ({ value: d, label: d }))]} />
        <Select label="Market" value={market} onChange={setMarket}
          options={[{ value: "", label: "All markets (median)" }, ...mkts.map((m) => ({ value: m, label: m }))]} />
      </div>
      {error ? <ErrorBox error={error} /> : null}
      {s && !data && !error && <Loading />}
      {data && data.series.length === 0 && <Empty>No observations in this range.</Empty>}
      {data && data.series.length > 0 && (
        <>
          <div className="grid grid-cols-2 gap-3">
            <Stat label="Historical high" value={formatINR(data.extremes.max_price)} sub={formatDate(data.extremes.max_date)} />
            <Stat label="Historical low" value={formatINR(data.extremes.min_price)} sub={formatDate(data.extremes.min_date)} />
          </div>
          <Card title={`Daily price and moving averages (${unit})`}>
            <TimeLineChart data={data.series} lines={[
              { key: "price", name: "Daily", color: PRIMARY },
              { key: "ma_7", name: "7-obs MA", color: SERIES[0] },
              { key: "ma_30", name: "30-obs MA", color: SERIES[1] },
              { key: "ma_90", name: "90-obs MA", color: SERIES[4] },
            ]} height={300} />
          </Card>
          <Card title={`Monthly average (${unit})`} note="Months with no reports are left out, not filled.">
            <TimeLineChart data={data.monthly} xKey="month" lines={[{ key: "avg_price", name: "Monthly average", color: PRIMARY }]} />
          </Card>
          <Card title="Annual averages">
            <div className="overflow-x-auto">
              <table className="data">
                <thead><tr><th>Year</th><th className="num">Average</th><th className="num">Low</th><th className="num">High</th><th className="num">Observations</th></tr></thead>
                <tbody>{data.annual.map((a) => (
                  <tr key={a.year}><td>{a.year}</td><td className="num">{formatINR(a.avg_price)}</td><td className="num">{formatINR(a.min_price)}</td>
                    <td className="num">{formatINR(a.max_price)}</td><td className="num">{a.observations}</td></tr>))}</tbody>
              </table>
            </div>
          </Card>
          <Card title="Monthly changes">
            <div className="max-h-96 overflow-auto">
              <table className="data">
                <thead><tr><th>Month</th><th className="num">Average</th><th className="num">MoM</th><th className="num">YoY</th><th className="num">Obs</th></tr></thead>
                <tbody>{[...data.monthly].reverse().map((m) => (
                  <tr key={m.month}><td>{m.month.slice(0, 7)}</td><td className="num">{formatINR(m.avg_price)}</td>
                    <td className="num">{formatPct(m.mom_pct)}</td><td className="num">{formatPct(m.yoy_pct)}</td><td className="num">{m.observations}</td></tr>))}</tbody>
              </table>
            </div>
          </Card>
        </>
      )}
    </div>
  );
}
