"""Shared ingestion machinery: record model, validation, de-duplicating upsert, logs, checkpoints."""
from __future__ import annotations

import json
import logging
import re
from abc import ABC, abstractmethod
from collections.abc import Iterable
from datetime import date, datetime, timezone
from zoneinfo import ZoneInfo

IST = ZoneInfo("Asia/Kolkata")


def today_ist() -> date:
    return datetime.now(IST).date()

from pydantic import BaseModel, field_validator, model_validator
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.orm import Session

from kci.models import (
    PRICE_TYPES,
    Commodity,
    DataSource,
    IngestionCheckpoint,
    IngestionLog,
    Market,
    PriceObservation,
    Variety,
)
from kci.units import CurrencyConversion, convert_price, ensure_inr

log = logging.getLogger(__name__)

# Seed data. New commodities are added here (or via SQL), never via new tables.
COMMODITIES = [
    {
        "slug": "arecanut",
        "commodity_name": "Arecanut",
        "category": "plantation",
        "standard_unit": "quintal",
        "description": "Arecanut (betelnut/supari). Mandi prices from AGMARKNET via data.gov.in.",
    },
    {
        "slug": "arabica-coffee",
        "commodity_name": "Arabica Coffee",
        "category": "plantation",
        "standard_unit": "kg",
        "description": "Arabica cherry, parchment and clean coffee. Coffee Board of India reports.",
    },
    {
        "slug": "cocoa",
        "commodity_name": "Cocoa",
        "category": "plantation",
        "standard_unit": "kg",
        "description": "Wet and dry cocoa beans, kept as separate product forms.",
    },
]

SOURCES = [
    {
        "source_name": "data.gov.in/agmarknet",
        "source_url": "https://data.gov.in/catalog/current-daily-price-various-commodities-various-markets-mandi",
        "source_type": "mandi",
        "licence_information": "Government Open Data License - India (GODL)",
    },
    {
        "source_name": "coffeeboard.gov.in/daily-report",
        "source_url": "https://coffeeboard.gov.in/Market_Info.aspx",
        "source_type": "farmgate/auction",
        "licence_information": "Coffee Board of India public report. Board disclaims accuracy guarantees.",
    },
    {
        "source_name": "manual-import",
        "source_url": None,
        "source_type": "import",
        "licence_information": "User supplied file; attribution kept per row in source_record_id.",
    },
]


def clean_market_name(name: str) -> str:
    """'Hanagal APMC' and 'Hanagal' are the same market; AGMARKNET history omits the suffix."""
    name = re.sub(r"\s+", " ", name or "").strip()
    name = re.sub(r"\s*\(?\bAPMC\b\)?$", "", name, flags=re.I).strip()
    return name


class RawObservation(BaseModel):
    """One observation after parsing, before it touches the database."""

    commodity_slug: str
    market_name: str
    district: str = ""
    state: str = "Karnataka"
    source_market_code: str | None = None
    arrival_date: date
    variety: str = "Other"
    grade: str = ""
    product_form: str = ""
    price_type: str = "mandi"
    min_price: float | None = None
    max_price: float | None = None
    modal_price: float | None = None
    arrivals: float | None = None
    original_currency: str = "INR"
    original_unit: str
    source: str
    source_record_id: str | None = None
    conversion: CurrencyConversion | None = None

    model_config = {"arbitrary_types_allowed": True}

    @field_validator("price_type")
    @classmethod
    def _price_type(cls, v: str) -> str:
        if v not in PRICE_TYPES:
            raise ValueError(f"price_type must be one of {PRICE_TYPES}")
        return v

    @field_validator("variety", "grade", "product_form", "market_name", "district", "state")
    @classmethod
    def _strip(cls, v: str) -> str:
        return re.sub(r"\s+", " ", v or "").strip()

    @model_validator(mode="after")
    def _prices(self):
        prices = [p for p in (self.min_price, self.max_price, self.modal_price) if p is not None]
        if not prices:
            raise ValueError("no price reported")
        if any(p <= 0 for p in prices):
            raise ValueError("non-positive price")
        if self.min_price is not None and self.max_price is not None and self.min_price > self.max_price:
            raise ValueError(f"min {self.min_price} > max {self.max_price}")
        if self.modal_price is not None:
            if self.min_price is not None and self.modal_price < self.min_price:
                raise ValueError(f"modal {self.modal_price} < min {self.min_price}")
            if self.max_price is not None and self.modal_price > self.max_price:
                raise ValueError(f"modal {self.modal_price} > max {self.max_price}")
        if self.arrival_date > today_ist():
            raise ValueError("arrival date is in the future")
        if not self.market_name:
            raise ValueError("missing market")
        return self


class IngestionStats:
    def __init__(self) -> None:
        self.fetched = 0
        self.inserted = 0
        self.updated = 0
        self.rejected = 0
        self.rejections: list[dict] = []

    def reject(self, row, reason: str) -> None:
        self.rejected += 1
        if len(self.rejections) < 50:
            self.rejections.append({"reason": reason, "row": str(row)[:300]})


class Repository:
    """Caches reference rows so bulk loads do not query per record."""

    def __init__(self, session: Session) -> None:
        self.s = session
        self._commodities: dict[str, Commodity] = {}
        self._markets: dict[tuple, int] = {}
        self._varieties: dict[tuple, int] = {}

    def seed(self) -> None:
        for c in COMMODITIES:
            if not self.s.scalar(select(Commodity).where(Commodity.slug == c["slug"])):
                self.s.add(Commodity(**c))
        for src in SOURCES:
            if not self.s.scalar(select(DataSource).where(DataSource.source_name == src["source_name"])):
                self.s.add(DataSource(**src))
        self.s.flush()

    def commodity(self, slug: str) -> Commodity:
        if slug not in self._commodities:
            c = self.s.scalar(select(Commodity).where(Commodity.slug == slug))
            if c is None:
                raise KeyError(f"Unknown commodity {slug!r}; seed it first")
            self._commodities[slug] = c
        return self._commodities[slug]

    def market_id(self, name: str, district: str, state: str, code: str | None) -> int:
        key = (name.lower(), district.lower(), state.lower())
        if key not in self._markets:
            stmt = (
                pg_insert(Market)
                .values(market_name=name, district=district, state=state, source_market_code=code)
                .on_conflict_do_nothing(constraint="uq_market")
            )
            self.s.execute(stmt)
            mid = self.s.scalar(
                select(Market.id).where(
                    Market.market_name == name, Market.district == district, Market.state == state
                )
            )
            self._markets[key] = mid
        return self._markets[key]

    def variety_id(self, commodity_id: int, variety: str, grade: str, form: str) -> int:
        key = (commodity_id, variety.lower(), grade.lower(), form.lower())
        if key not in self._varieties:
            stmt = (
                pg_insert(Variety)
                .values(commodity_id=commodity_id, variety_name=variety, grade=grade, product_form=form)
                .on_conflict_do_nothing(constraint="uq_variety")
            )
            self.s.execute(stmt)
            vid = self.s.scalar(
                select(Variety.id).where(
                    Variety.commodity_id == commodity_id,
                    Variety.variety_name == variety,
                    Variety.grade == grade,
                    Variety.product_form == form,
                )
            )
            self._varieties[key] = vid
        return self._varieties[key]

    def upsert(self, records: Iterable[RawObservation], stats: IngestionStats) -> None:
        """Insert new observations; update a duplicate only if its prices changed."""
        rows = {}
        for r in records:
            try:
                is_ref = ensure_inr(r.original_currency, r.conversion)
            except ValueError as e:
                stats.reject(r.model_dump(exclude={"conversion"}), str(e))
                continue
            commodity = self.commodity(r.commodity_slug)
            target = commodity.standard_unit
            factor_rate = r.conversion.rate if r.conversion else 1.0

            def norm(p):
                if p is None:
                    return None
                return convert_price(p * factor_rate, r.original_unit, target)

            market_id = self.market_id(r.market_name, r.district, r.state, r.source_market_code)
            variety_id = self.variety_id(commodity.id, r.variety, r.grade, r.product_form)
            row = dict(
                commodity_id=commodity.id,
                market_id=market_id,
                variety_id=variety_id,
                arrival_date=r.arrival_date,
                grade=r.grade,
                product_form=r.product_form,
                price_type=r.price_type,
                min_price=norm(r.min_price),
                max_price=norm(r.max_price),
                modal_price=norm(r.modal_price),
                arrivals=r.arrivals,
                original_min_price=r.min_price,
                original_max_price=r.max_price,
                original_modal_price=r.modal_price,
                original_currency=r.original_currency.upper(),
                original_unit=r.original_unit,
                normalised_currency="INR",
                normalised_unit=target,
                is_converted_reference=is_ref,
                source=r.source,
                source_record_id=r.source_record_id,
                conversion_method=r.conversion.method if r.conversion else None,
                conversion_rate=r.conversion.rate if r.conversion else None,
                conversion_date=r.conversion.rate_date if r.conversion else None,
                fetched_at=datetime.now(timezone.utc),
            )
            key = (r.source, commodity.id, market_id, variety_id, r.arrival_date, r.price_type)
            if key in rows:
                # Same key twice in one batch: keep the first, count the rest as duplicates.
                stats.reject(r.model_dump(exclude={"conversion"}), "duplicate within batch")
                continue
            rows[key] = row
        if not rows:
            return
        values = list(rows.values())
        for i in range(0, len(values), 1000):
            chunk = values[i : i + 1000]
            stmt = pg_insert(PriceObservation).values(chunk)
            excluded = stmt.excluded
            changed = (
                PriceObservation.min_price.is_distinct_from(excluded.min_price)
                | PriceObservation.max_price.is_distinct_from(excluded.max_price)
                | PriceObservation.modal_price.is_distinct_from(excluded.modal_price)
                | PriceObservation.arrivals.is_distinct_from(excluded.arrivals)
            )
            stmt = stmt.on_conflict_do_update(
                constraint="uq_observation",
                set_={
                    "min_price": excluded.min_price,
                    "max_price": excluded.max_price,
                    "modal_price": excluded.modal_price,
                    "arrivals": excluded.arrivals,
                    "original_min_price": excluded.original_min_price,
                    "original_max_price": excluded.original_max_price,
                    "original_modal_price": excluded.original_modal_price,
                    "fetched_at": excluded.fetched_at,
                    "updated_at": datetime.now(timezone.utc),
                },
                where=changed,
            ).returning(_xmax_is_zero())  # Postgres: freshly inserted rows have xmax = 0
            result = self.s.execute(stmt).all()
            ins = sum(1 for r in result if r[-1])
            stats.inserted += ins
            stats.updated += len(result) - ins


def _xmax_is_zero():
    from sqlalchemy import literal_column

    return literal_column("(xmax = 0)").label("inserted")


def get_checkpoint(s: Session, source: str, job_key: str) -> IngestionCheckpoint:
    cp = s.scalar(
        select(IngestionCheckpoint).where(
            IngestionCheckpoint.source == source, IngestionCheckpoint.job_key == job_key
        )
    )
    if cp is None:
        cp = IngestionCheckpoint(source=source, job_key=job_key, next_offset=0)
        s.add(cp)
        s.flush()
    return cp


class Adapter(ABC):
    """One adapter per source/commodity. Failures are logged, never propagated to other adapters."""

    source: str
    commodity_slug: str | None = None

    @abstractmethod
    def run_daily(self, s: Session, repo: Repository, stats: IngestionStats) -> None: ...

    def run_backfill(self, s: Session, repo: Repository, stats: IngestionStats, **kw) -> None:
        raise NotImplementedError(f"{self.source} has no historical backfill")


def start_log(s: Session, repo: Repository, adapter: Adapter, job_type: str) -> IngestionLog:
    cid = repo.commodity(adapter.commodity_slug).id if adapter.commodity_slug else None
    entry = IngestionLog(commodity_id=cid, source=adapter.source, job_type=job_type, status="running")
    s.add(entry)
    s.flush()
    return entry


def finish_log(entry: IngestionLog, stats: IngestionStats, error: str | None = None) -> None:
    entry.completed_at = datetime.now(timezone.utc)
    entry.records_fetched = stats.fetched
    entry.records_inserted = stats.inserted
    entry.records_updated = stats.updated
    entry.records_rejected = stats.rejected
    entry.rejection_samples = json.dumps(stats.rejections) if stats.rejections else None
    if error:
        entry.status = "failed"
        entry.error_message = error[:4000]
    else:
        entry.status = "success" if stats.rejected == 0 else "partial"
