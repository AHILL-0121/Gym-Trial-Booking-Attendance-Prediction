"""
Live Groq AI chatbot service grounded in real database records.

Security & Guardrails:
- GROQ_API_KEY stays strictly server-side (never exposed to frontend).
- Grounds answers in live classes, trainers, strictly future schedules, and
  (when a booking code like GYM-XXXXXX is provided) privacy-safe status ONLY.
- Never exposes email addresses, mobile numbers, passwords, or private user data.
- Never approves, rejects, cancels, or modifies bookings.
- Never fabricates fake AI responses on errors or when unconfigured.
"""

import logging
import re
from dataclasses import dataclass
from datetime import date, datetime
from typing import List, Optional

import httpx
from sqlalchemy.orm import Session, joinedload

from app.core.config import get_settings
from app.models.entities import Booking, ClassSchedule, GymClass, Trainer, User

logger = logging.getLogger("monolith.chatbot")

GROQ_CHAT_COMPLETIONS_URL = "https://api.groq.com/openai/v1/chat/completions"
_BOOKING_CODE_RE = re.compile(r"\bGYM-[A-Z0-9]{4,12}\b", re.IGNORECASE)


@dataclass
class ChatbotReply:
    available: bool
    provider: str
    status: str
    message: str


def _build_live_context(db: Optional[Session], user_message: str) -> str:
    if db is None:
        return "Live database context is unavailable for this request."

    lines: list[str] = []
    now = datetime.now()

    classes = db.query(GymClass).filter(GymClass.is_active.is_(True)).order_by(GymClass.name.asc()).all()
    if classes:
        lines.append("ACTIVE GYM CLASSES:")
        for c in classes:
            lines.append(
                f"- {c.name} ({c.category}, {c.duration_minutes} min, {c.intensity} intensity): {c.description}"
            )
    else:
        lines.append("ACTIVE GYM CLASSES: None currently active.")

    trainers = (
        db.query(Trainer)
        .options(joinedload(Trainer.user))
        .join(User, Trainer.user_id == User.id)
        .filter(Trainer.is_active.is_(True), User.is_active.is_(True))
        .all()
    )
    if trainers:
        lines.append("\nACTIVE TRAINERS:")
        for t in trainers:
            lines.append(f"- {t.user.full_name} — Specialty: {t.specialty}")
    else:
        lines.append("\nACTIVE TRAINERS: None currently active.")

    schedules = (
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
            ClassSchedule.schedule_date >= date.today(),
        )
        .order_by(ClassSchedule.schedule_date.asc(), ClassSchedule.start_time.asc())
        .all()
    )
    future_schedules = [
        s for s in schedules if datetime.combine(s.schedule_date, s.start_time) > now
    ]
    if future_schedules:
        lines.append("\nUPCOMING LIVE SCHEDULES (use ONLY these real dates/times/spots):")
        for s in future_schedules[:15]:
            available_spots = max(0, s.capacity - s.reserved_count)
            availability = f"{available_spots} spots available" if available_spots > 0 else "FULL"
            lines.append(
                f"- {s.gym_class.name} | Coach {s.trainer.user.full_name} | "
                f"{s.schedule_date.isoformat()} {s.start_time.strftime('%H:%M')}-{s.end_time.strftime('%H:%M')} | "
                f"Room: {s.room} | {availability} (capacity {s.capacity})"
            )
    else:
        lines.append("\nUPCOMING LIVE SCHEDULES: No classes are currently available. Please check again later.")

    # Privacy-safe booking lookup if visitor included a booking code (NO PII)
    codes = list({m.upper() for m in _BOOKING_CODE_RE.findall(user_message)})
    if codes:
        lines.append("\nBOOKING CODE LOOKUPS (privacy-safe — status only, NO personal details):")
        for code in codes[:3]:
            booking = (
                db.query(Booking)
                .options(joinedload(Booking.schedule).joinedload(ClassSchedule.gym_class))
                .filter(Booking.booking_code == code)
                .first()
            )
            if booking:
                lines.append(
                    f"- Code {booking.booking_code}: Status={booking.status.value}, "
                    f"Class={booking.schedule.gym_class.name}, "
                    f"Date={booking.schedule.schedule_date.isoformat()}, "
                    f"Time={booking.schedule.start_time.strftime('%H:%M')}-{booking.schedule.end_time.strftime('%H:%M')}"
                )
            else:
                lines.append(f"- Code {code}: Not found in the database.")

    return "\n".join(lines)


_SYSTEM_PROMPT = """You are the official AI concierge for MONOLITH Athletic Club, a luxury dark-themed gym and trial booking platform.

Rules you MUST strictly follow:
1. Answer naturally, concisely, and professionally using ONLY the live database facts provided below for classes, trainers, schedules, availability, and booking statuses.
2. NEVER invent class dates, times, trainers, capacities, or booking codes.
3. If there are no upcoming schedules listed below, clearly say: "No classes are currently available. Please check again later."
4. Booking workflow facts:
   - Visitors register an account at /register (unique email and mobile required).
   - After login, visitors request a trial booking from the Visitor Dashboard (/dashboard).
   - Each booking gets a unique code (e.g., GYM-8K29P4) with initial status PENDING awaiting manager approval.
   - Visitors can check status anytime on the Booking Status page (/status) using their booking code.
   - Visitors can cancel their own PENDING or APPROVED bookings from /dashboard before class completes.
5. NEVER approve, reject, cancel, or modify bookings, and state clearly that you are read-only if asked.
6. NEVER reveal or ask for passwords, emails, or mobile numbers.
"""


class ChatbotService:
    def get_status(self) -> ChatbotReply:
        settings = get_settings()
        if not settings.is_groq_configured:
            return ChatbotReply(
                available=False,
                provider="groq",
                status="not_configured",
                message="AI assistant is currently unavailable (Groq API key is not configured).",
            )
        return ChatbotReply(
            available=True,
            provider="groq",
            status="online",
            message=(
                "Welcome to MONOLITH Concierge. Ask me about our classes, trainers, "
                "live upcoming schedules, booking steps, or share a booking code to check its status."
            ),
        )

    def send_message(
        self,
        message: str,
        *,
        history: Optional[List[dict]] = None,
        db: Optional[Session] = None,
    ) -> ChatbotReply:
        settings = get_settings()
        if not settings.is_groq_configured:
            return ChatbotReply(
                available=False,
                provider="groq",
                status="not_configured",
                message="The AI assistant is currently unavailable because the Groq API key is not configured.",
            )

        context_text = _build_live_context(db, message)
        messages: list[dict] = [
            {"role": "system", "content": f"{_SYSTEM_PROMPT}\n\n{context_text}"}
        ]

        if history:
            for item in history[-8:]:
                role = item.get("role")
                content = str(item.get("content", "")).strip()
                if role in ("user", "assistant") and content:
                    messages.append({"role": role, "content": content[:1200]})

        messages.append({"role": "user", "content": message.strip()})

        headers = {
            "Authorization": f"Bearer {settings.GROQ_API_KEY.strip()}",
            "Content-Type": "application/json",
        }
        payload = {
            "model": settings.GROQ_MODEL,
            "messages": messages,
            "temperature": 0.4,
            "max_tokens": 450,
        }

        try:
            with httpx.Client(timeout=20.0) as client:
                response = client.post(GROQ_CHAT_COMPLETIONS_URL, headers=headers, json=payload)

            if response.status_code == 429:
                logger.warning("Groq API rate limit reached (HTTP 429).")
                return ChatbotReply(
                    available=False,
                    provider="groq",
                    status="rate_limited",
                    message="The AI assistant is temporarily busy due to rate limits. Please wait a few seconds and try again.",
                )

            if response.status_code == 401:
                logger.error("Groq API authentication failed (HTTP 401).")
                return ChatbotReply(
                    available=False,
                    provider="groq",
                    status="auth_error",
                    message="The AI assistant is currently unavailable due to an API configuration error.",
                )

            if response.status_code >= 400:
                logger.error("Groq API returned HTTP %s", response.status_code)
                return ChatbotReply(
                    available=False,
                    provider="groq",
                    status="provider_error",
                    message="The AI assistant encountered an error communicating with Groq. Please try again later.",
                )

            data = response.json()
            reply_text = (
                data.get("choices", [{}])[0]
                .get("message", {})
                .get("content", "")
                .strip()
            )
            if not reply_text:
                return ChatbotReply(
                    available=False,
                    provider="groq",
                    status="empty_response",
                    message="The AI assistant did not return a response. Please try rephrasing your question.",
                )

            return ChatbotReply(
                available=True,
                provider="groq",
                status="ok",
                message=reply_text,
            )
        except httpx.TimeoutException:
            logger.warning("Groq API request timed out.")
            return ChatbotReply(
                available=False,
                provider="groq",
                status="timeout",
                message="The AI assistant took too long to respond. Please try again.",
            )
        except (httpx.HTTPError, ValueError) as exc:
            logger.error("Groq API request failed: %s", type(exc).__name__)
            return ChatbotReply(
                available=False,
                provider="groq",
                status="unavailable",
                message="The AI assistant is currently unavailable. Please try again later.",
            )


chatbot_service = ChatbotService()
