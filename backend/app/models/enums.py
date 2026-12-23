"""Domain enumerations shared across models and API schemas."""

from enum import Enum


class RoleName(str, Enum):
    VISITOR = "visitor"
    FRONT_DESK = "front_desk"
    TRAINER = "trainer"
    MANAGER = "manager"


class ScheduleStatus(str, Enum):
    SCHEDULED = "scheduled"
    CANCELLED_HOLIDAY = "cancelled_holiday"
    CANCELLED = "cancelled"
    COMPLETED = "completed"


class BookingStatus(str, Enum):
    CONFIRMED = "confirmed"
    CHECKED_IN = "checked_in"
    ATTENDED = "attended"
    NO_SHOW = "no_show"
    CANCELLED = "cancelled"
    WAITLISTED = "waitlisted"


class BookingSource(str, Enum):
    WEB = "web"
    CHATBOT = "chatbot"
    FRONT_DESK = "front_desk"
    SYNTHETIC = "synthetic"


class WaitlistStatus(str, Enum):
    WAITING = "waiting"
    OFFERED = "offered"
    ACCEPTED = "accepted"
    EXPIRED = "expired"
    CANCELLED = "cancelled"


class AttendanceStatus(str, Enum):
    CHECKED_IN = "checked_in"
    ATTENDED = "attended"
    NO_SHOW = "no_show"


class MessageType(str, Enum):
    BOOKING_CONFIRMATION = "booking_confirmation"
    REMINDER_1_DAY = "reminder_1_day"
    REMINDER_3_HOURS = "reminder_3_hours"
    HOLIDAY_CANCELLATION = "holiday_cancellation"
    POST_TRIAL_FOLLOWUP = "post_trial_followup"
    WAITLIST_OFFER = "waitlist_offer"


class MessageStatus(str, Enum):
    PENDING_REVIEW = "pending_review"
    APPROVED = "approved"
    SENT = "sent"
    LOGGED_SENT = "logged_sent"
    REJECTED = "rejected"
    SKIPPED_OPT_OUT = "skipped_opt_out"
    CANCELLED = "cancelled"


class FollowUpOutcome(str, Enum):
    JOINED = "joined"
    THINKING = "thinking"
    NOT_INTERESTED = "not_interested"


class FeedbackCategory(str, Enum):
    PRICE = "price"
    TIMING = "timing"
    DISTANCE = "distance"
    CROWDING = "crowding"
    TRAINER = "trainer"
    OTHER = "other"


class RiskLevel(str, Enum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
