# Backups and restore

* **Weekly backup** (`.github/workflows/backup.yml`, Monday 03:30 IST, or run it by hand): a `pg_dump` SQL file and a
  Parquet + CSV snapshot of every table, stored as a GitHub Actions artifact for 90 days.
  Download from phone: GitHub app or browser → repository → Actions → Weekly backup → latest run → Artifacts.
* **Neon**: the free plan also keeps 6 hours of instant restore history.
* **Exports**: the Data Explorer page downloads CSV or Excel for any filter.

## Restore into a new PostgreSQL database

1. Create the empty database (e.g. a new Neon project) and copy its connection string.
2. With a computer or Codespace: `gunzip -c kci-YYYYMMDD.sql.gz | psql "<connection string>"`.
3. Without a computer: set the new connection string as the `DATABASE_URL` secret and run the **Daily ingestion**
   workflow once; it creates the tables. Then load history again with **Historical backfill** (it resumes from
   checkpoints in the new database, starting at zero).
4. Update `DATABASE_URL` in the Vercel API project's Environment Variables and redeploy.
