"""AI generation: cold emails, follow-ups, reply options, interview prep.

All generation respects the cold-email rules from the legacy templates:
60-90 words, fill every [BRACKET], never open with "I", one project, one ask.
"""
from backend.app.extensions import db
from backend.app.models import (
    Company,
    EmailDraft,
    EmailTemplate,
    InterviewPrep,
    Profile,
    Project,
    StarStory,
)
from backend.app.services import claude

RULES = (
    "Rules: 60-90 words. Fill in every detail; never leave a [BRACKET] placeholder. "
    "Never open the first sentence with the word 'I'. Lead with what was built or a "
    "specific, genuine observation about the company. Mention exactly one project. End "
    "with one low-friction ask (a 15-minute chat). Plain text, no markdown. Never use "
    "em dashes or en dashes; use a comma, semicolon, or colon. Sign off with the "
    "sender's name on one line, then 'portfolio, github.com/handle' on the next."
)


def _profile():
    return db.session.get(Profile, 1) or Profile()


def _matched_project(company):
    if company.matched_project_id:
        p = db.session.get(Project, company.matched_project_id)
        if p:
            return p
    # Fall back to the strongest project.
    return (db.session.query(Project).filter_by(archived=False)
            .order_by(Project.swe_strength.desc()).first())


def _angle_hook(company, project):
    if not project or not project.angles:
        return ""
    label = company.matched_angle_label
    for a in project.angles:
        if a.get("label") == label:
            return a.get("hook", "")
    return project.angles[0].get("hook", "")


def _fallback_subject(company):
    return company.suggested_subject_hint or company.angle or f"{company.name}: software engineering internship"


def generate_cold_email(company, template_id=None, contact_id=None, personalization=None, kind="cold", feedback=None):
    prof = _profile()
    project = _matched_project(company)
    hook = _angle_hook(company, project)
    tpl = (db.session.get(EmailTemplate, template_id) if template_id
           else db.session.query(EmailTemplate).filter_by(is_default=True).first())
    pc = company.primary_contact()
    contact_id = contact_id or (pc.id if pc else None)
    contact_name = (pc.name if pc else "") or ""
    contact_title = (pc.title if pc else "") or "Founder"
    personalization = personalization if personalization is not None else (company.personalization or "")

    subject = _fallback_subject(company)
    body = None

    if claude.available():
        from backend.app.services.research import dossier_brief_text
        dossier = dossier_brief_text(company)
        prompt = f"""Write a cold outreach email for a software-engineering internship.

SENDER: {prof.name} — {prof.role}. Portfolio: {prof.portfolio}. GitHub: {prof.github}.
SENDER SUMMARY: {prof.summary}

PROJECT TO LEAD WITH: {project.name if project else 'N/A'}
PROJECT HOOK (use this as the factual basis, tighten it): {hook}

COMPANY: {company.name} ({company.url})
WHAT THEY DO: {company.tagline}
{("LIVE RESEARCH (weave in one specific, current detail if relevant): " + dossier) if dossier else ""}
ANGLE (connect the project to them): {company.angle}
RECIPIENT: {contact_name or 'the founder'} ({contact_title})
EXTRA PERSONALIZATION (weave in if present): {personalization or 'none'}

TEMPLATE TO FOLLOW (structure/voice, not verbatim):
{tpl.body if tpl else ''}
{(chr(10) + "USER FEEDBACK to incorporate (overrides generic instincts): " + feedback.strip()) if feedback and feedback.strip() else ""}

{RULES}

Return JSON: {{"subject": "...", "body": "..."}}. The subject should be specific and
make the reader think the sender knows the space, pattern: "<what was built> -> <their area>"."""
        try:
            out = claude.complete_json(prompt, max_tokens=700,
                                       default={"subject": subject, "body": ""})
            subject = (out.get("subject") or subject).strip()
            body = (out.get("body") or "").strip()
            if contact_name:
                body = body.replace("[First Name]", contact_name.split()[0])
        except Exception:
            body = None

    if not body:
        # Deterministic fallback if Claude is unavailable.
        first = contact_name.split()[0] if contact_name else "there"
        body = (f"Hi {first},\n\n{hook}\n\n{company.name} is working on {company.tagline} "
                f"That's a problem space I've spent real time in.\n\nI'm looking for a summer "
                f"internship and would love 15 minutes to hear what the team is building. "
                f"Worth a quick chat?\n\n{prof.name}\n{prof.portfolio} · github.com/{prof.github}")

    draft = (db.session.query(EmailDraft)
             .filter_by(company_id=company.id, kind=kind)
             .filter(EmailDraft.status != "sent").first())
    if draft is None:
        draft = EmailDraft(company_id=company.id, kind=kind)
        db.session.add(draft)
    draft.contact_id = contact_id
    draft.template_id = tpl.id if tpl else None
    draft.subject = subject
    draft.body = body
    draft.personalization = personalization
    draft.model = claude.config.MODEL_CHEAP if claude.available() else "fallback"
    draft.status = "draft"
    db.session.flush()
    return draft


def generate_follow_up(company, original_sent=None, breakup=False):
    prof = _profile()
    pc = company.primary_contact()
    first = (pc.name.split()[0] if pc and pc.name else "there")
    subject = f"Re: {original_sent.subject}" if original_sent else f"Re: {_fallback_subject(company)}"
    body = None
    if claude.available():
        guidance = ("This is the FINAL break-up message: 1-2 sentences, gracious, signal you'll "
                    "stop reaching out but leave the door open."
                    if breakup else
                    "1-2 sentences max, warm and low-pressure, no guilt. Add one new small hook or offer of context.")
        try:
            out = claude.complete_json(
                f"""Write a SHORT follow-up to an unanswered cold internship email.

ORIGINAL EMAIL:\n{original_sent.body if original_sent else company.angle}

Recipient first name: {first}. Sender: {prof.name}.
Rules: {guidance}
Return JSON: {{"subject": "...", "body": "..."}}.""",
                max_tokens=300, default={})
            subject = (out.get("subject") or subject).strip()
            body = (out.get("body") or "").strip()
        except Exception:
            body = None
    if not body:
        body = ((f"Hi {first},\n\nNo worries if the timing isn't right. I'll stop here, but I'd "
                 f"genuinely love to contribute down the line; the door's open.\n\n{prof.name}")
                if breakup else
                (f"Hi {first},\n\nJust bumping this up in case it got buried. Happy to share "
                 f"more context if useful.\n\n{prof.name}"))
    draft = EmailDraft(company_id=company.id, kind="follow_up", contact_id=pc.id if pc else None,
                       subject=subject, body=body, status="draft",
                       model=claude.config.MODEL_CHEAP if claude.available() else "fallback")
    db.session.add(draft)
    db.session.flush()
    return draft


def generate_linkedin_dm(company):
    """A short LinkedIn connection note / DM (copy-paste, ~300 char limit aware)."""
    prof = _profile()
    project = _matched_project(company)
    hook = _angle_hook(company, project)
    pc = company.primary_contact()
    first = (pc.name.split()[0] if pc and pc.name else "there")
    if claude.available():
        try:
            from backend.app.services.research import dossier_brief_text
            dossier = dossier_brief_text(company)
            out = claude.complete_json(
                f"""Write a LinkedIn connection note + a short follow-up DM for a SWE internship outreach.

SENDER: {prof.name}, {prof.role}. Project to reference: {project.name if project else ''} — {hook}
TARGET: {first} at {company.name} ({company.tagline}). {('Research: ' + dossier) if dossier else ''}
Return JSON: {{"note": "<=280 chars connection note, warm, specific, no link", "dm": "2-3 sentence follow-up DM once connected"}}""",
                max_tokens=400, default={})
            if out.get("note"):
                return {"note": out["note"].strip(), "dm": (out.get("dm") or "").strip()}
        except Exception:
            pass
    return {
        "note": f"Hi {first}, I build in {company.name}'s space ({project.name if project else 'systems infra'}) and would love to connect.",
        "dm": f"Thanks for connecting! I'm a CS student exploring SWE internships and really admire what {company.name} is building. Open to a quick chat?",
    }


# Spammy phrasing that hurts cold-email deliverability / reads as templated.
_SPAM_WORDS = ["free", "guarantee", "act now", "limited time", "click here", "buy now",
               "100%", "risk-free", "cash", "winner", "congratulations", "urgent",
               "dear sir", "to whom it may concern", "exciting opportunity", "synergy",
               "circle back", "touch base", "as per", "kindly"]


def lint_email(subject: str, body: str) -> dict:
    """Return deliverability/quality issues for a draft. Heuristic, no AI."""
    from backend.app.textutil import has_dashes
    issues = []
    text = f"{subject}\n{body}"
    low = text.lower()
    for w in _SPAM_WORDS:
        if w in low:
            issues.append({"level": "warn", "msg": f"Spam-trigger phrase: '{w}'"})
    if has_dashes(text):
        issues.append({"level": "warn", "msg": "Contains an em/en dash, a common AI tell; use a comma, semicolon, or colon."})
    words = len(body.split())
    if words > 160:
        issues.append({"level": "warn", "msg": f"Long ({words} words); founders skim, aim for 60 to 110."})
    if words < 25 and body.strip():
        issues.append({"level": "info", "msg": "Very short; make sure the hook lands."})
    if body.count("http") > 1:
        issues.append({"level": "warn", "msg": "Multiple links hurt deliverability; keep one, in the signature."})
    if "[" in body and "]" in body:
        issues.append({"level": "error", "msg": "Unfilled [placeholder]; never send a template with brackets."})
    if subject and subject.isupper():
        issues.append({"level": "warn", "msg": "All-caps subject reads as spam."})
    if body.strip().lower().startswith("i "):
        issues.append({"level": "info", "msg": "Opens with 'I'; lead with what you built or a specific observation."})
    if not subject.strip():
        issues.append({"level": "error", "msg": "No subject line."})
    score = max(0, 100 - sum({"error": 35, "warn": 12, "info": 4}[i["level"]] for i in issues))
    return {"issues": issues, "score": score}


INTENTS = ["interested", "schedule", "resume", "referral", "decline", "ooo", "neutral"]


def classify_reply(reply) -> dict:
    """Tag a reply with sentiment + intent so the right response can be auto-drafted."""
    if not claude.available():
        reply.sentiment = reply.sentiment or "neutral"
        reply.intent = reply.intent or "neutral"
        return {"sentiment": reply.sentiment, "intent": reply.intent}
    try:
        out = claude.complete_json(
            f"""Classify this reply to a cold SWE-internship outreach email.
REPLY:\n{(reply.body or reply.snippet)[:1800]}

Return JSON:
{{"sentiment": "interested|decline|neutral",
  "intent": "interested|schedule|resume|referral|decline|ooo|neutral"}}
where intent = schedule (wants to set up a call/time), resume (asks for résumé/CV/portfolio),
referral (offers to connect you / forward you), ooo (auto-reply/out-of-office),
decline (no), interested (positive but no specific ask), neutral (otherwise).""",
            max_tokens=60, default={})
        reply.sentiment = out.get("sentiment", "neutral") or "neutral"
        reply.intent = out.get("intent", "neutral") or "neutral"
    except Exception:
        reply.sentiment = reply.sentiment or "neutral"
        reply.intent = reply.intent or "neutral"
    return {"sentiment": reply.sentiment, "intent": reply.intent}


def generate_reply_options(reply, intent=None):
    """Return 2-3 intent-aware reply drafts for an incoming message (Reply Studio)."""
    from backend.app.common import get_setting
    prof = _profile()
    company = db.session.get(Company, reply.company_id) if reply.company_id else None
    intent = intent or reply.intent or ""
    availability = get_setting("availability", "") or ""

    if not claude.available():
        return [{
            "label": "Manual",
            "subject": f"Re: {reply.subject}",
            "body": f"Thanks so much for getting back to me — happy to find a time that works"
                    f"{(' (' + availability + ')') if availability else ''}.\n\n{prof.name}",
        }]

    intent_guidance = {
        "schedule": f"They want to schedule. Propose concrete times based on this availability: '{availability or 'flexible weekday afternoons'}'. Confirm timezone.",
        "resume": f"They asked for your résumé/portfolio. Say it's attached and include the portfolio ({prof.portfolio}) and GitHub (github.com/{prof.github}) links. Remind them to actually attach the résumé file.",
        "referral": "They offered to refer/connect you. Thank them warmly, make it trivially easy: offer a one-line blurb they can forward.",
        "decline": "They declined. Be gracious, leave the door open for the future, keep it to 1-2 sentences.",
        "ooo": "This looks like an auto-reply/out-of-office. Suggest a brief, no-pressure note to re-send later.",
    }.get(intent, "Respond warmly with a concrete next step.")

    prompt = f"""A founder/recruiter replied to a cold SWE-internship email. Draft 2-3 distinct, ready-to-send responses.

SENDER (me): {prof.name}, {prof.role}. {prof.summary}
COMPANY: {company.name if company else ''} — {company.tagline if company else ''}
THEIR REPLY:\n{(reply.body or reply.snippet)[:2000]}
DETECTED INTENT: {intent or 'unknown'} — {intent_guidance}

Each option: warm, concise, in-thread (subject "Re: ..."). Vary the tone slightly.
Return JSON array of {{"label": "...", "subject": "...", "body": "..."}}."""
    try:
        out = claude.complete_json(prompt, max_tokens=1200, default=[])
        return out if isinstance(out, list) else [out]
    except Exception:
        return []


def generate_interview_prep(company):
    prof = _profile()
    stars = db.session.query(StarStory).all()
    project = _matched_project(company)
    questions, brief, star_ids = [], "", [s.id for s in stars]

    if claude.available():
        from backend.app.services.research import dossier_brief_text
        dossier = dossier_brief_text(company)
        try:
            out = claude.complete_json(
                f"""Prep a candidate for a phone screen with this startup.

CANDIDATE: {prof.name}. {prof.summary}
STRONGEST RELEVANT PROJECT: {project.name if project else ''} — {project.description if project else ''}
COMPANY: {company.name} — {company.tagline}. Angle: {company.angle}.
{("LIVE RESEARCH: " + dossier) if dossier else ""}

Return JSON: {{
  "brief": "2-3 sentence brief on what to emphasize and why this company fits",
  "questions_to_ask": ["3-4 sharp, specific questions to ask THEM that signal technical depth"]
}}""",
                max_tokens=600, default={})
            brief = out.get("brief", "")
            questions = out.get("questions_to_ask", [])
        except Exception:
            pass
    if not questions:
        questions = [
            f"What does the engineering team consider the hardest unsolved problem at {company.name} right now?",
            "How does the team balance shipping speed against reliability?",
            "What would the first project for an intern look like?",
        ]
        brief = f"Lead with {project.name if project else 'your strongest project'} — it maps directly to {company.angle or company.tagline}."

    prep = InterviewPrep(company_id=company.id, questions_to_ask=questions,
                         company_brief=brief, relevant_star_ids=star_ids)
    db.session.add(prep)
    db.session.flush()
    return prep


def practice_questions(company):
    """Behavioral + technical questions this company is likely to ask."""
    prof = _profile()
    project = _matched_project(company)
    if claude.available():
        try:
            from backend.app.services.research import dossier_brief_text
            out = claude.complete_json(
                f"""Generate likely interview questions for a SWE intern at {company.name} ({company.tagline}).
Candidate strengths: {prof.summary}. Lead project: {project.name if project else ''}.
{('Research: ' + dossier_brief_text(company))}
Return JSON: {{"behavioral": ["4 behavioral questions"], "technical": ["4 technical questions relevant to their stack/domain and the candidate's level"]}}""",
                max_tokens=700, default={})
            if out.get("behavioral") or out.get("technical"):
                return {"behavioral": out.get("behavioral", [])[:6], "technical": out.get("technical", [])[:6]}
        except Exception:
            pass
    return {
        "behavioral": ["Tell me about a project you're proud of.", "Describe a time you debugged something hard.",
                       "How do you handle ambiguous requirements?", "Why this company?"],
        "technical": ["Walk through the architecture of your most complex project.",
                      "How would you design a rate limiter?", "Explain a tradeoff you made for performance.",
                      "How do you test and monitor a service in production?"],
    }


def mock_interview_turn(company, history):
    """One interviewer turn. `history` is [{role:'interviewer'|'candidate', content}]."""
    prof = _profile()
    project = _matched_project(company)
    if not claude.available():
        if not history:
            return "Let's begin. Tell me about a project you're proud of and your specific role in it."
        return "Thanks — that's helpful. Can you go deeper on the hardest technical decision you faced there, and why you chose your approach?"
    transcript = "\n".join(f"{'INTERVIEWER' if h['role'] == 'interviewer' else 'CANDIDATE'}: {h['content']}" for h in history)
    prompt = f"""You are a sharp but fair engineering interviewer at {company.name} ({company.tagline})
screening {prof.name}, a strong CS student (lead project: {project.name if project else ''}).

Conduct a realistic phone screen. Ask ONE question at a time. After each candidate answer,
give one line of brief, honest critique (what was strong / what to tighten), then ask the next
question — mixing behavioral and technical, tailored to this company. Keep your turn under 90 words.

TRANSCRIPT SO FAR:
{transcript or '(none yet — open the interview)'}

Your next interviewer turn:"""
    try:
        return claude.complete(prompt, max_tokens=400, temperature=0.6)
    except Exception:
        return "Let's start: walk me through a project you're proud of and the hardest problem you solved."


def thank_you_note(company, interviewer_name=""):
    prof = _profile()
    first = interviewer_name.split()[0] if interviewer_name else (company.primary_contact().name.split()[0] if company.primary_contact() and company.primary_contact().name else "there")
    if claude.available():
        try:
            from backend.app.services.research import dossier_brief_text
            out = claude.complete_json(
                f"""Write a concise post-interview thank-you email.
SENDER: {prof.name}. COMPANY: {company.name} ({company.tagline}). Recipient first name: {first}.
{('Research: ' + dossier_brief_text(company))}
Rules: 4-6 sentences, specific (reference something concrete about the role/company), reaffirm fit, warm. Return JSON {{"subject":"...","body":"..."}}.""",
                max_tokens=400, default={})
            if out.get("body"):
                return {"subject": out.get("subject", f"Thank you — {company.name}"), "body": out["body"].strip()}
        except Exception:
            pass
    return {"subject": f"Thank you — {company.name}",
            "body": f"Hi {first},\n\nThank you for taking the time today. I really enjoyed the conversation "
                    f"and I'm even more excited about {company.name}. Please let me know if there's anything "
                    f"else I can share.\n\nBest,\n{prof.name}"}


def coaching_recommendations():
    """Analyze outcomes by angle/project and return concrete recommendations."""
    from collections import defaultdict
    from backend.app.models import AnalyticsEvent
    # Reply rate by matched project (proxy for angle).
    sent = db.session.query(Company).filter(Company.status.in_(["sent", "replied", "call", "offer"])).all()
    by_proj = defaultdict(lambda: {"sent": 0, "replied": 0})
    for c in sent:
        pname = (db.session.get(Project, c.matched_project_id).name if c.matched_project_id else "—")
        by_proj[pname]["sent"] += 1
        if c.status in ("replied", "call", "offer"):
            by_proj[pname]["replied"] += 1
    stats = [{"angle": k, "sent": v["sent"], "replied": v["replied"],
              "rate": round(100 * v["replied"] / v["sent"]) if v["sent"] else 0}
             for k, v in by_proj.items()]
    stats.sort(key=lambda s: -s["rate"])

    total_sent = sum(s["sent"] for s in stats)
    recs = []
    if total_sent < 5:
        recs = [f"Only {total_sent} emails sent so far — send ~10 to start seeing which angles land. "
                "Career OS will surface the winners here as data comes in."]
    elif claude.available():
        try:
            recs = claude.complete_json(
                f"""Given these cold-outreach results by project angle (JSON): {stats}
Give 2-3 short, concrete, actionable recommendations to improve reply rate for a SWE-intern job hunt.
Return a JSON array of strings.""", max_tokens=400, default=[]) or []
        except Exception:
            recs = []
    if not recs and stats:
        best = stats[0]
        recs = [f"Your '{best['angle']}' angle has the best reply rate ({best['rate']}%) — lead with it more."]
    return {"by_angle": stats, "recommendations": recs}
