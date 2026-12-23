"""Phase 3 tests: Concurrency (20 for last 3 spots), 1-per-mobile, 2-hour cutoff,
FIFO waitlist, 30-min offer expiration, holiday exclusion, outbox dedupe & opt-outs.
"""

from __future__ import annotations

import threading
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, time, timedelta, timezone
from pathlib import Path

import pytest
from fastapi import HTTPException
from sqlalchemy import create_engine, event, func, select
from sqlalchemy.orm import sessionmaker

from app.db.base import Base
from app.models.entities import (
    Booking,
    ClassSchedule,
    HolidayClosure,
    MessageOutbox,
    Trainer,
    TrialClass,
    Waitlist,
)
from app.models.enums import BookingStatus, MessageStatus, MessageType, ScheduleStatus, WaitlistStatus
from app.services.booking import (
    accept_waitlist_offer,
    cancel_booking,
    create_confirmed_booking,
    expire_waitlist_offers,
    join_waitlist,
    lookup_booking,
    reschedule_booking,
    schedule_start_utc,
)
from app.services.outbox import prepare_outbox_message


@pytest.fixture()
def isolated_db(tmp_path: Path):
    """Provide an isolated SQLite WAL database per test so dev data is never polluted."""
    db_file = tmp_path / "phase3_test.db"
    engine = create_engine(
        f"sqlite:///{db_file}",
        connect_args={"check_same_thread": False, "timeout": 30},
        future=True,
    )

    @event.listens_for(engine, "connect")
    def _pragmas(dbapi_conn, _rec):
        cur = dbapi_conn.cursor()
        cur.execute("PRAGMA foreign_keys=ON")
        cur.execute("PRAGMA journal_mode=WAL")
        cur.execute("PRAGMA busy_timeout=5000")
        cur.close()

    Base.metadata.create_all(bind=engine)
    TestingSession = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)

    db = TestingSession()
    tc = TrialClass(name="Strength Training", slug="strength-training", description="Test", default_duration_minutes=60, default_capacity=5)
    tr = Trainer(full_name="Coach Test", specialization="Strength Training", bio="Bio")
    db.add_all([tc, tr])
    db.flush()

    tomorrow = date.today() + timedelta(days=2)
    slot_a = ClassSchedule(
        trial_class_id=tc.id,
        trainer_id=tr.id,
        session_date=tomorrow,
        start_time=time(18, 0),
        end_time=time(19, 0),
        max_capacity=5,
        booked_count=2,  # Only 3 places left!
        status=ScheduleStatus.SCHEDULED.value,
    )
    slot_b = ClassSchedule(
        trial_class_id=tc.id,
        trainer_id=tr.id,
        session_date=tomorrow + timedelta(days=1),
        start_time=time(10, 0),
        end_time=time(11, 0),
        max_capacity=5,
        booked_count=0,
        status=ScheduleStatus.SCHEDULED.value,
    )
    holiday_date = tomorrow + timedelta(days=2)
    holiday_slot = ClassSchedule(
        trial_class_id=tc.id,
        trainer_id=tr.id,
        session_date=holiday_date,
        start_time=time(18, 0),
        end_time=time(19, 0),
        max_capacity=5,
        booked_count=0,
        status=ScheduleStatus.CANCELLED_HOLIDAY.value,
        is_holiday_affected=True,
    )
    db.add_all([slot_a, slot_b, holiday_slot])
    db.add(HolidayClosure(closure_date=holiday_date, title="Test Festival Holiday", reason="Closed"))
    db.commit()

    ids = {
        "slot_a": slot_a.id,
        "slot_b": slot_b.id,
        "holiday_slot": holiday_slot.id,
        "tc_id": tc.id,
        "tr_id": tr.id,
    }
    db.close()

    yield TestingSession, ids
    engine.dispose()


def test_twenty_simultaneous_bookings_for_last_three_places(isolated_db) -> None:
    TestingSession, ids = isolated_db
    barrier = threading.Barrier(20)
    results: list[str] = []

    def attempt(idx: int) -> str:
        db = TestingSession()
        try:
            barrier.wait(timeout=10)
            b = create_confirmed_booking(
                db,
                schedule_id=ids["slot_a"],
                visitor_name=f"Visitor {idx}",
                mobile_number=f"9876540{idx:03d}",
                age_group="25-34",
                fitness_goal="Strength",
                opt_in_reminders=True,
            )
            return f"OK:{b.booking_code}"
        except HTTPException as exc:
            return f"HTTP_{exc.status_code}"
        finally:
            db.close()

    with ThreadPoolExecutor(max_workers=20) as pool:
        results = list(pool.map(attempt, range(20)))

    successes = [r for r in results if r.startswith("OK:")]
    conflicts = [r for r in results if r == "HTTP_409"]
    assert len(successes) == 3, f"Expected exactly 3 successes, got {results}"
    assert len(conflicts) == 17, f"Expected exactly 17 conflicts, got {results}"

    db = TestingSession()
    try:
        slot = db.execute(select(ClassSchedule).where(ClassSchedule.id == ids["slot_a"])).scalar_one()
        assert slot.booked_count == 5  # started at 2 + 3 = max_capacity 5
        codes = [s.split(":", 1)[1] for s in successes]
        assert len(set(codes)) == 3  # unique booking codes
    finally:
        db.close()


def test_one_upcoming_booking_per_mobile_and_rebook_after_cancel(isolated_db) -> None:
    TestingSession, ids = isolated_db
    db = TestingSession()
    try:
        first = create_confirmed_booking(
            db,
            schedule_id=ids["slot_a"],
            visitor_name="Ragul M",
            mobile_number="9988776655",
            age_group="18-24",
            fitness_goal="Muscle gain",
            opt_in_reminders=True,
        )
        with pytest.raises(HTTPException) as exc:
            create_confirmed_booking(
                db,
                schedule_id=ids["slot_b"],
                visitor_name="Ragul M",
                mobile_number="9988776655",
                age_group="18-24",
                fitness_goal="Cardio",
                opt_in_reminders=True,
            )
        assert exc.value.status_code == 409

        # Invalid booking code returns 404
        with pytest.raises(HTTPException) as nf:
            lookup_booking(db, "APX-ZZZZZZ")
        assert nf.value.status_code == 404

        # Cancel first booking, then mobile can book again
        cancel_booking(db, booking_code=first.booking_code)
        second = create_confirmed_booking(
            db,
            schedule_id=ids["slot_b"],
            visitor_name="Ragul M",
            mobile_number="9988776655",
            age_group="18-24",
            fitness_goal="Muscle gain",
            opt_in_reminders=True,
        )
        assert second.status == BookingStatus.CONFIRMED.value
        assert second.booking_code != first.booking_code
    finally:
        db.close()


def test_two_hour_cutoff_for_reschedule_and_cancel(isolated_db) -> None:
    TestingSession, ids = isolated_db
    db = TestingSession()
    try:
        b = create_confirmed_booking(
            db,
            schedule_id=ids["slot_a"],
            visitor_name="Meena K",
            mobile_number="9000011122",
            age_group="25-34",
            fitness_goal="Weight loss",
            opt_in_reminders=True,
        )
        slot_a = db.execute(select(ClassSchedule).where(ClassSchedule.id == ids["slot_a"])).scalar_one()
        start_utc = schedule_start_utc(slot_a)

        # 90 minutes before class -> blocked by 2-hour cutoff!
        too_late = start_utc - timedelta(minutes=90)
        with pytest.raises(HTTPException) as cancel_exc:
            cancel_booking(db, booking_code=b.booking_code, now_utc=too_late)
        assert cancel_exc.value.status_code == 409

        with pytest.raises(HTTPException) as resch_exc:
            reschedule_booking(db, booking_code=b.booking_code, new_schedule_id=ids["slot_b"], now_utc=too_late)
        assert resch_exc.value.status_code == 409

        # 3 hours before class -> allowed!
        in_time = start_utc - timedelta(hours=3)
        moved = reschedule_booking(db, booking_code=b.booking_code, new_schedule_id=ids["slot_b"], now_utc=in_time)
        assert moved.schedule_id == ids["slot_b"]
        assert moved.rescheduled_from_schedule_id == ids["slot_a"]
        assert len(moved.history) >= 2
    finally:
        db.close()


def test_fifo_waitlist_promotion_and_30_min_expiry_cascade(isolated_db) -> None:
    TestingSession, ids = isolated_db
    db = TestingSession()
    try:
        # Fill remaining 3 spots in slot_a (2 -> 5 max)
        b1 = create_confirmed_booking(db, schedule_id=ids["slot_a"], visitor_name="C1", mobile_number="9111111101", age_group="25-34", fitness_goal="Fit", opt_in_reminders=True)
        create_confirmed_booking(db, schedule_id=ids["slot_a"], visitor_name="C2", mobile_number="9111111102", age_group="25-34", fitness_goal="Fit", opt_in_reminders=True)
        create_confirmed_booking(db, schedule_id=ids["slot_a"], visitor_name="C3", mobile_number="9111111103", age_group="25-34", fitness_goal="Fit", opt_in_reminders=True)

        # Waitlist joins in FIFO order: W1 (#1), W2 (#2)
        wb1, wl1 = join_waitlist(db, schedule_id=ids["slot_a"], visitor_name="W1", mobile_number="9222222201", age_group="25-34", fitness_goal="Goal 1", opt_in_reminders=True)
        wb2, wl2 = join_waitlist(db, schedule_id=ids["slot_a"], visitor_name="W2", mobile_number="9222222202", age_group="25-34", fitness_goal="Goal 2", opt_in_reminders=True)
        assert wl1.position == 1
        assert wl2.position == 2

        t0 = datetime.now(timezone.utc)
        # C1 cancels -> seat held for W1 for 30 minutes (booked_count stays 5!)
        cancel_booking(db, booking_code=b1.booking_code, now_utc=t0)
        db.refresh(wl1)
        db.refresh(wl2)
        slot = db.execute(select(ClassSchedule).where(ClassSchedule.id == ids["slot_a"])).scalar_one()
        assert slot.booked_count == 5
        assert wl1.status == WaitlistStatus.OFFERED.value
        assert wl2.status == WaitlistStatus.WAITING.value

        # Walk-in visitor cannot steal the held seat!
        with pytest.raises(HTTPException) as steal:
            create_confirmed_booking(db, schedule_id=ids["slot_a"], visitor_name="WalkIn", mobile_number="9333333301", age_group="25-34", fitness_goal="Fit", opt_in_reminders=True, now_utc=t0 + timedelta(minutes=5))
        assert steal.value.status_code == 409

        # After 31 minutes, W1's offer expires and W2 is promoted!
        t_after_31 = t0 + timedelta(minutes=31)
        exp = expire_waitlist_offers(db, schedule_id=ids["slot_a"], now_utc=t_after_31, commit=True)
        assert exp["expired"] == 1
        assert exp["promoted"] == 1

        db.refresh(wl1)
        db.refresh(wl2)
        assert wl1.status == WaitlistStatus.EXPIRED.value
        assert wl2.status == WaitlistStatus.OFFERED.value

        # W1 tries to accept expired offer -> 410 Gone
        with pytest.raises(HTTPException) as expired_exc:
            accept_waitlist_offer(db, booking_code=wb1.booking_code, now_utc=t_after_31 + timedelta(minutes=1))
        assert expired_exc.value.status_code == 410

        # W2 accepts within 30 minutes -> confirmed!
        confirmed_w2 = accept_waitlist_offer(db, booking_code=wb2.booking_code, now_utc=t_after_31 + timedelta(minutes=5))
        assert confirmed_w2.status == BookingStatus.CONFIRMED.value
        db.refresh(wl2)
        assert wl2.status == WaitlistStatus.ACCEPTED.value

        # Verify booked_count stayed exact (5/5)
        db.refresh(slot)
        assert slot.booked_count == 5

        # Waitlist offer message was prepared in outbox for W1 & W2
        offers_in_outbox = int(
            db.execute(
                select(func.count(MessageOutbox.id)).where(
                    MessageOutbox.message_type == MessageType.WAITLIST_OFFER.value
                )
            ).scalar_one()
        )
        assert offers_in_outbox == 2
    finally:
        db.close()


def test_holiday_exclusion_and_outbox_dedupe_and_opt_out(isolated_db) -> None:
    TestingSession, ids = isolated_db
    db = TestingSession()
    try:
        # Holiday date blocks booking and waitlisting
        with pytest.raises(HTTPException) as hol_book:
            create_confirmed_booking(
                db,
                schedule_id=ids["holiday_slot"],
                visitor_name="Holiday Visitor",
                mobile_number="9444444401",
                age_group="25-34",
                fitness_goal="Yoga",
                opt_in_reminders=True,
            )
        assert hol_book.value.status_code == 409

        # Opt-out visitor does not get PENDING_REVIEW draft
        opt_out_b = create_confirmed_booking(
            db,
            schedule_id=ids["slot_b"],
            visitor_name="Quiet Visitor",
            mobile_number="9555555501",
            age_group="35-44",
            fitness_goal="Fitness",
            opt_in_reminders=False,
        )
        outbox_row = db.execute(
            select(MessageOutbox).where(MessageOutbox.dedupe_key == f"booking_confirmation:{opt_out_b.id}")
        ).scalar_one()
        assert outbox_row.status == MessageStatus.SKIPPED_OPT_OUT.value

        # Duplicate dedupe_key never inserts a second message
        b_in = create_confirmed_booking(
            db,
            schedule_id=ids["slot_b"],
            visitor_name="Normal Visitor",
            mobile_number="9555555502",
            age_group="25-34",
            fitness_goal="Cardio",
            opt_in_reminders=True,
        )
        _, created_1 = prepare_outbox_message(
            db,
            booking=b_in,
            recipient_mobile=b_in.mobile_number,
            recipient_name=b_in.visitor_name,
            opt_in_reminders=True,
            message_type=MessageType.REMINDER_1_DAY,
            dedupe_key=f"reminder_1_day:{b_in.id}",
            draft_body="Reminder draft",
        )
        _, created_2 = prepare_outbox_message(
            db,
            booking=b_in,
            recipient_mobile=b_in.mobile_number,
            recipient_name=b_in.visitor_name,
            opt_in_reminders=True,
            message_type=MessageType.REMINDER_1_DAY,
            dedupe_key=f"reminder_1_day:{b_in.id}",
            draft_body="Reminder draft duplicate",
        )
        db.commit()
        assert created_1 is True
        assert created_2 is False
    finally:
        db.close()
