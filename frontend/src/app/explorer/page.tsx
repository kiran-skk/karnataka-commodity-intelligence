"use client";
import { useEffect, useState } from "react";
import { api, exportUrl } from "@/lib/api";
import { formatDate, formatINR, UNIT_LABEL } from "@/lib/inr";
import { useCommodity } from "@/components/CommodityContext";
import { Card, ErrorBox, Loading, PageTitle, PERIODS, Select } from "@/components/ui";

type Row = { id: number; commodity_name: string; market: string; district: string; variety: string; grade: string;
  product_form: string; price_type: string; arrival_date: string; min_price: number | null; max_price: number | null;
  modal_price: number | null; normalised_unit: string; source: string; original_unit: string };
type Resp = { total: number; page: number; page_size: number; rows: Row[] };

export default function Explorer() {
  const { commodity } = useCommodity();
  const [q, setQ] = useState("");
  const [period, setPeriod] = useState("1y");
  const [priceType, setPriceType] = useState("");
  const [sort, setSort] = useState("-arrival_date");
  const [page, setPage] = useState(1);
  const [data, setData] = useState<Resp | null>(null);
  const [error, setError] = useState<unknown>(null);
  const params = { commodity, q, period, price_type: priceType };

  useEffect(() => setPage(1), [commodity, q, period, priceType, sort]);
  useEffect(() => {
    setData(null);
    const t = setTimeout(() => api<Resp>("/api/prices/history", { ...params, sort, page, page_size: 50 }).then(setData).catch(setError), 250);
    return () => clearTimeout(t);
  }, [commodity, q, period, priceType, sort, page]); // eslint-disable-line react-hooks/exhaustive-deps

  const pages = data ? Math.max(1, Math.ceil(data.total / data.page_size)) : 1;
  return (
    <div className="space-y-4">
      <PageTitle title="Data Explorer" desc="Every stored observation with its source. Exports keep original units and source metadata." />
      <div className="grid grid-cols-2 gap-3 md:grid-cols-4">
        <label className="col-span-2 flex flex-col gap-1 text-xs text-neutral-600">Search market, district or variety
          <input value={q} onChange={(e) => setQ(e.target.value)} placeholder="e.g. Chitradurga, Rashi"
            className="rounded-lg border border-neutral-300 px-2 py-2 text-sm" /></label>
        <Select label="Date range" value={period} onChange={setPeriod} options={PERIODS} />
        <Select label="Price type" value={priceType} onChange={setPriceType} options={[
          { value: "", label: "All types" }, { value: "mandi", label: "Mandi" }, { value: "farmgate", label: "Farmgate" }, { value: "auction", label: "Auction" }]} />
        <Select label="Sort" value={sort} onChange={setSort} options={[
          { value: "-arrival_date", label: "Newest first" }, { value: "arrival_date", label: "Oldest first" },
          { value: "-modal_price", label: "Highest price" }, { value: "modal_price", label: "Lowest price" }, { value: "market", label: "Market A–Z" }]} />
      </div>
      <div className="flex gap-2">
        <a href={exportUrl("csv", params)} className="rounded-lg bg-emerald-800 px-3 py-2 text-sm text-white">Download CSV</a>
        <a href={exportUrl("xlsx", params)} className="rounded-lg border border-emerald-800 px-3 py-2 text-sm text-emerald-900">Download Excel</a>
      </div>
      {error ? <ErrorBox error={error} /> : null}
      <Card>
        {!data ? <Loading /> : (
          <>
            <p className="mb-2 text-xs text-neutral-500">{data.total.toLocaleString("en-IN")} records</p>
            <div className="overflow-x-auto">
              <table className="data">
                <thead><tr><th>Date</th><th>Commodity</th><th>Market</th><th>District</th><th>Variety</th><th>Grade</th><th>Form</th><th>Type</th>
                  <th className="num">Min</th><th className="num">Max</th><th className="num">Modal</th><th>Unit</th><th>Source</th></tr></thead>
                <tbody>{data.rows.map((r) => (
                  <tr key={r.id}><td>{formatDate(r.arrival_date)}</td><td>{r.commodity_name}</td><td>{r.market}</td><td>{r.district}</td>
                    <td>{r.variety}</td><td>{r.grade}</td><td>{r.product_form}</td><td>{r.price_type}</td>
                    <td className="num">{formatINR(r.min_price)}</td><td className="num">{formatINR(r.max_price)}</td><td className="num">{formatINR(r.modal_price)}</td>
                    <td>{UNIT_LABEL[r.normalised_unit]}</td><td className="text-xs text-neutral-500">{r.source}</td></tr>))}</tbody>
              </table>
            </div>
            <div className="mt-3 flex items-center justify-between text-sm">
              <button disabled={page <= 1} onClick={() => setPage(page - 1)} className="rounded border px-3 py-1 disabled:opacity-40">Previous</button>
              <span>Page {page} of {pages}</span>
              <button disabled={page >= pages} onClick={() => setPage(page + 1)} className="rounded border px-3 py-1 disabled:opacity-40">Next</button>
            </div>
          </>
        )}
      </Card>
    </div>
  );
}
