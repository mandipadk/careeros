"""Résumé intelligence: ATS match scoring + tailored application packets.

All generation is grounded in the user's real master résumé and must stay
truthful — bullets are reordered / rephrased to mirror the JD's language, never
fabricated. Degrades to deterministic output when no AI key is configured.
"""
import re

import requests

from backend.app.extensions import db
from backend.app.models import (
    ApplicationPacket,
    Company,
    JobPosting,
    Profile,
    ResumeMaster,
)
from backend.app.services import claude


def master_text() -> str:
    rm = db.session.get(ResumeMaster, 1)
    return (rm.raw_text if rm else "") or ""


def _profile():
    return db.session.get(Profile, 1) or Profile()


def _job_context(posting: JobPosting, jd_limit: int = 3500) -> str:
    co = db.session.get(Company, posting.company_id) if posting.company_id else None
    jd = (posting.description or (co.tagline if co else ""))[:jd_limit]
    parts = [
        f"Company: {co.name if co else ''} ({co.domain if co else ''})",
        f"Role: {posting.title}",
        f"Location: {posting.location}",
        f"Description / JD: {jd}",
    ]
    return "\n".join(p for p in parts if p.strip().rsplit(":", 1)[-1].strip())


# ── Match scoring ───────────────────────────────────────────────────────
_WORD_RE = re.compile(r"[A-Za-z][A-Za-z0-9+.#-]{1,}")
_SKILL_HINTS = {
    "python", "javascript", "typescript", "react", "next.js", "node", "go", "rust",
    "java", "c++", "kubernetes", "docker", "aws", "gcp", "postgres", "postgresql",
    "redis", "graphql", "kafka", "spark", "ml", "llm", "pytorch", "distributed",
    "backend", "frontend", "full-stack", "api", "microservices", "ci/cd", "sql",
}


def compute_match(posting: JobPosting) -> dict:
    """Return {match_score, matched[], missing[], summary}. Uses Claude when
    available, else a keyword-overlap heuristic."""
    resume = master_text()
    jd = posting.description or ""
    if claude.available() and jd.strip():
        out = claude.complete_json(
            f"""Score how well this candidate's résumé fits this job, for a new-grad/early-career SWE.

RÉSUMÉ:
{resume[:4000]}

JOB:
{_job_context(posting, jd_limit=2800)}

Return JSON:
{{"match_score": 0-100,
  "matched": ["concrete skills/experiences from the résumé the JD asks for"],
  "missing": ["important JD requirements the résumé does not evidence"],
  "summary": "1-2 sentences: how strong a fit and what to emphasize"}}""",
            max_tokens=700, default={},
        )
        if out:
            return {
                "match_score": int(out.get("match_score", 0) or 0),
                "matched": out.get("matched", [])[:12],
                "missing": out.get("missing", [])[:12],
                "summary": out.get("summary", ""),
            }
    # Heuristic fallback: skill-token overlap.
    jd_tokens = {w.lower() for w in _WORD_RE.findall(jd)}
    res_tokens = {w.lower() for w in _WORD_RE.findall(resume)}
    jd_skills = (jd_tokens & _SKILL_HINTS) or jd_tokens
    matched = sorted((jd_skills & res_tokens))[:12]
    missing = sorted((jd_skills - res_tokens) & _SKILL_HINTS)[:12]
    denom = len(jd_skills & _SKILL_HINTS) or 1
    score = min(95, round(100 * len(set(matched) & _SKILL_HINTS) / denom)) if jd else 50
    return {"match_score": score or 50, "matched": matched, "missing": missing,
            "summary": "Heuristic match (no AI key configured)."}


# ── Application questions (Greenhouse exposes the real ones) ─────────────
def fetch_questions(posting: JobPosting) -> list[str]:
    if posting.ats_kind == "greenhouse" and posting.external_id:
        co = db.session.get(Company, posting.company_id) if posting.company_id else None
        board = ((posting.raw or {}).get("company_board")
                 or (co.domain.split(".")[0] if co and co.domain else ""))
        if board:
            try:
                r = requests.get(
                    f"https://boards-api.greenhouse.io/v1/boards/{board}/jobs/{posting.external_id}?questions=true",
                    timeout=10)
                if r.status_code == 200:
                    qs = [q.get("label", "") for q in r.json().get("questions", [])]
                    # Drop trivial contact/URL/demographic fields — keep only the
                    # substantive free-text questions worth pre-writing answers for.
                    skip = ("first name", "last name", "full name", "email", "phone",
                            "resume", "cv", "cover letter", "location", "website",
                            "linkedin", "github", "portfolio", "url", "how did you hear",
                            "pronoun", "gender", "race", "ethnicity", "veteran",
                            "disability", "hispanic", "sponsorship", "authorized",
                            "legally", "salary", "compensation", "start date")
                    out = [q for q in qs if q and len(q) > 12
                           and not any(s in q.lower() for s in skip)]
                    return out[:6]
            except requests.RequestException:
                pass
    # Generic high-frequency questions otherwise.
    co = db.session.get(Company, posting.company_id) if posting.company_id else None
    name = co.name if co else "this company"
    return [
        f"Why do you want to work at {name}?",
        "What relevant experience makes you a strong fit for this role?",
        "Describe a technical project you're most proud of.",
    ]


def _structured_master() -> dict:
    rm = db.session.get(ResumeMaster, 1)
    return (rm.structured if rm and rm.structured else {}) or {}


def _extra_projects_for(company_id):
    """Ideas the user is actively building for THIS company, foldable into the
    application résumé (they said they can ship a real project in a couple days)."""
    if not company_id:
        return []
    from backend.app.models import Idea
    rows = (db.session.query(Idea)
            .filter(Idea.for_company_id == company_id, Idea.is_added == True).all())  # noqa: E712
    return [{"name": i.name, "resume_bullet": i.resume_bullet or i.description,
             "stack": i.stack or []} for i in rows]


# ── Packet generation ───────────────────────────────────────────────────
def generate_packet(posting: JobPosting, feedback: str = "") -> ApplicationPacket:
    prof = _profile()
    questions = fetch_questions(posting)
    co = db.session.get(Company, posting.company_id) if posting.company_id else None
    master = _structured_master()
    extras = _extra_projects_for(posting.company_id)
    feedback_text = (f"\nUSER FEEDBACK to incorporate (overrides generic instincts): {feedback.strip()}"
                     if feedback and feedback.strip() else "")

    resume_variant, cover_letter, answers = "", "", []
    resume_structured = {}
    model = "fallback"

    if claude.available() and master.get("experiences"):
        model = claude.config.MODEL_CHEAP
        import json as _json
        extras_text = ("\nIN-PROGRESS PROJECTS the candidate is building specifically for this role "
                       "(include the strongest as project entries if they sharpen fit):\n"
                       + _json.dumps(extras)) if extras else ""
        out = claude.complete_json(
            f"""Tailor this candidate's résumé and application for the role below. Be truthful:
reorder, reframe, and tighten REAL content to mirror the job's language; do not invent
experience. Keep it to one page worth of content.

MASTER RÉSUMÉ (structured JSON):
{_json.dumps({k: master.get(k) for k in ('skills', 'experiences', 'projects')})[:6000]}
{extras_text}

CANDIDATE: {prof.name}, {prof.portfolio}, github.com/{prof.github}

JOB:
{_job_context(posting)}

APPLICATION QUESTIONS TO ANSWER:
{chr(10).join(f"- {q}" for q in questions)}
{feedback_text}

Return JSON with this exact shape:
{{"resume": {{
    "skills": [{{"label": "Languages", "items": "comma-separated, ordered most-relevant-first"}}],
    "experiences": [{{"title": "", "org": "", "org_url": "", "dates": "", "location": "",
                      "bullets": ["reworded for this role; wrap key metrics in **double asterisks**"]}}],
    "projects": [{{"name": "", "url": "", "role": "", "bullets": ["..."]}}]
  }},
  "cover_letter": "concise 150-200 word cover letter, specific to the company and role, grounded in real projects, no cliches",
  "answers": [{{"question": "...", "answer": "2-5 sentence answer grounded in the résumé"}}]}}""",
            max_tokens=3600, default={},
        )
        tailored = out.get("resume") if isinstance(out, dict) else None
        if tailored and tailored.get("experiences"):
            resume_structured = {
                "location": master.get("location", ""),
                "education": master.get("education", []),
                "skills": tailored.get("skills") or master.get("skills", []),
                "experiences": tailored.get("experiences", []),
                "projects": tailored.get("projects") or master.get("projects", []),
            }
        cover_letter = out.get("cover_letter", "") if isinstance(out, dict) else ""
        answers = out.get("answers", []) if isinstance(out, dict) else []

    # Structured résumé: tailored if we got one, else the master.
    if not resume_structured:
        resume_structured = master
    # Markdown view (display + reportlab fallback) derived from the structured résumé.
    if resume_structured.get("experiences"):
        from backend.app.services.resume_latex import structured_to_markdown
        resume_variant = structured_to_markdown(resume_structured, prof)
    else:
        resume_variant = master_text()

    if not cover_letter:
        cover_letter = (f"Dear {co.name if co else 'Hiring Team'},\n\n"
                        f"I'm a CS student at USM (4.0 GPA, graduating May 2027) applying for "
                        f"{posting.title}. {prof.summary}\n\nI'd welcome the chance to contribute. "
                        f"My work is at {prof.portfolio} and github.com/{prof.github}.\n\n"
                        f"Best,\n{prof.name}")
    if not answers:
        answers = [{"question": q, "answer": ""} for q in questions]

    packet = db.session.query(ApplicationPacket).filter_by(job_posting_id=posting.id).first()
    if packet is None:
        packet = ApplicationPacket(job_posting_id=posting.id)
        db.session.add(packet)
    packet.resume_variant = resume_variant
    packet.resume_structured = resume_structured
    packet.cover_letter = cover_letter
    packet.answers = answers
    packet.model = model
    db.session.flush()
    return packet
