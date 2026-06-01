"""The Daily Run API: a consolidated plan + a one-button batch prep."""
from flask import Blueprint, jsonify, request

bp = Blueprint("daily", __name__, url_prefix="/api")


@bp.get("/daily/plan")
def daily_plan():
    from backend.app.services.daily import build_plan
    return jsonify(build_plan())


@bp.post("/daily/run")
def daily_run():
    body = request.get_json(silent=True) or {}
    from backend.app.services.jobs import enqueue
    from backend.app.services.daily import run_daily_batch
    job_id = enqueue("daily_run", run_daily_batch, params={
        "score": body.get("score", True),
        "draft": body.get("draft", True),
        "prepare": body.get("prepare", True),
    })
    return jsonify({"job_id": job_id}), 202
