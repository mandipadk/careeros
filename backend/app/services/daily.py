"""The Daily Run — orchestrates the whole hunt into one batch + a daily plan.

`run_daily_batch` pre-does the expensive prep (scoring, drafting, packet prep) so
the user only has to review and send. `build_plan` assembles the prioritized,
cross-surface action queue plus streak/target.
"""
from datetime import datetime, timedelta, timezone

from backend.app.common import get_setting
from backend.app.extensions import db
from backend.app.models import (
    AnalyticsEvent,
    ApplicationPacket,
    Company,
    EmailDraft,
    FollowUp,
    JobPosting,
    Reply,
)

ATS_KINDS = ["greenhouse", "lever", "ashby"]
ACTION_EVENTS = ("email_sent", "applied", "follow_up_sent")


def _utcnow():
    return datetime.now(timezone.utc)


# ── Streak / target ─────────────────────────────────────────────────────
def _event_days() -> set:
    rows = (db.session.query(AnalyticsEvent.occurred_at)
            .filter(AnalyticsEvent.type.in_(ACTION_EVENTS)).all())
    return {r[0].date() for r in rows if r[0]}


def streak_info() -> dict:
    days = _event_days()
    today = _utcnow().date()
    today_count = (db.session.query(AnalyticsEvent)
                   .filter(AnalyticsEvent.type.in_(ACTION_EVENTS),
                           AnalyticsEvent.occurred_at >= datetime.combine(today, datetime.min.time(), tzinfo=timezone.utc))
                   .count())
    # Streak = consecutive days with activity, ending today or yesterday.
    streak = 0
    cursor = today if today in days else today - timedelta(days=1)
    while cursor in days:
        streak += 1
        cursor -= timedelta(days=1)
    target = int(get_setting("daily_target", 10) or 10)
    return {"streak": streak, "today_count": today_count, "target": target}


# ── Daily plan (prioritized queue) ──────────────────────────────────────
def build_plan() -> dict:
    sections = []

    replies = db.session.query(Reply).filter_by(is_handled=False).all()
    if replies:
        sections.append({
            "key": "reply", "title": "Replies to handle", "priority": "urgent",
            "items": [{"id": r.id, "company_id": r.company_id,
                       "label": (db.session.get(Company, r.company_id).name if r.company_id else r.from_email),
                       "detail": r.snippet or r.subject} for r in replies],
        })

    now = _utcnow()
    overdue = (db.session.query(FollowUp)
               .filter(FollowUp.status == "pending", FollowUp.due_at <= now).all())
    fu_items = []
    for f in overdue:
        co = db.session.get(Company, f.company_id)
        if co and co.status == "sent":
            fu_items.append({"id": f.id, "company_id": co.id, "label": co.name,
                             "detail": "6+ days, no reply — send a bump"})
    if fu_items:
        sections.append({"key": "follow_up", "title": "Follow-ups due", "priority": "high", "items": fu_items})

    # Drafted + has email → ready to send
    send_items = []
    for co in db.session.query(Company).filter_by(status="drafted", archived=False).all():
        pc = co.primary_contact()
        if pc and pc.email:
            send_items.append({"id": co.id, "company_id": co.id, "label": co.name,
                               "detail": co.angle or co.tagline})
    if send_items:
        sections.append({"key": "send", "title": "Emails ready to send", "priority": "high", "items": send_items[:20]})

    # Opportunities: packet ready, not yet applied
    apply_items = []
    for op in (db.session.query(JobPosting)
               .filter(JobPosting.status == "packet_ready", JobPosting.ats_kind.in_(ATS_KINDS)).all()):
        co = db.session.get(Company, op.company_id) if op.company_id else None
        apply_items.append({"id": op.id, "label": op.title,
                            "detail": f"{co.name if co else ''} · {op.match_score or '?'} match"})
    if apply_items:
        sections.append({"key": "apply", "title": "Applications ready", "priority": "high", "items": apply_items[:20]})

    # High-fit prospects without a draft → draft outreach
    draft_items = []
    for co in (db.session.query(Company)
               .filter(Company.status.in_(["not_contacted", "drafted"]), Company.archived == False).all()):  # noqa: E712
        has_draft = db.session.query(EmailDraft).filter_by(company_id=co.id).first()
        if not has_draft:
            draft_items.append({"id": co.id, "company_id": co.id, "label": co.name,
                                "detail": co.angle or co.tagline, "fit": co.fit_score or 0})
    draft_items.sort(key=lambda x: -x["fit"])
    if draft_items:
        sections.append({"key": "draft", "title": "Outreach to draft", "priority": "medium", "items": draft_items[:20]})

    order = {"urgent": 0, "high": 1, "medium": 2}
    sections.sort(key=lambda s: order.get(s["priority"], 9))
    total = sum(len(s["items"]) for s in sections)
    return {"sections": sections, "total_actions": total, **streak_info()}


# ── The batch run (pre-does prep) ───────────────────────────────────────
def run_daily_batch(handle, score=True, draft=True, prepare=True):
    from backend.app.services.scoring import score_companies
    from backend.app.services.resume import compute_match, generate_packet
    from backend.app.services import emailgen

    steps = []
    if score:
        steps += ["score_prospects", "score_opportunities"]
    if prepare:
        steps += ["prepare_packets"]
    if draft:
        steps += ["draft_emails"]
    handle.start(total=len(steps) or 1)
    done = 0
    result = {"scored_companies": 0, "scored_roles": 0, "packets": 0, "drafts": 0}

    if score:
        handle.step(processed=done, msg="Scoring new prospects…")
        prospects = (db.session.query(Company)
                     .filter_by(status="prospect", archived=False)
                     .filter(Company.fit_score.is_(None)).limit(12).all())
        result["scored_companies"] = score_companies(prospects) if prospects else 0
        done += 1
        handle.step(processed=done, msg="Scoring open roles…")
        roles = (db.session.query(JobPosting)
                 .filter(JobPosting.ats_kind.in_(ATS_KINDS), JobPosting.match_score.is_(None))
                 .limit(10).all())
        for r in roles:
            rep = compute_match(r)
            r.match_score = rep["match_score"]; r.match_report = rep
            if r.status == "new":
                r.status = "matched"
            db.session.commit()
            result["scored_roles"] += 1
        done += 1

    if prepare:
        handle.step(processed=done, msg="Preparing top application packets…")
        top = (db.session.query(JobPosting)
               .filter(JobPosting.ats_kind.in_(ATS_KINDS), JobPosting.match_score >= 65,
                       JobPosting.status == "matched").order_by(JobPosting.match_score.desc()).limit(5).all())
        for r in top:
            if not db.session.query(ApplicationPacket).filter_by(job_posting_id=r.id).first():
                generate_packet(r)
                r.status = "packet_ready"
                db.session.commit()
                result["packets"] += 1
        done += 1

    if draft:
        handle.step(processed=done, msg="Drafting outreach for top prospects…")
        cos = (db.session.query(Company)
               .filter(Company.status.in_(["not_contacted", "drafted"]), Company.archived == False)  # noqa: E712
               .order_by(Company.fit_score.desc().nullslast()).limit(5).all())
        for co in cos:
            if not db.session.query(EmailDraft).filter_by(company_id=co.id).first():
                emailgen.generate_cold_email(co)
                if co.status == "not_contacted":
                    co.status = "drafted"
                db.session.commit()
                result["drafts"] += 1
        done += 1

    handle.finish(result)
