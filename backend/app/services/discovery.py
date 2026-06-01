"""Discovery orchestration: run sources -> dedupe -> upsert prospects -> score."""
from datetime import datetime, timezone

from backend.app.common import domain_from_url, log_event, slugify
from backend.app.extensions import db
from backend.app.models import Company, DiscoverySource, JobPosting
from backend.app.services.sources.base import fetch_for_source


def _unique_slug(name, domain):
    base = slugify(domain.split(".")[0] if domain else name)
    slug = base
    n = 2
    while db.session.query(Company).filter_by(slug=slug).first():
        slug = f"{base}-{n}"
        n += 1
    return slug


def _existing_by_domain(domain):
    if not domain:
        return None
    # Match in ANY status (incl. archived) so dismissed/added never re-surface.
    return db.session.query(Company).filter_by(domain=domain).first()


def upsert_prospect(p, source_id=None):
    """Insert a Prospect as a new company(status=prospect), or return existing.

    Returns (company, is_new).
    """
    domain = domain_from_url(p.url)
    existing = _existing_by_domain(domain) if domain else None
    if existing is None and not domain:
        # No domain to dedupe on — fall back to case-insensitive name match.
        existing = db.session.query(Company).filter(Company.name.ilike(p.name)).first()

    if existing is not None:
        # Attach the job posting to the existing company for visibility.
        if p.job_url:
            _record_posting(p, source_id, existing.id)
        return existing, False

    co = Company(
        slug=_unique_slug(p.name, domain), name=p.name, url=p.url, domain=domain,
        batch=p.batch, tagline=p.tagline, source_id=source_id,
        status="prospect", job_url=p.job_url,
    )
    db.session.add(co)
    db.session.flush()
    if p.job_url:
        _record_posting(p, source_id, co.id)
    log_event("discovered", company_id=co.id, source_kind=p.source_kind)
    return co, True


def _record_posting(p, source_id, company_id):
    # Dedupe by (company, external_id) so re-runs don't pile up duplicate roles.
    if p.external_id:
        existing = (db.session.query(JobPosting)
                    .filter_by(company_id=company_id, external_id=p.external_id).first())
        if existing:
            return
    db.session.add(JobPosting(
        source_id=source_id, company_id=company_id, external_id=p.external_id,
        title=p.job_title or p.tagline, location=p.job_location, url=p.job_url,
        description=(p.job_description or p.tagline), raw=p.raw,
        status="new", ats_kind=p.source_kind,
    ))


def run_discovery_job(handle, source_ids=None):
    q = db.session.query(DiscoverySource).filter_by(enabled=True)
    if source_ids:
        q = q.filter(DiscoverySource.id.in_(source_ids))
    sources = q.all()
    if not sources:
        handle.start(total=0)
        handle.finish({"new": 0, "note": "No enabled discovery sources. Add some in Settings."})
        return

    handle.start(total=len(sources))
    new_companies = []
    for i, src in enumerate(sources, 1):
        handle.step(processed=i - 1, msg=f"Fetching {src.label} ({src.kind})…")
        try:
            prospects = fetch_for_source(src)
        except Exception as exc:  # fail soft — one bad source doesn't kill the run
            handle.log(f"{src.label} failed: {exc}", level="error")
            handle.step(processed=i)
            continue
        added = 0
        for p in prospects:
            if not p.name:
                continue
            co, is_new = upsert_prospect(p, source_id=src.id)
            if is_new:
                new_companies.append(co)
                added += 1
        src.last_run_at = datetime.now(timezone.utc)
        db.session.commit()
        handle.step(processed=i, msg=f"{src.label}: {added} new, {len(prospects)} seen")

    # Score the new prospects.
    if new_companies:
        handle.log(f"Scoring {len(new_companies)} new prospects…")
        from backend.app.services.scoring import score_companies
        score_companies(new_companies, handle=handle)

    handle.finish({"new": len(new_companies)})


def research_company(name, url=""):
    """Manual add via Claude; scores immediately; returns the Company."""
    from backend.app.services.sources import manual
    from backend.app.services.scoring import score_companies

    p = manual.research(name, url)
    co, _ = upsert_prospect(p, source_id=None)
    score_companies([co])
    return co
