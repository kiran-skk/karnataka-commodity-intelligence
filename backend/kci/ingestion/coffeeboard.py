"""Coffee Board of India "Daily Coffee Market Report" (PDF) adapter.

The report is served by an ASP.NET postback on https://coffeeboard.gov.in/Market_Info.aspx.
From each report we take, for Arabica only:
* "Raw Coffee Price (Karnataka)" in ₹/50 kg  -> price_type=farmgate, state-level range (no modal).
* "ICTA Auction Prices ₹/Kg"                  -> price_type=auction, by grade, ICTA Bengaluru.
ICE futures and ICO indicator prices in the same report are international benchmarks and are
NOT ingested as local prices.
"""
from __future__ import annotations

import html
import io
import logging
import re
from datetime import date, datetime

import httpx
import pdfplumber
from sqlalchemy.orm import Session
from tenacity import retry, stop_after_attempt, wait_exponential

from kci.config import get_settings
from kci.ingestion.base import Adapter, IngestionStats, RawObservation, Repository

log = logging.getLogger(__name__)

URL = "https://coffeeboard.gov.in/Market_Info.aspx"
SOURCE = "coffeeboard.gov.in/daily-report"
STATE_MARKET = "Karnataka (Coffee Board state quote)"
AUCTION_MARKET = "ICTA Auction, Bengaluru"

_DATE_RE = re.compile(r"(\d{2})\.(\d{2})\.(\d{4})")


def _d(text: str) -> date:
    m = _DATE_RE.search(text)
    if not m:
        raise ValueError(f"no dd.mm.yyyy date in {text!r}")
    return date(int(m.group(3)), int(m.group(2)), int(m.group(1)))


def _lines(page) -> list[list[dict]]:
    """Group words into visual lines (words within 2pt vertically)."""
    words = sorted(page.extract_words(), key=lambda w: (w["top"], w["x0"]))
    lines: list[list[dict]] = []
    for w in words:
        if lines and abs(lines[-1][0]["top"] - w["top"]) <= 2:
            lines[-1].append(w)
        else:
            lines.append([w])
    return [sorted(line, key=lambda w: w["x0"]) for line in lines]


def _text(line) -> str:
    return " ".join(w["text"] for w in line)


def _num(s: str) -> float | None:
    s = s.replace(",", "").strip()
    try:
        return float(s)
    except ValueError:
        return None


def parse_report(pdf_bytes: bytes) -> list[RawObservation]:
    obs: list[RawObservation] = []
    with pdfplumber.open(io.BytesIO(pdf_bytes)) as pdf:
        page = pdf.pages[0]
        lines = _lines(page)

    # ---- Raw coffee price (Karnataka), ₹/50 kg ------------------------------------------------
    for i, line in enumerate(lines):
        t = _text(line)
        if t.startswith("Raw Coffee Price (Karnataka)"):
            as_on = _d(t)
            if "50" not in t:
                raise ValueError(f"unexpected unit in {t!r}")
            # next line with numbers: four ranges in order AP, AC, RP, RC
            for nxt in lines[i + 1 : i + 4]:
                nums = [_num(w["text"]) for w in nxt if _num(w["text"]) is not None]
                if len(nums) >= 4:
                    labels = [("Arabica Parchment", "Parchment"), ("Arabica Cherry", "Cherry")]
                    for k, (variety, form) in enumerate(labels):
                        lo, hi = nums[2 * k], nums[2 * k + 1]
                        obs.append(RawObservation(
                            commodity_slug="arabica-coffee", market_name=STATE_MARKET,
                            district="", state="Karnataka", arrival_date=as_on,
                            variety=variety, grade="Uncured (raw)", product_form=form,
                            price_type="farmgate", min_price=lo, max_price=hi, modal_price=None,
                            original_currency="INR", original_unit="50kg", source=SOURCE,
                            source_record_id=f"raw-karnataka|{variety}|{as_on.isoformat()}",
                        ))
                    break
            break

    # ---- ICTA auction prices, ₹/kg ------------------------------------------------------------
    header = None
    as_on = None
    for line in lines:
        t = _text(line)
        if t.startswith("ICTA Auction Prices"):
            as_on = _d(t)
            continue
        if as_on and header is None and {"MNEB", "AA", "PB"} <= {w["text"] for w in line}:
            header = [((w["x0"] + w["x1"]) / 2, w["text"]) for w in line if w["text"] != "Grade"]
            continue
        if header and t.startswith("Arabica"):
            m = re.match(r"(Arabica (?:Plantation|Cherry)) \((\d{2}-\d{2})\)", t)
            if not m:
                continue
            kind, crop = m.group(1), m.group(2)
            form = "Clean coffee (Plantation/washed)" if "Plantation" in kind else "Clean coffee (Cherry/natural)"
            for w in line:
                v = _num(w["text"])
                if v is None or w["text"].startswith("("):
                    continue
                cx = (w["x0"] + w["x1"]) / 2
                grade = min(header, key=lambda h: abs(h[0] - cx))[1]
                obs.append(RawObservation(
                    commodity_slug="arabica-coffee", market_name=AUCTION_MARKET,
                    district="Bengaluru Urban", state="Karnataka", arrival_date=as_on,
                    variety=kind, grade=f"{grade} (crop {crop})", product_form=form,
                    price_type="auction", min_price=None, max_price=None, modal_price=v,
                    original_currency="INR", original_unit="kg", source=SOURCE,
                    source_record_id=f"icta|{kind}|{crop}|{grade}|{as_on.isoformat()}",
                ))
        if header and t.startswith("Grade") and "RKR" in t:
            break  # Robusta table starts: out of scope
    return obs


class CoffeeBoardClient:
    def __init__(self, transport=None):
        self.http = httpx.Client(timeout=get_settings().http_timeout_seconds, transport=transport,
                                 follow_redirects=True, headers={"User-Agent": "kci-ingest/1.0"})

    @retry(reraise=True, stop=stop_after_attempt(4), wait=wait_exponential(multiplier=2, min=2, max=30))
    def latest_report(self) -> bytes:
        page = self.http.get(URL)
        page.raise_for_status()
        fields = dict(re.findall(r'<input[^>]*name="([^"]+)"[^>]*value="([^"]*)"', page.text))
        form = {k: html.unescape(v) for k, v in fields.items()}
        form["__EVENTTARGET"] = "lbnmarketinfo"
        form["__EVENTARGUMENT"] = ""
        resp = self.http.post(URL, data=form)
        resp.raise_for_status()
        if not resp.content.startswith(b"%PDF"):
            raise RuntimeError("Coffee Board did not return a PDF")
        return resp.content


class CoffeeBoardAdapter(Adapter):
    source = SOURCE
    commodity_slug = "arabica-coffee"

    def __init__(self, client: CoffeeBoardClient | None = None):
        self.client = client or CoffeeBoardClient()

    def ingest_pdf(self, repo: Repository, stats: IngestionStats, pdf_bytes: bytes) -> None:
        records = parse_report(pdf_bytes)
        stats.fetched += len(records)
        if not records:
            stats.reject("report", "no Arabica prices found in report (layout change?)")
        repo.upsert(records, stats)

    def run_daily(self, s: Session, repo: Repository, stats: IngestionStats) -> None:
        self.ingest_pdf(repo, stats, self.client.latest_report())
