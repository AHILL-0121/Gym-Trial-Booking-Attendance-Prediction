"""APScheduler background runner attached cleanly to FastAPI lifespan."""

from __future__ import annotations

import logging
from typing import Optional

from apscheduler.schedulers.background import BackgroundScheduler

from app.core.config import settings
from app.db.session import SessionLocal
from app.services.jobs import execute_tracked_job

logger = logging.getLogger(__name__)

_scheduler: Optional[BackgroundScheduler] = None


def _run_in_session(job_name: str) -> None:
    db = SessionLocal()
    try:
        execute_tracked_job(job_name, db)
    except Exception:
        logger.exception("Background job '%s' failed", job_name)
    finally:
        db.close()


def is_scheduler_running() -> bool:
    return bool(_scheduler is not None and _scheduler.running)


def start_scheduler() -> None:
    global _scheduler
    if not settings.SCHEDULER_ENABLED:
        return
    if _scheduler is not None and _scheduler.running:
        return

    scheduler = BackgroundScheduler(timezone=settings.TIMEZONE)
    scheduler.add_job(_run_in_session, "interval", minutes=2, args=["waitlist_expiry"], id="waitlist_expiry", replace_existing=True, max_instances=1)
    scheduler.add_job(_run_in_session, "interval", minutes=10, args=["auto_no_show"], id="auto_no_show", replace_existing=True, max_instances=1)
    scheduler.add_job(_run_in_session, "interval", minutes=15, args=["three_hour_reminders"], id="three_hour_reminders", replace_existing=True, max_instances=1)
    scheduler.add_job(_run_in_session, "interval", minutes=30, args=["day_before_reminders"], id="day_before_reminders", replace_existing=True, max_instances=1)
    scheduler.add_job(_run_in_session, "interval", hours=6, args=["daily_priority_prep"], id="daily_priority_prep", replace_existing=True, max_instances=1)
    scheduler.start()
    _scheduler = scheduler


def stop_scheduler() -> None:
    global _scheduler
    if _scheduler is not None:
        try:
            _scheduler.shutdown(wait=False)
        finally:
            _scheduler = None
