"""Daily Missions — computed, prioritized action list."""
from datetime import datetime, timezone

from flask import Blueprint, jsonify

from backend.app.extensions import db
from backend.app.models import Company, EmailDraft, FollowUp, Reply

bp = Blueprint("missions", __name__, url_prefix="/api")


@bp.get("/missions")
def missions():
    now = datetime.now(timezone.utc)
    out = []

    # Urgent: replies to handle
    unhandled = db.session.query(Reply).filter_by(is_handled=False).all()
    for r in unhandled:
        co = db.session.get(Company, r.company_id) if r.company_id else None
        out.append({
            "priority": "urgent", "icon": "reply",
            "title": f"Reply from {co.name if co else r.from_email}",
            "detail": r.snippet or "A reply is waiting in Reply Studio.",
            "action": "reply", "company_id": r.company_id, "reply_id": r.id,
        })

    # Urgent: overdue follow-ups
    overdue = db.session.query(FollowUp).filter(
        FollowUp.status == "pending", FollowUp.due_at <= now,
    ).all()
    for f in overdue:
        co = db.session.get(Company, f.company_id)
        if not co or co.status != "sent":
            continue
        out.append({
            "priority": "high", "icon": "clock",
            "title": f"Follow up with {co.name}",
            "detail": "It's been 6+ days with no reply — send a one-line bump.",
            "action": "follow_up", "company_id": co.id, "follow_up_id": f.id,
        })

    # High: drafted but contact email missing
    drafted = db.session.query(Company).filter_by(status="drafted", archived=False).all()
    for co in drafted:
        pc = co.primary_contact()
        if not pc or not pc.email:
            out.append({
                "priority": "high", "icon": "search",
                "title": f"Find an email for {co.name}",
                "detail": "Draft is ready but there's no contact email yet.",
                "action": "find_email", "company_id": co.id,
            })
        else:
            out.append({
                "priority": "high", "icon": "send",
                "title": f"Send your email to {co.name}",
                "detail": "Draft + contact ready — one click to reach out.",
                "action": "send", "company_id": co.id,
            })

    # Medium: not-contacted companies without a draft
    not_contacted = db.session.query(Company).filter_by(status="not_contacted", archived=False).all()
    for co in not_contacted:
        has_draft = db.session.query(EmailDraft).filter_by(company_id=co.id).first()
        if not has_draft:
            out.append({
                "priority": "medium", "icon": "edit",
                "title": f"Draft outreach for {co.name}",
                "detail": co.angle or co.tagline or "Generate a tailored cold email.",
                "action": "draft", "company_id": co.id,
            })

    order = {"urgent": 0, "high": 1, "medium": 2, "info": 3}
    out.sort(key=lambda m: order.get(m["priority"], 9))
    return jsonify({"missions": out, "count": len(out)})
