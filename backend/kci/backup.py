"""Portable snapshot of every table as Parquet and CSV (python -m kci.backup OUTDIR).

Restore: see docs/BACKUP_AND_RESTORE.md. Parquet keeps types; CSV is for humans and spreadsheets.
"""
import sys
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd

from kci.db import get_engine

TABLES = ["commodities", "markets", "varieties", "data_sources", "price_observations",
          "ingestion_logs", "ingestion_checkpoints"]


def main(out: str) -> None:
    stamp = datetime.now(timezone.utc).strftime("%Y%m%d")
    root = Path(out) / f"kci-snapshot-{stamp}"
    root.mkdir(parents=True, exist_ok=True)
    eng = get_engine()
    for t in TABLES:
        df = pd.read_sql_table(t, eng)
        df.to_parquet(root / f"{t}.parquet", index=False)
        df.to_csv(root / f"{t}.csv", index=False)
        print(f"{t}: {len(df)} rows")
    print(root)


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "backups")
