# Railway Staging Deployment (owner steps — no purchase needed for trial)

## 1. GitHub
1. Connect GitHub in Muse (link given in chat) and select/create the repository,
   OR create a private repo yourself and push this folder:
   `git remote add origin <repo-url> && git push -u origin master`
2. Never commit `.env` or real tokens (`.gitignore` already blocks them).

## 2. Railway project (trial)
1. railway.app → Login with GitHub.
2. New Project → Deploy from GitHub repo → select this repo.
3. Dockerfile is auto-detected. Do NOT add paid plans; stay on trial.
4. Add PostgreSQL: New → Database → PostgreSQL (uses trial credit).
5. Add Volume to the app service: Settings → Volumes → mount path `/data`.
6. Settings → Networking → Generate Domain (staging URL).
7. Keep replicas = 1 (railway.toml) to protect trial budget.

## 3. Variables (Railway → app service → Variables)
Copy from `.env.example`. Minimum for staging:
APP_ENV=production, DATABASE_URL (reference the Postgres plugin variable),
ADMIN_TOKEN (long random), PUBLIC_BASE_URL (generated domain), DATA_DIR=/data.
Optional: GEMINI_API_KEY for AI scripts (fallback works without it).
Keep INSTAGRAM_ENABLED=false and DM_ENABLED=false.

## 4. Verify
- Open staging URL → dashboard loads.
- `GET /health` returns {"ok": true}.
- Enter ADMIN_TOKEN in dashboard, add a SAMPLE product, generate a video, preview it.
- Check Railway → Usage after 24h; app also caps renders/day and data MB.

## Budget guards in code
MAX_DAILY_RENDERS=10, MAX_DATA_MB=900, single replica, no GPU models.
