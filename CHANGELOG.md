# Changelog

All notable changes to this project are documented here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and versions use
[Semantic Versioning](https://semver.org/).

## [Unreleased]

### Added
- MIT license, contributing guide, security policy, issue/PR templates.
- GitHub Actions CI running the test suite on every push and pull request.
- Rewritten README with installation, configuration, and deployment docs.

### Fixed
- Removed unused imports in `app/main.py` flagged by Ruff.

## [0.1.0] - 2026-12-15

### Added
- FastAPI backend with SQLAlchemy storage (SQLite locally, PostgreSQL via
  `DATABASE_URL`) and a mobile-friendly dashboard.
- Product intake with source labels (manual, dashboard import, authorized
  feed, Amazon Creators API status) — no marketplace scraping.
- Tamil script, caption, hashtag, and disclosure generation, with optional
  Gemini generation and a safe local fallback.
- FFmpeg 9:16 Reel renderer with animated subtitles, price, CTA, and
  affiliate disclosure.
- Manual-approval publish queue with duplicate-publish prevention, atomic
  job claiming, stale-job recovery, and retry backoff.
- Meta webhook HMAC signature verification; Instagram publishing and DM
  automation disabled by default and gated behind account verification.
- Daily pipeline scheduling in Asia/Kolkata time, resource metrics, and
  budget guards (`MAX_DAILY_RENDERS`, `MAX_DATA_MB`).
- Automated test suite covering security gates, validation, scheduling,
  worker recovery, and the end-to-end pipeline.
- Railway deployment configuration (`Dockerfile`, `railway.toml`,
  `DEPLOYMENT.md`).
