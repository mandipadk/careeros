"""Replies: poll Gmail, list, AI reply drafting, mark handled."""
from flask import Blueprint, jsonify, request

from backend.app.extensions import db
from backend.app.models import Reply

bp = Blueprint("replies", __name__, url_prefix="/api")


@bp.post("/replies/poll")
def poll():
    """Trigger an immediate Gmail poll in the background."""
    from backend.app.services.jobs import enqueue

    def _job(handle):
        handle.start(total=1)
        from backend.app.services.gmail import poll_replies
        n = poll_replies()
        handle.step(processed=1, total=1, msg=f"found {n} new repl{'y' if n == 1 else 'ies'}")
        handle.finish({"new_replies": n})

    job_id = enqueue("gmail_poll", _job)
    return jsonify({"job_id": job_id}), 202


@bp.get("/replies")
def list_replies():
    handled = request.args.get("handled")
    q = db.session.query(Reply)
    if handled is not None:
        q = q.filter_by(is_handled=(handled.lower() == "true"))
    return jsonify([r.to_dict() for r in q.order_by(Reply.received_at.desc()).all()])


@bp.post("/replies/<int:rid>/classify")
def classify(rid):
    r = db.session.get(Reply, rid)
    if not r:
        return jsonify({"error": "not found"}), 404
    from backend.app.services.emailgen import classify_reply
    out = classify_reply(r)
    db.session.commit()
    return jsonify({**out, "reply": r.to_dict()})


@bp.post("/replies/<int:rid>/draft-reply")
def draft_reply(rid):
    r = db.session.get(Reply, rid)
    if not r:
        return jsonify({"error": "not found"}), 404
    body = request.get_json(silent=True) or {}
    from backend.app.services.emailgen import generate_reply_options
    options = generate_reply_options(r, intent=body.get("intent"))
    return jsonify({"options": options})


@bp.post("/replies/<int:rid>/handle")
def handle_reply(rid):
    r = db.session.get(Reply, rid)
    if not r:
        return jsonify({"error": "not found"}), 404
    r.is_handled = True
    db.session.commit()
    return jsonify(r.to_dict())
