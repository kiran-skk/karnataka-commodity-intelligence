# Karnataka Agricultural Commodity Intelligence

**Daily Prices | Historical Trends | Market Analytics** for **Arecanut, Arabica Coffee and Cocoa** in Karnataka.
All prices are shown in Indian Rupees (₹) with Indian number formatting (₹1,25,000).

| Part | Technology | Hosting (free tier) |
|---|---|---|
| Frontend (8 pages, mobile-first) | Next.js, TypeScript, Tailwind CSS, Recharts | Vercel Hobby |
| API | Python, FastAPI, SQLAlchemy, Pandas | Vercel Hobby (Python function) |
| Database | PostgreSQL + Alembic migrations | Neon Free (1 GB) |
| Daily ingestion, backfill, backups | Python scripts | GitHub Actions |

Everything can be set up and run from an Android phone browser: see **[docs/DEPLOYMENT_ANDROID.md](docs/DEPLOYMENT_ANDROID.md)**.

## What data is real, and where it comes from

See **[docs/DATA_SOURCES.md](docs/DATA_SOURCES.md)** for coverage and limitations. In short:

* **Arecanut**: AGMARKNET mandi prices via data.gov.in, daily, with history from 2014 (₹/quintal).
* **Arabica coffee**: Coffee Board of India daily report: Karnataka farmgate range for parchment and cherry
  (reported ₹/50 kg, shown ₹/kg) and ICTA auction prices by grade (₹/kg). Not mandi prices.
* **Cocoa**: no official daily Karnataka source found yet. The adapter collects AGMARKNET cocoa rows if any
  Karnataka market reports them. The app shows "no data" instead of guessing.

Prices are never invented, interpolated or carried forward. Mandi, farmgate, auction and international
benchmark prices are stored with a `price_type` and never mixed in one series.

## Repository layout

```
backend/   kci/ (models, ingestion adapters, analytics, API), alembic/ migrations, tests/
frontend/  Next.js app (src/app/* pages)
.github/workflows/  ci, daily ingestion, historical backfill, weekly backup, connectivity check
docs/      data sources, architecture, Android deployment, backup & restore
```

## API

`GET /api/commodities`, `/api/markets`, `/api/prices/latest`, `/api/prices/history`, `/api/prices/compare`,
`/api/prices/varieties`, `/api/analytics/seasonality`, `/api/analytics/volatility`,
`/api/analytics/moving-averages`, `/api/analytics/commodity-index`, `/api/analytics/gaps`, `/api/health`,
`/api/ingestion/status`, `/api/export?fmt=csv|xlsx`. Interactive docs at `/docs` on the deployed API.

## Running locally (optional, needs a computer)

```
cd backend && pip install -r requirements-dev.txt
export DATABASE_URL=postgresql+psycopg://user:pass@localhost:5432/kci
alembic upgrade head && python -m kci.ingestion.run daily && uvicorn app:app
cd frontend && npm ci && NEXT_PUBLIC_API_URL=http://localhost:8000 npm run dev
```
Tests: `cd backend && TEST_DATABASE_URL=... python -m pytest`.
