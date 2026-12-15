"""Creates clearly-labelled SAMPLE product image + renders a real test MP4.
Sample data is for development testing only — not a real product/affiliate link."""
import sys, time
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from PIL import Image, ImageDraw, ImageFont
from app import config
from app.db import Base, engine, SessionLocal, ensure_columns
from app.models import Product
from app.services import score_product, tamil_script, caption_for, slugify
from app.video import render_reel

def sample_image(path):
    img = Image.new("RGB", (1080, 1350), (255, 243, 224))
    d = ImageDraw.Draw(img)
    try:
        big = ImageFont.truetype("/usr/share/fonts/truetype/noto/NotoSans-Bold.ttf", 90)
        mid = ImageFont.truetype("/usr/share/fonts/truetype/noto/NotoSans-Bold.ttf", 64)
    except Exception:
        big = mid = ImageFont.load_default()
    d.rounded_rectangle([140, 300, 940, 1050], 60, fill=(219, 39, 119))
    d.ellipse([340, 420, 740, 820], fill=(255, 255, 255))
    d.rectangle([500, 300, 580, 470], fill=(55, 65, 81))
    d.text((540, 900), "SAMPLE", font=big, fill="white", anchor="mm")
    d.text((540, 150), "Kitchen Gadget", font=mid, fill=(31, 41, 55), anchor="mm")
    d.text((540, 1180), "Development test only", font=mid, fill=(107, 114, 128), anchor="mm")
    img.save(path, quality=92)

if __name__ == "__main__":
    voice = sys.argv[1] if len(sys.argv) > 1 else ""
    Base.metadata.create_all(bind=engine); ensure_columns()
    db = SessionLocal()
    img = str(config.UPLOADS / "sample-product.jpg")
    sample_image(img)
    p = db.query(Product).filter_by(slug="sample-kitchen-gadget").first()
    if not p:
        p = Product(name="Sample Kitchen Gadget", slug="sample-kitchen-gadget", platform="meesho",
                    category="kitchen", price=299, mrp=599, commission_pct=12, rating=4.3,
                    reviews=2400, competition=6, viral_score_input=8,
                    affiliate_url="https://example.com/sample-only", is_sample=True, status="approved")
        db.add(p)
    p.image_path = img
    if voice: p.voice_path = voice
    p.score, breakdown = score_product(p)
    s = tamil_script(p)
    p.script_ta = "\n".join(s["lines"]); p.caption = caption_for(p, config.PUBLIC_BASE_URL)
    db.commit()
    out = str(config.OUTPUTS / "sample-reel.mp4")
    t0 = time.time()
    render_reel(img, out, s["lines"], "₹299  •  Comment LINK",
                "SAMPLE • Affiliate disclosure #ad • Price may change",
                voice_path=voice, duration=20)
    print(f"SCORE={p.score} BREAKDOWN={breakdown}")
    print(f"MP4={out} SIZE_MB={Path(out).stat().st_size/1e6:.2f} RENDER_SEC={time.time()-t0:.1f}")
