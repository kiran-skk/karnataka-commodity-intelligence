"""CSV / Excel import for historical files (e.g. AGMARKNET downloads, CEDA Ashoka exports).

Required columns (case-insensitive; common AGMARKNET spellings accepted):
  commodity, market, arrival_date, modal_price (or min_price/max_price), unit
Optional: district, state, variety, grade, product_form, price_type, arrivals, currency, source
"""
from __future__ import annotations

import io
from pathlib import Path

import pandas as pd

from kci.ingestion.base import IngestionStats, RawObservation, Repository, clean_market_name
from kci.ingestion.datagovin import parse_date, tidy_variety

ALIASES = {
    "commodity": ["commodity", "commodity_slug"],
    "market": ["market", "market_name", "market name"],
    "district": ["district", "district name", "district_name"],
    "state": ["state", "state name"],
    "variety": ["variety"],
    "grade": ["grade"],
    "product_form": ["product_form", "form"],
    "arrival_date": ["arrival_date", "price date", "reported date", "date", "arrival date"],
    "min_price": ["min_price", "min price", "min price (rs./quintal)", "min_x0020_price"],
    "max_price": ["max_price", "max price", "max price (rs./quintal)", "max_x0020_price"],
    "modal_price": ["modal_price", "modal price", "modal price (rs./quintal)", "modal_x0020_price"],
    "arrivals": ["arrivals", "arrivals (tonnes)"],
    "unit": ["unit", "original_unit"],
    "currency": ["currency", "original_currency"],
    "price_type": ["price_type"],
    "source": ["source"],
}

COMMODITY_NAMES = {
    "arecanut": "arecanut",
    "arecanut(betelnut/supari)": "arecanut",
    "arabica coffee": "arabica-coffee",
    "arabica-coffee": "arabica-coffee",
    "cocoa": "cocoa",
}


def read_table(name: str, data: bytes) -> pd.DataFrame:
    if name.lower().endswith((".xlsx", ".xls")):
        df = pd.read_excel(io.BytesIO(data), dtype=str)
    else:
        df = pd.read_csv(io.BytesIO(data), dtype=str)
    cols = {c.strip().lower(): c for c in df.columns}
    rename = {}
    for target, names in ALIASES.items():
        for n in names:
            if n in cols:
                rename[cols[n]] = target
                break
    df = df.rename(columns=rename)
    missing = {"commodity", "market", "arrival_date"} - set(df.columns)
    if missing:
        raise ValueError(f"missing required columns: {sorted(missing)}")
    return df


def _f(v):
    if v is None or (isinstance(v, float) and pd.isna(v)) or str(v).strip() in ("", "NA", "-"):
        return None
    return float(str(v).replace(",", ""))


def import_frame(df: pd.DataFrame, repo: Repository, stats: IngestionStats, source_label: str) -> None:
    good = []
    for idx, row in df.iterrows():
        stats.fetched += 1
        try:
            slug = COMMODITY_NAMES.get(str(row["commodity"]).strip().lower())
            if slug is None:
                raise ValueError(f"unknown commodity {row['commodity']!r}")
            unit = str(row.get("unit") or ("quintal" if slug in ("arecanut", "cocoa") else "")).strip()
            if not unit:
                raise ValueError("unit column required for coffee rows")
            good.append(RawObservation(
                commodity_slug=slug,
                market_name=clean_market_name(str(row["market"])),
                district=str(row.get("district") or "").strip(),
                state=str(row.get("state") or "Karnataka").strip(),
                arrival_date=parse_date(str(row["arrival_date"])[:10]),
                variety=tidy_variety(row.get("variety") if isinstance(row.get("variety"), str) else None),
                grade=str(row.get("grade") or "").strip() if isinstance(row.get("grade"), str) else "",
                product_form=str(row.get("product_form") or "") if isinstance(row.get("product_form"), str) else "",
                price_type=str(row.get("price_type") or "mandi") if isinstance(row.get("price_type"), str) else "mandi",
                min_price=_f(row.get("min_price")),
                max_price=_f(row.get("max_price")),
                modal_price=_f(row.get("modal_price")),
                arrivals=_f(row.get("arrivals")),
                original_currency=str(row.get("currency") or "INR") if isinstance(row.get("currency"), str) else "INR",
                original_unit=unit,
                source=str(row.get("source")) if isinstance(row.get("source"), str) else source_label,
                source_record_id=f"{source_label}#row{idx + 2}",
            ))
        except Exception as e:  # noqa: BLE001 - every bad row is recorded, not fatal
            stats.reject(dict(row), str(e))
    repo.upsert(good, stats)


def import_file(path: str | Path, repo: Repository, stats: IngestionStats) -> None:
    p = Path(path)
    import_frame(read_table(p.name, p.read_bytes()), repo, stats, f"manual-import:{p.name}")
