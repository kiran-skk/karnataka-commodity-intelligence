"use client";
import { useEffect, useState } from "react";
import { api, seriesParams } from "@/lib/api";
import { formatDate, formatINR, formatPct, UNIT_LABEL } from "@/lib/inr";
import { SeriesSelect, useSeries } from "@/components/SeriesPicker";
import { HBarChart, SERIES, TimeLineChart } from "@/components/charts";
import { Card, Empty, ErrorBox, Loading, PageTitle, PERIODS, Select, Stat } from "@/components/ui";

type Resp = {
  summary: { matched_dates: number; avg_diff: number; avg_diff_pct: number; a_higher_share_pct: number } | null;
  rows: { arrival_date: string; a: number; b: number; diff: number; diff_pct: number }[];
  ranking: { market: string; price: number; arrival_date: string; rank: number }[];
  spread: { arrival_date: string; high: number; low: number; spread: number; spread_pct: number; markets: number }[];
};

export default function Compare() {
  const ser = useSeries();
  const s = ser.series;
  const [period, setPeriod] = useState("1y");
  const [markets, setMarkets] = useState<string[]>([]);
  const [a, setA] = useState("");
  const [b, setB] = useState("");
  const [data, setData] = useState<Resp | null>(null);
  const [error, setError] = useState<unknown>(null);

  useEffect(() => {
    if (!s) return;
    api<{ market_name: string }[]>("/api/markets", { commodity: s.commodity }).then((m) => {
      const names = [...new Set(m.map((x) => x.market_name))].sort();
      setMarkets(names);
      setA((cur) => (names.includes(cur) ? cur : names.includes("Chitradurga") ? "Chitradurga" : names[0] ?? ""));
      setB((cur) => (names.includes(cur) ? cur : names.includes("Hiriyur") ? "Hiriyur" : names[1] ?? ""));
    }).catch(setError);
  }, [s]);

  useEffect(() => {
    if (!s || !a || !b) return;
    setData(null);
    setError(null);
    api<Resp>("/api/prices/compare", { ...seriesParams(s), market_a: a, market_b: b, period }).then(setData).catch(setError);
  }, [s, a, b, period]);

  const opts = markets.map((m) => ({ value: m, label: m }));
  const unit = s ? UNIT_LABEL[s.normalised_unit] : "";
  return (
    <div className="space-y-4">
      <PageTitle title="Market Comparison" desc="Only the same variety, grade, form and unit, on dates both markets reported." />
      <SeriesSelect state={ser} />
      <div className="grid grid-cols-3 gap-3">
        <Select label="Market A" value={a} onChange={setA} options={opts} />
        <Select label="Market B" value={b} onChange={setB} options={opts} />
        <Select label="Range" value={period} onChange={setPeriod} options={PERIODS} />
      </div>
      {error ? <ErrorBox error={error} /> : null}
      {s && !data && !error && <Loading />}
      {data && (
        <>
          {data.summary ? (
            <div className="grid grid-cols-2 gap-3 md:grid-cols-4">
              <Stat label="Matched dates" value={data.summary.matched_dates} />
              <Stat label={`Avg difference A − B (${unit})`} value={formatINR(data.summary.avg_diff)} />
              <Stat label="Avg difference %" value={formatPct(data.summary.avg_diff_pct)} />
              <Stat label={`Days ${a} was higher`} value={`${data.summary.a_higher_share_pct.toFixed(0)}%`} />
            </div>
          ) : <Empty>{a} and {b} have no reports for this product on the same dates.</Empty>}
          {data.rows.length > 0 && (
            <Card title={`${a} vs ${b} (${unit})`}>
              <TimeLineChart data={data.rows} lines={[{ key: "a", name: a, color: SERIES[0] }, { key: "b", name: b, color: SERIES[1] }]} />
            </Card>
          )}
          <Card title={`Market ranking by latest price (${unit})`} note="Each market's latest report in the range; check dates.">
            {data.ranking.length ? (
              <>
                <HBarChart data={data.ranking} xKey="price" yKey="market" />
                <table className="data mt-3"><thead><tr><th>#</th><th>Market</th><th className="num">Price</th><th>Date</th></tr></thead>
                  <tbody>{data.ranking.map((r) => <tr key={r.market}><td>{r.rank}</td><td>{r.market}</td><td className="num">{formatINR(r.price)}</td><td>{formatDate(r.arrival_date)}</td></tr>)}</tbody></table>
              </>
            ) : <Empty>No data.</Empty>}
          </Card>
          {data.spread.length > 0 && (
            <Card title={`Highest vs lowest market on each date (${unit})`}>
              <TimeLineChart data={data.spread} lines={[{ key: "high", name: "Highest", color: SERIES[0] }, { key: "low", name: "Lowest", color: SERIES[1] }]} />
            </Card>
          )}
        </>
      )}
    </div>
  );
}
