"""Background job runner.

A single ThreadPoolExecutor processes user-triggered slow work (discovery
scrapes, batch email finding, batch scoring). Each task gets a DiscoveryJob row
it updates as it goes; the API streams that row over SSE.

Tasks receive a `JobHandle` and must push their own Flask app context.
"""
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone

from flask import current_app

from backend.app.extensions import db
from backend.app.models import DiscoveryJob

_executor = ThreadPoolExecutor(max_workers=2, thread_name_prefix="careeros-job")


def _utcnow():
    return datetime.now(timezone.utc)


class JobHandle:
    """Convenience wrapper a task uses to report progress into its DB row."""

    def __init__(self, job_id):
        self.job_id = job_id

    def _row(self):
        return db.session.get(DiscoveryJob, self.job_id)

    def start(self, total=0):
        row = self._row()
        row.status = "running"
        row.total = total
        row.started_at = _utcnow()
        db.session.commit()

    def log(self, msg, level="info"):
        row = self._row()
        entries = list(row.log or [])
        entries.append({"ts": _utcnow().isoformat(), "level": level, "msg": msg})
        row.log = entries
        db.session.commit()

    def step(self, processed=None, total=None, msg=None):
        row = self._row()
        if processed is not None:
            row.processed = processed
        if total is not None:
            row.total = total
        if row.total:
            row.progress = min(100, int(100 * row.processed / row.total))
        if msg:
            entries = list(row.log or [])
            entries.append({"ts": _utcnow().isoformat(), "level": "info", "msg": msg})
            row.log = entries
        db.session.commit()

    def finish(self, result=None):
        row = self._row()
        row.status = "done"
        row.progress = 100
        row.result = result or {}
        row.finished_at = _utcnow()
        db.session.commit()

    def fail(self, error):
        row = self._row()
        row.status = "error"
        row.error = str(error)
        row.finished_at = _utcnow()
        db.session.commit()


def enqueue(job_type, fn, params=None, source_id=None):
    """Create a job row and run `fn(handle, **params)` in the background.

    Returns the job id immediately.
    """
    job = DiscoveryJob(type=job_type, status="queued", params=params or {}, source_id=source_id, log=[])
    db.session.add(job)
    db.session.commit()
    job_id = job.id

    app = current_app._get_current_object()

    def runner():
        with app.app_context():
            handle = JobHandle(job_id)
            try:
                fn(handle, **(params or {}))
            except Exception as exc:  # noqa: BLE001
                app.logger.exception("job %s failed", job_id)
                try:
                    handle.fail(exc)
                except Exception:
                    db.session.rollback()

    _executor.submit(runner)
    return job_id
