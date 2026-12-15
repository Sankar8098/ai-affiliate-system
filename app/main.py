import asyncio, csv, datetime as dt, hashlib, hmac, io, json, os, shutil, subprocess
from urllib.parse import urlparse
from pathlib import Path
from fastapi import FastAPI, Depends, HTTPException, UploadFile, File, Request, BackgroundTasks, Header
from fastapi.responses import FileResponse, RedirectResponse, PlainTextResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field, field_validator
from sqlalchemy.orm import Session
from sqlalchemy.exc import IntegrityError

from . import config
from .db import Base, engine, get_db, SessionLocal, ensure_columns
from .models import Product, ContentJob, PublishQueue, CommentEvent, ClickEvent, AutomationLog
from .services import log, get_setting, set_setting, slugify, score_product, tamil_script, caption_for, detect_keyword, link_for, IST, parse_hhmm
from .video import render_reel
from .tts import synthesize_tamil, TTSError
from . import instagram
from .worker import worker_loop, recover_stale_jobs
from .pipeline import run_daily_pipeline
from .ai_script import generate_content
from .services import valid_affiliate_link
import httpx as _httpx

Base.metadata.create_all(bind=engine)
ensure_columns()
app = FastAPI(title="AI Affiliate System — Phase 1 MVP")

def require_admin(x_admin_token: str = Header(default="")):
    if config.ADMIN_TOKEN:
        if not hmac.compare_digest(x_admin_token or "", config.ADMIN_TOKEN):
            raise HTTPException(401, "Admin token required")
    elif config.APP_ENV == "production":
        raise HTTPException(503, "ADMIN_TOKEN not configured")
    return True

@app.get("/health")
def health():
    return {"ok": True}

def prod_dict(p: Product):
    return {c.name: getattr(p, c.name) for c in p.__table__.columns}

# ---------- status / automation control ----------
@app.get("/api/status", dependencies=[Depends(require_admin)])
def status(db: Session = Depends(get_db)):
    return {
        "automation_state": get_setting(db, "automation_state", "stopped"),
        "mode": get_setting(db, "mode", "manual"),  # manual approval | auto
        "instagram_enabled": config.INSTAGRAM_ENABLED,
        "dm_enabled": config.DM_ENABLED,
        "tts_provider": config.TTS_PROVIDER or "not configured (upload own voice)",
        "products": db.query(Product).count(),
        "pending_approval": db.query(PublishQueue).filter_by(status="pending_approval").count(),
        "clicks": db.query(ClickEvent).count(),
    }

@app.post("/api/automation/{action}", dependencies=[Depends(require_admin)])
def automation(action: str, db: Session = Depends(get_db)):
    mapping = {"start": "running", "pause": "paused", "resume": "running", "stop": "stopped"}
    if action not in mapping:
        raise HTTPException(400, "action must be start|pause|resume|stop")
    set_setting(db, "automation_state", mapping[action])
    log(db, "automation", f"{action} -> {mapping[action]}")
    return {"automation_state": mapping[action]}

@app.post("/api/automation-mode/{mode}", dependencies=[Depends(require_admin)])
def set_mode(mode: str, db: Session = Depends(get_db)):
    if mode not in ("manual", "auto"):
        raise HTTPException(400, "mode must be manual|auto")
    if mode == "auto" and not config.INSTAGRAM_ENABLED:
        raise HTTPException(400, "Auto publishing blocked: Instagram not connected/enabled yet. Manual mode only.")
    set_setting(db, "mode", mode)
    log(db, "automation_mode", mode)
    return {"mode": mode}

# ---------- products ----------
ALLOWED_AFFILIATE_DOMAINS = ("amazon.in","amazon.com","amzn.to","meesho.com","flipkart.com",
    "fkrt.it","earnkaro.com","cuelinks.com","example.com")
ALLOWED_SOURCES = ("manual","amazon_creators_api","network_feed","dashboard_import")

class ProductIn(BaseModel):
    name: str = Field(min_length=2, max_length=300)
    platform: str = "meesho"
    category: str = "home"
    price: float = Field(default=0, ge=0, le=1000000)
    mrp: float = Field(default=0, ge=0, le=1000000)
    commission_pct: float = Field(default=0, ge=0, le=100)
    rating: float = Field(default=0, ge=0, le=5)
    reviews: int = Field(default=0, ge=0)
    competition: float = Field(default=5, ge=0, le=10)
    viral_score_input: float = Field(default=5, ge=0, le=10)
    affiliate_url: str = ""
    source: str = "manual"
    is_sample: bool = False

    @field_validator("affiliate_url")
    @classmethod
    def check_url(cls, v):
        if not v: return v
        u = urlparse(v)
        if u.scheme != "https" or not u.netloc:
            raise ValueError("affiliate_url must be a valid https URL")
        host = u.netloc.lower().split(":")[0]
        if not any(host == d or host.endswith("."+d) for d in ALLOWED_AFFILIATE_DOMAINS):
            raise ValueError(f"affiliate domain not in approved list: {host}")
        return v

    @field_validator("source")
    @classmethod
    def check_source(cls, v):
        if v not in ALLOWED_SOURCES:
            raise ValueError(f"source must be one of {ALLOWED_SOURCES}")
        return v

@app.post("/api/products", dependencies=[Depends(require_admin)])
def create_product(body: ProductIn, db: Session = Depends(get_db)):
    p = Product(**body.model_dump())
    base_slug = slugify(p.name)
    slug, i = base_slug, 2
    while db.query(Product).filter_by(slug=slug).first():
        slug = f"{base_slug}-{i}"; i += 1
    p.slug = slug
    p.score, _ = score_product(p)
    db.add(p); db.commit(); db.refresh(p)
    log(db, "product_created", f"{p.name} score={p.score}")
    return prod_dict(p)

@app.get("/api/products", dependencies=[Depends(require_admin)])
def list_products(db: Session = Depends(get_db)):
    return [prod_dict(p) for p in db.query(Product).order_by(Product.score.desc()).all()]

@app.get("/api/products/top", dependencies=[Depends(require_admin)])
def top_products(limit: int = 3, db: Session = Depends(get_db)):
    rows = db.query(Product).filter(Product.status != "rejected").order_by(Product.score.desc()).limit(limit).all()
    return [prod_dict(p) for p in rows]

@app.post("/api/research/score-batch", dependencies=[Depends(require_admin)])
def score_batch(items: list[ProductIn], db: Session = Depends(get_db)):
    """Trending research intake: paste/import candidates from affiliate dashboards or
    approved feeds; system scores and ranks. No scraping of marketplaces."""
    created = []
    for body in items:
        created.append(create_product(body, db))
    created.sort(key=lambda x: x["score"], reverse=True)
    log(db, "research_batch", f"{len(created)} candidates scored")
    return {"ranked": created, "top3": created[:3], "intake": "manual/authorized-feed import — NOT automatic marketplace discovery"}

@app.post("/api/research/import-csv", dependencies=[Depends(require_admin)])
async def import_csv(file: UploadFile = File(...), db: Session = Depends(get_db)):
    """Authorized-feed/manual CSV import. Columns match ProductIn fields."""
    raw = (await file.read()).decode("utf-8-sig")
    rows = list(csv.DictReader(io.StringIO(raw)))
    items = []
    for r in rows[:200]:
        clean = {k: v for k, v in r.items() if k in ProductIn.model_fields and v not in ("", None)}
        for num in ("price","mrp","commission_pct","rating","competition","viral_score_input"):
            if num in clean: clean[num] = float(clean[num])
        if "reviews" in clean: clean["reviews"] = int(float(clean["reviews"]))
        clean.setdefault("source", "dashboard_import")
        items.append(ProductIn(**clean))
    return score_batch(items, db)

def _get_product(db, pid):
    p = db.get(Product, pid)
    if not p: raise HTTPException(404, "product not found")
    return p

@app.post("/api/products/{pid}/approve", dependencies=[Depends(require_admin)])
def approve_product(pid: int, db: Session = Depends(get_db)):
    p = _get_product(db, pid); p.status = "approved"; db.commit()
    return prod_dict(p)

@app.post("/api/products/{pid}/script", dependencies=[Depends(require_admin)])
def make_script(pid: int, db: Session = Depends(get_db)):
    p = _get_product(db, pid)
    content = generate_content(p)
    p.script_ta = "\n".join(content["lines"])
    p.caption = content["caption"]
    db.commit()
    log(db, "script_generated", f"product={pid} source={content['source']}")
    return {"script": {"lines": content["lines"], "source": content["source"]},
            "caption": p.caption, "hashtags": content.get("hashtags", "")}

UPLOAD_RULES = {
    "image": ({".jpg",".jpeg",".png",".webp"}, 10*1024*1024),
    "cinematic": ({".mp4",".mov"}, 100*1024*1024),
    "voice": ({".mp3",".wav",".m4a",".ogg"}, 20*1024*1024),
}
async def _save_upload(file: UploadFile, prefix: str, kind: str = "image"):
    ext = Path(file.filename or "file").suffix.lower()
    allowed, max_size = UPLOAD_RULES[kind]
    if ext not in allowed:
        raise HTTPException(400, f"{kind} file type {ext or 'unknown'} not allowed; allowed: {sorted(allowed)}")
    data = await file.read()
    if len(data) > max_size:
        raise HTTPException(400, f"{kind} file too large: {len(data)//1024//1024}MB > {max_size//1024//1024}MB")
    if not data:
        raise HTTPException(400, "empty file")
    name = f"{prefix}-{hashlib.md5((file.filename+str(dt.datetime.now())).encode()).hexdigest()[:10]}{ext}"
    dest = config.UPLOADS / name
    dest.write_bytes(data)
    if kind == "cinematic":
        try:
            out = subprocess.run(["ffprobe","-v","error","-show_entries","format=duration",
                                  "-of","csv=p=0",str(dest)], capture_output=True, text=True, timeout=30)
            dur = float(out.stdout.strip())
        except Exception:
            dest.unlink(missing_ok=True)
            raise HTTPException(400, "could not read video duration (invalid video file)")
        if dur > 120:
            dest.unlink(missing_ok=True)
            raise HTTPException(400, f"cinematic clip too long: {dur:.0f}s > 120s")
    return str(dest)

@app.post("/api/products/{pid}/image", dependencies=[Depends(require_admin)])
async def upload_image(pid: int, file: UploadFile = File(...), db: Session = Depends(get_db)):
    p = _get_product(db, pid)
    p.image_path = await _save_upload(file, f"product{pid}", "image")
    db.commit(); return {"image_path": p.image_path}

@app.post("/api/products/{pid}/cinematic", dependencies=[Depends(require_admin)])
async def upload_cinematic(pid: int, file: UploadFile = File(...), db: Session = Depends(get_db)):
    """Optional Wan 2.2 clip generated by owner in Google Colab."""
    p = _get_product(db, pid)
    p.cinematic_path = await _save_upload(file, f"wan{pid}", "cinematic")
    db.commit(); return {"cinematic_path": p.cinematic_path}

@app.post("/api/products/{pid}/voice-upload", dependencies=[Depends(require_admin)])
async def upload_voice(pid: int, file: UploadFile = File(...), db: Session = Depends(get_db)):
    p = _get_product(db, pid)
    p.voice_path = await _save_upload(file, f"voice{pid}", "voice")
    db.commit(); return {"voice_path": p.voice_path}

@app.post("/api/products/{pid}/voice-generate", dependencies=[Depends(require_admin)])
def generate_voice(pid: int, db: Session = Depends(get_db)):
    p = _get_product(db, pid)
    if not p.script_ta:
        make_script(pid, db); db.refresh(p)
    out = str(config.UPLOADS / f"tts-{pid}.mp3")
    try:
        synthesize_tamil(p.script_ta.replace("\n", " "), out)
    except Exception as e:
        log(db, "tts_failed", str(e), "error")
        raise HTTPException(400, str(e))
    p.voice_path = out; db.commit()
    return {"voice_path": out, "provider": config.TTS_PROVIDER}

# ---------- video generation (persistent worker executes) ----------
@app.post("/api/products/{pid}/generate-video", dependencies=[Depends(require_admin)])
def generate_video(pid: int, duration: int = 20, db: Session = Depends(get_db)):
    p = _get_product(db, pid)
    if duration < 5 or duration > 60:
        raise HTTPException(400, "duration must be 5-60 seconds")
    _budget_guard(db)
    if not p.image_path or not os.path.exists(p.image_path):
        raise HTTPException(400, "Upload a product image first")
    dedupe = hashlib.md5(f"video-{pid}-{p.updated_at}-{duration}".encode()).hexdigest()
    existing = db.query(ContentJob).filter_by(dedupe_key=dedupe).first()
    if existing and existing.status in ("queued", "running", "done"):
        return {"job_id": existing.id, "status": existing.status, "duplicate_prevented": True}
    job = ContentJob(product_id=pid, kind="video", dedupe_key=dedupe,
                     payload=json.dumps({"duration": duration}))
    db.add(job); db.commit(); db.refresh(job)
    log(db, "video_queued", f"product={pid} job={job.id}")
    return {"job_id": job.id, "status": "queued", "note": "background worker will render"}

@app.get("/api/jobs", dependencies=[Depends(require_admin)])
def jobs(db: Session = Depends(get_db)):
    return [{c.name: getattr(j, c.name) for c in j.__table__.columns}
            for j in db.query(ContentJob).order_by(ContentJob.id.desc()).limit(50).all()]

@app.get("/api/jobs/{job_id}/download", dependencies=[Depends(require_admin)])
def download(job_id: int, db: Session = Depends(get_db)):
    job = db.get(ContentJob, job_id)
    if not job or job.status != "done" or not os.path.exists(job.output_path):
        raise HTTPException(404, "video not ready")
    return FileResponse(job.output_path, media_type="video/mp4", filename=Path(job.output_path).name)

# ---------- publish queue (gated) ----------
@app.post("/api/publish-queue", dependencies=[Depends(require_admin)])
def queue_publish(product_id: int, job_id: int, scheduled_at: str = "", db: Session = Depends(get_db)):
    p = _get_product(db, product_id)
    job = db.get(ContentJob, job_id)
    if not job or job.status != "done":
        raise HTTPException(400, "video job not done")
    if job.product_id != product_id:
        raise HTTPException(400, "video job belongs to a different product")
    if not valid_affiliate_link(p):
        raise HTTPException(400, "Valid approved affiliate link missing — publishing blocked")
    dedupe = hashlib.md5(f"publish-{product_id}-{job_id}".encode()).hexdigest()
    existing = db.query(PublishQueue).filter_by(dedupe_key=dedupe).first()
    if existing:
        return {"queue_id": existing.id, "status": existing.status, "duplicate_prevented": True}
    when = dt.datetime.fromisoformat(scheduled_at) if scheduled_at else None
    q = PublishQueue(product_id=product_id, job_id=job_id, video_path=job.output_path,
                     caption=p.caption or caption_for(p, config.PUBLIC_BASE_URL),
                     scheduled_at=when, dedupe_key=dedupe)
    db.add(q); db.commit(); db.refresh(q)
    log(db, "publish_queued", f"product={product_id} queue={q.id} (manual approval required)")
    return {"queue_id": q.id, "status": q.status}

@app.post("/api/publish-queue/{qid}/approve", dependencies=[Depends(require_admin)])
def approve_publish(qid: int, db: Session = Depends(get_db)):
    q = db.get(PublishQueue, qid)
    if not q: raise HTTPException(404, "queue item not found")
    q.status = "approved"; db.commit()
    return {"queue_id": qid, "status": "approved"}

@app.post("/api/publish-queue/{qid}/process", dependencies=[Depends(require_admin)])
def process_publish(qid: int, db: Session = Depends(get_db)):
    q = db.get(PublishQueue, qid)
    if not q: raise HTTPException(404, "queue item not found")
    if q.status == "published":
        return {"queue_id": qid, "status": "published", "duplicate_prevented": True}
    if q.status not in ("approved", "blocked_disabled", "failed"):
        raise HTTPException(400, "Manual approval required before publishing")
    product = db.get(Product, q.product_id)
    if not product or not valid_affiliate_link(product):
        q.status = "blocked_no_affiliate_link"
        q.error = "Valid approved affiliate link missing — publishing blocked"
        db.commit(); log(db, "publish_blocked_link", q.error, "warning")
        return {"queue_id": qid, "status": q.status, "error": q.error}
    state = get_setting(db, "automation_state", "stopped")
    if state != "running":
        q.error = f"Automation is {state}; publishing prevented. Start/resume first."
        db.commit(); log(db, "publish_blocked_state", q.error, "warning")
        return {"queue_id": qid, "status": q.status, "error": q.error}
    # atomic claim prevents duplicate Instagram publishing
    from sqlalchemy import update as sa_update
    res = db.execute(sa_update(PublishQueue)
                     .where(PublishQueue.id == qid, PublishQueue.status.in_(["approved","blocked_disabled","failed"]))
                     .values(status="publishing"))
    db.commit()
    if res.rowcount != 1:
        db.refresh(q)
        return {"queue_id": qid, "status": q.status, "duplicate_prevented": True}
    db.refresh(q)
    try:
        video_url = f"{config.PUBLIC_BASE_URL}/media/{Path(q.video_path).name}"
        media_id = instagram.publish_reel(video_url, q.caption)
        q.status = "published"; q.instagram_media_id = media_id; q.error = ""
        log(db, "published", media_id)
    except instagram.InstagramBlocked as e:
        q.status = "blocked_disabled"; q.error = str(e)
        log(db, "publish_blocked", str(e), "warning")
    except (_httpx.TimeoutException, TimeoutError) as e:
        q.status = "needs_review"
        q.error = f"Publish timeout, outcome unknown ({e}). Check Instagram before resolving; auto-retry disabled to prevent duplicate."
        log(db, "publish_timeout_needs_review", q.error, "warning")
    except Exception as e:
        q.status = "failed"; q.error = str(e)[:1000]
        log(db, "publish_failed", str(e), "error")
    db.commit()
    return {"queue_id": qid, "status": q.status, "error": q.error}

@app.post("/api/publish-queue/{qid}/resolve", dependencies=[Depends(require_admin)])
def resolve_publish(qid: int, outcome: str, db: Session = Depends(get_db)):
    """Owner manually resolves needs_review after checking Instagram."""
    q = db.get(PublishQueue, qid)
    if not q: raise HTTPException(404, "queue item not found")
    if q.status != "needs_review":
        raise HTTPException(400, "only needs_review items can be resolved")
    if outcome not in ("published", "approved"):
        raise HTTPException(400, "outcome must be published|approved")
    q.status = outcome; q.error = ""
    db.commit(); log(db, "publish_resolved", f"queue={qid} outcome={outcome}")
    return {"queue_id": qid, "status": outcome}

@app.get("/api/publish-queue", dependencies=[Depends(require_admin)])
def list_queue(db: Session = Depends(get_db)):
    return [{c.name: getattr(q, c.name) for c in q.__table__.columns}
            for q in db.query(PublishQueue).order_by(PublishQueue.id.desc()).limit(50).all()]

@app.get("/media/{name}")
def media(name: str):
    path = config.OUTPUTS / Path(name).name
    if not path.exists(): raise HTTPException(404, "not found")
    return FileResponse(path, media_type="video/mp4")

# ---------- comment webhook + DM (gated, dedupe) ----------
@app.get("/webhooks/meta")
def webhook_verify(request: Request):
    params = request.query_params
    if params.get("hub.verify_token") == config.META_WEBHOOK_VERIFY_TOKEN and config.META_WEBHOOK_VERIFY_TOKEN:
        return PlainTextResponse(params.get("hub.challenge", ""))
    raise HTTPException(403, "verify token mismatch")

def verify_meta_signature(raw: bytes, header: str):
    if not config.META_APP_SECRET:
        if config.APP_ENV == "production":
            raise HTTPException(503, "META_APP_SECRET not configured")
        return  # local dev only
    expected = "sha256=" + hmac.new(config.META_APP_SECRET.encode(), raw, hashlib.sha256).hexdigest()
    if not header or not hmac.compare_digest(header, expected):
        raise HTTPException(403, "invalid webhook signature")

@app.post("/webhooks/meta")
async def webhook_event(request: Request, db: Session = Depends(get_db)):
    raw = await request.body()
    verify_meta_signature(raw, request.headers.get("x-hub-signature-256", ""))
    payload = json.loads(raw or b"{}")
    results = []
    for entry in payload.get("entry", []):
        for change in entry.get("changes", []):
            v = change.get("value", {})
            if change.get("field") != "comments":
                continue
            comment_id = str(v.get("id", ""))
            text = v.get("text", "")
            keyword = detect_keyword(text)
            if not comment_id or not keyword:
                continue
            # find product by media mapping if stored in caption/queue; fallback: latest approved
            q = db.query(PublishQueue).filter_by(instagram_media_id=str(v.get("media", {}).get("id", ""))).first()
            product = db.get(Product, q.product_id) if q else None
            ev = CommentEvent(comment_id=comment_id, media_id=str(v.get("media", {}).get("id", "")),
                              username=v.get("from", {}).get("username", ""), text=text,
                              keyword=keyword, product_id=product.id if product else None)
            db.add(ev)
            try:
                db.commit()
            except IntegrityError:
                db.rollback()
                results.append({"comment_id": comment_id, "dm_status": "duplicate_prevented"})
                continue
            if get_setting(db, "automation_state", "stopped") != "running":
                ev.dm_status = "blocked_paused_or_stopped"; db.commit()
                log(db, "dm_blocked_state", "automation not running", "warning")
            elif not product:
                ev.dm_status = "blocked_no_product_mapping"; db.commit()
            elif not valid_affiliate_link(product):
                ev.dm_status = "blocked_no_affiliate_link"; db.commit()
                log(db, "dm_blocked_link", "affiliate link missing/invalid", "warning")
            else:
                link = link_for(product)
                try:
                    instagram.send_private_reply(comment_id,
                        f"Vanakkam! {product.name} link: {link}\nAffiliate disclosure: indha link vazhiya vaangina enakku commission varalam. #ad")
                    ev.dm_status = "sent"
                except instagram.InstagramBlocked as e:
                    ev.dm_status = "blocked_disabled"
                    log(db, "dm_blocked", str(e), "warning")
                except Exception as e:
                    ev.dm_status = "failed"
                    log(db, "dm_failed", str(e), "error")
                db.commit()
            results.append({"comment_id": comment_id, "keyword": keyword, "dm_status": ev.dm_status})
    return {"processed": results}

# ---------- click tracking + analytics + logs ----------
@app.get("/go/{slug}")
def go(slug: str, request: Request, db: Session = Depends(get_db)):
    if not (config.AFFILIATE_REDIRECT_ENABLED and config.AFFILIATE_REDIRECT_POLICY_VERIFIED):
        raise HTTPException(403, "Tracking redirect disabled until affiliate program policy is verified; use direct affiliate link")
    p = db.query(Product).filter_by(slug=slug).first()
    if not p or not p.affiliate_url:
        raise HTTPException(404, "link not found")
    db.add(ClickEvent(product_id=p.id, user_agent=request.headers.get("user-agent", "")[:300]))
    db.commit()
    return RedirectResponse(p.affiliate_url, status_code=302)

@app.get("/api/analytics", dependencies=[Depends(require_admin)])
def analytics(db: Session = Depends(get_db)):
    rows = []
    for p in db.query(Product).all():
        rows.append({"product": p.name, "slug": p.slug, "score": p.score,
                     "clicks": db.query(ClickEvent).filter_by(product_id=p.id).count(),
                     "comments": db.query(CommentEvent).filter_by(product_id=p.id).count(),
                     "status": p.status})
    return {"products": rows,
            "note": "Sales/commission come from affiliate dashboard reports until official API access is approved."}

@app.get("/api/logs", dependencies=[Depends(require_admin)])
def logs(db: Session = Depends(get_db)):
    return [{"id": l.id, "level": l.level, "event": l.event, "message": l.message,
             "created_at": str(l.created_at)}
            for l in db.query(AutomationLog).order_by(AutomationLog.id.desc()).limit(100).all()]

def _data_mb():
    total = 0
    for root, _dirs, files in os.walk(config.DATA):
        for f in files:
            try: total += os.path.getsize(os.path.join(root, f))
            except OSError: pass
    return round(total / 1e6, 1)

def _budget_guard(db):
    today = dt.datetime.now(dt.timezone.utc).replace(hour=0, minute=0, second=0, microsecond=0)
    renders_today = db.query(ContentJob).filter(ContentJob.kind == "video",
                                                ContentJob.created_at >= today).count()
    if renders_today >= config.MAX_DAILY_RENDERS:
        raise HTTPException(429, f"Daily render budget reached ({config.MAX_DAILY_RENDERS}). "
                                 "Raise MAX_DAILY_RENDERS only with owner approval.")
    if _data_mb() >= config.MAX_DATA_MB:
        raise HTTPException(507, f"Data storage budget reached ({config.MAX_DATA_MB}MB). Clean old videos first.")
    return renders_today

@app.get("/api/metrics", dependencies=[Depends(require_admin)])
def metrics(db: Session = Depends(get_db)):
    import resource as _res
    today = dt.datetime.now(dt.timezone.utc).replace(hour=0, minute=0, second=0, microsecond=0)
    return {
        "data_mb": _data_mb(), "max_data_mb": config.MAX_DATA_MB,
        "renders_today": db.query(ContentJob).filter(ContentJob.kind == "video",
                                                     ContentJob.created_at >= today).count(),
        "max_daily_renders": config.MAX_DAILY_RENDERS,
        "process_rss_mb": round(_res.getrusage(_res.RUSAGE_SELF).ru_maxrss / 1024, 1),
        "jobs_queued": db.query(ContentJob).filter_by(status="queued").count(),
        "jobs_failed": db.query(ContentJob).filter_by(status="failed").count(),
        "publish_needs_review": db.query(PublishQueue).filter_by(status="needs_review").count(),
        "instagram_enabled": config.INSTAGRAM_ENABLED, "dm_enabled": config.DM_ENABLED,
        "gemini_configured": bool(config.GEMINI_API_KEY),
        "note": "Railway trial guard: 1 replica, daily render cap, storage cap. Check Railway Usage page weekly.",
    }

@app.post("/api/research/fetch-feed", dependencies=[Depends(require_admin)])
def fetch_feed(db: Session = Depends(get_db)):
    """Authorized affiliate-network/API feed only (owner must have rights to this feed)."""
    if not config.AUTHORIZED_FEED_URL:
        raise HTTPException(400, "AUTHORIZED_FEED_URL not configured. Manual/CSV intake remains available; "
                                 "marketplace scraping is not used.")
    headers = {"Authorization": f"Bearer {config.AUTHORIZED_FEED_API_KEY}"} if config.AUTHORIZED_FEED_API_KEY else {}
    r = _httpx.get(config.AUTHORIZED_FEED_URL, headers=headers, timeout=30)
    r.raise_for_status()
    rows = r.json()
    if isinstance(rows, dict):
        rows = rows.get("products", [])
    items = []
    for row in rows[:200]:
        clean = {k: v for k, v in row.items() if k in ProductIn.model_fields}
        clean.setdefault("source", "network_feed")
        items.append(ProductIn(**clean))
    return score_batch(items, db)

@app.get("/api/research/amazon-status", dependencies=[Depends(require_admin)])
def amazon_status():
    return {"creators_api_configured": config.AMAZON_CREATORS_API_CONFIGURED,
            "note": "Amazon Creators API needs Associates approval + 10 qualifying sales in past 30 days. "
                    "Until then: manual SiteStripe links + manual product intake."}

@app.post("/api/pipeline/run-daily", dependencies=[Depends(require_admin)])
def pipeline_run(duration: int = 20, db: Session = Depends(get_db)):
    if get_setting(db, "automation_state", "stopped") != "running":
        raise HTTPException(400, "Automation is paused/stopped; start it before running pipeline")
    _budget_guard(db)
    return run_daily_pipeline(db, duration=duration)

# ---------- daily scheduler loop (Asia/Kolkata) ----------
async def scheduler_loop():
    while True:
        await asyncio.sleep(30)
        db = SessionLocal()
        try:
            if get_setting(db, "automation_state", "stopped") != "running":
                continue
            now_ist = dt.datetime.now(IST)
            h, m = parse_hhmm(config.DAILY_PIPELINE_TIME)
            last = get_setting(db, "last_pipeline_date_ist", "")
            if (now_ist.hour, now_ist.minute) >= (h, m) and last != str(now_ist.date()):
                set_setting(db, "last_pipeline_date_ist", str(now_ist.date()))
                run_daily_pipeline(db)
                log(db, "daily_pipeline_scheduled", f"ran at {now_ist.isoformat()}")
            if get_setting(db, "mode", "manual") != "auto":
                continue
            now = dt.datetime.now(dt.timezone.utc)
            due = db.query(PublishQueue).filter(PublishQueue.status == "approved",
                                                PublishQueue.scheduled_at <= now).all()
            for q in due:
                process_publish(q.id, db)
        except Exception as e:
            try: log(db, "scheduler_error", str(e), "error")
            except Exception: pass
        finally:
            db.close()

@app.on_event("startup")
async def startup():
    db = SessionLocal()
    try: recover_stale_jobs(db)
    finally: db.close()
    asyncio.create_task(worker_loop())
    asyncio.create_task(scheduler_loop())

static_dir = Path(__file__).resolve().parent.parent / "static"
app.mount("/", StaticFiles(directory=str(static_dir), html=True), name="static")
