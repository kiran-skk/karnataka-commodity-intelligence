"""Ingestion entry point used by GitHub Actions and by hand.

  python -m kci.ingestion.run daily                 # all commodities, each isolated
  python -m kci.ingestion.run backfill --commodity arecanut --max-pages 200
  python -m kci.ingestion.run import path/to/file.csv
"""
from __future__ import annotations

import argparse
import logging
import sys
import traceback
from datetime import datetime, timezone

from sqlalchemy import select

from kci.db import session_scope
from kci.ingestion.base import IngestionStats, Repository, finish_log, start_log
from kci.models import DataSource

log = logging.getLogger("kci.ingest")


def daily_adapters():
    from kci.ingestion.coffeeboard import CoffeeBoardAdapter
    from kci.ingestion.datagovin import AgmarknetAdapter

    return {
        "arecanut": lambda: AgmarknetAdapter("arecanut"),
        "coffeeboard": lambda: CoffeeBoardAdapter(),
        "cocoa": lambda: AgmarknetAdapter("cocoa"),
    }


def run_one(factory, job_type: str, **kw) -> bool:
    """Run one adapter in its own transaction. Returns True on success. Never raises."""
    stats = IngestionStats()
    adapter = None
    try:
        adapter = factory()
        with session_scope() as s:
            repo = Repository(s)
            repo.seed()
            entry = start_log(s, repo, adapter, job_type)
            entry_id = entry.id
            s.commit()
        with session_scope() as s:
            repo = Repository(s)
            if job_type == "daily":
                adapter.run_daily(s, repo, stats)
            else:
                adapter.run_backfill(s, repo, stats, **kw)
            src = s.scalar(select(DataSource).where(DataSource.source_name == adapter.source))
            if src:
                src.last_successful_fetch = datetime.now(timezone.utc)
            from kci.models import IngestionLog
            finish_log(s.get(IngestionLog, entry_id), stats)
        log.info("%s %s ok: fetched=%s inserted=%s updated=%s rejected=%s", adapter.source,
                 adapter.commodity_slug, stats.fetched, stats.inserted, stats.updated, stats.rejected)
        return True
    except Exception as e:  # noqa: BLE001 - isolate failures per commodity
        msg = f"{type(e).__name__}: {e}"
        log.error("adapter failed: %s\n%s", msg, traceback.format_exc())
        try:
            with session_scope() as s:
                from kci.models import IngestionLog
                entry = s.get(IngestionLog, entry_id) if "entry_id" in locals() else None
                if entry is not None:
                    finish_log(entry, stats, error=msg)
        except Exception:  # noqa: BLE001
            log.exception("could not record failure")
        return False


def main(argv=None) -> int:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    d = sub.add_parser("daily")
    d.add_argument("--only", nargs="*", choices=["arecanut", "coffeeboard", "cocoa"],
                   help="run only these adapters (default: all)")
    b = sub.add_parser("backfill")
    b.add_argument("--commodity", default="arecanut")
    b.add_argument("--district", default=None)
    b.add_argument("--max-pages", type=int, default=None)
    i = sub.add_parser("import")
    i.add_argument("path")
    args = ap.parse_args(argv)

    if args.cmd == "daily":
        adapters = daily_adapters()
        names = args.only or list(adapters)
        results = [run_one(adapters[n], "daily") for n in names]
        # Every adapter runs regardless; exit non-zero afterwards if any failed so GitHub emails you.
        return 0 if all(results) else 1
    if args.cmd == "backfill":
        from kci.ingestion.datagovin import AgmarknetAdapter

        ok = run_one(lambda: AgmarknetAdapter(args.commodity), "backfill",
                     max_pages=args.max_pages, district=args.district)
        return 0 if ok else 1
    if args.cmd == "import":
        from kci.ingestion.importer import import_file

        stats = IngestionStats()
        with session_scope() as s:
            repo = Repository(s)
            repo.seed()
            import_file(args.path, repo, stats)
        print(f"fetched={stats.fetched} inserted={stats.inserted} updated={stats.updated} rejected={stats.rejected}")
        for r in stats.rejections[:20]:
            print("  rejected:", r)
        return 0
    return 2


if __name__ == "__main__":
    sys.exit(main())
