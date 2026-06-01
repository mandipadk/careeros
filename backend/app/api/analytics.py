"""Analytics: funnel, reply rate, activity, fit distribution."""
from collections import Counter
from datetime import datetime, timedelta, timezone

from flask import Blueprint, jsonify, request

from backend.app.extensions import db
from backend.app.models import AnalyticsEvent, Company, FollowUp

bp = Blueprint("analytics", __name__, url_prefix="/api")

PIPELINE_STATUSES = ["not_contacted", "drafted", "sent", "replied", "call", "offer", "pass"]


@bp.get("/analytics")
def analytics():
    cos = db.session.query(Company).filter(
        Company.archived == False,  # noqa: E712
        Company.status.in_(PIPELINE_STATUSES),
    ).all()

    counts = Counter(c.status for c in cos)
    sent = counts.get("sent", 0) + counts.get("replied", 0) + counts.get("call", 0) + counts.get("offer", 0)
    replied = counts.get("replied", 0) + counts.get("call", 0) + counts.get("offer", 0)
    reply_rate = round(100 * replied / sent) if sent else 0

    fits = [c.fit_score for c in cos if c.fit_score is not None]
    avg_fit = round(sum(fits) / len(fits)) if fits else None

    # Sends over last 14 days
    now = datetime.now(timezone.utc)
    since = now - timedelta(days=14)
    events = db.session.query(AnalyticsEvent).filter(
        AnalyticsEvent.type == "email_sent", AnalyticsEvent.occurred_at >= since,
    ).all()
    by_day = Counter(e.occurred_at.date().isoformat() for e in events if e.occurred_at)
    timeline = [
        {"date": (since + timedelta(days=i)).date().isoformat(),
         "count": by_day.get((since + timedelta(days=i)).date().isoformat(), 0)}
        for i in range(15)
    ]

    overdue = db.session.query(FollowUp).filter(
        FollowUp.status == "pending", FollowUp.due_at <= now,
    ).count()

    return jsonify({
        "total": len(cos),
        "funnel": {s: counts.get(s, 0) for s in PIPELINE_STATUSES},
        "sent": sent, "replied": replied, "reply_rate": reply_rate,
        "offers": counts.get("offer", 0), "avg_fit": avg_fit,
        "timeline": timeline, "overdue_follow_ups": overdue,
        "benchmarks": [
            {"label": "Cold email reply rate (typical)", "value": "8–15%"},
            {"label": "Follow-up bump", "value": "+50–100%"},
            {"label": "Founder direct vs HR", "value": "2–3× higher"},
        ],
    })


@bp.get("/analytics/coaching")
def coaching():
    from backend.app.services.emailgen import coaching_recommendations
    return jsonify(coaching_recommendations())


@bp.get("/analytics/events")
def events():
    t = request.args.get("type")
    q = db.session.query(AnalyticsEvent)
    if t:
        q = q.filter_by(type=t)
    rows = q.order_by(AnalyticsEvent.occurred_at.desc()).limit(100).all()
    return jsonify([e.to_dict() for e in rows])
