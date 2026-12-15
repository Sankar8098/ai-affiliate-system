import os
os.environ.setdefault("DATABASE_URL", "sqlite:///./test.db")
os.environ.setdefault("ADMIN_TOKEN", "test-admin-token")
os.environ.setdefault("META_APP_SECRET", "test-meta-secret")
os.environ.setdefault("APP_ENV", "development")
HEADERS = {"X-Admin-Token": "test-admin-token"}
