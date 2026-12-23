"""Manager Operations API: Weekly Timetable, Classes & Trainers, Holiday Closures, and Offers."""

from __future__ import annotations

from datetime import date, datetime, time, timedelta, timezone
from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session, joinedload

from app.api.deps import require_roles
from app.db.session import get_db
from app.models.entities import (
    ActiveOffer,
    Booking,
    BookingHistory,
    ClassSchedule,
    HolidayClosure,
    Trainer,
    TrialClass,
    User,
    Waitlist,
    WeeklyScheduleTemplate,
)
from app.models.enums import (
    BookingStatus,
    MessageType,
    RoleName,
    ScheduleStatus,
    WaitlistStatus,
)
from app.services.audit import log_audit_event
from app.services.outbox import prepare_outbox_message

router = APIRouter(prefix="/manager", tags=["Manager Operations"])

DAY_NAMES = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]


def _parse_hhmm(raw: str) -> time:
    try:
        parts = raw.strip().split(":")
        return time(int(parts[0]), int(parts[1]))
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Time must be in HH:MM format (e.g., 07:30).",
        ) from exc


def _check_trainer_conflict(
    db: Session,
    *,
    trainer_id: int,
    day_of_week: int,
    start_t: time,
    end_t: time,
    exclude_template_id: Optional[int] = None,
) -> None:
    stmt = select(WeeklyScheduleTemplate).where(
        WeeklyScheduleTemplate.trainer_id == trainer_id,
        WeeklyScheduleTemplate.day_of_week == day_of_week,
        WeeklyScheduleTemplate.is_active.is_(True),
    )
    if exclude_template_id is not None:
        stmt = stmt.where(WeeklyScheduleTemplate.id != exclude_template_id)

    for existing in db.execute(stmt).scalars().all():
        if start_t < existing.end_time and end_t > existing.start_time:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=(
                    f"Trainer scheduling conflict on {DAY_NAMES[day_of_week]}: overlaps with "
                    f"{existing.start_time.strftime('%H:%M')}–{existing.end_time.strftime('%H:%M')}."
                ),
            )


# ---------------------------------------------------------------------------
# 1. Weekly Timetable Management
# ---------------------------------------------------------------------------

class TimetableCreateRequest(BaseModel):
    trial_class_id: int = Field(gt=0)
    trainer_id: int = Field(gt=0)
    day_of_week: int = Field(ge=0, le=6)
    start_time: str
    end_time: str
    max_capacity: int = Field(gt=0, le=100)
    is_active: bool = True


class TimetableUpdateRequest(BaseModel):
    trial_class_id: Optional[int] = Field(default=None, gt=0)
    trainer_id: Optional[int] = Field(default=None, gt=0)
    day_of_week: Optional[int] = Field(default=None, ge=0, le=6)
    start_time: Optional[str] = None
    end_time: Optional[str] = None
    max_capacity: Optional[int] = Field(default=None, gt=0, le=100)
    is_active: Optional[bool] = None


def _serialize_template(t: WeeklyScheduleTemplate) -> dict:
    return {
        "id": t.id,
        "trial_class_id": t.trial_class_id,
        "class_name": t.trial_class.name,
        "trainer_id": t.trainer_id,
        "trainer_name": t.trainer.full_name,
        "day_of_week": t.day_of_week,
        "day_name": DAY_NAMES[t.day_of_week],
        "start_time": t.start_time.strftime("%H:%M"),
        "end_time": t.end_time.strftime("%H:%M"),
        "max_capacity": t.max_capacity,
        "is_active": t.is_active,
    }


@router.get("/timetable", summary="List weekly recurring trial schedule templates")
def list_timetable(
    _manager: User = Depends(require_roles(RoleName.MANAGER)),
    db: Session = Depends(get_db),
) -> List[dict]:
    rows = db.execute(
        select(WeeklyScheduleTemplate)
        .options(
            joinedload(WeeklyScheduleTemplate.trial_class),
            joinedload(WeeklyScheduleTemplate.trainer),
        )
        .order_by(WeeklyScheduleTemplate.day_of_week.asc(), WeeklyScheduleTemplate.start_time.asc())
    ).scalars().all()
    return [_serialize_template(r) for r in rows]


@router.post("/timetable", status_code=status.HTTP_201_CREATED, summary="Create a weekly schedule template")
def create_timetable_entry(
    payload: TimetableCreateRequest,
    manager: User = Depends(require_roles(RoleName.MANAGER)),
    db: Session = Depends(get_db),
) -> dict:
    start_t = _parse_hhmm(payload.start_time)
    end_t = _parse_hhmm(payload.end_time)
    if end_t <= start_t:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="End time must be after start time.",
        )

    tc = db.execute(select(TrialClass).where(TrialClass.id == payload.trial_class_id)).scalar_one_or_none()
    if tc is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Trial class not found.")
    tr = db.execute(select(Trainer).where(Trainer.id == payload.trainer_id)).scalar_one_or_none()
    if tr is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Trainer not found.")

    if payload.is_active:
        _check_trainer_conflict(
            db,
            trainer_id=payload.trainer_id,
            day_of_week=payload.day_of_week,
            start_t=start_t,
            end_t=end_t,
        )

    tmpl = WeeklyScheduleTemplate(
        trial_class_id=payload.trial_class_id,
        trainer_id=payload.trainer_id,
        day_of_week=payload.day_of_week,
        start_time=start_t,
        end_time=end_t,
        max_capacity=payload.max_capacity,
        is_active=payload.is_active,
    )
    db.add(tmpl)
    db.flush()

    log_audit_event(
        db,
        action="timetable.created",
        entity_type="weekly_schedule_template",
        entity_id=str(tmpl.id),
        actor=manager,
        details={
            "class_name": tc.name,
            "trainer_name": tr.full_name,
            "day": DAY_NAMES[payload.day_of_week],
            "time": f"{payload.start_time}-{payload.end_time}",
            "max_capacity": payload.max_capacity,
        },
        commit=False,
    )
    db.commit()
    db.refresh(tmpl)
    tmpl = db.execute(
        select(WeeklyScheduleTemplate)
        .options(joinedload(WeeklyScheduleTemplate.trial_class), joinedload(WeeklyScheduleTemplate.trainer))
        .where(WeeklyScheduleTemplate.id == tmpl.id)
    ).scalar_one()
    return _serialize_template(tmpl)


@router.patch("/timetable/{template_id}", summary="Edit a weekly schedule template")
def update_timetable_entry(
    template_id: int,
    payload: TimetableUpdateRequest,
    manager: User = Depends(require_roles(RoleName.MANAGER)),
    db: Session = Depends(get_db),
) -> dict:
    tmpl = db.execute(
        select(WeeklyScheduleTemplate)
        .options(joinedload(WeeklyScheduleTemplate.trial_class), joinedload(WeeklyScheduleTemplate.trainer))
        .where(WeeklyScheduleTemplate.id == template_id)
    ).scalar_one_or_none()
    if tmpl is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Schedule template not found.")

    new_class_id = payload.trial_class_id if payload.trial_class_id is not None else tmpl.trial_class_id
    new_trainer_id = payload.trainer_id if payload.trainer_id is not None else tmpl.trainer_id
    new_dow = payload.day_of_week if payload.day_of_week is not None else tmpl.day_of_week
    new_start = _parse_hhmm(payload.start_time) if payload.start_time is not None else tmpl.start_time
    new_end = _parse_hhmm(payload.end_time) if payload.end_time is not None else tmpl.end_time
    new_cap = payload.max_capacity if payload.max_capacity is not None else tmpl.max_capacity
    new_active = payload.is_active if payload.is_active is not None else tmpl.is_active

    if new_end <= new_start:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="End time must be after start time.",
        )

    if new_active:
        _check_trainer_conflict(
            db,
            trainer_id=new_trainer_id,
            day_of_week=new_dow,
            start_t=new_start,
            end_t=new_end,
            exclude_template_id=tmpl.id,
        )

    tmpl.trial_class_id = new_class_id
    tmpl.trainer_id = new_trainer_id
    tmpl.day_of_week = new_dow
    tmpl.start_time = new_start
    tmpl.end_time = new_end
    tmpl.max_capacity = new_cap
    tmpl.is_active = new_active

    log_audit_event(
        db,
        action="timetable.updated",
        entity_type="weekly_schedule_template",
        entity_id=str(tmpl.id),
        actor=manager,
        details={"day": DAY_NAMES[new_dow], "max_capacity": new_cap, "is_active": new_active},
        commit=False,
    )
    db.commit()
    tmpl = db.execute(
        select(WeeklyScheduleTemplate)
        .options(joinedload(WeeklyScheduleTemplate.trial_class), joinedload(WeeklyScheduleTemplate.trainer))
        .where(WeeklyScheduleTemplate.id == tmpl.id)
    ).scalar_one()
    return _serialize_template(tmpl)


@router.delete("/timetable/{template_id}", summary="Delete a weekly schedule template")
def delete_timetable_entry(
    template_id: int,
    manager: User = Depends(require_roles(RoleName.MANAGER)),
    db: Session = Depends(get_db),
) -> dict:
    tmpl = db.execute(
        select(WeeklyScheduleTemplate).where(WeeklyScheduleTemplate.id == template_id)
    ).scalar_one_or_none()
    if tmpl is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Schedule template not found.")

    db.delete(tmpl)
    log_audit_event(
        db,
        action="timetable.deleted",
        entity_type="weekly_schedule_template",
        entity_id=str(template_id),
        actor=manager,
        details={"template_id": template_id},
        commit=False,
    )
    db.commit()
    return {"message": "Schedule template deleted."}


# ---------------------------------------------------------------------------
# 2. Classes & Trainers Management
# ---------------------------------------------------------------------------

class ClassUpdateRequest(BaseModel):
    description: Optional[str] = Field(default=None, max_length=1000)
    default_duration_minutes: Optional[int] = Field(default=None, gt=0, le=240)
    default_capacity: Optional[int] = Field(default=None, gt=0, le=100)
    is_active: Optional[bool] = None


class TrainerCreateRequest(BaseModel):
    full_name: str = Field(min_length=2, max_length=150)
    specialization: str = Field(min_length=2, max_length=150)
    bio: str = Field(default="", max_length=1000)
    phone: Optional[str] = Field(default=None, max_length=15)


class TrainerUpdateRequest(BaseModel):
    full_name: Optional[str] = Field(default=None, min_length=2, max_length=150)
    specialization: Optional[str] = Field(default=None, min_length=2, max_length=150)
    bio: Optional[str] = Field(default=None, max_length=1000)
    phone: Optional[str] = Field(default=None, max_length=15)
    is_active: Optional[bool] = None


@router.get("/classes", summary="List all trial classes (Manager)")
def list_manager_classes(
    _manager: User = Depends(require_roles(RoleName.MANAGER)),
    db: Session = Depends(get_db),
) -> List[dict]:
    rows = db.execute(select(TrialClass).order_by(TrialClass.id)).scalars().all()
    return [
        {
            "id": c.id,
            "name": c.name,
            "slug": c.slug,
            "description": c.description,
            "default_duration_minutes": c.default_duration_minutes,
            "default_capacity": c.default_capacity,
            "is_active": c.is_active,
        }
        for c in rows
    ]


@router.patch("/classes/{class_id}", summary="Edit trial class details and default capacity")
def update_manager_class(
    class_id: int,
    payload: ClassUpdateRequest,
    manager: User = Depends(require_roles(RoleName.MANAGER)),
    db: Session = Depends(get_db),
) -> dict:
    tc = db.execute(select(TrialClass).where(TrialClass.id == class_id)).scalar_one_or_none()
    if tc is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Trial class not found.")
    if payload.description is not None:
        tc.description = payload.description.strip()
    if payload.default_duration_minutes is not None:
        tc.default_duration_minutes = payload.default_duration_minutes
    if payload.default_capacity is not None:
        tc.default_capacity = payload.default_capacity
    if payload.is_active is not None:
        tc.is_active = payload.is_active

    log_audit_event(
        db,
        action="trial_class.updated",
        entity_type="trial_class",
        entity_id=str(tc.id),
        actor=manager,
        details={"name": tc.name, "default_capacity": tc.default_capacity},
        commit=False,
    )
    db.commit()
    db.refresh(tc)
    return {
        "id": tc.id,
        "name": tc.name,
        "slug": tc.slug,
        "description": tc.description,
        "default_duration_minutes": tc.default_duration_minutes,
        "default_capacity": tc.default_capacity,
        "is_active": tc.is_active,
    }


@router.get("/trainers", summary="List all trainers (Manager)")
def list_manager_trainers(
    _manager: User = Depends(require_roles(RoleName.MANAGER)),
    db: Session = Depends(get_db),
) -> List[dict]:
    rows = db.execute(select(Trainer).order_by(Trainer.id)).scalars().all()
    return [
        {
            "id": t.id,
            "full_name": t.full_name,
            "specialization": t.specialization,
            "bio": t.bio,
            "phone": t.phone,
            "is_active": t.is_active,
        }
        for t in rows
    ]


@router.post("/trainers", status_code=status.HTTP_201_CREATED, summary="Add a new trainer")
def create_trainer(
    payload: TrainerCreateRequest,
    manager: User = Depends(require_roles(RoleName.MANAGER)),
    db: Session = Depends(get_db),
) -> dict:
    tr = Trainer(
        full_name=payload.full_name.strip(),
        specialization=payload.specialization.strip(),
        bio=payload.bio.strip(),
        phone=payload.phone.strip() if payload.phone else None,
        is_active=True,
    )
    db.add(tr)
    db.flush()
    log_audit_event(
        db,
        action="trainer.created",
        entity_type="trainer",
        entity_id=str(tr.id),
        actor=manager,
        details={"full_name": tr.full_name, "specialization": tr.specialization},
        commit=False,
    )
    db.commit()
    db.refresh(tr)
    return {
        "id": tr.id,
        "full_name": tr.full_name,
        "specialization": tr.specialization,
        "bio": tr.bio,
        "phone": tr.phone,
        "is_active": tr.is_active,
    }


@router.patch("/trainers/{trainer_id}", summary="Update trainer profile or status")
def update_trainer(
    trainer_id: int,
    payload: TrainerUpdateRequest,
    manager: User = Depends(require_roles(RoleName.MANAGER)),
    db: Session = Depends(get_db),
) -> dict:
    tr = db.execute(select(Trainer).where(Trainer.id == trainer_id)).scalar_one_or_none()
    if tr is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Trainer not found.")
    if payload.full_name is not None:
        tr.full_name = payload.full_name.strip()
    if payload.specialization is not None:
        tr.specialization = payload.specialization.strip()
    if payload.bio is not None:
        tr.bio = payload.bio.strip()
    if payload.phone is not None:
        tr.phone = payload.phone.strip() or None
    if payload.is_active is not None:
        tr.is_active = payload.is_active

    log_audit_event(
        db,
        action="trainer.updated",
        entity_type="trainer",
        entity_id=str(tr.id),
        actor=manager,
        details={"full_name": tr.full_name, "is_active": tr.is_active},
        commit=False,
    )
    db.commit()
    db.refresh(tr)
    return {
        "id": tr.id,
        "full_name": tr.full_name,
        "specialization": tr.specialization,
        "bio": tr.bio,
        "phone": tr.phone,
        "is_active": tr.is_active,
    }


# ---------------------------------------------------------------------------
# 3. Holiday Closures Management
# ---------------------------------------------------------------------------

class HolidayCreateRequest(BaseModel):
    closure_date: date
    title: str = Field(min_length=2, max_length=150)
    reason: str = Field(default="", max_length=1000)


@router.get("/holidays", summary="List declared holiday closures")
def list_holidays(
    _manager: User = Depends(require_roles(RoleName.MANAGER)),
    db: Session = Depends(get_db),
) -> List[dict]:
    rows = db.execute(
        select(HolidayClosure).order_by(HolidayClosure.closure_date.desc())
    ).scalars().all()
    return [
        {
            "id": h.id,
            "closure_date": h.closure_date.isoformat(),
            "title": h.title,
            "reason": h.reason,
            "affected_bookings_count": h.affected_bookings_count,
            "created_at": h.created_at.isoformat(),
        }
        for h in rows
    ]


@router.post("/holidays", status_code=status.HTTP_201_CREATED, summary="Declare holiday closure and cancel affected bookings")
def declare_holiday(
    payload: HolidayCreateRequest,
    manager: User = Depends(require_roles(RoleName.MANAGER)),
    db: Session = Depends(get_db),
) -> dict:
    existing = db.execute(
        select(HolidayClosure).where(HolidayClosure.closure_date == payload.closure_date)
    ).scalar_one_or_none()
    if existing is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Holiday closure already declared for {payload.closure_date}.",
        )

    now = datetime.now(timezone.utc)
    schedules = db.execute(
        select(ClassSchedule)
        .options(joinedload(ClassSchedule.trial_class))
        .where(ClassSchedule.session_date == payload.closure_date)
    ).scalars().all()

    affected_bookings_count = 0
    prepared_messages_count = 0
    skipped_opt_out_count = 0

    for sched in schedules:
        sched.status = ScheduleStatus.CANCELLED_HOLIDAY.value
        sched.is_holiday_affected = True
        sched.booked_count = 0

        bookings = db.execute(
            select(Booking).where(
                Booking.schedule_id == sched.id,
                Booking.status.in_([
                    BookingStatus.CONFIRMED.value,
                    BookingStatus.CHECKED_IN.value,
                    BookingStatus.WAITLISTED.value,
                ]),
            )
        ).scalars().all()

        cls_name = sched.trial_class.name if sched.trial_class else "Trial Class"
        for b in bookings:
            old_status = b.status
            b.status = BookingStatus.CANCELLED.value
            b.cancelled_at = now
            b.cancellation_reason = f"Holiday closure: {payload.title}"
            affected_bookings_count += 1

            db.add(
                BookingHistory(
                    booking_id=b.id,
                    from_status=old_status,
                    to_status=BookingStatus.CANCELLED.value,
                    changed_by_user_id=manager.id,
                    note=f"Cancelled automatically due to holiday closure ({payload.title}).",
                    created_at=now,
                )
            )

            _, created = prepare_outbox_message(
                db,
                booking=b,
                recipient_mobile=b.mobile_number,
                recipient_name=b.visitor_name,
                opt_in_reminders=b.opt_in_reminders,
                message_type=MessageType.HOLIDAY_CANCELLATION,
                dedupe_key=f"holiday_cancellation:{b.id}:{payload.closure_date.isoformat()}",
                draft_body=(
                    f"Hi {b.visitor_name}, our gym is closed on {payload.closure_date} for "
                    f"{payload.title}. Your {cls_name} trial ({b.booking_code}) has been cancelled. "
                    f"Please visit our booking page anytime to pick a new date!"
                ),
                scheduled_for=now,
            )
            if created:
                if b.opt_in_reminders:
                    prepared_messages_count += 1
                else:
                    skipped_opt_out_count += 1

        # Cancel any open waitlist entries on this date
        wl_rows = db.execute(
            select(Waitlist).where(
                Waitlist.schedule_id == sched.id,
                Waitlist.status.in_([WaitlistStatus.WAITING.value, WaitlistStatus.OFFERED.value]),
            )
        ).scalars().all()
        for wl in wl_rows:
            wl.status = WaitlistStatus.CANCELLED.value
            wl.responded_at = now

    closure = HolidayClosure(
        closure_date=payload.closure_date,
        title=payload.title.strip(),
        reason=payload.reason.strip(),
        affected_bookings_count=affected_bookings_count,
        declared_by_user_id=manager.id,
    )
    db.add(closure)
    db.flush()

    log_audit_event(
        db,
        action="holiday.declared",
        entity_type="holiday_closure",
        entity_id=str(closure.id),
        actor=manager,
        details={
            "closure_date": payload.closure_date.isoformat(),
            "title": closure.title,
            "schedules_closed": len(schedules),
            "affected_bookings": affected_bookings_count,
            "messages_prepared": prepared_messages_count,
            "skipped_opt_out": skipped_opt_out_count,
        },
        commit=False,
    )
    db.commit()
    db.refresh(closure)
    return {
        "id": closure.id,
        "closure_date": closure.closure_date.isoformat(),
        "title": closure.title,
        "reason": closure.reason,
        "affected_bookings_count": affected_bookings_count,
        "schedules_closed": len(schedules),
        "messages_prepared": prepared_messages_count,
        "skipped_opt_out": skipped_opt_out_count,
    }


@router.delete("/holidays/{holiday_id}", summary="Remove a holiday closure record")
def delete_holiday(
    holiday_id: int,
    manager: User = Depends(require_roles(RoleName.MANAGER)),
    db: Session = Depends(get_db),
) -> dict:
    h = db.execute(select(HolidayClosure).where(HolidayClosure.id == holiday_id)).scalar_one_or_none()
    if h is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Holiday record not found.")
    closure_date = h.closure_date.isoformat()
    db.delete(h)
    log_audit_event(
        db,
        action="holiday.deleted",
        entity_type="holiday_closure",
        entity_id=str(holiday_id),
        actor=manager,
        details={"closure_date": closure_date},
        commit=False,
    )
    db.commit()
    return {"message": f"Holiday closure for {closure_date} removed."}


# ---------------------------------------------------------------------------
# 4. Offers Management
# ---------------------------------------------------------------------------

class OfferCreateRequest(BaseModel):
    title: str = Field(min_length=2, max_length=150)
    description: str = Field(default="", max_length=1000)
    discount_text: str = Field(min_length=2, max_length=120)
    valid_from: date
    valid_until: date
    is_active: bool = True


class OfferUpdateRequest(BaseModel):
    title: Optional[str] = Field(default=None, min_length=2, max_length=150)
    description: Optional[str] = Field(default=None, max_length=1000)
    discount_text: Optional[str] = Field(default=None, min_length=2, max_length=120)
    valid_from: Optional[date] = None
    valid_until: Optional[date] = None
    is_active: Optional[bool] = None


def _serialize_offer(o: ActiveOffer) -> dict:
    today = date.today()
    currently_valid = o.is_active and (o.valid_from <= today <= o.valid_until)
    return {
        "id": o.id,
        "title": o.title,
        "description": o.description,
        "discount_text": o.discount_text,
        "valid_from": o.valid_from.isoformat(),
        "valid_until": o.valid_until.isoformat(),
        "is_active": o.is_active,
        "is_currently_valid": currently_valid,
        "is_expired": o.valid_until < today,
    }


@router.get("/offers", summary="List all offers (Manager & Front Desk read)")
def list_offers(
    only_valid: bool = Query(default=False),
    _user: User = Depends(require_roles(RoleName.MANAGER, RoleName.FRONT_DESK)),
    db: Session = Depends(get_db),
) -> List[dict]:
    rows = db.execute(select(ActiveOffer).order_by(ActiveOffer.valid_until.desc(), ActiveOffer.id.desc())).scalars().all()
    items = [_serialize_offer(o) for o in rows]
    if only_valid:
        items = [i for i in items if i["is_currently_valid"]]
    return items


@router.post("/offers", status_code=status.HTTP_201_CREATED, summary="Create a manager-approved offer")
def create_offer(
    payload: OfferCreateRequest,
    manager: User = Depends(require_roles(RoleName.MANAGER)),
    db: Session = Depends(get_db),
) -> dict:
    if payload.valid_until < payload.valid_from:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="valid_until date must be on or after valid_from date.",
        )
    offer = ActiveOffer(
        title=payload.title.strip(),
        description=payload.description.strip(),
        discount_text=payload.discount_text.strip(),
        valid_from=payload.valid_from,
        valid_until=payload.valid_until,
        is_active=payload.is_active,
        approved_by_user_id=manager.id,
    )
    db.add(offer)
    db.flush()
    log_audit_event(
        db,
        action="offer.created",
        entity_type="active_offer",
        entity_id=str(offer.id),
        actor=manager,
        details={"title": offer.title, "is_active": offer.is_active},
        commit=False,
    )
    db.commit()
    db.refresh(offer)
    return _serialize_offer(offer)


@router.patch("/offers/{offer_id}", summary="Edit, activate, or deactivate an offer")
def update_offer(
    offer_id: int,
    payload: OfferUpdateRequest,
    manager: User = Depends(require_roles(RoleName.MANAGER)),
    db: Session = Depends(get_db),
) -> dict:
    offer = db.execute(select(ActiveOffer).where(ActiveOffer.id == offer_id)).scalar_one_or_none()
    if offer is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Offer not found.")

    vf = payload.valid_from if payload.valid_from is not None else offer.valid_from
    vu = payload.valid_until if payload.valid_until is not None else offer.valid_until
    if vu < vf:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="valid_until date must be on or after valid_from date.",
        )

    if payload.title is not None:
        offer.title = payload.title.strip()
    if payload.description is not None:
        offer.description = payload.description.strip()
    if payload.discount_text is not None:
        offer.discount_text = payload.discount_text.strip()
    offer.valid_from = vf
    offer.valid_until = vu
    if payload.is_active is not None:
        offer.is_active = payload.is_active

    log_audit_event(
        db,
        action="offer.updated",
        entity_type="active_offer",
        entity_id=str(offer.id),
        actor=manager,
        details={"title": offer.title, "is_active": offer.is_active},
        commit=False,
    )
    db.commit()
    db.refresh(offer)
    return _serialize_offer(offer)
