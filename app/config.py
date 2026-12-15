import os
from pathlib import Path

BASE = Path(__file__).resolve().parent.parent
# Railway: attach a Volume and set DATA_DIR to its mount path (e.g. /data).
DATA = Path(os.getenv("DATA_DIR", BASE / "data"))
UPLOADS = DATA / "uploads"
OUTPUTS = DATA / "outputs"
UPLOADS.mkdir(parents=True, exist_ok=True)
OUTPUTS.mkdir(parents=True, exist_ok=True)

APP_ENV = os.getenv("APP_ENV", "development").lower()  # production on Railway
DATABASE_URL = os.getenv("DATABASE_URL", f"sqlite:///{DATA/'app.db'}")
if DATABASE_URL.startswith("postgres://"):
    DATABASE_URL = DATABASE_URL.replace("postgres://", "postgresql+psycopg2://", 1)
elif DATABASE_URL.startswith("postgresql://"):
    DATABASE_URL = DATABASE_URL.replace("postgresql://", "postgresql+psycopg2://", 1)

ADMIN_TOKEN = os.getenv("ADMIN_TOKEN", "")
if APP_ENV == "production" and (not ADMIN_TOKEN or ADMIN_TOKEN in ("change-me", "change-me-long-random")):
    raise RuntimeError("ADMIN_TOKEN must be set to a long random value in production")
PUBLIC_BASE_URL = os.getenv("PUBLIC_BASE_URL", "http://localhost:8000").rstrip("/")

# Affiliate redirect policy gate: default OFF -> direct approved affiliate links are used.
# Enable only after verifying the specific program's policy allows redirect/tracking links.
AFFILIATE_REDIRECT_ENABLED = os.getenv("AFFILIATE_REDIRECT_ENABLED", "false").lower() == "true"
AFFILIATE_REDIRECT_POLICY_VERIFIED = os.getenv("AFFILIATE_REDIRECT_POLICY_VERIFIED", "false").lower() == "true"

# Instagram / Meta — DISABLED by default.
INSTAGRAM_ENABLED = os.getenv("INSTAGRAM_ENABLED", "false").lower() == "true"
DM_ENABLED = os.getenv("DM_ENABLED", "false").lower() == "true"
META_ACCESS_TOKEN = os.getenv("META_ACCESS_TOKEN", "")
META_IG_USER_ID = os.getenv("META_IG_USER_ID", "")
META_EXPECTED_USERNAME = os.getenv("META_EXPECTED_USERNAME", "")
META_WEBHOOK_VERIFY_TOKEN = os.getenv("META_WEBHOOK_VERIFY_TOKEN", "")
META_APP_SECRET = os.getenv("META_APP_SECRET", "")
BLOCKED_USERNAMES = {"aithozhan_tam"}
IG_CONTAINER_POLL_SECONDS = float(os.getenv("IG_CONTAINER_POLL_SECONDS", "5"))
IG_CONTAINER_TIMEOUT_SECONDS = float(os.getenv("IG_CONTAINER_TIMEOUT_SECONDS", "300"))

# Commercial TTS only. OmniVoice NOT used (CC BY-NC).
TTS_PROVIDER = os.getenv("TTS_PROVIDER", "")
AZURE_SPEECH_KEY = os.getenv("AZURE_SPEECH_KEY", "")
AZURE_SPEECH_REGION = os.getenv("AZURE_SPEECH_REGION", "centralindia")
AZURE_TAMIL_VOICE = os.getenv("AZURE_TAMIL_VOICE", "ta-IN-PallaviNeural")
GOOGLE_TTS_API_KEY = os.getenv("GOOGLE_TTS_API_KEY", "")
GOOGLE_TAMIL_VOICE = os.getenv("GOOGLE_TAMIL_VOICE", "ta-IN-Wavenet-A")

TIMEZONE = "Asia/Kolkata"
DAILY_PIPELINE_TIME = os.getenv("DAILY_PIPELINE_TIME", "07:00")  # IST
DAILY_PUBLISH_TIMES = os.getenv("DAILY_PUBLISH_TIMES", "09:00,13:00,19:00")  # IST
WORKER_POLL_SECONDS = float(os.getenv("WORKER_POLL_SECONDS", "2"))
JOB_STALE_MINUTES = int(os.getenv("JOB_STALE_MINUTES", "15"))

# Gemini AI script generation (fallback template if unset/fails)
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "")
GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-2.0-flash")
# Authorized product feed (affiliate network/API you have rights to use). No scraping.
AUTHORIZED_FEED_URL = os.getenv("AUTHORIZED_FEED_URL", "")
AUTHORIZED_FEED_API_KEY = os.getenv("AUTHORIZED_FEED_API_KEY", "")
AMAZON_CREATORS_API_CONFIGURED = os.getenv("AMAZON_CREATORS_API_CONFIGURED", "false").lower() == "true"
# Budget/resource guards (Railway trial protection)
MAX_DAILY_RENDERS = int(os.getenv("MAX_DAILY_RENDERS", "10"))
MAX_DATA_MB = int(os.getenv("MAX_DATA_MB", "900"))
