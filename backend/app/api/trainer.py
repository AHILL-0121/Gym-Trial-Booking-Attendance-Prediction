from datetime import datetime, timezone
from typing import List

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session, joinedload

from app.api.serializers import serialize_schedule
from app.core.database import get_db
from app.core.deps import require_roles
from app.models.entities import (
    Attendance,
    AttendanceStatus,
    Booking,
    BookingStatus,
    ClassSchedule,
    RoleName,
    Trainer,
    User,
)
from app.schemas.schemas import (
    AttendanceMarkRequest,
    ScheduleResponse,
    TrainerRosterItem,
    TrainerScheduleDetailResponse,
)
from app.services.audit_service import record_audit_log

router = APIRouter(prefix="/trainer", tags=["Trainer"])


def _get_trainer_profile(db: Session, user: User) -> Trainer:
    trainer = db.query(Trainer).filter(Trainer.user_id == user.id).first()
    if not trainer or not trainer.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="No active trainer profile is linked to this account.",
        )
    return trainer


def _build_schedule_detail(db: Session, schedule: ClassSchedule) -> TrainerScheduleDetailResponse:
    approved_bookings = (
        db.query(Booking)
        .options(
            joinedload(Booking.user),
            joinedload(Booking.attendance).joinedload(Attendance.marked_by),
        )
        .filter(Booking.schedule_id == schedule.id, Booking.status == BookingStatus.APPROVED)
        .order_by(Booking.requested_at.asc())
        .all()
    )
    roster: List[TrainerRosterItem] = []
    present = 0
    absent = 0
    for b in approved_bookings:
        att_status = b.attendance.status if b.attendance else None
        if att_status == AttendanceStatus.PRESENT:
            present += 1
        elif att_status == AttendanceStatus.ABSENT:
            absent += 1
        roster.append(
            TrainerRosterItem(
                booking_id=b.id,
                booking_code=b.booking_code,
                visitor_name=b.user.full_name,
                booking_status=b.status,
                attendance_status=att_status,
                attendance_note=b.attendance.note if b.attendance else None,
                marked_at=b.attendance.updated_at if b.attendance else None,
                marked_by_name=b.attendance.marked_by.full_name if b.attendance else None,
            )
        )
    return TrainerScheduleDetailResponse(
        schedule=serialize_schedule(schedule),
        roster=roster,
        present_count=present,
        absent_count=absent,
        unmarked_count=len(roster) - present - absent,
    )


@router.get("/schedules", response_model=List[ScheduleResponse])
def trainer_list_assigned_schedules(
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(RoleName.TRAINER)),
):
    trainer = _get_trainer_profile(db, current_user)
    schedules = (
        db.query(ClassSchedule)
        .options(
            joinedload(ClassSchedule.gym_class),
            joinedload(ClassSchedule.trainer).joinedload(Trainer.user),
        )
        .filter(ClassSchedule.trainer_id == trainer.id)
        .order_by(ClassSchedule.schedule_date.desc(), ClassSchedule.start_time.asc())
        .all()
    )
    return [serialize_schedule(s) for s in schedules]


@router.get("/schedules/{schedule_id}", response_model=TrainerScheduleDetailResponse)
def trainer_get_schedule_detail(
    schedule_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(RoleName.TRAINER)),
):
    trainer = _get_trainer_profile(db, current_user)
    schedule = (
        db.query(ClassSchedule)
        .options(
            joinedload(ClassSchedule.gym_class),
            joinedload(ClassSchedule.trainer).joinedload(Trainer.user),
        )
        .filter(ClassSchedule.id == schedule_id)
        .first()
    )
    if not schedule:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Schedule not found.")
    if schedule.trainer_id != trainer.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You can only view classes assigned to you.",
        )
    return _build_schedule_detail(db, schedule)


@router.post("/schedules/{schedule_id}/attendance", response_model=TrainerScheduleDetailResponse)
def trainer_mark_attendance(
    schedule_id: int,
    payload: AttendanceMarkRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(RoleName.TRAINER)),
):
    trainer = _get_trainer_profile(db, current_user)
    schedule = (
        db.query(ClassSchedule)
        .options(
            joinedload(ClassSchedule.gym_class),
            joinedload(ClassSchedule.trainer).joinedload(Trainer.user),
        )
        .filter(ClassSchedule.id == schedule_id)
        .first()
    )
    if not schedule:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Schedule not found.")
    if schedule.trainer_id != trainer.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You can only mark attendance for classes assigned to you.",
        )

    booking = (
        db.query(Booking)
        .filter(Booking.id == payload.booking_id, Booking.schedule_id == schedule.id)
        .first()
    )
    if not booking:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Booking not found in this class session.",
        )
    if booking.status != BookingStatus.APPROVED:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Attendance can only be marked for APPROVED bookings.",
        )

    note = payload.note.strip() if payload.note and payload.note.strip() else None
    existing = db.query(Attendance).filter(Attendance.booking_id == booking.id).first()

    if existing:
        previous = existing.status.value
        existing.status = payload.status
        existing.note = note
        existing.updated_by_id = current_user.id
        existing.updated_at = datetime.now(timezone.utc)
        record_audit_log(
            db,
            actor=current_user,
            action="ATTENDANCE_UPDATED",
            entity_type="Attendance",
            entity_id=existing.id,
            details={
                "booking_code": booking.booking_code,
                "from_status": previous,
                "to_status": payload.status.value,
                "note": note,
            },
        )
    else:
        record = Attendance(
            booking_id=booking.id,
            schedule_id=schedule.id,
            trainer_id=trainer.id,
            status=payload.status,
            note=note,
            marked_by_id=current_user.id,
            updated_by_id=current_user.id,
        )
        db.add(record)
        db.flush()
        record_audit_log(
            db,
            actor=current_user,
            action="ATTENDANCE_MARKED",
            entity_type="Attendance",
            entity_id=record.id,
            details={
                "booking_code": booking.booking_code,
                "status": payload.status.value,
                "note": note,
            },
        )

    db.commit()
    return _build_schedule_detail(db, schedule)
