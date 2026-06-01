"""APScheduler setup: Gmail reply polling + due follow-up processing.

Runs in-process inside the Flask app. Jobs push their own app context.
"""
from apscheduler.schedulers.background import BackgroundScheduler

from backend.app.common import get_setting

_scheduler = None


def start_scheduler(app):
    global _scheduler
    if _scheduler is not None:
        return _scheduler

    _scheduler = BackgroundScheduler(daemon=True)

    def poll_replies_job():
        with app.app_context():
            try:
                from backend.app.services.gmail import poll_replies
                poll_replies()
            except Exception as exc:  # never let the scheduler thread die
                app.logger.warning("reply poll failed: %s", exc)

    def follow_ups_job():
        with app.app_context():
            try:
                from backend.app.services.outreach import process_due_follow_ups
                process_due_follow_ups()
            except Exception as exc:
                app.logger.warning("follow-up processing failed: %s", exc)

    with app.app_context():
        poll_minutes = int(get_setting("gmail_poll_minutes", 3) or 3)

    _scheduler.add_job(poll_replies_job, "interval", minutes=poll_minutes, id="gmail_poll")
    _scheduler.add_job(follow_ups_job, "interval", minutes=10, id="follow_ups")
    _scheduler.start()
    app.logger.info("scheduler started (gmail poll every %dm)", poll_minutes)
    return _scheduler
