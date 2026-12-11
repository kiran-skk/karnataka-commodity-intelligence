import json
from datetime import date

import httpx
from sqlalchemy import func, select

from kci.ingestion.base import IngestionStats, RawObservation, Repository, clean_market_name
from kci.ingestion.coffeeboard import parse_report
from kci.ingestion.datagovin import AgmarknetAdapter, DataGovClient, record_to_observation
from kci.models import IngestionCheckpoint, Market, PriceObservation
from kci.units import CurrencyConversion
from tests.conftest import FIXTURES

CURRENT = json.loads((FIXTURES / "datagovin_current_arecanut_2026-12-11_p1.json").read_text())


def test_market_name_cleaning():
    assert clean_market_name("Hanagal APMC") == "Hanagal"
    assert clean_market_name("  K.R.Nagar   APMC ") == "K.R.Nagar"
    assert clean_market_name("Mangalore") == "Mangalore"


def test_parse_real_datagovin_record():
    o = record_to_observation(CURRENT["records"][3], "arecanut")
    assert (o.market_name, o.district, o.variety, o.grade) == ("Shikaripura", "Shivamogga", "Rashi", "FAQ")
    assert o.arrival_date == date(2026, 12, 11)
    assert o.modal_price == 46900 and o.original_unit == "quintal" and o.original_currency == "INR"


def test_history_field_names():
    rec = {"Arrival_Date": "18/01/2014", "Commodity": "Arecanut(Betelnut/Supari)", "District": "Chitradurga",
           "Grade": "Medium", "Market": "Chitradurga", "Max_Price": "20519", "Min_Price": "20109",
           "Modal_Price": "20330", "State": "Karnataka", "Variety": "api"}
    o = record_to_observation(rec, "arecanut")
    assert o.variety == "Api" and o.min_price == 20109 and o.arrival_date == date(2014, 1, 18)


def test_cocoa_form_is_not_assumed():
    rec = dict(CURRENT["records"][0], commodity="Cocoa")
    assert "not specified" in record_to_observation(rec, "cocoa").product_form


def _ingest(session, records):
    stats = IngestionStats()
    repo = Repository(session)
    obs = [record_to_observation(r, "arecanut") for r in records]
    repo.upsert(obs, stats)
    session.commit()
    return stats


def test_upsert_and_duplicate_detection(session):
    s1 = _ingest(session, CURRENT["records"])
    assert s1.inserted == 10 and s1.updated == 0
    s2 = _ingest(session, CURRENT["records"])  # identical re-run
    assert s2.inserted == 0 and s2.updated == 0
    assert session.scalar(select(func.count(PriceObservation.id))) == 10
    # same market from history without the APMC suffix maps to one market row
    assert session.scalar(select(func.count(Market.id)).where(Market.market_name == "Hanagal")) == 1


def test_changed_price_is_updated_not_duplicated(session):
    _ingest(session, CURRENT["records"][:1])
    changed = dict(CURRENT["records"][0], min_price=24000, modal_price=24500)
    s = _ingest(session, [changed])
    assert s.inserted == 0 and s.updated == 1
    row = session.scalar(select(PriceObservation))
    assert float(row.modal_price) == 24500


def test_validation_rejects_bad_rows():
    bad = [
        dict(min_price=500, max_price=100, modal_price=300),   # min > max
        dict(min_price=100, max_price=500, modal_price=900),   # modal outside range
        dict(min_price=0, max_price=0, modal_price=0),         # zero
        dict(min_price=None, max_price=None, modal_price=None),
    ]
    for b in bad:
        rec = dict(CURRENT["records"][0], **b)
        try:
            record_to_observation(rec, "arecanut")
        except ValueError:
            continue
        raise AssertionError(f"accepted invalid row {b}")


def test_unit_normalisation_keeps_original(session):
    repo = Repository(session)
    stats = IngestionStats()
    repo.upsert([RawObservation(
        commodity_slug="arabica-coffee", market_name="Test", arrival_date=date(2026, 12, 10),
        variety="Arabica Parchment", product_form="Parchment", price_type="farmgate",
        min_price=21500, max_price=22000, original_unit="50kg", source="test")], stats)
    session.commit()
    row = session.scalar(select(PriceObservation))
    assert float(row.min_price) == 430 and float(row.max_price) == 440 and row.normalised_unit == "kg"
    assert float(row.original_min_price) == 21500 and row.original_unit == "50kg"
    assert row.modal_price is None  # a range is never turned into a made-up modal price


def test_foreign_currency_rejected_or_flagged(session):
    repo = Repository(session)
    stats = IngestionStats()
    base = dict(commodity_slug="arabica-coffee", market_name="ICE NY", arrival_date=date(2026, 12, 10),
                variety="Arabica futures", price_type="international_benchmark", modal_price=6.16,
                original_unit="kg", original_currency="USD", source="test")
    repo.upsert([RawObservation(**base)], stats)
    assert stats.rejected == 1 and stats.inserted == 0
    conv = CurrencyConversion(rate=92.71, rate_date=date(2026, 12, 10), method="Coffee Board report rate")
    repo.upsert([RawObservation(**base, conversion=conv)], stats)
    session.commit()
    row = session.scalar(select(PriceObservation))
    assert row.is_converted_reference and float(row.conversion_rate) == 92.71
    assert float(row.original_modal_price) == 6.16 and float(row.modal_price) == round(6.16 * 92.71, 2)


def test_coffee_board_report_parsing():
    obs = parse_report((FIXTURES / "coffeeboard_2026-12-11.pdf").read_bytes())
    farm = {o.variety: o for o in obs if o.price_type == "farmgate"}
    assert farm["Arabica Parchment"].min_price == 21500 and farm["Arabica Parchment"].max_price == 22000
    assert farm["Arabica Cherry"].min_price == 10500 and farm["Arabica Cherry"].max_price == 12000
    assert all(o.arrival_date == date(2026, 12, 10) for o in obs)
    auction = {(o.variety, o.grade): o.modal_price for o in obs if o.price_type == "auction"}
    assert auction[("Arabica Plantation", "AA (crop 26-27)")] == 732
    assert auction[("Arabica Plantation", "AAA (crop 25-26)")] == 606
    assert auction[("Arabica Cherry", "BBB (crop 25-26)")] == 326
    assert not any("Robusta" in o.variety for o in obs)


def _mock_history(total=25, fail_at_offset=None):
    calls = []

    def handler(request: httpx.Request):
        off = int(request.url.params["offset"])
        calls.append(off)
        if fail_at_offset is not None and off == fail_at_offset:
            return httpx.Response(500)
        recs = []
        for i in range(off, min(off + 10, total)):
            recs.append({"Arrival_Date": f"{(i % 28) + 1:02d}/01/2015", "Commodity": "Arecanut(Betelnut/Supari)",
                         "District": "Testdistrict", "Grade": "Medium", "Market": f"M{i // 28}",
                         "Max_Price": "200", "Min_Price": "100", "Modal_Price": "150", "State": "Karnataka",
                         "Variety": "Rashi"})
        return httpx.Response(200, json={"status": "ok", "total": total, "records": recs})

    return handler, calls


def test_backfill_paginates_and_resumes(session, monkeypatch):
    monkeypatch.setattr("kci.ingestion.datagovin.time.sleep", lambda *_: None)
    handler, calls = _mock_history(total=25, fail_at_offset=20)
    client = DataGovClient(api_key="test", transport=httpx.MockTransport(handler))
    client.page_size = 10
    adapter = AgmarknetAdapter("arecanut", client=client)
    repo, stats = Repository(session), IngestionStats()
    try:
        adapter.run_backfill(session, repo, stats)
    except httpx.HTTPStatusError:
        session.rollback()
    cp = session.scalar(select(IngestionCheckpoint))
    assert cp.next_offset == 20 and not cp.is_complete  # progress kept despite the failure

    handler2, calls2 = _mock_history(total=25)
    client2 = DataGovClient(api_key="test", transport=httpx.MockTransport(handler2))
    client2.page_size = 10
    AgmarknetAdapter("arecanut", client=client2).run_backfill(session, Repository(session), IngestionStats())
    assert calls2 == [20]  # resumed at the checkpoint, not from zero
    cp = session.scalar(select(IngestionCheckpoint))
    assert cp.is_complete and cp.next_offset == 25
    assert session.scalar(select(func.count(PriceObservation.id))) == 25
