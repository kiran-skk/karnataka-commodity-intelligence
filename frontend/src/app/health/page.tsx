"use client";
import { useEffect, useState } from "react";
import { api } from "@/lib/api";
import { formatDate } from "@/lib/inr";
import { Card, ErrorBox, Loading, PageTitle, Stat } from "@/components/ui";

type Health = {
  last_successful_ingestion: string | null; failed_jobs_total: number;
  coverage: { slug: string; commodity_name: string; first_date: string | null; last_date: string | null; observations: number; markets: number }[];
  sources: { source: string; url: string; type: string; licence: string; last_successful_fetch: string | null }[];
  latest_report_per_market: { market: string; district: string; commodity: string; last_date: string }[];
};
type Status = { runs: { id: number; commodity: string | null; source: string; job_type: string; status: string; started_at: string;
  fetched: number; inserted: number; updated: number; rejected: number; error: string | null; rejection_samples: string | null }[];
  checkpoints: { job: string; next_offset: number; total: number | null; complete: boolean }[] };
type Gap = { market: string; commodity: string; gap_end: string; gap_days: number };

const REPO = process.env.NEXT_PUBLIC_GITHUB_REPO || "";

export default function HealthPage() {
  const [h, setH] = useState<Health | null>(null);
  const [st, setSt] = useState<Status | null>(null);
  const [gaps, setGaps] = useState<Gap[] | null>(null);
  const [error, setError] = useState<unknown>(null);
  useEffect(() => {
    api<Health>("/api/health").then(setH).catch(setError);
    api<Status>("/api/ingestion/status", { limit: 30 }).then(setSt).catch(setError);
    api<Gap[]>("/api/analytics/gaps", { min_gap_days: 45, period: "3y" }).then(setGaps).catch(setError);
  }, []);
  const [now, setNow] = useState<number | null>(null);
  useEffect(() => setNow(Date.now()), []);
  const ago = (d: string) => (now == null ? "—" : Math.round((now - new Date(d).getTime()) / 864e5));

  return (
    <div className="space-y-4">
      <PageTitle title="Data Health" desc="What has been collected, from where, and what failed." />
      {error ? <ErrorBox error={error} /> : null}
      {REPO && (
        <Card title="Admin (opens GitHub)">
          <div className="flex flex-wrap gap-2 text-sm">
            <a className="rounded-lg bg-emerald-800 px-3 py-2 text-white" href={`https://github.com/${REPO}/actions/workflows/ingest-daily.yml`}>Run ingestion now</a>
            <a className="rounded-lg border border-emerald-800 px-3 py-2 text-emerald-900" href={`https://github.com/${REPO}/actions/workflows/backfill.yml`}>Historical backfill</a>
            <a className="rounded-lg border border-emerald-800 px-3 py-2 text-emerald-900" href={`https://github.com/${REPO}/actions`}>All job logs</a>
          </div>
          <p className="mt-2 text-xs text-neutral-500">On GitHub, tap “Run workflow”. Results appear here after the run.</p>
        </Card>
      )}
      {!h ? <Loading /> : (
        <>
          <div className="grid grid-cols-2 gap-3">
            <Stat label="Last successful ingestion" value={h.last_successful_ingestion ? formatDate(h.last_successful_ingestion.slice(0, 10)) : "Never"} />
            <Stat label="Failed jobs (all time)" value={h.failed_jobs_total} tone={h.failed_jobs_total ? "down" : undefined} />
          </div>
          <Card title="Historical coverage by commodity">
            <table className="data"><thead><tr><th>Commodity</th><th>From</th><th>To</th><th className="num">Records</th><th className="num">Markets</th></tr></thead>
              <tbody>{h.coverage.map((c) => <tr key={c.slug}><td>{c.commodity_name}</td><td>{formatDate(c.first_date)}</td><td>{formatDate(c.last_date)}</td>
                <td className="num">{c.observations.toLocaleString("en-IN")}</td><td className="num">{c.markets}</td></tr>)}</tbody></table>
          </Card>
          <Card title="Sources">
            <div className="overflow-x-auto"><table className="data"><thead><tr><th>Source</th><th>Type</th><th>Last fetch</th><th>Licence</th></tr></thead>
              <tbody>{h.sources.map((s) => <tr key={s.source}><td>{s.url ? <a className="text-emerald-800 underline" href={s.url}>{s.source}</a> : s.source}</td><td>{s.type}</td>
                <td>{s.last_successful_fetch ? formatDate(s.last_successful_fetch.slice(0, 10)) : "—"}</td><td className="text-xs">{s.licence}</td></tr>)}</tbody></table></div>
          </Card>
          <Card title="Latest reporting date per market" note="Oldest first. Markets that stopped reporting appear at the top.">
            <div className="max-h-96 overflow-auto"><table className="data"><thead><tr><th>Market</th><th>District</th><th>Commodity</th><th>Last report</th><th className="num">Days ago</th></tr></thead>
              <tbody>{h.latest_report_per_market.map((m, i) => <tr key={i}><td>{m.market}</td><td>{m.district}</td><td>{m.commodity}</td><td>{formatDate(m.last_date)}</td><td className="num">{ago(m.last_date)}</td></tr>)}</tbody></table></div>
          </Card>
        </>
      )}
      <Card title="Missing reporting periods (gaps over 45 days, last 3 years)">
        {!gaps ? <Loading /> : gaps.length === 0 ? <p className="text-sm text-neutral-600">None found.</p> : (
          <div className="max-h-72 overflow-auto"><table className="data"><thead><tr><th>Market</th><th>Commodity</th><th>Gap ended</th><th className="num">Days</th></tr></thead>
            <tbody>{gaps.map((g, i) => <tr key={i}><td>{g.market}</td><td>{g.commodity}</td><td>{formatDate(g.gap_end)}</td><td className="num">{g.gap_days}</td></tr>)}</tbody></table></div>
        )}
      </Card>
      <Card title="Recent ingestion jobs">
        {!st ? <Loading /> : (
          <div className="overflow-x-auto"><table className="data"><thead><tr><th>Started</th><th>Source</th><th>Commodity</th><th>Job</th><th>Status</th><th className="num">Fetched</th><th className="num">New</th><th className="num">Updated</th><th className="num">Rejected</th><th>Error</th></tr></thead>
            <tbody>{st.runs.map((r) => <tr key={r.id}><td>{r.started_at.slice(0, 16).replace("T", " ")}</td><td>{r.source}</td><td>{r.commodity}</td><td>{r.job_type}</td>
              <td><span className={`rounded px-1.5 py-0.5 text-xs ${r.status === "success" ? "bg-emerald-100 text-emerald-900" : r.status === "failed" ? "bg-red-100 text-red-800" : "bg-amber-100 text-amber-900"}`}>{r.status}</span></td>
              <td className="num">{r.fetched}</td><td className="num">{r.inserted}</td><td className="num">{r.updated}</td><td className="num">{r.rejected}</td>
              <td className="max-w-xs truncate text-xs text-red-700" title={r.error ?? r.rejection_samples ?? ""}>{r.error ?? (r.rejected ? "see validation errors" : "")}</td></tr>)}</tbody></table></div>
        )}
        {st && st.checkpoints.length > 0 && (
          <div className="mt-3 text-xs text-neutral-600">
            <p className="font-semibold">Backfill progress</p>
            {st.checkpoints.map((c) => <p key={c.job}>{c.job}: {c.next_offset.toLocaleString("en-IN")} / {c.total?.toLocaleString("en-IN") ?? "?"} {c.complete ? "✓ complete" : ""}</p>)}
          </div>
        )}
      </Card>
    </div>
  );
}
