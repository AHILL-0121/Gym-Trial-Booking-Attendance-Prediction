"""Post-trial outcomes & follow-up management endpoints (Front Desk & Manager)."""

from __future__ import annotations

from datetime import date, datetime, timezone
from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field
from sqlalchemy import or_, select
from sqlalchemy.orm import Session, joinedload

from app.api.deps import require_roles
from app.db.session import get_db
from app.models.entities import (
    ActiveOffer,
    Booking,
    BookingHistory,
    ClassSchedule,
    FollowUpRecord,
    TrialClass,
    User,
)
from app.models.enums import BookingStatus, FollowUpOutcome, MessageType, RoleName
from app.services.audit import log_audit_event
from app.services.outbox import prepare_outbox_message

router = APIRouter(prefix="/followups", tags=["Post-Trial Outcomes & Follow-Ups"])


class FollowUpCreateRequest(BaseModel):
    booking_code: str = Field(min_length=4, max_length=20)
    outcome: FollowUpOutcome
    not_interested_reason: Optional[str] = Field(default=None, max_length=255)
    notes: str = Field(default="", max_length=1500)
    next_follow_up_date: Optional[date] = None
    offer_id: Optional[int] = Field(default=None, gt=0)


class FollowUpUpdateRequest(BaseModel):
    outcome: Optional[FollowUpOutcome] = None
    not_interested_reason: Optional[str] = Field(default=None, max_length=255)
    notes: Optional[str] = Field(default=None, max_length=1500)
    next_follow_up_date: Optional[date] = None
    offer_id: Optional[int] = Field(default=None, gt=0)


class PrepareFollowUpMessageRequest(BaseModel):
    custom_body: Optional[str] = Field(default=None, min_length=5, max_length=1200)
    offer_id: Optional[int] = Field(default=None, gt=0)


def _validate_active_offer(db: Session, offer_id: Optional[int]) -> Optional[ActiveOffer]:
    if offer_id is None:
        return None
    offer = db.execute(select(ActiveOffer).where(ActiveOffer.id == offer_id)).scalar_one_or_none()
    if offer is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Selected offer not found.")
    today = date.today()
    if not offer.is_active or not (offer.valid_from <= today <= offer.valid_until):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Only active, non-expired manager-approved offers can be used in follow-ups or message drafts.",
        )
    return offer


def _serialize_followup(f: FollowUpRecord, offer_map: dict[int, ActiveOffer]) -> dict:
    b = f.booking
    offer = offer_map.get(f.offer_id) if f.offer_id else None
    today = date.today()
    offer_valid = bool(offer and offer.is_active and offer.valid_from <= today <= offer.valid_until)
    return {
        "id": f.id,
        "booking_id": f.booking_id,
        "booking_code": b.booking_code,
        "visitor_name": b.visitor_name,
        "mobile_number": b.mobile_number,
        "fitness_goal": b.fitness_goal,
        "opt_in_reminders": b.opt_in_reminders,
        "class_name": b.schedule.trial_class.name if b.schedule and b.schedule.trial_class else "",
        "session_date": b.schedule.session_date.isoformat() if b.schedule else "",
        "outcome": f.outcome,
        "not_interested_reason": f.not_interested_reason,
        "notes": f.notes,
        "next_follow_up_date": f.next_follow_up_date.isoformat() if f.next_follow_up_date else None,
        "offer_id": f.offer_id,
        "offer_title": offer.title if offer else None,
        "offer_discount_text": offer.discount_text if (offer and offer_valid) else None,
        "offer_is_valid": offer_valid if offer else None,
        "ai_draft_message": f.ai_draft_message,
        "ai_reason_category": f.ai_reason_category,
        "created_at": f.created_at.isoformat(),
        "updated_at": f.updated_at.isoformat(),
    }


@router.get("", summary="List post-trial follow-up records with filters")
def list_followups(
    outcome: Optional[str] = Query(default=None),
    class_slug: Optional[str] = Query(default=None),
    follow_up_date: Optional[date] = Query(default=None),
    q: Optional[str] = Query(default=None),
    limit: int = Query(default=60, ge=1, le=200),
    _actor: User = Depends(require_roles(RoleName.FRONT_DESK, RoleName.MANAGER)),
    db: Session = Depends(get_db),
) -> List[dict]:
    stmt = (
        select(FollowUpRecord)
        .options(
            joinedload(FollowUpRecord.booking)
            .joinedload(Booking.schedule)
            .joinedload(ClassSchedule.trial_class)
        )
        .join(Booking, FollowUpRecord.booking_id == Booking.id)
        .join(ClassSchedule, Booking.schedule_id == ClassSchedule.id)
        .join(TrialClass, ClassSchedule.trial_class_id == TrialClass.id)
        .order_by(FollowUpRecord.created_at.desc(), FollowUpRecord.id.desc())
    )
    if outcome:
        stmt = stmt.where(FollowUpRecord.outcome == outcome.strip().lower())
    if class_slug:
        stmt = stmt.where(TrialClass.slug == class_slug.strip().lower())
    if follow_up_date:
        stmt = stmt.where(FollowUpRecord.next_follow_up_date == follow_up_date)
    if q and q.strip():
        needle = f"%{q.strip()}%"
        stmt = stmt.where(
            or_(
                Booking.booking_code.ilike(needle),
                Booking.visitor_name.ilike(needle),
                Booking.mobile_number.ilike(needle),
                FollowUpRecord.notes.ilike(needle),
            )
        )

    rows = db.execute(stmt.limit(limit)).scalars().all()
    offer_ids = [r.offer_id for r in rows if r.offer_id is not None]
    offer_map: dict[int, ActiveOffer] = {}
    if offer_ids:
        offer_map = {
            o.id: o
            for o in db.execute(select(ActiveOffer).where(ActiveOffer.id.in_(offer_ids))).scalars().all()
        }
    return [_serialize_followup(r, offer_map) for r in rows]


@router.get("/candidates", summary="List attended trial visitors eligible for outcome recording")
def list_outcome_candidates(
    q: Optional[str] = Query(default=None),
    limit: int = Query(default=30, ge=1, le=100),
    _actor: User = Depends(require_roles(RoleName.FRONT_DESK, RoleName.MANAGER)),
    db: Session = Depends(get_db),
) -> List[dict]:
    stmt = (
        select(Booking)
        .options(joinedload(Booking.schedule).joinedload(ClassSchedule.trial_class))
        .where(Booking.status == BookingStatus.ATTENDED.value)
        .order_by(Booking.booked_at.desc(), Booking.id.desc())
    )
    if q and q.strip():
        needle = f"%{q.strip()}%"
        stmt = stmt.where(
            or_(
                Booking.booking_code.ilike(needle),
                Booking.visitor_name.ilike(needle),
                Booking.mobile_number.ilike(needle),
            )
        )
    rows = db.execute(stmt.limit(limit)).scalars().all()
    return [
        {
            "booking_code": b.booking_code,
            "visitor_name": b.visitor_name,
            "mobile_number": b.mobile_number,
            "class_name": b.schedule.trial_class.name,
            "session_date": b.schedule.session_date.isoformat(),
            "fitness_goal": b.fitness_goal,
            "outcome": b.outcome,
            "outcome_reason": b.outcome_reason,
        }
        for b in rows
    ]


@router.post("", status_code=status.HTTP_201_CREATED, summary="Record a post-trial outcome and follow-up note")
def create_followup(
    payload: FollowUpCreateRequest,
    actor: User = Depends(require_roles(RoleName.FRONT_DESK, RoleName.MANAGER)),
    db: Session = Depends(get_db),
) -> dict:
    code = payload.booking_code.strip().upper()
    booking = db.execute(
        select(Booking)
        .options(joinedload(Booking.schedule).joinedload(ClassSchedule.trial_class))
        .where(Booking.booking_code == code)
    ).scalar_one_or_none()
    if booking is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Booking code '{code}' not found.")

    if payload.outcome == FollowUpOutcome.NOT_INTERESTED and not (payload.not_interested_reason or "").strip():
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Please enter a reason when marking a visitor as Not Interested.",
        )

    offer = _validate_active_offer(db, payload.offer_id)

    booking.outcome = payload.outcome.value
    booking.outcome_reason = (
        payload.not_interested_reason.strip()
        if payload.outcome == FollowUpOutcome.NOT_INTERESTED and payload.not_interested_reason
        else None
    )

    rec = FollowUpRecord(
        booking_id=booking.id,
        outcome=payload.outcome.value,
        not_interested_reason=booking.outcome_reason,
        notes=payload.notes.strip(),
        next_follow_up_date=payload.next_follow_up_date,
        offer_id=offer.id if offer else None,
        created_by_user_id=actor.id,
    )
    db.add(rec)
    db.flush()

    db.add(
        BookingHistory(
            booking_id=booking.id,
            from_status=booking.status,
            to_status=booking.status,
            changed_by_user_id=actor.id,
            note=f"Outcome recorded: {payload.outcome.value.replace('_', ' ')}."
            + (f" Reason: {booking.outcome_reason}" if booking.outcome_reason else ""),
        )
    )

    log_audit_event(
        db,
        action="followup.outcome_recorded",
        entity_type="follow_up_record",
        entity_id=str(rec.id),
        actor=actor,
        details={"booking_code": booking.booking_code, "outcome": rec.outcome, "offer_id": rec.offer_id},
        commit=False,
    )
    db.commit()
    db.refresh(rec)
    offer_map = {offer.id: offer} if offer else {}
    return _serialize_followup(rec, offer_map)


@router.patch("/{followup_id}", summary="Edit follow-up notes, date, outcome, or active offer")
def update_followup(
    followup_id: int,
    payload: FollowUpUpdateRequest,
    actor: User = Depends(require_roles(RoleName.FRONT_DESK, RoleName.MANAGER)),
    db: Session = Depends(get_db),
) -> dict:
    rec = db.execute(
        select(FollowUpRecord)
        .options(joinedload(FollowUpRecord.booking).joinedload(Booking.schedule).joinedload(ClassSchedule.trial_class))
        .where(FollowUpRecord.id == followup_id)
    ).scalar_one_or_none()
    if rec is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Follow-up record not found.")

    if payload.outcome is not None:
        if payload.outcome == FollowUpOutcome.NOT_INTERESTED:
            reason = (payload.not_interested_reason if payload.not_interested_reason is not None else rec.not_interested_reason) or ""
            if not reason.strip():
                raise HTTPException(
                    status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                    detail="Please provide a reason for 'not_interested' outcome.",
                )
            rec.not_interested_reason = reason.strip()
        rec.outcome = payload.outcome.value
        rec.booking.outcome = payload.outcome.value
        rec.booking.outcome_reason = rec.not_interested_reason if payload.outcome == FollowUpOutcome.NOT_INTERESTED else None

    if payload.notes is not None:
        rec.notes = payload.notes.strip()
    if payload.next_follow_up_date is not None:
        rec.next_follow_up_date = payload.next_follow_up_date

    offer = None
    if payload.offer_id is not None:
        offer = _validate_active_offer(db, payload.offer_id)
        rec.offer_id = offer.id
    elif rec.offer_id is not None:
        offer = db.execute(select(ActiveOffer).where(ActiveOffer.id == rec.offer_id)).scalar_one_or_none()

    log_audit_event(
        db,
        action="followup.updated",
        entity_type="follow_up_record",
        entity_id=str(rec.id),
        actor=actor,
        details={"outcome": rec.outcome, "next_follow_up_date": str(rec.next_follow_up_date)},
        commit=False,
    )
    db.commit()
    db.refresh(rec)
    offer_map = {offer.id: offer} if offer else {}
    return _serialize_followup(rec, offer_map)


@router.post(
    "/{followup_id}/prepare-message",
    summary="Prepare a post-trial follow-up message draft in the outbox (never auto-sent)",
)
def prepare_followup_message_draft(
    followup_id: int,
    payload: PrepareFollowUpMessageRequest = PrepareFollowUpMessageRequest(),
    actor: User = Depends(require_roles(RoleName.FRONT_DESK, RoleName.MANAGER)),
    db: Session = Depends(get_db),
) -> dict:
    rec = db.execute(
        select(FollowUpRecord)
        .options(joinedload(FollowUpRecord.booking).joinedload(Booking.schedule).joinedload(ClassSchedule.trial_class))
        .where(FollowUpRecord.id == followup_id)
    ).scalar_one_or_none()
    if rec is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Follow-up record not found.")

    offer_id_to_use = payload.offer_id if payload.offer_id is not None else rec.offer_id
    offer = _validate_active_offer(db, offer_id_to_use) if offer_id_to_use is not None else None

    b = rec.booking
    cls_name = b.schedule.trial_class.name
    offer_clause = (
        f" As a current approved offer, you can claim: {offer.discount_text} (valid until {offer.valid_until})."
        if offer is not None
        else ""
    )
    draft_text = (payload.custom_body or "").strip() or (
        f"Hi {b.visitor_name}, thanks for joining our {cls_name} trial at APEX PULSE! "
        f"We'd love to help you reach your goal ({b.fitness_goal}).{offer_clause} "
        f"Let us know if you'd like to lock in your membership slot."
    )

    rec.ai_draft_message = draft_text
    if offer is not None:
        rec.offer_id = offer.id

    entry, created = prepare_outbox_message(
        db,
        booking=b,
        recipient_mobile=b.mobile_number,
        recipient_name=b.visitor_name,
        opt_in_reminders=b.opt_in_reminders,
        message_type=MessageType.POST_TRIAL_FOLLOWUP,
        dedupe_key=f"post_trial_followup:{rec.id}",
        draft_body=draft_text,
        scheduled_for=datetime.now(timezone.utc),
    )

    log_audit_event(
        db,
        action="followup.message_draft_prepared",
        entity_type="message_outbox",
        entity_id=str(entry.id),
        actor=actor,
        details={"follow_up_id": rec.id, "offer_id": offer.id if offer else None, "created_new": created},
        commit=False,
    )
    db.commit()
    return {
        "message": (
            "Follow-up draft queued in Message Outbox for staff review."
            if (created and b.opt_in_reminders)
            else "Visitor opted out — recorded as skipped_opt_out."
            if not b.opt_in_reminders
            else "Follow-up draft already exists in the Message Outbox."
        ),
        "outbox_id": entry.id,
        "outbox_status": entry.status,
        "draft_body": entry.draft_body,
    }
