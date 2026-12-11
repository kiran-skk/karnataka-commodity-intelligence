"""AGMARKNET mandi prices through the data.gov.in Open Government Data API.

Two resources are used:
* CURRENT  - today's prices only (lower-case field names).
* HISTORY  - "Variety-wise Daily Market Prices Data of Commodity", Karnataka arecanut from 2014
             (capitalised field names).
Prices are INR per quintal as published by AGMARKNET.
"""
from __future__ import annotations

import logging
import time
from datetime import date, datetime

import httpx
from sqlalchemy.orm import Session
from tenacity import retry, retry_if_exception_type, stop_after_attempt, wait_exponential

from kci.config import get_settings
from kci.ingestion.base import (
    Adapter,
    IngestionStats,
    RawObservation,
    Repository,
    clean_market_name,
    get_checkpoint,
)

log = logging.getLogger(__name__)

BASE = "https://api.data.gov.in/resource/"
CURRENT_RESOURCE = "9ef84268-d588-465a-a308-a864a43d0070"
HISTORY_RESOURCE = "35985678-0d79-46b4-9ed6-6f13308a1d24"
SOURCE = "data.gov.in/agmarknet"

# Our commodity slug -> AGMARKNET commodity name.
# Coffee is deliberately absent: AGMARKNET "Coffee" does not say Arabica or Robusta.
AGMARKNET_NAMES = {
    "arecanut": "Arecanut(Betelnut/Supari)",
    "cocoa": "Cocoa",
}


class SourceUnavailable(RuntimeError):
    pass


def parse_date(text: str) -> date:
    for fmt in ("%d/%m/%Y", "%Y-%m-%d", "%d-%m-%Y"):
        try:
            return datetime.strptime(text.strip(), fmt).date()
        except ValueError:
            continue
    raise ValueError(f"unparseable date {text!r}")


def _num(v):
    if v in (None, "", "NA", "NR"):
        return None
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def tidy_variety(v: str | None) -> str:
    v = (v or "").strip() or "Other"
    return v.title() if v.islower() else v


def _get(rec: dict, *names):
    for n in names:
        if n in rec and rec[n] not in (None, ""):
            return rec[n]
    return None


def record_to_observation(rec: dict, commodity_slug: str) -> RawObservation:
    """Map one API record (either resource's field naming) to a RawObservation."""
    form = "" if commodity_slug != "cocoa" else "as reported (wet/dry not specified)"
    arrival = parse_date(_get(rec, "arrival_date", "Arrival_Date"))
    market = clean_market_name(_get(rec, "market", "Market") or "")
    district = (_get(rec, "district", "District") or "").strip()
    variety = tidy_variety(_get(rec, "variety", "Variety"))
    grade = (_get(rec, "grade", "Grade") or "").strip()
    rid = "|".join([district, market, variety, grade, arrival.isoformat()])
    return RawObservation(
        commodity_slug=commodity_slug,
        market_name=market,
        district=district,
        state=(_get(rec, "state", "State") or "Karnataka").strip(),
        arrival_date=arrival,
        variety=variety,
        grade=grade,
        product_form=form,
        price_type="mandi",
        min_price=_num(_get(rec, "min_price", "Min_Price")),
        max_price=_num(_get(rec, "max_price", "Max_Price")),
        modal_price=_num(_get(rec, "modal_price", "Modal_Price")),
        original_currency="INR",
        original_unit="quintal",
        source=SOURCE,
        source_record_id=rid,
    )


class DataGovClient:
    def __init__(self, api_key: str | None = None, timeout: float | None = None, transport=None):
        s = get_settings()
        self.api_key = api_key or s.effective_data_gov_key
        self.is_demo_key = self.api_key == s.data_gov_in_demo_key
        # The demo key is capped at 10 rows per request by data.gov.in.
        self.page_size = 10 if self.is_demo_key else 1000
        self.http = httpx.Client(timeout=timeout or s.http_timeout_seconds, transport=transport,
                                 headers={"User-Agent": "kci-ingest/1.0"})

    @retry(
        reraise=True,
        stop=stop_after_attempt(5),
        wait=wait_exponential(multiplier=2, min=2, max=60),
        retry=retry_if_exception_type((httpx.TransportError, httpx.HTTPStatusError, SourceUnavailable)),
    )
    def fetch(self, resource: str, filters: dict, offset: int = 0, limit: int | None = None) -> dict:
        params = {"api-key": self.api_key, "format": "json", "offset": offset,
                  "limit": limit or self.page_size}
        for k, v in filters.items():
            params[f"filters[{k}]"] = v
        resp = self.http.get(BASE + resource, params=params)
        if resp.status_code == 429:
            time.sleep(30)
            raise SourceUnavailable("rate limited")
        resp.raise_for_status()
        data = resp.json()
        if data.get("status") not in (None, "ok"):
            raise SourceUnavailable(str(data.get("message")))
        return data

    def iterate(self, resource: str, filters: dict, start_offset: int = 0, max_pages: int | None = None):
        """Yield (offset_after_page, total, records) page by page."""
        offset, pages = start_offset, 0
        while True:
            data = self.fetch(resource, filters, offset)
            records = data.get("records") or []
            total = int(data.get("total") or 0)
            offset += len(records)
            yield offset, total, records
            pages += 1
            if not records or offset >= total or (max_pages and pages >= max_pages):
                return
            time.sleep(0.5)  # be polite to a free public API


class AgmarknetAdapter(Adapter):
    source = SOURCE

    def __init__(self, commodity_slug: str, client: DataGovClient | None = None, state: str = "Karnataka"):
        if commodity_slug not in AGMARKNET_NAMES:
            raise ValueError(f"No AGMARKNET mapping for {commodity_slug}")
        self.commodity_slug = commodity_slug
        self.client = client or DataGovClient()
        self.state = state

    def _ingest(self, repo: Repository, stats: IngestionStats, records: list[dict]) -> None:
        good = []
        for rec in records:
            stats.fetched += 1
            try:
                good.append(record_to_observation(rec, self.commodity_slug))
            except ValueError as e:
                stats.reject(rec, str(e))
        repo.upsert(good, stats)

    def run_daily(self, s: Session, repo: Repository, stats: IngestionStats) -> None:
        filters = {"state.keyword": self.state, "commodity": AGMARKNET_NAMES[self.commodity_slug]}
        for _, _, records in self.client.iterate(CURRENT_RESOURCE, filters):
            self._ingest(repo, stats, records)
            s.flush()

    def run_backfill(self, s: Session, repo: Repository, stats: IngestionStats,
                     max_pages: int | None = None, district: str | None = None, **kw) -> None:
        """Resumable: progress is committed after every page, so a killed job continues where it stopped."""
        filters = {"State": self.state, "Commodity": AGMARKNET_NAMES[self.commodity_slug]}
        if district:
            filters["District"] = district
        job_key = "history:" + "|".join(f"{k}={v}" for k, v in sorted(filters.items()))
        cp = get_checkpoint(s, self.source, job_key)
        if cp.is_complete:
            log.info("backfill %s already complete", job_key)
            return
        for offset, total, records in self.client.iterate(HISTORY_RESOURCE, filters, cp.next_offset, max_pages):
            self._ingest(repo, stats, records)
            cp.next_offset = offset
            cp.total_records = total
            cp.is_complete = offset >= total or not records
            s.commit()  # checkpoint
            log.info("backfill %s: %s/%s", job_key, offset, total)
