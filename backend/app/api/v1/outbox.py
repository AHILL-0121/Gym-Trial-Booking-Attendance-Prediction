"""Message outbox review, edit, approve, reject, and manual sent-logging endpoints.

Internal workflow only — no external SMS, WhatsApp, or paid messaging integrations.
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session, joinedload

from app.api.deps import require_roles
from app.db.session import get_db
from app.models.entities import Booking, ClassSchedule, MessageOutbox, User
from app.models.enums import MessageStatus, RoleName
from app.services.audit import log_audit_event

router = APIRouter(prefix="/outbox", tags=["Message Outbox"])


class OutboxEditRequest(BaseModel):
    body: str = Field(min_length=5, max_length=1200)


class OutboxApproveRequest(BaseModel):
    approved_body: Optional[str] = Field(default=None, min_length=5, max_length=1200)


class OutboxRejectRequest(BaseModel):
    reason: Optional[str] = Field(default="Rejected during staff review", max_length=255)


def _serialize_message(msg: MessageOutbox, booking: Optional[Booking]) -> dict:
    return {
        "id": msg.id,
        "booking_id": msg.booking_id,
        "booking_code": booking.booking_code if booking else None,
        "class_name": (
            booking.schedule.trial_class.name
            if booking and booking.schedule and booking.schedule.trial_class
            else None
        ),
        "session_date": (
            booking.schedule.session_date.isoformat()
            if booking and booking.schedule
            else None
        ),
        "recipient_name": msg.recipient_name,
        "recipient_mobile": msg.recipient_mobile,
        "message_type": msg.message_type,
        "dedupe_key": msg.dedupe_key,
        "draft_body": msg.draft_body,
        "approved_body": msg.approved_body,
        "status": msg.status,
        "scheduled_for": msg.scheduled_for.isoformat() if msg.scheduled_for else None,
        "approved_at": msg.approved_at.isoformat() if msg.approved_at else None,
        "logged_sent_at": msg.logged_sent_at.isoformat() if msg.logged_sent_at else None,
        "created_at": msg.created_at.isoformat(),
        "updated_at": msg.updated_at.isoformat(),
    }


@router.get("", summary="List message outbox items with filters and live status counts")
def list_outbox_messages(
    status_filter: Optional[str] = Query(default=None, alias="status"),
    message_type: Optional[str] = Query(default=None),
    q: Optional[str] = Query(default=None),
    limit: int = Query(default=60, ge=1, le=200),
    _actor: User = Depends(require_roles(RoleName.FRONT_DESK, RoleName.MANAGER)),
    db: Session = Depends(get_db),
) -> dict:
    stmt = select(MessageOutbox).order_by(MessageOutbox.created_at.desc(), MessageOutbox.id.desc())
    if status_filter:
        sf = status_filter.strip().lower()
        if sf == "sent":
            stmt = stmt.where(
                MessageOutbox.status.in_([MessageStatus.SENT.value, MessageStatus.LOGGED_SENT.value])
            )
        else:
            stmt = stmt.where(MessageOutbox.status == sf)
    if message_type:
        stmt = stmt.where(MessageOutbox.message_type == message_type.strip().lower())
    if q and q.strip():
        needle = f"%{q.strip()}%"
        stmt = stmt.where(
            or_(
                MessageOutbox.recipient_name.ilike(needle),
                MessageOutbox.recipient_mobile.ilike(needle),
                MessageOutbox.draft_body.ilike(needle),
            )
        )

    msgs: List[MessageOutbox] = list(db.execute(stmt.limit(limit)).scalars().all())
    booking_ids = [m.booking_id for m in msgs if m.booking_id is not None]
    booking_map: dict[int, Booking] = {}
    if booking_ids:
        b_rows = db.execute(
            select(Booking)
            .options(joinedload(Booking.schedule).joinedload(ClassSchedule.trial_class))
            .where(Booking.id.in_(booking_ids))
        ).scalars().all()
        booking_map = {b.id: b for b in b_rows}

    counts_raw = dict(
        db.execute(
            select(MessageOutbox.status, func.count(MessageOutbox.id)).group_by(MessageOutbox.status)
        ).all()
    )
    stats = {
        "pending_review": int(counts_raw.get(MessageStatus.PENDING_REVIEW.value, 0)),
        "approved": int(counts_raw.get(MessageStatus.APPROVED.value, 0)),
        "sent": int(counts_raw.get(MessageStatus.SENT.value, 0)) + int(counts_raw.get(MessageStatus.LOGGED_SENT.value, 0)),
        "rejected": int(counts_raw.get(MessageStatus.REJECTED.value, 0)),
        "skipped_opt_out": int(counts_raw.get(MessageStatus.SKIPPED_OPT_OUT.value, 0)),
    }

    return {
        "stats": stats,
        "messages": [_serialize_message(m, booking_map.get(m.booking_id) if m.booking_id else None) for m in msgs],
    }


def _get_message_or_404(db: Session, message_id: int) -> MessageOutbox:
    msg = db.execute(select(MessageOutbox).where(MessageOutbox.id == message_id)).scalar_one_or_none()
    if msg is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Outbox message not found.")
    return msg


@router.patch("/{message_id}", summary="Edit draft message content before sending")
def edit_outbox_message(
    message_id: int,
    payload: OutboxEditRequest,
    actor: User = Depends(require_roles(RoleName.FRONT_DESK, RoleName.MANAGER)),
    db: Session = Depends(get_db),
) -> dict:
    msg = _get_message_or_404(db, message_id)
    if msg.status not in (MessageStatus.PENDING_REVIEW.value, MessageStatus.APPROVED.value):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Cannot edit a message in status '{msg.status}'.",
        )
    if msg.status == MessageStatus.PENDING_REVIEW.value:
        msg.draft_body = payload.body.strip()
    else:
        msg.approved_body = payload.body.strip()

    log_audit_event(
        db,
        action="outbox.message_edited",
        entity_type="message_outbox",
        entity_id=str(msg.id),
        actor=actor,
        details={"message_type": msg.message_type, "status": msg.status},
        commit=False,
    )
    db.commit()
    db.refresh(msg)
    return {"message": "Draft updated.", "item": _serialize_message(msg, None)}


@router.post("/{message_id}/approve", summary="Approve a pending reminder/confirmation draft")
def approve_outbox_message(
    message_id: int,
    payload: OutboxApproveRequest = OutboxApproveRequest(),
    actor: User = Depends(require_roles(RoleName.FRONT_DESK, RoleName.MANAGER)),
    db: Session = Depends(get_db),
) -> dict:
    msg = _get_message_or_404(db, message_id)
    if msg.status == MessageStatus.SKIPPED_OPT_OUT.value:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Cannot approve a message for an opted-out visitor.",
        )
    if msg.status != MessageStatus.PENDING_REVIEW.value:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Only pending_review messages can be approved (current: '{msg.status}').",
        )
    now = datetime.now(timezone.utc)
    msg.approved_body = (payload.approved_body or msg.draft_body).strip()
    msg.status = MessageStatus.APPROVED.value
    msg.reviewed_by_user_id = actor.id
    msg.approved_at = now

    log_audit_event(
        db,
        action="outbox.message_approved",
        entity_type="message_outbox",
        entity_id=str(msg.id),
        actor=actor,
        details={"recipient_mobile": msg.recipient_mobile, "message_type": msg.message_type},
        commit=False,
    )
    db.commit()
    db.refresh(msg)
    return {"message": "Message approved and ready to mark as sent.", "item": _serialize_message(msg, None)}


@router.post("/{message_id}/reject", summary="Reject a message draft during staff review")
def reject_outbox_message(
    message_id: int,
    payload: OutboxRejectRequest = OutboxRejectRequest(),
    actor: User = Depends(require_roles(RoleName.FRONT_DESK, RoleName.MANAGER)),
    db: Session = Depends(get_db),
) -> dict:
    msg = _get_message_or_404(db, message_id)
    if msg.status not in (MessageStatus.PENDING_REVIEW.value, MessageStatus.APPROVED.value):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Cannot reject a message in status '{msg.status}'.",
        )
    msg.status = MessageStatus.REJECTED.value
    msg.reviewed_by_user_id = actor.id

    log_audit_event(
        db,
        action="outbox.message_rejected",
        entity_type="message_outbox",
        entity_id=str(msg.id),
        actor=actor,
        details={"reason": payload.reason, "message_type": msg.message_type},
        commit=False,
    )
    db.commit()
    db.refresh(msg)
    return {"message": "Message rejected.", "item": _serialize_message(msg, None)}


@router.post("/{message_id}/mark-sent", summary="Manually log an approved message as SENT (no external SMS/WhatsApp)")
def mark_outbox_sent(
    message_id: int,
    actor: User = Depends(require_roles(RoleName.FRONT_DESK, RoleName.MANAGER)),
    db: Session = Depends(get_db),
) -> dict:
    msg = _get_message_or_404(db, message_id)
    if msg.status != MessageStatus.APPROVED.value:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Only approved messages can be marked as sent.",
        )
    now = datetime.now(timezone.utc)
    msg.status = MessageStatus.SENT.value
    msg.logged_sent_at = now
    msg.reviewed_by_user_id = actor.id

    log_audit_event(
        db,
        action="outbox.message_marked_sent",
        entity_type="message_outbox",
        entity_id=str(msg.id),
        actor=actor,
        details={"recipient_mobile": msg.recipient_mobile, "message_type": msg.message_type},
        commit=False,
    )
    db.commit()
    db.refresh(msg)
    return {"message": "Message logged as SENT.", "item": _serialize_message(msg, None)}
