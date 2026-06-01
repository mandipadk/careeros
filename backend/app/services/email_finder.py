"""Contact email discovery — ported from the legacy automate.py cascade.

Strategies in order of confidence:
  1. GitHub API     — founder public email from org members
  2. Website scrape — /team /about /contact pages
  3. Email patterns — firstname@domain (+ best-effort SMTP RCPT verification)
  4. Hunter.io      — if HUNTER_API_KEY set
  5. Claude         — knowledge fallback if ANTHROPIC_API_KEY set

SMTP verification being blocked is treated as "unknown, still plausible" — a
pattern guess is never discarded on a failed verify, only down-weighted.
"""
import re
import smtplib
import time

import requests

from backend import config
from backend.app.common import domain_from_url
from backend.app.extensions import db
from backend.app.models import Company, Contact

EMAIL_RE = re.compile(r"\b([A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,})\b")
JUNK = {"noreply", "no-reply", "support", "hello", "info", "contact", "press",
        "team", "jobs", "careers", "help", "privacy", "legal", "security",
        "abuse", "postmaster", "admin", "sales", "marketing", "billing"}


def org_slug_from_url(url: str) -> str:
    domain = domain_from_url(url)
    return re.sub(r"\.[a-z]{2,}$", "", domain)


# ── Strategies ──────────────────────────────────────────────────────────
def try_github(company):
    domain = domain_from_url(company.url)
    slug = org_slug_from_url(company.url)
    candidates = [slug, slug.replace("-", ""), company.name.lower().replace(" ", "")]
    headers = {"Accept": "application/vnd.github+json", "User-Agent": "career-os-bot"}
    if config.GITHUB_TOKEN:
        headers["Authorization"] = f"Bearer {config.GITHUB_TOKEN}"

    for cand in candidates:
        try:
            r = requests.get(f"https://api.github.com/orgs/{cand}/members?role=owner&per_page=5",
                             headers=headers, timeout=8)
            if r.status_code == 200:
                for member in r.json()[:3]:
                    time.sleep(0.3)
                    pr = requests.get(f"https://api.github.com/users/{member['login']}",
                                      headers=headers, timeout=8)
                    if pr.status_code == 200:
                        email = (pr.json() or {}).get("email") or ""
                        if "@" in email:
                            name = pr.json().get("name") or member["login"]
                            return email, f"GitHub org member: {name} (@{member['login']})", 0.92, name
            time.sleep(0.3)
            r = requests.get(f"https://api.github.com/users/{cand}", headers=headers, timeout=8)
            if r.status_code == 200:
                email = (r.json() or {}).get("email") or ""
                if "@" in email:
                    return email, f"GitHub user @{cand}", 0.85, r.json().get("name", "")
        except requests.RequestException:
            continue
        time.sleep(0.3)
    return None


def try_website_scrape(company):
    domain = domain_from_url(company.url)
    base = f"https://{domain}"
    pages = ["", "/team", "/about", "/about-us", "/company", "/contact", "/founders", "/people"]
    found = []
    for path in pages:
        try:
            r = requests.get(base + path, timeout=8, allow_redirects=True,
                             headers={"User-Agent": "Mozilla/5.0 (compatible; career-research/1.0)"})
            if r.status_code != 200:
                continue
            for email in EMAIL_RE.findall(r.text):
                local, _, dom = email.partition("@")
                local, dom = local.lower(), dom.lower()
                if local in JUNK:
                    continue
                if dom == domain:
                    found.append((email, path or "/", 0.75))
                elif "." in dom:
                    found.append((email, path or "/", 0.50))
        except requests.RequestException:
            continue
        time.sleep(0.4)
    if found:
        found.sort(key=lambda x: -x[2])
        email, page, conf = found[0]
        return email, f"website scrape ({page})", conf, ""
    return None


def verify_email_smtp(email, timeout=6):
    """RCPT-TO probe. True/False/None(unknown)."""
    domain = email.split("@")[1]
    mx = domain
    try:
        import dns.resolver
        recs = dns.resolver.resolve(domain, "MX")
        mx = str(sorted(recs, key=lambda r: r.preference)[0].exchange)
    except Exception:
        pass
    try:
        smtp = smtplib.SMTP(timeout=timeout)
        smtp.connect(mx, 25)
        smtp.ehlo("mail.example.com")
        smtp.mail("verify@career-os.local")
        code, _ = smtp.rcpt(email)
        smtp.quit()
        return code == 250
    except Exception:
        return None


def try_email_patterns(company):
    domain = domain_from_url(company.url)
    pc = company.primary_contact()
    contact_name = (pc.name if pc else "") or ""
    if contact_name.strip():
        parts = contact_name.lower().split()
        first = parts[0]
        last = parts[-1] if len(parts) > 1 else ""
        if last:
            patterns = [(f"{first}@{domain}", 0.55), (f"{first}.{last}@{domain}", 0.50),
                        (f"{first[0]}{last}@{domain}", 0.45)]
        else:
            patterns = [(f"{first}@{domain}", 0.40)]
        for email, conf in patterns:
            verified = verify_email_smtp(email)
            if verified is True:
                return email, "pattern match + SMTP verified", min(conf + 0.25, 0.95), contact_name
            if verified is None:  # blocked = plausible
                return email, "common pattern (unverified — SMTP blocked)", conf, contact_name
        return None
    return f"founder@{domain}", "generic guess (find real name first)", 0.20, ""


def try_hunter(company):
    if not config.HUNTER_API_KEY:
        return None
    domain = domain_from_url(company.url)
    try:
        r = requests.get("https://api.hunter.io/v2/domain-search",
                         params={"domain": domain, "api_key": config.HUNTER_API_KEY,
                                 "type": "personal", "limit": 10}, timeout=10)
        if r.status_code != 200:
            return None
        emails = r.json().get("data", {}).get("emails", [])
        for kw in ("founder", "co-founder", "cto", "chief", "head", "vp", "director"):
            for e in emails:
                if kw in (e.get("position") or "").lower():
                    name = " ".join(filter(None, [e.get("first_name"), e.get("last_name")]))
                    return e["value"], f"Hunter.io ({e.get('position', '?')})", e.get("confidence", 50) / 100, name
        if emails:
            e = emails[0]
            return e["value"], f"Hunter.io ({e.get('position', '?')})", e.get("confidence", 50) / 100, ""
    except requests.RequestException:
        return None
    return None


def try_claude_research(company):
    from backend.app.services import claude
    if not claude.available():
        return None
    try:
        text = claude.complete(
            f"What is the email address of the founder or CTO of the startup "
            f"'{company.name}' at {company.url}? If you know it with high confidence, "
            f"output ONLY the email address. Otherwise output exactly: UNKNOWN",
            max_tokens=120, temperature=0,
        )
        if "@" in text and "UNKNOWN" not in text.upper():
            m = EMAIL_RE.search(text)
            if m:
                return m.group(0), "Claude knowledge", 0.55, ""
    except Exception:
        return None
    return None


STRATEGIES = [
    ("GitHub API", try_github),
    ("Website scrape", try_website_scrape),
    ("Email patterns", try_email_patterns),
    ("Hunter.io", try_hunter),
    ("Claude", try_claude_research),
]


def discover_for_company(company: Company) -> dict:
    """Run the cascade, persist the best result onto the primary contact."""
    pc = company.primary_contact()
    if pc is None:
        pc = Contact(company_id=company.id, is_primary=True, title="Founder")
        db.session.add(pc)
        db.session.flush()

    for strat_name, fn in STRATEGIES:
        try:
            res = fn(company)
        except Exception:
            res = None
        if not res:
            continue
        email, detail, confidence, name = res
        pc.email = email
        pc.email_confidence = round(float(confidence), 2)
        pc.email_source = strat_name
        pc.email_source_detail = detail
        pc.email_status = "found"
        if name and not pc.name:
            pc.name = name
        db.session.flush()
        return {"status": "found", "email": email, "confidence": pc.email_confidence,
                "source": strat_name, "source_detail": detail}

    pc.email_status = "manual_needed"
    db.session.flush()
    domain = domain_from_url(company.url)
    return {
        "status": "manual_needed",
        "manual": [
            f"Try hunter.io/email-finder for {domain}",
            f"Search LinkedIn: '{company.name} {pc.title or 'founder'}'",
            f"Try firstname@{domain}",
            f"Check github.com/{org_slug_from_url(company.url)}",
        ],
    }


def run_batch_job(handle, company_ids=None):
    """Background batch discovery for companies missing an email."""
    if company_ids:
        companies = db.session.query(Company).filter(Company.id.in_(company_ids)).all()
    else:
        companies = db.session.query(Company).filter_by(archived=False).all()
        companies = [c for c in companies if not (c.primary_contact() and c.primary_contact().email)]

    handle.start(total=len(companies))
    found = 0
    for i, co in enumerate(companies, 1):
        handle.step(processed=i - 1, msg=f"Searching {co.name}…")
        res = discover_for_company(co)
        db.session.commit()
        if res["status"] == "found":
            found += 1
        handle.step(processed=i)
    handle.finish({"searched": len(companies), "found": found})
