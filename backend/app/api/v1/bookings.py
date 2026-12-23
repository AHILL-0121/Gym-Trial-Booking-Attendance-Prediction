"""Public API endpoints for trial classes, live slots, bookings, and FIFO waitlists."""

from __future__ import annotations

from datetime import date
from typing import List, Optional

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.models.entities import Booking, ClassSchedule, TrialClass, Waitlist
from app.models.enums import BookingSource, ScheduleStatus
from app.schemas.booking import (
    BookingCancelRequest,
    BookingCreateRequest,
    BookingDetailResponse,
    BookingHistoryItem,
    BookingRescheduleRequest,
    MessageResult,
    SlotSummary,
    TrialClassInfo,
    WaitlistActionRequest,
    WaitlistDetails,
    WaitlistJoinResponse,
)
from app.services.booking import (
    accept_waitlist_offer,
    cancel_booking,
    create_confirmed_booking,
    expire_waitlist_offers,
    join_waitlist,
    list_upcoming_slots,
    lookup_booking,
    reschedule_booking,
)

router = APIRouter(tags=["Public Booking & Waitlist"])


def _serialize_booking(
    booking: Booking,
    wl: Optional[Waitlist],
    can_modify: bool,
    modify_cutoff_message: str,
) -> BookingDetailResponse:
    sorted_history = sorted(booking.history, key=lambda h: (h.created_at, h.id))
    return BookingDetailResponse(
        id=booking.id,
        booking_code=booking.booking_code,
        schedule_id=booking.schedule_id,
        class_name=booking.schedule.trial_class.name,
        class_slug=booking.schedule.trial_class.slug,
        trainer_name=booking.schedule.trainer.full_name,
        session_date=booking.schedule.session_date,
        start_time=booking.schedule.start_time.strftime("%H:%M"),
        end_time=booking.schedule.end_time.strftime("%H:%M"),
        visitor_name=booking.visitor_name,
        mobile_number=booking.mobile_number,
        age_group=booking.age_group,
        fitness_goal=booking.fitness_goal,
        opt_in_reminders=booking.opt_in_reminders,
        status=booking.status,
        booking_source=booking.booking_source,
        lead_time_days=booking.lead_time_days,
        booked_at=booking.booked_at,
        cancelled_at=booking.cancelled_at,
        cancellation_reason=booking.cancellation_reason,
        can_modify=can_modify,
        modify_cutoff_message=modify_cutoff_message,
        waitlist=(
            WaitlistDetails(
                id=wl.id,
                position=wl.position,
                status=wl.status,
                offered_at=wl.offered_at,
                offer_expires_at=wl.offer_expires_at,
            )
            if wl is not None
            else None
        ),
        history=[BookingHistoryItem.model_validate(h) for h in sorted_history],
    )


@router.get("/classes", response_model=List[TrialClassInfo], summary="List active trial class categories")
def get_trial_classes(db: Session = Depends(get_db)) -> List[TrialClassInfo]:
    today = date.today()
    classes = db.execute(
        select(TrialClass).where(TrialClass.is_active.is_(True)).order_by(TrialClass.id)
    ).scalars().all()

    results: List[TrialClassInfo] = []
    for tc in classes:
        upcoming_slots = int(
            db.execute(
                select(func.count(ClassSchedule.id)).where(
                    ClassSchedule.trial_class_id == tc.id,
                    ClassSchedule.session_date >= today,
                    ClassSchedule.status == ScheduleStatus.SCHEDULED.value,
                    ClassSchedule.is_holiday_affected.is_(False),
                )
            ).scalar_one()
        )
        results.append(
            TrialClassInfo(
                id=tc.id,
                name=tc.name,
                slug=tc.slug,
                description=tc.description,
                default_duration_minutes=tc.default_duration_minutes,
                default_capacity=tc.default_capacity,
                upcoming_slots=upcoming_slots,
            )
        )
    return results


@router.get("/slots", response_model=List[SlotSummary], summary="List upcoming trial class slots with live availability")
def get_slots(
    class_slug: Optional[str] = Query(default=None),
    session_date: Optional[date] = Query(default=None),
    days_ahead: int = Query(default=14, ge=1, le=30),
    db: Session = Depends(get_db),
) -> List[SlotSummary]:
    items = list_upcoming_slots(
        db,
        class_slug=class_slug,
        session_date=session_date,
        days_ahead=days_ahead,
    )
    return [SlotSummary(**item) for item in items]


@router.post(
    "/bookings",
    response_model=MessageResult,
    status_code=status.HTTP_201_CREATED,
    summary="Book a free trial slot (overbooking-safe)",
)
def book_trial(
    payload: BookingCreateRequest,
    db: Session = Depends(get_db),
) -> MessageResult:
    booking = create_confirmed_booking(
        db,
        schedule_id=payload.schedule_id,
        visitor_name=payload.visitor_name,
        mobile_number=payload.mobile_number,
        age_group=payload.age_group,
        fitness_goal=payload.fitness_goal,
        opt_in_reminders=payload.opt_in_reminders,
        booking_source=BookingSource.WEB,
    )
    b, wl, can_mod, msg = lookup_booking(db, booking.booking_code)
    return MessageResult(
        message=f"Trial booked! Your unique booking code is {b.booking_code}.",
        booking=_serialize_booking(b, wl, can_mod, msg),
    )


@router.get(
    "/bookings/{booking_code}",
    response_model=BookingDetailResponse,
    summary="Look up a trial booking or waitlist entry by booking code",
)
def get_booking_by_code(
    booking_code: str,
    db: Session = Depends(get_db),
) -> BookingDetailResponse:
    booking, wl, can_mod, msg = lookup_booking(db, booking_code)
    return _serialize_booking(booking, wl, can_mod, msg)


@router.post(
    "/bookings/{booking_code}/reschedule",
    response_model=MessageResult,
    summary="Reschedule a confirmed trial booking (enforces 2-hour cutoff)",
)
def reschedule_trial(
    booking_code: str,
    payload: BookingRescheduleRequest,
    db: Session = Depends(get_db),
) -> MessageResult:
    booking = reschedule_booking(
        db,
        booking_code=booking_code,
        new_schedule_id=payload.new_schedule_id,
    )
    b, wl, can_mod, msg = lookup_booking(db, booking.booking_code)
    return MessageResult(
        message="Your trial booking has been rescheduled successfully.",
        booking=_serialize_booking(b, wl, can_mod, msg),
    )


@router.post(
    "/bookings/{booking_code}/cancel",
    response_model=MessageResult,
    summary="Cancel a trial booking or waitlist entry (enforces 2-hour cutoff)",
)
def cancel_trial(
    booking_code: str,
    payload: BookingCancelRequest = BookingCancelRequest(),
    db: Session = Depends(get_db),
) -> MessageResult:
    booking = cancel_booking(
        db,
        booking_code=booking_code,
        reason=payload.reason or "Visitor requested cancellation",
    )
    b, wl, can_mod, msg = lookup_booking(db, booking.booking_code)
    return MessageResult(
        message="Your booking has been cancelled.",
        booking=_serialize_booking(b, wl, can_mod, msg),
    )


@router.post(
    "/waitlist/join",
    response_model=WaitlistJoinResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Join the FIFO waitlist for a full class slot",
)
def join_slot_waitlist(
    payload: BookingCreateRequest,
    db: Session = Depends(get_db),
) -> WaitlistJoinResponse:
    booking, wl = join_waitlist(
        db,
        schedule_id=payload.schedule_id,
        visitor_name=payload.visitor_name,
        mobile_number=payload.mobile_number,
        age_group=payload.age_group,
        fitness_goal=payload.fitness_goal,
        opt_in_reminders=payload.opt_in_reminders,
    )
    return WaitlistJoinResponse(
        message=f"Added to waitlist at position #{wl.position}. Save your code: {booking.booking_code}.",
        booking_code=booking.booking_code,
        waitlist_id=wl.id,
        position=wl.position,
        status=wl.status,
        schedule_id=booking.schedule_id,
        class_name=booking.schedule.trial_class.name,
        session_date=booking.schedule.session_date,
        start_time=booking.schedule.start_time.strftime("%H:%M"),
    )


@router.post(
    "/waitlist/accept",
    response_model=MessageResult,
    summary="Accept an active 30-minute waitlist offer using booking code",
)
def accept_offer(
    payload: WaitlistActionRequest,
    db: Session = Depends(get_db),
) -> MessageResult:
    booking = accept_waitlist_offer(db, booking_code=payload.booking_code)
    b, wl, can_mod, msg = lookup_booking(db, booking.booking_code)
    return MessageResult(
        message=f"Spot confirmed! Your booking code {b.booking_code} is now active.",
        booking=_serialize_booking(b, wl, can_mod, msg),
    )


@router.post(
    "/waitlist/expire-check",
    summary="Release any expired 30-minute waitlist offers and promote next in FIFO queue",
)
def trigger_waitlist_expiry(db: Session = Depends(get_db)) -> dict:
    return expire_waitlist_offers(db, commit=True)
