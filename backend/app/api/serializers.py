from datetime import datetime, date, time

from app.models.entities import Booking, ClassSchedule
from app.schemas.schemas import BookingHistoryItem, BookingResponse, ScheduleResponse


def is_schedule_past(schedule: ClassSchedule, now: datetime | None = None) -> bool:
    current = now or datetime.now()
    schedule_end = datetime.combine(schedule.schedule_date, schedule.end_time)
    return schedule_end <= current


def serialize_schedule(schedule: ClassSchedule) -> ScheduleResponse:
    available = max(0, schedule.capacity - schedule.reserved_count)
    return ScheduleResponse(
        id=schedule.id,
        class_id=schedule.class_id,
        class_name=schedule.gym_class.name,
        class_category=schedule.gym_class.category,
        class_description=schedule.gym_class.description,
        class_intensity=schedule.gym_class.intensity,
        class_image_url=schedule.gym_class.image_url,
        trainer_id=schedule.trainer_id,
        trainer_name=schedule.trainer.user.full_name,
        trainer_specialty=schedule.trainer.specialty,
        schedule_date=schedule.schedule_date,
        start_time=schedule.start_time,
        end_time=schedule.end_time,
        room=schedule.room,
        capacity=schedule.capacity,
        reserved_count=schedule.reserved_count,
        available_spots=available,
        is_active=schedule.is_active,
        is_past=is_schedule_past(schedule),
    )


def serialize_booking(booking: Booking) -> BookingResponse:
    return BookingResponse(
        id=booking.id,
        booking_code=booking.booking_code,
        status=booking.status,
        schedule_id=booking.schedule_id,
        class_name=booking.schedule.gym_class.name,
        class_category=booking.schedule.gym_class.category,
        trainer_name=booking.schedule.trainer.user.full_name,
        schedule_date=booking.schedule.schedule_date,
        start_time=booking.schedule.start_time,
        end_time=booking.schedule.end_time,
        room=booking.schedule.room,
        requested_at=booking.requested_at,
        decided_at=booking.decided_at,
        decision_note=booking.decision_note,
        cancelled_at=booking.cancelled_at,
        cancellation_reason=booking.cancellation_reason,
        attendance_status=booking.attendance.status if booking.attendance else None,
        history=[
            BookingHistoryItem(
                from_status=h.from_status,
                to_status=h.to_status,
                note=h.note,
                created_at=h.created_at,
            )
            for h in booking.history
        ],
    )


def format_time_range(start: time, end: time) -> str:
    return f"{start.strftime('%H:%M')} - {end.strftime('%H:%M')}"


def is_past_date_or_started(schedule_date: date, start_time: time) -> bool:
    return datetime.combine(schedule_date, start_time) <= datetime.now()
