"""Relevance scoring: rank prospects against the profile + project angles."""
from backend.app.extensions import db
from backend.app.models import Company, Project, Profile
from backend.app.services import claude


def _profile():
    return db.session.get(Profile, 1) or Profile()


def _projects_blob():
    lines = []
    for p in db.session.query(Project).filter_by(archived=False).all():
        angle_labels = ", ".join(a.get("label", "") for a in (p.angles or []))
        lines.append(f"- {p.slug}: {p.name} (SWE strength {p.swe_strength}). Angles: {angle_labels}. {p.description[:160]}")
    return "\n".join(lines)


def score_companies(companies, handle=None):
    """Score a list of Company rows in batches; persist fit fields. Returns count."""
    if not claude.available():
        # Heuristic fallback: neutral score, pick strongest project.
        strongest = (db.session.query(Project).filter_by(archived=False)
                     .order_by(Project.swe_strength.desc()).first())
        for c in companies:
            if c.fit_score is None:
                c.fit_score = 50
                c.fit_reasoning = "Scored heuristically (no AI key configured)."
                if strongest and not c.matched_project_id:
                    c.matched_project_id = strongest.id
        db.session.commit()
        return len(companies)

    prof = _profile()
    projects_blob = _projects_blob()
    slug_to_id = {p.slug: p.id for p in db.session.query(Project).all()}
    scored = 0
    batch_size = 8

    for start in range(0, len(companies), batch_size):
        batch = companies[start:start + batch_size]
        if handle:
            handle.step(processed=start, msg=f"Scoring {start + 1}–{start + len(batch)} of {len(companies)}…")
        prospects = "\n".join(
            f'{i}. id={c.id} | {c.name} ({c.url}) — {c.tagline or c.notes or ""}'
            for i, c in enumerate(batch)
        )
        prompt = f"""Score how well each startup fits this candidate's background for a SWE internship.

CANDIDATE: {prof.name}, {prof.role}. Target: Software Engineer roles at startups (data roles OK; NOT framed as AI/ML engineer).
SUMMARY: {prof.summary}

CANDIDATE PROJECTS (pick the single best-matching one per company):
{projects_blob}

STARTUPS:
{prospects}

For each startup return an object:
{{"id": <id>, "fit_score": 0-100, "matched_project_slug": "<slug>",
  "matched_angle_label": "<angle label from that project>",
  "angle": "<short 'Project → their area' phrase>",
  "reasoning": "<1-2 sentence justification>",
  "suggested_subject_hint": "<email subject idea>"}}
Return a JSON array only."""
        try:
            results = claude.complete_json(prompt, max_tokens=2000, default=[])
        except Exception:
            results = []
        by_id = {r.get("id"): r for r in results if isinstance(r, dict)}
        for c in batch:
            r = by_id.get(c.id)
            if not r:
                continue
            c.fit_score = int(r.get("fit_score", 0) or 0)
            c.fit_reasoning = r.get("reasoning", "")
            c.angle = r.get("angle", c.angle)
            c.matched_angle_label = r.get("matched_angle_label", "")
            c.suggested_subject_hint = r.get("suggested_subject_hint", "")
            c.matched_project_id = slug_to_id.get(r.get("matched_project_slug"), c.matched_project_id)
            scored += 1
        db.session.commit()

    return scored


def run_score_job(handle, company_ids=None):
    if company_ids:
        companies = db.session.query(Company).filter(Company.id.in_(company_ids)).all()
    else:
        companies = db.session.query(Company).filter_by(status="prospect", archived=False).all()
    handle.start(total=len(companies))
    n = score_companies(companies, handle=handle)
    handle.finish({"scored": n})
