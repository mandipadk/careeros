"""Opportunities (role-level apply workflow) + résumé master endpoints."""
from datetime import datetime, timezone

import re

from flask import Blueprint, Response, jsonify, request

from backend.app.common import log_event
from backend.app.extensions import db
from backend.app.models import ApplicationPacket, Company, JobPosting, ResumeMaster, Profile

bp = Blueprint("opportunities", __name__, url_prefix="/api")

APPLY_STATUSES = ["new", "matched", "packet_ready", "applied", "screen", "onsite", "offer", "closed", "dismissed"]
# Roles you can actually apply to (clean title + apply URL + JD). HN/YC leads
# stay in the company Discover/outreach flow, not the apply surface.
ATS_KINDS = ["greenhouse", "lever", "ashby"]


# ── Résumé master ───────────────────────────────────────────────────────
def _resume():
    rm = db.session.get(ResumeMaster, 1)
    if rm is None:
        rm = ResumeMaster(id=1, raw_text="")
        db.session.add(rm)
        db.session.commit()
    return rm


@bp.get("/resume")
def get_resume():
    return jsonify(_resume().to_dict())


@bp.put("/resume")
def update_resume():
    rm = _resume()
    data = request.get_json(force=True)
    if "raw_text" in data:
        rm.raw_text = data["raw_text"]
    if "structured" in data:
        rm.structured = data["structured"]
    db.session.commit()
    return jsonify(rm.to_dict())


def _pdf_response(pdf_bytes, filename):
    return Response(pdf_bytes, mimetype="application/pdf",
                    headers={"Content-Disposition": f'inline; filename="{filename}"'})


def _render_resume_pdf(structured, markdown, title):
    """Prefer the polished LaTeX template; fall back to reportlab if LaTeX is
    unavailable or the compile fails."""
    from backend.app.services import resume_latex
    prof = db.session.get(Profile, 1) or Profile()
    if structured and structured.get("experiences") and resume_latex.available():
        try:
            return resume_latex.render_pdf(structured, prof)
        except Exception:
            pass
    from backend.app.services.resume_pdf import render_markdown_pdf
    return render_markdown_pdf(markdown or "", title=title)


def _safe(name):
    return re.sub(r"[^A-Za-z0-9_-]+", "_", name or "resume").strip("_") or "resume"


@bp.get("/resume.pdf")
def resume_pdf():
    prof = db.session.get(Profile, 1)
    rm = _resume()
    base = _safe((prof.name if prof else "resume").replace(" ", "_"))
    pdf = _render_resume_pdf(rm.structured or {}, rm.raw_text, "Résumé")
    return _pdf_response(pdf, f"{base}_resume.pdf")


@bp.get("/opportunities/<int:jid>/resume.pdf")
def opportunity_resume_pdf(jid):
    j = db.session.get(JobPosting, jid)
    if not j:
        return jsonify({"error": "not found"}), 404
    packet = db.session.query(ApplicationPacket).filter_by(job_posting_id=jid).first()
    rm = _resume()
    structured = (packet.resume_structured if packet and packet.resume_structured else rm.structured) or {}
    markdown = (packet.resume_variant if packet and packet.resume_variant else rm.raw_text)
    co = db.session.get(Company, j.company_id) if j.company_id else None
    fname = _safe(f"{(co.name if co else 'resume')}_{j.title}")[:60] + ".pdf"
    return _pdf_response(_render_resume_pdf(structured, markdown, f"Résumé: {j.title}"), fname)


# ── Opportunities ───────────────────────────────────────────────────────
@bp.get("/opportunities")
def list_opportunities():
    status = request.args.get("status")
    min_match = request.args.get("min_match", type=int)
    q = (db.session.query(JobPosting)
         .filter(JobPosting.status != "dismissed", JobPosting.ats_kind.in_(ATS_KINDS)))
    if status:
        q = q.filter(JobPosting.status == status)
    if min_match is not None:
        q = q.filter(JobPosting.match_score >= min_match)
    rows = q.all()
    # Rank: scored first (desc), then unscored, newest first.
    rows.sort(key=lambda j: (j.match_score is None, -(j.match_score or 0), -j.id))
    return jsonify([j.to_dict(with_company=True) for j in rows])


@bp.get("/opportunities/<int:jid>")
def get_opportunity(jid):
    j = db.session.get(JobPosting, jid)
    if not j:
        return jsonify({"error": "not found"}), 404
    packet = db.session.query(ApplicationPacket).filter_by(job_posting_id=jid).first()
    return jsonify({"opportunity": j.to_dict(with_company=True),
                    "packet": packet.to_dict() if packet else None})


@bp.post("/opportunities/<int:jid>/match")
def match_opportunity(jid):
    j = db.session.get(JobPosting, jid)
    if not j:
        return jsonify({"error": "not found"}), 404
    from backend.app.services.resume import compute_match
    report = compute_match(j)
    j.match_score = report["match_score"]
    j.match_report = report
    if j.status == "new":
        j.status = "matched"
    db.session.commit()
    return jsonify(j.to_dict(with_company=True))


@bp.post("/opportunities/<int:jid>/prepare")
def prepare_opportunity(jid):
    j = db.session.get(JobPosting, jid)
    if not j:
        return jsonify({"error": "not found"}), 404
    feedback = (request.get_json(silent=True) or {}).get("feedback", "")
    from backend.app.services.resume import compute_match, generate_packet
    if j.match_score is None:  # ensure a match report exists too
        report = compute_match(j)
        j.match_score = report["match_score"]
        j.match_report = report
    packet = generate_packet(j, feedback=feedback)
    if j.status in ("new", "matched"):
        j.status = "packet_ready"
    db.session.commit()
    return jsonify({"opportunity": j.to_dict(with_company=True), "packet": packet.to_dict()})


@bp.put("/opportunities/<int:jid>/packet")
def update_packet(jid):
    packet = db.session.query(ApplicationPacket).filter_by(job_posting_id=jid).first()
    if not packet:
        return jsonify({"error": "no packet"}), 404
    data = request.get_json(force=True)
    from backend.app.textutil import sanitize, sanitize_obj
    for f in ("resume_variant", "cover_letter"):
        if f in data:
            setattr(packet, f, sanitize(data[f]))
    if "answers" in data:
        packet.answers = sanitize_obj(data["answers"])
    db.session.commit()
    return jsonify(packet.to_dict())


@bp.patch("/opportunities/<int:jid>/status")
def patch_opportunity_status(jid):
    j = db.session.get(JobPosting, jid)
    if not j:
        return jsonify({"error": "not found"}), 404
    status = request.get_json(force=True).get("status")
    if status not in APPLY_STATUSES:
        return jsonify({"error": f"invalid status {status!r}"}), 400
    j.status = status
    if status == "applied" and not j.applied_at:
        j.applied_at = datetime.now(timezone.utc)
        log_event("applied", company_id=j.company_id, role=j.title)
    db.session.commit()
    return jsonify(j.to_dict(with_company=True))


@bp.post("/opportunities/<int:jid>/apply")
def mark_applied(jid):
    """Log that the user applied (frontend opens the real apply URL)."""
    j = db.session.get(JobPosting, jid)
    if not j:
        return jsonify({"error": "not found"}), 404
    j.status = "applied"
    j.applied_at = datetime.now(timezone.utc)
    log_event("applied", company_id=j.company_id, role=j.title)
    db.session.commit()
    return jsonify(j.to_dict(with_company=True))


@bp.get("/opportunities/stats")
def opportunity_stats():
    from sqlalchemy import func
    rows = (db.session.query(JobPosting.status, func.count(JobPosting.id))
            .filter(JobPosting.status != "dismissed", JobPosting.ats_kind.in_(ATS_KINDS))
            .group_by(JobPosting.status).all())
    counts = {s: c for s, c in rows}
    total = sum(counts.values())
    return jsonify({"total": total, "by_status": counts,
                    "applied": counts.get("applied", 0) + counts.get("screen", 0)
                    + counts.get("onsite", 0) + counts.get("offer", 0)})
