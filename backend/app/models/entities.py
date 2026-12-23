"""Relational ORM schema for Gym Trial Booking & Attendance Prediction.

Designed to be portable across PostgreSQL 16 (production) and SQLite WAL (local dev).
"""

from datetime import date, datetime, time
from typing import List, Optional

from sqlalchemy import (
    JSON,
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    Time,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, TimestampMixin, utc_now
from app.models.enums import (
    AttendanceStatus,
    BookingSource,
    BookingStatus,
    FeedbackCategory,
    FollowUpOutcome,
    MessageStatus,
    MessageType,
    RiskLevel,
    ScheduleStatus,
    WaitlistStatus,
)


class Role(Base):
    __tablename__ = "roles"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(40), unique=True, nullable=False, index=True)
    description: Mapped[str] = mapped_column(String(255), nullable=False, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)

    users: Mapped[List["User"]] = relationship(back_populates="role")


class User(TimestampMixin, Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    email: Mapped[str] = mapped_column(String(255), unique=True, nullable=False, index=True)
    full_name: Mapped[str] = mapped_column(String(150), nullable=False)
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    role_id: Mapped[int] = mapped_column(ForeignKey("roles.id", ondelete="RESTRICT"), nullable=False, index=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    last_login_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)

    role: Mapped["Role"] = relationship(back_populates="users")
    trainer_profile: Mapped[Optional["Trainer"]] = relationship(back_populates="user", uselist=False)


class Trainer(TimestampMixin, Base):
    __tablename__ = "trainers"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[Optional[int]] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"),
        unique=True,
        nullable=True,
    )
    full_name: Mapped[str] = mapped_column(String(150), nullable=False, index=True)
    specialization: Mapped[str] = mapped_column(String(150), nullable=False)
    bio: Mapped[str] = mapped_column(Text, nullable=False, default="")
    phone: Mapped[Optional[str]] = mapped_column(String(15), nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)

    user: Mapped[Optional["User"]] = relationship(back_populates="trainer_profile")
    schedules: Mapped[List["ClassSchedule"]] = relationship(back_populates="trainer")


class TrialClass(TimestampMixin, Base):
    __tablename__ = "trial_classes"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(100), unique=True, nullable=False)
    slug: Mapped[str] = mapped_column(String(100), unique=True, nullable=False, index=True)
    description: Mapped[str] = mapped_column(Text, nullable=False, default="")
    default_duration_minutes: Mapped[int] = mapped_column(Integer, default=60, nullable=False)
    default_capacity: Mapped[int] = mapped_column(Integer, default=12, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)

    __table_args__ = (
        CheckConstraint("default_duration_minutes > 0", name="ck_trial_class_duration_positive"),
        CheckConstraint("default_capacity > 0", name="ck_trial_class_capacity_positive"),
    )

    templates: Mapped[List["WeeklyScheduleTemplate"]] = relationship(back_populates="trial_class")
    schedules: Mapped[List["ClassSchedule"]] = relationship(back_populates="trial_class")


class WeeklyScheduleTemplate(TimestampMixin, Base):
    __tablename__ = "weekly_schedule_templates"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    trial_class_id: Mapped[int] = mapped_column(
        ForeignKey("trial_classes.id", ondelete="CASCADE"), nullable=False, index=True
    )
    trainer_id: Mapped[int] = mapped_column(
        ForeignKey("trainers.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    day_of_week: Mapped[int] = mapped_column(Integer, nullable=False)  # 0=Monday .. 6=Sunday
    start_time: Mapped[time] = mapped_column(Time, nullable=False)
    end_time: Mapped[time] = mapped_column(Time, nullable=False)
    max_capacity: Mapped[int] = mapped_column(Integer, default=12, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)

    __table_args__ = (
        CheckConstraint("day_of_week >= 0 AND day_of_week <= 6", name="ck_template_day_range"),
        CheckConstraint("max_capacity > 0", name="ck_template_capacity_positive"),
    )

    trial_class: Mapped["TrialClass"] = relationship(back_populates="templates")
    trainer: Mapped["Trainer"] = relationship()


class ClassSchedule(TimestampMixin, Base):
    __tablename__ = "class_schedules"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    trial_class_id: Mapped[int] = mapped_column(
        ForeignKey("trial_classes.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    trainer_id: Mapped[int] = mapped_column(
        ForeignKey("trainers.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    template_id: Mapped[Optional[int]] = mapped_column(
        ForeignKey("weekly_schedule_templates.id", ondelete="SET NULL"), nullable=True
    )
    session_date: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    start_time: Mapped[time] = mapped_column(Time, nullable=False)
    end_time: Mapped[time] = mapped_column(Time, nullable=False)
    max_capacity: Mapped[int] = mapped_column(Integer, nullable=False)
    booked_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    status: Mapped[str] = mapped_column(String(30), default=ScheduleStatus.SCHEDULED.value, nullable=False, index=True)
    is_holiday_affected: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)

    __table_args__ = (
        CheckConstraint("max_capacity > 0", name="ck_schedule_max_capacity_positive"),
        CheckConstraint("booked_count >= 0", name="ck_schedule_booked_non_negative"),
        CheckConstraint("booked_count <= max_capacity", name="ck_schedule_no_overbooking"),
        UniqueConstraint(
            "trial_class_id",
            "trainer_id",
            "session_date",
            "start_time",
            name="uq_schedule_class_trainer_slot",
        ),
        Index("ix_schedule_date_status", "session_date", "status"),
    )

    trial_class: Mapped["TrialClass"] = relationship(back_populates="schedules")
    trainer: Mapped["Trainer"] = relationship(back_populates="schedules")
    bookings: Mapped[List["Booking"]] = relationship(
        back_populates="schedule",
        foreign_keys="Booking.schedule_id",
    )
    waitlist_entries: Mapped[List["Waitlist"]] = relationship(back_populates="schedule")


class Booking(TimestampMixin, Base):
    __tablename__ = "bookings"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    booking_code: Mapped[str] = mapped_column(String(20), unique=True, nullable=False, index=True)
    schedule_id: Mapped[int] = mapped_column(
        ForeignKey("class_schedules.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    visitor_name: Mapped[str] = mapped_column(String(150), nullable=False)
    mobile_number: Mapped[str] = mapped_column(String(15), nullable=False, index=True)
    age_group: Mapped[str] = mapped_column(String(30), nullable=False)
    fitness_goal: Mapped[str] = mapped_column(String(255), nullable=False)
    opt_in_reminders: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    status: Mapped[str] = mapped_column(String(30), default=BookingStatus.CONFIRMED.value, nullable=False, index=True)
    booking_source: Mapped[str] = mapped_column(String(30), default=BookingSource.WEB.value, nullable=False)
    lead_time_days: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    booked_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False, index=True)
    rescheduled_from_schedule_id: Mapped[Optional[int]] = mapped_column(
        ForeignKey("class_schedules.id", ondelete="SET NULL"), nullable=True
    )
    cancelled_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    cancellation_reason: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    outcome: Mapped[Optional[str]] = mapped_column(String(30), nullable=True, index=True)
    outcome_reason: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)

    __table_args__ = (
        CheckConstraint("lead_time_days >= 0", name="ck_booking_lead_time_non_negative"),
        Index("ix_booking_mobile_status", "mobile_number", "status"),
    )

    schedule: Mapped["ClassSchedule"] = relationship(
        back_populates="bookings",
        foreign_keys=[schedule_id],
    )
    history: Mapped[List["BookingHistory"]] = relationship(
        back_populates="booking",
        cascade="all, delete-orphan",
    )
    attendance: Mapped[Optional["Attendance"]] = relationship(
        back_populates="booking",
        uselist=False,
    )
    follow_ups: Mapped[List["FollowUpRecord"]] = relationship(back_populates="booking")
    predictions: Mapped[List["AIPrediction"]] = relationship(back_populates="booking")


class BookingHistory(Base):
    __tablename__ = "booking_history"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    booking_id: Mapped[int] = mapped_column(
        ForeignKey("bookings.id", ondelete="CASCADE"), nullable=False, index=True
    )
    from_status: Mapped[Optional[str]] = mapped_column(String(30), nullable=True)
    to_status: Mapped[str] = mapped_column(String(30), nullable=False)
    changed_by_user_id: Mapped[Optional[int]] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    note: Mapped[str] = mapped_column(Text, nullable=False, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)

    booking: Mapped["Booking"] = relationship(back_populates="history")


class Waitlist(TimestampMixin, Base):
    __tablename__ = "waitlists"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    booking_id: Mapped[Optional[int]] = mapped_column(
        ForeignKey("bookings.id", ondelete="SET NULL"), unique=True, nullable=True
    )
    schedule_id: Mapped[int] = mapped_column(
        ForeignKey("class_schedules.id", ondelete="CASCADE"), nullable=False, index=True
    )
    visitor_name: Mapped[str] = mapped_column(String(150), nullable=False)
    mobile_number: Mapped[str] = mapped_column(String(15), nullable=False, index=True)
    age_group: Mapped[str] = mapped_column(String(30), nullable=False)
    fitness_goal: Mapped[str] = mapped_column(String(255), nullable=False)
    opt_in_reminders: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    position: Mapped[int] = mapped_column(Integer, nullable=False)
    status: Mapped[str] = mapped_column(String(30), default=WaitlistStatus.WAITING.value, nullable=False, index=True)
    offered_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    offer_expires_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True, index=True)
    responded_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)

    __table_args__ = (
        CheckConstraint("position > 0", name="ck_waitlist_position_positive"),
        Index("ix_waitlist_schedule_status_pos", "schedule_id", "status", "position"),
    )

    schedule: Mapped["ClassSchedule"] = relationship(back_populates="waitlist_entries")


class Attendance(TimestampMixin, Base):
    __tablename__ = "attendance_records"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    booking_id: Mapped[int] = mapped_column(
        ForeignKey("bookings.id", ondelete="CASCADE"), unique=True, nullable=False, index=True
    )
    schedule_id: Mapped[int] = mapped_column(
        ForeignKey("class_schedules.id", ondelete="CASCADE"), nullable=False, index=True
    )
    status: Mapped[str] = mapped_column(String(30), default=AttendanceStatus.CHECKED_IN.value, nullable=False, index=True)
    checked_in_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    checked_in_by_user_id: Mapped[Optional[int]] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    marked_attended_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    marked_by_user_id: Mapped[Optional[int]] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    notes: Mapped[str] = mapped_column(Text, nullable=False, default="")

    booking: Mapped["Booking"] = relationship(back_populates="attendance")


class MessageOutbox(TimestampMixin, Base):
    __tablename__ = "message_outbox"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    booking_id: Mapped[Optional[int]] = mapped_column(
        ForeignKey("bookings.id", ondelete="SET NULL"), nullable=True, index=True
    )
    recipient_mobile: Mapped[str] = mapped_column(String(15), nullable=False, index=True)
    recipient_name: Mapped[str] = mapped_column(String(150), nullable=False)
    message_type: Mapped[str] = mapped_column(String(40), default=MessageType.BOOKING_CONFIRMATION.value, nullable=False, index=True)
    # Unique dedupe key guarantees duplicate reminders are never prepared.
    dedupe_key: Mapped[str] = mapped_column(String(180), unique=True, nullable=False, index=True)
    draft_body: Mapped[str] = mapped_column(Text, nullable=False)
    approved_body: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    status: Mapped[str] = mapped_column(String(30), default=MessageStatus.PENDING_REVIEW.value, nullable=False, index=True)
    scheduled_for: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True, index=True)
    reviewed_by_user_id: Mapped[Optional[int]] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    approved_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    logged_sent_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)


class ActiveOffer(TimestampMixin, Base):
    __tablename__ = "active_offers"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    title: Mapped[str] = mapped_column(String(150), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False, default="")
    discount_text: Mapped[str] = mapped_column(String(120), nullable=False)
    valid_from: Mapped[date] = mapped_column(Date, nullable=False)
    valid_until: Mapped[date] = mapped_column(Date, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False, index=True)
    approved_by_user_id: Mapped[Optional[int]] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )


class FollowUpRecord(TimestampMixin, Base):
    __tablename__ = "follow_up_records"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    booking_id: Mapped[int] = mapped_column(
        ForeignKey("bookings.id", ondelete="CASCADE"), nullable=False, index=True
    )
    outcome: Mapped[str] = mapped_column(String(30), default=FollowUpOutcome.THINKING.value, nullable=False, index=True)
    not_interested_reason: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    notes: Mapped[str] = mapped_column(Text, nullable=False, default="")
    next_follow_up_date: Mapped[Optional[date]] = mapped_column(Date, nullable=True, index=True)
    ai_draft_message: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    ai_reason_category: Mapped[Optional[str]] = mapped_column(
        String(30),
        default=None,
        nullable=True,
        index=True,
    )
    offer_id: Mapped[Optional[int]] = mapped_column(
        ForeignKey("active_offers.id", ondelete="SET NULL"), nullable=True
    )
    created_by_user_id: Mapped[Optional[int]] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )

    booking: Mapped["Booking"] = relationship(back_populates="follow_ups")


class HolidayClosure(Base):
    __tablename__ = "holiday_closures"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    closure_date: Mapped[date] = mapped_column(Date, unique=True, nullable=False, index=True)
    title: Mapped[str] = mapped_column(String(150), nullable=False)
    reason: Mapped[str] = mapped_column(Text, nullable=False, default="")
    affected_bookings_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    declared_by_user_id: Mapped[Optional[int]] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)


class AIPrediction(Base):
    __tablename__ = "ai_predictions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    booking_id: Mapped[int] = mapped_column(
        ForeignKey("bookings.id", ondelete="CASCADE"), nullable=False, index=True
    )
    model_version: Mapped[str] = mapped_column(String(60), nullable=False)
    risk_score: Mapped[float] = mapped_column(Float, nullable=False)
    risk_level: Mapped[str] = mapped_column(String(20), default=RiskLevel.LOW.value, nullable=False, index=True)
    top_reasons: Mapped[Optional[list]] = mapped_column(JSON, nullable=True)
    suggested_opening_line: Mapped[str] = mapped_column(Text, nullable=False, default="")
    predicted_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False, index=True)

    __table_args__ = (
        CheckConstraint("risk_score >= 0.0 AND risk_score <= 1.0", name="ck_prediction_score_range"),
    )

    booking: Mapped["Booking"] = relationship(back_populates="predictions")


class EnquiryRecord(Base):
    __tablename__ = "enquiry_records"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    raw_text: Mapped[str] = mapped_column(Text, nullable=False)
    detected_language: Mapped[str] = mapped_column(String(20), default="en", nullable=False)
    extracted_class_type: Mapped[Optional[str]] = mapped_column(String(80), nullable=True, index=True)
    extracted_party_size: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    extracted_preferred_day: Mapped[Optional[str]] = mapped_column(String(80), nullable=True)
    extracted_preferred_time: Mapped[Optional[str]] = mapped_column(String(80), nullable=True)
    extracted_fitness_goal: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    suggested_schedule_ids: Mapped[Optional[list]] = mapped_column(JSON, nullable=True)
    created_by_user_id: Mapped[Optional[int]] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False, index=True)


class AuditLog(Base):
    __tablename__ = "audit_logs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    actor_user_id: Mapped[Optional[int]] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True
    )
    actor_role: Mapped[str] = mapped_column(String(40), nullable=False, default="anonymous")
    action: Mapped[str] = mapped_column(String(120), nullable=False, index=True)
    entity_type: Mapped[str] = mapped_column(String(80), nullable=False, index=True)
    entity_id: Mapped[Optional[str]] = mapped_column(String(80), nullable=True)
    details: Mapped[Optional[dict]] = mapped_column(JSON, nullable=True)
    ip_address: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False, index=True)


__all__ = [
    "Role",
    "User",
    "Trainer",
    "TrialClass",
    "WeeklyScheduleTemplate",
    "ClassSchedule",
    "Booking",
    "BookingHistory",
    "Waitlist",
    "Attendance",
    "MessageOutbox",
    "ActiveOffer",
    "FollowUpRecord",
    "HolidayClosure",
    "AIPrediction",
    "EnquiryRecord",
    "AuditLog",
    "FeedbackCategory",
]
