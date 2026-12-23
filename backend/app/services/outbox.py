"""Message outbox preparation helper with deduplication and opt-out enforcement.

Messages are only prepared for front-desk review/approval and logging — never auto-sent.
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Optional

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models.entities import Booking, MessageOutbox
from app.models.enums import MessageStatus, MessageType


def prepare_outbox_message(
    db: Session,
    *,
    booking: Optional[Booking],
    recipient_mobile: str,
    recipient_name: str,
    opt_in_reminders: bool,
    message_type: MessageType,
    dedupe_key: str,
    draft_body: str,
    scheduled_for: Optional[datetime] = None,
) -> tuple[MessageOutbox, bool]:
    """Create a message outbox entry idempotently.

    Returns (entry, created_new). Respects opt-outs by recording SKIPPED_OPT_OUT
    instead of preparing a reviewable draft.
    """
    existing = db.execute(
        select(MessageOutbox).where(MessageOutbox.dedupe_key == dedupe_key)
    ).scalar_one_or_none()
    if existing is not None:
        return existing, False

    if not opt_in_reminders:
        entry = MessageOutbox(
            booking_id=booking.id if booking else None,
            recipient_mobile=recipient_mobile,
            recipient_name=recipient_name,
            message_type=message_type.value,
            dedupe_key=dedupe_key,
            draft_body="(Skipped — visitor opted out of reminder messages)",
            status=MessageStatus.SKIPPED_OPT_OUT.value,
            scheduled_for=scheduled_for or datetime.now(timezone.utc),
        )
    else:
        entry = MessageOutbox(
            booking_id=booking.id if booking else None,
            recipient_mobile=recipient_mobile,
            recipient_name=recipient_name,
            message_type=message_type.value,
            dedupe_key=dedupe_key,
            draft_body=draft_body,
            status=MessageStatus.PENDING_REVIEW.value,
            scheduled_for=scheduled_for or datetime.now(timezone.utc),
        )

    try:
        with db.begin_nested():
            db.add(entry)
            db.flush()
        return entry, True
    except IntegrityError:
        existing_after = db.execute(
            select(MessageOutbox).where(MessageOutbox.dedupe_key == dedupe_key)
        ).scalar_one()
        return existing_after, False
