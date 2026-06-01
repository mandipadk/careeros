"""Dynamic Ideas Lab: propose portfolio projects tailored to a specific role.

AI tooling collapses months of project work into days, so these lean ambitious:
projects that would make this candidate the standout applicant for THIS role, and
that complement (not duplicate) their existing work. Each comes with a ready
résumé bullet so it can go straight onto the application once built.
"""
import re

from backend.app.common import slugify
from backend.app.extensions import db
from backend.app.models import Company, Idea, JobPosting, Profile, Project


def _profile():
    return db.session.get(Profile, 1) or Profile()


def _existing_projects_text():
    return ", ".join(p.name for p in db.session.query(Project).filter_by(archived=False).all())


def _unique_slug(base):
    base = slugify(base)[:48] or "idea"
    slug, n = base, 2
    while db.session.query(Idea).filter_by(slug=slug).first():
        slug = f"{base}-{n}"
        n += 1
    return slug


def suggest(company=None, posting=None, n=3, feedback="", avoid=None):
    """Generate + persist tailored project ideas for a company and/or role.

    `feedback` is free-text steering from the user ("more backend, less ML",
    "these feel commoditized, go deeper"). `avoid` is a list of project names not
    to repeat (already suggested or saved), so regeneration yields fresh ideas.
    """
    from backend.app.services import claude

    prof = _profile()
    co = company
    if posting is not None and co is None and posting.company_id:
        co = db.session.get(Company, posting.company_id)

    role_ctx = ""
    if posting is not None:
        role_ctx = f"ROLE: {posting.title}\nJOB DESCRIPTION: {(posting.description or '')[:2500]}\n"
    company_ctx = ""
    if co is not None:
        from backend.app.services.research import dossier_brief_text
        company_ctx = f"COMPANY: {co.name} ({co.url or co.domain}). {co.tagline}\n{dossier_brief_text(co)}\n"

    avoid = list(avoid or [])
    avoid_text = ("\nDo NOT propose any of these again (already suggested or built): "
                  + "; ".join(avoid)) if avoid else ""
    feedback_text = (f"\nIMPORTANT USER FEEDBACK to incorporate (this overrides generic instincts): "
                     f"{feedback.strip()}") if feedback and feedback.strip() else ""

    ideas_data = []
    if claude.available():
        out = claude.complete_json(
            f"""Propose {n} portfolio projects this candidate could build in a few days (AI coding
tools are now standard, so building is fast) that would make them the standout applicant for
the target below.

Calibrate to the PRESENT, not a few years ago. Because AI tooling makes scaffolding trivial,
a project only impresses a senior engineer today if its core is genuinely hard: real systems
depth, novel algorithms, distributed-systems or performance or correctness challenges, or
something at the current frontier of the company's domain. Do NOT suggest things that are now
commoditized or that an AI tool produces in an hour (basic CRUD apps, simple "chat with your
PDF" or RAG wrappers, thin LLM-API wrappers, generic dashboards). Favor depth over breadth.

Each project must map directly to what this company or role values, and must complement, not
duplicate, the candidate's existing work.

CANDIDATE: {prof.name}. {prof.summary}
EXISTING PROJECTS (do not repeat these): {_existing_projects_text()}{avoid_text}

{company_ctx}{role_ctx}{feedback_text}

For each project return:
- name: short, punchy project name
- description: 1 to 2 sentences on what it is and the genuinely hard technical core
- why: 1 sentence on why it makes the candidate stand out for THIS specific role right now
- time_estimate: realistic build time, e.g. "2 days", "3 to 4 days"
- stack: array of key technologies (current, not dated)
- resume_bullet: one polished résumé bullet written as if already built, concrete and
  metric-bearing where natural, wrapping key metrics in **double asterisks**

Return a JSON array of objects with exactly those keys.""",
            max_tokens=1800, default=[], temperature=0.7,
        )
        ideas_data = out if isinstance(out, list) else []

    if not ideas_data:
        return []

    saved = []
    for item in ideas_data[:n]:
        if not isinstance(item, dict) or not item.get("name"):
            continue
        idea = Idea(
            slug=_unique_slug(((co.name + "-") if co else "") + item["name"]),
            name=item["name"], priority="high",
            time_estimate=item.get("time_estimate", "2 to 4 days"),
            description=item.get("description", ""),
            why=item.get("why", ""),
            stack=item.get("stack", []) if isinstance(item.get("stack"), list) else [],
            resume_bullet=item.get("resume_bullet", ""),
            source="suggested",
            for_company_id=co.id if co else None,
            is_added=False,
        )
        db.session.add(idea)
        saved.append(idea)
    db.session.flush()
    return saved


def refine_idea(idea: Idea, feedback: str) -> Idea:
    """Revise a SINGLE existing suggested idea in place per the user's feedback.
    Keeps it the same project; only changes what the feedback asks for."""
    from backend.app.services import claude
    if not (feedback or "").strip() or not claude.available():
        return idea

    co = db.session.get(Company, idea.for_company_id) if idea.for_company_id else None
    company_ctx = ""
    if co is not None:
        from backend.app.services.research import dossier_brief_text
        company_ctx = f"TARGET COMPANY: {co.name}. {co.tagline}\n{dossier_brief_text(co)}\n"

    out = claude.complete_json(
        f"""Revise this single portfolio project per the user's requested changes. Keep it the
SAME project (same core concept, and keep the name unless they ask to change it); change ONLY
what the feedback asks for, and keep it genuinely impressive and buildable in a few days with
current tooling.

CURRENT PROJECT:
name: {idea.name}
description: {idea.description}
why it fits the role: {idea.why}
time_estimate: {idea.time_estimate}
stack: {idea.stack or []}
resume_bullet: {idea.resume_bullet}

{company_ctx}
USER'S REQUESTED CHANGES: {feedback.strip()}

Return JSON with these exact keys, revised to honor the changes:
{{"name": "...", "description": "1-2 sentences", "why": "1 sentence on fit for this role",
  "time_estimate": "e.g. 2 days", "stack": ["..."],
  "resume_bullet": "one polished bullet, metrics wrapped in **double asterisks**"}}""",
        max_tokens=900, default={}, temperature=0.5,
    )
    if isinstance(out, dict) and out:
        idea.name = (out.get("name") or idea.name).strip()
        idea.description = out.get("description", idea.description)
        idea.why = out.get("why", idea.why)
        idea.time_estimate = out.get("time_estimate", idea.time_estimate)
        if isinstance(out.get("stack"), list):
            idea.stack = out["stack"]
        idea.resume_bullet = out.get("resume_bullet", idea.resume_bullet)
        db.session.flush()
    return idea


def idea_to_project(idea: Idea) -> Project:
    """Promote a suggested idea into a real Project so it flows into résumé
    tailoring, scoring, and the Projects page."""
    slug = slugify(idea.name)[:48] or f"idea-{idea.id}"
    base, n = slug, 2
    while db.session.query(Project).filter_by(slug=slug).first():
        slug = f"{base}-{n}"
        n += 1
    bullet = idea.resume_bullet or idea.description
    proj = Project(
        slug=slug, name=idea.name, type="proj", role="Personal Project (in progress)",
        description=idea.description or bullet,
        stack=idea.stack or [], swe_strength=82, is_placeholder=False,
        angles=[{"label": "Built for this role", "hook": bullet, "targets": []}],
    )
    db.session.add(proj)
    idea.is_added = True
    db.session.flush()
    return proj
