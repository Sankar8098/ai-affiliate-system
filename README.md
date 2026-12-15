# AI Affiliate System — Phase 1 MVP

Lightweight modular automation for Tamil affiliate Reels. Manual-approval first.
Instagram publishing + DM automation are **disabled by default** and gated behind
environment flags + expected-username verification (wrong-account protection).

## Stack
FastAPI • SQLAlchemy (SQLite local / PostgreSQL-Supabase via `DATABASE_URL`) •
FFmpeg 9:16 renderer • mobile web dashboard • Railway Docker deploy

## Run locally
```bash
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
.venv/bin/uvicorn app.main:app --reload --port 8000
# open http://localhost:8000
```

## Sample MP4 test (labelled SAMPLE data)
```bash
.venv/bin/python scripts/make_sample.py            # music + subtitles
.venv/bin/python scripts/make_sample.py voice.mp3  # + voiceover file
```

## Deploy on Railway (owner approval required)
1. Push this folder to a GitHub repo you own.
2. Railway → New Project → Deploy from GitHub repo (Dockerfile auto-detected).
3. Add PostgreSQL plugin (or Supabase) → copy its URL into `DATABASE_URL` variable.
4. Set variables from `.env.example` (`ADMIN_TOKEN`, `PUBLIC_BASE_URL`, TTS keys).
5. Keep `INSTAGRAM_ENABLED=false`, `DM_ENABLED=false` until Meta app + correct
   Professional account permissions are verified.
6. Hostinger: point a subdomain (e.g. `go.yourdomain.in`) to Railway for tracking
   links — do NOT modify the existing website.

## Safety rules built in
- No OmniVoice (CC BY-NC non-commercial). TTS = Azure/Google commercial APIs or own voice.
- No marketplace scraping; products enter via dashboard/import from affiliate dashboards.
- Affiliate disclosure in caption, subtitles and DM text.
- Comment DM dedupe by comment_id; one private reply per comment (Meta rule).
- Duplicate video-job prevention; retries with max attempts; full automation logs.
- Secrets only via environment variables.

## Phase 1.1 production hardening
- Meta webhook `X-Hub-Signature-256` HMAC verification (`META_APP_SECRET`, constant-time compare)
- `ADMIN_TOKEN` required in production; all private APIs protected; public `/health` only
- Instagram container polling until `FINISHED` (timeout/error handled)
- Persistent worker: atomic job claim, stale-job recovery, retry backoff (`python -m app.worker` standalone or embedded)
- Daily pipeline 07:00 IST: score -> top 3 -> script -> voice -> render queue -> approval queue; publish slots 09:00/13:00/19:00 IST
- Product intake labelled by `source` (manual/dashboard_import/network_feed/amazon_creators_api) — no scraping
- Upload validation (type/size/video duration), affiliate URL domain allowlist, product data ranges
- Publish integrity: job-product match, dedupe keys, atomic publish claim
- Pause/Stop blocks publishing and DMs
- Affiliate tracking redirect OFF by default; direct approved links used until policy verified
- Railway Volume: attach volume, mount e.g. `/data`, set `DATA_DIR=/data` so uploads/outputs persist

## Phase 2
- Gemini product-specific Tamil script/caption/hashtags with safe fallback (`GEMINI_API_KEY`)
- Authorized feed import (`AUTHORIZED_FEED_URL`) + Amazon Creators API status; no scraping
- Publish/DM blocked without valid approved affiliate link
- Persistent scheduler state (IST date in DB), stale-publishing recovery to `needs_review`,
  publish timeout -> `needs_review` (no auto-retry duplicate risk), manual resolve endpoint
- Dashboard video preview + publish queue approval workflow
- Resource metrics + budget guards (`MAX_DAILY_RENDERS`, `MAX_DATA_MB`, 1 replica)
- See DEPLOYMENT.md for Railway staging steps
