import json

from fastapi.testclient import TestClient

from kci.api.main import app
from kci.ingestion.base import IngestionStats, Repository
from kci.ingestion.coffeeboard import parse_report
from kci.ingestion.datagovin import record_to_observation
from tests.conftest import FIXTURES

client = TestClient(app)


def load_fixtures(session):
    repo, stats = Repository(session), IngestionStats()
    recs = json.loads((FIXTURES / "datagovin_current_arecanut_2026-12-11_p1.json").read_text())["records"]
    repo.upsert([record_to_observation(r, "arecanut") for r in recs], stats)
    repo.upsert(parse_report((FIXTURES / "coffeeboard_2026-12-11.pdf").read_bytes()), stats)
    session.commit()


def test_commodities(session):
    load_fixtures(session)
    r = client.get("/api/commodities").json()
    by = {c["slug"]: c for c in r}
    assert by["arecanut"]["observations"] == 10 and by["arecanut"]["unit_label"] == "₹/quintal"
    assert by["cocoa"]["observations"] == 0  # no fake cocoa data


def test_latest_formats_inr(session):
    load_fixtures(session)
    r = client.get("/api/prices/latest", params={"commodity": "arecanut"}).json()
    row = next(x for x in r["rows"] if x["market"] == "Shikaripura")
    assert row["price_inr"] == "₹46,900" and row["arrival_date"] == "2026-12-11"
    assert r["summary"]["markets_reporting_latest"] == 9


def test_history_pagination_and_search(session):
    load_fixtures(session)
    r = client.get("/api/prices/history", params={"commodity": "arecanut", "page_size": 3}).json()
    assert r["total"] == 10 and len(r["rows"]) == 3
    r = client.get("/api/prices/history", params={"q": "Shikari"}).json()
    assert r["total"] == 1 and r["rows"][0]["modal_price_inr"] == "₹46,900"


def test_mixed_products_refused(session):
    load_fixtures(session)
    r = client.get("/api/analytics/moving-averages", params={"commodity": "arabica-coffee"})
    assert r.status_code == 422  # parchment vs cherry vs auction grades must not be mixed


def test_single_product_series(session):
    load_fixtures(session)
    r = client.get("/api/analytics/moving-averages", params={
        "commodity": "arabica-coffee", "variety": "Arabica Parchment", "product_form": "Parchment",
        "grade": "Uncured (raw)",
        "price_type": "farmgate"}).json()
    assert r["series"][0]["price"] == 435.0  # midpoint of ₹430–440/kg


def test_compare_and_varieties(session):
    load_fixtures(session)
    v = client.get("/api/prices/varieties", params={"commodity": "arecanut"}).json()
    assert any(x["variety"] == "Rashi" for x in v)
    r = client.get("/api/prices/compare", params={"commodity": "arecanut", "variety": "Red",
                                                  "market_a": "K.R.Nagar", "market_b": "Periyapatna"})
    assert r.status_code == 422  # same variety but grades Small vs Medium: not comparable
    r = client.get("/api/prices/compare", params={"commodity": "arecanut", "variety": "Red", "grade": "Small",
                                                  "market_a": "K.R.Nagar", "market_b": "Periyapatna"}).json()
    assert r["rows"] == [] and r["summary"] is None  # no matching grade on matching dates


def test_exports(session):
    load_fixtures(session)
    r = client.get("/api/export", params={"commodity": "arecanut", "fmt": "csv"})
    text = r.content.decode("utf-8-sig")
    assert "INR" in text.splitlines()[0] and "modal_price_inr" in text and "$" not in text
    x = client.get("/api/export", params={"commodity": "arecanut", "fmt": "xlsx"})
    assert x.status_code == 200 and x.content[:2] == b"PK"


def test_health_and_status(session):
    load_fixtures(session)
    h = client.get("/api/health").json()
    assert h["database"] == "reachable" and len(h["sources"]) == 3
    assert client.get("/api/ingestion/status").status_code == 200
