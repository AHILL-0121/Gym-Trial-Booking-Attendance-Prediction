"""Background jobs for reminders, auto no-show processing, waitlist expiry, and daily priority prep."""

from __future__ import annotations

import threading
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional

from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from app.core.config import settings
from app.models.entities import Booking, ClassSchedule
from app.models.enums import BookingStatus, MessageType, ScheduleStatus
from app.services.attendance import process_automatic_no_shows
from app.services.audit import log_audit_event
from app.services.booking import expire_waitlist_offers, schedule_start_utc
from app.services.outbox import prepare_outbox_message

_JOB_LOCK = threading.Lock()


def _now_utc(override: Optional[datetime] = None) -> datetime:
    if override is None:
        return datetime.now(timezone.utc)
    if override.tzinfo is None:
        return override.replace(tzinfo=timezone.utc)
    return override.astimezone(timezone.utc)


def _prepare_window_reminders(
    db: Session,
    *,
    message_type: MessageType,
    min_hours: float,
    max_hours: float,
    label: str,
    now_utc: Optional[datetime] = None,
) -> dict:
    now = _now_utc(now_utc)
    candidates = db.execute(
        select(Booking)
        .options(
            joinedload(Booking.schedule).joinedload(ClassSchedule.trial_class),
            joinedload(Booking.schedule).joinedload(ClassSchedule.trainer),
        )
        .join(ClassSchedule, Booking.schedule_id == ClassSchedule.id)
        .where(
            Booking.status == BookingStatus.CONFIRMED.value,
            ClassSchedule.status == ScheduleStatus.SCHEDULED.value,
            ClassSchedule.is_holiday_affected.is_(False),
        )
    ).scalars().all()

    created_pending = 0
    skipped_opt_out = 0
    deduped = 0

    for booking in candidates:
        start_dt = schedule_start_utc(booking.schedule)
        hours_until = (start_dt - now).total_seconds() / 3600.0
        if not (min_hours <= hours_until <= max_hours):
            continue

        dedupe_key = f"{message_type.value}:{booking.id}"
        cls_name = booking.schedule.trial_class.name
        trainer_name = booking.schedule.trainer.full_name
        draft = (
            f"Hi {booking.visitor_name}, friendly {label} reminder for your APEX PULSE "
            f"{cls_name} trial with {trainer_name} on {booking.schedule.session_date} "
            f"at {booking.schedule.start_time.strftime('%H:%M')}. Booking code: {booking.booking_code}."
        )
        entry, created = prepare_outbox_message(
            db,
            booking=booking,
            recipient_mobile=booking.mobile_number,
            recipient_name=booking.visitor_name,
            opt_in_reminders=booking.opt_in_reminders,
            message_type=message_type,
            dedupe_key=dedupe_key,
            draft_body=draft,
            scheduled_for=now,
        )
        if not created:
            deduped += 1
        elif not booking.opt_in_reminders:
            skipped_opt_out += 1
        else:
            created_pending += 1

    db.commit()
    return {
        "created_pending": created_pending,
        "skipped_opt_out": skipped_opt_out,
        "duplicates_prevented": deduped,
    }


def run_day_before_reminders(db: Session, *, now_utc: Optional[datetime] = None) -> dict:
    """Prepare 1-day-before reminder drafts for trials starting in 20–28 hours."""
    return _prepare_window_reminders(
        db,
        message_type=MessageType.REMINDER_1_DAY,
        min_hours=20.0,
        max_hours=28.0,
        label="tomorrow's",
        now_utc=now_utc,
    )


def run_three_hour_reminders(db: Session, *, now_utc: Optional[datetime] = None) -> dict:
    """Prepare 3-hour-before reminder drafts for trials starting in 2–4 hours."""
    return _prepare_window_reminders(
        db,
        message_type=MessageType.REMINDER_3_HOURS,
        min_hours=2.0,
        max_hours=4.0,
        label="3-hour",
        now_utc=now_utc,
    )


def run_auto_no_show_job(db: Session, *, now_utc: Optional[datetime] = None) -> dict:
    return process_automatic_no_shows(db, now_utc=now_utc, commit=True)


def run_waitlist_expiry_job(db: Session, *, now_utc: Optional[datetime] = None) -> dict:
    return expire_waitlist_offers(db, now_utc=now_utc, commit=True)


def run_daily_priority_prep_job(db: Session, *, now_utc: Optional[datetime] = None) -> dict:
    """Flag today & tomorrow confirmed bookings needing high-priority front-desk confirmation."""
    now = _now_utc(now_utc)
    cutoff_end = now + timedelta(hours=48)

    upcoming = db.execute(
        select(Booking)
        .options(joinedload(Booking.schedule))
        .join(ClassSchedule, Booking.schedule_id == ClassSchedule.id)
        .where(
            Booking.status == BookingStatus.CONFIRMED.value,
            ClassSchedule.status == ScheduleStatus.SCHEDULED.value,
        )
    ).scalars().all()

    total_next_48h = 0
    priority_flagged = 0
    for b in upcoming:
        start_dt = schedule_start_utc(b.schedule)
        if now <= start_dt <= cutoff_end:
            total_next_48h += 1
            if b.lead_time_days >= 5 or not b.opt_in_reminders:
                priority_flagged += 1

    log_audit_event(
        db,
        action="scheduler.daily_priority_prep",
        entity_type="system_job",
        entity_id="daily_priority_prep",
        actor_role="scheduler",
        details={
            "upcoming_48h_bookings": total_next_48h,
            "priority_calls_flagged": priority_flagged,
        },
        commit=True,
    )
    return {
        "upcoming_48h_bookings": total_next_48h,
        "priority_calls_flagged": priority_flagged,
    }


JOB_DEFINITIONS: Dict[str, Dict[str, Any]] = {
    "day_before_reminders": {
        "label": "Day-Before Reminders",
        "schedule": "Every 30 minutes",
        "description": "Prepares pending_review reminder drafts 20–28 hours before class (deduped & opt-out safe).",
        "handler": run_day_before_reminders,
    },
    "three_hour_reminders": {
        "label": "3-Hour Reminders",
        "schedule": "Every 15 minutes",
        "description": "Prepares pending_review reminder drafts 2–4 hours before class (deduped & opt-out safe).",
        "handler": run_three_hour_reminders,
    },
    "auto_no_show": {
        "label": "Automatic No-Show Sweep",
        "schedule": "Every 10 minutes",
        "description": "Marks unrecorded confirmed/checked-in bookings as no-show after class ends.",
        "handler": run_auto_no_show_job,
    },
    "waitlist_expiry": {
        "label": "Waitlist Offer Expiry",
        "schedule": "Every 2 minutes",
        "description": "Expires overdue 30-minute waitlist offers and promotes next FIFO visitor.",
        "handler": run_waitlist_expiry_job,
    },
    "daily_priority_prep": {
        "label": "Daily Priority Task Prep",
        "schedule": "Every 6 hours",
        "description": "Prepares high-priority front-desk confirmation call metrics for next 48 hours.",
        "handler": run_daily_priority_prep_job,
    },
}

_JOB_STATE: Dict[str, Dict[str, Any]] = {
    name: {
        "name": name,
        "label": meta["label"],
        "schedule": meta["schedule"],
        "description": meta["description"],
        "run_count": 0,
        "last_run_at": None,
        "last_status": "idle",
        "last_result": None,
        "last_error": None,
    }
    for name, meta in JOB_DEFINITIONS.items()
}


def execute_tracked_job(job_name: str, db: Session, *, now_utc: Optional[datetime] = None) -> dict:
    if job_name not in JOB_DEFINITIONS:
        raise ValueError(f"Unknown background job: {job_name}")

    handler = JOB_DEFINITIONS[job_name]["handler"]
    ran_at = datetime.now(timezone.utc).isoformat()
    try:
        result = handler(db, now_utc=now_utc)
        with _JOB_LOCK:
            st = _JOB_STATE[job_name]
            st["run_count"] += 1
            st["last_run_at"] = ran_at
            st["last_status"] = "ok"
            st["last_result"] = result
            st["last_error"] = None
        return dict(_JOB_STATE[job_name])
    except Exception as exc:
        with _JOB_LOCK:
            st = _JOB_STATE[job_name]
            st["run_count"] += 1
            st["last_run_at"] = ran_at
            st["last_status"] = "error"
            st["last_error"] = f"{type(exc).__name__}: {exc}"
        raise


def get_jobs_snapshot(scheduler_running: bool) -> dict:
    with _JOB_LOCK:
        jobs: List[dict] = [dict(v) for v in _JOB_STATE.values()]
    return {
        "scheduler_enabled": settings.SCHEDULER_ENABLED,
        "scheduler_running": scheduler_running,
        "jobs": jobs,
    }
