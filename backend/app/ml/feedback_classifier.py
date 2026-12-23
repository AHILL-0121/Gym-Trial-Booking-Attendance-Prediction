"""Feature 6: Feedback reason classifier (Price, Timing, Distance, Crowding, Trainer)."""

from __future__ import annotations

import re
from typing import Dict, List, Tuple

CATEGORY_KEYWORDS: Dict[str, List[str]] = {
    "price": [
        "price", "cost", "expensive", "fee", "fees", "budget", "affordable", "high",
        "discount", "offer", "annual", "monthly", "quarterly", "money", "cheap", "steep",
        "paid", "charge", "pricing", "rate", "afford", "salary",
        "விலை", "பணம்", "கட்டணம்", "அதிகம்", "offer venum", "costly",
    ],
    "timing": [
        "time", "timing", "timings", "schedule", "shift", "office", "late", "early",
        "morning", "evening", "weekend", "clash", "clashes", "busy", "hours", "batch",
        "reach", "traffic", "commitment", "commitments", "slot", "am", "pm",
        "நேரம்", "ஷிப்ட்", "மாலை", "காலை", "clash agudhu",
    ],
    "distance": [
        "distance", "far", "km", "location", "travel", "commute", "branch", "near",
        "nearby", "walking", "relocating", "house", "home", "neighbourhood", "neighborhood",
        "parking", "closer", "away", "area", "தூரம்", "தொலைவு", "பக்கம்", "route",
    ],
    "crowding": [
        "crowd", "crowded", "crowding", "packed", "full", "busy", "wait", "waiting",
        "dumbbell", "dumbbells", "equipment", "locker", "tight", "smaller", "quiet",
        "quieter", "floor", "batch size", "people", "space", "rush", "peak",
        "கூட்டம்", "இடம் இல்லை",
    ],
    "trainer": [
        "trainer", "coach", "instructor", "posture", "correction", "fast", "female trainer",
        "warm-up", "warmup", "guidance", "attention", "personalized", "personal",
        "beginner", "instruction", "instructions", "rude", "explain", "tracking",
        "பயிற்சியாளர்", "கற்றுக்கொடு", "coach sarilla",
    ],
}

VALID_CATEGORIES = ("price", "timing", "distance", "crowding", "trainer")


def classify_feedback_note(note: str) -> Tuple[str, float, List[str]]:
    """Classify a post-trial feedback note into one of the 5 core reasons.

    Returns (predicted_category, confidence_score, matched_keywords).
    """
    text = (note or "").strip().lower()
    if not text:
        return "other", 0.0, []

    scores: Dict[str, float] = {}
    hits_by_cat: Dict[str, List[str]] = {}

    for cat, keywords in CATEGORY_KEYWORDS.items():
        matched: List[str] = []
        score = 0.0
        for kw in keywords:
            if " " in kw or any("\u0B80" <= ch <= "\u0BFF" for ch in kw):
                if kw in text:
                    matched.append(kw)
                    score += 1.6
            else:
                if re.search(rf"\b{re.escape(kw)}\b", text):
                    matched.append(kw)
                    score += 1.0
        scores[cat] = score
        hits_by_cat[cat] = matched

    best_cat = max(scores, key=lambda k: scores[k])
    best_score = scores[best_cat]
    if best_score <= 0:
        return "other", 0.15, []

    total = sum(scores.values())
    confidence = round(min(0.98, max(0.35, best_score / max(total, 1.0))), 2)
    return best_cat, confidence, hits_by_cat[best_cat][:5]


def anonymize_note(note: str) -> str:
    """Redact potential 10-digit mobile numbers or emails from displayed example notes."""
    redacted = re.sub(r"\b\d{10}\b", "[MOBILE]", note or "")
    redacted = re.sub(r"[^@\s]+@[^@\s]+\.[^@\s]+", "[EMAIL]", redacted)
    return redacted.strip()
