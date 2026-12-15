import datetime as dt
from sqlalchemy import Column, Integer, String, Float, Boolean, Text, DateTime, ForeignKey, UniqueConstraint
from .db import Base

def now():
    return dt.datetime.now(dt.timezone.utc)

class Product(Base):
    __tablename__ = "products"
    id = Column(Integer, primary_key=True)
    slug = Column(String(120), unique=True, index=True)
    name = Column(String(300), nullable=False)
    platform = Column(String(40), default="meesho")  # meesho|amazon|flipkart|network|manual
    category = Column(String(120), default="home")
    price = Column(Float, default=0)
    mrp = Column(Float, default=0)
    commission_pct = Column(Float, default=0)
    rating = Column(Float, default=0)
    reviews = Column(Integer, default=0)
    competition = Column(Float, default=5)  # 0 low .. 10 high
    viral_score_input = Column(Float, default=5)  # 0..10 manual/research input
    score = Column(Float, default=0)
    affiliate_url = Column(Text, default="")
    image_path = Column(Text, default="")
    cinematic_path = Column(Text, default="")  # optional Wan clip uploaded from Colab
    voice_path = Column(Text, default="")
    script_ta = Column(Text, default="")
    caption = Column(Text, default="")
    source = Column(String(60), default="manual")  # manual|amazon_creators_api|network_feed|dashboard_import
    status = Column(String(40), default="candidate")  # candidate|approved|rejected|published
    is_sample = Column(Boolean, default=False)
    created_at = Column(DateTime(timezone=True), default=now)
    updated_at = Column(DateTime(timezone=True), default=now, onupdate=now)

class ContentJob(Base):
    __tablename__ = "content_jobs"
    id = Column(Integer, primary_key=True)
    product_id = Column(Integer, ForeignKey("products.id"))
    kind = Column(String(40), default="video")  # video|tts|publish|dm
    status = Column(String(40), default="queued")  # queued|running|done|failed|blocked
    attempts = Column(Integer, default=0)
    max_attempts = Column(Integer, default=3)
    dedupe_key = Column(String(200), unique=True, index=True)
    payload = Column(Text, default="")
    next_retry_at = Column(DateTime(timezone=True), nullable=True)
    output_path = Column(Text, default="")
    error = Column(Text, default="")
    created_at = Column(DateTime(timezone=True), default=now)
    updated_at = Column(DateTime(timezone=True), default=now, onupdate=now)

class PublishQueue(Base):
    __tablename__ = "publish_queue"
    id = Column(Integer, primary_key=True)
    product_id = Column(Integer, ForeignKey("products.id"))
    video_path = Column(Text, default="")
    caption = Column(Text, default="")
    scheduled_at = Column(DateTime(timezone=True), nullable=True)
    status = Column(String(40), default="pending_approval")  # pending_approval|approved|publishing|published|failed|blocked_disabled
    job_id = Column(Integer, nullable=True)
    dedupe_key = Column(String(200), unique=True, index=True)
    instagram_media_id = Column(String(120), default="")
    error = Column(Text, default="")
    created_at = Column(DateTime(timezone=True), default=now)

class CommentEvent(Base):
    __tablename__ = "comment_events"
    __table_args__ = (UniqueConstraint("comment_id", name="uq_comment_id"),)
    id = Column(Integer, primary_key=True)
    comment_id = Column(String(200), index=True)
    media_id = Column(String(200), default="")
    username = Column(String(200), default="")
    text = Column(Text, default="")
    keyword = Column(String(40), default="")
    product_id = Column(Integer, ForeignKey("products.id"), nullable=True)
    dm_status = Column(String(60), default="not_sent")  # not_sent|blocked_disabled|sent|failed|duplicate_prevented
    created_at = Column(DateTime(timezone=True), default=now)

class ClickEvent(Base):
    __tablename__ = "click_events"
    id = Column(Integer, primary_key=True)
    product_id = Column(Integer, ForeignKey("products.id"))
    source = Column(String(60), default="redirect")
    user_agent = Column(Text, default="")
    created_at = Column(DateTime(timezone=True), default=now)

class AutomationLog(Base):
    __tablename__ = "automation_logs"
    id = Column(Integer, primary_key=True)
    level = Column(String(20), default="info")
    event = Column(String(120), index=True)
    message = Column(Text, default="")
    created_at = Column(DateTime(timezone=True), default=now)

class Setting(Base):
    __tablename__ = "settings"
    key = Column(String(80), primary_key=True)
    value = Column(Text, default="")
