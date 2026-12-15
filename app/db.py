from sqlalchemy import create_engine, inspect, text
from sqlalchemy.orm import declarative_base, sessionmaker
from .config import DATABASE_URL

connect_args = {"check_same_thread": False} if DATABASE_URL.startswith("sqlite") else {}
engine = create_engine(DATABASE_URL, connect_args=connect_args, pool_pre_ping=True)
SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False)
Base = declarative_base()

# Lightweight additive migration for Phase 1 -> 1.1 (new columns only).
_NEW_COLUMNS = {
    "products": {"source": "VARCHAR(60) DEFAULT 'manual'"},
    "content_jobs": {"payload": "TEXT DEFAULT ''", "next_retry_at": "TIMESTAMP"},
    "publish_queue": {"dedupe_key": "VARCHAR(200)", "job_id": "INTEGER"},
}

def ensure_columns():
    insp = inspect(engine)
    tables = insp.get_table_names()
    with engine.begin() as conn:
        for table, cols in _NEW_COLUMNS.items():
            if table not in tables:
                continue
            existing = {c["name"] for c in insp.get_columns(table)}
            for name, ddl in cols.items():
                if name not in existing:
                    conn.execute(text(f"ALTER TABLE {table} ADD COLUMN {name} {ddl}"))

def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
