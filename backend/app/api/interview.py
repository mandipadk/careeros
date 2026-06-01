"""Interview prep: per-company questions + STAR linkage."""
from flask import Blueprint, jsonify, request

from backend.app.extensions import db
from backend.app.models import Company, InterviewPrep, StarStory

bp = Blueprint("interview", __name__, url_prefix="/api")


@bp.get("/companies/<int:cid>/prep")
def get_prep(cid):
    c = db.session.get(Company, cid)
    if not c:
        return jsonify({"error": "not found"}), 404
    prep = db.session.query(InterviewPrep).filter_by(company_id=cid).first()
    if prep is None:
        prep = _generate(c)
        db.session.commit()
    stars = [s.to_dict() for s in db.session.query(StarStory).all()]
    return jsonify({"prep": prep.to_dict(), "star_stories": stars, "company": c.to_dict()})


@bp.post("/companies/<int:cid>/prep/regenerate")
def regenerate(cid):
    c = db.session.get(Company, cid)
    if not c:
        return jsonify({"error": "not found"}), 404
    prep = db.session.query(InterviewPrep).filter_by(company_id=cid).first()
    if prep:
        db.session.delete(prep)
        db.session.flush()
    prep = _generate(c)
    db.session.commit()
    return jsonify({"prep": prep.to_dict()})


def _generate(company):
    from backend.app.services.emailgen import generate_interview_prep
    return generate_interview_prep(company)


@bp.get("/companies/<int:cid>/questions")
def questions(cid):
    c = db.session.get(Company, cid)
    if not c:
        return jsonify({"error": "not found"}), 404
    from backend.app.services.emailgen import practice_questions
    return jsonify(practice_questions(c))


@bp.post("/companies/<int:cid>/mock")
def mock(cid):
    c = db.session.get(Company, cid)
    if not c:
        return jsonify({"error": "not found"}), 404
    history = (request.get_json(silent=True) or {}).get("history", [])
    from backend.app.services.emailgen import mock_interview_turn
    return jsonify({"message": mock_interview_turn(c, history)})


@bp.post("/companies/<int:cid>/thank-you")
def thank_you(cid):
    c = db.session.get(Company, cid)
    if not c:
        return jsonify({"error": "not found"}), 404
    name = (request.get_json(silent=True) or {}).get("interviewer_name", "")
    from backend.app.services.emailgen import thank_you_note
    return jsonify(thank_you_note(c, name))
