"""Product-specific Tamil script/caption/hashtags via Gemini API.
Safe fallback: category-aware template when no key, API error, or invalid output.
No fake claims instruction is built into the prompt; disclosure always appended."""
import json, httpx
from . import config
from .services import tamil_script, caption_for, link_for

def _fallback(p):
    s = tamil_script(p)
    return {"lines": s["lines"], "caption": caption_for(p, config.PUBLIC_BASE_URL),
            "hashtags": "#tamil #tamilreels #usefulproducts #india",
            "source": "fallback_template"}

def generate_content(p):
    if not config.GEMINI_API_KEY:
        return _fallback(p)
    prompt = f"""Neenga oru Tamil affiliate content writer. Indha product-ku mattum specific-a
Tanglish (Tamil in English letters) Reel script ezhudhunga. Poi claim, fake discount,
fake review, medical claim poda koodadhu. Price maaralam-nu sollanum.

Product: {p.name}
Category: {p.category}
Price: ₹{int(p.price)} (MRP ₹{int(p.mrp)})
Platform: {p.platform}
Rating: {p.rating} ({p.reviews} reviews)

JSON mattum return pannunga:
{{"lines": ["5 short spoken lines, last line: Link venum-na comment-la LINK nu type pannunga!"],
  "caption": "2-3 line caption, price included",
  "hashtags": "#tag1 #tag2 ... (8 hashtags)"}}"""
    try:
        r = httpx.post(
            f"https://generativelanguage.googleapis.com/v1beta/models/{config.GEMINI_MODEL}:generateContent",
            headers={"x-goog-api-key": config.GEMINI_API_KEY, "Content-Type": "application/json"},
            json={"contents": [{"parts": [{"text": prompt}]}],
                  "generationConfig": {"temperature": 0.7, "responseMimeType": "application/json"}},
            timeout=45)
        r.raise_for_status()
        text = r.json()["candidates"][0]["content"]["parts"][0]["text"]
        data = json.loads(text.strip().strip("`").removeprefix("json").strip())
        lines = [str(x).strip() for x in data["lines"] if str(x).strip()]
        if not (3 <= len(lines) <= 7):
            raise ValueError("invalid lines")
        caption = str(data.get("caption", "")).strip()
        hashtags = str(data.get("hashtags", "")).strip()
        if not caption:
            raise ValueError("empty caption")
        full_caption = (f"{caption}\nLink venum-na comment-la LINK nu podunga 👇\n{link_for(p)}\n"
                        f"Affiliate disclosure: indha link vazhiya vaangina enakku commission varalam. #ad\n{hashtags}")
        return {"lines": lines, "caption": full_caption, "hashtags": hashtags, "source": "gemini"}
    except Exception:
        return _fallback(p)
