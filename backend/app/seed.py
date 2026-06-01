"""Database init + seed loader.

  python -m backend.app.seed --init    create tables (and WAL)
  python -m backend.app.seed --seed    load data/seed/*.json (idempotent upsert)
"""
import json
import sys

from backend import config
from backend.app import create_app
from backend.app.common import domain_from_url
from backend.app.extensions import db
from backend.app.textutil import sanitize, sanitize_obj
from backend.app.models import (
    Company,
    Contact,
    DiscoverySource,
    EmailDraft,
    EmailTemplate,
    Idea,
    Profile,
    Project,
    ResumeMaster,
    StarStory,
)


def _load(name):
    path = config.SEED_DIR / name
    if not path.exists():
        print(f"  (skip) {name} not found")
        return None
    # Strip em/en dashes from all seed text so no outward content carries them.
    return sanitize_obj(json.loads(path.read_text(encoding="utf-8")))


def init_db():
    app = create_app(start_scheduler=False)
    with app.app_context():
        db.create_all()
    print(f"✓ Database ready at {config.DB_PATH}")


def seed_db():
    app = create_app(start_scheduler=False)
    with app.app_context():
        _seed_profile()
        _seed_projects()
        _seed_templates()
        _seed_ideas()
        _seed_star_stories()
        _seed_companies()
        _seed_sources()
        _seed_resume()
        db.session.commit()
    print("✓ Seed complete")


def _seed_profile():
    data = _load("profile.json")
    if not data:
        return
    p = db.session.get(Profile, 1) or Profile(id=1)
    for k, v in data.items():
        setattr(p, k, v)
    db.session.add(p)
    print("  · profile")


def _seed_projects():
    data = _load("projects.json") or []
    for item in data:
        proj = db.session.query(Project).filter_by(slug=item["slug"]).first() or Project(slug=item["slug"])
        for k, v in item.items():
            setattr(proj, k, v)
        db.session.add(proj)
    print(f"  · {len(data)} projects")


def _seed_templates():
    data = _load("templates.json") or []
    for item in data:
        tpl = db.session.query(EmailTemplate).filter_by(name=item["name"]).first() or EmailTemplate(name=item["name"])
        for k, v in item.items():
            setattr(tpl, k, v)
        db.session.add(tpl)
    print(f"  · {len(data)} templates")


def _seed_ideas():
    data = _load("ideas.json") or []
    for item in data:
        idea = db.session.query(Idea).filter_by(slug=item["slug"]).first() or Idea(slug=item["slug"])
        for k, v in item.items():
            setattr(idea, k, v)
        idea.source = "curated"
        db.session.add(idea)
    print(f"  · {len(data)} ideas")


def _seed_star_stories():
    data = _load("star_stories.json") or []
    # Map project_slug -> id for linking.
    slug_to_id = {p.slug: p.id for p in db.session.query(Project).all()}
    # Replace whole set deterministically (questions are the natural key).
    for item in data:
        q = item["question"]
        story = db.session.query(StarStory).filter_by(question=q).first() or StarStory(question=q)
        story.answer = item.get("answer", "")
        story.tags = item.get("tags", [])
        story.project_id = slug_to_id.get(item.get("project_slug"))
        db.session.add(story)
    print(f"  · {len(data)} STAR stories")


def _seed_companies():
    data = _load("companies.json") or []
    slug_to_proj = {p.slug: p.id for p in db.session.query(Project).all()}
    default_tpl = db.session.query(EmailTemplate).filter_by(is_default=True).first()
    for item in data:
        co = db.session.query(Company).filter_by(slug=item["slug"]).first() or Company(slug=item["slug"])
        co.name = item["name"]
        co.url = item.get("url", "")
        co.domain = domain_from_url(item.get("url", ""))
        co.batch = item.get("batch", "")
        co.tagline = item.get("tagline", "")
        co.angle = item.get("angle", "")
        co.notes = item.get("notes", "")
        co.status = item.get("status", "not_contacted")
        co.matched_project_id = slug_to_proj.get(item.get("matched_project_slug"))
        co.matched_angle_label = item.get("matched_angle_label", "")
        db.session.add(co)
        db.session.flush()  # need co.id

        # Primary contact
        contact_data = item.get("contact") or {}
        contact = next((c for c in co.contacts if c.is_primary), None)
        if contact is None:
            contact = Contact(company_id=co.id, is_primary=True)
        contact.name = contact_data.get("name", "")
        contact.title = contact_data.get("title", "")
        contact.email = contact_data.get("email", "")
        db.session.add(contact)
        db.session.flush()

        # Pre-written draft, if present
        draft_body = item.get("email_draft")
        if draft_body:
            existing = db.session.query(EmailDraft).filter_by(company_id=co.id, kind="cold").first()
            draft = existing or EmailDraft(company_id=co.id, kind="cold")
            draft.contact_id = contact.id
            draft.template_id = default_tpl.id if default_tpl else None
            draft.body = draft_body
            # Subject from first line heuristic / angle
            draft.subject = item.get("angle", "") or f"{co.name}: software engineering internship"
            draft.status = "draft"
            draft.model = "seed"
            db.session.add(draft)
    print(f"  · {len(data)} companies")


def _seed_resume():
    path = config.SEED_DIR / "resume.md"
    if not path.exists():
        return
    rm = db.session.get(ResumeMaster, 1) or ResumeMaster(id=1)
    if not rm.raw_text:  # don't clobber an edited résumé on reseed
        rm.raw_text = sanitize(path.read_text(encoding="utf-8"))
    # Structured résumé (drives the LaTeX template + tailoring).
    structured = _load("resume_structured.json")
    if structured and not (rm.structured or {}).get("experiences"):
        rm.structured = structured
    db.session.add(rm)
    print("  · résumé master")


def _seed_sources():
    data = _load("sources.json") or []
    for item in data:
        # Match by kind so a re-seed updates configs without duplicating.
        src = db.session.query(DiscoverySource).filter_by(kind=item["kind"]).first()
        if src is None:
            src = DiscoverySource(kind=item["kind"], enabled=item.get("enabled", True))
            db.session.add(src)
        src.label = item["label"]
        src.config = item.get("config", {})
        # Preserve the user's enable/disable toggle for existing sources.
    print(f"  · {len(data)} discovery sources")


if __name__ == "__main__":
    args = set(sys.argv[1:])
    if "--init" in args:
        init_db()
    if "--seed" in args:
        seed_db()
    if not args:
        print("usage: python -m backend.app.seed [--init] [--seed]")
