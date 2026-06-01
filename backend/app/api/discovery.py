"""Discovery: sources, run discovery, ranked prospects, add/dismiss, research."""
from flask import Blueprint, jsonify, request

from backend.app.common import log_event
from backend.app.extensions import db
from backend.app.models import Company, DiscoverySource

bp = Blueprint("discovery", __name__, url_prefix="/api")

# Prospects live as companies with this status until promoted to the pipeline.
PROSPECT_STATUS = "prospect"


@bp.get("/sources")
def list_sources():
    return jsonify([s.to_dict() for s in db.session.query(DiscoverySource).all()])


@bp.post("/sources")
def create_source():
    data = request.get_json(force=True)
    s = DiscoverySource(
        kind=data["kind"], label=data.get("label", data["kind"]),
        config=data.get("config", {}), enabled=data.get("enabled", True),
    )
    db.session.add(s)
    db.session.commit()
    return jsonify(s.to_dict()), 201


@bp.put("/sources/<int:sid>")
def update_source(sid):
    s = db.session.get(DiscoverySource, sid)
    if not s:
        return jsonify({"error": "not found"}), 404
    data = request.get_json(force=True)
    for f in ("label", "enabled"):
        if f in data:
            setattr(s, f, data[f])
    if "config" in data:
        s.config = data["config"]
    db.session.commit()
    return jsonify(s.to_dict())


@bp.delete("/sources/<int:sid>")
def delete_source(sid):
    s = db.session.get(DiscoverySource, sid)
    if s:
        db.session.delete(s)
        db.session.commit()
    return jsonify({"ok": True})


@bp.post("/discover")
def discover():
    """Run enabled (or selected) sources in the background; score new prospects."""
    body = request.get_json(silent=True) or {}
    from backend.app.services.discovery import run_discovery_job
    from backend.app.services.jobs import enqueue
    job_id = enqueue("discover", run_discovery_job, params={"source_ids": body.get("source_ids")})
    return jsonify({"job_id": job_id}), 202


@bp.get("/prospects")
def list_prospects():
    min_fit = request.args.get("min_fit", type=int)
    q = db.session.query(Company).filter_by(status=PROSPECT_STATUS, archived=False)
    if min_fit is not None:
        q = q.filter(Company.fit_score >= min_fit)
    rows = q.all()
    rows.sort(key=lambda c: (c.fit_score is None, -(c.fit_score or 0)))
    return jsonify([c.to_dict(deep=True) for c in rows])


@bp.post("/prospects/<int:cid>/add")
def add_prospect(cid):
    c = db.session.get(Company, cid)
    if not c:
        return jsonify({"error": "not found"}), 404
    c.status = "not_contacted"
    log_event("added", company_id=c.id, source="discovery")
    db.session.commit()
    return jsonify(c.to_dict(deep=True))


@bp.post("/prospects/<int:cid>/dismiss")
def dismiss_prospect(cid):
    c = db.session.get(Company, cid)
    if c:
        c.archived = True  # archived prospects stay as a dedupe guard
        db.session.commit()
    return jsonify({"ok": True})


@bp.post("/research")
def research():
    """Manual add: Claude researches a company by name (+optional url), scores it."""
    data = request.get_json(force=True)
    name = (data.get("name") or "").strip()
    if not name:
        return jsonify({"error": "name required"}), 400
    from backend.app.services.discovery import research_company
    c = research_company(name, data.get("url", ""))
    db.session.commit()
    return jsonify(c.to_dict(deep=True))


@bp.post("/score")
def score():
    """Re-score all prospects (or given ids) in the background."""
    body = request.get_json(silent=True) or {}
    from backend.app.services.jobs import enqueue
    from backend.app.services.scoring import run_score_job
    job_id = enqueue("score_batch", run_score_job, params={"company_ids": body.get("company_ids")})
    return jsonify({"job_id": job_id}), 202
