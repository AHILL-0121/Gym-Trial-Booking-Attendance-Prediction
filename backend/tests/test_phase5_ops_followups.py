"""Phase 5 tests: Timetable conflicts, holiday cancellation + outbox, outcomes, follow-ups,
active/expired offer restrictions, and RBAC enforcement.
"""

from __future__ import annotations

from datetime import date, time, timedelta
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event, select
from sqlalchemy.orm import sessionmaker

from app.core.security import hash_password
from app.db.base import Base
from app.db.session import get_db
from app.main import app
from app.models.entities import (
    ActiveOffer,
    Booking,
    ClassSchedule,
    MessageOutbox,
    Role,
    Trainer,
    TrialClass,
    User,
)
from app.models.enums import BookingStatus, MessageStatus, MessageType, RoleName, ScheduleStatus
from app.services.booking import create_confirmed_booking


@pytest.fixture()
def phase5_env(tmp_path: Path):
    db_file = tmp_path / "phase5_test.db"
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
    r_mgr = Role(name=RoleName.MANAGER.value, description="Manager")
    r_fd = Role(name=RoleName.FRONT_DESK.value, description="Front Desk")
    r_tr = Role(name=RoleName.TRAINER.value, description="Trainer")
    db.add_all([r_mgr, r_fd, r_tr])
    db.flush()

    mgr = User(email="mgr5@test.local", full_name="Mgr", password_hash=hash_password("Pass@123"), role_id=r_mgr.id, is_active=True)
    fd = User(email="fd5@test.local", full_name="FD", password_hash=hash_password("Pass@123"), role_id=r_fd.id, is_active=True)
    tr_u = User(email="tr5@test.local", full_name="TR", password_hash=hash_password("Pass@123"), role_id=r_tr.id, is_active=True)
    db.add_all([mgr, fd, tr_u])
    db.flush()

    trainer = Trainer(user_id=tr_u.id, full_name="Coach A", specialization="Strength Training", bio="")
    tc = TrialClass(name="Strength Training", slug="strength-training", description="", default_duration_minutes=60, default_capacity=10)
    db.add_all([trainer, tc])
    db.flush()

    holiday_date = date.today() + timedelta(days=5)
    sched = ClassSchedule(
        trial_class_id=tc.id,
        trainer_id=trainer.id,
        session_date=holiday_date,
        start_time=time(18, 0),
        end_time=time(19, 0),
        max_capacity=10,
        booked_count=0,
        status=ScheduleStatus.SCHEDULED.value,
    )
    db.add(sched)
    db.flush()

    b_in = create_confirmed_booking(
        db, schedule_id=sched.id, visitor_name="Holiday OptIn", mobile_number="9888800001",
        age_group="25-34", fitness_goal="Strength", opt_in_reminders=True,
    )
    b_out = create_confirmed_booking(
        db, schedule_id=sched.id, visitor_name="Holiday OptOut", mobile_number="9888800002",
        age_group="25-34", fitness_goal="Strength", opt_in_reminders=False,
    )

    # Create one active offer and one expired offer
    today = date.today()
    active_offer = ActiveOffer(
        title="Active Welcome", description="15% off", discount_text="15% off 3-month plan",
        valid_from=today - timedelta(days=2), valid_until=today + timedelta(days=20),
        is_active=True, approved_by_user_id=mgr.id,
    )
    expired_offer = ActiveOffer(
        title="Expired Flash", description="Old", discount_text="30% off old",
        valid_from=today - timedelta(days=40), valid_until=today - timedelta(days=10),
        is_active=True, approved_by_user_id=mgr.id,
    )
    db.add_all([active_offer, expired_offer])
    db.commit()

    def override_get_db():
        s = TestingSession()
        try:
            yield s
        finally:
            s.close()

    app.dependency_overrides[get_db] = override_get_db
    yield TestingSession, {
        "tc_id": tc.id,
        "trainer_id": trainer.id,
        "holiday_date": holiday_date,
        "holiday_sched_id": sched.id,
        "b_in_code": b_in.booking_code,
        "b_out_code": b_out.booking_code,
        "active_offer_id": active_offer.id,
        "expired_offer_id": expired_offer.id,
    }
    app.dependency_overrides.pop(get_db, None)
    db.close()
    engine.dispose()


def test_timetable_crud_and_trainer_conflict(phase5_env) -> None:
    _, ids = phase5_env
    mgr = TestClient(app)
    assert mgr.post("/api/v1/auth/login", json={"email": "mgr5@test.local", "password": "Pass@123"}).status_code == 200

    # Create first slot: Mon 10:00–11:00
    r1 = mgr.post("/api/v1/manager/timetable", json={
        "trial_class_id": ids["tc_id"], "trainer_id": ids["trainer_id"],
        "day_of_week": 0, "start_time": "10:00", "end_time": "11:00", "max_capacity": 12,
    })
    assert r1.status_code == 201
    tid = r1.json()["id"]

    # Overlapping slot for same trainer -> 409
    conflict = mgr.post("/api/v1/manager/timetable", json={
        "trial_class_id": ids["tc_id"], "trainer_id": ids["trainer_id"],
        "day_of_week": 0, "start_time": "10:30", "end_time": "11:30", "max_capacity": 10,
    })
    assert conflict.status_code == 409

    # Invalid time window -> 422
    bad_time = mgr.post("/api/v1/manager/timetable", json={
        "trial_class_id": ids["tc_id"], "trainer_id": ids["trainer_id"],
        "day_of_week": 1, "start_time": "12:00", "end_time": "11:00", "max_capacity": 10,
    })
    assert bad_time.status_code == 422

    # Edit capacity & delete
    assert mgr.patch(f"/api/v1/manager/timetable/{tid}", json={"max_capacity": 15}).status_code == 200
    assert mgr.delete(f"/api/v1/manager/timetable/{tid}").status_code == 200


def test_holiday_cancels_bookings_releases_capacity_and_prepares_outbox(phase5_env) -> None:
    TestingSession, ids = phase5_env
    mgr = TestClient(app)
    assert mgr.post("/api/v1/auth/login", json={"email": "mgr5@test.local", "password": "Pass@123"}).status_code == 200

    h_res = mgr.post("/api/v1/manager/holidays", json={
        "closure_date": ids["holiday_date"].isoformat(),
        "title": "Maintenance Closure",
        "reason": "Deep cleaning",
    })
    assert h_res.status_code == 201
    data = h_res.json()
    assert data["affected_bookings_count"] == 2
    assert data["messages_prepared"] == 1  # opted-in only!
    assert data["skipped_opt_out"] == 1

    # Verify DB state & outbox
    db = TestingSession()
    try:
        sched = db.execute(select(ClassSchedule).where(ClassSchedule.id == ids["holiday_sched_id"])).scalar_one()
        assert sched.booked_count == 0
        assert sched.is_holiday_affected is True
        b1 = db.execute(select(Booking).where(Booking.booking_code == ids["b_in_code"])).scalar_one()
        assert b1.status == BookingStatus.CANCELLED.value
        hol_msgs = db.execute(
            select(MessageOutbox).where(MessageOutbox.message_type == MessageType.HOLIDAY_CANCELLATION.value)
        ).scalars().all()
        statuses = sorted(m.status for m in hol_msgs)
        assert statuses == [MessageStatus.PENDING_REVIEW.value, MessageStatus.SKIPPED_OPT_OUT.value]
    finally:
        db.close()

    # Duplicate holiday date blocked
    assert mgr.post("/api/v1/manager/holidays", json={
        "closure_date": ids["holiday_date"].isoformat(), "title": "Dup", "reason": "",
    }).status_code == 409


def test_outcomes_followups_offer_restrictions_and_rbac(phase5_env) -> None:
    _, ids = phase5_env
    fd = TestClient(app)
    assert fd.post("/api/v1/auth/login", json={"email": "fd5@test.local", "password": "Pass@123"}).status_code == 200

    # Front desk blocked from manager ops write endpoints
    assert fd.post("/api/v1/manager/offers", json={
        "title": "Hack", "description": "", "discount_text": "99%", "valid_from": "2026-01-01", "valid_until": "2026-12-31", "is_active": True,
    }).status_code == 403
    assert fd.post("/api/v1/manager/holidays", json={
        "closure_date": (date.today() + timedelta(days=9)).isoformat(), "title": "X", "reason": "",
    }).status_code == 403

    # Trainer blocked from follow-ups
    tr = TestClient(app)
    assert tr.post("/api/v1/auth/login", json={"email": "tr5@test.local", "password": "Pass@123"}).status_code == 200
    assert tr.get("/api/v1/followups").status_code == 403

    # not_interested requires reason
    assert fd.post("/api/v1/followups", json={
        "booking_code": ids["b_in_code"], "outcome": "not_interested", "notes": "No reason",
    }).status_code == 422

    # Expired offer rejected
    assert fd.post("/api/v1/followups", json={
        "booking_code": ids["b_in_code"], "outcome": "thinking", "notes": "Try expired",
        "offer_id": ids["expired_offer_id"],
    }).status_code == 409

    # Valid active offer succeeds & queues draft (never auto-sent!)
    fu = fd.post("/api/v1/followups", json={
        "booking_code": ids["b_in_code"],
        "outcome": "thinking",
        "notes": "Wants to check schedule",
        "next_follow_up_date": (date.today() + timedelta(days=3)).isoformat(),
        "offer_id": ids["active_offer_id"],
    })
    assert fu.status_code == 201
    fu_id = fu.json()["id"]

    draft = fd.post(f"/api/v1/followups/{fu_id}/prepare-message", json={})
    assert draft.status_code == 200
    assert draft.json()["outbox_status"] == MessageStatus.PENDING_REVIEW.value
    assert "15% off 3-month plan" in draft.json()["draft_body"]

    # Deactivate offer -> cannot be attached to new follow-up
    mgr = TestClient(app)
    assert mgr.post("/api/v1/auth/login", json={"email": "mgr5@test.local", "password": "Pass@123"}).status_code == 200
    assert mgr.patch(f"/api/v1/manager/offers/{ids['active_offer_id']}", json={"is_active": False}).status_code == 200
    assert fd.post("/api/v1/followups", json={
        "booking_code": ids["b_in_code"], "outcome": "thinking", "notes": "After deactivate",
        "offer_id": ids["active_offer_id"],
    }).status_code == 409
