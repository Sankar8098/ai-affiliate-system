import datetime as dt, hashlib, hmac, io, json, os, sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import pytest
from fastapi.testclient import TestClient
from PIL import Image
from app.main import app
from app.db import SessionLocal
from app.models import Product, ContentJob, PublishQueue, CommentEvent
from app import ai_script, config, worker

client = TestClient(app)
H = {"X-Admin-Token": "test-admin-token"}

@pytest.fixture(autouse=True)
def clean():
    db = SessionLocal()
    for m in (PublishQueue, CommentEvent, ContentJob, Product):
        db.query(m).delete()
    db.commit(); db.close()
    client.post("/api/automation/stop", headers=H)
    yield

def make_product(link="https://www.meesho.com/sample", name="Phase2 Gadget"):
    r = client.post("/api/products", headers=H, json={
        "name": name, "category": "kitchen", "price": 299, "mrp": 599,
        "commission_pct": 12, "rating": 4.3, "reviews": 500, "affiliate_url": link})
    assert r.status_code == 200, r.text
    return r.json()

class FakeResp:
    def __init__(self, data): self._d = data
    def raise_for_status(self): pass
    def json(self): return self._d

def test_gemini_script_and_fallback(monkeypatch):
    p = Product(name="Mini Mixer", category="kitchen", price=499, mrp=999, platform="meesho",
                rating=4.2, reviews=100, affiliate_url="https://www.meesho.com/x", slug="mini-mixer")
    monkeypatch.setattr(config, "GEMINI_API_KEY", "")
    out = ai_script.generate_content(p)
    assert out["source"] == "fallback_template" and "Mini Mixer" in " ".join(out["lines"])
    monkeypatch.setattr(config, "GEMINI_API_KEY", "test-key")
    payload = {"candidates": [{"content": {"parts": [{"text": json.dumps({
        "lines": ["Mixer problem-a?", "Indha Mini Mixer paarunga!", "Chutney 1 minute-la ready!",
                  "Ippo 499 rupees dhaan, price maaralam!", "Link venum-na comment-la LINK nu type pannunga!"],
        "caption": "Mini Mixer ₹499", "hashtags": "#tamil #kitchen"})}]}}]}
    monkeypatch.setattr(ai_script.httpx, "post", lambda *a, **k: FakeResp(payload))
    out = ai_script.generate_content(p)
    assert out["source"] == "gemini" and "Mini Mixer" in out["caption"] and "#ad" in out["caption"]
    def boom(*a, **k): raise RuntimeError("api down")
    monkeypatch.setattr(ai_script.httpx, "post", boom)
    assert ai_script.generate_content(p)["source"] == "fallback_template"

def test_publish_blocked_without_affiliate_link():
    p = make_product(link="")
    db = SessionLocal()
    job = ContentJob(product_id=p["id"], kind="video", status="done",
                     dedupe_key="p2-nolink", output_path="/tmp/x.mp4")
    db.add(job); db.commit(); db.refresh(job); db.close()
    r = client.post(f"/api/publish-queue?product_id={p['id']}&job_id={job.id}", headers=H)
    assert r.status_code == 400 and "affiliate link" in r.json()["detail"]

def test_stale_publishing_recovery_and_resolve():
    p = make_product()
    db = SessionLocal()
    q = PublishQueue(product_id=p["id"], status="publishing", dedupe_key="p2-stale",
                     created_at=dt.datetime.now(dt.timezone.utc) - dt.timedelta(hours=1))
    db.add(q); db.commit(); db.refresh(q); qid = q.id
    assert worker.recover_stale_publishing(db) == 1
    db.refresh(q); assert q.status == "needs_review"
    db.close()
    r = client.post(f"/api/publish-queue/{qid}/resolve?outcome=approved", headers=H)
    assert r.status_code == 200 and r.json()["status"] == "approved"

def test_metrics_and_budget_guard(monkeypatch):
    r = client.get("/api/metrics", headers=H)
    assert r.status_code == 200
    body = r.json()
    assert body["instagram_enabled"] is False and "renders_today" in body
    assert client.get("/api/metrics").status_code == 401

def test_feed_not_configured_is_clear():
    r = client.post("/api/research/fetch-feed", headers=H)
    assert r.status_code == 400 and "not configured" in r.json()["detail"]
    r = client.get("/api/research/amazon-status", headers=H)
    assert r.status_code == 200 and "10 qualifying sales" in r.json()["note"]
