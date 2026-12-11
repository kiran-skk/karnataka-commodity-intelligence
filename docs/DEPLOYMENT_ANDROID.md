# Setting everything up from an Android phone

Everything below uses Chrome on Android. Where a GitHub page hides a setting on mobile, open Chrome's ⋮ menu and
tick **Desktop site**. Total recurring cost: **₹0**. No credit card is needed for GitHub, Neon or Vercel free plans.

## 1. Free data.gov.in API key
1. Open **data.gov.in** → **Sign In / Register** → register with email and mobile, verify both.
2. Menu → **My Account** → **My API Key** → copy the key. Do not share it in chats or commit it.

## 2. Free database (Neon)
1. Open **neon.com** → **Sign up** → **Continue with GitHub**.
2. Create a project: name `kci`, PostgreSQL version default, region **AWS Asia Pacific (Singapore)** (closest to
   India).
3. On the project dashboard tap **Connect** → copy the connection string (starts with `postgresql://`).

## 3. Store the secrets in GitHub
1. Open the repository on github.com → **Settings** → **Secrets and variables** → **Actions** →
   **New repository secret**.
2. Add `DATABASE_URL` = the Neon connection string.
3. Add `DATA_GOV_IN_API_KEY` = your data.gov.in key.

## 4. Load data
1. Repository → **Actions** → **Daily ingestion** → **Run workflow**. This creates the tables and loads today's
   prices. It then runs by itself at 10:00 and 19:00 IST.
2. **Actions** → **Historical backfill** → **Run workflow** (commodity `arecanut`, pages `100`). Each run loads up to
   1,00,000 rows and the job continues nightly from where it stopped until all history is in.
3. Watch progress on the app's **Data Health** page or in the Actions run log.

## 5. Deploy the API (Vercel)
1. Open **vercel.com** → **Sign Up** → **Continue with GitHub** → Hobby (free).
2. **Add New… → Project** → import `karnataka-commodity-intelligence`.
3. **Root Directory** → `backend`. Framework preset: FastAPI (auto-detected).
4. **Environment Variables**: `DATABASE_URL` = the Neon string. → **Deploy**.
5. Copy the deployment URL (e.g. `https://kci-api.vercel.app`). Check `https://…/api/health` opens.

## 6. Deploy the website (Vercel)
1. **Add New… → Project** → import the same repository again.
2. **Root Directory** → `frontend` (Next.js auto-detected).
3. Environment Variables: `NEXT_PUBLIC_API_URL` = the API URL from step 5;
   `NEXT_PUBLIC_GITHUB_REPO` = `kiran-skk/karnataka-commodity-intelligence`. → **Deploy**.
4. Back in the API project → Settings → Environment Variables → add `CORS_ORIGINS` = the website URL → Redeploy.
5. On the phone, open the website → Chrome ⋮ → **Add to Home screen**.

## Daily administration from the phone
* **Manual refresh**: Data Health page → *Run ingestion now* (opens GitHub → Run workflow).
* **Errors**: GitHub emails you when a scheduled job fails; the Data Health page lists failed jobs and rejected rows.
* **Exports**: Data Explorer → Download CSV / Excel.
* **Backups**: Actions → Weekly backup → Artifacts.

## Free-tier limits (checked December 2026)
| Service | Free allowance | This project's use |
|---|---|---|
| GitHub Actions | Unlimited minutes for public repositories | ~10 min/day |
| Neon Free | 1 GB storage, 100 CU-hours/month, scales to zero after 5 min | ~0.2–0.3 GB for all arecanut history |
| Vercel Hobby | Non-commercial use, function bundles up to 500 MB | 2 projects |

Vercel Hobby is for personal, non-commercial use. If the site is used commercially, the alternatives are Netlify /
Cloudflare Pages for the frontend and Render free web service for the API.

## If GitHub's servers cannot reach data.gov.in
Some Indian government sites block servers outside India. The **Source connectivity check** workflow shows whether
that happens. If it does, the zero-cost fallback is an Oracle Cloud Always Free VM in the Mumbai or Hyderabad region
running the same `python -m kci.ingestion.run daily` command from cron, or a self-hosted GitHub Actions runner there.
Oracle asks for a card at sign-up for identity checks but does not charge for Always Free resources.

## 7. India ingestion server (Oracle Cloud Always Free) — required for arecanut and cocoa
Tested 11 Dec 2026: GitHub's servers are in the US, and data.gov.in refuses them. A free Oracle Cloud VM in Mumbai
fetches arecanut and cocoa instead; GitHub Actions keeps fetching the Coffee Board report.

1. Open **oracle.com/cloud/free** → **Start for free**. Choose **Home Region: India West (Mumbai)** (Always Free
   resources exist only in your home region, and it cannot be changed later). A card is asked for identity
   verification; Always Free resources are not charged. Stay on the free tier (do not upgrade to Pay As You Go).
2. In the Oracle console (Desktop site on): ☰ → **Compute** → **Instances** → **Create instance**.
   * Image: **Canonical Ubuntu 24.04**. Shape: **VM.Standard.E2.1.Micro** (Always Free eligible).
   * Networking: keep defaults (a public IP is needed for outbound internet).
   * SSH keys: choose **No SSH keys** (not needed; everything is automatic).
   * **Show advanced options → Management → Paste cloud-init script**: paste the contents of
     `deploy/oracle/cloud-init.sh` after replacing the two `PASTE_…` values with your Neon connection string and
     data.gov.in key.
   * **Create**.
3. Within ~15 minutes the server installs itself and runs the first fetch. Check the app's **Data Health** page:
   arecanut rows appear, and the backfill progress line starts counting. Backfill then runs nightly at 02:30 IST
   until complete; daily fetches run at 10:00 and 19:00 IST.
4. To change a secret later: terminate the instance and create it again with a new cloud-init script (the data is
   in Neon, so nothing is lost).
