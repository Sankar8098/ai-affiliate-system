"""Persistent background job worker.
- Atomic claim (queued -> running) prevents duplicate processing across workers.
- Interrupted/stale running jobs are recovered back to queued.
- Failures retry with backoff until max_attempts.
Run embedded in the API process, or standalone: python -m app.worker"""
import asyncio, datetime as dt, hashlib, json, os, time
from sqlalchemy import update
from . import config
from .db import SessionLocal, Base, engine, ensure_columns
from .models import ContentJob, Product, PublishQueue
from .services import log, tamil_script, caption_for, get_setting
from .video import render_reel

def _now():
    return dt.datetime.now(dt.timezone.utc)

def recover_stale_jobs(db, stale_minutes=None):
    stale = _now() - dt.timedelta(minutes=stale_minutes or config.JOB_STALE_MINUTES)
    rows = db.query(ContentJob).filter(ContentJob.status == "running",
                                       ContentJob.updated_at < stale).all()
    recovered = 0
    for job in rows:
        job.status = "queued" if job.attempts < job.max_attempts else "failed"
        job.next_retry_at = None
        recovered += 1
    if recovered:
        db.commit()
        log(db, "worker_recovery", f"{recovered} interrupted job(s) recovered")
    return recovered

def recover_stale_publishing(db, stale_minutes=15):
    """Interrupted publishing: outcome unknown -> needs_review (never auto-retry,
    that could duplicate-post). Owner checks Instagram, then resolves manually."""
    stale = _now() - dt.timedelta(minutes=stale_minutes)
    rows = db.query(PublishQueue).filter(PublishQueue.status == "publishing",
                                         PublishQueue.created_at < stale).all()
    for q in rows:
        q.status = "needs_review"
        q.error = "Publishing interrupted/timeout — check Instagram before resolving to avoid duplicate post"
    if rows:
        db.commit()
        log(db, "publishing_recovery", f"{len(rows)} item(s) moved to needs_review", "warning")
    return len(rows)

def claim_next_job(db):
    """Atomically claim one due queued job. Returns job or None."""
    now = _now()
    candidate = (db.query(ContentJob)
                 .filter(ContentJob.status == "queued")
                 .filter((ContentJob.next_retry_at.is_(None)) | (ContentJob.next_retry_at <= now))
                 .order_by(ContentJob.id).first())
    if not candidate:
        return None
    result = db.execute(update(ContentJob)
                        .where(ContentJob.id == candidate.id, ContentJob.status == "queued")
                        .values(status="running", attempts=ContentJob.attempts + 1, updated_at=now))
    db.commit()
    if result.rowcount != 1:
        return None  # another worker claimed it first
    db.refresh(candidate)
    return candidate

def _maybe_queue_publish(db, job, product):
    try:
        payload = json.loads(job.payload or "{}")
    except Exception:
        payload = {}
    if not payload.get("pipeline"):
        return
    dedupe = hashlib.md5(f"publish-{product.id}-{job.id}".encode()).hexdigest()
    if db.query(PublishQueue).filter_by(dedupe_key=dedupe).first():
        return
    scheduled = payload.get("scheduled_at")
    when = dt.datetime.fromisoformat(scheduled) if scheduled else None
    mode = get_setting(db, "mode", "manual")
    # Auto-approve only in auto mode with Instagram enabled; otherwise manual approval.
    status = "approved" if (mode == "auto" and config.INSTAGRAM_ENABLED) else "pending_approval"
    db.add(PublishQueue(product_id=product.id, job_id=job.id, video_path=job.output_path,
                        caption=product.caption or caption_for(product, config.PUBLIC_BASE_URL),
                        scheduled_at=when, status=status, dedupe_key=dedupe))
    db.commit()
    log(db, "publish_queued", f"product={product.id} job={job.id} status={status}")

def execute_job(db, job):
    product = db.get(Product, job.product_id)
    if job.kind != "video":
        raise RuntimeError(f"Unsupported job kind: {job.kind}")
    if not product or not product.image_path or not os.path.exists(product.image_path):
        raise RuntimeError("Product image missing")
    if not product.script_ta:
        s = tamil_script(product)
        product.script_ta = "\n".join(s["lines"])
        product.caption = caption_for(product, config.PUBLIC_BASE_URL)
        db.commit()
    try:
        duration = int(json.loads(job.payload or "{}").get("duration", 20))
    except Exception:
        duration = 20
    out = str(config.OUTPUTS / f"reel-{product.slug}-{job.id}-{hashlib.md5(str(job.id).encode()).hexdigest()[:6]}.mp4")
    render_reel(product.image_path, out, product.script_ta.split("\n"),
                f"₹{int(product.price)}  •  Comment LINK",
                "Affiliate disclosure #ad • Price may change",
                voice_path=product.voice_path, cinematic_path=product.cinematic_path,
                duration=duration)
    job.status = "done"; job.output_path = out; job.error = ""; job.next_retry_at = None
    db.commit()
    log(db, "video_done", out)
    _maybe_queue_publish(db, job, product)

def process_one(db=None):
    own = db is None
    db = db or SessionLocal()
    try:
        job = claim_next_job(db)
        if not job:
            return None
        try:
            execute_job(db, job)
        except Exception as e:
            db.rollback()
            job = db.get(ContentJob, job.id)
            job.error = str(e)[:1500]
            if job.attempts < job.max_attempts:
                job.status = "queued"
                job.next_retry_at = _now() + dt.timedelta(seconds=min(30 * (2 ** job.attempts), 600))
            else:
                job.status = "failed"
            db.commit()
            log(db, "job_failed", f"job={job.id} attempt={job.attempts} {e}", "error")
        return job.id
    finally:
        if own:
            db.close()

async def worker_loop():
    db = SessionLocal()
    try:
        recover_stale_jobs(db); recover_stale_publishing(db)
    finally:
        db.close()
    while True:
        try:
            await asyncio.to_thread(process_one)
        except Exception:
            pass
        await asyncio.sleep(config.WORKER_POLL_SECONDS)

if __name__ == "__main__":
    Base.metadata.create_all(bind=engine)
    ensure_columns()
    db = SessionLocal(); recover_stale_jobs(db); recover_stale_publishing(db); db.close()
    while True:
        process_one()
        time.sleep(config.WORKER_POLL_SECONDS)
