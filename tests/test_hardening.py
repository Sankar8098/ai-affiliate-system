import datetime as dt, hashlib, hmac, io, json, os, sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import pytest
from fastapi.testclient import TestClient
from PIL import Image
from app.main import app
from app.db import SessionLocal
from app.models import Product, ContentJob, PublishQueue, CommentEvent
from app import instagram, worker
from app.services import next_ist_slot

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

def signed(payload):
    raw = json.dumps(payload).encode()
    sig = "sha256=" + hmac.new(b"test-meta-secret", raw, hashlib.sha256).hexdigest()
    return raw, {"X-Hub-Signature-256": sig, "Content-Type": "application/json"}

def comment_payload(cid="c999"):
    return {"entry": [{"changes": [{"field": "comments", "value": {
        "id": cid, "text": "LINK", "from": {"username": "tester"}, "media": {"id": "m1"}}}]}]}

def make_product(name="Gadget", with_image=True):
    r = client.post("/api/products", headers=H, json={
        "name": name, "price": 299, "mrp": 599, "commission_pct": 12, "rating": 4.3,
        "reviews": 1000, "affiliate_url": "https://www.meesho.com/sample", "source": "manual"})
    assert r.status_code == 200, r.text
    p = r.json()
    if with_image:
        buf = io.BytesIO(); Image.new("RGB", (600, 800), (219, 39, 119)).save(buf, "JPEG")
        r = client.post(f"/api/products/{p['id']}/image", headers=H,
                        files={"file": ("p.jpg", buf.getvalue(), "image/jpeg")})
        assert r.status_code == 200, r.text
    return p

# ---- security ----
def test_private_endpoints_require_admin_token():
    assert client.get("/health").status_code == 200
    for path in ("/api/status", "/api/products", "/api/jobs", "/api/logs", "/api/analytics", "/api/publish-queue"):
        assert client.get(path).status_code == 401, path
        assert client.get(path, headers=H).status_code == 200, path

def test_webhook_signature_verification():
    raw, hdrs = signed(comment_payload())
    assert client.post("/webhooks/meta", content=raw,
                       headers={"X-Hub-Signature-256": "sha256=bad", "Content-Type": "application/json"}).status_code == 403
    assert client.post("/webhooks/meta", content=raw, headers=hdrs).status_code == 200

def test_validation_rejects_bad_data():
    assert client.post("/api/products", headers=H, json={
        "name": "Bad", "affiliate_url": "https://evil.example.net/x"}).status_code == 422
    assert client.post("/api/products", headers=H, json={
        "name": "Bad2", "rating": 9}).status_code == 422
    p = make_product(with_image=False)
    r = client.post(f"/api/products/{p['id']}/image", headers=H,
                    files={"file": ("x.exe", b"MZ123", "application/octet-stream")})
    assert r.status_code == 400

def test_redirect_disabled_by_default():
    p = make_product(with_image=False)
    assert client.get(f"/go/{p['slug']}", follow_redirects=False).status_code == 403

# ---- instagram container polling ----
class FakeResp:
    def __init__(self, data): self._d = data
    def raise_for_status(self): pass
    def json(self): return self._d

def test_container_polling_finished_error_timeout(monkeypatch):
    seq = iter([{"status_code": "IN_PROGRESS"}, {"status_code": "FINISHED"}])
    monkeypatch.setattr(instagram.httpx, "get", lambda *a, **k: FakeResp(next(seq)))
    assert instagram.poll_container("1", timeout=10, interval=0, sleep=lambda s: None)["status_code"] == "FINISHED"
    monkeypatch.setattr(instagram.httpx, "get", lambda *a, **k: FakeResp({"status_code": "ERROR", "status": "bad media"}))
    with pytest.raises(RuntimeError):
        instagram.poll_container("1", timeout=10, interval=0, sleep=lambda s: None)
    monkeypatch.setattr(instagram.httpx, "get", lambda *a, **k: FakeResp({"status_code": "IN_PROGRESS"}))
    with pytest.raises(TimeoutError):
        instagram.poll_container("1", timeout=0, interval=0, sleep=lambda s: None)

# ---- worker claim / recovery / retry ----
def test_worker_claim_recovery_retry():
    p = make_product(with_image=False)
    db = SessionLocal()
    job = ContentJob(product_id=p["id"], kind="video", dedupe_key="t-claim")
    db.add(job); db.commit(); db.refresh(job)
    claimed = worker.claim_next_job(db)
    assert claimed.id == job.id and claimed.status == "running"
    assert worker.claim_next_job(db) is None  # duplicate processing prevented
    # simulate interrupted job
    claimed.updated_at = dt.datetime.now(dt.timezone.utc) - dt.timedelta(hours=1)
    db.commit()
    assert worker.recover_stale_jobs(db) == 1
    db.refresh(claimed); assert claimed.status == "queued"
    db.close()
    # retry: missing image -> fails, requeued with backoff
    assert worker.process_one() == job.id
    db = SessionLocal(); j = db.get(ContentJob, job.id)
    assert j.status == "queued" and j.attempts >= 2 and j.next_retry_at is not None
    db.close()

# ---- scheduling IST ----
def test_ist_scheduling():
    now = dt.datetime(2026, 12, 15, 0, 0, tzinfo=dt.timezone.utc)  # 05:30 IST
    slot = next_ist_slot("09:00,13:00,19:00", now)
    assert slot == dt.datetime(2026, 12, 15, 3, 30, tzinfo=dt.timezone.utc)  # 09:00 IST
    late = dt.datetime(2026, 12, 15, 14, 0, tzinfo=dt.timezone.utc)  # 19:30 IST
    assert next_ist_slot("09:00", late) == dt.datetime(2026, 12, 16, 3, 30, tzinfo=dt.timezone.utc)

# ---- pause/stop gates ----
def test_pause_prevents_dm_and_publishing():
    raw, hdrs = signed(comment_payload("c-pause"))
    r = client.post("/webhooks/meta", content=raw, headers=hdrs)  # automation stopped by fixture
    assert r.json()["processed"][0]["dm_status"] == "blocked_paused_or_stopped"

# ---- publish integrity ----
def test_publish_queue_product_mismatch_and_duplicate():
    p1, p2 = make_product("One"), make_product("Two")
    db = SessionLocal()
    job = ContentJob(product_id=p1["id"], kind="video", status="done",
                     dedupe_key="t-done", output_path="/tmp/x.mp4")
    db.add(job); db.commit(); db.refresh(job); db.close()
    r = client.post(f"/api/publish-queue?product_id={p2['id']}&job_id={job.id}", headers=H)
    assert r.status_code == 400
    r1 = client.post(f"/api/publish-queue?product_id={p1['id']}&job_id={job.id}", headers=H)
    r2 = client.post(f"/api/publish-queue?product_id={p1['id']}&job_id={job.id}", headers=H)
    assert r1.status_code == 200 and r2.json().get("duplicate_prevented") is True

# ---- end-to-end pipeline (Instagram stays disabled) ----
def test_end_to_end_pipeline():
    p = make_product("E2E Gadget")
    client.post("/api/automation/start", headers=H)
    r = client.post("/api/pipeline/run-daily?duration=5", headers=H)
    assert r.status_code == 200, r.text
    summary = r.json()
    assert summary["selected"] and summary["jobs_queued"]
    job_id = summary["jobs_queued"][0]["job_id"]
    assert worker.process_one() == job_id
    db = SessionLocal()
    job = db.get(ContentJob, job_id)
    assert job.status == "done" and os.path.exists(job.output_path)
    q = db.query(PublishQueue).filter_by(job_id=job_id).first()
    assert q is not None and q.status == "pending_approval"
    qid = q.id; db.close()
    assert client.post(f"/api/publish-queue/{qid}/approve", headers=H).status_code == 200
    r = client.post(f"/api/publish-queue/{qid}/process", headers=H)
    assert r.json()["status"] == "blocked_disabled"  # Instagram OFF: nothing published
    client.post("/api/automation/stop", headers=H)
