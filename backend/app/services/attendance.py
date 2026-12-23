"""Attendance management service: front-desk check-in, trainer marking, and auto no-show sweep."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Optional

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, joinedload

from app.models.entities import (
    Attendance,
    Booking,
    BookingHistory,
    ClassSchedule,
    User,
)
from app.models.enums import AttendanceStatus, BookingStatus, RoleName, ScheduleStatus
from app.services.audit import log_audit_event
from app.services.booking import schedule_end_utc


def _now_utc(override: Optional[datetime] = None) -> datetime:
    if override is None:
        return datetime.now(timezone.utc)
    if override.tzinfo is None:
        return override.replace(tzinfo=timezone.utc)
    return override.astimezone(timezone.utc)


def check_in_booking(
    db: Session,
    *,
    booking_code: str,
    actor: User,
    notes: str = "",
    now_utc: Optional[datetime] = None,
) -> tuple[Booking, Attendance]:
    """Check in a visitor at the front desk using their booking code."""
    now = _now_utc(now_utc)
    code = booking_code.strip().upper()
    if not code:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Enter a booking code.")

    booking = db.execute(
        select(Booking)
        .options(
            joinedload(Booking.schedule).joinedload(ClassSchedule.trial_class),
            joinedload(Booking.schedule).joinedload(ClassSchedule.trainer),
            joinedload(Booking.attendance),
        )
        .where(Booking.booking_code == code)
    ).scalar_one_or_none()

    if booking is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Booking code '{code}' not found.")

    if booking.status in (BookingStatus.CANCELLED.value, BookingStatus.WAITLISTED.value):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Cannot check in a booking with status '{booking.status}'.",
        )

    if booking.status == BookingStatus.NO_SHOW.value:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Cannot check in a booking already marked as no-show.",
        )

    if booking.attendance is not None and booking.attendance.status in (
        AttendanceStatus.CHECKED_IN.value,
        AttendanceStatus.ATTENDED.value,
    ):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Visitor {booking.visitor_name} ({code}) is already {booking.attendance.status.replace('_', ' ')}.",
        )

    old_status = booking.status
    booking.status = BookingStatus.CHECKED_IN.value

    if booking.attendance is None:
        att = Attendance(
            booking_id=booking.id,
            schedule_id=booking.schedule_id,
            status=AttendanceStatus.CHECKED_IN.value,
            checked_in_at=now,
            checked_in_by_user_id=actor.id,
            notes=notes.strip(),
        )
        db.add(att)
    else:
        att = booking.attendance
        att.status = AttendanceStatus.CHECKED_IN.value
        att.checked_in_at = now
        att.checked_in_by_user_id = actor.id
        if notes.strip():
            att.notes = notes.strip()

    db.add(
        BookingHistory(
            booking_id=booking.id,
            from_status=old_status,
            to_status=BookingStatus.CHECKED_IN.value,
            changed_by_user_id=actor.id,
            note=f"Checked in at front desk by {actor.full_name}.",
            created_at=now,
        )
    )

    log_audit_event(
        db,
        action="attendance.checked_in",
        entity_type="booking",
        entity_id=booking.booking_code,
        actor=actor,
        details={"schedule_id": booking.schedule_id, "visitor_name": booking.visitor_name},
        commit=False,
    )

    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Duplicate attendance record prevented.",
        ) from exc

    db.refresh(booking)
    db.refresh(att)
    return booking, att


def mark_attendance(
    db: Session,
    *,
    booking_code: str,
    target_status: AttendanceStatus,
    actor: User,
    notes: str = "",
    now_utc: Optional[datetime] = None,
) -> tuple[Booking, Attendance]:
    """Mark a visitor Present (ATTENDED) or No-show (NO_SHOW).

    Strictly enforces trainer ownership when invoked by a trainer.
    """
    if target_status not in (AttendanceStatus.ATTENDED, AttendanceStatus.NO_SHOW):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Attendance mark must be 'attended' or 'no_show'.",
        )

    now = _now_utc(now_utc)
    code = booking_code.strip().upper()
    booking = db.execute(
        select(Booking)
        .options(
            joinedload(Booking.schedule).joinedload(ClassSchedule.trial_class),
            joinedload(Booking.schedule).joinedload(ClassSchedule.trainer),
            joinedload(Booking.attendance),
        )
        .where(Booking.booking_code == code)
    ).scalar_one_or_none()

    if booking is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Booking code '{code}' not found.")

    # Enforce strict trainer isolation!
    if actor.role and actor.role.name == RoleName.TRAINER.value:
        if actor.trainer_profile is None or booking.schedule.trainer_id != actor.trainer_profile.id:
            log_audit_event(
                db,
                action="attendance.forbidden_cross_trainer",
                entity_type="booking",
                entity_id=booking.booking_code,
                actor=actor,
                details={
                    "booking_trainer_id": booking.schedule.trainer_id,
                    "actor_trainer_id": actor.trainer_profile.id if actor.trainer_profile else None,
                },
            )
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Trainers can only mark attendance for their own assigned classes.",
            )

    if booking.status in (BookingStatus.CANCELLED.value, BookingStatus.WAITLISTED.value):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Cannot mark attendance for a booking in status '{booking.status}'.",
        )

    # Prevent duplicate identical marking
    if booking.attendance is not None and booking.attendance.status == target_status.value:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Attendance for {code} is already marked as '{target_status.value.replace('_', ' ')}'.",
        )

    old_status = booking.status
    booking.status = (
        BookingStatus.ATTENDED.value
        if target_status == AttendanceStatus.ATTENDED
        else BookingStatus.NO_SHOW.value
    )

    if booking.attendance is None:
        att = Attendance(
            booking_id=booking.id,
            schedule_id=booking.schedule_id,
            status=target_status.value,
            checked_in_at=now if target_status == AttendanceStatus.ATTENDED else None,
            checked_in_by_user_id=actor.id if target_status == AttendanceStatus.ATTENDED else None,
            marked_attended_at=now,
            marked_by_user_id=actor.id,
            notes=notes.strip(),
        )
        db.add(att)
    else:
        att = booking.attendance
        att.status = target_status.value
        att.marked_attended_at = now
        att.marked_by_user_id = actor.id
        if target_status == AttendanceStatus.ATTENDED and att.checked_in_at is None:
            att.checked_in_at = now
            att.checked_in_by_user_id = actor.id
        if notes.strip():
            att.notes = notes.strip()

    label = "Present (Attended)" if target_status == AttendanceStatus.ATTENDED else "No-show"
    db.add(
        BookingHistory(
            booking_id=booking.id,
            from_status=old_status,
            to_status=booking.status,
            changed_by_user_id=actor.id,
            note=f"Marked {label} by {actor.full_name}.",
            created_at=now,
        )
    )

    log_audit_event(
        db,
        action=(
            "attendance.marked_present"
            if target_status == AttendanceStatus.ATTENDED
            else "attendance.marked_no_show"
        ),
        entity_type="booking",
        entity_id=booking.booking_code,
        actor=actor,
        details={"old_status": old_status, "new_status": booking.status, "schedule_id": booking.schedule_id},
        commit=False,
    )

    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Duplicate attendance record prevented.",
        ) from exc

    db.refresh(booking)
    db.refresh(att)
    return booking, att


def process_automatic_no_shows(
    db: Session,
    *,
    now_utc: Optional[datetime] = None,
    commit: bool = True,
) -> dict:
    """Auto-mark unrecorded confirmed/checked-in bookings as no_show once their class ends."""
    now = _now_utc(now_utc)

    candidates = db.execute(
        select(Booking)
        .options(joinedload(Booking.schedule), joinedload(Booking.attendance))
        .join(ClassSchedule, Booking.schedule_id == ClassSchedule.id)
        .where(
            Booking.status.in_([BookingStatus.CONFIRMED.value, BookingStatus.CHECKED_IN.value]),
            ClassSchedule.status != ScheduleStatus.CANCELLED_HOLIDAY.value,
        )
    ).scalars().all()

    marked_count = 0
    touched_schedule_ids: set[int] = set()

    for booking in candidates:
        if schedule_end_utc(booking.schedule) > now:
            continue

        old_status = booking.status
        booking.status = BookingStatus.NO_SHOW.value

        if booking.attendance is None:
            db.add(
                Attendance(
                    booking_id=booking.id,
                    schedule_id=booking.schedule_id,
                    status=AttendanceStatus.NO_SHOW.value,
                    notes="Automatically marked no-show after class completion.",
                )
            )
        else:
            booking.attendance.status = AttendanceStatus.NO_SHOW.value
            booking.attendance.notes = (
                booking.attendance.notes + " | Auto-marked no-show after class ended."
            ).strip(" |")

        db.add(
            BookingHistory(
                booking_id=booking.id,
                from_status=old_status,
                to_status=BookingStatus.NO_SHOW.value,
                note="Automatically marked no-show after class end time.",
                created_at=now,
            )
        )
        touched_schedule_ids.add(booking.schedule_id)
        marked_count += 1

    # Also mark completed past schedules
    schedules_completed = 0
    if touched_schedule_ids:
        scheds = db.execute(
            select(ClassSchedule).where(ClassSchedule.id.in_(touched_schedule_ids))
        ).scalars().all()
        for sched in scheds:
            if sched.status == ScheduleStatus.SCHEDULED.value and schedule_end_utc(sched) <= now:
                sched.status = ScheduleStatus.COMPLETED.value
                schedules_completed += 1

    if marked_count > 0:
        log_audit_event(
            db,
            action="attendance.auto_no_show_sweep",
            entity_type="system_job",
            entity_id="auto_no_show",
            actor_role="scheduler",
            details={"marked_no_show": marked_count, "schedules_completed": schedules_completed},
            commit=False,
        )

    if commit and (marked_count > 0 or schedules_completed > 0):
        db.commit()
    elif not commit:
        db.flush()

    return {"marked_no_show": marked_count, "schedules_completed": schedules_completed}
