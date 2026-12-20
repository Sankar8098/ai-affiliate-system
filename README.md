# AI Affiliate System

[![CI](https://github.com/Sankar8098/ai-affiliate-system/actions/workflows/ci.yml/badge.svg)](https://github.com/Sankar8098/ai-affiliate-system/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)

A lightweight, manual-approval-first automation system that helps
Tamil-speaking creators produce affiliate Reels: product intake and
scoring, Tamil script/caption generation, FFmpeg 9:16 video rendering, and
a review queue before anything is published.

> **Status:** early-stage (v0.1.x), actively maintained. Instagram
> publishing and DM automation are **disabled by default** and stay off
> until the correct Professional account and Meta permissions are verified.
> Nothing in this project scrapes marketplaces or sends unsolicited
> messages.

## Why this exists

Regional-language creators are underserved by affiliate tooling, which is
mostly English-first and assumes large budgets. This project runs on free
or low-cost tiers (SQLite locally, PostgreSQL + a small container on
Railway), keeps a human in the approval loop, and bakes platform-policy
guardrails into the code instead of relying on operator discipline alone.

## Features

- **Product intake with provenance** — manual entry, dashboard/CSV import,
  authorized feeds, and Amazon Creators API status; every product is
  labelled by source. No marketplace scraping.
- **Tamil content generation** — scripts, captions, hashtags, and affiliate
  disclosures, with optional Gemini generation and a safe local fallback.
- **FFmpeg Reel renderer** — 1080×1920 MP4 with animated subtitles, price,
  CTA, and disclosure overlay; optional voiceover upload or commercial TTS
  (Azure/Google). Non-commercial TTS such as OmniVoice is deliberately not
  used for affiliate content.
- **Approval-first publishing** — publish queue with manual approval,
  duplicate-publish prevention, atomic job claiming, stale-job recovery,
  and retry backoff. Pause/Stop blocks publishing and DMs immediately.
- **Policy guardrails** — affiliate disclosure in caption, subtitles, and
  DM text; comment-DM deduplication; direct approved affiliate links by
  default (tracking redirect off until program policy is verified);
  wrong-account protection via expected-username verification.
- **Security hardening** — `ADMIN_TOKEN` required in production, only
  `/health` is public, Meta webhook HMAC-SHA256 signature verification with
  constant-time comparison, upload type/size and affiliate-URL allowlist
  validation. Secrets live in environment variables only.
- **Scheduling and budgets** — daily pipeline in Asia/Kolkata time,
  publish slots, resource metrics, and render/storage budget guards.

## Quick start (local)

Requirements: Python 3.11+ and FFmpeg.

```bash
git clone https://github.com/Sankar8098/ai-affiliate-system.git
cd ai-affiliate-system
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
.venv/bin/uvicorn app.main:app --reload --port 8000
# open http://localhost:8000
```

Generate a clearly-labelled sample Reel (sample data, for testing only):

```bash
.venv/bin/python scripts/make_sample.py            # music + subtitles
.venv/bin/python scripts/make_sample.py voice.mp3  # + voiceover file
```

Run the test suite:

```bash
.venv/bin/pip install pytest
.venv/bin/python -m pytest tests -q
```

## Configuration

Copy `.env.example` and set values for your environment. Never commit real
secrets. Key variables:

| Variable | Purpose |
| --- | --- |
| `APP_ENV` | `production` requires `ADMIN_TOKEN` and locks private APIs |
| `DATABASE_URL` | PostgreSQL URL; omit for local SQLite |
| `ADMIN_TOKEN` | Token for the dashboard and private APIs |
| `DATA_DIR` | Persistent directory for uploads/outputs (e.g. `/data`) |
| `GEMINI_API_KEY` | Optional; enables Gemini Tamil script generation |
| `TTS_PROVIDER` + keys | Optional commercial Tamil TTS (Azure/Google) |
| `INSTAGRAM_ENABLED`, `DM_ENABLED` | Keep `false` until Meta account + permissions are verified |
| `META_*` | Meta app credentials, used only when Instagram is enabled |
| `DAILY_PIPELINE_TIME`, `DAILY_PUBLISH_TIMES` | Asia/Kolkata schedule |
| `MAX_DAILY_RENDERS`, `MAX_DATA_MB` | Resource budget guards |

## Deployment

The project ships a `Dockerfile` and `railway.toml` for Railway (single
replica, PostgreSQL plugin, and a volume mounted at `DATA_DIR`). See
[DEPLOYMENT.md](DEPLOYMENT.md) for step-by-step staging instructions.
Deployment is always an explicit operator action — merging code does not
deploy anything by itself.

## Project layout

```text
app/        FastAPI backend (API, pipeline, worker, renderer, TTS, Meta)
static/     Mobile-friendly dashboard
scripts/    Sample Reel generator
tests/      Automated tests (security, scheduling, worker, end-to-end)
data/       Local uploads/outputs (git-ignored)
```

## Contributing and security

Contributions are welcome — see [CONTRIBUTING.md](CONTRIBUTING.md).
Please report vulnerabilities privately as described in
[SECURITY.md](SECURITY.md), never in a public issue.

## License

[MIT](LICENSE) © 2026 Sankar8098
