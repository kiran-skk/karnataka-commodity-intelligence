"use client";
import { useEffect, useMemo, useState } from "react";
import { api, seriesLabel, seriesParams } from "@/lib/api";
import { formatDate, formatINR, formatPct, UNIT_LABEL } from "@/lib/inr";
import { useCommodity } from "@/components/CommodityContext";
import { SeriesSelect, useSeries } from "@/components/SeriesPicker";
import { HBarChart, PRIMARY, TimeLineChart } from "@/components/charts";
import { Card, Empty, ErrorBox, Loading, PageTitle, Stat } from "@/components/ui";

type LatestRow = {
  commodity: string; market: string; district: string; variety: string; grade: string; product_form: string;
  price_type: string; arrival_date: string; price: number; price_basis: string; min_price: number | null;
  max_price: number | null; prev_price: number | null; prev_date: string | null; pct_change: number | null;
  normalised_unit: string; days_old: number; arrivals: number | null;
};
type Latest = { summary: { latest_date: string; is_today: boolean; markets_reporting_latest: number; total_arrivals_latest: number | null } | null; rows: LatestRow[] };
type MA = { series: { arrival_date: string; price: number; prev_price: number | null; prev_date: string | null; pct_change: number | null; markets: number }[] };

export default function Overview() {
  const { commodity } = useCommodity();
  const ser = useSeries();
  const [latest, setLatest] = useState<Latest | null>(null);
  const [ma, setMa] = useState<MA | null>(null);
  const [error, setError] = useState<unknown>(null);

  useEffect(() => {
    setLatest(null);
    api<Latest>("/api/prices/latest", { commodity }).then(setLatest).catch(setError);
  }, [commodity]);

  useEffect(() => {
    if (!ser.series) return setMa(null);
    setMa(null);
    api<MA>("/api/analytics/moving-averages", { ...seriesParams(ser.series), period: "all" }).then(setMa).catch(setError);
  }, [ser.series]);

  const s = ser.series;
  const unit = s ? UNIT_LABEL[s.normalised_unit] ?? s.normalised_unit : "";
  const rowsForSeries = useMemo(() => (latest?.rows ?? []).filter((r) => s && r.variety === s.variety && r.grade === s.grade && r.product_form === s.product_form && r.price_type === s.price_type), [latest, s]);
  const lastPoint = ma?.series.at(-1);
  const onLatest = rowsForSeries.filter((r) => r.arrival_date === lastPoint?.arrival_date);
  const minP = onLatest.length ? Math.min(...onLatest.map((r) => r.min_price ?? r.price)) : null;
  const maxP = onLatest.length ? Math.max(...onLatest.map((r) => r.max_price ?? r.price)) : null;
  const [todayIso, setTodayIso] = useState<string | null>(null);
  useEffect(() => setTodayIso(new Date().toLocaleDateString("en-CA", { timeZone: "Asia/Kolkata" })), []);
  const isToday = todayIso != null && lastPoint?.arrival_date === todayIso;

  return (
    <div className="space-y-4">
      <PageTitle title="Market Overview" desc="Latest available prices. The date shown is the date the market reported, never assumed to be today." />
      {error ? <ErrorBox error={error} /> : null}
      <SeriesSelect state={ser} />
      {s && (
        <>
          <div className="grid grid-cols-2 gap-3 md:grid-cols-4">
            <Stat label={`Latest price (${unit})`} value={formatINR(lastPoint?.price)}
              sub={lastPoint ? `${isToday ? "Today" : "Reported"} ${formatDate(lastPoint.arrival_date)} · median of ${lastPoint.markets} market(s)` : undefined} />
            <Stat label="Previous trading price" value={formatINR(lastPoint?.prev_price)} sub={formatDate(lastPoint?.prev_date)} />
            <Stat label="Change vs previous" value={formatPct(lastPoint?.pct_change)}
              tone={(lastPoint?.pct_change ?? 0) > 0 ? "up" : (lastPoint?.pct_change ?? 0) < 0 ? "down" : undefined} />
            <Stat label="Min – max on latest date" value={`${formatINR(minP)} – ${formatINR(maxP)}`} sub={`${onLatest.length} market report(s)`} />
          </div>
          <div className="grid grid-cols-2 gap-3 md:grid-cols-4">
            <Stat label="Reporting markets (all time)" value={s.markets} />
            <Stat label="Observations" value={s.observations.toLocaleString("en-IN")} />
            <Stat label="Coverage" value={formatDate(s.first_date)} sub={`to ${formatDate(s.last_date)}`} />
            <Stat label="Price type" value={s.price_type} sub={seriesLabel(s)} />
          </div>
          <Card title={`Daily price movement (last 90 observations, ${unit})`}>
            {!ma ? <Loading /> : <TimeLineChart data={ma.series.slice(-90)} lines={[{ key: "price", name: "Price", color: PRIMARY }]} />}
          </Card>
          <Card title={`Historical trend (${unit})`} note="Median across reporting markets on each date. Gaps mean no market reported.">
            {!ma ? <Loading /> : <TimeLineChart data={ma.series} lines={[{ key: "price", name: "Price", color: PRIMARY }]} />}
          </Card>
          <Card title={`Market-wise latest price (${unit})`} note="Each market's own latest report; dates can differ, see table below.">
            {rowsForSeries.length ? <HBarChart data={rowsForSeries.slice(0, 20)} xKey="price" yKey="market" /> : <Empty>No market reports.</Empty>}
          </Card>
        </>
      )}
      <Card title="Latest market reports">
        {!latest ? <Loading /> : latest.rows.length === 0 ? <Empty>No reports collected yet.</Empty> : (
          <div className="overflow-x-auto">
            <table className="data">
              <thead><tr><th>Date</th><th>Market</th><th>District</th><th>Product</th><th className="num">Price</th><th>Unit</th><th className="num">Change</th></tr></thead>
              <tbody>
                {latest.rows.slice(0, 60).map((r, i) => (
                  <tr key={i}>
                    <td>{formatDate(r.arrival_date)}{r.days_old > 3 && <span className="ml-1 rounded bg-amber-100 px-1 text-[10px] text-amber-800">{r.days_old}d old</span>}</td>
                    <td>{r.market}</td><td>{r.district}</td>
                    <td>{seriesLabel(r)}</td>
                    <td className="num">{formatINR(r.price)}{r.price_basis !== "modal" && <span title="midpoint of reported range">*</span>}</td>
                    <td>{UNIT_LABEL[r.normalised_unit]}</td>
                    <td className="num">{formatPct(r.pct_change)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
            <p className="mt-2 text-xs text-neutral-500">* midpoint of a reported min–max range (source gives no modal price).</p>
          </div>
        )}
      </Card>
    </div>
  );
}
