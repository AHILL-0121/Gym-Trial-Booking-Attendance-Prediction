"""Feature 1: Bilingual AI Booking Chatbot (English, Tamil & Tanglish).

Strict safety rules:
- Retrieves genuinely available slots from the live booking service.
- Collects visitor name & 10-digit mobile number.
- Displays a booking summary and books ONLY after explicit confirmation.
- Never books full or unavailable slots.
- Supports booking lookup, reschedule guidance, and confirmed cancellation by code.
"""

from __future__ import annotations

import re
import threading
from typing import Any, Dict, List, Optional

from fastapi import HTTPException
from sqlalchemy.orm import Session

from app.ml.enquiry_extractor import detect_language, extract_enquiry_fields, suggest_slots_for_enquiry
from app.models.enums import BookingSource
from app.schemas.booking import normalize_mobile
from app.services.booking import (
    cancel_booking,
    create_confirmed_booking,
    lookup_booking,
)

_SESSIONS_LOCK = threading.Lock()
_CHAT_SESSIONS: Dict[str, Dict[str, Any]] = {}

_CODE_RE = re.compile(r"\bAPX-[A-Z0-9]{6}\b", re.IGNORECASE)
_MOBILE_RE = re.compile(r"(?:\+?91[\s-]?)?([6-9]\d{9})\b")

_CONFIRM_WORDS = {"yes", "confirm", "book it", "proceed", "ok confirm", "yep", "sure", "ஆம்", "சரி", "seri", "ok book", "confirm booking"}
_CANCEL_INTENT_WORDS = {"cancel", "delete", "remove", "ரத்து", "cancel panna"}
_NO_WORDS = {"no", "stop", "nevermind", "abort", "வேண்டாம்", "venam", "dont", "don't"}


def _get_session(session_id: str) -> Dict[str, Any]:
    with _SESSIONS_LOCK:
        if session_id not in _CHAT_SESSIONS:
            _CHAT_SESSIONS[session_id] = {
                "stage": "idle",  # idle | choose_slot | collect_name | collect_mobile | confirm_booking | confirm_cancel
                "language": "en",
                "offered_slots": [],
                "selected_slot": None,
                "visitor_name": None,
                "mobile_number": None,
                "fitness_goal": "General fitness",
                "pending_cancel_code": None,
            }
        return _CHAT_SESSIONS[session_id]


def reset_chat_session(session_id: str) -> None:
    with _SESSIONS_LOCK:
        _CHAT_SESSIONS.pop(session_id, None)


def _format_slot_line(idx: int, slot: Dict[str, Any]) -> str:
    return (
        f"{idx}. {slot['class_name']} — {slot['session_date']} "
        f"{slot['start_time']}–{slot['end_time']} ({slot['trainer_name']}, "
        f"{slot['available_places']} left)"
    )


def handle_chat_message(db: Session, *, session_id: str, message: str) -> Dict[str, Any]:
    text = (message or "").strip()
    lower = text.lower()
    sess = _get_session(session_id)

    lang = detect_language(text)
    if lang != "en":
        sess["language"] = lang
    is_ta = sess["language"] == "ta"

    # 1. Explicit abort / reset
    if lower in _NO_WORDS and sess["stage"] in ("confirm_booking", "confirm_cancel"):
        sess["stage"] = "idle"
        sess["selected_slot"] = None
        sess["pending_cancel_code"] = None
        return {
            "session_id": session_id,
            "stage": sess["stage"],
            "language": sess["language"],
            "reply": (
                "சரி, முன்பதிவு நிறுத்தப்பட்டது. வேறு class தேடலாமா?"
                if is_ta
                else "No problem — action cancelled. Would you like to check another trial class?"
            ),
            "slots": [],
        }

    # 2. Booking Confirmation Stage (MUST confirm explicitly!)
    if sess["stage"] == "confirm_booking":
        if any(w in lower for w in _CONFIRM_WORDS):
            slot = sess["selected_slot"]
            try:
                booking = create_confirmed_booking(
                    db,
                    schedule_id=int(slot["id"]),
                    visitor_name=sess["visitor_name"],
                    mobile_number=sess["mobile_number"],
                    age_group="25-34",
                    fitness_goal=sess["fitness_goal"],
                    opt_in_reminders=True,
                    booking_source=BookingSource.CHATBOT,
                )
                code = booking.booking_code
                sess["stage"] = "idle"
                sess["selected_slot"] = None
                sess["offered_slots"] = []
                return {
                    "session_id": session_id,
                    "stage": "booked",
                    "language": sess["language"],
                    "booking_code": code,
                    "reply": (
                        f"வெற்றி! உங்கள் {slot['class_name']} trial முன்பதிவு உறுதிசெய்யப்பட்டது.\n"
                        f"Booking Code: {code}\n"
                        f"தேதி: {slot['session_date']} {slot['start_time']}"
                        if is_ta
                        else f"Confirmed! Your {slot['class_name']} trial is booked.\n"
                        f"Booking Code: {code}\n"
                        f"When: {slot['session_date']} at {slot['start_time']} with {slot['trainer_name']}."
                    ),
                    "slots": [],
                }
            except HTTPException as exc:
                sess["stage"] = "idle"
                return {
                    "session_id": session_id,
                    "stage": "idle",
                    "language": sess["language"],
                    "reply": f"Could not complete booking: {exc.detail}",
                    "slots": [],
                }
        return {
            "session_id": session_id,
            "stage": "confirm_booking",
            "language": sess["language"],
            "reply": (
                "தயவுசெய்து 'confirm' அல்லது 'yes' எனப் பதிவிடவும் (நிறுத்த 'no')."
                if is_ta
                else "Please reply **confirm** (or **yes**) to complete the booking, or **no** to cancel."
            ),
            "slots": [],
        }

    # 3. Cancel Confirmation Stage
    if sess["stage"] == "confirm_cancel" and sess.get("pending_cancel_code"):
        if any(w in lower for w in _CONFIRM_WORDS):
            code = sess["pending_cancel_code"]
            sess["pending_cancel_code"] = None
            sess["stage"] = "idle"
            try:
                cancel_booking(db, booking_code=code, reason="Cancelled via bilingual chatbot")
                return {
                    "session_id": session_id,
                    "stage": "idle",
                    "language": sess["language"],
                    "reply": (
                        f"உங்கள் முன்பதிவு ({code}) ரத்து செய்யப்பட்டது."
                        if is_ta
                        else f"Your booking ({code}) has been cancelled successfully."
                    ),
                    "slots": [],
                }
            except HTTPException as exc:
                return {
                    "session_id": session_id,
                    "stage": "idle",
                    "language": sess["language"],
                    "reply": f"Could not cancel {code}: {exc.detail}",
                    "slots": [],
                }

    # 4. Booking Code Lookup / Cancel / Reschedule
    code_match = _CODE_RE.search(text)
    if code_match:
        code = code_match.group(0).upper()
        try:
            booking, wl, can_modify, msg = lookup_booking(db, code)
        except HTTPException:
            return {
                "session_id": session_id,
                "stage": "idle",
                "language": sess["language"],
                "reply": (
                    f"{code} என்ற booking code கிடைக்கவில்லை."
                    if is_ta
                    else f"I couldn't find booking code {code}. Please double-check and try again."
                ),
                "slots": [],
            }

        if any(w in lower for w in _CANCEL_INTENT_WORDS):
            sess["pending_cancel_code"] = code
            sess["stage"] = "confirm_cancel"
            return {
                "session_id": session_id,
                "stage": "confirm_cancel",
                "language": sess["language"],
                "reply": (
                    f"{code} ({booking.schedule.trial_class.name} - {booking.schedule.session_date}) ரத்து செய்ய வேண்டுமா? 'confirm' எனப் பதிவிடவும்."
                    if is_ta
                    else f"Cancel booking {code} ({booking.schedule.trial_class.name} on {booking.schedule.session_date} at {booking.schedule.start_time.strftime('%H:%M')})? Reply **confirm** to proceed or **no** to keep it."
                ),
                "slots": [],
            }

        if "reschedule" in lower or "மாற்ற" in lower:
            return {
                "session_id": session_id,
                "stage": "idle",
                "language": sess["language"],
                "reply": (
                    f"To reschedule {code}, open Manage Booking at /manage-booking?code={code} — "
                    f"{msg}"
                ),
                "slots": [],
            }

        wl_note = f" (Waitlist #{wl.position}: {wl.status})" if wl else ""
        return {
            "session_id": session_id,
            "stage": "idle",
            "language": sess["language"],
            "reply": (
                f"Booking {code}: {booking.schedule.trial_class.name} on {booking.schedule.session_date} "
                f"at {booking.schedule.start_time.strftime('%H:%M')} — Status: {booking.status}{wl_note}. {msg}"
            ),
            "slots": [],
        }

    # 5. Collect Name Stage
    if sess["stage"] == "collect_name":
        if len(text) < 2:
            return {
                "session_id": session_id,
                "stage": "collect_name",
                "language": sess["language"],
                "reply": "Please enter your full name.",
                "slots": [],
            }
        sess["visitor_name"] = text.strip()
        # Check if user also included mobile in same message
        mob_m = _MOBILE_RE.search(text)
        if mob_m:
            sess["mobile_number"] = normalize_mobile(mob_m.group(1))
            sess["visitor_name"] = text.replace(mob_m.group(0), "").strip() or "Visitor"
            sess["stage"] = "confirm_booking"
            slot = sess["selected_slot"]
            return {
                "session_id": session_id,
                "stage": "confirm_booking",
                "language": sess["language"],
                "reply": (
                    f"Booking Summary:\n"
                    f"• Class: {slot['class_name']}\n"
                    f"• Date & Time: {slot['session_date']} {slot['start_time']}–{slot['end_time']}\n"
                    f"• Name: {sess['visitor_name']}\n"
                    f"• Mobile: {sess['mobile_number']}\n\n"
                    f"Reply **confirm** to book now (nothing is booked until you confirm)."
                ),
                "slots": [],
            }
        sess["stage"] = "collect_mobile"
        return {
            "session_id": session_id,
            "stage": "collect_mobile",
            "language": sess["language"],
            "reply": (
                f"நன்றி {sess['visitor_name']}! உங்கள் 10 இலக்க mobile number-ஐ அனுப்பவும்."
                if is_ta
                else f"Thanks {sess['visitor_name']}! Now please share your 10-digit mobile number."
            ),
            "slots": [],
        }

    # 6. Collect Mobile Stage
    if sess["stage"] == "collect_mobile":
        mob_m = _MOBILE_RE.search(text)
        if not mob_m:
            return {
                "session_id": session_id,
                "stage": "collect_mobile",
                "language": sess["language"],
                "reply": (
                    "சரியான 10 இலக்க mobile number-ஐ அனுப்பவும் (எ.கா. 9876543210)."
                    if is_ta
                    else "Please enter a valid 10-digit mobile number (e.g., 9876543210)."
                ),
                "slots": [],
            }
        sess["mobile_number"] = normalize_mobile(mob_m.group(1))
        sess["stage"] = "confirm_booking"
        slot = sess["selected_slot"]
        return {
            "session_id": session_id,
            "stage": "confirm_booking",
            "language": sess["language"],
            "reply": (
                f"முன்பதிவு சுருக்கம்:\n"
                f"• Class: {slot['class_name']}\n"
                f"• தேதி: {slot['session_date']} {slot['start_time']}\n"
                f"• பெயர்: {sess['visitor_name']}\n"
                f"• Mobile: {sess['mobile_number']}\n\n"
                f"உறுதிப்படுத்த **confirm** எனப் பதிவிடவும்."
                if is_ta
                else f"Booking Summary:\n"
                f"• Class: {slot['class_name']}\n"
                f"• Date & Time: {slot['session_date']} {slot['start_time']}–{slot['end_time']}\n"
                f"• Trainer: {slot['trainer_name']}\n"
                f"• Name: {sess['visitor_name']}\n"
                f"• Mobile: {sess['mobile_number']}\n\n"
                f"Reply **confirm** to complete this booking, or **no** to abort."
            ),
            "slots": [],
        }

    # 7. Choose Slot Stage (user replies "1", "2", "3", etc.)
    if sess["stage"] == "choose_slot" and sess["offered_slots"]:
        num_m = re.match(r"^\s*#?(\d+)\s*$", text)
        if num_m:
            pick = int(num_m.group(1))
            if 1 <= pick <= len(sess["offered_slots"]):
                chosen = sess["offered_slots"][pick - 1]
                if chosen.get("is_full") or chosen.get("available_places", 0) <= 0:
                    return {
                        "session_id": session_id,
                        "stage": "choose_slot",
                        "language": sess["language"],
                        "reply": "That slot is full and cannot be booked directly. Please pick another number or join the waitlist on the slots grid.",
                        "slots": sess["offered_slots"],
                    }
                sess["selected_slot"] = chosen
                sess["stage"] = "collect_name"
                return {
                    "session_id": session_id,
                    "stage": "collect_name",
                    "language": sess["language"],
                    "reply": (
                        f"நல்ல தேர்வு: {chosen['class_name']} ({chosen['session_date']} {chosen['start_time']}). உங்கள் முழுப் பெயரைச் சொல்லவும்."
                        if is_ta
                        else f"Great choice: {chosen['class_name']} on {chosen['session_date']} at {chosen['start_time']}. What is your full name?"
                    ),
                    "slots": [],
                }

    # 8. Default: Extract enquiry intent & search live available slots!
    extracted = extract_enquiry_fields(text)
    if extracted.get("fitness_goal"):
        sess["fitness_goal"] = extracted["fitness_goal"]
    slots = suggest_slots_for_enquiry(db, extracted, limit=4)

    if not slots:
        return {
            "session_id": session_id,
            "stage": "idle",
            "language": sess["language"],
            "reply": (
                "தற்போது அந்த நேரத்தில் காலி slot இல்லை. வேறு வகுப்பு அல்லது நாளைக் கேளுங்கள்."
                if is_ta
                else "I couldn't find an open slot matching that exact request right now. Try asking for Yoga, Cardio, Strength Training, Zumba, or Functional Training."
            ),
            "slots": [],
        }

    # Store clean JSON-serializable copies
    clean_slots = [
        {
            "id": s["id"],
            "class_name": s["class_name"],
            "trainer_name": s["trainer_name"],
            "session_date": s["session_date"].isoformat(),
            "start_time": s["start_time"],
            "end_time": s["end_time"],
            "available_places": s["available_places"],
            "is_full": s["is_full"],
        }
        for s in slots
    ]
    sess["offered_slots"] = clean_slots
    sess["stage"] = "choose_slot"

    lines = "\n".join(_format_slot_line(i + 1, s) for i, s in enumerate(clean_slots))
    header = (
        "உங்களுக்குப் பொருத்தமான காலி trial வகுப்புகள்:\n"
        if is_ta
        else "Here are genuinely available trial slots matching your request:\n"
    )
    footer = (
        "\n\nமுன்பதிவு செய்ய எண்ணை (1, 2, 3…) அனுப்பவும்."
        if is_ta
        else "\n\nReply with a slot number (1, 2, 3…) to start booking, or share your APX-XXXXXX code to check/cancel."
    )
    return {
        "session_id": session_id,
        "stage": "choose_slot",
        "language": sess["language"],
        "extracted": extracted,
        "reply": header + lines + footer,
        "slots": clean_slots,
    }
