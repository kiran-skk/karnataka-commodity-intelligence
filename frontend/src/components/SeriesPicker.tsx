"use client";
import { useEffect, useState } from "react";
import { api, Series, seriesLabel } from "@/lib/api";
import { useCommodity } from "./CommodityContext";
import { Empty, ErrorBox, Loading } from "./ui";

const KEY = (s: Series) => [s.commodity, s.variety, s.grade, s.product_form, s.price_type].join("|");

/** Lets the user pick ONE comparable product (variety + grade + form + price type). */
export function useSeries(extra: Record<string, string> = {}) {
  const { commodity } = useCommodity();
  const [list, setList] = useState<Series[] | null>(null);
  const [error, setError] = useState<unknown>(null);
  const [selected, setSelected] = useState<string>("");
  const extraKey = JSON.stringify(extra);
  useEffect(() => {
    setList(null);
    setError(null);
    api<Series[]>("/api/prices/varieties", { commodity, ...JSON.parse(extraKey) })
      .then((l) => {
        setList(l);
        setSelected((cur) => (l.some((s) => KEY(s) === cur) ? cur : l[0] ? KEY(l[0]) : ""));
      })
      .catch(setError);
  }, [commodity, extraKey]);
  const series = list?.find((s) => KEY(s) === selected) ?? null;
  return { list, error, series, selected, setSelected };
}

export function SeriesSelect({ state }: { state: ReturnType<typeof useSeries> }) {
  const { list, error, selected, setSelected } = state;
  if (error) return <ErrorBox error={error} />;
  if (!list) return <Loading />;
  if (!list.length) return <Empty>No price data has been collected for this selection yet.</Empty>;
  return (
    <label className="flex flex-col gap-1 text-xs text-neutral-600">
      Product (variety · grade · form · price type)
      <select value={selected} onChange={(e) => setSelected(e.target.value)}
        className="w-full rounded-lg border border-neutral-300 bg-white px-2 py-2 text-sm text-neutral-900">
        {list.map((s) => (
          <option key={KEY(s)} value={KEY(s)}>
            {s.commodity} — {seriesLabel(s)} ({s.observations} obs)
          </option>
        ))}
      </select>
    </label>
  );
}
