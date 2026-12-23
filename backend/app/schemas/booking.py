"""Pydantic schemas for public trial classes, slots, bookings, and waitlists."""

from __future__ import annotations

import re
from datetime import date, datetime, time
from typing import List, Optional

from pydantic import BaseModel, ConfigDict, Field, field_validator

_MOBILE_RE = re.compile(r"^\d{10}$")

AGE_GROUPS = ("18-24", "25-34", "35-44", "45+")


def normalize_mobile(raw: str) -> str:
    digits = re.sub(r"\D", "", raw or "")
    # Allow optional +91 / 91 country prefix if 12 digits
    if len(digits) == 12 and digits.startswith("91"):
        digits = digits[2:]
    if not _MOBILE_RE.match(digits):
        raise ValueError("Enter a valid 10-digit mobile number.")
    return digits


class TrialClassInfo(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    slug: str
    description: str
    default_duration_minutes: int
    default_capacity: int
    upcoming_slots: int = 0


class SlotSummary(BaseModel):
    id: int
    trial_class_id: int
    class_name: str
    class_slug: str
    class_description: str
    trainer_id: int
    trainer_name: str
    trainer_specialization: str
    session_date: date
    start_time: str
    end_time: str
    max_capacity: int
    booked_count: int
    available_places: int
    status: str
    is_full: bool
    is_holiday: bool
    waitlist_count: int = 0


class BookingCreateRequest(BaseModel):
    schedule_id: int = Field(gt=0)
    visitor_name: str = Field(min_length=2, max_length=150)
    mobile_number: str = Field(min_length=10, max_length=15)
    age_group: str = Field(min_length=3, max_length=30)
    fitness_goal: str = Field(min_length=2, max_length=255)
    opt_in_reminders: bool = True

    @field_validator("visitor_name")
    @classmethod
    def clean_name(cls, v: str) -> str:
        cleaned = v.strip()
        if len(cleaned) < 2:
            raise ValueError("Enter your full name.")
        return cleaned

    @field_validator("mobile_number")
    @classmethod
    def clean_mobile(cls, v: str) -> str:
        return normalize_mobile(v)

    @field_validator("fitness_goal")
    @classmethod
    def clean_goal(cls, v: str) -> str:
        cleaned = v.strip()
        if len(cleaned) < 2:
            raise ValueError("Enter your fitness goal.")
        return cleaned


class BookingRescheduleRequest(BaseModel):
    new_schedule_id: int = Field(gt=0)
    mobile_number: Optional[str] = None

    @field_validator("mobile_number")
    @classmethod
    def clean_opt_mobile(cls, v: Optional[str]) -> Optional[str]:
        if v is None or not v.strip():
            return None
        return normalize_mobile(v)


class BookingCancelRequest(BaseModel):
    reason: Optional[str] = Field(default="Visitor requested cancellation", max_length=255)


class BookingHistoryItem(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    from_status: Optional[str]
    to_status: str
    note: str
    created_at: datetime


class WaitlistDetails(BaseModel):
    id: int
    position: int
    status: str
    offered_at: Optional[datetime]
    offer_expires_at: Optional[datetime]


class BookingDetailResponse(BaseModel):
    id: int
    booking_code: str
    schedule_id: int
    class_name: str
    class_slug: str
    trainer_name: str
    session_date: date
    start_time: str
    end_time: str
    visitor_name: str
    mobile_number: str
    age_group: str
    fitness_goal: str
    opt_in_reminders: bool
    status: str
    booking_source: str
    lead_time_days: int
    booked_at: datetime
    cancelled_at: Optional[datetime]
    cancellation_reason: Optional[str]
    can_modify: bool
    modify_cutoff_message: str
    waitlist: Optional[WaitlistDetails] = None
    history: List[BookingHistoryItem] = []


class WaitlistJoinResponse(BaseModel):
    message: str
    booking_code: str
    waitlist_id: int
    position: int
    status: str
    schedule_id: int
    class_name: str
    session_date: date
    start_time: str


class WaitlistActionRequest(BaseModel):
    booking_code: str = Field(min_length=4, max_length=20)


class MessageResult(BaseModel):
    message: str
    booking: BookingDetailResponse
