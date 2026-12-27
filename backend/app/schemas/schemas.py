import re
from datetime import date, datetime, time
from typing import List, Optional

from pydantic import BaseModel, EmailStr, Field, field_validator, model_validator

from app.models.entities import AttendanceStatus, BookingStatus, NotificationType, RoleName


MOBILE_PATTERN = re.compile(r"^\+?[1-9]\d{7,14}$")


def normalize_mobile(value: str) -> str:
    cleaned = re.sub(r"[\s\-\(\)]+", "", value.strip())
    if not MOBILE_PATTERN.match(cleaned):
        raise ValueError("Enter a valid mobile number (8 to 15 digits, optional leading +).")
    return cleaned


# --- Auth & Users ---

class RegisterRequest(BaseModel):
    full_name: str = Field(..., min_length=2, max_length=120)
    email: EmailStr
    mobile: str = Field(..., min_length=8, max_length=20)
    password: str = Field(..., min_length=8, max_length=128)
    confirm_password: str = Field(..., min_length=8, max_length=128)

    @field_validator("full_name")
    @classmethod
    def clean_name(cls, v: str) -> str:
        name = " ".join(v.strip().split())
        if len(name) < 2:
            raise ValueError("Full name must be at least 2 characters.")
        return name

    @field_validator("email")
    @classmethod
    def normalize_email(cls, v: EmailStr) -> str:
        return str(v).strip().lower()

    @field_validator("mobile")
    @classmethod
    def validate_mobile(cls, v: str) -> str:
        return normalize_mobile(v)

    @model_validator(mode="after")
    def passwords_match(self):
        if self.password != self.confirm_password:
            raise ValueError("Passwords do not match.")
        return self


class LoginRequest(BaseModel):
    email: EmailStr
    password: str = Field(..., min_length=1, max_length=128)

    @field_validator("email")
    @classmethod
    def normalize_email(cls, v: EmailStr) -> str:
        return str(v).strip().lower()


class UserResponse(BaseModel):
    id: int
    full_name: str
    email: str
    mobile: str
    role: RoleName
    is_active: bool
    trainer_id: Optional[int] = None
    created_at: datetime

    model_config = {"from_attributes": True}


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: UserResponse


# --- Trainers ---

class TrainerSummary(BaseModel):
    id: int
    user_id: int
    full_name: str
    specialty: str
    bio: str
    is_active: bool


# --- Classes ---

class GymClassCreate(BaseModel):
    name: str = Field(..., min_length=2, max_length=120)
    category: str = Field(..., min_length=2, max_length=80)
    description: str = Field(default="", max_length=1000)
    duration_minutes: int = Field(default=60, ge=15, le=240)
    intensity: str = Field(default="All Levels", max_length=40)
    image_url: str = Field(default="/images/strength-zone.png", max_length=255)
    is_active: bool = True


class GymClassUpdate(BaseModel):
    name: Optional[str] = Field(default=None, min_length=2, max_length=120)
    category: Optional[str] = Field(default=None, min_length=2, max_length=80)
    description: Optional[str] = Field(default=None, max_length=1000)
    duration_minutes: Optional[int] = Field(default=None, ge=15, le=240)
    intensity: Optional[str] = Field(default=None, max_length=40)
    image_url: Optional[str] = Field(default=None, max_length=255)
    is_active: Optional[bool] = None


class GymClassResponse(BaseModel):
    id: int
    name: str
    category: str
    description: str
    duration_minutes: int
    intensity: str
    image_url: str
    is_active: bool
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


# --- Schedules ---

class ScheduleCreate(BaseModel):
    class_id: int
    trainer_id: int
    schedule_date: date
    start_time: time
    end_time: time
    room: str = Field(default="Main Studio", min_length=2, max_length=80)
    capacity: int = Field(..., ge=1, le=200)
    is_active: bool = True

    @model_validator(mode="after")
    def check_time_range(self):
        if self.end_time <= self.start_time:
            raise ValueError("End time must be after start time.")
        return self


class ScheduleUpdate(BaseModel):
    class_id: Optional[int] = None
    trainer_id: Optional[int] = None
    schedule_date: Optional[date] = None
    start_time: Optional[time] = None
    end_time: Optional[time] = None
    room: Optional[str] = Field(default=None, min_length=2, max_length=80)
    capacity: Optional[int] = Field(default=None, ge=1, le=200)
    is_active: Optional[bool] = None


class ScheduleResponse(BaseModel):
    id: int
    class_id: int
    class_name: str
    class_category: str
    class_description: str
    class_intensity: str
    class_image_url: str
    trainer_id: int
    trainer_name: str
    trainer_specialty: str
    schedule_date: date
    start_time: time
    end_time: time
    room: str
    capacity: int
    reserved_count: int
    available_spots: int
    is_active: bool
    is_past: bool


# --- Bookings ---

class BookingCreateRequest(BaseModel):
    schedule_id: int


class BookingCancelRequest(BaseModel):
    reason: Optional[str] = Field(default=None, max_length=300)


class BookingDecisionRequest(BaseModel):
    note: Optional[str] = Field(default=None, max_length=300)


class BookingHistoryItem(BaseModel):
    from_status: Optional[str]
    to_status: str
    note: Optional[str]
    created_at: datetime


class BookingResponse(BaseModel):
    id: int
    booking_code: str
    status: BookingStatus
    schedule_id: int
    class_name: str
    class_category: str
    trainer_name: str
    schedule_date: date
    start_time: time
    end_time: time
    room: str
    requested_at: datetime
    decided_at: Optional[datetime] = None
    decision_note: Optional[str] = None
    cancelled_at: Optional[datetime] = None
    cancellation_reason: Optional[str] = None
    attendance_status: Optional[AttendanceStatus] = None
    history: List[BookingHistoryItem] = []


class ManagerBookingResponse(BookingResponse):
    visitor_id: int
    visitor_name: str
    visitor_email: str
    visitor_mobile: str
    decided_by_name: Optional[str] = None


class PublicBookingStatusResponse(BaseModel):
    """Privacy-safe response for public booking code lookup (no PII exposed)."""
    booking_code: str
    class_name: str
    booking_date: date
    booking_time: str
    status: BookingStatus
    status_message: str


# --- Attendance ---

class AttendanceMarkRequest(BaseModel):
    booking_id: int
    status: AttendanceStatus
    note: Optional[str] = Field(default=None, max_length=250)


class TrainerRosterItem(BaseModel):
    booking_id: int
    booking_code: str
    visitor_name: str
    booking_status: BookingStatus
    attendance_status: Optional[AttendanceStatus] = None
    attendance_note: Optional[str] = None
    marked_at: Optional[datetime] = None
    marked_by_name: Optional[str] = None


class TrainerScheduleDetailResponse(BaseModel):
    schedule: ScheduleResponse
    roster: List[TrainerRosterItem]
    present_count: int
    absent_count: int
    unmarked_count: int


class AttendanceSummaryRow(BaseModel):
    schedule_id: int
    class_name: str
    trainer_name: str
    schedule_date: date
    start_time: time
    end_time: time
    approved_count: int
    present_count: int
    absent_count: int
    unmarked_count: int


# --- Manager Stats ---

class ManagerOverviewResponse(BaseModel):
    total_bookings: int
    pending_bookings: int
    approved_bookings: int
    rejected_bookings: int
    cancelled_bookings: int
    upcoming_classes: int
    total_present: int
    total_absent: int
    active_classes: int
    active_trainers: int


# --- Notifications ---

class NotificationResponse(BaseModel):
    id: int
    booking_id: Optional[int]
    event_type: NotificationType
    title: str
    message: str
    is_read: bool
    created_at: datetime

    model_config = {"from_attributes": True}


class NotificationListResponse(BaseModel):
    unread_count: int
    items: List[NotificationResponse]


# --- Chatbot ---

class ChatHistoryMessage(BaseModel):
    role: str = Field(..., pattern="^(user|assistant)$")
    content: str = Field(..., min_length=1, max_length=2000)


class ChatbotMessageRequest(BaseModel):
    message: str = Field(..., min_length=1, max_length=1000)
    history: Optional[List[ChatHistoryMessage]] = None


class ChatbotResponse(BaseModel):
    available: bool
    provider: str
    status: str
    message: str
