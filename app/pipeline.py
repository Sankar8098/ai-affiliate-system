"""Daily automation pipeline (Asia/Kolkata).
Intake is MANUAL or authorized-feed import only — no marketplace scraping.
Steps: score candidates -> top 3 -> script -> voice (if commercial TTS configured
or own voice present) -> queue video render job -> worker renders -> publish queue
(manual approval unless auto mode + Instagram verified/enabled)."""
import datetime as dt, hashlib, json, os
from . import config
from .models import Product, ContentJob
from .services import log, score_product, tamil_script, caption_for, ist_slots_for_today, valid_affiliate_link
from .ai_script import generate_content
from .tts import synthesize_tamil

def run_daily_pipeline(db, duration=20, limit=3):
    candidates = (db.query(Product)
                  .filter(Product.status.in_(["candidate", "approved"]))
                  .all())
    for p in candidates:
        p.score, _ = score_product(p)
    db.commit()
    candidates.sort(key=lambda p: p.score, reverse=True)
    top = candidates[:limit]
    slots = ist_slots_for_today(config.DAILY_PUBLISH_TIMES)
    summary = {"candidates_scored": len(candidates), "selected": [], "jobs_queued": [],
               "skipped": [], "intake_note": "Manual/authorized-feed intake only; no scraping."}
    for i, p in enumerate(top):
        if not valid_affiliate_link(p):
            summary["skipped"].append({"product": p.name, "reason": "valid approved affiliate link missing — publishing/DM blocked"})
            continue
        if not p.image_path or not os.path.exists(p.image_path):
            summary["skipped"].append({"product": p.name, "reason": "product image missing"})
            continue
        content = generate_content(p)
        p.script_ta = "\n".join(content["lines"])
        p.caption = content["caption"]
        summary.setdefault("script_sources", []).append({"product": p.name, "source": content["source"]})
        voice_status = "existing_voice" if p.voice_path else "no_voice"
        if not p.voice_path and config.TTS_PROVIDER:
            try:
                out = str(config.UPLOADS / f"tts-{p.id}.mp3")
                synthesize_tamil(p.script_ta.replace("\n", " "), out)
                p.voice_path = out; voice_status = f"tts_{config.TTS_PROVIDER}"
            except Exception as e:
                voice_status = f"tts_failed: {e}"
                log(db, "pipeline_tts_failed", f"{p.name}: {e}", "warning")
        db.commit()
        scheduled = slots[i] if i < len(slots) else slots[-1]
        dedupe = hashlib.md5(f"pipeline-{p.id}-{dt.date.today()}-{duration}".encode()).hexdigest()
        existing = db.query(ContentJob).filter_by(dedupe_key=dedupe).first()
        if existing:
            summary["jobs_queued"].append({"product": p.name, "job_id": existing.id,
                                           "duplicate_prevented": True, "voice": voice_status})
        else:
            job = ContentJob(product_id=p.id, kind="video", dedupe_key=dedupe,
                             payload=json.dumps({"pipeline": True, "duration": duration,
                                                 "scheduled_at": scheduled.isoformat()}))
            db.add(job); db.commit(); db.refresh(job)
            summary["jobs_queued"].append({"product": p.name, "job_id": job.id,
                                           "scheduled_at_utc": scheduled.isoformat(),
                                           "voice": voice_status})
        summary["selected"].append({"product": p.name, "score": p.score, "source": p.source or "manual"})
    log(db, "daily_pipeline", json.dumps(summary)[:1500])
    return summary
