"use client";
import { useEffect, useState } from "react";
import { api, Series, seriesLabel } from "@/lib/api";
import { SERIES, TimeLineChart } from "@/components/charts";
import { Card, Empty, ErrorBox, Loading, PageTitle } from "@/components/ui";

const spec = (s: Series) => [s.commodity, s.variety, s.product_form, s.price_type].join("|");
type Idx = { method: string; base_month: string | null; rows: Record<string, number | string | null>[] };

export default function Cross() {
  const [list, setList] = useState<Series[] | null>(null);
  const [picked, setPicked] = useState<Record<string, string>>({});
  const [data, setData] = useState<Idx | null>(null);
  const [error, setError] = useState<unknown>(null);

  useEffect(() => {
    api<Series[]>("/api/prices/varieties", { commodity: "all" }).then((l) => {
      setList(l);
      const first: Record<string, string> = {};
      for (const s of l) if (!first[s.commodity] && !s.grade.includes("crop")) first[s.commodity] = spec(s);
      setPicked(first);
    }).catch(setError);
  }, []);

  const specs = Object.values(picked).filter(Boolean);
  useEffect(() => {
    if (specs.length < 2) return setData(null);
    api<Idx>("/api/analytics/commodity-index", { series: specs }).then(setData).catch(setError);
  }, [specs.join(",")]); // eslint-disable-line react-hooks/exhaustive-deps

  const byCommodity = (c: string) => (list ?? []).filter((s) => s.commodity === c);
  return (
    <div className="space-y-4">
      <PageTitle title="Cross-Commodity Intelligence" desc="Prices are not compared directly: units and product forms differ. Each series is turned into an index." />
      {error ? <ErrorBox error={error} /> : null}
      {!list ? <Loading /> : (
        <>
          <div className="grid gap-3 md:grid-cols-3">
            {["arecanut", "arabica-coffee", "cocoa"].map((c) => (
              <label key={c} className="flex flex-col gap-1 text-xs text-neutral-600">{c}
                <select value={picked[c] ?? ""} onChange={(e) => setPicked((p) => ({ ...p, [c]: e.target.value }))}
                  className="rounded-lg border border-neutral-300 bg-white px-2 py-2 text-sm text-neutral-900">
                  <option value="">— none —</option>
                  {byCommodity(c).map((s) => <option key={spec(s) + s.grade} value={spec(s)}>{seriesLabel(s)}</option>)}
                </select>
                {byCommodity(c).length === 0 && <span className="text-amber-700">No data collected for {c} yet.</span>}
              </label>
            ))}
          </div>
          {specs.length < 2 ? <Empty>Pick a series for at least two commodities that have data.</Empty> : !data ? <Loading /> : (
            data.base_month == null ? <Empty>The chosen series have no month in common, so no shared base can be set.</Empty> : (
              <Card title={`Price index, base ${data.base_month.slice(0, 7)} = 100`} note={data.method}>
                <TimeLineChart data={data.rows} xKey="month" unit="index"
                  lines={specs.map((sp, i) => ({ key: sp, name: sp.split("|").slice(0, 2).join(" · "), color: SERIES[i] }))} height={320} />
              </Card>
            )
          )}
          <Card title="How the index is calculated">
            <ol className="list-decimal space-y-1 pl-5 text-sm text-neutral-700">
              <li>For each chosen product, take the median INR price across markets on each reporting date.</li>
              <li>Average those within each calendar month (months with no reports stay empty).</li>
              <li>Pick the base month: the first month in which every chosen product has data.</li>
              <li>Index = monthly average ÷ base-month average × 100. Index 120 means 20% above the base month.</li>
            </ol>
            <p className="mt-2 text-xs text-neutral-500">Index values are unitless. All underlying prices remain in INR.</p>
          </Card>
        </>
      )}
    </div>
  );
}
