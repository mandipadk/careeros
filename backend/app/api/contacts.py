"""Contacts CRUD + email discovery (sync single, async batch)."""
from flask import Blueprint, jsonify, request

from backend.app.extensions import db
from backend.app.models import Company, Contact

bp = Blueprint("contacts", __name__, url_prefix="/api")


@bp.get("/companies/<int:cid>/contacts")
def list_contacts(cid):
    return jsonify([c.to_dict() for c in db.session.query(Contact).filter_by(company_id=cid).all()])


@bp.post("/contacts")
def create_contact():
    data = request.get_json(force=True)
    c = Contact(
        company_id=data["company_id"], name=data.get("name", ""),
        title=data.get("title", ""), email=data.get("email", ""),
        is_primary=data.get("is_primary", False),
    )
    if c.email:
        c.email_status = "verified"
        c.email_source = "manual"
        c.email_confidence = 1.0
    db.session.add(c)
    db.session.commit()
    return jsonify(c.to_dict()), 201


@bp.put("/contacts/<int:cid>")
def update_contact(cid):
    c = db.session.get(Contact, cid)
    if not c:
        return jsonify({"error": "not found"}), 404
    data = request.get_json(force=True)
    for f in ("name", "title", "email", "is_primary"):
        if f in data:
            setattr(c, f, data[f])
    if "email" in data and data["email"]:
        c.email_status = c.email_status or "verified"
        if not c.email_source:
            c.email_source = "manual"
    db.session.commit()
    return jsonify(c.to_dict())


@bp.delete("/contacts/<int:cid>")
def delete_contact(cid):
    c = db.session.get(Contact, cid)
    if c:
        db.session.delete(c)
        db.session.commit()
    return jsonify({"ok": True})


@bp.post("/companies/<int:cid>/find-email")
def find_email(cid):
    """Synchronous single-company email discovery (the 5-strategy cascade)."""
    c = db.session.get(Company, cid)
    if not c:
        return jsonify({"error": "not found"}), 404
    from backend.app.services.email_finder import discover_for_company
    result = discover_for_company(c)
    db.session.commit()
    return jsonify({"company": c.to_dict(deep=True), "result": result})


@bp.post("/companies/<int:cid>/find-people")
def find_people(cid):
    """Referral engine: find people at the company + draft-able warm paths."""
    c = db.session.get(Company, cid)
    if not c:
        return jsonify({"error": "not found"}), 404
    from backend.app.services.referrals import find_people as _find
    people = _find(c)
    db.session.commit()
    return jsonify({"people": [p.to_dict() for p in people if not p.is_primary]})


@bp.post("/contacts/<int:cid>/referral-draft")
def referral_draft(cid):
    contact = db.session.get(Contact, cid)
    if not contact:
        return jsonify({"error": "not found"}), 404
    company = db.session.get(Company, contact.company_id)
    from backend.app.services.referrals import draft_referral_ask
    return jsonify(draft_referral_ask(company, contact))


@bp.post("/find-email-batch")
def find_email_batch():
    """Async batch discovery for companies lacking an email. Returns a job id."""
    body = request.get_json(silent=True) or {}
    company_ids = body.get("company_ids")
    from backend.app.services.jobs import enqueue
    from backend.app.services.email_finder import run_batch_job
    job_id = enqueue("find_email_batch", run_batch_job, params={"company_ids": company_ids})
    return jsonify({"job_id": job_id}), 202
