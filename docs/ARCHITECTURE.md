# Architecture

```
 GitHub Actions (cron)                Neon PostgreSQL (free)             Vercel (free)
 ┌──────────────────────┐  writes   ┌──────────────────────┐  reads   ┌──────────────────┐   ┌─────────────┐
 │ ingest-daily  10:00 & │ ───────▶ │ commodities, markets │ ◀─────── │ FastAPI function │◀──│ Next.js app │
 │ 19:00 IST, backfill,  │          │ varieties, price_obs │          │  /api/*          │   │ (8 pages)   │
 │ weekly backup         │          │ ingestion_logs, ...  │          └──────────────────┘   └─────────────┘
 └──────────────────────┘          └──────────────────────┘
```

* **No always-on server.** Ingestion runs as scheduled GitHub Actions jobs; the API is a serverless function.
* **Commodity-agnostic schema.** A new commodity is a row in `commodities` plus an adapter or CSV import.
* **Adapters** (`backend/kci/ingestion/`): `datagovin.py` (arecanut, cocoa), `coffeeboard.py` (Arabica),
  `importer.py` (CSV/Excel). Each run is isolated: one source failing does not stop the others, and every run is
  recorded in `ingestion_logs` with counts and sample rejected rows.
* **De-duplication**: unique key (source, commodity, market, variety, date, price type). Re-runs insert nothing;
  a changed price updates the row.
* **Backfill** is resumable: `ingestion_checkpoints` stores the next offset after every page.
* **Currency**: only INR is stored as a price. A non-INR value is rejected unless it carries a documented rate,
  date and method, and is then flagged `is_converted_reference` and hidden by default.
* **Analytics** (`kci/analytics.py`): computed from observations only; moving averages over observations; monthly
  averages skip empty months; month-on-month only against the true previous month; index base = 100 at the first
  month common to every selected series.
* **Portability**: plain PostgreSQL, plain FastAPI and Next.js. Any Postgres host and any Python/Node host work.
