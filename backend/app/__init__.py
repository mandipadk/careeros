"""Flask application factory."""
import os

from flask import Flask
from flask_cors import CORS

from backend import config
from backend.app.extensions import db


def create_app(start_scheduler: bool = True) -> Flask:
    app = Flask(__name__)
    app.config["SQLALCHEMY_DATABASE_URI"] = config.SQLALCHEMY_DATABASE_URI
    app.config["SQLALCHEMY_TRACK_MODIFICATIONS"] = False
    app.config["JSON_SORT_KEYS"] = False

    CORS(app, resources={r"/api/*": {"origins": [config.FRONTEND_ORIGIN]}})

    db.init_app(app)

    # Import models so they register with SQLAlchemy metadata.
    from backend.app import models  # noqa: F401

    with app.app_context():
        _enable_wal()
        _ensure_schema()

    _register_blueprints(app)

    # Background scheduler (Gmail polling, follow-up processing). Guard against
    # the Werkzeug reloader spawning it twice in debug mode.
    if start_scheduler and os.environ.get("WERKZEUG_RUN_MAIN") != "false":
        from backend.app.services.scheduler import start_scheduler as _start
        _start(app)

    return app


def _enable_wal() -> None:
    """WAL lets background threads read while the API writes."""
    from sqlalchemy import text
    try:
        db.session.execute(text("PRAGMA journal_mode=WAL;"))
        db.session.execute(text("PRAGMA busy_timeout=5000;"))
        db.session.commit()
    except Exception:
        db.session.rollback()


def _ensure_schema() -> None:
    """Self-migrating for a local single-user tool: create any new tables and
    add any newly-introduced columns to existing tables (SQLite ALTER ADD)."""
    from sqlalchemy import inspect, text

    db.create_all()  # creates missing tables; no-op for existing ones
    insp = inspect(db.engine)
    # column name -> SQL type for columns added after the initial schema
    added = {
        "job_postings": {
            "match_score": "INTEGER", "match_report": "JSON",
            "applied_at": "DATETIME", "ats_kind": "VARCHAR",
        },
        "follow_ups": {"step_index": "INTEGER", "kind": "VARCHAR"},
        "replies": {"intent": "VARCHAR"},
        "contacts": {"relationship": "VARCHAR", "channel": "VARCHAR", "source_url": "VARCHAR"},
        "application_packets": {"resume_structured": "JSON"},
        "ideas": {"source": "VARCHAR", "for_company_id": "INTEGER", "resume_bullet": "TEXT"},
        "resume_master": {"structured": "JSON"},
    }
    try:
        for table, cols in added.items():
            if not insp.has_table(table):
                continue
            existing = {c["name"] for c in insp.get_columns(table)}
            for name, sqltype in cols.items():
                if name not in existing:
                    db.session.execute(text(f"ALTER TABLE {table} ADD COLUMN {name} {sqltype}"))
        db.session.commit()
    except Exception:
        db.session.rollback()


def _register_blueprints(app: Flask) -> None:
    from backend.app.api import (
        analytics,
        calendar,
        contacts,
        daily,
        discovery,
        interview,
        jobs,
        missions,
        opportunities,
        outreach,
        pipeline,
        profile,
        replies,
    )

    for module in (
        profile, pipeline, contacts, outreach, discovery,
        replies, interview, analytics, jobs, missions, opportunities, daily, calendar,
    ):
        app.register_blueprint(module.bp)

    @app.get("/api/health")
    def health():
        return {"status": "ok", "service": "career-os"}
