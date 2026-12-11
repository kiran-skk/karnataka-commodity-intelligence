"""Tests run against a real PostgreSQL database (TEST_DATABASE_URL), migrated with Alembic.

Synthetic numbers in these tests are test data only and never written to the real database.
Real captured API/PDF responses live in tests/fixtures and are labelled with their capture date.
"""
import os
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, text

from kci import db
from kci.db import normalise_url

TEST_URL = normalise_url(os.environ.get("TEST_DATABASE_URL", "postgresql+psycopg://kci:kci@localhost:5432/kci_test"))
ROOT = Path(__file__).resolve().parents[1]
FIXTURES = Path(__file__).parent / "fixtures"


@pytest.fixture(scope="session")
def engine():
    eng = create_engine(TEST_URL)
    with eng.begin() as c:
        c.execute(text("DROP SCHEMA public CASCADE; CREATE SCHEMA public;"))
    cfg = Config(str(ROOT / "alembic.ini"))
    cfg.set_main_option("script_location", str(ROOT / "alembic"))
    cfg.attributes["url"] = TEST_URL
    command.upgrade(cfg, "head")
    db.set_engine(eng)
    return eng


@pytest.fixture()
def session(engine):
    from sqlalchemy.orm import Session

    with engine.begin() as c:
        c.execute(text(
            "TRUNCATE price_observations, ingestion_logs, ingestion_checkpoints, varieties, markets, "
            "commodities, data_sources RESTART IDENTITY CASCADE"))
    s = Session(engine, expire_on_commit=False)
    from kci.ingestion.base import Repository
    Repository(s).seed()
    s.commit()
    yield s
    s.close()
