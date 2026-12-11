"""Analytics over actual observations only. Nothing here fills or invents missing dates.

Conventions
* A "series" is one comparable product: same commodity, variety, grade, product form,
  price type and unit. Different product forms are never mixed.
* `price` is the modal price. If a source reports only a range (e.g. Coffee Board farmgate),
  `price` is the range midpoint and `price_basis` says so.
* Moving averages are over the last N *observations* (trading days with data), not calendar days.
* Monthly / annual averages are means of the observations inside that calendar period.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

OBS_COLUMNS = ["arrival_date", "price", "min_price", "max_price", "market", "variety", "price_basis"]


def with_price(df: pd.DataFrame) -> pd.DataFrame:
    """Add `price` and `price_basis` columns from modal/min/max."""
    df = df.copy()
    modal = pd.to_numeric(df.get("modal_price"), errors="coerce")
    lo = pd.to_numeric(df.get("min_price"), errors="coerce")
    hi = pd.to_numeric(df.get("max_price"), errors="coerce")
    mid = (lo + hi) / 2
    df["price"] = modal.where(modal.notna(), mid)
    df["price_basis"] = np.where(modal.notna(), "modal", np.where(mid.notna(), "range midpoint", None))
    df["arrival_date"] = pd.to_datetime(df["arrival_date"])
    return df.dropna(subset=["price"])


def daily_series(df: pd.DataFrame) -> pd.DataFrame:
    """One value per date: the median across reporting markets for that date.

    Callers must already have filtered to one comparable product.
    """
    if df.empty:
        return pd.DataFrame(columns=["arrival_date", "price", "markets"])
    g = df.groupby("arrival_date").agg(price=("price", "median"), markets=("price", "size"))
    return g.reset_index().sort_values("arrival_date")


def daily_changes(series: pd.DataFrame) -> pd.DataFrame:
    s = series.sort_values("arrival_date").copy()
    s["prev_price"] = s["price"].shift(1)
    s["prev_date"] = s["arrival_date"].shift(1)
    s["change"] = s["price"] - s["prev_price"]
    s["pct_change"] = s["change"] / s["prev_price"] * 100
    return s


def moving_averages(series: pd.DataFrame, windows=(7, 30, 90)) -> pd.DataFrame:
    s = series.sort_values("arrival_date").copy()
    for w in windows:
        # min_periods = w: no average until there are w real observations
        s[f"ma_{w}"] = s["price"].rolling(window=w, min_periods=w).mean()
    return s


def monthly_average(series: pd.DataFrame) -> pd.DataFrame:
    if series.empty:
        return pd.DataFrame(columns=["month", "avg_price", "observations"])
    s = series.set_index("arrival_date")["price"]
    m = s.resample("MS").agg(["mean", "count"])
    m = m[m["count"] > 0].reset_index()  # months with no data are omitted, not zero-filled
    m.columns = ["month", "avg_price", "observations"]
    return m


def annual_average(series: pd.DataFrame) -> pd.DataFrame:
    if series.empty:
        return pd.DataFrame(columns=["year", "avg_price", "min_price", "max_price", "observations"])
    s = series.copy()
    s["year"] = s["arrival_date"].dt.year
    a = s.groupby("year")["price"].agg(["mean", "min", "max", "count"]).reset_index()
    a.columns = ["year", "avg_price", "min_price", "max_price", "observations"]
    return a


def month_on_month(monthly: pd.DataFrame) -> pd.DataFrame:
    m = monthly.sort_values("month").copy()
    prev_month = m["month"] - pd.DateOffset(months=1)
    lookup = dict(zip(m["month"], m["avg_price"]))
    m["prev_avg"] = [lookup.get(p) for p in prev_month]  # only the true previous month counts
    m["mom_pct"] = (m["avg_price"] - m["prev_avg"]) / m["prev_avg"] * 100
    return m


def year_on_year(monthly: pd.DataFrame) -> pd.DataFrame:
    m = monthly.sort_values("month").copy()
    lookup = dict(zip(m["month"], m["avg_price"]))
    m["prev_year_avg"] = [lookup.get(p - pd.DateOffset(years=1)) for p in m["month"]]
    m["yoy_pct"] = (m["avg_price"] - m["prev_year_avg"]) / m["prev_year_avg"] * 100
    return m


def historical_extremes(series: pd.DataFrame) -> dict:
    if series.empty:
        return {}
    hi = series.loc[series["price"].idxmax()]
    lo = series.loc[series["price"].idxmin()]
    return {
        "max_price": float(hi["price"]),
        "max_date": hi["arrival_date"].date().isoformat(),
        "min_price": float(lo["price"]),
        "min_date": lo["arrival_date"].date().isoformat(),
    }


def rolling_volatility(series: pd.DataFrame, window: int = 30) -> pd.DataFrame:
    """Rolling standard deviation of observation-to-observation % changes."""
    s = series.sort_values("arrival_date").copy()
    s["ret_pct"] = s["price"].pct_change() * 100
    s[f"volatility_{window}"] = s["ret_pct"].rolling(window=window, min_periods=window).std()
    return s


def market_spread(df: pd.DataFrame) -> pd.DataFrame:
    """Per date: highest and lowest market price for the same product, and the spread."""
    if df.empty:
        return pd.DataFrame(columns=["arrival_date", "high", "low", "spread", "spread_pct", "markets"])
    g = df.groupby("arrival_date")["price"].agg(["max", "min", "count"]).reset_index()
    g.columns = ["arrival_date", "high", "low", "markets"]
    g = g[g["markets"] >= 2]
    g["spread"] = g["high"] - g["low"]
    g["spread_pct"] = g["spread"] / g["low"] * 100
    return g


def compare_markets(df: pd.DataFrame, market_a: str, market_b: str) -> pd.DataFrame:
    """Matched-date comparison: only dates where both markets reported."""
    a = df[df["market"] == market_a].groupby("arrival_date")["price"].median()
    b = df[df["market"] == market_b].groupby("arrival_date")["price"].median()
    j = pd.concat({"a": a, "b": b}, axis=1, join="inner").reset_index()
    j["diff"] = j["a"] - j["b"]
    j["diff_pct"] = j["diff"] / j["b"] * 100
    return j


def market_ranking(df: pd.DataFrame, as_of=None) -> pd.DataFrame:
    """Rank markets by their latest price on or before `as_of` (default: latest date in data)."""
    if df.empty:
        return pd.DataFrame(columns=["market", "price", "arrival_date", "rank"])
    d = df if as_of is None else df[df["arrival_date"] <= pd.Timestamp(as_of)]
    latest = d.sort_values("arrival_date").groupby("market").tail(1)
    latest = latest.sort_values("price", ascending=False)[["market", "price", "arrival_date"]]
    latest["rank"] = range(1, len(latest) + 1)
    return latest.reset_index(drop=True)


def seasonality(series: pd.DataFrame) -> pd.DataFrame:
    """Average price by calendar month, as % of each year's annual mean (removes trend)."""
    if series.empty:
        return pd.DataFrame(columns=["month", "seasonal_index", "years"])
    s = series.copy()
    s["year"] = s["arrival_date"].dt.year
    s["month"] = s["arrival_date"].dt.month
    ym = s.groupby(["year", "month"])["price"].mean().reset_index()
    ym["annual_mean"] = ym.groupby("year")["price"].transform("mean")
    ym["rel"] = ym["price"] / ym["annual_mean"] * 100
    out = ym.groupby("month").agg(seasonal_index=("rel", "mean"), years=("year", "nunique")).reset_index()
    return out


def commodity_index(monthly_by_commodity: dict[str, pd.DataFrame], base_month=None) -> pd.DataFrame:
    """Normalised price index, base = 100.

    Each commodity's monthly average is divided by its own average in the base month, times 100.
    The base month defaults to the earliest month for which *every* commodity has data, so all
    lines start at 100 together. Months a commodity did not report are left empty (NaN).
    """
    frames = {k: v.set_index("month")["avg_price"] for k, v in monthly_by_commodity.items() if not v.empty}
    if not frames:
        return pd.DataFrame(columns=["month"])
    wide = pd.concat(frames, axis=1).sort_index()
    if base_month is None:
        common = wide.dropna()
        if common.empty:
            return pd.DataFrame(columns=["month"])
        base_month = common.index[0]
    base = wide.loc[pd.Timestamp(base_month)]
    idx = wide.divide(base) * 100
    idx = idx.reset_index().rename(columns={"index": "month"})
    idx.attrs["base_month"] = pd.Timestamp(base_month).date().isoformat()
    return idx
