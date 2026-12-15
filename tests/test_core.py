import os, sys
os.environ["DATABASE_URL"] = "sqlite:///./test.db"
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from fastapi.testclient import TestClient
from app.main import app
from app.services import detect_keyword, score_product
from app.models import Product

client = TestClient(app)
H = {"X-Admin-Token": "test-admin-token"}

def test_status_instagram_disabled():
    r = client.get("/api/status", headers=H); assert r.status_code == 200
    assert r.json()["instagram_enabled"] is False
    assert r.json()["dm_enabled"] is False

def test_keyword_and_scoring():
    assert detect_keyword("LINK please") == "LINK"
    assert detect_keyword("nice video") == ""
    p = Product(name="x", price=299, mrp=599, commission_pct=12, rating=4.3, reviews=2000)
    score, _ = score_product(p); assert 0 < score <= 100

def test_product_and_duplicate_dm_prevention():
    r = client.post("/api/products", headers=H, json={"name": "Test Gadget", "price": 299, "mrp": 599,
                                           "commission_pct": 10, "affiliate_url": "https://example.com/x"})
    assert r.status_code == 200
    payload = {"entry": [{"changes": [{"field": "comments", "value": {
        "id": "c123", "text": "LINK", "from": {"username": "tester"}, "media": {"id": "m1"}}}]}]}
    import json as _json, hmac as _hmac, hashlib as _hl
    raw = _json.dumps(payload).encode()
    sig = "sha256=" + _hmac.new(b"test-meta-secret", raw, _hl.sha256).hexdigest()
    hdrs = {"X-Hub-Signature-256": sig, "Content-Type": "application/json"}
    client.post("/api/automation/start", headers=H)
    r1 = client.post("/webhooks/meta", content=raw, headers=hdrs)
    r2 = client.post("/webhooks/meta", content=raw, headers=hdrs)
    assert r1.json()["processed"][0]["dm_status"] in ("blocked_disabled", "blocked_no_product_mapping")
    assert r2.json()["processed"][0]["dm_status"] == "duplicate_prevented"

def test_auto_mode_blocked_without_instagram():
    r = client.post("/api/automation-mode/auto", headers=H)
    assert r.status_code == 400
