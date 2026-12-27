"""
Reusable Brevo SMTP email service using STARTTLS on port 587.

Security & Reliability:
- Reads all credentials from environment / backend/.env via Settings.
- Never logs SMTP keys, logins, or passwords.
- Validates recipient email format before attempting delivery.
- Returns structured delivery result and never raises uncaught errors into booking transactions.
"""

import logging
import re
import smtplib
import ssl
from dataclasses import dataclass
from email.message import EmailMessage
from email.utils import formataddr

from app.core.config import get_settings

logger = logging.getLogger("monolith.email")

_EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


@dataclass
class EmailSendResult:
    sent: bool
    status: str
    error: str | None = None


class BrevoEmailService:
    def _is_valid_email(self, address: str) -> bool:
        return bool(address and _EMAIL_RE.match(address.strip()))

    def send_email(
        self,
        *,
        to_email: str,
        subject: str,
        html_body: str,
        text_body: str,
        event_tag: str = "GENERAL",
    ) -> EmailSendResult:
        settings = get_settings()

        if not settings.EMAIL_ENABLED:
            logger.info("Email [%s] skipped (EMAIL_ENABLED=false)", event_tag)
            return EmailSendResult(sent=False, status="disabled")

        if not settings.is_smtp_configured:
            logger.warning("Email [%s] skipped (Brevo SMTP is not configured)", event_tag)
            return EmailSendResult(sent=False, status="not_configured")

        recipient = (to_email or "").strip().lower()
        if not self._is_valid_email(recipient):
            logger.warning("Email [%s] aborted (invalid recipient format)", event_tag)
            return EmailSendResult(sent=False, status="invalid_recipient", error="Invalid email address.")

        msg = EmailMessage()
        msg["Subject"] = subject
        msg["From"] = formataddr((settings.BREVO_SENDER_NAME, settings.BREVO_SENDER_EMAIL.strip()))
        msg["To"] = recipient
        msg.set_content(text_body)
        msg.add_alternative(html_body, subtype="html")

        try:
            context = ssl.create_default_context()
            with smtplib.SMTP(settings.BREVO_SMTP_HOST, settings.BREVO_SMTP_PORT, timeout=20) as server:
                server.ehlo()
                server.starttls(context=context)
                server.ehlo()
                server.login(settings.BREVO_SMTP_LOGIN, settings.BREVO_SMTP_KEY)
                server.send_message(msg)

            logger.info("Email [%s] sent successfully via Brevo SMTP", event_tag)
            return EmailSendResult(sent=True, status="sent")
        except smtplib.SMTPAuthenticationError:
            logger.error("Email [%s] failed: SMTP authentication rejected (check Brevo login/key)", event_tag)
            return EmailSendResult(sent=False, status="auth_failed", error="SMTP authentication failed.")
        except smtplib.SMTPRecipientsRefused:
            logger.error("Email [%s] failed: recipient refused by SMTP server", event_tag)
            return EmailSendResult(sent=False, status="recipient_refused", error="Recipient rejected by server.")
        except smtplib.SMTPSenderRefused:
            logger.error("Email [%s] failed: sender address refused (verify sender in Brevo)", event_tag)
            return EmailSendResult(sent=False, status="sender_refused", error="Sender email is not verified in Brevo.")
        except (smtplib.SMTPException, OSError) as exc:
            logger.error("Email [%s] failed: %s", event_tag, type(exc).__name__)
            return EmailSendResult(sent=False, status="smtp_error", error=f"SMTP delivery failed ({type(exc).__name__}).")

    def verify_connection(self) -> EmailSendResult:
        """Tests TCP + STARTTLS + SMTP AUTH without sending any email."""
        settings = get_settings()
        if not settings.is_smtp_configured:
            return EmailSendResult(sent=False, status="not_configured", error="Brevo SMTP not configured.")
        try:
            context = ssl.create_default_context()
            with smtplib.SMTP(settings.BREVO_SMTP_HOST, settings.BREVO_SMTP_PORT, timeout=15) as server:
                server.ehlo()
                server.starttls(context=context)
                server.ehlo()
                server.login(settings.BREVO_SMTP_LOGIN, settings.BREVO_SMTP_KEY)
            logger.info("Brevo SMTP connection & authentication verified successfully.")
            return EmailSendResult(sent=True, status="authenticated")
        except smtplib.SMTPAuthenticationError:
            return EmailSendResult(sent=False, status="auth_failed", error="SMTP authentication failed.")
        except (smtplib.SMTPException, OSError) as exc:
            return EmailSendResult(sent=False, status="smtp_error", error=type(exc).__name__)


email_service = BrevoEmailService()
