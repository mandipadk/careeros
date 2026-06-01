"""Company intelligence dossiers via live web research.

Uses Anthropic's server-side web_search tool to gather current facts, then
structures them. Degrades to model-knowledge (no search) on Vertex / no key.
Dossiers feed sharper outreach, scoring, and interview prep.
"""
import json
import re
from datetime import datetime, timezone

from backend.app.extensions import db
from backend.app.models import Company, Dossier, Profile, Project
from backend.app.services import claude


def _profile():
    return db.session.get(Profile, 1) or Profile()


def get_dossier(company: Company):
    return db.session.query(Dossier).filter_by(company_id=company.id).first()


def build_dossier(company: Company) -> Dossier:
    prof = _profile()
    projects = ", ".join(
        f"{p.name} ({', '.join(a.get('label','') for a in (p.angles or []))})"
        for p in db.session.query(Project).filter_by(archived=False).order_by(Project.swe_strength.desc()).limit(6).all()
    )
    known = company.tagline or company.angle or ""
    prompt = f"""Research this specific company and output a JSON intelligence brief for a
software-engineering candidate preparing to reach out and interview.

COMPANY: "{company.name}" — website: {company.url or company.domain}
WHAT WE ALREADY KNOW (anchor on THIS exact company, do not confuse it with similarly-named ones): {known or "(little known)"}

Use web search for CURRENT information if available. If you are not confident about a
fact, leave that field empty rather than guessing.

The candidate's strongest projects: {projects}

Output ONLY a JSON object (no prose) with:
{{
  "summary": "2-3 sentences: what they build and who for, as of today",
  "funding": "latest funding round / stage / investors if known, else empty",
  "recent_news": ["1-4 recent, specific items: launches, raises, hires, press"],
  "tech_stack": ["technologies they use, inferred from job posts / engineering blog / sources"],
  "people": [{{"name": "...", "role": "founder/CTO/eng lead"}}],
  "talking_points": ["2-4 sharp, specific hooks mapping the candidate's projects to what THIS company needs"]
}}"""

    text, sources = claude.complete_with_search(prompt, max_tokens=2200, max_searches=4) if claude.available() else ("", [])
    data = _parse_json(text) or {}

    dossier = get_dossier(company) or Dossier(company_id=company.id)
    dossier.summary = data.get("summary", "") or (company.tagline or "")
    dossier.funding = data.get("funding", "")
    dossier.recent_news = data.get("recent_news", [])[:6]
    dossier.tech_stack = data.get("tech_stack", [])[:20]
    dossier.people = [p for p in data.get("people", []) if isinstance(p, dict)][:8]
    dossier.talking_points = data.get("talking_points", [])[:6]
    dossier.sources = sources[:10]
    dossier.refreshed_at = datetime.now(timezone.utc)
    db.session.add(dossier)
    db.session.flush()
    return dossier


def dossier_brief_text(company: Company) -> str:
    """Compact text form of a cached dossier, for injecting into other prompts."""
    d = get_dossier(company)
    if not d:
        return ""
    bits = [d.summary]
    if d.funding:
        bits.append(f"Funding: {d.funding}")
    if d.recent_news:
        bits.append("Recent: " + "; ".join(d.recent_news[:3]))
    if d.tech_stack:
        bits.append("Stack: " + ", ".join(d.tech_stack[:10]))
    return " | ".join(b for b in bits if b)


def _parse_json(text):
    if not text:
        return None
    fence = re.search(r"```(?:json)?\s*(.*?)```", text, re.DOTALL)
    if fence:
        text = fence.group(1)
    start, end = text.find("{"), text.rfind("}")
    if start != -1 and end > start:
        try:
            return json.loads(text[start:end + 1])
        except json.JSONDecodeError:
            return None
    return None
