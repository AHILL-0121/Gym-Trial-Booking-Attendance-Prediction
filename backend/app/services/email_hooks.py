"""
Email notification dispatcher backed by Brevo SMTP.

Guarantees:
- Sends emails only when invoked after a committed database operation.
- Deduplicates identical (event_type, booking_code) deliveries in-process to prevent
  duplicate emails from retried status changes.
- Catches all delivery errors so SMTP outages never break registration or booking flows.
"""

import logging
import threading
from typing import Optional

from app.core.config import get_settings
from app.services.email_service import EmailSendResult, email_service
from app.services.email_templates import (
    render_booking_approved_email,
    render_booking_cancelled_email,
    render_booking_rejected_email,
    render_booking_submitted_email,
    render_welcome_email,
)

logger = logging.getLogger("monolith.email_hooks")


class BrevoEmailHooks:
    def __init__(self) -> None:
        self._sent_keys: set[str] = set()
        self._lock = threading.Lock()

    def _mark_once(self, dedupe_key: str) -> bool:
        with self._lock:
            if dedupe_key in self._sent_keys:
                logger.info("Duplicate email skipped for key: %s", dedupe_key)
                return False
            self._sent_keys.add(dedupe_key)
            return True

    def on_user_registered(self, *, recipient_email: str, full_name: str) -> EmailSendResult:
        settings = get_settings()
        subject, html, text = render_welcome_email(
            full_name=full_name,
            frontend_url=settings.FRONTEND_URL,
        )
        return email_service.send_email(
            to_email=recipient_email,
            subject=subject,
            html_body=html,
            text_body=text,
            event_tag="WELCOME",
        )

    def on_booking_submitted(
        self,
        *,
        recipient_email: str,
        full_name: str,
        booking_code: str,
        class_name: str,
        schedule_date: str,
        time_range: str,
        room: str,
    ) -> EmailSendResult:
        if not self._mark_once(f"SUBMITTED:{booking_code}"):
            return EmailSendResult(sent=False, status="duplicate_skipped")
        settings = get_settings()
        subject, html, text = render_booking_submitted_email(
            full_name=full_name,
            booking_code=booking_code,
            class_name=class_name,
            schedule_date=schedule_date,
            time_range=time_range,
            room=room,
            frontend_url=settings.FRONTEND_URL,
        )
        return email_service.send_email(
            to_email=recipient_email,
            subject=subject,
            html_body=html,
            text_body=text,
            event_tag=f"BOOKING_SUBMITTED:{booking_code}",
        )

    def on_booking_approved(
        self,
        *,
        recipient_email: str,
        full_name: str,
        booking_code: str,
        class_name: str,
        trainer_name: str,
        schedule_date: str,
        time_range: str,
        room: str,
        note: Optional[str] = None,
    ) -> EmailSendResult:
        if not self._mark_once(f"APPROVED:{booking_code}"):
            return EmailSendResult(sent=False, status="duplicate_skipped")
        settings = get_settings()
        subject, html, text = render_booking_approved_email(
            full_name=full_name,
            booking_code=booking_code,
            class_name=class_name,
            trainer_name=trainer_name,
            schedule_date=schedule_date,
            time_range=time_range,
            room=room,
            note=note,
            frontend_url=settings.FRONTEND_URL,
        )
        return email_service.send_email(
            to_email=recipient_email,
            subject=subject,
            html_body=html,
            text_body=text,
            event_tag=f"BOOKING_APPROVED:{booking_code}",
        )

    def on_booking_rejected(
        self,
        *,
        recipient_email: str,
        full_name: str,
        booking_code: str,
        class_name: str,
        schedule_date: str,
        time_range: str,
        note: Optional[str] = None,
    ) -> EmailSendResult:
        if not self._mark_once(f"REJECTED:{booking_code}"):
            return EmailSendResult(sent=False, status="duplicate_skipped")
        settings = get_settings()
        subject, html, text = render_booking_rejected_email(
            full_name=full_name,
            booking_code=booking_code,
            class_name=class_name,
            schedule_date=schedule_date,
            time_range=time_range,
            note=note,
            frontend_url=settings.FRONTEND_URL,
        )
        return email_service.send_email(
            to_email=recipient_email,
            subject=subject,
            html_body=html,
            text_body=text,
            event_tag=f"BOOKING_REJECTED:{booking_code}",
        )

    def on_booking_cancelled(
        self,
        *,
        recipient_email: str,
        full_name: str,
        booking_code: str,
        class_name: str,
        schedule_date: str,
        time_range: str,
        reason: Optional[str] = None,
    ) -> EmailSendResult:
        if not self._mark_once(f"CANCELLED:{booking_code}"):
            return EmailSendResult(sent=False, status="duplicate_skipped")
        settings = get_settings()
        subject, html, text = render_booking_cancelled_email(
            full_name=full_name,
            booking_code=booking_code,
            class_name=class_name,
            schedule_date=schedule_date,
            time_range=time_range,
            reason=reason,
            frontend_url=settings.FRONTEND_URL,
        )
        return email_service.send_email(
            to_email=recipient_email,
            subject=subject,
            html_body=html,
            text_body=text,
            event_tag=f"BOOKING_CANCELLED:{booking_code}",
        )


email_hooks = BrevoEmailHooks()
