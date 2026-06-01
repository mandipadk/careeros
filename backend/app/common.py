"""Small shared helpers used across the API and services."""
import re

from backend.app.extensions import db
from backend.app.models import AnalyticsEvent, Setting


def slugify(text: str) -> str:
    s = re.sub(r"[^a-z0-9]+", "-", (text or "").lower()).strip("-")
    return s or "item"


def domain_from_url(url: str) -> str:
    """'https://Browser-Use.com/' -> 'browseruse.com' style normalization.

    Mirrors the legacy automate.py logic: strip scheme, www, path, lowercase.
    """
    url = (url or "").lower().strip().strip("/")
    url = re.sub(r"^https?://", "", url)
    url = re.sub(r"^www\.", "", url)
    url = url.split("/")[0].split("?")[0]
    return url


def log_event(event_type: str, company_id=None, **meta) -> None:
    db.session.add(AnalyticsEvent(type=event_type, company_id=company_id, meta=meta or {}))


# ── Settings (key/value) ────────────────────────────────────────────────
DEFAULT_SETTINGS = {
    "follow_up_days": 6,
    "auto_send": False,
    "default_template_id": None,
    "discovery_industries": ["developer-tools", "infrastructure", "ai", "data-engineering"],
    "gmail_poll_minutes": 3,
    "daily_target": 10,
    "daily_send_cap": 30,            # max cold/follow-up sends per day (deliverability)
    "follow_up_cadence": [3, 7, 14],  # days after send for each sequence step
    "availability": "",              # free-text availability used when proposing call times
}


def get_setting(key: str, default=None):
    row = db.session.query(Setting).filter_by(key=key).first()
    if row is None:
        return DEFAULT_SETTINGS.get(key, default)
    return row.value


def set_setting(key: str, value) -> None:
    row = db.session.query(Setting).filter_by(key=key).first()
    if row is None:
        row = Setting(key=key, value=value)
        db.session.add(row)
    else:
        row.value = value


def all_settings() -> dict:
    out = dict(DEFAULT_SETTINGS)
    for row in db.session.query(Setting).all():
        out[row.key] = row.value
    return out
