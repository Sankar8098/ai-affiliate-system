import re, hashlib
from .models import AutomationLog, Setting

KEYWORDS = ["LINK", "BUY", "PRICE", "SEND", "விலை", "லிங்க்"]

def log(db, event, message="", level="info"):
    db.add(AutomationLog(event=event, message=str(message)[:2000], level=level))
    db.commit()

def get_setting(db, key, default=""):
    row = db.get(Setting, key)
    return row.value if row else default

def set_setting(db, key, value):
    row = db.get(Setting, key)
    if row: row.value = str(value)
    else: db.add(Setting(key=key, value=str(value)))
    db.commit()

def slugify(name):
    s = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")[:80]
    return s or hashlib.md5(name.encode()).hexdigest()[:10]

def score_product(p):
    """0-100 score. Transparent, explainable — no fake 'sales data'."""
    for f in ("price","mrp","commission_pct","rating","reviews","competition","viral_score_input"):
        if getattr(p, f) is None: setattr(p, f, 5 if f in ("competition","viral_score_input") else 0)
    discount = 0
    if p.mrp and p.mrp > p.price > 0:
        discount = min((p.mrp - p.price) / p.mrp, 0.8) / 0.8 * 15
    price_fit = 15 if 199 <= p.price <= 999 else (10 if p.price < 199 else (8 if p.price <= 1999 else 3))
    rating = max(0, min(p.rating, 5)) / 5 * 15
    reviews = min(p.reviews, 5000) / 5000 * 10
    commission = min(p.commission_pct, 25) / 25 * 20
    competition = (10 - max(0, min(p.competition, 10))) / 10 * 10
    viral = max(0, min(p.viral_score_input, 10)) / 10 * 15
    total = discount + price_fit + rating + reviews + commission + competition + viral
    return round(total, 1), {
        "discount": round(discount,1), "price_fit": price_fit, "rating": round(rating,1),
        "reviews": round(reviews,1), "commission": round(commission,1),
        "low_competition": round(competition,1), "viral_input": round(viral,1)}

def tamil_script(p):
    price = f"₹{int(p.price)}" if p.price else "special price"
    cat = (p.category or "daily use").replace("_", " ")
    return {
        "hook": f"Indha {cat} product paatheengala?",
        "lines": [
            f"Indha {cat} product paatheengala?",
            f"Idhu dhaan {p.name}!",
            "Daily use-ku easy, veetla ellarukkum useful-a irukkum.",
            f"Ippo verum {price} dhaan. Price maaralam, seekiram check pannunga!",
            "Link venum-na comment-la LINK nu type pannunga!",
        ],
        "cta": "Comment LINK 👇",
        "disclosure": "Affiliate link. Neenga vaangina enakku chinna commission varalam, ungalukku extra cost illa. #ad",
        "source": "fallback_template",
    }

AFFILIATE_DOMAINS = ("amazon.in","amazon.com","amzn.to","meesho.com","flipkart.com",
                     "fkrt.it","earnkaro.com","cuelinks.com","example.com")
def valid_affiliate_link(p):
    from urllib.parse import urlparse
    url = getattr(p, "affiliate_url", "") or ""
    u = urlparse(url)
    if u.scheme != "https" or not u.netloc:
        return False
    host = u.netloc.lower().split(":")[0]
    return any(host == d or host.endswith("." + d) for d in AFFILIATE_DOMAINS)

def caption_for(p, public_base):
    tags = "#tamil #kitchenhacks #homeessentials #meeshofinds #amazonfinds #tamilreels #usefulproducts #india"
    return (f"{p.name} 😍\nPrice: ₹{int(p.price)} (price maaralam)\n"
            f"Link venum-na comment-la LINK nu podunga 👇\n{link_for(p)}\n"
            f"Affiliate disclosure: indha link vazhiya vaangina enakku commission varalam. #ad\n{tags}")

def detect_keyword(text):
    t = (text or "").upper()
    for k in KEYWORDS:
        if k.upper() in t:
            return k
    return ""

import datetime as dt
from zoneinfo import ZoneInfo
from . import config

IST = ZoneInfo("Asia/Kolkata")

def link_for(p):
    """Direct approved affiliate link by default. Tracking redirect only when
    explicitly enabled AND program policy verified by the owner."""
    if config.AFFILIATE_REDIRECT_ENABLED and config.AFFILIATE_REDIRECT_POLICY_VERIFIED:
        return f"{config.PUBLIC_BASE_URL}/go/{p.slug}"
    return p.affiliate_url or f"{config.PUBLIC_BASE_URL}/go/{p.slug}"

def parse_hhmm(s):
    h, m = s.strip().split(":")
    return int(h), int(m)

def next_ist_slot(times_csv, now_utc=None):
    """Next publish slot (UTC datetime) for given IST HH:MM list."""
    now_utc = now_utc or dt.datetime.now(dt.timezone.utc)
    now_ist = now_utc.astimezone(IST)
    candidates = []
    for t in times_csv.split(","):
        h, m = parse_hhmm(t)
        cand = now_ist.replace(hour=h, minute=m, second=0, microsecond=0)
        if cand <= now_ist:
            cand += dt.timedelta(days=1)
        candidates.append(cand)
    return min(candidates).astimezone(dt.timezone.utc)

def ist_slots_for_today(times_csv, now_utc=None):
    now_utc = now_utc or dt.datetime.now(dt.timezone.utc)
    now_ist = now_utc.astimezone(IST)
    out = []
    for t in times_csv.split(","):
        h, m = parse_hhmm(t)
        cand = now_ist.replace(hour=h, minute=m, second=0, microsecond=0)
        if cand <= now_ist:
            cand += dt.timedelta(days=1)
        out.append(cand.astimezone(dt.timezone.utc))
    return sorted(out)
