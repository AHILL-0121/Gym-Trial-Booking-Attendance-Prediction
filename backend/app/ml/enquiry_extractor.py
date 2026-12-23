"""Feature 2: Bilingual (English / Tamil / Tanglish) free-text enquiry information extractor."""

from __future__ import annotations

import re
from datetime import date, timedelta
from typing import Any, Dict, List, Optional

from sqlalchemy.orm import Session

from app.services.booking import list_upcoming_slots

CLASS_KEYWORDS: Dict[str, List[str]] = {
    "Strength Training": [
        "strength", "weight training", "weights", "barbell", "dumbbell", "muscle",
        "gym workout", "power", "lifting", "வலிமை", "வெயிட்", "மசில்",
    ],
    "Cardio": [
        "cardio", "treadmill", "running", "stamina", "hiit", "endurance", "cycling",
        "கார்டியோ", "ஓட்டம்", "ஸ்டாமினா",
    ],
    "Yoga": [
        "yoga", "stretch", "stretching", "flexibility", "meditation", "breathing",
        "யோகா", "ஆசனம்",
    ],
    "Zumba": [
        "zumba", "dance", "aerobics", "music workout", "ஜும்பா", "டான்ஸ்", "நடனம்",
    ],
    "Functional Training": [
        "functional", "kettlebell", "trx", "core", "agility", "circuit", "crossfit",
        "ஃபங்ஷனல்", "கோர்கள்", "சர்க்கியூட்",
    ],
}

DAY_PATTERNS: List[tuple[str, List[str]]] = [
    ("tomorrow", ["tomorrow", "naalai", "nalai", "நாளை"]),
    ("today", ["today", "innaiku", "inniku", "இன்று", "இன்னைக்கு"]),
    ("this weekend", ["this weekend", "weekend", "indha vaaram", "சனி ஞாயிறு", "வார இறுதி"]),
    ("Saturday", ["saturday", "sat", "சனி", "sanikizhamai"]),
    ("Sunday", ["sunday", "sun", "ஞாயிறு", "nyayiru"]),
    ("Monday", ["monday", "mon", "திங்கள்"]),
    ("Tuesday", ["tuesday", "tue", "செவ்வாய்"]),
    ("Wednesday", ["wednesday", "wed", "புதன்"]),
    ("Thursday", ["thursday", "thu", "வியாழன்"]),
    ("Friday", ["friday", "fri", "வெள்ளி"]),
    ("next week", ["next week", "adutha vaaram", "அடுத்த வாரம்"]),
]

TIME_PATTERNS: List[tuple[str, List[str]]] = [
    ("early morning", ["early morning", "6 am", "6am", "6:00", "6:30"]),
    ("morning", ["morning", "mornings", "kaalai", "kalai", "am", "காலை"]),
    ("evening", ["evening", "evenings", "maalai", "malai", "after 6", "6 pm", "7 pm", "8 pm", "pm", "மாலை"]),
    ("afternoon", ["afternoon", "madhiyam", "மதியம்"]),
]

GOAL_KEYWORDS: List[tuple[str, List[str]]] = [
    ("Weight loss", ["weight loss", "lose weight", "fat loss", "slim", "reduce weight", "எடை குறை"]),
    ("Muscle gain", ["muscle gain", "build muscle", "bulk", "hypertrophy", "body building", "மசில்"]),
    ("Improve stamina", ["stamina", "endurance", "cardio fitness", "running"]),
    ("Flexibility & stress relief", ["flexibility", "stress", "relax", "mobility", "mind"]),
    ("Posture & back pain relief", ["back pain", "posture", "spine", "neck pain"]),
    ("Strength & toning", ["toning", "tone", "strong", "strength"]),
    ("Wedding fitness prep", ["wedding", "marriage", "bride", "groom"]),
    ("General fitness", ["fitness", "healthy", "fit", "beginner", "start"]),
]

WORD_NUMBERS = {
    "one": 1, "two": 2, "three": 3, "four": 4, "five": 5,
    "couple": 2, "pair": 2, "both": 2, "rendu": 2, "moonu": 3,
}

TAMIL_UNICODE_RE = re.compile(r"[\u0B80-\u0BFF]")
TANGLISH_MARKERS = {"naalai", "nalai", "kaalai", "kalai", "maalai", "irukka", "venum", "varuvom", "per", "indha", "mudiyuma", "vanakkam", "seri", "innaiku", "rendu"}


def detect_language(text: str) -> str:
    has_tamil_script = bool(TAMIL_UNICODE_RE.search(text))
    lower_tokens = set(re.findall(r"[a-z]+", text.lower()))
    has_tanglish = bool(lower_tokens & TANGLISH_MARKERS)
    if has_tamil_script:
        return "ta"
    if has_tanglish:
        return "ta-en"
    return "en"


def _extract_class_type(text_lower: str) -> Optional[str]:
    best_class = None
    best_hits = 0
    for cls_name, keywords in CLASS_KEYWORDS.items():
        hits = sum(1 for kw in keywords if kw in text_lower)
        if hits > best_hits:
            best_hits = hits
            best_class = cls_name
    return best_class


def _extract_party_size(text_lower: str) -> int:
    # Explicit patterns: "2 people", "3 per", "2 slots", "3 பேர்"
    m = re.search(r"\b(\d{1,2})\s*(?:people|persons|slots|friends|members|per|of us|பேர்)\b", text_lower)
    if m:
        return max(1, min(10, int(m.group(1))))

    # Companion expressions: "my wife and I", "me and my friend"
    if re.search(r"\b(?:my\s+(?:wife|husband|friend|brother|sister|partner|colleague)\s+and\s+i|me\s+and\s+(?:my\s+)?(?:wife|husband|friend|partner|brother|sister))\b", text_lower):
        return 2

    if re.search(r"\b(?:both\s+of\s+us|couple\s+of\s+us)\b", text_lower):
        return 2

    for word, val in WORD_NUMBERS.items():
        if re.search(rf"\b{word}\s*(?:people|slots|friends|per|of us)?\b", text_lower):
            if word in ("couple", "pair", "both", "rendu", "moonu"):
                return val
            if re.search(rf"\b{word}\s+(?:people|slots|friends|members|per|of us)\b", text_lower):
                return val

    return 1


def _extract_preferred_day(text_lower: str) -> Optional[str]:
    for label, kws in DAY_PATTERNS:
        for kw in kws:
            if kw in text_lower:
                return label
    return None


def _extract_preferred_time(text_lower: str) -> Optional[str]:
    for label, kws in TIME_PATTERNS:
        for kw in kws:
            if kw in text_lower:
                return label
    return None


def _extract_goal(text_lower: str) -> Optional[str]:
    for label, kws in GOAL_KEYWORDS:
        for kw in kws:
            if kw in text_lower:
                return label
    return None


def extract_enquiry_fields(raw_text: str) -> Dict[str, Any]:
    """Parse free-text enquiry (EN / TA / Tanglish) into structured fields."""
    text = (raw_text or "").strip()
    lower = text.lower()
    return {
        "raw_text": text,
        "detected_language": detect_language(text),
        "class_type": _extract_class_type(lower),
        "party_size": _extract_party_size(lower),
        "preferred_day": _extract_preferred_day(lower),
        "preferred_time": _extract_preferred_time(lower),
        "fitness_goal": _extract_goal(lower),
    }


def _day_matches(slot_date: date, preferred_day: Optional[str], today: date) -> bool:
    if not preferred_day:
        return True
    pd_low = preferred_day.lower()
    if pd_low == "today":
        return slot_date == today
    if pd_low == "tomorrow":
        return slot_date == today + timedelta(days=1)
    if pd_low == "this weekend":
        return slot_date.weekday() in (5, 6) and slot_date <= today + timedelta(days=7)
    if pd_low == "next week":
        return slot_date >= today + timedelta(days=5)
    weekday_map = {
        "monday": 0, "tuesday": 1, "wednesday": 2,
        "thursday": 3, "friday": 4, "saturday": 5, "sunday": 6,
    }
    if pd_low in weekday_map:
        return slot_date.weekday() == weekday_map[pd_low]
    return True


def _time_matches(start_time_hhmm: str, preferred_time: Optional[str]) -> bool:
    if not preferred_time:
        return True
    hour = int(start_time_hhmm.split(":", 1)[0])
    pt = preferred_time.lower()
    if pt == "early morning":
        return hour <= 7
    if pt == "morning":
        return hour < 12
    if pt == "afternoon":
        return 12 <= hour < 16
    if pt == "evening":
        return hour >= 16
    return True


def suggest_slots_for_enquiry(
    db: Session,
    extracted: Dict[str, Any],
    *,
    limit: int = 5,
) -> List[Dict[str, Any]]:
    """Return real matching open slots from the database for an extracted enquiry."""
    class_slug = None
    if extracted.get("class_type"):
        class_slug = extracted["class_type"].lower().replace(" ", "-")

    all_slots = list_upcoming_slots(db, class_slug=class_slug, days_ahead=14)
    today = date.today()
    party_size = int(extracted.get("party_size") or 1)
    pref_day = extracted.get("preferred_day")
    pref_time = extracted.get("preferred_time")

    strict_matches = [
        s for s in all_slots
        if not s["is_holiday"]
        and s["available_places"] >= party_size
        and _day_matches(s["session_date"], pref_day, today)
        and _time_matches(s["start_time"], pref_time)
    ]
    if strict_matches:
        return strict_matches[:limit]

    # Relaxed fallback: match class & open capacity
    relaxed = [
        s for s in all_slots
        if not s["is_holiday"] and s["available_places"] >= party_size
    ]
    return relaxed[:limit]
