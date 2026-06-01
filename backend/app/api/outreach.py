"""Outreach: AI drafting, Gmail send, follow-ups."""
from datetime import datetime, timedelta, timezone

from flask import Blueprint, jsonify, request

from backend.app.common import get_setting, log_event
from backend.app.extensions import db
from backend.app.models import AnalyticsEvent, Company, EmailDraft, FollowUp, SentEmail

bp = Blueprint("outreach", __name__, url_prefix="/api")


def _utcnow():
    return datetime.now(timezone.utc)


def sends_today() -> int:
    start = datetime.combine(_utcnow().date(), datetime.min.time(), tzinfo=timezone.utc)
    return (db.session.query(AnalyticsEvent)
            .filter(AnalyticsEvent.type == "email_sent", AnalyticsEvent.occurred_at >= start)
            .count())


@bp.get("/send-budget")
def send_budget():
    cap = int(get_setting("daily_send_cap", 30) or 30)
    used = sends_today()
    return jsonify({"used": used, "cap": cap, "remaining": max(0, cap - used)})


@bp.post("/companies/<int:cid>/draft")
def create_draft(cid):
    """Generate (or regenerate) an AI cold-email draft for a company."""
    c = db.session.get(Company, cid)
    if not c:
        return jsonify({"error": "not found"}), 404
    body = request.get_json(silent=True) or {}
    from backend.app.services.emailgen import generate_cold_email
    draft = generate_cold_email(
        c,
        template_id=body.get("template_id"),
        contact_id=body.get("contact_id"),
        personalization=body.get("personalization"),
        kind=body.get("kind", "cold"),
        feedback=body.get("feedback"),
    )
    if c.status == "not_contacted":
        c.status = "drafted"
    db.session.commit()
    return jsonify(draft.to_dict())


@bp.post("/lint")
def lint():
    data = request.get_json(force=True)
    from backend.app.services.emailgen import lint_email
    return jsonify(lint_email(data.get("subject", ""), data.get("body", "")))


@bp.post("/companies/<int:cid>/linkedin-draft")
def linkedin_draft(cid):
    c = db.session.get(Company, cid)
    if not c:
        return jsonify({"error": "not found"}), 404
    from backend.app.services.emailgen import generate_linkedin_dm
    out = generate_linkedin_dm(c)
    log_event("linkedin_drafted", company_id=c.id)
    db.session.commit()
    return jsonify(out)


@bp.get("/companies/<int:cid>/drafts")
def list_drafts(cid):
    rows = db.session.query(EmailDraft).filter_by(company_id=cid).order_by(EmailDraft.updated_at.desc()).all()
    return jsonify([d.to_dict() for d in rows])


@bp.get("/drafts/<int:did>")
def get_draft(did):
    d = db.session.get(EmailDraft, did)
    if not d:
        return jsonify({"error": "not found"}), 404
    return jsonify(d.to_dict())


@bp.put("/drafts/<int:did>")
def update_draft(did):
    d = db.session.get(EmailDraft, did)
    if not d:
        return jsonify({"error": "not found"}), 404
    data = request.get_json(force=True)
    from backend.app.textutil import sanitize
    for f in ("subject", "body", "personalization", "status", "contact_id"):
        if f in data:
            setattr(d, f, sanitize(data[f]) if f in ("subject", "body", "personalization") else data[f])
    db.session.commit()
    return jsonify(d.to_dict())


@bp.post("/drafts/<int:did>/send")
def send_draft(did):
    d = db.session.get(EmailDraft, did)
    if not d:
        return jsonify({"error": "not found"}), 404
    c = db.session.get(Company, d.company_id)
    try:
        sent = _send_email_draft(c, d)
    except Exception as exc:  # noqa: BLE001
        return jsonify({"error": str(exc)}), 502
    db.session.commit()
    return jsonify({"company": c.to_dict(deep=True), "sent_email": sent.to_dict()})


@bp.post("/companies/<int:cid>/send")
def one_click_send(cid):
    """One-click reach out: draft if needed, then send."""
    c = db.session.get(Company, cid)
    if not c:
        return jsonify({"error": "not found"}), 404

    draft = (db.session.query(EmailDraft)
             .filter_by(company_id=cid, kind="cold")
             .filter(EmailDraft.status != "discarded")
             .order_by(EmailDraft.updated_at.desc()).first())
    if draft is None:
        from backend.app.services.emailgen import generate_cold_email
        draft = generate_cold_email(c)

    try:
        sent = _send_email_draft(c, draft)
    except Exception as exc:  # noqa: BLE001
        db.session.commit()  # keep the generated draft
        return jsonify({"error": str(exc), "draft": draft.to_dict()}), 502
    db.session.commit()
    return jsonify({"company": c.to_dict(deep=True), "sent_email": sent.to_dict()})


def _send_email_draft(company, draft, kind=None, thread_id=None):
    """Shared send path: Gmail send -> SentEmail -> status -> follow-up."""
    from backend.app.services.gmail import send_email

    contact = None
    if draft.contact_id:
        from backend.app.models import Contact
        contact = db.session.get(Contact, draft.contact_id)
    if contact is None:
        contact = company.primary_contact()
    to_email = (contact.email if contact else "").strip()
    if not to_email:
        raise ValueError("No contact email on file — run Find Email first.")

    kind = kind or draft.kind or "cold"

    # Deliverability guardrail: respect the daily send cap.
    cap = int(get_setting("daily_send_cap", 30) or 30)
    if sends_today() >= cap:
        raise ValueError(f"Daily send cap reached ({cap}). Protects deliverability; raise it in Settings or send tomorrow.")

    # Final outward guard: never send em/en dashes.
    from backend.app.textutil import sanitize
    draft.subject = sanitize(draft.subject)
    draft.body = sanitize(draft.body)
    res = send_email(to_email, draft.subject, draft.body, thread_id=thread_id)

    sent = SentEmail(
        company_id=company.id, contact_id=contact.id if contact else None,
        draft_id=draft.id, to_email=to_email, subject=draft.subject, body=draft.body,
        kind=kind, gmail_thread_id=res.get("threadId", ""),
        gmail_message_id=res.get("id", ""), sent_at=_utcnow(),
    )
    db.session.add(sent)
    draft.status = "sent"

    if kind == "cold":
        company.status = "sent"
        company.date_sent = _utcnow()
        # Schedule a multi-step sequence (e.g. day 3 / 7 / 14), last = break-up.
        cadence = get_setting("follow_up_cadence", [3, 7, 14]) or [6]
        if not isinstance(cadence, list) or not cadence:
            cadence = [int(get_setting("follow_up_days", 6) or 6)]
        company.date_follow_up = company.date_sent + timedelta(days=cadence[0])
        db.session.flush()
        for i, day in enumerate(cadence):
            db.session.add(FollowUp(
                company_id=company.id, sent_email_id=sent.id,
                due_at=company.date_sent + timedelta(days=int(day)),
                status="pending", step_index=i,
                kind="breakup" if i == len(cadence) - 1 else "follow_up",
            ))
    log_event("email_sent", company_id=company.id, kind=kind, to=to_email)
    db.session.flush()
    return sent


# ── Follow-ups ──────────────────────────────────────────────────────────
@bp.get("/follow-ups")
def list_follow_ups():
    status = request.args.get("status", "pending")
    q = db.session.query(FollowUp)
    if status:
        q = q.filter_by(status=status)
    return jsonify([f.to_dict() for f in q.order_by(FollowUp.due_at).all()])


@bp.post("/follow-ups/<int:fid>/send")
def send_follow_up(fid):
    f = db.session.get(FollowUp, fid)
    if not f:
        return jsonify({"error": "not found"}), 404
    c = db.session.get(Company, f.company_id)
    original = db.session.get(SentEmail, f.sent_email_id) if f.sent_email_id else None

    from backend.app.services.emailgen import generate_follow_up
    draft = generate_follow_up(c, original)
    try:
        sent = _send_email_draft(c, draft, kind="follow_up",
                                 thread_id=original.gmail_thread_id if original else None)
    except Exception as exc:  # noqa: BLE001
        return jsonify({"error": str(exc)}), 502
    f.status = "sent"
    log_event("follow_up_sent", company_id=c.id)
    db.session.commit()
    return jsonify({"sent_email": sent.to_dict()})


@bp.post("/follow-ups/<int:fid>/cancel")
def cancel_follow_up(fid):
    f = db.session.get(FollowUp, fid)
    if f:
        f.status = "cancelled"
        db.session.commit()
    return jsonify({"ok": True})


def process_due_follow_ups():
    """Called by the scheduler. Auto-sends if auto_send is on, else leaves
    pending steps for the Daily Run to surface. Fires at most one step per
    company per tick (so a backlog doesn't blast multiple emails at once)."""
    if not get_setting("auto_send", False):
        return 0
    now = _utcnow()
    due = (db.session.query(FollowUp)
           .filter(FollowUp.status == "pending", FollowUp.due_at <= now)
           .order_by(FollowUp.due_at).all())
    sent_count = 0
    fired_company = set()
    for f in due:
        c = db.session.get(Company, f.company_id)
        if not c or c.status != "sent":  # replied/closed -> sequence auto-stops
            f.status = "cancelled"
            continue
        if c.id in fired_company:
            continue  # one step per company per tick
        original = db.session.get(SentEmail, f.sent_email_id) if f.sent_email_id else None
        try:
            from backend.app.services.emailgen import generate_follow_up
            draft = generate_follow_up(c, original, breakup=(f.kind == "breakup"))
            _send_email_draft(c, draft, kind="follow_up",
                              thread_id=original.gmail_thread_id if original else None)
            f.status = "sent"
            fired_company.add(c.id)
            log_event("follow_up_sent", company_id=c.id, auto=True, step=f.step_index)
            sent_count += 1
        except Exception:
            continue
    db.session.commit()
    return sent_count
