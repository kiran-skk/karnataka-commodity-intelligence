"use client";
import { useEffect, useMemo, useState } from "react";
import { api, Series, seriesLabel, seriesParams } from "@/lib/api";
import { formatDate, formatINR, formatPct, UNIT_LABEL } from "@/lib/inr";
import { useCommodity } from "@/components/CommodityContext";
import { SERIES, TimeLineChart } from "@/components/charts";
import { Card, Empty, ErrorBox, Loading, PageTitle } from "@/components/ui";

type Monthly = { monthly: { month: string; avg_price: number }[] };
const key = (s: Series) => [s.variety, s.grade, s.product_form, s.price_type].join("|");

export default function Varieties() {
  const { commodity } = useCommodity();
  const [list, setList] = useState<Series[] | null>(null);
  const [error, setError] = useState<unknown>(null);
  const [picked, setPicked] = useState<string[]>([]);
  const [monthly, setMonthly] = useState<Record<string, Monthly["monthly"]>>({});

  useEffect(() => {
    setList(null);
    api<Series[]>("/api/prices/varieties", { commodity }).then((l) => {
      setList(l);
      setPicked(l.slice(0, 3).map(key));
    }).catch(setError);
  }, [commodity]);

  useEffect(() => {
    if (!list) return;
    const chosen = list.filter((s) => picked.includes(key(s)));
    Promise.all(chosen.map((s) => api<Monthly>("/api/analytics/moving-averages", { ...seriesParams(s), period: "5y" })
      .then((r) => [key(s), r.monthly] as const)))
      .then((pairs) => setMonthly(Object.fromEntries(pairs))).catch(setError);
  }, [list, picked]);

  const chosen = (list ?? []).filter((s) => picked.includes(key(s)));
  const units = new Set(chosen.map((s) => s.normalised_unit));
  const merged = useMemo(() => {
    const m = new Map<string, Record<string, number | string>>();
    for (const [k, rows] of Object.entries(monthly)) for (const r of rows) {
      const row = m.get(r.month) ?? { month: r.month };
      row[k] = r.avg_price;
      m.set(r.month, row);
    }
    return [...m.values()].sort((x, y) => String(x.month).localeCompare(String(y.month)));
  }, [monthly]);

  if (commodity === "all") return <Empty>Choose Arecanut, Arabica Coffee or Cocoa above to analyse its varieties.</Empty>;
  return (
    <div className="space-y-4">
      <PageTitle title="Commodity Variety Analysis" desc="Each row is a separate product. Forms (e.g. cherry vs parchment, wet vs dry) are never merged." />
      {error ? <ErrorBox error={error} /> : null}
      {!list ? <Loading /> : list.length === 0 ? <Empty>No varieties reported yet for this commodity.</Empty> : (
        <>
          <Card title="Latest price by variety and grade" note="Tick up to 3 rows to compare their monthly averages. Volatility = std. dev. of change between consecutive observations, last 30.">
            <div className="overflow-x-auto">
              <table className="data">
                <thead><tr><th></th><th>Product</th><th className="num">Latest</th><th>Unit</th><th>Date</th><th className="num">Change</th><th className="num">Volatility</th><th className="num">Markets</th></tr></thead>
                <tbody>{list.map((s) => (
                  <tr key={key(s)}>
                    <td><input type="checkbox" checked={picked.includes(key(s))}
                      onChange={(e) => setPicked((p) => e.target.checked ? [...p, key(s)].slice(-3) : p.filter((x) => x !== key(s)))} /></td>
                    <td>{seriesLabel(s)}</td><td className="num">{formatINR(s.latest_price)}</td><td>{UNIT_LABEL[s.normalised_unit]}</td>
                    <td>{formatDate(s.latest_date)}</td><td className="num">{formatPct(s.pct_change)}</td>
                    <td className="num">{s.volatility_30 == null ? "—" : `${s.volatility_30.toFixed(2)}%`}</td><td className="num">{s.markets}</td>
                  </tr>))}</tbody>
              </table>
            </div>
          </Card>
          {chosen.length > 0 && (units.size > 1 ? (
            <Empty>The selected rows use different units, so they are not drawn on one chart. Pick rows with the same unit.</Empty>
          ) : (
            <Card title={`Monthly average, last 5 years (${UNIT_LABEL[[...units][0]]})`}>
              <TimeLineChart data={merged} xKey="month" lines={chosen.map((s, i) => ({ key: key(s), name: seriesLabel(s), color: SERIES[i] }))} height={300} />
            </Card>
          ))}
        </>
      )}
    </div>
  );
}
