"""Background-job inspection + SSE progress stream."""
import json
import time

from flask import Blueprint, Response, jsonify, stream_with_context

from backend.app.extensions import db
from backend.app.models import DiscoveryJob

bp = Blueprint("jobs", __name__, url_prefix="/api")


@bp.get("/jobs")
def list_jobs():
    rows = db.session.query(DiscoveryJob).order_by(DiscoveryJob.id.desc()).limit(50).all()
    return jsonify([j.to_dict() for j in rows])


@bp.get("/jobs/<int:jid>")
def get_job(jid):
    j = db.session.get(DiscoveryJob, jid)
    if not j:
        return jsonify({"error": "not found"}), 404
    return jsonify(j.to_dict())


@bp.get("/jobs/<int:jid>/stream")
def stream_job(jid):
    """Server-Sent Events: emit the job row until it reaches a terminal state."""
    @stream_with_context
    def gen():
        last = None
        deadline = time.time() + 600  # 10 min safety cap
        while time.time() < deadline:
            db.session.expire_all()
            j = db.session.get(DiscoveryJob, jid)
            if not j:
                yield f"data: {json.dumps({'error': 'not found'})}\n\n"
                return
            payload = j.to_dict()
            snapshot = json.dumps(payload)
            if snapshot != last:
                yield f"data: {snapshot}\n\n"
                last = snapshot
            if j.status in ("done", "error"):
                return
            time.sleep(1)
    return Response(gen(), mimetype="text/event-stream",
                    headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})


@bp.post("/jobs/<int:jid>/cancel")
def cancel_job(jid):
    j = db.session.get(DiscoveryJob, jid)
    if j and j.status in ("queued", "running"):
        j.status = "error"
        j.error = "cancelled"
        db.session.commit()
    return jsonify({"ok": True})
