from datetime import datetime, timezone
from typing import List

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Request, status
from sqlalchemy import update
from sqlalchemy.orm import Session, joinedload

from app.api.serializers import (
    format_time_range,
    is_past_date_or_started,
    is_schedule_past,
    serialize_booking,
)
from app.core.config import get_settings
from app.core.database import get_db
from app.core.deps import require_roles
from app.core.rate_limit import get_client_ip, rate_limiter
from app.models.entities import (
    Booking,
    BookingStatus,
    BookingStatusHistory,
    ClassSchedule,
    NotificationType,
    RoleName,
    Trainer,
    User,
)
from app.schemas.schemas import (
    BookingCancelRequest,
    BookingCreateRequest,
    BookingResponse,
    PublicBookingStatusResponse,
)
from app.services.booking_code import generate_unique_booking_code
from app.services.email_hooks import email_hooks
from app.services.notification_service import create_booking_notification

router = APIRouter(prefix="/bookings", tags=["Bookings"])
settings = get_settings()

STATUS_MESSAGES = {
    BookingStatus.PENDING: "Your booking is waiting for manager approval.",
    BookingStatus.APPROVED: "Congratulations! Your trial booking has been approved.",
    BookingStatus.REJECTED: "Sorry, your trial booking has been rejected.",
    BookingStatus.CANCELLED: "Your booking has been cancelled.",
}


@router.get("/status/{booking_code}", response_model=PublicBookingStatusResponse)
def lookup_booking_status(booking_code: str, request: Request, db: Session = Depends(get_db)):
    rate_limiter.check(f"status_lookup:{get_client_ip(request)}", limit=settings.RATE_LIMIT_SEARCH_PER_MINUTE)

    normalized_code = booking_code.strip().upper()
    if len(normalized_code) < 5 or len(normalized_code) > 20:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Please enter a valid booking code (for example: GYM-8K29P4).",
        )

    booking = (
        db.query(Booking)
        .options(joinedload(Booking.schedule).joinedload(ClassSchedule.gym_class))
        .filter(Booking.booking_code == normalized_code)
        .first()
    )
    if not booking:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="No booking was found for that booking code.",
        )

    # Privacy-safe projection: NO email, NO mobile, NO visitor name, NO credentials
    return PublicBookingStatusResponse(
        booking_code=booking.booking_code,
        class_name=booking.schedule.gym_class.name,
        booking_date=booking.schedule.schedule_date,
        booking_time=format_time_range(booking.schedule.start_time, booking.schedule.end_time),
        status=booking.status,
        status_message=STATUS_MESSAGES[booking.status],
    )


@router.post("", response_model=BookingResponse, status_code=status.HTTP_201_CREATED)
def create_booking(
    payload: BookingCreateRequest,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(RoleName.VISITOR)),
):
    schedule = (
        db.query(ClassSchedule)
        .options(
            joinedload(ClassSchedule.gym_class),
            joinedload(ClassSchedule.trainer).joinedload(Trainer.user),
        )
        .filter(ClassSchedule.id == payload.schedule_id)
        .first()
    )
    if not schedule or not schedule.is_active or not schedule.gym_class.is_active:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="This class schedule is no longer available.",
        )

    if is_past_date_or_started(schedule.schedule_date, schedule.start_time):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Bookings cannot be submitted for past or already started classes.",
        )

    existing_active = (
        db.query(Booking.id)
        .filter(
            Booking.user_id == current_user.id,
            Booking.schedule_id == schedule.id,
            Booking.status.in_([BookingStatus.PENDING, BookingStatus.APPROVED]),
        )
        .first()
    )
    if existing_active:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="You already have an active booking for this class session.",
        )

    # Atomic conditional capacity reservation to prevent overbooking races
    reserve_result = db.execute(
        update(ClassSchedule)
        .where(
            ClassSchedule.id == schedule.id,
            ClassSchedule.is_active.is_(True),
            ClassSchedule.reserved_count < ClassSchedule.capacity,
        )
        .values(reserved_count=ClassSchedule.reserved_count + 1)
    )
    if reserve_result.rowcount != 1:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="This class session is currently full.",
        )

    booking_code = generate_unique_booking_code(db)
    booking = Booking(
        booking_code=booking_code,
        user_id=current_user.id,
        schedule_id=schedule.id,
        status=BookingStatus.PENDING,
    )
    db.add(booking)
    db.flush()

    db.add(
        BookingStatusHistory(
            booking_id=booking.id,
            from_status=None,
            to_status=BookingStatus.PENDING.value,
            changed_by_id=current_user.id,
            note="Trial booking request submitted by visitor.",
        )
    )

    create_booking_notification(
        db,
        user=current_user,
        booking=booking,
        event_type=NotificationType.BOOKING_SUBMITTED,
        title="Booking Request Submitted",
        message=(
            f"Your trial booking request for {schedule.gym_class.name} on "
            f"{schedule.schedule_date.isoformat()} ({format_time_range(schedule.start_time, schedule.end_time)}) "
            f"has been submitted with code {booking.booking_code}. It is waiting for manager approval."
        ),
        class_name=schedule.gym_class.name,
    )

    db.commit()

    background_tasks.add_task(
        email_hooks.on_booking_submitted,
        recipient_email=current_user.email,
        full_name=current_user.full_name,
        booking_code=booking.booking_code,
        class_name=schedule.gym_class.name,
        schedule_date=schedule.schedule_date.isoformat(),
        time_range=format_time_range(schedule.start_time, schedule.end_time),
        room=schedule.room,
    )

    refreshed = (
        db.query(Booking)
        .options(
            joinedload(Booking.schedule).joinedload(ClassSchedule.gym_class),
            joinedload(Booking.schedule).joinedload(ClassSchedule.trainer).joinedload(Trainer.user),
            joinedload(Booking.attendance),
            joinedload(Booking.history),
        )
        .filter(Booking.id == booking.id)
        .first()
    )
    return serialize_booking(refreshed)


@router.get("/my", response_model=List[BookingResponse])
def list_my_bookings(
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(RoleName.VISITOR)),
):
    bookings = (
        db.query(Booking)
        .options(
            joinedload(Booking.schedule).joinedload(ClassSchedule.gym_class),
            joinedload(Booking.schedule).joinedload(ClassSchedule.trainer).joinedload(Trainer.user),
            joinedload(Booking.attendance),
            joinedload(Booking.history),
        )
        .filter(Booking.user_id == current_user.id)
        .order_by(Booking.requested_at.desc())
        .all()
    )
    return [serialize_booking(b) for b in bookings]


@router.post("/{booking_id}/cancel", response_model=BookingResponse)
def cancel_my_booking(
    booking_id: int,
    payload: BookingCancelRequest,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(RoleName.VISITOR)),
):
    booking = (
        db.query(Booking)
        .options(
            joinedload(Booking.schedule).joinedload(ClassSchedule.gym_class),
            joinedload(Booking.schedule).joinedload(ClassSchedule.trainer).joinedload(Trainer.user),
            joinedload(Booking.attendance),
            joinedload(Booking.history),
        )
        .filter(Booking.id == booking_id)
        .first()
    )
    if not booking or booking.user_id != current_user.id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Booking not found.")

    if booking.status not in (BookingStatus.PENDING, BookingStatus.APPROVED):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"A booking with status {booking.status.value} cannot be cancelled.",
        )

    if is_schedule_past(booking.schedule):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Completed classes cannot be cancelled.",
        )

    previous_status = booking.status.value
    reason = payload.reason.strip() if payload.reason and payload.reason.strip() else None

    # Atomic status transition to prevent race with manager approval/rejection
    update_res = db.execute(
        update(Booking)
        .where(
            Booking.id == booking.id,
            Booking.status.in_([BookingStatus.PENDING, BookingStatus.APPROVED]),
        )
        .values(
            status=BookingStatus.CANCELLED,
            cancelled_at=datetime.now(timezone.utc),
            cancellation_reason=reason,
        )
    )
    if update_res.rowcount != 1:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Booking status changed while processing cancellation. Please refresh.",
        )

    # Release reserved seat atomically
    db.execute(
        update(ClassSchedule)
        .where(ClassSchedule.id == booking.schedule_id, ClassSchedule.reserved_count > 0)
        .values(reserved_count=ClassSchedule.reserved_count - 1)
    )

    db.add(
        BookingStatusHistory(
            booking_id=booking.id,
            from_status=previous_status,
            to_status=BookingStatus.CANCELLED.value,
            changed_by_id=current_user.id,
            note=reason or "Cancelled by visitor.",
        )
    )

    create_booking_notification(
        db,
        user=current_user,
        booking=booking,
        event_type=NotificationType.BOOKING_CANCELLED,
        title="Booking Cancelled",
        message=(
            f"Your booking {booking.booking_code} for {booking.schedule.gym_class.name} "
            f"on {booking.schedule.schedule_date.isoformat()} has been cancelled."
        ),
        class_name=booking.schedule.gym_class.name,
    )

    db.commit()
    background_tasks.add_task(
        email_hooks.on_booking_cancelled,
        recipient_email=current_user.email,
        full_name=current_user.full_name,
        booking_code=booking.booking_code,
        class_name=booking.schedule.gym_class.name,
        schedule_date=booking.schedule.schedule_date.isoformat(),
        time_range=format_time_range(booking.schedule.start_time, booking.schedule.end_time),
        reason=reason,
    )
    db.expire_all()

    refreshed = (
        db.query(Booking)
        .options(
            joinedload(Booking.schedule).joinedload(ClassSchedule.gym_class),
            joinedload(Booking.schedule).joinedload(ClassSchedule.trainer).joinedload(Trainer.user),
            joinedload(Booking.attendance),
            joinedload(Booking.history),
        )
        .filter(Booking.id == booking.id)
        .first()
    )
    return serialize_booking(refreshed)
