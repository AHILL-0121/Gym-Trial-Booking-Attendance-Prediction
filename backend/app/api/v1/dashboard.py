"""Protected role-scoped dashboard summary endpoints backed by live database queries."""

from datetime import date, timedelta
from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import case, func, select
from sqlalchemy.orm import Session, joinedload

from app.api.deps import require_roles
from app.db.session import get_db
from app.models.entities import (
    ActiveOffer,
    AuditLog,
    Booking,
    ClassSchedule,
    EnquiryRecord,
    FollowUpRecord,
    HolidayClosure,
    MessageOutbox,
    Trainer,
    TrialClass,
    User,
    Waitlist,
)
from app.models.enums import (
    BookingStatus,
    FollowUpOutcome,
    MessageStatus,
    RoleName,
    ScheduleStatus,
    WaitlistStatus,
)

router = APIRouter(prefix="/dashboard", tags=["Dashboards"])


@router.get("/catalog", summary="Public trial class catalog and upcoming slot counts")
def public_catalog(db: Session = Depends(get_db)) -> dict:
    today = date.today()
    classes = db.execute(
        select(TrialClass).where(TrialClass.is_active.is_(True)).order_by(TrialClass.id)
    ).scalars().all()

    items: List[dict] = []
    for tc in classes:
        upcoming_count = db.execute(
            select(func.count(ClassSchedule.id)).where(
                ClassSchedule.trial_class_id == tc.id,
                ClassSchedule.session_date >= today,
                ClassSchedule.status == ScheduleStatus.SCHEDULED.value,
            )
        ).scalar_one()
        items.append(
            {
                "id": tc.id,
                "name": tc.name,
                "slug": tc.slug,
                "description": tc.description,
                "default_duration_minutes": tc.default_duration_minutes,
                "default_capacity": tc.default_capacity,
                "upcoming_slots": int(upcoming_count),
            }
        )

    active_offers = db.execute(
        select(ActiveOffer)
        .where(
            ActiveOffer.is_active.is_(True),
            ActiveOffer.valid_until >= today,
        )
        .order_by(ActiveOffer.valid_until.asc())
    ).scalars().all()

    return {
        "trial_classes": items,
        "active_offers_count": len(active_offers),
        "trainers_count": int(
            db.execute(select(func.count(Trainer.id)).where(Trainer.is_active.is_(True))).scalar_one()
        ),
    }


@router.get("/front-desk", summary="Front desk operational summary (Front Desk & Manager)")
def front_desk_summary(
    _user: User = Depends(require_roles(RoleName.FRONT_DESK, RoleName.MANAGER)),
    db: Session = Depends(get_db),
) -> dict:
    today = date.today()
    tomorrow = today + timedelta(days=1)

    today_bookings = int(
        db.execute(
            select(func.count(Booking.id))
            .join(ClassSchedule, Booking.schedule_id == ClassSchedule.id)
            .where(
                ClassSchedule.session_date == today,
                Booking.status.notin_([BookingStatus.CANCELLED.value]),
            )
        ).scalar_one()
    )
    tomorrow_bookings = int(
        db.execute(
            select(func.count(Booking.id))
            .join(ClassSchedule, Booking.schedule_id == ClassSchedule.id)
            .where(
                ClassSchedule.session_date == tomorrow,
                Booking.status.notin_([BookingStatus.CANCELLED.value]),
            )
        ).scalar_one()
    )
    waitlist_waiting = int(
        db.execute(
            select(func.count(Waitlist.id)).where(
                Waitlist.status.in_([WaitlistStatus.WAITING.value, WaitlistStatus.OFFERED.value])
            )
        ).scalar_one()
    )
    pending_messages = int(
        db.execute(
            select(func.count(MessageOutbox.id)).where(
                MessageOutbox.status == MessageStatus.PENDING_REVIEW.value
            )
        ).scalar_one()
    )
    thinking_followups = int(
        db.execute(
            select(func.count(FollowUpRecord.id)).where(
                FollowUpRecord.outcome == FollowUpOutcome.THINKING.value
            )
        ).scalar_one()
    )

    upcoming_rows = db.execute(
        select(Booking)
        .options(
            joinedload(Booking.schedule).joinedload(ClassSchedule.trial_class),
            joinedload(Booking.schedule).joinedload(ClassSchedule.trainer),
        )
        .join(ClassSchedule, Booking.schedule_id == ClassSchedule.id)
        .where(
            ClassSchedule.session_date >= today,
            Booking.status.notin_([BookingStatus.CANCELLED.value]),
        )
        .order_by(ClassSchedule.session_date.asc(), ClassSchedule.start_time.asc(), Booking.id.asc())
        .limit(12)
    ).scalars().all()

    return {
        "kpis": {
            "today_bookings": today_bookings,
            "tomorrow_bookings": tomorrow_bookings,
            "waitlist_active": waitlist_waiting,
            "pending_outbox_messages": pending_messages,
            "open_thinking_followups": thinking_followups,
            "total_enquiries": int(db.execute(select(func.count(EnquiryRecord.id))).scalar_one()),
        },
        "upcoming_bookings": [
            {
                "id": b.id,
                "booking_code": b.booking_code,
                "visitor_name": b.visitor_name,
                "mobile_number": b.mobile_number,
                "class_name": b.schedule.trial_class.name,
                "trainer_name": b.schedule.trainer.full_name,
                "session_date": b.schedule.session_date.isoformat(),
                "start_time": b.schedule.start_time.strftime("%H:%M"),
                "status": b.status,
                "opt_in_reminders": b.opt_in_reminders,
            }
            for b in upcoming_rows
        ],
    }


@router.get("/trainer", summary="Trainer-scoped classes and roster (strictly isolated)")
def trainer_summary(
    trainer_id: Optional[int] = Query(default=None, description="Manager-only optional filter"),
    current_user: User = Depends(require_roles(RoleName.TRAINER, RoleName.MANAGER)),
    db: Session = Depends(get_db),
) -> dict:
    is_manager = current_user.role.name == RoleName.MANAGER.value
    if not is_manager:
        if current_user.trainer_profile is None:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Trainer profile is not linked to this user account.",
            )
        if trainer_id is not None and trainer_id != current_user.trainer_profile.id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Trainers cannot access other trainers' class records.",
            )
        scoped_trainer_id = current_user.trainer_profile.id
    else:
        scoped_trainer_id = trainer_id

    today = date.today()
    trainer_info = None
    if scoped_trainer_id is not None:
        t = db.execute(select(Trainer).where(Trainer.id == scoped_trainer_id)).scalar_one_or_none()
        if t is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Trainer not found.")
        trainer_info = {
            "id": t.id,
            "full_name": t.full_name,
            "specialization": t.specialization,
        }

    sched_query = (
        select(ClassSchedule)
        .options(
            joinedload(ClassSchedule.trial_class),
            joinedload(ClassSchedule.trainer),
            joinedload(ClassSchedule.bookings),
        )
        .where(ClassSchedule.session_date >= today)
        .order_by(ClassSchedule.session_date.asc(), ClassSchedule.start_time.asc())
        .limit(12)
    )
    if scoped_trainer_id is not None:
        sched_query = sched_query.where(ClassSchedule.trainer_id == scoped_trainer_id)
    upcoming_classes = db.execute(sched_query).unique().scalars().all()

    hist_query = select(
        func.count(Booking.id).label("total"),
        func.sum(case((Booking.status == BookingStatus.ATTENDED.value, 1), else_=0)).label("attended"),
        func.sum(case((Booking.status == BookingStatus.NO_SHOW.value, 1), else_=0)).label("no_show"),
    ).join(ClassSchedule, Booking.schedule_id == ClassSchedule.id)
    if scoped_trainer_id is not None:
        hist_query = hist_query.where(ClassSchedule.trainer_id == scoped_trainer_id)
    totals = db.execute(hist_query).one()
    attended_cnt = int(totals.attended or 0)
    no_show_cnt = int(totals.no_show or 0)
    decided = attended_cnt + no_show_cnt
    show_up_rate = round((attended_cnt / decided) * 100, 1) if decided > 0 else 0.0

    return {
        "scoped_trainer": trainer_info,
        "kpis": {
            "total_assigned_bookings": int(totals.total or 0),
            "attended_count": attended_cnt,
            "no_show_count": no_show_cnt,
            "show_up_rate_pct": show_up_rate,
            "upcoming_sessions_shown": len(upcoming_classes),
        },
        "upcoming_classes": [
            {
                "schedule_id": s.id,
                "class_name": s.trial_class.name,
                "trainer_name": s.trainer.full_name,
                "session_date": s.session_date.isoformat(),
                "start_time": s.start_time.strftime("%H:%M"),
                "end_time": s.end_time.strftime("%H:%M"),
                "booked_count": s.booked_count,
                "max_capacity": s.max_capacity,
                "status": s.status,
                "visitors": [
                    {
                        "booking_code": b.booking_code,
                        "visitor_name": b.visitor_name,
                        "fitness_goal": b.fitness_goal,
                        "status": b.status,
                    }
                    for b in s.bookings
                    if b.status != BookingStatus.CANCELLED.value
                ],
            }
            for s in upcoming_classes
        ],
    }


@router.get("/manager", summary="Manager business overview from live DB (Manager only)")
def manager_summary(
    _manager: User = Depends(require_roles(RoleName.MANAGER)),
    db: Session = Depends(get_db),
) -> dict:
    total_bookings = int(db.execute(select(func.count(Booking.id))).scalar_one())
    attended_count = int(
        db.execute(
            select(func.count(Booking.id)).where(Booking.status == BookingStatus.ATTENDED.value)
        ).scalar_one()
    )
    no_show_count = int(
        db.execute(
            select(func.count(Booking.id)).where(Booking.status == BookingStatus.NO_SHOW.value)
        ).scalar_one()
    )
    cancelled_count = int(
        db.execute(
            select(func.count(Booking.id)).where(Booking.status == BookingStatus.CANCELLED.value)
        ).scalar_one()
    )
    joined_count = int(
        db.execute(
            select(func.count(Booking.id)).where(Booking.outcome == FollowUpOutcome.JOINED.value)
        ).scalar_one()
    )

    decided = attended_count + no_show_count
    show_up_rate = round((attended_count / decided) * 100, 1) if decided > 0 else 0.0
    conversion_rate = round((joined_count / attended_count) * 100, 1) if attended_count > 0 else 0.0

    class_rows = db.execute(
        select(
            TrialClass.name,
            func.count(Booking.id).label("total"),
            func.sum(case((Booking.status == BookingStatus.ATTENDED.value, 1), else_=0)).label("attended"),
            func.sum(case((Booking.status == BookingStatus.NO_SHOW.value, 1), else_=0)).label("no_show"),
            func.sum(case((Booking.outcome == FollowUpOutcome.JOINED.value, 1), else_=0)).label("joined"),
        )
        .join(ClassSchedule, ClassSchedule.trial_class_id == TrialClass.id)
        .join(Booking, Booking.schedule_id == ClassSchedule.id)
        .group_by(TrialClass.name)
        .order_by(func.count(Booking.id).desc())
    ).all()

    active_offers = db.execute(
        select(ActiveOffer).order_by(ActiveOffer.valid_until.asc())
    ).scalars().all()
    recent_logs = db.execute(
        select(AuditLog).order_by(AuditLog.created_at.desc(), AuditLog.id.desc()).limit(8)
    ).scalars().all()

    return {
        "kpis": {
            "total_bookings": total_bookings,
            "attended_count": attended_count,
            "no_show_count": no_show_count,
            "cancelled_count": cancelled_count,
            "joined_count": joined_count,
            "show_up_rate_pct": show_up_rate,
            "conversion_rate_pct": conversion_rate,
            "enquiries_count": int(db.execute(select(func.count(EnquiryRecord.id))).scalar_one()),
            "follow_up_notes_count": int(db.execute(select(func.count(FollowUpRecord.id))).scalar_one()),
            "holiday_closures_count": int(db.execute(select(func.count(HolidayClosure.id))).scalar_one()),
            "active_offers_count": int(sum(1 for o in active_offers if o.is_active)),
            "trainers_count": int(db.execute(select(func.count(Trainer.id))).scalar_one()),
        },
        "class_breakdown": [
            {
                "class_name": row.name,
                "total": int(row.total or 0),
                "attended": int(row.attended or 0),
                "no_show": int(row.no_show or 0),
                "joined": int(row.joined or 0),
                "show_up_rate_pct": round(
                    (int(row.attended or 0) / (int(row.attended or 0) + int(row.no_show or 0))) * 100, 1
                )
                if (int(row.attended or 0) + int(row.no_show or 0)) > 0
                else 0.0,
            }
            for row in class_rows
        ],
        "active_offers": [
            {
                "id": o.id,
                "title": o.title,
                "discount_text": o.discount_text,
                "valid_until": o.valid_until.isoformat(),
                "is_active": o.is_active,
            }
            for o in active_offers
        ],
        "recent_audit_logs": [
            {
                "id": log.id,
                "action": log.action,
                "actor_role": log.actor_role,
                "entity_type": log.entity_type,
                "entity_id": log.entity_id,
                "created_at": log.created_at.isoformat(),
            }
            for log in recent_logs
        ],
    }
