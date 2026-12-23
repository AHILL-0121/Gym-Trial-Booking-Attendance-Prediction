"""Feature 5: Personalized post-trial follow-up draft generator (English & Tamil).

Strictly references ONLY active, non-expired manager-approved offers. Never invents discounts.
"""

from __future__ import annotations

from typing import Optional

from app.models.entities import ActiveOffer, Booking, FollowUpRecord


def generate_followup_draft(
    *,
    booking: Booking,
    followup: Optional[FollowUpRecord],
    active_offer: Optional[ActiveOffer],
    language: str = "en",
) -> str:
    cls_name = booking.schedule.trial_class.name if booking.schedule and booking.schedule.trial_class else "gym trial"
    goal = booking.fitness_goal or "your fitness goals"
    name = booking.visitor_name.split(" ", 1)[0]
    notes_hint = ""
    if followup and followup.notes and followup.notes.strip():
        note_clean = followup.notes.strip().rstrip(".")
        if len(note_clean) <= 95:
            notes_hint = note_clean

    if language == "ta":
        offer_part = (
            f" தற்போது உள்ள அங்கீகரிக்கப்பட்ட சலுகை: {active_offer.discount_text} "
            f"(செல்லுபடியாகும் தேதி: {active_offer.valid_until})."
            if active_offer is not None
            else ""
        )
        note_part = f" நீங்கள் பகிர்ந்த கருத்தை ({notes_hint}) கவனத்தில் கொண்டுள்ளோம்." if notes_hint else ""
        return (
            f"வணக்கம் {name}! APEX PULSE-இல் {cls_name} trial வகுப்பில் கலந்துகொண்டதற்கு நன்றி. "
            f"உங்கள் இலக்கு ({goal}) அடைய எங்கள் பயிற்சியாளர்கள் உதவத் தயாராக உள்ளனர்.{note_part}{offer_part} "
            f"உங்கள் membership சேர்க்கைக்கு விருப்பமா? நாங்கள் அழைத்து உதவலாமா?"
        )

    # Default English
    note_part = f" We noted your feedback ({notes_hint}) and would be happy to work around it." if notes_hint else ""
    offer_part = (
        f" As a current manager-approved offer, you can claim {active_offer.discount_text} "
        f"(valid until {active_offer.valid_until})."
        if active_offer is not None
        else ""
    )
    return (
        f"Hi {name}, thanks for trying {cls_name} at APEX PULSE! "
        f"We'd love to help you stay on track with your goal of {goal}.{note_part}{offer_part} "
        f"Reply here or let our front desk know if you'd like to reserve your preferred batch."
    )
