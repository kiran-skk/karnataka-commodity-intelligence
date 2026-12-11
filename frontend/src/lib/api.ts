export const API_BASE = (process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000").replace(/\/$/, "");

export type Params = Record<string, string | number | boolean | null | undefined | string[]>;

export function qs(params: Params): string {
  const u = new URLSearchParams();
  for (const [k, v] of Object.entries(params)) {
    if (v === null || v === undefined || v === "" || v === "all") continue;
    if (Array.isArray(v)) v.forEach((x) => u.append(k, x));
    else u.append(k, String(v));
  }
  const s = u.toString();
  return s ? `?${s}` : "";
}

export class ApiError extends Error {
  constructor(public status: number, public detail: unknown) {
    super(typeof detail === "object" && detail && "message" in detail ? String((detail as { message: string }).message) : `API error ${status}`);
  }
}

export async function api<T>(path: string, params: Params = {}): Promise<T> {
  const res = await fetch(`${API_BASE}${path}${qs(params)}`, { cache: "no-store" });
  if (!res.ok) {
    let detail: unknown = null;
    try {
      detail = (await res.json()).detail;
    } catch {}
    throw new ApiError(res.status, detail);
  }
  return res.json() as Promise<T>;
}

export function exportUrl(fmt: "csv" | "xlsx", params: Params): string {
  return `${API_BASE}/api/export${qs({ ...params, fmt })}`;
}

export type Series = {
  commodity: string;
  variety: string;
  grade: string;
  product_form: string;
  price_type: string;
  normalised_unit: string;
  observations: number;
  first_date: string;
  last_date: string;
  markets: number;
  latest_date?: string;
  latest_price?: number;
  pct_change?: number | null;
  volatility_30?: number | null;
};

export function seriesLabel(s: Pick<Series, "variety" | "grade" | "product_form" | "price_type">): string {
  return [s.variety, s.grade, s.product_form, s.price_type].filter(Boolean).join(" · ");
}

export function seriesParams(s: Series | null): Params {
  if (!s) return {};
  return { commodity: s.commodity, variety: s.variety, grade: s.grade, product_form: s.product_form, price_type: s.price_type };
}
