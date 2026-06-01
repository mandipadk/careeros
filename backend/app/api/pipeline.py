"""Pipeline (Kanban) + company CRUD."""
from datetime import datetime, timedelta, timezone

from flask import Blueprint, jsonify, request

from backend.app.common import domain_from_url, get_setting, log_event, slugify
from backend.app.extensions import db
from backend.app.models import Company, Contact

bp = Blueprint("pipeline", __name__, url_prefix="/api")

# Outreach lifecycle statuses (prospects with status="prospect" are excluded).
PIPELINE_STATUSES = ["not_contacted", "drafted", "sent", "replied", "call", "offer", "pass"]


@bp.get("/pipeline")
def get_pipeline():
    cos = (db.session.query(Company)
           .filter(Company.archived == False, Company.status.in_(PIPELINE_STATUSES))  # noqa: E712
           .all())
    grouped = {s: [] for s in PIPELINE_STATUSES}
    for c in cos:
        grouped.setdefault(c.status, []).append(c.to_dict())
    return jsonify({"statuses": PIPELINE_STATUSES, "columns": grouped})


@bp.get("/companies/<int:cid>")
def get_company(cid):
    c = db.session.get(Company, cid)
    if not c:
        return jsonify({"error": "not found"}), 404
    return jsonify(c.to_dict(deep=True))


@bp.post("/companies")
def create_company():
    """Manual add — straight into the pipeline as not_contacted."""
    data = request.get_json(force=True)
    name = data.get("name", "").strip()
    if not name:
        return jsonify({"error": "name required"}), 400
    slug = data.get("slug") or slugify(name)
    if db.session.query(Company).filter_by(slug=slug).first():
        slug = f"{slug}-{int(datetime.now().timestamp())}"
    c = Company(
        slug=slug, name=name, url=data.get("url", ""),
        domain=domain_from_url(data.get("url", "")),
        batch=data.get("batch", ""), tagline=data.get("tagline", ""),
        angle=data.get("angle", ""), notes=data.get("notes", ""),
        status=data.get("status", "not_contacted"),
    )
    db.session.add(c)
    db.session.flush()
    contact = data.get("contact") or {}
    db.session.add(Contact(
        company_id=c.id, is_primary=True,
        name=contact.get("name", ""), title=contact.get("title", "Founder"),
        email=contact.get("email", ""),
    ))
    log_event("added", company_id=c.id, source="manual")
    db.session.commit()
    return jsonify(c.to_dict(deep=True)), 201


@bp.put("/companies/<int:cid>")
def update_company(cid):
    c = db.session.get(Company, cid)
    if not c:
        return jsonify({"error": "not found"}), 404
    data = request.get_json(force=True)
    for f in ("name", "url", "batch", "tagline", "angle", "notes", "personalization",
              "matched_project_id", "matched_angle_label", "job_url"):
        if f in data:
            setattr(c, f, data[f])
    if "url" in data:
        c.domain = domain_from_url(data["url"])
    db.session.commit()
    return jsonify(c.to_dict(deep=True))


@bp.patch("/companies/<int:cid>/status")
def patch_status(cid):
    c = db.session.get(Company, cid)
    if not c:
        return jsonify({"error": "not found"}), 404
    new_status = request.get_json(force=True).get("status")
    if new_status not in PIPELINE_STATUSES:
        return jsonify({"error": f"invalid status {new_status!r}"}), 400
    old = c.status
    c.status = new_status
    # Moving to "sent" manually sets the sent date + schedules a follow-up window.
    if new_status == "sent" and not c.date_sent:
        c.date_sent = datetime.now(timezone.utc)
        days = int(get_setting("follow_up_days", 6) or 6)
        c.date_follow_up = c.date_sent + timedelta(days=days)
    log_event("status_changed", company_id=c.id, **{"from": old, "to": new_status})
    db.session.commit()
    return jsonify(c.to_dict(deep=True))


@bp.get("/companies/<int:cid>/dossier")
def get_dossier(cid):
    c = db.session.get(Company, cid)
    if not c:
        return jsonify({"error": "not found"}), 404
    from backend.app.services.research import get_dossier as _get
    d = _get(c)
    return jsonify({"dossier": d.to_dict() if d else None})


@bp.post("/companies/<int:cid>/dossier")
def build_dossier_route(cid):
    c = db.session.get(Company, cid)
    if not c:
        return jsonify({"error": "not found"}), 404
    from backend.app.services.research import build_dossier
    d = build_dossier(c)
    db.session.commit()
    return jsonify({"dossier": d.to_dict()})


@bp.delete("/companies/<int:cid>")
def archive_company(cid):
    c = db.session.get(Company, cid)
    if c:
        c.archived = True
        db.session.commit()
    return jsonify({"ok": True})
