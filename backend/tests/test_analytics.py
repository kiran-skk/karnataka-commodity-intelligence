"""Synthetic test data only."""
import numpy as np
import pandas as pd

from kci import analytics as an


def frame(prices, dates=None, market="A"):
    dates = dates or pd.date_range("2024-01-01", periods=len(prices), freq="D")
    return an.with_price(pd.DataFrame({"arrival_date": dates, "modal_price": prices, "min_price": prices,
                                       "max_price": prices, "market": market, "variety": "Rashi"}))


def test_range_only_uses_midpoint_and_says_so():
    df = an.with_price(pd.DataFrame({"arrival_date": ["2026-12-10"], "modal_price": [None],
                                     "min_price": [21500], "max_price": [22000]}))
    assert df["price"].iloc[0] == 21750 and df["price_basis"].iloc[0] == "range midpoint"


def test_daily_change():
    s = an.daily_changes(an.daily_series(frame([100, 110, 99])))
    assert np.isnan(s["pct_change"].iloc[0])
    assert s["change"].tolist()[1:] == [10, -11]
    assert round(s["pct_change"].iloc[1], 6) == 10


def test_moving_average_needs_full_window():
    s = an.moving_averages(an.daily_series(frame(list(range(1, 11)))), windows=(7,))
    assert s["ma_7"].isna().sum() == 6
    assert s["ma_7"].iloc[6] == 4  # mean of 1..7
    assert s["ma_7"].iloc[-1] == 7  # mean of 4..10


def test_moving_average_counts_observations_not_calendar_days():
    dates = pd.to_datetime(["2024-01-01", "2024-01-02", "2024-03-01"])  # 2-month gap
    s = an.moving_averages(an.daily_series(frame([10, 20, 30], list(dates))), windows=(3,))
    assert s["ma_3"].iloc[-1] == 20 and len(s) == 3  # no filled dates


def test_monthly_average_skips_empty_months():
    dates = pd.to_datetime(["2024-01-05", "2024-01-20", "2024-04-01"])
    m = an.monthly_average(an.daily_series(frame([100, 200, 300], list(dates))))
    assert m["month"].dt.month.tolist() == [1, 4]
    assert m["avg_price"].tolist() == [150, 300]


def test_mom_only_uses_true_previous_month():
    dates = pd.to_datetime(["2024-01-05", "2024-03-01", "2024-04-01"])
    m = an.month_on_month(an.monthly_average(an.daily_series(frame([100, 200, 300], list(dates)))))
    assert np.isnan(m["mom_pct"].iloc[1])  # Feb missing: no fake comparison
    assert m["mom_pct"].iloc[2] == 50


def test_yoy():
    dates = pd.to_datetime(["2023-05-01", "2024-05-01"])
    m = an.year_on_year(an.monthly_average(an.daily_series(frame([100, 125], list(dates)))))
    assert m["yoy_pct"].iloc[1] == 25


def test_extremes_and_annual():
    s = an.daily_series(frame([5, 9, 1, 7]))
    e = an.historical_extremes(s)
    assert e["max_price"] == 9 and e["min_price"] == 1
    a = an.annual_average(s)
    assert a["avg_price"].iloc[0] == 5.5


def test_compare_markets_matches_dates_only():
    a = frame([100, 110, 120], list(pd.to_datetime(["2024-01-01", "2024-01-02", "2024-01-03"])), "A")
    b = frame([90, 100], list(pd.to_datetime(["2024-01-02", "2024-01-03"])), "B")
    c = an.compare_markets(pd.concat([a, b]), "A", "B")
    assert len(c) == 2 and c["diff"].tolist() == [20, 20]


def test_market_spread_and_ranking():
    a = frame([100, 110], market="A")
    b = frame([90, 130], market="B")
    sp = an.market_spread(pd.concat([a, b]))
    assert sp["spread"].tolist() == [10, 20]
    r = an.market_ranking(pd.concat([a, b]))
    assert r["market"].tolist() == ["B", "A"]


def test_volatility():
    s = an.rolling_volatility(an.daily_series(frame([100, 110, 100, 110, 100, 110])), window=5)
    assert s["volatility_5"].notna().sum() == 1


def test_seasonality_index():
    dates = pd.to_datetime(["2023-01-15", "2023-07-15", "2024-01-15", "2024-07-15"])
    s = an.seasonality(an.daily_series(frame([80, 120, 90, 110], list(dates))))
    jan = s[s["month"] == 1]["seasonal_index"].iloc[0]
    assert round(jan, 2) == 85.0  # (80/100 + 90/100)/2 *100


def test_commodity_index_base_100():
    m1 = pd.DataFrame({"month": pd.to_datetime(["2024-01-01", "2024-02-01", "2024-03-01"]),
                       "avg_price": [100, 110, 120]})
    m2 = pd.DataFrame({"month": pd.to_datetime(["2024-02-01", "2024-03-01"]), "avg_price": [500, 450]})
    idx = an.commodity_index({"areca": m1, "cocoa": m2})
    assert idx.attrs["base_month"] == "2024-02-01"
    feb = idx[idx["month"] == "2024-02-01"].iloc[0]
    assert feb["areca"] == 100 and feb["cocoa"] == 100
    mar = idx[idx["month"] == "2024-03-01"].iloc[0]
    assert round(mar["areca"], 4) == round(120 / 110 * 100, 4) and mar["cocoa"] == 90
    assert np.isnan(idx[idx["month"] == "2024-01-01"]["cocoa"].iloc[0])
