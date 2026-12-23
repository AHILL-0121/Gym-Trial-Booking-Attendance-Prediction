"""Phase 4 tests: Attendance check-in, trainer isolation, duplicate prevention,
auto no-show sweep, reminders (dedupe & opt-out), waitlist expiry job, and outbox workflow.
"""

from __future__ import annotations

from datetime import date, datetime, time, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event, func, select
from sqlalchemy.orm import sessionmaker

from app.core.security import hash_password
from app.db.base import Base
from app.db.session import get_db
from app.main import app
from app.models.entities import (
    Attendance,
    AuditLog,
    Booking,
    BookingHistory,
    ClassSchedule,
    MessageOutbox,
    Role,
    Trainer,
    TrialClass,
    User,
    Waitlist,
)
from app.models.enums import (
    AttendanceStatus,
    BookingStatus,
    MessageStatus,
    MessageType,
    RoleName,
    ScheduleStatus,
    WaitlistStatus,
)
from app.services.attendance import check_in_booking, mark_attendance, process_automatic_no_shows
from app.services.booking import cancel_booking, create_confirmed_booking, join_waitlist, schedule_end_utc, schedule_start_utc
from app.services.jobs import (
    run_daily_priority_prep_job,
    run_day_before_reminders,
    run_three_hour_reminders,
    run_waitlist_expiry_job,
)


@pytest.fixture()
def phase4_env(tmp_path: Path):
    db_file = tmp_path / "phase4_test.db"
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
    r_fd = Role(name=RoleName.FRONT_DESK.value, description="FD")
    r_tr = Role(name=RoleName.TRAINER.value, description="TR")
    r_mgr = Role(name=RoleName.MANAGER.value, description="MGR")
    db.add_all([r_fd, r_tr, r_mgr])
    db.flush()

    fd_user = User(email="fd@test.local", full_name="FD Staff", password_hash=hash_password("Pass@123"), role_id=r_fd.id, is_active=True)
    tr_a_user = User(email="tra@test.local", full_name="Trainer A", password_hash=hash_password("Pass@123"), role_id=r_tr.id, is_active=True)
    tr_b_user = User(email="trb@test.local", full_name="Trainer B", password_hash=hash_password("Pass@123"), role_id=r_tr.id, is_active=True)
    mgr_user = User(email="mgr@test.local", full_name="Manager", password_hash=hash_password("Pass@123"), role_id=r_mgr.id, is_active=True)
    db.add_all([fd_user, tr_a_user, tr_b_user, mgr_user])
    db.flush()

    tr_a = Trainer(user_id=tr_a_user.id, full_name="Trainer A", specialization="Yoga", bio="")
    tr_b = Trainer(user_id=tr_b_user.id, full_name="Trainer B", specialization="Cardio", bio="")
    tc_yoga = TrialClass(name="Yoga", slug="yoga", description="", default_duration_minutes=60, default_capacity=2)
    tc_cardio = TrialClass(name="Cardio", slug="cardio", description="", default_duration_minutes=45, default_capacity=2)
    db.add_all([tr_a, tr_b, tc_yoga, tc_cardio])
    db.flush()

    tz = ZoneInfo("Asia/Kolkata")
    local_now = datetime.now(tz)
    d_24h = (local_now + timedelta(hours=24)).date()
    t_24h = (local_now + timedelta(hours=24)).replace(second=0, microsecond=0).time()
    d_3h = (local_now + timedelta(hours=3)).date()
    t_3h = (local_now + timedelta(hours=3)).replace(second=0, microsecond=0).time()

    sched_24h = ClassSchedule(
        trial_class_id=tc_yoga.id,
        trainer_id=tr_a.id,
        session_date=d_24h,
        start_time=t_24h,
        end_time=(datetime.combine(d_24h, t_24h) + timedelta(hours=1)).time(),
        max_capacity=2,
        booked_count=0,
        status=ScheduleStatus.SCHEDULED.value,
    )
    sched_3h = ClassSchedule(
        trial_class_id=tc_cardio.id,
        trainer_id=tr_b.id,
        session_date=d_3h,
        start_time=t_3h,
        end_time=(datetime.combine(d_3h, t_3h) + timedelta(minutes=45)).time(),
        max_capacity=2,
        booked_count=0,
        status=ScheduleStatus.SCHEDULED.value,
    )
    db.add_all([sched_24h, sched_3h])
    db.commit()

    def override_get_db():
        s = TestingSession()
        try:
            yield s
        finally:
            s.close()

    app.dependency_overrides[get_db] = override_get_db
    yield TestingSession, {
        "fd_id": fd_user.id,
        "tr_a_id": tr_a_user.id,
        "tr_b_id": tr_b_user.id,
        "mgr_id": mgr_user.id,
        "sched_24h": sched_24h.id,
        "sched_3h": sched_3h.id,
    }
    app.dependency_overrides.pop(get_db, None)
    db.close()
    engine.dispose()


def test_checkin_invalid_duplicate_and_trainer_isolation(phase4_env) -> None:
    TestingSession, ids = phase4_env
    db = TestingSession()
    try:
        fd = db.execute(select(User).where(User.id == ids["fd_id"])).scalar_one()
        tr_a = db.execute(select(User).where(User.id == ids["tr_a_id"])).scalar_one()
        tr_b = db.execute(select(User).where(User.id == ids["tr_b_id"])).scalar_one()

        b = create_confirmed_booking(
            db,
            schedule_id=ids["sched_24h"],
            visitor_name="Ananya V",
            mobile_number="9888877771",
            age_group="25-34",
            fitness_goal="Mobility",
            opt_in_reminders=True,
        )

        # Invalid booking code -> 404
        with pytest.raises(HTTPException) as nf:
            check_in_booking(db, booking_code="APX-NOPE00", actor=fd)
        assert nf.value.status_code == 404

        # Valid check-in -> checked_in
        _, att = check_in_booking(db, booking_code=b.booking_code, actor=fd)
        assert att.status == AttendanceStatus.CHECKED_IN.value

        # Duplicate check-in -> 409
        with pytest.raises(HTTPException) as dup_ci:
            check_in_booking(db, booking_code=b.booking_code, actor=fd)
        assert dup_ci.value.status_code == 409

        # Cross-trainer attempt -> 403 + audit log
        with pytest.raises(HTTPException) as forb:
            mark_attendance(db, booking_code=b.booking_code, target_status=AttendanceStatus.ATTENDED, actor=tr_b)
        assert forb.value.status_code == 403

        # Assigned trainer marks Present -> 200
        updated_b, updated_att = mark_attendance(
            db, booking_code=b.booking_code, target_status=AttendanceStatus.ATTENDED, actor=tr_a
        )
        assert updated_b.status == BookingStatus.ATTENDED.value
        assert updated_att.status == AttendanceStatus.ATTENDED.value

        # Duplicate identical mark -> 409
        with pytest.raises(HTTPException) as dup_m:
            mark_attendance(db, booking_code=b.booking_code, target_status=AttendanceStatus.ATTENDED, actor=tr_a)
        assert dup_m.value.status_code == 409

        # Verify history & audit log exist
        assert int(db.execute(select(func.count(BookingHistory.id)).where(BookingHistory.booking_id == b.id)).scalar_one()) >= 3
        assert db.execute(select(AuditLog).where(AuditLog.action == "attendance.forbidden_cross_trainer")).scalar_one_or_none() is not None
    finally:
        db.close()


def test_auto_no_show_reminders_dedupe_optout_and_waitlist_job(phase4_env) -> None:
    TestingSession, ids = phase4_env
    db = TestingSession()
    try:
        # 2 bookings on 24h slot (one opted-in, one opted-out) -> fills capacity 2/2!
        b_in = create_confirmed_booking(
            db, schedule_id=ids["sched_24h"], visitor_name="OptIn", mobile_number="9777700001", age_group="25-34", fitness_goal="Yoga", opt_in_reminders=True
        )
        b_out = create_confirmed_booking(
            db, schedule_id=ids["sched_24h"], visitor_name="OptOut", mobile_number="9777700002", age_group="25-34", fitness_goal="Yoga", opt_in_reminders=False
        )
        # 1 booking on 3h slot
        b_3h = create_confirmed_booking(
            db, schedule_id=ids["sched_3h"], visitor_name="ThreeHr", mobile_number="9777700003", age_group="18-24", fitness_goal="Cardio", opt_in_reminders=True
        )

        # Day-before reminders
        r1 = run_day_before_reminders(db)
        assert r1["created_pending"] == 1
        assert r1["skipped_opt_out"] == 1
        # Second run creates zero duplicates
        r1_dup = run_day_before_reminders(db)
        assert r1_dup["created_pending"] == 0
        assert r1_dup["duplicates_prevented"] == 2

        # Three-hour reminders
        r3 = run_three_hour_reminders(db)
        assert r3["created_pending"] == 1
        r3_dup = run_three_hour_reminders(db)
        assert r3_dup["created_pending"] == 0
        assert r3_dup["duplicates_prevented"] == 1

        # Daily priority prep
        prep = run_daily_priority_prep_job(db)
        assert prep["upcoming_48h_bookings"] == 3
        assert prep["priority_calls_flagged"] >= 1

        # Waitlist expiry job
        wb1, wl1 = join_waitlist(
            db, schedule_id=ids["sched_24h"], visitor_name="Wait1", mobile_number="9777700004", age_group="25-34", fitness_goal="Yoga", opt_in_reminders=True
        )
        t0 = datetime.now(timezone.utc)
        cancel_booking(db, booking_code=b_in.booking_code, now_utc=t0)
        db.refresh(wl1)
        assert wl1.status == WaitlistStatus.OFFERED.value
        exp_res = run_waitlist_expiry_job(db, now_utc=t0 + timedelta(minutes=35))
        assert exp_res["expired"] == 1

        # Auto no-show sweep after class ends
        sched_3h = db.execute(select(ClassSchedule).where(ClassSchedule.id == ids["sched_3h"])).scalar_one()
        after_end = schedule_end_utc(sched_3h) + timedelta(minutes=5)
        sweep = process_automatic_no_shows(db, now_utc=after_end)
        assert sweep["marked_no_show"] == 1
        db.refresh(b_3h)
        assert b_3h.status == BookingStatus.NO_SHOW.value
        assert db.execute(select(Attendance).where(Attendance.booking_id == b_3h.id)).scalar_one().status == AttendanceStatus.NO_SHOW.value
        # b_out is still in the future at after_end
        db.refresh(b_out)
        assert b_out.status == BookingStatus.CONFIRMED.value
    finally:
        db.close()


def test_outbox_edit_approve_reject_and_mark_sent_api(phase4_env) -> None:
    TestingSession, ids = phase4_env
    db = TestingSession()
    try:
        b_in = create_confirmed_booking(
            db, schedule_id=ids["sched_24h"], visitor_name="ReviewMe", mobile_number="9666600001", age_group="25-34", fitness_goal="Yoga", opt_in_reminders=True
        )
        b_out = create_confirmed_booking(
            db, schedule_id=ids["sched_24h"], visitor_name="NoMsg", mobile_number="9666600002", age_group="25-34", fitness_goal="Yoga", opt_in_reminders=False
        )
        msg_in_id = db.execute(
            select(MessageOutbox.id).where(MessageOutbox.booking_id == b_in.id)
        ).scalar_one()
        msg_out_id = db.execute(
            select(MessageOutbox.id).where(MessageOutbox.booking_id == b_out.id)
        ).scalar_one()
    finally:
        db.close()

    client = TestClient(app)
    assert client.post("/api/v1/auth/login", json={"email": "fd@test.local", "password": "Pass@123"}).status_code == 200

    # Cannot approve skipped_opt_out
    assert client.post(f"/api/v1/outbox/{msg_out_id}/approve", json={}).status_code == 409

    # Edit -> Approve -> Mark Sent
    assert client.patch(f"/api/v1/outbox/{msg_in_id}", json={"body": "Edited confirmation message for ReviewMe."}).status_code == 200
    app_res = client.post(f"/api/v1/outbox/{msg_in_id}/approve", json={})
    assert app_res.status_code == 200
    assert app_res.json()["item"]["status"] == MessageStatus.APPROVED.value

    sent_res = client.post(f"/api/v1/outbox/{msg_in_id}/mark-sent")
    assert sent_res.status_code == 200
    assert sent_res.json()["item"]["status"] == MessageStatus.SENT.value
    assert sent_res.json()["item"]["logged_sent_at"] is not None

    # Create another booking and test reject workflow
    db = TestingSession()
    try:
        b_rej = create_confirmed_booking(
            db, schedule_id=ids["sched_3h"], visitor_name="RejectMe", mobile_number="9666600003", age_group="25-34", fitness_goal="Cardio", opt_in_reminders=True
        )
        msg_rej_id = db.execute(
            select(MessageOutbox.id).where(MessageOutbox.booking_id == b_rej.id)
        ).scalar_one()
    finally:
        db.close()

    rej_res = client.post(f"/api/v1/outbox/{msg_rej_id}/reject", json={"reason": "Test reject"})
    assert rej_res.status_code == 200
    assert rej_res.json()["item"]["status"] == MessageStatus.REJECTED.value

    # Check Manager-only job status endpoint blocks Front Desk
    assert client.get("/api/v1/jobs/status").status_code == 403
    mgr_client = TestClient(app)
    assert mgr_client.post("/api/v1/auth/login", json={"email": "mgr@test.local", "password": "Pass@123"}).status_code == 200
    assert mgr_client.get("/api/v1/jobs/status").status_code == 200
    assert mgr_client.post("/api/v1/jobs/daily_priority_prep/run").status_code == 200
