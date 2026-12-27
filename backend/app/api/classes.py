from datetime import date
from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session, joinedload

from app.api.serializers import is_past_date_or_started, serialize_schedule
from app.core.database import get_db
from app.models.entities import ClassSchedule, GymClass, Trainer, User
from app.schemas.schemas import GymClassResponse, ScheduleResponse

router = APIRouter(tags=["Classes & Schedules"])


@router.get("/classes", response_model=List[GymClassResponse])
def list_active_classes(
    category: Optional[str] = Query(default=None),
    db: Session = Depends(get_db),
):
    query = db.query(GymClass).filter(GymClass.is_active.is_(True))
    if category:
        query = query.filter(GymClass.category.ilike(category.strip()))
    return query.order_by(GymClass.name.asc()).all()


@router.get("/classes/{class_id}", response_model=GymClassResponse)
def get_class(class_id: int, db: Session = Depends(get_db)):
    gym_class = db.query(GymClass).filter(GymClass.id == class_id, GymClass.is_active.is_(True)).first()
    if not gym_class:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Class not found.")
    return gym_class


@router.get("/schedules", response_model=List[ScheduleResponse])
def list_upcoming_schedules(
    class_id: Optional[int] = Query(default=None),
    schedule_date: Optional[date] = Query(default=None),
    include_past: bool = Query(default=False),
    db: Session = Depends(get_db),
):
    query = (
        db.query(ClassSchedule)
        .options(
            joinedload(ClassSchedule.gym_class),
            joinedload(ClassSchedule.trainer).joinedload(Trainer.user),
        )
        .join(GymClass, ClassSchedule.class_id == GymClass.id)
        .join(Trainer, ClassSchedule.trainer_id == Trainer.id)
        .join(User, Trainer.user_id == User.id)
        .filter(
            ClassSchedule.is_active.is_(True),
            GymClass.is_active.is_(True),
            Trainer.is_active.is_(True),
            User.is_active.is_(True),
        )
    )
    if class_id is not None:
        query = query.filter(ClassSchedule.class_id == class_id)
    if schedule_date is not None:
        query = query.filter(ClassSchedule.schedule_date == schedule_date)
    if not include_past:
        query = query.filter(ClassSchedule.schedule_date >= date.today())

    schedules = query.order_by(ClassSchedule.schedule_date.asc(), ClassSchedule.start_time.asc()).all()
    if not include_past:
        schedules = [
            s for s in schedules if not is_past_date_or_started(s.schedule_date, s.start_time)
        ]
    return [serialize_schedule(s) for s in schedules]


@router.get("/schedules/{schedule_id}", response_model=ScheduleResponse)
def get_schedule(schedule_id: int, db: Session = Depends(get_db)):
    schedule = (
        db.query(ClassSchedule)
        .options(
            joinedload(ClassSchedule.gym_class),
            joinedload(ClassSchedule.trainer).joinedload(Trainer.user),
        )
        .filter(ClassSchedule.id == schedule_id, ClassSchedule.is_active.is_(True))
        .first()
    )
    if not schedule:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Schedule not found.")
    return serialize_schedule(schedule)
