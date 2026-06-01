"""Profile, projects, ideas, STAR stories, templates, settings."""
from flask import Blueprint, jsonify, request

from backend import config
from backend.app.common import all_settings, set_setting, slugify
from backend.app.extensions import db
from backend.app.models import (
    Company,
    EmailTemplate,
    Idea,
    JobPosting,
    Profile,
    Project,
    StarStory,
)

bp = Blueprint("profile", __name__, url_prefix="/api")


def _profile():
    p = db.session.get(Profile, 1)
    if p is None:
        p = Profile(id=1)
        db.session.add(p)
        db.session.commit()
    return p


@bp.get("/profile")
def get_profile():
    """Bootstrap payload: profile + projects + ideas + templates + stars."""
    return jsonify({
        "profile": _profile().to_dict(),
        "projects": [p.to_dict() for p in db.session.query(Project).filter_by(archived=False).all()],
        "ideas": [i.to_dict() for i in db.session.query(Idea).all()],
        "templates": [t.to_dict() for t in db.session.query(EmailTemplate).all()],
        "star_stories": [s.to_dict() for s in db.session.query(StarStory).all()],
    })


@bp.put("/profile")
def update_profile():
    p = _profile()
    data = request.get_json(force=True)
    for field in ("name", "email", "github", "portfolio", "linkedin", "role", "summary", "resume_text"):
        if field in data:
            setattr(p, field, data[field])
    db.session.commit()
    return jsonify(p.to_dict())


# ── Projects CRUD ───────────────────────────────────────────────────────
@bp.get("/projects")
def list_projects():
    return jsonify([p.to_dict() for p in db.session.query(Project).all()])


@bp.post("/projects")
def create_project():
    data = request.get_json(force=True)
    slug = data.get("slug") or slugify(data.get("name", ""))
    proj = Project(slug=slug)
    _apply_project(proj, data)
    db.session.add(proj)
    db.session.commit()
    return jsonify(proj.to_dict()), 201


@bp.put("/projects/<int:pid>")
def update_project(pid):
    proj = db.session.get(Project, pid)
    if not proj:
        return jsonify({"error": "not found"}), 404
    _apply_project(proj, request.get_json(force=True))
    db.session.commit()
    return jsonify(proj.to_dict())


@bp.delete("/projects/<int:pid>")
def delete_project(pid):
    proj = db.session.get(Project, pid)
    if proj:
        db.session.delete(proj)
        db.session.commit()
    return jsonify({"ok": True})


def _apply_project(proj, data):
    for field in ("name", "type", "url", "github", "role", "description", "swe_strength", "is_placeholder", "archived"):
        if field in data:
            setattr(proj, field, data[field])
    if "stack" in data:
        proj.stack = data["stack"]
    if "angles" in data:
        proj.angles = data["angles"]


# ── Ideas CRUD ──────────────────────────────────────────────────────────
@bp.get("/ideas")
def list_ideas():
    q = db.session.query(Idea)
    source = request.args.get("source")
    if source == "suggested":
        q = q.filter(Idea.source == "suggested")
    elif source == "curated":
        q = q.filter((Idea.source != "suggested") | (Idea.source.is_(None)))
    return jsonify([i.to_dict() for i in q.order_by(Idea.id).all()])


@bp.post("/ideas/suggest")
def suggest_ideas():
    """Generate role-tailored project ideas for a company and/or opportunity.

    Accepts optional `feedback` to steer the suggestions. Regenerating replaces
    prior unsaved suggestions for the company (saved ones are kept and avoided)."""
    data = request.get_json(silent=True) or {}
    company = db.session.get(Company, data["company_id"]) if data.get("company_id") else None
    posting = db.session.get(JobPosting, data["opportunity_id"]) if data.get("opportunity_id") else None
    if company is None and posting is None:
        return jsonify({"error": "company_id or opportunity_id required"}), 400
    target = company or (db.session.get(Company, posting.company_id) if posting and posting.company_id else None)

    avoid = []
    if target is not None:
        prior = db.session.query(Idea).filter_by(source="suggested", for_company_id=target.id).all()
        avoid = [i.name for i in prior]
        # Clear out unsaved prior suggestions so the list refreshes on regenerate.
        for i in prior:
            if not i.is_added:
                db.session.delete(i)
        db.session.flush()

    from backend.app.services.ideas_gen import suggest
    ideas = suggest(company=company, posting=posting, n=int(data.get("n", 3)),
                    feedback=data.get("feedback", ""), avoid=avoid)
    db.session.commit()
    return jsonify({"ideas": [i.to_dict() for i in ideas]})


@bp.post("/ideas/<int:iid>/refine")
def refine_idea_route(iid):
    """Revise one existing suggested idea in place using the user's feedback."""
    idea = db.session.get(Idea, iid)
    if not idea:
        return jsonify({"error": "not found"}), 404
    feedback = (request.get_json(silent=True) or {}).get("feedback", "")
    if not feedback.strip():
        return jsonify({"error": "feedback required"}), 400
    from backend.app.services.ideas_gen import refine_idea
    refine_idea(idea, feedback)
    db.session.commit()
    return jsonify(idea.to_dict())


@bp.post("/ideas/<int:iid>/save-as-project")
def idea_save_as_project(iid):
    idea = db.session.get(Idea, iid)
    if not idea:
        return jsonify({"error": "not found"}), 404
    from backend.app.services.ideas_gen import idea_to_project
    proj = idea_to_project(idea)
    db.session.commit()
    return jsonify({"project": proj.to_dict(), "idea": idea.to_dict()})


@bp.delete("/ideas/<int:iid>")
def delete_idea(iid):
    idea = db.session.get(Idea, iid)
    if idea:
        db.session.delete(idea)
        db.session.commit()
    return jsonify({"ok": True})


@bp.post("/ideas")
def create_idea():
    data = request.get_json(force=True)
    idea = Idea(slug=data.get("slug") or slugify(data.get("name", "")))
    for f in ("priority", "name", "time_estimate", "description", "why", "is_added"):
        if f in data:
            setattr(idea, f, data[f])
    if "stack" in data:
        idea.stack = data["stack"]
    db.session.add(idea)
    db.session.commit()
    return jsonify(idea.to_dict()), 201


@bp.put("/ideas/<int:iid>")
def update_idea(iid):
    idea = db.session.get(Idea, iid)
    if not idea:
        return jsonify({"error": "not found"}), 404
    data = request.get_json(force=True)
    for f in ("priority", "name", "time_estimate", "description", "why", "is_added"):
        if f in data:
            setattr(idea, f, data[f])
    if "stack" in data:
        idea.stack = data["stack"]
    db.session.commit()
    return jsonify(idea.to_dict())


# ── STAR stories CRUD ───────────────────────────────────────────────────
@bp.get("/star-stories")
def list_stars():
    return jsonify([s.to_dict() for s in db.session.query(StarStory).all()])


@bp.post("/star-stories")
def create_star():
    data = request.get_json(force=True)
    s = StarStory(question=data.get("question", ""), answer=data.get("answer", ""),
                  project_id=data.get("project_id"), tags=data.get("tags", []))
    db.session.add(s)
    db.session.commit()
    return jsonify(s.to_dict()), 201


@bp.put("/star-stories/<int:sid>")
def update_star(sid):
    s = db.session.get(StarStory, sid)
    if not s:
        return jsonify({"error": "not found"}), 404
    data = request.get_json(force=True)
    for f in ("question", "answer", "project_id"):
        if f in data:
            setattr(s, f, data[f])
    if "tags" in data:
        s.tags = data["tags"]
    db.session.commit()
    return jsonify(s.to_dict())


@bp.delete("/star-stories/<int:sid>")
def delete_star(sid):
    s = db.session.get(StarStory, sid)
    if s:
        db.session.delete(s)
        db.session.commit()
    return jsonify({"ok": True})


# ── Templates CRUD ──────────────────────────────────────────────────────
@bp.get("/templates")
def list_templates():
    return jsonify([t.to_dict() for t in db.session.query(EmailTemplate).all()])


@bp.put("/templates/<int:tid>")
def update_template(tid):
    t = db.session.get(EmailTemplate, tid)
    if not t:
        return jsonify({"error": "not found"}), 404
    data = request.get_json(force=True)
    for f in ("name", "when_to_use", "subject_pattern", "body", "is_default"):
        if f in data:
            setattr(t, f, data[f])
    db.session.commit()
    return jsonify(t.to_dict())


# ── Settings & integration status ───────────────────────────────────────
@bp.get("/settings")
def get_settings():
    return jsonify(all_settings())


@bp.put("/settings")
def update_settings():
    data = request.get_json(force=True)
    for k, v in data.items():
        set_setting(k, v)
    db.session.commit()
    return jsonify(all_settings())


@bp.get("/settings/integrations")
def integrations():
    """Booleans + non-secret config (provider, model IDs) — never leak keys."""
    ai_ready = (
        bool(config.VERTEX_PROJECT_ID) if config.AI_PROVIDER == "vertex"
        else bool(config.ANTHROPIC_API_KEY)
    )
    return jsonify({
        "ai_provider": config.AI_PROVIDER,
        "ai_ready": ai_ready,
        "anthropic": ai_ready,  # back-compat key the UI reads
        "vertex_project": config.VERTEX_PROJECT_ID,
        "vertex_region": config.VERTEX_REGION,
        "models": {"cheap": config.MODEL_CHEAP, "smart": config.MODEL_SMART},
        "hunter": bool(config.HUNTER_API_KEY),
        "github": bool(config.GITHUB_TOKEN),
        "gmail": config.GOOGLE_TOKEN_FILE.exists(),
        "gmail_client_configured": config.GOOGLE_CLIENT_SECRET_FILE.exists(),
        "calendar": _calendar_connected(),
    })


def _calendar_connected():
    try:
        from backend.app.services.calendar import has_calendar_scope
        return has_calendar_scope()
    except Exception:
        return False
