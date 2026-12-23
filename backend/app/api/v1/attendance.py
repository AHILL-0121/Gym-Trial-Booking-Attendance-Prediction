"""Attendance management endpoints for Front Desk, Trainers, and Managers."""

from __future__ import annotations

from datetime import date
from typing import List, Optional

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, Field
from sqlalchemy import case, func, or_, select
from sqlalchemy.orm import Session, joinedload

from app.api.deps import require_roles
from app.db.session import get_db
from app.models.entities import Attendance, Booking, ClassSchedule, MessageOutbox, User
from app.models.enums import AttendanceStatus, BookingStatus, MessageStatus, RoleName
from app.services.attendance import check_in_booking, mark_attendance

router = APIRouter(prefix="/attendance", tags=["Attendance Management"])


class CheckInRequest(BaseModel):
    booking_code: str = Field(min_length=4, max_length=20)
    notes: str = Field(default="", max_length=255)


class AttendanceMarkRequest(BaseModel):
    booking_code: str = Field(min_length=4, max_length=20)
    status: AttendanceStatus
    notes: str = Field(default="", max_length=255)


@router.post("/check-in", summary="Check in a visitor using their booking code (Front Desk / Manager)")
def front_desk_check_in(
    payload: CheckInRequest,
    actor: User = Depends(require_roles(RoleName.FRONT_DESK, RoleName.MANAGER)),
    db: Session = Depends(get_db),
) -> dict:
    booking, att = check_in_booking(
        db,
        booking_code=payload.booking_code,
        actor=actor,
        notes=payload.notes,
    )
    return {
        "message": f"{booking.visitor_name} ({booking.booking_code}) checked in successfully.",
        "booking_code": booking.booking_code,
        "booking_status": booking.status,
        "attendance_status": att.status,
        "checked_in_at": att.checked_in_at.isoformat() if att.checked_in_at else None,
    }


@router.post("/mark", summary="Mark visitor Present (attended) or No-show (Trainer own class / Manager)")
def trainer_mark_attendance(
    payload: AttendanceMarkRequest,
    actor: User = Depends(require_roles(RoleName.TRAINER, RoleName.MANAGER)),
    db: Session = Depends(get_db),
) -> dict:
    booking, att = mark_attendance(
        db,
        booking_code=payload.booking_code,
        target_status=payload.status,
        actor=actor,
        notes=payload.notes,
    )
    return {
        "message": f"{booking.visitor_name} ({booking.booking_code}) marked as {att.status.replace('_', ' ')}.",
        "booking_code": booking.booking_code,
        "booking_status": booking.status,
        "attendance_status": att.status,
        "marked_at": att.marked_attended_at.isoformat() if att.marked_attended_at else None,
    }


@router.get("/today", summary="Today's bookings with search by code, mobile, or name (Front Desk / Manager)")
def list_today_bookings(
    q: Optional[str] = Query(default=None, description="Search by booking code, mobile number, or name"),
    scope: str = Query(default="upcoming", pattern="^(today|upcoming)$"),
    _actor: User = Depends(require_roles(RoleName.FRONT_DESK, RoleName.MANAGER)),
    db: Session = Depends(get_db),
) -> dict:
    today = date.today()
    stmt = (
        select(Booking)
        .options(
            joinedload(Booking.schedule).joinedload(ClassSchedule.trial_class),
            joinedload(Booking.schedule).joinedload(ClassSchedule.trainer),
            joinedload(Booking.attendance),
        )
        .join(ClassSchedule, Booking.schedule_id == ClassSchedule.id)
        .where(Booking.status != BookingStatus.CANCELLED.value)
    )
    if scope == "today":
        stmt = stmt.where(ClassSchedule.session_date == today)
    else:
        stmt = stmt.where(ClassSchedule.session_date >= today)

    if q and q.strip():
        needle = f"%{q.strip()}%"
        stmt = stmt.where(
            or_(
                Booking.booking_code.ilike(needle),
                Booking.mobile_number.ilike(needle),
                Booking.visitor_name.ilike(needle),
            )
        )

    rows = db.execute(
        stmt.order_by(ClassSchedule.session_date.asc(), ClassSchedule.start_time.asc(), Booking.id.asc()).limit(50)
    ).scalars().all()

    pending_outbox = int(
        db.execute(
            select(func.count(MessageOutbox.id)).where(
                MessageOutbox.status == MessageStatus.PENDING_REVIEW.value
            )
        ).scalar_one()
    )

    return {
        "scope": scope,
        "pending_outbox_count": pending_outbox,
        "bookings": [
            {
                "id": b.id,
                "booking_code": b.booking_code,
                "visitor_name": b.visitor_name,
                "mobile_number": b.mobile_number,
                "class_name": b.schedule.trial_class.name,
                "trainer_name": b.schedule.trainer.full_name,
                "session_date": b.schedule.session_date.isoformat(),
                "start_time": b.schedule.start_time.strftime("%H:%M"),
                "end_time": b.schedule.end_time.strftime("%H:%M"),
                "status": b.status,
                "attendance_status": b.attendance.status if b.attendance else None,
                "checked_in_at": b.attendance.checked_in_at.isoformat() if b.attendance and b.attendance.checked_in_at else None,
                "opt_in_reminders": b.opt_in_reminders,
            }
            for b in rows
        ],
    }


@router.get("/overview", summary="Manager attendance & message approval overview")
def attendance_overview(
    _manager: User = Depends(require_roles(RoleName.MANAGER)),
    db: Session = Depends(get_db),
) -> dict:
    status_counts = dict(
        db.execute(
            select(Booking.status, func.count(Booking.id)).group_by(Booking.status)
        ).all()
    )
    attended = int(status_counts.get(BookingStatus.ATTENDED.value, 0))
    no_show = int(status_counts.get(BookingStatus.NO_SHOW.value, 0))
    checked_in = int(status_counts.get(BookingStatus.CHECKED_IN.value, 0))
    confirmed = int(status_counts.get(BookingStatus.CONFIRMED.value, 0))
    cancelled = int(status_counts.get(BookingStatus.CANCELLED.value, 0))
    decided = attended + no_show
    show_up_rate = round((attended / decided) * 100, 1) if decided > 0 else 0.0

    msg_rows = dict(
        db.execute(
            select(MessageOutbox.status, func.count(MessageOutbox.id)).group_by(MessageOutbox.status)
        ).all()
    )

    return {
        "attendance": {
            "confirmed": confirmed,
            "checked_in": checked_in,
            "attended": attended,
            "no_show": no_show,
            "cancelled": cancelled,
            "show_up_rate_pct": show_up_rate,
            "no_show_rate_pct": round((no_show / decided) * 100, 1) if decided > 0 else 0.0,
            "attendance_records_total": int(db.execute(select(func.count(Attendance.id))).scalar_one()),
        },
        "messages": {
            "pending_review": int(msg_rows.get(MessageStatus.PENDING_REVIEW.value, 0)),
            "approved": int(msg_rows.get(MessageStatus.APPROVED.value, 0)),
            "sent": int(msg_rows.get(MessageStatus.SENT.value, 0)) + int(msg_rows.get(MessageStatus.LOGGED_SENT.value, 0)),
            "rejected": int(msg_rows.get(MessageStatus.REJECTED.value, 0)),
            "skipped_opt_out": int(msg_rows.get(MessageStatus.SKIPPED_OPT_OUT.value, 0)),
        },
    }
