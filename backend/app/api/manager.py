from datetime import date, datetime, time, timezone
from typing import List, Optional

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query, status
from sqlalchemy import func, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, joinedload

from app.api.serializers import (
    format_time_range,
    is_past_date_or_started,
    serialize_booking,
    serialize_schedule,
)
from app.core.database import get_db
from app.core.deps import require_roles
from app.models.entities import (
    Attendance,
    AttendanceStatus,
    AuditLog,
    Booking,
    BookingStatus,
    BookingStatusHistory,
    ClassSchedule,
    GymClass,
    NotificationType,
    RoleName,
    Trainer,
    User,
)
from app.schemas.schemas import (
    AttendanceSummaryRow,
    BookingDecisionRequest,
    GymClassCreate,
    GymClassResponse,
    GymClassUpdate,
    ManagerBookingResponse,
    ManagerOverviewResponse,
    ScheduleCreate,
    ScheduleResponse,
    ScheduleUpdate,
    TrainerRosterItem,
    TrainerSummary,
)
from app.services.audit_service import record_audit_log
from app.services.email_hooks import email_hooks
from app.services.notification_service import create_booking_notification

router = APIRouter(prefix="/manager", tags=["Manager"])


def _check_trainer_overlap(
    db: Session,
    *,
    trainer_id: int,
    schedule_date: date,
    start_time: time,
    end_time: time,
    exclude_schedule_id: Optional[int] = None,
) -> None:
    query = db.query(ClassSchedule).filter(
        ClassSchedule.trainer_id == trainer_id,
        ClassSchedule.schedule_date == schedule_date,
        ClassSchedule.is_active.is_(True),
        ClassSchedule.start_time < end_time,
        ClassSchedule.end_time > start_time,
    )
    if exclude_schedule_id is not None:
        query = query.filter(ClassSchedule.id != exclude_schedule_id)
    if query.first():
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="This trainer is already assigned to an overlapping active class at that time.",
        )


@router.get("/overview", response_model=ManagerOverviewResponse)
def get_overview(
    db: Session = Depends(get_db),
    _manager: User = Depends(require_roles(RoleName.MANAGER)),
):
    total = db.query(func.count(Booking.id)).scalar() or 0
    pending = db.query(func.count(Booking.id)).filter(Booking.status == BookingStatus.PENDING).scalar() or 0
    approved = db.query(func.count(Booking.id)).filter(Booking.status == BookingStatus.APPROVED).scalar() or 0
    rejected = db.query(func.count(Booking.id)).filter(Booking.status == BookingStatus.REJECTED).scalar() or 0
    cancelled = db.query(func.count(Booking.id)).filter(Booking.status == BookingStatus.CANCELLED).scalar() or 0
    upcoming = (
        db.query(func.count(ClassSchedule.id))
        .filter(ClassSchedule.is_active.is_(True), ClassSchedule.schedule_date >= date.today())
        .scalar()
        or 0
    )
    present = db.query(func.count(Attendance.id)).filter(Attendance.status == AttendanceStatus.PRESENT).scalar() or 0
    absent = db.query(func.count(Attendance.id)).filter(Attendance.status == AttendanceStatus.ABSENT).scalar() or 0
    active_classes = db.query(func.count(GymClass.id)).filter(GymClass.is_active.is_(True)).scalar() or 0
    active_trainers = db.query(func.count(Trainer.id)).filter(Trainer.is_active.is_(True)).scalar() or 0

    return ManagerOverviewResponse(
        total_bookings=total,
        pending_bookings=pending,
        approved_bookings=approved,
        rejected_bookings=rejected,
        cancelled_bookings=cancelled,
        upcoming_classes=upcoming,
        total_present=present,
        total_absent=absent,
        active_classes=active_classes,
        active_trainers=active_trainers,
    )


@router.get("/trainers", response_model=List[TrainerSummary])
def list_trainers(
    db: Session = Depends(get_db),
    _manager: User = Depends(require_roles(RoleName.MANAGER)),
):
    trainers = db.query(Trainer).options(joinedload(Trainer.user)).order_by(Trainer.id.asc()).all()
    return [
        TrainerSummary(
            id=t.id,
            user_id=t.user_id,
            full_name=t.user.full_name,
            specialty=t.specialty,
            bio=t.bio,
            is_active=t.is_active and t.user.is_active,
        )
        for t in trainers
    ]


# --- Class Management ---

@router.get("/classes", response_model=List[GymClassResponse])
def manager_list_classes(
    db: Session = Depends(get_db),
    _manager: User = Depends(require_roles(RoleName.MANAGER)),
):
    return db.query(GymClass).order_by(GymClass.name.asc()).all()


@router.post("/classes", response_model=GymClassResponse, status_code=status.HTTP_201_CREATED)
def manager_create_class(
    payload: GymClassCreate,
    db: Session = Depends(get_db),
    manager: User = Depends(require_roles(RoleName.MANAGER)),
):
    gym_class = GymClass(**payload.model_dump())
    db.add(gym_class)
    try:
        db.flush()
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="A class with this name already exists.",
        )

    record_audit_log(
        db,
        actor=manager,
        action="CLASS_CREATED",
        entity_type="GymClass",
        entity_id=gym_class.id,
        details={"name": gym_class.name, "category": gym_class.category},
    )
    db.commit()
    db.refresh(gym_class)
    return gym_class


@router.put("/classes/{class_id}", response_model=GymClassResponse)
def manager_update_class(
    class_id: int,
    payload: GymClassUpdate,
    db: Session = Depends(get_db),
    manager: User = Depends(require_roles(RoleName.MANAGER)),
):
    gym_class = db.query(GymClass).filter(GymClass.id == class_id).first()
    if not gym_class:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Class not found.")

    updates = payload.model_dump(exclude_unset=True)
    for field, value in updates.items():
        setattr(gym_class, field, value)

    try:
        db.flush()
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="A class with this name already exists.",
        )

    record_audit_log(
        db,
        actor=manager,
        action="CLASS_UPDATED",
        entity_type="GymClass",
        entity_id=gym_class.id,
        details=updates,
    )
    db.commit()
    db.refresh(gym_class)
    return gym_class


@router.delete("/classes/{class_id}")
def manager_delete_class(
    class_id: int,
    db: Session = Depends(get_db),
    manager: User = Depends(require_roles(RoleName.MANAGER)),
):
    gym_class = db.query(GymClass).filter(GymClass.id == class_id).first()
    if not gym_class:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Class not found.")

    has_schedules = db.query(ClassSchedule.id).filter(ClassSchedule.class_id == class_id).first() is not None
    if has_schedules:
        gym_class.is_active = False
        action = "CLASS_DEACTIVATED"
        msg = "Class has existing schedules and was deactivated."
    else:
        db.delete(gym_class)
        action = "CLASS_DELETED"
        msg = "Class deleted."

    record_audit_log(db, actor=manager, action=action, entity_type="GymClass", entity_id=class_id)
    db.commit()
    return {"message": msg}


# --- Schedule Management ---

@router.get("/schedules", response_model=List[ScheduleResponse])
def manager_list_schedules(
    db: Session = Depends(get_db),
    _manager: User = Depends(require_roles(RoleName.MANAGER)),
):
    schedules = (
        db.query(ClassSchedule)
        .options(
            joinedload(ClassSchedule.gym_class),
            joinedload(ClassSchedule.trainer).joinedload(Trainer.user),
        )
        .order_by(ClassSchedule.schedule_date.desc(), ClassSchedule.start_time.asc())
        .all()
    )
    return [serialize_schedule(s) for s in schedules]


@router.post("/schedules", response_model=ScheduleResponse, status_code=status.HTTP_201_CREATED)
def manager_create_schedule(
    payload: ScheduleCreate,
    db: Session = Depends(get_db),
    manager: User = Depends(require_roles(RoleName.MANAGER)),
):
    gym_class = db.query(GymClass).filter(GymClass.id == payload.class_id, GymClass.is_active.is_(True)).first()
    if not gym_class:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Selected class does not exist or is inactive.",
        )

    trainer = (
        db.query(Trainer)
        .options(joinedload(Trainer.user))
        .filter(Trainer.id == payload.trainer_id, Trainer.is_active.is_(True))
        .first()
    )
    if not trainer or not trainer.user.is_active:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Selected trainer does not exist or is inactive.",
        )

    if payload.capacity <= 0:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Capacity must be a positive number.",
        )

    if payload.end_time <= payload.start_time:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="End time must be later than start time.",
        )

    if is_past_date_or_started(payload.schedule_date, payload.start_time):
        now_local = datetime.now()
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=(
                f"Schedules cannot be created in the past. "
                f"You selected {payload.schedule_date.isoformat()} at {payload.start_time.strftime('%H:%M')}, "
                f"but the current server time is {now_local.strftime('%Y-%m-%d %H:%M')}. "
                f"Please select a future date or a later start time."
            ),
        )

    if payload.is_active:
        _check_trainer_overlap(
            db,
            trainer_id=payload.trainer_id,
            schedule_date=payload.schedule_date,
            start_time=payload.start_time,
            end_time=payload.end_time,
        )

    schedule = ClassSchedule(
        class_id=payload.class_id,
        trainer_id=payload.trainer_id,
        schedule_date=payload.schedule_date,
        start_time=payload.start_time,
        end_time=payload.end_time,
        room=payload.room.strip(),
        capacity=payload.capacity,
        reserved_count=0,
        is_active=payload.is_active,
        created_by_id=manager.id,
    )
    db.add(schedule)
    db.flush()

    record_audit_log(
        db,
        actor=manager,
        action="SCHEDULE_CREATED",
        entity_type="ClassSchedule",
        entity_id=schedule.id,
        details={
            "class_id": schedule.class_id,
            "trainer_id": schedule.trainer_id,
            "date": schedule.schedule_date.isoformat(),
            "time": format_time_range(schedule.start_time, schedule.end_time),
            "capacity": schedule.capacity,
        },
    )
    db.commit()

    refreshed = (
        db.query(ClassSchedule)
        .options(
            joinedload(ClassSchedule.gym_class),
            joinedload(ClassSchedule.trainer).joinedload(Trainer.user),
        )
        .filter(ClassSchedule.id == schedule.id)
        .first()
    )
    return serialize_schedule(refreshed)


@router.put("/schedules/{schedule_id}", response_model=ScheduleResponse)
def manager_update_schedule(
    schedule_id: int,
    payload: ScheduleUpdate,
    db: Session = Depends(get_db),
    manager: User = Depends(require_roles(RoleName.MANAGER)),
):
    schedule = db.query(ClassSchedule).filter(ClassSchedule.id == schedule_id).first()
    if not schedule:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Schedule not found.")

    updates = payload.model_dump(exclude_unset=True)
    new_date = updates.get("schedule_date", schedule.schedule_date)
    new_start = updates.get("start_time", schedule.start_time)
    new_end = updates.get("end_time", schedule.end_time)
    new_trainer_id = updates.get("trainer_id", schedule.trainer_id)
    new_capacity = updates.get("capacity", schedule.capacity)
    new_is_active = updates.get("is_active", schedule.is_active)

    if new_end <= new_start:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="End time must be after start time.")
    if new_capacity < schedule.reserved_count:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Capacity cannot be less than currently reserved seats ({schedule.reserved_count}).",
        )
    if new_is_active:
        _check_trainer_overlap(
            db,
            trainer_id=new_trainer_id,
            schedule_date=new_date,
            start_time=new_start,
            end_time=new_end,
            exclude_schedule_id=schedule.id,
        )

    for field, value in updates.items():
        setattr(schedule, field, value)

    record_audit_log(
        db,
        actor=manager,
        action="SCHEDULE_UPDATED",
        entity_type="ClassSchedule",
        entity_id=schedule.id,
        details={k: str(v) for k, v in updates.items()},
    )
    db.commit()

    refreshed = (
        db.query(ClassSchedule)
        .options(
            joinedload(ClassSchedule.gym_class),
            joinedload(ClassSchedule.trainer).joinedload(Trainer.user),
        )
        .filter(ClassSchedule.id == schedule.id)
        .first()
    )
    return serialize_schedule(refreshed)


@router.delete("/schedules/{schedule_id}")
def manager_deactivate_schedule(
    schedule_id: int,
    db: Session = Depends(get_db),
    manager: User = Depends(require_roles(RoleName.MANAGER)),
):
    schedule = db.query(ClassSchedule).filter(ClassSchedule.id == schedule_id).first()
    if not schedule:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Schedule not found.")

    schedule.is_active = False
    record_audit_log(
        db,
        actor=manager,
        action="SCHEDULE_DEACTIVATED",
        entity_type="ClassSchedule",
        entity_id=schedule.id,
    )
    db.commit()
    return {"message": "Schedule deactivated."}


# --- Booking Oversight & Approvals ---

def _serialize_manager_booking(booking: Booking) -> ManagerBookingResponse:
    base = serialize_booking(booking)
    return ManagerBookingResponse(
        **base.model_dump(),
        visitor_id=booking.user.id,
        visitor_name=booking.user.full_name,
        visitor_email=booking.user.email,
        visitor_mobile=booking.user.mobile,
        decided_by_name=booking.decided_by.full_name if booking.decided_by else None,
    )


@router.get("/bookings", response_model=List[ManagerBookingResponse])
def manager_list_bookings(
    search: Optional[str] = Query(default=None),
    status_filter: Optional[BookingStatus] = Query(default=None, alias="status"),
    class_id: Optional[int] = Query(default=None),
    schedule_date: Optional[date] = Query(default=None),
    db: Session = Depends(get_db),
    _manager: User = Depends(require_roles(RoleName.MANAGER)),
):
    query = (
        db.query(Booking)
        .options(
            joinedload(Booking.user),
            joinedload(Booking.decided_by),
            joinedload(Booking.schedule).joinedload(ClassSchedule.gym_class),
            joinedload(Booking.schedule).joinedload(ClassSchedule.trainer).joinedload(Trainer.user),
            joinedload(Booking.attendance),
            joinedload(Booking.history),
        )
        .join(ClassSchedule, Booking.schedule_id == ClassSchedule.id)
        .join(User, Booking.user_id == User.id)
    )
    if status_filter is not None:
        query = query.filter(Booking.status == status_filter)
    if class_id is not None:
        query = query.filter(ClassSchedule.class_id == class_id)
    if schedule_date is not None:
        query = query.filter(ClassSchedule.schedule_date == schedule_date)
    if search and search.strip():
        term = f"%{search.strip()}%"
        query = query.filter(
            (Booking.booking_code.ilike(term))
            | (User.full_name.ilike(term))
            | (User.email.ilike(term))
        )

    bookings = query.order_by(Booking.requested_at.desc()).all()
    return [_serialize_manager_booking(b) for b in bookings]


@router.post("/bookings/{booking_id}/approve", response_model=ManagerBookingResponse)
def approve_booking(
    booking_id: int,
    background_tasks: BackgroundTasks,
    payload: BookingDecisionRequest = BookingDecisionRequest(),
    db: Session = Depends(get_db),
    manager: User = Depends(require_roles(RoleName.MANAGER)),
):
    booking = (
        db.query(Booking)
        .options(
            joinedload(Booking.user),
            joinedload(Booking.schedule).joinedload(ClassSchedule.gym_class),
            joinedload(Booking.schedule).joinedload(ClassSchedule.trainer).joinedload(Trainer.user),
        )
        .filter(Booking.id == booking_id)
        .first()
    )
    if not booking:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Booking not found.")

    note = payload.note.strip() if payload.note and payload.note.strip() else None

    # Atomic conditional update prevents conflicting/double decisions
    res = db.execute(
        update(Booking)
        .where(Booking.id == booking.id, Booking.status == BookingStatus.PENDING)
        .values(
            status=BookingStatus.APPROVED,
            decided_at=datetime.now(timezone.utc),
            decided_by_id=manager.id,
            decision_note=note,
        )
    )
    if res.rowcount != 1:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Only PENDING bookings can be approved (current status: {booking.status.value}).",
        )

    db.add(
        BookingStatusHistory(
            booking_id=booking.id,
            from_status=BookingStatus.PENDING.value,
            to_status=BookingStatus.APPROVED.value,
            changed_by_id=manager.id,
            note=note or "Approved by manager.",
        )
    )

    create_booking_notification(
        db,
        user=booking.user,
        booking=booking,
        event_type=NotificationType.BOOKING_APPROVED,
        title="Booking Approved",
        message=(
            f"Congratulations! Your trial booking {booking.booking_code} for "
            f"{booking.schedule.gym_class.name} on {booking.schedule.schedule_date.isoformat()} "
            f"({format_time_range(booking.schedule.start_time, booking.schedule.end_time)}) has been approved."
        ),
        class_name=booking.schedule.gym_class.name,
    )

    record_audit_log(
        db,
        actor=manager,
        action="BOOKING_APPROVED",
        entity_type="Booking",
        entity_id=booking.id,
        details={"booking_code": booking.booking_code, "note": note},
    )
    db.commit()
    background_tasks.add_task(
        email_hooks.on_booking_approved,
        recipient_email=booking.user.email,
        full_name=booking.user.full_name,
        booking_code=booking.booking_code,
        class_name=booking.schedule.gym_class.name,
        trainer_name=booking.schedule.trainer.user.full_name,
        schedule_date=booking.schedule.schedule_date.isoformat(),
        time_range=format_time_range(booking.schedule.start_time, booking.schedule.end_time),
        room=booking.schedule.room,
        note=note,
    )
    db.expire_all()

    refreshed = (
        db.query(Booking)
        .options(
            joinedload(Booking.user),
            joinedload(Booking.decided_by),
            joinedload(Booking.schedule).joinedload(ClassSchedule.gym_class),
            joinedload(Booking.schedule).joinedload(ClassSchedule.trainer).joinedload(Trainer.user),
            joinedload(Booking.attendance),
            joinedload(Booking.history),
        )
        .filter(Booking.id == booking_id)
        .first()
    )
    return _serialize_manager_booking(refreshed)


@router.post("/bookings/{booking_id}/reject", response_model=ManagerBookingResponse)
def reject_booking(
    booking_id: int,
    background_tasks: BackgroundTasks,
    payload: BookingDecisionRequest = BookingDecisionRequest(),
    db: Session = Depends(get_db),
    manager: User = Depends(require_roles(RoleName.MANAGER)),
):
    booking = (
        db.query(Booking)
        .options(
            joinedload(Booking.user),
            joinedload(Booking.schedule).joinedload(ClassSchedule.gym_class),
        )
        .filter(Booking.id == booking_id)
        .first()
    )
    if not booking:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Booking not found.")

    note = payload.note.strip() if payload.note and payload.note.strip() else None

    res = db.execute(
        update(Booking)
        .where(Booking.id == booking.id, Booking.status == BookingStatus.PENDING)
        .values(
            status=BookingStatus.REJECTED,
            decided_at=datetime.now(timezone.utc),
            decided_by_id=manager.id,
            decision_note=note,
        )
    )
    if res.rowcount != 1:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Only PENDING bookings can be rejected (current status: {booking.status.value}).",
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
            from_status=BookingStatus.PENDING.value,
            to_status=BookingStatus.REJECTED.value,
            changed_by_id=manager.id,
            note=note or "Rejected by manager.",
        )
    )

    create_booking_notification(
        db,
        user=booking.user,
        booking=booking,
        event_type=NotificationType.BOOKING_REJECTED,
        title="Booking Rejected",
        message=(
            f"Sorry, your trial booking {booking.booking_code} for "
            f"{booking.schedule.gym_class.name} on {booking.schedule.schedule_date.isoformat()} "
            f"has been rejected."
        ),
        class_name=booking.schedule.gym_class.name,
    )

    record_audit_log(
        db,
        actor=manager,
        action="BOOKING_REJECTED",
        entity_type="Booking",
        entity_id=booking.id,
        details={"booking_code": booking.booking_code, "note": note},
    )
    db.commit()
    background_tasks.add_task(
        email_hooks.on_booking_rejected,
        recipient_email=booking.user.email,
        full_name=booking.user.full_name,
        booking_code=booking.booking_code,
        class_name=booking.schedule.gym_class.name,
        schedule_date=booking.schedule.schedule_date.isoformat(),
        time_range=format_time_range(booking.schedule.start_time, booking.schedule.end_time),
        note=note,
    )
    db.expire_all()

    refreshed = (
        db.query(Booking)
        .options(
            joinedload(Booking.user),
            joinedload(Booking.decided_by),
            joinedload(Booking.schedule).joinedload(ClassSchedule.gym_class),
            joinedload(Booking.schedule).joinedload(ClassSchedule.trainer).joinedload(Trainer.user),
            joinedload(Booking.attendance),
            joinedload(Booking.history),
        )
        .filter(Booking.id == booking_id)
        .first()
    )
    return _serialize_manager_booking(refreshed)


# --- Attendance Oversight ---

@router.get("/attendance", response_model=List[AttendanceSummaryRow])
def manager_attendance_summary(
    db: Session = Depends(get_db),
    _manager: User = Depends(require_roles(RoleName.MANAGER)),
):
    schedules = (
        db.query(ClassSchedule)
        .options(
            joinedload(ClassSchedule.gym_class),
            joinedload(ClassSchedule.trainer).joinedload(Trainer.user),
            joinedload(ClassSchedule.bookings).joinedload(Booking.attendance),
        )
        .order_by(ClassSchedule.schedule_date.desc(), ClassSchedule.start_time.asc())
        .all()
    )
    rows: List[AttendanceSummaryRow] = []
    for s in schedules:
        approved = [b for b in s.bookings if b.status == BookingStatus.APPROVED]
        present = sum(1 for b in approved if b.attendance and b.attendance.status == AttendanceStatus.PRESENT)
        absent = sum(1 for b in approved if b.attendance and b.attendance.status == AttendanceStatus.ABSENT)
        rows.append(
            AttendanceSummaryRow(
                schedule_id=s.id,
                class_name=s.gym_class.name,
                trainer_name=s.trainer.user.full_name,
                schedule_date=s.schedule_date,
                start_time=s.start_time,
                end_time=s.end_time,
                approved_count=len(approved),
                present_count=present,
                absent_count=absent,
                unmarked_count=len(approved) - present - absent,
            )
        )
    return rows


@router.get("/attendance/{schedule_id}", response_model=List[TrainerRosterItem])
def manager_schedule_roster(
    schedule_id: int,
    db: Session = Depends(get_db),
    _manager: User = Depends(require_roles(RoleName.MANAGER)),
):
    schedule = db.query(ClassSchedule).filter(ClassSchedule.id == schedule_id).first()
    if not schedule:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Schedule not found.")

    bookings = (
        db.query(Booking)
        .options(
            joinedload(Booking.user),
            joinedload(Booking.attendance).joinedload(Attendance.marked_by),
        )
        .filter(Booking.schedule_id == schedule_id, Booking.status == BookingStatus.APPROVED)
        .order_by(Booking.requested_at.asc())
        .all()
    )
    return [
        TrainerRosterItem(
            booking_id=b.id,
            booking_code=b.booking_code,
            visitor_name=b.user.full_name,
            booking_status=b.status,
            attendance_status=b.attendance.status if b.attendance else None,
            attendance_note=b.attendance.note if b.attendance else None,
            marked_at=b.attendance.updated_at if b.attendance else None,
            marked_by_name=b.attendance.marked_by.full_name if b.attendance else None,
        )
        for b in bookings
    ]


@router.get("/audit-logs")
def manager_audit_logs(
    limit: int = Query(default=40, ge=1, le=200),
    db: Session = Depends(get_db),
    _manager: User = Depends(require_roles(RoleName.MANAGER)),
):
    logs = (
        db.query(AuditLog)
        .options(joinedload(AuditLog.actor))
        .order_by(AuditLog.created_at.desc())
        .limit(limit)
        .all()
    )
    return [
        {
            "id": l.id,
            "actor_name": l.actor.full_name if l.actor else "System",
            "actor_role": l.actor_role,
            "action": l.action,
            "entity_type": l.entity_type,
            "entity_id": l.entity_id,
            "details_json": l.details_json,
            "created_at": l.created_at,
        }
        for l in logs
    ]
