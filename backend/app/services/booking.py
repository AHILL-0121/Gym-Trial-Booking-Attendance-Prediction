"""Transaction-safe Booking Engine & FIFO Waitlist System.

Concurrency guarantees:
- On PostgreSQL: uses SELECT ... FOR UPDATE row locking on class_schedules.
- On SQLite: uses process-wide RLock + BEGIN IMMEDIATE + atomic conditional UPDATE
  (WHERE booked_count < max_capacity) backed by DB CheckConstraint(booked_count <= max_capacity).
  Even when 20 concurrent requests hit the last 3 spots, EXACTLY 3 succeed.
"""

from __future__ import annotations

import secrets
import threading
from datetime import date, datetime, time, timedelta, timezone
from typing import List, Optional
from zoneinfo import ZoneInfo

from fastapi import HTTPException, status
from sqlalchemy import func, select, text, update
from sqlalchemy.orm import Session, joinedload

from app.core.config import settings
from app.models.entities import (
    Booking,
    BookingHistory,
    ClassSchedule,
    HolidayClosure,
    TrialClass,
    User,
    Waitlist,
)
from app.models.enums import (
    BookingSource,
    BookingStatus,
    MessageType,
    ScheduleStatus,
    WaitlistStatus,
)
from app.services.audit import log_audit_event
from app.services.outbox import prepare_outbox_message

_SQLITE_WRITE_LOCK = threading.RLock()
_CODE_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"
_ACTIVE_UPCOMING_STATUSES = (
    BookingStatus.CONFIRMED.value,
    BookingStatus.CHECKED_IN.value,
    BookingStatus.WAITLISTED.value,
)


def _local_tz() -> ZoneInfo:
    try:
        return ZoneInfo(settings.TIMEZONE)
    except Exception:
        return ZoneInfo("UTC")


def _now_utc() -> datetime:
    return datetime.now(timezone.utc)


def _to_utc(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def schedule_start_utc(schedule: ClassSchedule) -> datetime:
    local_dt = datetime.combine(schedule.session_date, schedule.start_time, tzinfo=_local_tz())
    return local_dt.astimezone(timezone.utc)


def schedule_end_utc(schedule: ClassSchedule) -> datetime:
    end_date = schedule.session_date
    if schedule.end_time <= schedule.start_time:
        end_date = end_date + timedelta(days=1)
    local_dt = datetime.combine(end_date, schedule.end_time, tzinfo=_local_tz())
    return local_dt.astimezone(timezone.utc)


def _generate_unique_booking_code(db: Session) -> str:
    for _ in range(25):
        code = "APX-" + "".join(secrets.choice(_CODE_ALPHABET) for _ in range(6))
        exists = db.execute(select(Booking.id).where(Booking.booking_code == code)).scalar_one_or_none()
        if exists is None:
            return code
    raise RuntimeError("Could not generate a unique booking code.")


def _begin_write_guard(db: Session) -> None:
    """Acquire exclusive write intent when running on SQLite."""
    if settings.is_sqlite and not db.in_transaction():
        db.execute(text("BEGIN IMMEDIATE"))


def _with_lock_context():
    if settings.is_sqlite:
        return _SQLITE_WRITE_LOCK
    return _NullContext()


class _NullContext:
    def __enter__(self):
        return self

    def __exit__(self, *_args):
        return False


def _lock_schedule(db: Session, schedule_id: int) -> Optional[ClassSchedule]:
    stmt = (
        select(ClassSchedule)
        .options(joinedload(ClassSchedule.trial_class), joinedload(ClassSchedule.trainer))
        .where(ClassSchedule.id == schedule_id)
    )
    if not settings.is_sqlite:
        stmt = stmt.with_for_update()
    return db.execute(stmt).scalar_one_or_none()


def _is_holiday_date(db: Session, target_date: date) -> Optional[HolidayClosure]:
    return db.execute(
        select(HolidayClosure).where(HolidayClosure.closure_date == target_date)
    ).scalar_one_or_none()


def _check_cutoff_allowed(schedule: ClassSchedule, now_utc: Optional[datetime] = None) -> tuple[bool, str]:
    now = _to_utc(now_utc or _now_utc())
    start_dt = schedule_start_utc(schedule)
    cutoff_hours = settings.BOOKING_CHANGE_CUTOFF_HOURS
    remaining = start_dt - now
    if remaining < timedelta(hours=cutoff_hours):
        return (
            False,
            f"Changes and cancellations are allowed only until {cutoff_hours} hours before the class starts.",
        )
    return True, f"You can reschedule or cancel until {cutoff_hours} hours before the class starts."


def _has_upcoming_booking(
    db: Session,
    mobile_number: str,
    *,
    exclude_booking_id: Optional[int] = None,
    now_utc: Optional[datetime] = None,
) -> Optional[Booking]:
    now = _to_utc(now_utc or _now_utc())
    stmt = (
        select(Booking)
        .options(joinedload(Booking.schedule))
        .join(ClassSchedule, Booking.schedule_id == ClassSchedule.id)
        .where(
            Booking.mobile_number == mobile_number,
            Booking.status.in_(_ACTIVE_UPCOMING_STATUSES),
        )
    )
    if exclude_booking_id is not None:
        stmt = stmt.where(Booking.id != exclude_booking_id)

    candidates = db.execute(stmt).scalars().all()
    for booking in candidates:
        if schedule_end_utc(booking.schedule) > now:
            return booking
    return None


def _promote_next_waitlist_in_tx(
    db: Session,
    schedule: ClassSchedule,
    now_utc: datetime,
    *,
    free_seat_if_empty: bool,
) -> Optional[Waitlist]:
    """Promote the next FIFO waiting entry for a held seat, or release seat if none waiting."""
    next_entry = db.execute(
        select(Waitlist)
        .where(
            Waitlist.schedule_id == schedule.id,
            Waitlist.status == WaitlistStatus.WAITING.value,
        )
        .order_by(Waitlist.position.asc(), Waitlist.id.asc())
        .limit(1)
    ).scalar_one_or_none()

    if next_entry is None:
        if free_seat_if_empty:
            db.execute(
                update(ClassSchedule)
                .where(ClassSchedule.id == schedule.id, ClassSchedule.booked_count > 0)
                .values(booked_count=ClassSchedule.booked_count - 1)
            )
            db.refresh(schedule)
        return None

    hold_minutes = settings.WAITLIST_OFFER_HOLD_MINUTES
    expires_at = now_utc + timedelta(minutes=hold_minutes)
    next_entry.status = WaitlistStatus.OFFERED.value
    next_entry.offered_at = now_utc
    next_entry.offer_expires_at = expires_at

    linked_booking: Optional[Booking] = None
    if next_entry.booking_id is not None:
        linked_booking = db.execute(
            select(Booking).where(Booking.id == next_entry.booking_id)
        ).scalar_one_or_none()
        if linked_booking is not None:
            db.add(
                BookingHistory(
                    booking_id=linked_booking.id,
                    from_status=BookingStatus.WAITLISTED.value,
                    to_status=BookingStatus.WAITLISTED.value,
                    note=(
                        f"Waitlist offer sent (FIFO #{next_entry.position}). "
                        f"Held for {hold_minutes} minutes until {expires_at.isoformat()}."
                    ),
                )
            )

    code_hint = f" (code {linked_booking.booking_code})" if linked_booking else ""
    dedupe_key = f"waitlist_offer:{next_entry.id}:{int(now_utc.timestamp())}"
    cls_name = schedule.trial_class.name if schedule.trial_class else "Trial Class"
    prepare_outbox_message(
        db,
        booking=linked_booking,
        recipient_mobile=next_entry.mobile_number,
        recipient_name=next_entry.visitor_name,
        opt_in_reminders=next_entry.opt_in_reminders,
        message_type=MessageType.WAITLIST_OFFER,
        dedupe_key=dedupe_key,
        draft_body=(
            f"Hi {next_entry.visitor_name}, a spot opened up in {cls_name} on "
            f"{schedule.session_date} at {schedule.start_time.strftime('%H:%M')}! "
            f"Accept your offer within {hold_minutes} minutes{code_hint}."
        ),
        scheduled_for=now_utc,
    )
    db.flush()
    return next_entry


def expire_waitlist_offers(
    db: Session,
    *,
    schedule_id: Optional[int] = None,
    now_utc: Optional[datetime] = None,
    commit: bool = True,
) -> dict:
    """Expire overdue 30-minute waitlist offers, promoting the next FIFO visitor or freeing the seat."""
    now = _to_utc(now_utc or _now_utc())
    expired_count = 0
    promoted_count = 0

    with _with_lock_context():
        stmt = (
            select(Waitlist)
            .where(Waitlist.status == WaitlistStatus.OFFERED.value)
            .order_by(Waitlist.offer_expires_at.asc(), Waitlist.id.asc())
        )
        if schedule_id is not None:
            stmt = stmt.where(Waitlist.schedule_id == schedule_id)

        offered_rows = db.execute(stmt).scalars().all()
        for entry in offered_rows:
            if entry.offer_expires_at is None:
                continue
            if _to_utc(entry.offer_expires_at) > now:
                continue

            schedule = _lock_schedule(db, entry.schedule_id)
            if schedule is None:
                continue

            entry.status = WaitlistStatus.EXPIRED.value
            entry.responded_at = now
            expired_count += 1

            if entry.booking_id is not None:
                b = db.execute(select(Booking).where(Booking.id == entry.booking_id)).scalar_one_or_none()
                if b is not None and b.status == BookingStatus.WAITLISTED.value:
                    b.status = BookingStatus.CANCELLED.value
                    b.cancelled_at = now
                    b.cancellation_reason = (
                        f"Waitlist offer expired after {settings.WAITLIST_OFFER_HOLD_MINUTES} minutes."
                    )
                    db.add(
                        BookingHistory(
                            booking_id=b.id,
                            from_status=BookingStatus.WAITLISTED.value,
                            to_status=BookingStatus.CANCELLED.value,
                            note=b.cancellation_reason,
                        )
                    )

            promoted = _promote_next_waitlist_in_tx(db, schedule, now, free_seat_if_empty=True)
            if promoted is not None:
                promoted_count += 1

        if commit and (expired_count > 0 or promoted_count > 0):
            db.commit()
        elif not commit:
            db.flush()

    return {"expired": expired_count, "promoted": promoted_count}


def create_confirmed_booking(
    db: Session,
    *,
    schedule_id: int,
    visitor_name: str,
    mobile_number: str,
    age_group: str,
    fitness_goal: str,
    opt_in_reminders: bool,
    booking_source: BookingSource = BookingSource.WEB,
    actor: Optional[User] = None,
    now_utc: Optional[datetime] = None,
) -> Booking:
    """Create a confirmed trial booking with strict concurrency and business-rule checks."""
    now = _to_utc(now_utc or _now_utc())

    with _with_lock_context():
        _begin_write_guard(db)
        # First expire any stale 30-min holds on this schedule
        expire_waitlist_offers(db, schedule_id=schedule_id, now_utc=now, commit=False)

        schedule = _lock_schedule(db, schedule_id)
        if schedule is None:
            db.rollback()
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Trial class slot not found.")

        holiday = _is_holiday_date(db, schedule.session_date)
        if schedule.is_holiday_affected or schedule.status == ScheduleStatus.CANCELLED_HOLIDAY.value or holiday:
            reason = holiday.title if holiday else "Holiday closure"
            db.rollback()
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"Bookings are closed on {schedule.session_date} ({reason}).",
            )

        if schedule.status != ScheduleStatus.SCHEDULED.value:
            db.rollback()
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="This trial class slot is no longer open for booking.",
            )

        if schedule_start_utc(schedule) <= now:
            db.rollback()
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Cannot book a trial slot that has already started.",
            )

        existing_upcoming = _has_upcoming_booking(db, mobile_number, now_utc=now)
        if existing_upcoming is not None:
            db.rollback()
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=(
                    f"Mobile number {mobile_number} already has an upcoming trial booking "
                    f"(code {existing_upcoming.booking_code}). Only one upcoming trial is allowed per mobile number."
                ),
            )

        # Atomic conditional seat reservation — guarantees ZERO overbooking even under race conditions.
        upd = db.execute(
            update(ClassSchedule)
            .where(
                ClassSchedule.id == schedule_id,
                ClassSchedule.status == ScheduleStatus.SCHEDULED.value,
                ClassSchedule.is_holiday_affected.is_(False),
                ClassSchedule.booked_count < ClassSchedule.max_capacity,
            )
            .values(booked_count=ClassSchedule.booked_count + 1)
        )
        if upd.rowcount != 1:
            db.rollback()
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="This class slot is currently full. You can join the waitlist instead.",
            )

        local_today = now.astimezone(_local_tz()).date()
        lead_time_days = max(0, (schedule.session_date - local_today).days)
        code = _generate_unique_booking_code(db)

        booking = Booking(
            booking_code=code,
            schedule_id=schedule.id,
            visitor_name=visitor_name,
            mobile_number=mobile_number,
            age_group=age_group,
            fitness_goal=fitness_goal,
            opt_in_reminders=opt_in_reminders,
            status=BookingStatus.CONFIRMED.value,
            booking_source=booking_source.value,
            lead_time_days=lead_time_days,
            booked_at=now,
        )
        db.add(booking)
        db.flush()

        db.add(
            BookingHistory(
                booking_id=booking.id,
                from_status=None,
                to_status=BookingStatus.CONFIRMED.value,
                changed_by_user_id=actor.id if actor else None,
                note=f"Trial booking confirmed via {booking_source.value}.",
                created_at=now,
            )
        )

        cls_name = schedule.trial_class.name if schedule.trial_class else "Trial Class"
        prepare_outbox_message(
            db,
            booking=booking,
            recipient_mobile=mobile_number,
            recipient_name=visitor_name,
            opt_in_reminders=opt_in_reminders,
            message_type=MessageType.BOOKING_CONFIRMATION,
            dedupe_key=f"booking_confirmation:{booking.id}",
            draft_body=(
                f"Hi {visitor_name}, your APEX PULSE {cls_name} trial is confirmed for "
                f"{schedule.session_date} at {schedule.start_time.strftime('%H:%M')}. "
                f"Booking code: {code}. Please arrive 10 minutes early!"
            ),
            scheduled_for=now,
        )

        log_audit_event(
            db,
            action="booking.created",
            entity_type="booking",
            entity_id=booking.booking_code,
            actor=actor,
            actor_role=actor.role.name if actor and actor.role else "visitor",
            details={
                "schedule_id": schedule.id,
                "class_name": cls_name,
                "mobile_number": mobile_number,
                "opt_in_reminders": opt_in_reminders,
            },
            commit=False,
        )

        db.commit()
        db.refresh(booking)
        return _load_booking_full(db, booking.booking_code)


def join_waitlist(
    db: Session,
    *,
    schedule_id: int,
    visitor_name: str,
    mobile_number: str,
    age_group: str,
    fitness_goal: str,
    opt_in_reminders: bool,
    now_utc: Optional[datetime] = None,
) -> tuple[Booking, Waitlist]:
    """Add a visitor to the FIFO waitlist for a full upcoming slot."""
    now = _to_utc(now_utc or _now_utc())

    with _with_lock_context():
        _begin_write_guard(db)
        expire_waitlist_offers(db, schedule_id=schedule_id, now_utc=now, commit=False)

        schedule = _lock_schedule(db, schedule_id)
        if schedule is None:
            db.rollback()
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Trial class slot not found.")

        holiday = _is_holiday_date(db, schedule.session_date)
        if schedule.is_holiday_affected or schedule.status == ScheduleStatus.CANCELLED_HOLIDAY.value or holiday:
            db.rollback()
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Waitlist is closed on holiday closure dates.",
            )

        if schedule.status != ScheduleStatus.SCHEDULED.value or schedule_start_utc(schedule) <= now:
            db.rollback()
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="This slot is no longer open for waitlisting.",
            )

        if schedule.booked_count < schedule.max_capacity:
            db.rollback()
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Places are still available in this slot. Please book directly instead of joining the waitlist.",
            )

        existing_upcoming = _has_upcoming_booking(db, mobile_number, now_utc=now)
        if existing_upcoming is not None:
            db.rollback()
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=(
                    f"Mobile number {mobile_number} already has an active upcoming booking or waitlist entry "
                    f"(code {existing_upcoming.booking_code})."
                ),
            )

        max_pos = db.execute(
            select(func.coalesce(func.max(Waitlist.position), 0)).where(
                Waitlist.schedule_id == schedule.id
            )
        ).scalar_one()
        next_pos = int(max_pos) + 1

        local_today = now.astimezone(_local_tz()).date()
        lead_time_days = max(0, (schedule.session_date - local_today).days)
        code = _generate_unique_booking_code(db)

        booking = Booking(
            booking_code=code,
            schedule_id=schedule.id,
            visitor_name=visitor_name,
            mobile_number=mobile_number,
            age_group=age_group,
            fitness_goal=fitness_goal,
            opt_in_reminders=opt_in_reminders,
            status=BookingStatus.WAITLISTED.value,
            booking_source=BookingSource.WEB.value,
            lead_time_days=lead_time_days,
            booked_at=now,
        )
        db.add(booking)
        db.flush()

        waitlist_entry = Waitlist(
            booking_id=booking.id,
            schedule_id=schedule.id,
            visitor_name=visitor_name,
            mobile_number=mobile_number,
            age_group=age_group,
            fitness_goal=fitness_goal,
            opt_in_reminders=opt_in_reminders,
            position=next_pos,
            status=WaitlistStatus.WAITING.value,
        )
        db.add(waitlist_entry)
        db.flush()

        db.add(
            BookingHistory(
                booking_id=booking.id,
                from_status=None,
                to_status=BookingStatus.WAITLISTED.value,
                note=f"Joined FIFO waitlist at position #{next_pos}.",
                created_at=now,
            )
        )

        log_audit_event(
            db,
            action="waitlist.joined",
            entity_type="waitlist",
            entity_id=str(waitlist_entry.id),
            actor_role="visitor",
            details={"booking_code": code, "schedule_id": schedule.id, "position": next_pos},
            commit=False,
        )

        db.commit()
        db.refresh(booking)
        db.refresh(waitlist_entry)
        return _load_booking_full(db, booking.booking_code), waitlist_entry


def accept_waitlist_offer(
    db: Session,
    *,
    booking_code: str,
    now_utc: Optional[datetime] = None,
) -> Booking:
    """Accept an active 30-minute held waitlist offer, converting it to Confirmed."""
    now = _to_utc(now_utc or _now_utc())
    normalized_code = booking_code.strip().upper()

    with _with_lock_context():
        _begin_write_guard(db)
        booking = db.execute(
            select(Booking).where(Booking.booking_code == normalized_code)
        ).scalar_one_or_none()
        if booking is None:
            db.rollback()
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Booking code not found.")

        # Expire stale offers first (may expire this very offer if past 30 min)
        expire_waitlist_offers(db, schedule_id=booking.schedule_id, now_utc=now, commit=False)
        db.refresh(booking)

        wl = db.execute(
            select(Waitlist).where(Waitlist.booking_id == booking.id)
        ).scalar_one_or_none()
        if wl is None:
            db.rollback()
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="This booking is not on a waitlist.")

        if wl.status == WaitlistStatus.EXPIRED.value:
            db.commit()
            raise HTTPException(
                status_code=status.HTTP_410_GONE,
                detail="Your 30-minute waitlist offer has expired and been offered to the next person.",
            )

        if wl.status != WaitlistStatus.OFFERED.value:
            db.rollback()
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"Waitlist offer cannot be accepted in status '{wl.status}'.",
            )

        other = _has_upcoming_booking(db, booking.mobile_number, exclude_booking_id=booking.id, now_utc=now)
        if other is not None:
            db.rollback()
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"Mobile number already holds another upcoming booking ({other.booking_code}).",
            )

        wl.status = WaitlistStatus.ACCEPTED.value
        wl.responded_at = now
        booking.status = BookingStatus.CONFIRMED.value
        # Seat was already held in ClassSchedule.booked_count when offered — no increment needed!

        db.add(
            BookingHistory(
                booking_id=booking.id,
                from_status=BookingStatus.WAITLISTED.value,
                to_status=BookingStatus.CONFIRMED.value,
                note="Waitlist offer accepted within 30-minute hold window.",
                created_at=now,
            )
        )

        schedule = _lock_schedule(db, booking.schedule_id)
        cls_name = schedule.trial_class.name if schedule and schedule.trial_class else "Trial Class"
        prepare_outbox_message(
            db,
            booking=booking,
            recipient_mobile=booking.mobile_number,
            recipient_name=booking.visitor_name,
            opt_in_reminders=booking.opt_in_reminders,
            message_type=MessageType.BOOKING_CONFIRMATION,
            dedupe_key=f"booking_confirmation:{booking.id}",
            draft_body=(
                f"Hi {booking.visitor_name}, your waitlisted spot in {cls_name} "
                f"({schedule.session_date} at {schedule.start_time.strftime('%H:%M')}) is now CONFIRMED! "
                f"Booking code: {booking.booking_code}."
            ),
            scheduled_for=now,
        )

        log_audit_event(
            db,
            action="waitlist.accepted",
            entity_type="booking",
            entity_id=booking.booking_code,
            actor_role="visitor",
            details={"waitlist_id": wl.id, "schedule_id": booking.schedule_id},
            commit=False,
        )

        db.commit()
        return _load_booking_full(db, booking.booking_code)


def cancel_booking(
    db: Session,
    *,
    booking_code: str,
    reason: str = "Visitor requested cancellation",
    actor: Optional[User] = None,
    now_utc: Optional[datetime] = None,
    enforce_cutoff: bool = True,
) -> Booking:
    """Cancel a confirmed or waitlisted booking, promoting the next FIFO waitlist entry if held."""
    now = _to_utc(now_utc or _now_utc())
    normalized_code = booking_code.strip().upper()

    with _with_lock_context():
        _begin_write_guard(db)
        booking = db.execute(
            select(Booking).where(Booking.booking_code == normalized_code)
        ).scalar_one_or_none()
        if booking is None:
            db.rollback()
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Booking code not found.")

        schedule = _lock_schedule(db, booking.schedule_id)
        if schedule is None:
            db.rollback()
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Linked class schedule not found.")

        if booking.status == BookingStatus.CANCELLED.value:
            db.rollback()
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="This booking is already cancelled.")

        if booking.status in (BookingStatus.ATTENDED.value, BookingStatus.NO_SHOW.value, BookingStatus.CHECKED_IN.value):
            db.rollback()
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"Cannot cancel a booking in status '{booking.status}'.",
            )

        if enforce_cutoff and booking.status == BookingStatus.CONFIRMED.value:
            allowed, msg = _check_cutoff_allowed(schedule, now_utc=now)
            if not allowed:
                db.rollback()
                raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=msg)

        old_status = booking.status
        booking.status = BookingStatus.CANCELLED.value
        booking.cancelled_at = now
        booking.cancellation_reason = reason

        db.add(
            BookingHistory(
                booking_id=booking.id,
                from_status=old_status,
                to_status=BookingStatus.CANCELLED.value,
                changed_by_user_id=actor.id if actor else None,
                note=reason,
                created_at=now,
            )
        )

        # Expire stale offers first
        expire_waitlist_offers(db, schedule_id=schedule.id, now_utc=now, commit=False)

        if old_status == BookingStatus.CONFIRMED.value:
            # Either keep seat held for FIFO #1 waiting visitor OR decrement booked_count
            _promote_next_waitlist_in_tx(db, schedule, now, free_seat_if_empty=True)
        elif old_status == BookingStatus.WAITLISTED.value:
            wl = db.execute(select(Waitlist).where(Waitlist.booking_id == booking.id)).scalar_one_or_none()
            if wl is not None:
                was_offered = wl.status == WaitlistStatus.OFFERED.value
                wl.status = WaitlistStatus.CANCELLED.value
                wl.responded_at = now
                if was_offered:
                    _promote_next_waitlist_in_tx(db, schedule, now, free_seat_if_empty=True)

        log_audit_event(
            db,
            action="booking.cancelled",
            entity_type="booking",
            entity_id=booking.booking_code,
            actor=actor,
            actor_role=actor.role.name if actor and actor.role else "visitor",
            details={"old_status": old_status, "reason": reason, "schedule_id": schedule.id},
            commit=False,
        )

        db.commit()
        return _load_booking_full(db, booking.booking_code)


def reschedule_booking(
    db: Session,
    *,
    booking_code: str,
    new_schedule_id: int,
    actor: Optional[User] = None,
    now_utc: Optional[datetime] = None,
) -> Booking:
    """Reschedule a confirmed booking to another open slot while respecting the 2-hour cutoff."""
    now = _to_utc(now_utc or _now_utc())
    normalized_code = booking_code.strip().upper()

    with _with_lock_context():
        _begin_write_guard(db)
        booking = db.execute(
            select(Booking).where(Booking.booking_code == normalized_code)
        ).scalar_one_or_none()
        if booking is None:
            db.rollback()
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Booking code not found.")

        if booking.status != BookingStatus.CONFIRMED.value:
            db.rollback()
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Only confirmed bookings can be rescheduled.",
            )

        if booking.schedule_id == new_schedule_id:
            db.rollback()
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Please choose a different time slot to reschedule.",
            )

        old_schedule = _lock_schedule(db, booking.schedule_id)
        if old_schedule is None:
            db.rollback()
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Original slot not found.")

        allowed, msg = _check_cutoff_allowed(old_schedule, now_utc=now)
        if not allowed:
            db.rollback()
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=msg)

        expire_waitlist_offers(db, schedule_id=new_schedule_id, now_utc=now, commit=False)
        new_schedule = _lock_schedule(db, new_schedule_id)
        if new_schedule is None:
            db.rollback()
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Target class slot not found.")

        holiday = _is_holiday_date(db, new_schedule.session_date)
        if new_schedule.is_holiday_affected or new_schedule.status == ScheduleStatus.CANCELLED_HOLIDAY.value or holiday:
            db.rollback()
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Cannot reschedule onto a holiday closure date.",
            )

        if new_schedule.status != ScheduleStatus.SCHEDULED.value or schedule_start_utc(new_schedule) <= now:
            db.rollback()
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Target slot is no longer available.",
            )

        # Atomically claim a seat in the target slot BEFORE releasing the old slot
        claim = db.execute(
            update(ClassSchedule)
            .where(
                ClassSchedule.id == new_schedule_id,
                ClassSchedule.status == ScheduleStatus.SCHEDULED.value,
                ClassSchedule.is_holiday_affected.is_(False),
                ClassSchedule.booked_count < ClassSchedule.max_capacity,
            )
            .values(booked_count=ClassSchedule.booked_count + 1)
        )
        if claim.rowcount != 1:
            db.rollback()
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="The selected new slot is full. Please choose another time slot.",
            )

        old_schedule_id = old_schedule.id
        booking.rescheduled_from_schedule_id = old_schedule_id
        booking.schedule_id = new_schedule.id
        local_today = now.astimezone(_local_tz()).date()
        booking.lead_time_days = max(0, (new_schedule.session_date - local_today).days)

        # Release old seat (or promote FIFO waitlist on old slot!)
        expire_waitlist_offers(db, schedule_id=old_schedule_id, now_utc=now, commit=False)
        _promote_next_waitlist_in_tx(db, old_schedule, now, free_seat_if_empty=True)

        db.add(
            BookingHistory(
                booking_id=booking.id,
                from_status=BookingStatus.CONFIRMED.value,
                to_status=BookingStatus.CONFIRMED.value,
                changed_by_user_id=actor.id if actor else None,
                note=(
                    f"Rescheduled from {old_schedule.session_date} {old_schedule.start_time.strftime('%H:%M')} "
                    f"to {new_schedule.session_date} {new_schedule.start_time.strftime('%H:%M')}."
                ),
                created_at=now,
            )
        )

        cls_name = new_schedule.trial_class.name if new_schedule.trial_class else "Trial Class"
        prepare_outbox_message(
            db,
            booking=booking,
            recipient_mobile=booking.mobile_number,
            recipient_name=booking.visitor_name,
            opt_in_reminders=booking.opt_in_reminders,
            message_type=MessageType.BOOKING_CONFIRMATION,
            dedupe_key=f"booking_rescheduled:{booking.id}:{new_schedule.id}:{int(now.timestamp())}",
            draft_body=(
                f"Hi {booking.visitor_name}, your APEX PULSE {cls_name} trial has been rescheduled to "
                f"{new_schedule.session_date} at {new_schedule.start_time.strftime('%H:%M')}. "
                f"Booking code: {booking.booking_code}."
            ),
            scheduled_for=now,
        )

        log_audit_event(
            db,
            action="booking.rescheduled",
            entity_type="booking",
            entity_id=booking.booking_code,
            actor=actor,
            actor_role=actor.role.name if actor and actor.role else "visitor",
            details={"from_schedule_id": old_schedule_id, "to_schedule_id": new_schedule.id},
            commit=False,
        )

        db.commit()
        return _load_booking_full(db, booking.booking_code)


def _load_booking_full(db: Session, booking_code: str) -> Booking:
    booking = db.execute(
        select(Booking)
        .options(
            joinedload(Booking.schedule).joinedload(ClassSchedule.trial_class),
            joinedload(Booking.schedule).joinedload(ClassSchedule.trainer),
            joinedload(Booking.history),
        )
        .where(Booking.booking_code == booking_code.strip().upper())
    ).unique().scalar_one_or_none()
    if booking is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Booking code not found.")
    return booking


def lookup_booking(db: Session, booking_code: str) -> tuple[Booking, Optional[Waitlist], bool, str]:
    normalized_code = booking_code.strip().upper()
    if len(normalized_code) < 4:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Enter a valid booking code.")

    booking_preview = db.execute(
        select(Booking).where(Booking.booking_code == normalized_code)
    ).scalar_one_or_none()
    if booking_preview is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Booking code not found.")

    # Ensure waitlist expiry state is fresh before displaying lookup result
    expire_waitlist_offers(db, schedule_id=booking_preview.schedule_id, commit=True)

    booking = _load_booking_full(db, normalized_code)
    wl = db.execute(select(Waitlist).where(Waitlist.booking_id == booking.id)).scalar_one_or_none()
    can_modify, msg = _check_cutoff_allowed(booking.schedule)
    if booking.status not in (BookingStatus.CONFIRMED.value, BookingStatus.WAITLISTED.value):
        can_modify = False
        msg = f"This booking is {booking.status.replace('_', ' ')} and cannot be modified."
    elif booking.status == BookingStatus.WAITLISTED.value:
        can_modify = True
        msg = (
            "You have an active 30-minute offer — accept it before expiry!"
            if (wl and wl.status == WaitlistStatus.OFFERED.value)
            else "You can leave the waitlist at any time."
        )
    return booking, wl, can_modify, msg


def list_upcoming_slots(
    db: Session,
    *,
    class_slug: Optional[str] = None,
    session_date: Optional[date] = None,
    days_ahead: int = 14,
) -> List[dict]:
    expire_waitlist_offers(db, commit=True)
    now = _now_utc()
    today = now.astimezone(_local_tz()).date()
    end_date = today + timedelta(days=days_ahead)

    stmt = (
        select(ClassSchedule)
        .options(
            joinedload(ClassSchedule.trial_class),
            joinedload(ClassSchedule.trainer),
        )
        .join(TrialClass, ClassSchedule.trial_class_id == TrialClass.id)
        .where(
            ClassSchedule.session_date >= today,
            ClassSchedule.session_date <= end_date,
        )
        .order_by(ClassSchedule.session_date.asc(), ClassSchedule.start_time.asc())
    )
    if class_slug:
        stmt = stmt.where(TrialClass.slug == class_slug.strip().lower())
    if session_date:
        stmt = stmt.where(ClassSchedule.session_date == session_date)

    schedules = db.execute(stmt).scalars().all()
    holiday_dates = set(db.execute(select(HolidayClosure.closure_date)).scalars().all())

    waitlist_counts = dict(
        db.execute(
            select(Waitlist.schedule_id, func.count(Waitlist.id))
            .where(Waitlist.status.in_([WaitlistStatus.WAITING.value, WaitlistStatus.OFFERED.value]))
            .group_by(Waitlist.schedule_id)
        ).all()
    )

    items: List[dict] = []
    for s in schedules:
        if schedule_end_utc(s) <= now:
            continue
        is_hol = s.is_holiday_affected or s.session_date in holiday_dates or s.status == ScheduleStatus.CANCELLED_HOLIDAY.value
        avail = 0 if is_hol else max(0, s.max_capacity - s.booked_count)
        items.append(
            {
                "id": s.id,
                "trial_class_id": s.trial_class_id,
                "class_name": s.trial_class.name,
                "class_slug": s.trial_class.slug,
                "class_description": s.trial_class.description,
                "trainer_id": s.trainer_id,
                "trainer_name": s.trainer.full_name,
                "trainer_specialization": s.trainer.specialization,
                "session_date": s.session_date,
                "start_time": s.start_time.strftime("%H:%M"),
                "end_time": s.end_time.strftime("%H:%M"),
                "max_capacity": s.max_capacity,
                "booked_count": s.booked_count,
                "available_places": avail,
                "status": "cancelled_holiday" if is_hol else s.status,
                "is_full": (avail == 0 and not is_hol),
                "is_holiday": is_hol,
                "waitlist_count": int(waitlist_counts.get(s.id, 0)),
            }
        )
    return items
