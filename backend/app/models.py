"""SQLAlchemy data model for Career OS.

Every table carries id / created_at / updated_at. JSON columns hold lists and
nested dicts (stored as TEXT by SQLite). Secrets never live here — only the
"is configured" booleans surfaced through the settings/integrations endpoint.
"""
from datetime import datetime, timezone

from sqlalchemy import event

from backend.app.extensions import db


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


class Base(db.Model):
    __abstract__ = True
    id = db.Column(db.Integer, primary_key=True)
    created_at = db.Column(db.DateTime, default=_utcnow)
    updated_at = db.Column(db.DateTime, default=_utcnow, onupdate=_utcnow)


def _iso(dt):
    return dt.isoformat() if dt else None


# ── Profile & content ───────────────────────────────────────────────────
class Profile(Base):
    __tablename__ = "profile"
    name = db.Column(db.String, default="")
    email = db.Column(db.String, default="")
    github = db.Column(db.String, default="")
    portfolio = db.Column(db.String, default="")
    linkedin = db.Column(db.String, default="")
    role = db.Column(db.String, default="Software Engineer")
    summary = db.Column(db.Text, default="")
    resume_text = db.Column(db.Text, default="")

    def to_dict(self):
        return {
            "id": self.id, "name": self.name, "email": self.email,
            "github": self.github, "portfolio": self.portfolio,
            "linkedin": self.linkedin, "role": self.role,
            "summary": self.summary, "resume_text": self.resume_text,
        }


class Project(Base):
    __tablename__ = "projects"
    slug = db.Column(db.String, unique=True, nullable=False)
    name = db.Column(db.String, nullable=False)
    type = db.Column(db.String, default="proj")  # exp | proj
    url = db.Column(db.String, default="")
    github = db.Column(db.String, default="")
    role = db.Column(db.String, default="")
    description = db.Column(db.Text, default="")
    stack = db.Column(db.JSON, default=list)
    swe_strength = db.Column(db.Integer, default=0)
    angles = db.Column(db.JSON, default=list)   # [{label, hook, targets[]}]
    is_placeholder = db.Column(db.Boolean, default=False)
    archived = db.Column(db.Boolean, default=False)

    def to_dict(self):
        return {
            "id": self.id, "slug": self.slug, "name": self.name,
            "type": self.type, "url": self.url, "github": self.github,
            "role": self.role, "description": self.description,
            "stack": self.stack or [], "swe_strength": self.swe_strength,
            "angles": self.angles or [], "is_placeholder": self.is_placeholder,
            "archived": self.archived,
        }


class EmailTemplate(Base):
    __tablename__ = "email_templates"
    name = db.Column(db.String, nullable=False)
    when_to_use = db.Column(db.Text, default="")
    subject_pattern = db.Column(db.String, default="")
    body = db.Column(db.Text, default="")
    is_default = db.Column(db.Boolean, default=False)

    def to_dict(self):
        return {
            "id": self.id, "name": self.name, "when_to_use": self.when_to_use,
            "subject_pattern": self.subject_pattern, "body": self.body,
            "is_default": self.is_default,
        }


class Idea(Base):
    __tablename__ = "ideas"
    slug = db.Column(db.String, unique=True, nullable=False)
    priority = db.Column(db.String, default="medium")
    name = db.Column(db.String, nullable=False)
    time_estimate = db.Column(db.String, default="")
    description = db.Column(db.Text, default="")
    why = db.Column(db.Text, default="")
    stack = db.Column(db.JSON, default=list)
    is_added = db.Column(db.Boolean, default=False)
    source = db.Column(db.String, default="curated")   # curated | suggested
    for_company_id = db.Column(db.Integer, db.ForeignKey("companies.id"), nullable=True)
    resume_bullet = db.Column(db.Text, default="")      # ready-to-paste résumé bullet

    def to_dict(self):
        d = {
            "id": self.id, "slug": self.slug, "priority": self.priority,
            "name": self.name, "time_estimate": self.time_estimate,
            "description": self.description, "why": self.why,
            "stack": self.stack or [], "is_added": self.is_added,
            "source": self.source or "curated", "for_company_id": self.for_company_id,
            "resume_bullet": self.resume_bullet or "",
        }
        if self.for_company_id:
            co = db.session.get(Company, self.for_company_id)
            d["for_company"] = co.name if co else None
        return d


class StarStory(Base):
    __tablename__ = "star_stories"
    question = db.Column(db.Text, nullable=False)
    answer = db.Column(db.Text, default="")
    project_id = db.Column(db.Integer, db.ForeignKey("projects.id"), nullable=True)
    tags = db.Column(db.JSON, default=list)

    def to_dict(self):
        return {
            "id": self.id, "question": self.question, "answer": self.answer,
            "project_id": self.project_id, "tags": self.tags or [],
        }


# ── Discovery ───────────────────────────────────────────────────────────
class DiscoverySource(Base):
    __tablename__ = "discovery_sources"
    kind = db.Column(db.String, nullable=False)  # yc | hn_hiring | lever | greenhouse | ashby | manual
    label = db.Column(db.String, default="")
    config = db.Column(db.JSON, default=dict)
    enabled = db.Column(db.Boolean, default=True)
    last_run_at = db.Column(db.DateTime, nullable=True)

    def to_dict(self):
        return {
            "id": self.id, "kind": self.kind, "label": self.label,
            "config": self.config or {}, "enabled": self.enabled,
            "last_run_at": _iso(self.last_run_at),
        }


class DiscoveryJob(Base):
    __tablename__ = "discovery_jobs"
    type = db.Column(db.String, nullable=False)  # discover | find_email_batch | score_batch | gmail_poll
    status = db.Column(db.String, default="queued")  # queued | running | done | error
    source_id = db.Column(db.Integer, nullable=True)
    params = db.Column(db.JSON, default=dict)
    progress = db.Column(db.Integer, default=0)
    total = db.Column(db.Integer, default=0)
    processed = db.Column(db.Integer, default=0)
    log = db.Column(db.JSON, default=list)
    result = db.Column(db.JSON, default=dict)
    error = db.Column(db.Text, nullable=True)
    started_at = db.Column(db.DateTime, nullable=True)
    finished_at = db.Column(db.DateTime, nullable=True)

    def to_dict(self):
        return {
            "id": self.id, "type": self.type, "status": self.status,
            "source_id": self.source_id, "params": self.params or {},
            "progress": self.progress, "total": self.total,
            "processed": self.processed, "log": self.log or [],
            "result": self.result or {}, "error": self.error,
            "started_at": _iso(self.started_at), "finished_at": _iso(self.finished_at),
            "created_at": _iso(self.created_at),
        }


class JobPosting(Base):
    """A role-level opportunity. Created during discovery from ATS/HN sources;
    carries its own apply-workflow lifecycle parallel to the company pipeline."""
    __tablename__ = "job_postings"
    source_id = db.Column(db.Integer, db.ForeignKey("discovery_sources.id"), nullable=True)
    company_id = db.Column(db.Integer, db.ForeignKey("companies.id"), nullable=True)
    external_id = db.Column(db.String, default="")
    title = db.Column(db.String, default="")
    location = db.Column(db.String, default="")
    url = db.Column(db.String, default="")
    description = db.Column(db.Text, default="")
    posted_at = db.Column(db.DateTime, nullable=True)
    raw = db.Column(db.JSON, default=dict)
    # Apply lifecycle: new | matched | packet_ready | applied | screen | onsite | offer | closed | dismissed
    status = db.Column(db.String, default="new")
    match_score = db.Column(db.Integer, nullable=True)
    match_report = db.Column(db.JSON, default=dict)  # {matched[], missing[], summary}
    applied_at = db.Column(db.DateTime, nullable=True)
    ats_kind = db.Column(db.String, default="")  # greenhouse | lever | ashby | hn | manual

    def to_dict(self, with_company=False):
        d = {
            "id": self.id, "source_id": self.source_id, "company_id": self.company_id,
            "external_id": self.external_id, "title": self.title,
            "location": self.location, "url": self.url,
            "description": self.description, "posted_at": _iso(self.posted_at),
            "status": self.status, "match_score": self.match_score,
            "match_report": self.match_report or {}, "applied_at": _iso(self.applied_at),
            "ats_kind": self.ats_kind,
        }
        if with_company and self.company_id:
            co = db.session.get(Company, self.company_id)
            d["company"] = {"id": co.id, "name": co.name, "domain": co.domain,
                            "tagline": co.tagline} if co else None
        return d


class ResumeMaster(Base):
    """Single-row structured master résumé that drives tailoring + matching."""
    __tablename__ = "resume_master"
    raw_text = db.Column(db.Text, default="")
    structured = db.Column(db.JSON, default=dict)  # {experiences[], projects[], skills[], education[]}

    def to_dict(self):
        return {"id": self.id, "raw_text": self.raw_text,
                "structured": self.structured or {}, "updated_at": _iso(self.updated_at)}


class ApplicationPacket(Base):
    """Tailored application materials generated per opportunity (job posting)."""
    __tablename__ = "application_packets"
    job_posting_id = db.Column(db.Integer, db.ForeignKey("job_postings.id"), nullable=False)
    resume_variant = db.Column(db.Text, default="")          # markdown (display + reportlab)
    resume_structured = db.Column(db.JSON, default=dict)     # tailored structured résumé (LaTeX)
    cover_letter = db.Column(db.Text, default="")
    answers = db.Column(db.JSON, default=list)  # [{question, answer}]
    model = db.Column(db.String, default="")

    def to_dict(self):
        return {
            "id": self.id, "job_posting_id": self.job_posting_id,
            "resume_variant": self.resume_variant,
            "resume_structured": self.resume_structured or {},
            "cover_letter": self.cover_letter,
            "answers": self.answers or [], "model": self.model,
            "updated_at": _iso(self.updated_at),
        }


# ── CRM core ────────────────────────────────────────────────────────────
class Company(Base):
    __tablename__ = "companies"
    slug = db.Column(db.String, unique=True, nullable=False)
    name = db.Column(db.String, nullable=False)
    url = db.Column(db.String, default="")
    domain = db.Column(db.String, index=True, default="")  # dedupe key
    batch = db.Column(db.String, default="")
    tagline = db.Column(db.Text, default="")
    source_id = db.Column(db.Integer, db.ForeignKey("discovery_sources.id"), nullable=True)
    # Pipeline lifecycle. "prospect" = discovered, not yet added to outreach.
    status = db.Column(db.String, default="not_contacted")
    fit_score = db.Column(db.Integer, nullable=True)
    fit_reasoning = db.Column(db.Text, default="")
    matched_project_id = db.Column(db.Integer, db.ForeignKey("projects.id"), nullable=True)
    matched_angle_label = db.Column(db.String, default="")
    angle = db.Column(db.String, default="")
    notes = db.Column(db.Text, default="")
    personalization = db.Column(db.Text, default="")
    suggested_subject_hint = db.Column(db.String, default="")
    job_url = db.Column(db.String, default="")
    date_sent = db.Column(db.DateTime, nullable=True)
    date_follow_up = db.Column(db.DateTime, nullable=True)
    archived = db.Column(db.Boolean, default=False)

    contacts = db.relationship("Contact", backref="company", cascade="all, delete-orphan")

    def primary_contact(self):
        if not self.contacts:
            return None
        return next((c for c in self.contacts if c.is_primary), self.contacts[0])

    def to_dict(self, deep=False):
        d = {
            "id": self.id, "slug": self.slug, "name": self.name, "url": self.url,
            "domain": self.domain, "batch": self.batch, "tagline": self.tagline,
            "source_id": self.source_id, "status": self.status,
            "fit_score": self.fit_score, "fit_reasoning": self.fit_reasoning,
            "matched_project_id": self.matched_project_id,
            "matched_angle_label": self.matched_angle_label, "angle": self.angle,
            "notes": self.notes, "personalization": self.personalization,
            "suggested_subject_hint": self.suggested_subject_hint,
            "job_url": self.job_url,
            "date_sent": _iso(self.date_sent),
            "date_follow_up": _iso(self.date_follow_up),
            "archived": self.archived,
        }
        pc = self.primary_contact()
        d["contact"] = pc.to_dict() if pc else None
        if deep:
            d["contacts"] = [c.to_dict() for c in self.contacts]
        return d


class Contact(Base):
    __tablename__ = "contacts"
    company_id = db.Column(db.Integer, db.ForeignKey("companies.id"), nullable=False)
    name = db.Column(db.String, default="")
    title = db.Column(db.String, default="")
    email = db.Column(db.String, default="")
    email_confidence = db.Column(db.Float, default=0.0)
    email_source = db.Column(db.String, default="")
    email_source_detail = db.Column(db.String, default="")
    email_status = db.Column(db.String, default="")  # found | manual_needed | verified
    is_primary = db.Column(db.Boolean, default=True)
    relationship = db.Column(db.String, default="")  # founder | employee | alumni | 2nd-degree
    channel = db.Column(db.String, default="email")  # email | linkedin | github | x
    source_url = db.Column(db.String, default="")

    def to_dict(self):
        return {
            "id": self.id, "company_id": self.company_id, "name": self.name,
            "title": self.title, "email": self.email,
            "email_confidence": self.email_confidence,
            "email_source": self.email_source,
            "email_source_detail": self.email_source_detail,
            "email_status": self.email_status, "is_primary": self.is_primary,
            "relationship": self.relationship, "channel": self.channel,
            "source_url": self.source_url,
        }


class EmailDraft(Base):
    __tablename__ = "email_drafts"
    company_id = db.Column(db.Integer, db.ForeignKey("companies.id"), nullable=False)
    contact_id = db.Column(db.Integer, db.ForeignKey("contacts.id"), nullable=True)
    template_id = db.Column(db.Integer, db.ForeignKey("email_templates.id"), nullable=True)
    subject = db.Column(db.String, default="")
    body = db.Column(db.Text, default="")
    personalization = db.Column(db.Text, default="")
    model = db.Column(db.String, default="")
    status = db.Column(db.String, default="draft")  # draft | approved | sent | discarded
    kind = db.Column(db.String, default="cold")  # cold | follow_up | reply

    def to_dict(self):
        return {
            "id": self.id, "company_id": self.company_id, "contact_id": self.contact_id,
            "template_id": self.template_id, "subject": self.subject, "body": self.body,
            "personalization": self.personalization, "model": self.model,
            "status": self.status, "kind": self.kind,
            "updated_at": _iso(self.updated_at),
        }


class SentEmail(Base):
    __tablename__ = "sent_emails"
    company_id = db.Column(db.Integer, db.ForeignKey("companies.id"), nullable=False)
    contact_id = db.Column(db.Integer, db.ForeignKey("contacts.id"), nullable=True)
    draft_id = db.Column(db.Integer, db.ForeignKey("email_drafts.id"), nullable=True)
    gmail_thread_id = db.Column(db.String, index=True, default="")
    gmail_message_id = db.Column(db.String, default="")
    to_email = db.Column(db.String, default="")
    subject = db.Column(db.String, default="")
    body = db.Column(db.Text, default="")
    direction = db.Column(db.String, default="outbound")
    kind = db.Column(db.String, default="cold")  # cold | follow_up | reply
    sent_at = db.Column(db.DateTime, default=_utcnow)

    def to_dict(self):
        return {
            "id": self.id, "company_id": self.company_id, "to_email": self.to_email,
            "subject": self.subject, "body": self.body, "kind": self.kind,
            "gmail_thread_id": self.gmail_thread_id, "sent_at": _iso(self.sent_at),
        }


class Reply(Base):
    __tablename__ = "replies"
    company_id = db.Column(db.Integer, db.ForeignKey("companies.id"), nullable=True)
    sent_email_id = db.Column(db.Integer, db.ForeignKey("sent_emails.id"), nullable=True)
    gmail_thread_id = db.Column(db.String, index=True, default="")
    gmail_message_id = db.Column(db.String, unique=True, default="")
    from_email = db.Column(db.String, default="")
    subject = db.Column(db.String, default="")
    snippet = db.Column(db.Text, default="")
    body = db.Column(db.Text, default="")
    received_at = db.Column(db.DateTime, nullable=True)
    is_handled = db.Column(db.Boolean, default=False)
    sentiment = db.Column(db.String, default="")  # interested | decline | neutral
    intent = db.Column(db.String, default="")  # interested | schedule | resume | referral | decline | ooo

    def to_dict(self):
        return {
            "id": self.id, "company_id": self.company_id,
            "sent_email_id": self.sent_email_id, "from_email": self.from_email,
            "subject": self.subject, "snippet": self.snippet, "body": self.body,
            "received_at": _iso(self.received_at), "is_handled": self.is_handled,
            "sentiment": self.sentiment, "intent": self.intent,
            "gmail_thread_id": self.gmail_thread_id,
        }


class FollowUp(Base):
    """One step in an outreach sequence. A cold send schedules several of these
    (e.g. day 3 / 7 / 14), the last flagged as a break-up message."""
    __tablename__ = "follow_ups"
    company_id = db.Column(db.Integer, db.ForeignKey("companies.id"), nullable=False)
    sent_email_id = db.Column(db.Integer, db.ForeignKey("sent_emails.id"), nullable=True)
    due_at = db.Column(db.DateTime, nullable=False)
    status = db.Column(db.String, default="pending")  # pending | sent | cancelled
    draft_id = db.Column(db.Integer, db.ForeignKey("email_drafts.id"), nullable=True)
    step_index = db.Column(db.Integer, default=0)
    kind = db.Column(db.String, default="follow_up")  # follow_up | breakup

    def to_dict(self):
        return {
            "id": self.id, "company_id": self.company_id,
            "sent_email_id": self.sent_email_id, "due_at": _iso(self.due_at),
            "status": self.status, "draft_id": self.draft_id,
            "step_index": self.step_index, "kind": self.kind,
        }


class Dossier(Base):
    """Live-research intelligence brief for a company (web-search backed)."""
    __tablename__ = "dossiers"
    company_id = db.Column(db.Integer, db.ForeignKey("companies.id"), nullable=False, unique=True)
    summary = db.Column(db.Text, default="")
    funding = db.Column(db.Text, default="")
    recent_news = db.Column(db.JSON, default=list)      # [str]
    tech_stack = db.Column(db.JSON, default=list)       # [str]
    people = db.Column(db.JSON, default=list)           # [{name, role}]
    talking_points = db.Column(db.JSON, default=list)   # [str]
    sources = db.Column(db.JSON, default=list)          # [{url, title}]
    refreshed_at = db.Column(db.DateTime, nullable=True)

    def to_dict(self):
        return {
            "id": self.id, "company_id": self.company_id, "summary": self.summary,
            "funding": self.funding, "recent_news": self.recent_news or [],
            "tech_stack": self.tech_stack or [], "people": self.people or [],
            "talking_points": self.talking_points or [], "sources": self.sources or [],
            "refreshed_at": _iso(self.refreshed_at),
        }


class InterviewPrep(Base):
    __tablename__ = "interview_prep"
    company_id = db.Column(db.Integer, db.ForeignKey("companies.id"), nullable=False)
    questions_to_ask = db.Column(db.JSON, default=list)
    company_brief = db.Column(db.Text, default="")
    relevant_star_ids = db.Column(db.JSON, default=list)

    def to_dict(self):
        return {
            "id": self.id, "company_id": self.company_id,
            "questions_to_ask": self.questions_to_ask or [],
            "company_brief": self.company_brief,
            "relevant_star_ids": self.relevant_star_ids or [],
        }


class AnalyticsEvent(Base):
    __tablename__ = "analytics_events"
    type = db.Column(db.String, nullable=False)
    company_id = db.Column(db.Integer, db.ForeignKey("companies.id"), nullable=True)
    meta = db.Column(db.JSON, default=dict)
    occurred_at = db.Column(db.DateTime, default=_utcnow)

    def to_dict(self):
        return {
            "id": self.id, "type": self.type, "company_id": self.company_id,
            "meta": self.meta or {}, "occurred_at": _iso(self.occurred_at),
        }


class Setting(Base):
    __tablename__ = "settings"
    key = db.Column(db.String, unique=True, nullable=False)
    value = db.Column(db.JSON, default=dict)

    def to_dict(self):
        return {"key": self.key, "value": self.value}
