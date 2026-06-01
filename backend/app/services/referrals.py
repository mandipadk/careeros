"""Referral / warm-path engine — find people at a target company and draft
referral-request messages. Referrals are the highest-conversion channel.

People sources (most reliable first): GitHub org members (real handles, often
names/emails), then Claude's knowledge of founders / eng leaders. Found people
become non-primary Contacts tagged with relationship + channel.
"""
import time

import requests

from backend import config
from backend.app.common import domain_from_url
from backend.app.extensions import db
from backend.app.models import Company, Contact, Profile
from backend.app.services import claude
from backend.app.services.email_finder import org_slug_from_url


def _gh_headers():
    h = {"Accept": "application/vnd.github+json", "User-Agent": "career-os-bot"}
    if config.GITHUB_TOKEN:
        h["Authorization"] = f"Bearer {config.GITHUB_TOKEN}"
    return h


def _github_people(company, limit=8):
    out = []
    slug = org_slug_from_url(company.url)
    for cand in [slug, slug.replace("-", ""), company.name.lower().replace(" ", "")]:
        try:
            r = requests.get(f"https://api.github.com/orgs/{cand}/members?per_page={limit}",
                             headers=_gh_headers(), timeout=8)
        except requests.RequestException:
            continue
        if r.status_code != 200:
            continue
        for m in r.json()[:limit]:
            time.sleep(0.25)
            try:
                pr = requests.get(f"https://api.github.com/users/{m['login']}", headers=_gh_headers(), timeout=8)
                p = pr.json() if pr.status_code == 200 else {}
            except requests.RequestException:
                p = {}
            out.append({
                "name": p.get("name") or m["login"],
                "title": (p.get("bio") or "")[:60] or "Engineer",
                "email": p.get("email") or "",
                "channel": "github",
                "source_url": p.get("html_url") or f"https://github.com/{m['login']}",
                "relationship": "employee",
            })
        if out:
            break
    return out


def _claude_people(company, limit=4):
    if not claude.available():
        return []
    out = claude.complete_json(
        f"""List up to {limit} known founders or engineering leaders at "{company.name}"
({company.url or company.domain}) — people a candidate could realistically ask for a
referral. Anchor on this exact company: {company.tagline or company.angle}.
Return JSON array of {{"name": "...", "title": "founder/CTO/eng manager"}}. Empty array if unsure.""",
        max_tokens=400, default=[],
    )
    people = []
    for p in (out if isinstance(out, list) else []):
        if isinstance(p, dict) and p.get("name"):
            people.append({"name": p["name"], "title": p.get("title", "Founder"),
                           "email": "", "channel": "linkedin",
                           "source_url": "", "relationship": "founder"})
    return people


def find_people(company: Company) -> list:
    """Find + persist people at the company as non-primary contacts. Returns them."""
    found = _github_people(company)
    if len(found) < 3:
        found += _claude_people(company)

    existing = {(c.name or "").lower() for c in company.contacts}
    saved = []
    for p in found:
        key = (p["name"] or "").lower()
        if not key or key in existing:
            continue
        existing.add(key)
        c = Contact(
            company_id=company.id, name=p["name"], title=p["title"], email=p.get("email", ""),
            is_primary=False, relationship=p["relationship"], channel=p["channel"],
            source_url=p.get("source_url", ""),
            email_status="found" if p.get("email") else "",
            email_source="referral_finder" if p.get("email") else "",
        )
        db.session.add(c)
        saved.append(c)
    db.session.flush()
    return saved + [c for c in company.contacts if not c.is_primary and c not in saved]


def draft_referral_ask(company: Company, contact: Contact) -> dict:
    prof = db.session.get(Profile, 1) or Profile()
    first = (contact.name.split()[0] if contact.name else "there")
    alum = contact.relationship == "alumni"
    if claude.available():
        from backend.app.services.research import dossier_brief_text
        dossier = dossier_brief_text(company)
        out = claude.complete_json(
            f"""Write a warm, specific referral-request message for a SWE internship.

SENDER: {prof.name}, CS student at USM (4.0 GPA). {prof.summary}
TARGET: {contact.name} ({contact.title}) at {company.name}. Channel: {contact.channel}.
{('They are a fellow USM alum — open with that shared connection.' if alum else '')}
{('Company research: ' + dossier) if dossier else ('Company: ' + (company.tagline or ''))}

Rules: short (4-6 sentences), make it trivially easy to forward or say yes, one specific
reason you're a fit, end with a low-friction ask (would they be open to referring you / a quick chat).
Return JSON: {{"subject": "...", "message": "..."}}.""",
            max_tokens=500, default={})
        if out.get("message"):
            return {"subject": out.get("subject", f"Referral for {company.name}?"), "message": out["message"].strip()}
    return {
        "subject": f"Quick referral ask — {company.name}",
        "message": (f"Hi {first}, I'm Mandip, a CS student at USM. I've been building in "
                    f"{company.name}'s space and would love to apply. Would you be open to "
                    f"referring me or pointing me to the right person? Happy to send a one-line blurb "
                    f"that's easy to forward."),
    }
