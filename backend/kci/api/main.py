"""Read-only REST API. Every price field is INR; *_inr fields carry Indian-formatted strings."""
from __future__ import annotations

import io
import math
from datetime import date, timedelta

import pandas as pd
from fastapi import Depends, FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from kci import analytics as an
from kci.config import get_settings
from kci.db import get_session
from kci.inr import format_inr
from kci.ingestion.base import today_ist
from kci.models import (
    Commodity,
    DataSource,
    IngestionCheckpoint,
    IngestionLog,
    Market,
    PriceObservation,
    Variety,
)

app = FastAPI(title="Karnataka Agricultural Commodity Intelligence API", version="1.0")
app.add_middleware(
    CORSMiddleware,
    allow_origins=[o.strip() for o in get_settings().cors_origins.split(",")],
    allow_methods=["GET"],
    allow_headers=["*"],
)

UNIT_LABEL = {"quintal": "₹/quintal", "kg": "₹/kg", "50kg": "₹/50 kg"}


def _clean(v):
    if v is None:
        return None
    try:
        if pd.isna(v):
            return None
    except (TypeError, ValueError):
        pass
    if isinstance(v, float) and (math.isnan(v) or math.isinf(v)):
        return None
    if isinstance(v, pd.Timestamp):
        return v.date().isoformat()
    if hasattr(v, "item"):
        v = v.item()
        if isinstance(v, float) and math.isnan(v):
            return None
    return v


def records(df: pd.DataFrame) -> list[dict]:
    return [{k: _clean(v) for k, v in row.items()} for row in df.to_dict(orient="records")]


def _range(period: str | None, start: date | None, end: date | None) -> tuple[date | None, date | None]:
    if period and period != "all":
        years = {"1y": 1, "3y": 3, "5y": 5}.get(period)
        if years is None:
            raise HTTPException(400, "period must be 1y, 3y, 5y or all")
        end = end or today_ist()
        start = end - timedelta(days=365 * years)
    return start, end


class Filters:
    def __init__(
        self,
        commodity: str | None = Query(None, description="slug: arecanut | arabica-coffee | cocoa"),
        market: str | None = None,
        district: str | None = None,
        variety: str | None = None,
        grade: str | None = None,
        product_form: str | None = None,
        price_type: str | None = None,
        start: date | None = None,
        end: date | None = None,
        period: str | None = Query(None, description="1y | 3y | 5y | all"),
        include_reference: bool = Query(False, description="include converted reference prices"),
    ):
        self.commodity, self.market, self.district = commodity, market, district
        self.variety, self.grade, self.product_form, self.price_type = variety, grade, product_form, price_type
        self.start, self.end = _range(period, start, end)
        self.include_reference = include_reference


def base_query(f: Filters):
    q = (
        select(
            PriceObservation.id,
            Commodity.slug.label("commodity"),
            Commodity.commodity_name,
            Market.market_name.label("market"),
            Market.district,
            Variety.variety_name.label("variety"),
            PriceObservation.grade,
            PriceObservation.product_form,
            PriceObservation.price_type,
            PriceObservation.arrival_date,
            PriceObservation.min_price,
            PriceObservation.max_price,
            PriceObservation.modal_price,
            PriceObservation.arrivals,
            PriceObservation.normalised_unit,
            PriceObservation.original_unit,
            PriceObservation.original_currency,
            PriceObservation.original_min_price,
            PriceObservation.original_max_price,
            PriceObservation.original_modal_price,
            PriceObservation.is_converted_reference,
            PriceObservation.conversion_method,
            PriceObservation.conversion_rate,
            PriceObservation.source,
            PriceObservation.source_record_id,
            PriceObservation.fetched_at,
        )
        .join(Commodity, Commodity.id == PriceObservation.commodity_id)
        .join(Market, Market.id == PriceObservation.market_id)
        .join(Variety, Variety.id == PriceObservation.variety_id)
    )
    if f.commodity and f.commodity != "all":
        q = q.where(Commodity.slug == f.commodity)
    if f.market:
        q = q.where(Market.market_name == f.market)
    if f.district:
        q = q.where(Market.district == f.district)
    if f.variety:
        q = q.where(Variety.variety_name == f.variety)
    if f.grade is not None:
        q = q.where(PriceObservation.grade == f.grade)
    if f.product_form is not None:
        q = q.where(PriceObservation.product_form == f.product_form)
    if f.price_type:
        q = q.where(PriceObservation.price_type == f.price_type)
    if f.start:
        q = q.where(PriceObservation.arrival_date >= f.start)
    if f.end:
        q = q.where(PriceObservation.arrival_date <= f.end)
    if not f.include_reference:
        q = q.where(PriceObservation.is_converted_reference.is_(False))
    return q


def load_df(s: Session, f: Filters) -> pd.DataFrame:
    rows = s.execute(base_query(f)).mappings().all()
    df = pd.DataFrame(rows)
    if df.empty:
        return df
    for c in ("min_price", "max_price", "modal_price", "arrivals"):
        df[c] = pd.to_numeric(df[c], errors="coerce")
    return an.with_price(df)


def require_single_product(df: pd.DataFrame) -> None:
    """Refuse to build one series out of different units, forms or price types."""
    if df.empty:
        return
    keys = df[["commodity", "variety", "grade", "product_form", "price_type", "normalised_unit"]].drop_duplicates()
    if len(keys) > 1:
        raise HTTPException(
            422,
            detail={
                "message": "These filters mix different products. Choose one variety, grade, product form and price type.",
                "options": records(keys),
            },
        )


def series_keys(df: pd.DataFrame) -> list[dict]:
    if df.empty:
        return []
    g = (
        df.groupby(["commodity", "variety", "grade", "product_form", "price_type", "normalised_unit"])
        .agg(observations=("price", "size"), first_date=("arrival_date", "min"), last_date=("arrival_date", "max"),
             markets=("market", "nunique"))
        .reset_index()
        .sort_values("observations", ascending=False)
    )
    return records(g)


# ---------------------------------------------------------------------------------------- endpoints

@app.get("/api/commodities")
def commodities(s: Session = Depends(get_session)):
    rows = s.execute(
        select(
            Commodity.slug, Commodity.commodity_name, Commodity.category, Commodity.standard_unit,
            Commodity.description, Commodity.is_active,
            func.min(PriceObservation.arrival_date).label("first_date"),
            func.max(PriceObservation.arrival_date).label("last_date"),
            func.count(PriceObservation.id).label("observations"),
            func.count(func.distinct(PriceObservation.market_id)).label("markets"),
        )
        .outerjoin(PriceObservation, PriceObservation.commodity_id == Commodity.id)
        .group_by(Commodity.id)
        .order_by(Commodity.id)
    ).mappings().all()
    return [dict(r) | {"unit_label": UNIT_LABEL.get(r["standard_unit"], r["standard_unit"])} for r in rows]


@app.get("/api/markets")
def markets(commodity: str | None = None, s: Session = Depends(get_session)):
    q = (
        select(Market.market_name, Market.district, Market.state, Commodity.slug.label("commodity"),
               func.min(PriceObservation.arrival_date).label("first_date"),
               func.max(PriceObservation.arrival_date).label("last_date"),
               func.count(PriceObservation.id).label("observations"))
        .join(PriceObservation, PriceObservation.market_id == Market.id)
        .join(Commodity, Commodity.id == PriceObservation.commodity_id)
        .group_by(Market.id, Commodity.slug)
        .order_by(Market.district, Market.market_name)
    )
    if commodity:
        q = q.where(Commodity.slug == commodity)
    return [dict(r) for r in s.execute(q).mappings().all()]


@app.get("/api/prices/varieties")
def varieties(f: Filters = Depends(), s: Session = Depends(get_session)):
    """Comparable series available for the filters, plus each one's latest median price."""
    df = load_df(s, f)
    out = []
    for key in series_keys(df):
        sub = df[(df["variety"] == key["variety"]) & (df["grade"] == key["grade"])
                 & (df["product_form"] == key["product_form"]) & (df["price_type"] == key["price_type"])]
        ser = an.daily_changes(an.daily_series(sub))
        last = ser.iloc[-1]
        key |= {
            "latest_date": last["arrival_date"].date().isoformat(),
            "latest_price": float(last["price"]),
            "latest_price_inr": format_inr(last["price"]),
            "pct_change": _clean(last["pct_change"]),
            "volatility_30": _clean(an.rolling_volatility(ser)["volatility_30"].iloc[-1]),
        }
        out.append(key)
    return out


@app.get("/api/prices/latest")
def latest(f: Filters = Depends(), s: Session = Depends(get_session)):
    """Latest reporting date per market/product, with the previous available observation."""
    df = load_df(s, f)
    if df.empty:
        return {"latest_date": None, "rows": [], "summary": None}
    df = df.sort_values("arrival_date")
    keys = ["commodity", "market", "district", "variety", "grade", "product_form", "price_type"]
    df["prev_price"] = df.groupby(keys)["price"].shift(1)
    df["prev_date"] = df.groupby(keys)["arrival_date"].shift(1)
    last = df.groupby(keys).tail(1).copy()
    last["change"] = last["price"] - last["prev_price"]
    last["pct_change"] = last["change"] / last["prev_price"] * 100
    last["price_inr"] = last["price"].map(format_inr)
    last["days_old"] = (pd.Timestamp(today_ist()) - last["arrival_date"]).dt.days
    last = last.sort_values(["arrival_date", "commodity", "market"], ascending=[False, True, True])
    latest_date = last["arrival_date"].max()
    on_latest = last[last["arrival_date"] == latest_date]
    summary = {
        "latest_date": latest_date.date().isoformat(),
        "is_today": latest_date.date() == today_ist(),
        "markets_reporting_latest": int(on_latest["market"].nunique()),
        "total_arrivals_latest": _clean(on_latest["arrivals"].sum(min_count=1)),
    }
    cols = keys + ["arrival_date", "price", "price_basis", "price_inr", "min_price", "max_price", "modal_price",
                   "prev_price", "prev_date", "change", "pct_change", "arrivals", "normalised_unit", "source",
                   "days_old"]
    return {"latest_date": summary["latest_date"], "summary": summary, "rows": records(last[cols])}


@app.get("/api/prices/history")
def history(
    f: Filters = Depends(),
    page: int = Query(1, ge=1),
    page_size: int = Query(100, ge=1, le=1000),
    sort: str = Query("-arrival_date"),
    q: str | None = Query(None, description="search market, district or variety"),
    s: Session = Depends(get_session),
):
    """Raw observations (Data Explorer), paginated and sortable."""
    stmt = base_query(f)
    if q:
        like = f"%{q}%"
        stmt = stmt.where(Market.market_name.ilike(like) | Market.district.ilike(like)
                          | Variety.variety_name.ilike(like))
    allowed = {"arrival_date": PriceObservation.arrival_date, "modal_price": PriceObservation.modal_price,
               "market": Market.market_name, "variety": Variety.variety_name}
    col = allowed.get(sort.lstrip("-"))
    if col is None:
        raise HTTPException(400, f"sort must be one of {list(allowed)}")
    total = s.scalar(select(func.count()).select_from(stmt.subquery()))
    stmt = stmt.order_by(col.desc() if sort.startswith("-") else col.asc(), PriceObservation.id)
    rows = s.execute(stmt.offset((page - 1) * page_size).limit(page_size)).mappings().all()
    out = []
    for r in rows:
        d = {k: _clean(v) for k, v in dict(r).items()}
        for k in ("min_price", "max_price", "modal_price"):
            d[k] = float(d[k]) if d[k] is not None else None
            d[k + "_inr"] = format_inr(d[k]) if d[k] is not None else None
        out.append(d)
    return {"total": total, "page": page, "page_size": page_size, "rows": out}


@app.get("/api/prices/compare")
def compare(market_a: str, market_b: str, f: Filters = Depends(), s: Session = Depends(get_session)):
    """Compare two markets on matching dates, for one comparable product."""
    f.market = None
    df = load_df(s, f)
    require_single_product(df)
    if df.empty:
        return {"rows": [], "ranking": [], "summary": None}
    pair = an.compare_markets(df, market_a, market_b)
    ranking = an.market_ranking(df)
    ranking["price_inr"] = ranking["price"].map(format_inr)
    summary = None
    if not pair.empty:
        summary = {
            "matched_dates": len(pair),
            "avg_diff": float(pair["diff"].mean()),
            "avg_diff_inr": format_inr(pair["diff"].mean()),
            "avg_diff_pct": float(pair["diff_pct"].mean()),
            "a_higher_share_pct": float((pair["diff"] > 0).mean() * 100),
        }
    return {"summary": summary, "rows": records(pair), "ranking": records(ranking),
            "spread": records(an.market_spread(df).tail(365))}


@app.get("/api/analytics/moving-averages")
def moving_averages(f: Filters = Depends(), s: Session = Depends(get_session)):
    df = load_df(s, f)
    require_single_product(df)
    ser = an.moving_averages(an.daily_changes(an.daily_series(df)))
    monthly = an.monthly_average(an.daily_series(df))
    return {
        "basis": "median across reporting markets per date; moving averages over observations",
        "series": records(ser),
        "monthly": records(an.year_on_year(an.month_on_month(monthly))),
        "annual": records(an.annual_average(an.daily_series(df))),
        "extremes": an.historical_extremes(an.daily_series(df)),
    }


@app.get("/api/analytics/volatility")
def volatility(window: int = Query(30, ge=5, le=365), f: Filters = Depends(), s: Session = Depends(get_session)):
    df = load_df(s, f)
    require_single_product(df)
    v = an.rolling_volatility(an.daily_series(df), window)
    return {"window_observations": window, "series": records(v)}


@app.get("/api/analytics/seasonality")
def seasonality(f: Filters = Depends(), s: Session = Depends(get_session)):
    df = load_df(s, f)
    require_single_product(df)
    ser = an.daily_series(df)
    monthly = an.monthly_average(ser)
    return {
        "method": "average of (monthly mean / that year's mean x 100) for each calendar month",
        "seasonal_index": records(an.seasonality(ser)),
        "monthly": records(an.year_on_year(an.month_on_month(monthly))),
        "extremes": an.historical_extremes(ser),
    }


@app.get("/api/analytics/commodity-index")
def commodity_index(
    series: list[str] = Query(..., description="commodity|variety|product_form|price_type, repeatable"),
    base_month: date | None = None,
    s: Session = Depends(get_session),
):
    monthly = {}
    for spec in series:
        parts = spec.split("|")
        if len(parts) != 4:
            raise HTTPException(400, "series must be commodity|variety|product_form|price_type")
        f = Filters(commodity=parts[0], variety=parts[1], product_form=parts[2], price_type=parts[3],
                    market=None, district=None, grade=None, start=None, end=None, period=None,
                    include_reference=False)
        df = load_df(s, f)
        monthly[spec] = an.monthly_average(an.daily_series(df))
    idx = an.commodity_index(monthly, base_month)
    return {
        "method": "Each series' monthly average price (INR) divided by its own average in the base month, x 100. "
                  "Base month = first month in which every selected series has data, unless given. "
                  "Absolute prices are never compared across commodities.",
        "base_month": idx.attrs.get("base_month"),
        "rows": records(idx),
    }


@app.get("/api/ingestion/status")
def ingestion_status(limit: int = Query(50, le=500), s: Session = Depends(get_session)):
    logs = s.execute(
        select(IngestionLog, Commodity.slug).outerjoin(Commodity, Commodity.id == IngestionLog.commodity_id)
        .order_by(IngestionLog.started_at.desc()).limit(limit)
    ).all()
    cps = s.scalars(select(IngestionCheckpoint)).all()
    return {
        "runs": [
            {"id": l.id, "commodity": slug, "source": l.source, "job_type": l.job_type, "status": l.status,
             "started_at": l.started_at, "completed_at": l.completed_at, "fetched": l.records_fetched,
             "inserted": l.records_inserted, "updated": l.records_updated, "rejected": l.records_rejected,
             "error": l.error_message, "rejection_samples": l.rejection_samples}
            for l, slug in logs
        ],
        "checkpoints": [
            {"source": c.source, "job": c.job_key, "next_offset": c.next_offset, "total": c.total_records,
             "complete": c.is_complete, "updated_at": c.updated_at} for c in cps
        ],
    }


@app.get("/api/health")
def health(s: Session = Depends(get_session)):
    s.execute(select(1))
    per_commodity = commodities(s)
    sources = [
        {"source": d.source_name, "url": d.source_url, "type": d.source_type, "licence": d.licence_information,
         "last_successful_fetch": d.last_successful_fetch}
        for d in s.scalars(select(DataSource)).all()
    ]
    last_ok = s.scalar(select(func.max(IngestionLog.completed_at)).where(IngestionLog.status == "success"))
    failed = s.scalar(select(func.count(IngestionLog.id)).where(IngestionLog.status == "failed"))
    stale = s.execute(
        select(Market.market_name, Market.district, Commodity.slug, func.max(PriceObservation.arrival_date))
        .join(PriceObservation, PriceObservation.market_id == Market.id)
        .join(Commodity, Commodity.id == PriceObservation.commodity_id)
        .group_by(Market.id, Commodity.slug)
        .order_by(func.max(PriceObservation.arrival_date))
    ).all()
    return {
        "status": "ok",
        "database": "reachable",
        "last_successful_ingestion": last_ok,
        "failed_jobs_total": failed,
        "coverage": per_commodity,
        "sources": sources,
        "latest_report_per_market": [
            {"market": m, "district": d, "commodity": c, "last_date": ld} for m, d, c, ld in stale
        ],
    }


@app.get("/api/analytics/gaps")
def gaps(min_gap_days: int = Query(30, ge=2), f: Filters = Depends(), s: Session = Depends(get_session)):
    """Missing reporting periods per market: gaps between consecutive observations."""
    df = load_df(s, f)
    if df.empty:
        return []
    out = []
    for (market, commodity), g in df.groupby(["market", "commodity"]):
        d = g["arrival_date"].drop_duplicates().sort_values()
        delta = d.diff().dt.days
        for end, days in zip(d[delta >= min_gap_days], delta[delta >= min_gap_days]):
            out.append({"market": market, "commodity": commodity,
                        "gap_end": end.date().isoformat(), "gap_days": int(days)})
    return sorted(out, key=lambda r: -r["gap_days"])[:500]


EXPORT_COLUMNS = [
    "commodity_name", "market", "district", "variety", "grade", "product_form", "price_type", "arrival_date",
    "min_price", "max_price", "modal_price", "normalised_unit", "arrivals", "original_min_price",
    "original_max_price", "original_modal_price", "original_unit", "original_currency", "is_converted_reference",
    "conversion_method", "conversion_rate", "source", "source_record_id", "fetched_at",
]


@app.get("/api/export")
def export(fmt: str = Query("csv", pattern="^(csv|xlsx)$"), f: Filters = Depends(),
           s: Session = Depends(get_session)):
    rows = s.execute(base_query(f).order_by(PriceObservation.arrival_date)).mappings().all()
    df = pd.DataFrame(rows, columns=list(rows[0].keys()) if rows else EXPORT_COLUMNS)
    df = df[[c for c in EXPORT_COLUMNS if c in df.columns]]
    df = df.rename(columns={"min_price": "min_price_inr", "max_price": "max_price_inr",
                            "modal_price": "modal_price_inr", "normalised_unit": "price_unit"})
    if "fetched_at" in df:
        df["fetched_at"] = pd.to_datetime(df["fetched_at"]).dt.tz_localize(None)
    name = f"kci-prices-{f.commodity or 'all'}-{today_ist().isoformat()}"
    if fmt == "csv":
        buf = io.StringIO()
        buf.write("# All prices in Indian Rupees (INR). Original source values and units kept in original_* columns.\n")
        df.to_csv(buf, index=False)
        return StreamingResponse(iter([buf.getvalue().encode("utf-8-sig")]), media_type="text/csv",
                                 headers={"Content-Disposition": f'attachment; filename="{name}.csv"'})
    buf = io.BytesIO()
    with pd.ExcelWriter(buf, engine="openpyxl") as xw:
        df.to_excel(xw, sheet_name="prices_INR", index=False)
        ws = xw.sheets["prices_INR"]
        for col in ("min_price_inr", "max_price_inr", "modal_price_inr"):
            if col in df.columns:
                letter = ws.cell(row=1, column=df.columns.get_loc(col) + 1).column_letter
                for cell in ws[letter][1:]:
                    cell.number_format = '"₹"#,##,##0.00'
        pd.DataFrame({"note": ["All prices are Indian Rupees (INR).",
                               "price_type separates mandi, farmgate and auction prices.",
                               "Rows with is_converted_reference = True are converted reference prices, "
                               "not observed local market prices."]}).to_excel(xw, sheet_name="README", index=False)
    return StreamingResponse(iter([buf.getvalue()]),
                             media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                             headers={"Content-Disposition": f'attachment; filename="{name}.xlsx"'})
