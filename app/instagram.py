"""Meta Instagram API integration — gated OFF by default.

Safety gates (all must pass before any publish/DM):
1. INSTAGRAM_ENABLED=true (and DM_ENABLED=true for DMs) in environment
2. META_ACCESS_TOKEN + META_IG_USER_ID set
3. META_EXPECTED_USERNAME set and not in BLOCKED_USERNAMES (wrong account protection)
Actual account identity must still be verified against Meta before first use;
this module refuses to run until the owner completes that verification step.
"""
import time
import httpx
from . import config

GRAPH = "https://graph.facebook.com/v21.0"

class InstagramBlocked(RuntimeError):
    pass

def _gate(dm=False):
    if not config.INSTAGRAM_ENABLED:
        raise InstagramBlocked("Instagram publishing disabled (INSTAGRAM_ENABLED=false). Connect correct account and approve permissions first.")
    if dm and not config.DM_ENABLED:
        raise InstagramBlocked("DM automation disabled (DM_ENABLED=false).")
    if not config.META_ACCESS_TOKEN or not config.META_IG_USER_ID:
        raise InstagramBlocked("META_ACCESS_TOKEN / META_IG_USER_ID not set.")
    if not config.META_EXPECTED_USERNAME:
        raise InstagramBlocked("META_EXPECTED_USERNAME not set — refusing to risk posting to the wrong account.")
    if config.META_EXPECTED_USERNAME.lower() in config.BLOCKED_USERNAMES:
        raise InstagramBlocked(f"@{config.META_EXPECTED_USERNAME} is a blocked/wrong account. Refusing.")

def verify_account():
    """Call before enabling: confirms token belongs to expected username."""
    _gate()
    r = httpx.get(f"{GRAPH}/{config.META_IG_USER_ID}",
                  params={"fields": "username", "access_token": config.META_ACCESS_TOKEN}, timeout=30)
    r.raise_for_status()
    username = r.json().get("username", "")
    if username.lower() != config.META_EXPECTED_USERNAME.lower():
        raise InstagramBlocked(f"Token account @{username} != expected @{config.META_EXPECTED_USERNAME}. Refusing.")
    return username

def poll_container(creation_id, timeout=None, interval=None, sleep=time.sleep, clock=time.monotonic):
    """Poll media container until FINISHED. Raises on ERROR/EXPIRED/timeout."""
    timeout = config.IG_CONTAINER_TIMEOUT_SECONDS if timeout is None else timeout
    interval = config.IG_CONTAINER_POLL_SECONDS if interval is None else interval
    deadline = clock() + timeout
    while True:
        r = httpx.get(f"{GRAPH}/{creation_id}",
                      params={"fields": "status_code,status", "access_token": config.META_ACCESS_TOKEN},
                      timeout=30)
        r.raise_for_status()
        data = r.json()
        status = data.get("status_code", "")
        if status == "FINISHED":
            return data
        if status in ("ERROR", "EXPIRED"):
            raise RuntimeError(f"Instagram container {status}: {data.get('status','')}")
        if clock() >= deadline:
            raise TimeoutError(f"Instagram container not FINISHED within {timeout}s (last={status or 'unknown'})")
        sleep(interval)

def publish_reel(video_url: str, caption: str) -> str:
    _gate()
    verify_account()
    r = httpx.post(f"{GRAPH}/{config.META_IG_USER_ID}/media", timeout=60, data={
        "media_type": "REELS", "video_url": video_url, "caption": caption,
        "access_token": config.META_ACCESS_TOKEN})
    r.raise_for_status()
    creation_id = r.json()["id"]
    poll_container(creation_id)  # publish ONLY when FINISHED
    r = httpx.post(f"{GRAPH}/{config.META_IG_USER_ID}/media_publish", timeout=60, data={
        "creation_id": creation_id, "access_token": config.META_ACCESS_TOKEN})
    r.raise_for_status()
    return r.json()["id"]

def send_private_reply(comment_id: str, text: str) -> str:
    """One private reply per comment, within 7 days — enforced by Meta + our dedupe table."""
    _gate(dm=True)
    verify_account()
    r = httpx.post(f"{GRAPH}/{config.META_IG_USER_ID}/messages", timeout=30, json={
        "recipient": {"comment_id": comment_id}, "message": {"text": text}},
        params={"access_token": config.META_ACCESS_TOKEN})
    r.raise_for_status()
    return r.json().get("message_id", "")
