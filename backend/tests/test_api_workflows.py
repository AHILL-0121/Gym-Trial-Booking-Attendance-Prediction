from datetime import date, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.core.database import Base, get_db
from app.core.rate_limit import rate_limiter
from app.main import app
from app.seed import seed_database


@pytest.fixture()
def client(tmp_path, monkeypatch):
    # Prevent unit tests from sending real external SMTP emails
    from app.services.email_service import EmailSendResult, email_service

    monkeypatch.setattr(
        email_service,
        "send_email",
        lambda **kwargs: EmailSendResult(sent=True, status="mocked"),
    )

    db_path = tmp_path / "test_monolith.db"
    test_engine = create_engine(
        f"sqlite:///{db_path}",
        connect_args={"check_same_thread": False},
        future=True,
    )
    TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=test_engine, future=True)

    Base.metadata.create_all(bind=test_engine)
    db = TestingSessionLocal()
    seed_database(db)
    db.close()

    def override_get_db():
        session = TestingSessionLocal()
        try:
            yield session
        finally:
            session.close()

    app.dependency_overrides[get_db] = override_get_db
    rate_limiter.reset()

    with TestClient(app) as test_client:
        yield test_client

    app.dependency_overrides.clear()
    Base.metadata.drop_all(bind=test_engine)


def _auth_header(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def _login(client: TestClient, email: str, password: str) -> str:
    res = client.post("/api/v1/auth/login", json={"email": email, "password": password})
    assert res.status_code == 200, res.text
    return res.json()["access_token"]


def _register_visitor(
    client: TestClient,
    *,
    full_name: str = "Jordan Ellis",
    email: str = "jordan@example.com",
    mobile: str = "+15551234567",
    password: str = "StrongPass123!",
):
    return client.post(
        "/api/v1/auth/register",
        json={
            "full_name": full_name,
            "email": email,
            "mobile": mobile,
            "password": password,
            "confirm_password": password,
        },
    )


def test_registration_and_duplicate_prevention(client: TestClient):
    res1 = _register_visitor(client, email="JORDAN@Example.com", mobile="+15551234567")
    assert res1.status_code == 201
    assert res1.json()["user"]["email"] == "jordan@example.com"
    assert res1.json()["user"]["role"] == "VISITOR"

    # Duplicate email with different name & case
    res_dup_email = _register_visitor(
        client,
        full_name="Other Person",
        email="jordan@example.com",
        mobile="+15559998888",
    )
    assert res_dup_email.status_code == 409
    assert "email" in res_dup_email.json()["detail"].lower()

    # Duplicate mobile with different name & email
    res_dup_mobile = _register_visitor(
        client,
        full_name="Another Person",
        email="other@example.com",
        mobile="+15551234567",
    )
    assert res_dup_mobile.status_code == 409
    assert "mobile" in res_dup_mobile.json()["detail"].lower()


def test_empty_schedules_no_fake_data(client: TestClient):
    res = client.get("/api/v1/schedules")
    assert res.status_code == 200
    assert res.json() == []


def test_full_booking_approval_attendance_and_cancellation_workflow(client: TestClient):
    manager_token = _login(client, "manager@monolithclub.com", "Manager@2026!")
    marcus_token = _login(client, "marcus@monolithclub.com", "Trainer@2026!")
    aria_token = _login(client, "aria@monolithclub.com", "Trainer@2026!")

    # Register two visitors
    v1_res = _register_visitor(client, email="alice@example.com", mobile="+15552220001")
    v1_token = v1_res.json()["access_token"]
    v2_res = _register_visitor(
        client, full_name="Sam Lee", email="sam@example.com", mobile="+15552220002"
    )
    v2_token = v2_res.json()["access_token"]

    # RBAC: visitor cannot access manager/trainer endpoints
    assert client.get("/api/v1/manager/overview", headers=_auth_header(v1_token)).status_code == 403
    assert client.get("/api/v1/trainer/schedules", headers=_auth_header(v1_token)).status_code == 403

    # Manager creates a real future schedule for Marcus (capacity = 1)
    classes = client.get("/api/v1/manager/classes", headers=_auth_header(manager_token)).json()
    trainers = client.get("/api/v1/manager/trainers", headers=_auth_header(manager_token)).json()
    assert len(classes) >= 6
    assert len(trainers) == 2
    marcus_id = next(t["id"] for t in trainers if t["full_name"] == "Marcus Thorne")

    future_date = (date.today() + timedelta(days=3)).isoformat()
    sched_res = client.post(
        "/api/v1/manager/schedules",
        headers=_auth_header(manager_token),
        json={
            "class_id": classes[0]["id"],
            "trainer_id": marcus_id,
            "schedule_date": future_date,
            "start_time": "10:00",
            "end_time": "11:00",
            "room": "Studio A",
            "capacity": 1,
            "is_active": True,
        },
    )
    assert sched_res.status_code == 201, sched_res.text
    schedule_id = sched_res.json()["id"]

    # Prevent overlapping trainer assignment
    overlap_res = client.post(
        "/api/v1/manager/schedules",
        headers=_auth_header(manager_token),
        json={
            "class_id": classes[1]["id"],
            "trainer_id": marcus_id,
            "schedule_date": future_date,
            "start_time": "10:30",
            "end_time": "11:30",
            "room": "Studio B",
            "capacity": 5,
            "is_active": True,
        },
    )
    assert overlap_res.status_code == 409

    # Visitor 1 submits trial booking -> PENDING + unique booking code
    b1_res = client.post(
        "/api/v1/bookings",
        headers=_auth_header(v1_token),
        json={"schedule_id": schedule_id},
    )
    assert b1_res.status_code == 201, b1_res.text
    b1 = b1_res.json()
    assert b1["status"] == "PENDING"
    assert b1["booking_code"].startswith("GYM-")

    # Visitor 2 cannot overbook full class (capacity = 1)
    b2_full = client.post(
        "/api/v1/bookings",
        headers=_auth_header(v2_token),
        json={"schedule_id": schedule_id},
    )
    assert b2_full.status_code == 409

    # Public privacy-safe booking status lookup (PENDING)
    status_pending = client.get(f"/api/v1/bookings/status/{b1['booking_code']}")
    assert status_pending.status_code == 200
    status_json = status_pending.json()
    assert status_json["status"] == "PENDING"
    assert "email" not in status_json
    assert "mobile" not in status_json
    assert "visitor_name" not in status_json

    # Manager approves booking -> APPROVED + visitor notification
    approve_res = client.post(
        f"/api/v1/manager/bookings/{b1['id']}/approve",
        headers=_auth_header(manager_token),
        json={"note": "Welcome to MONOLITH."},
    )
    assert approve_res.status_code == 200
    assert approve_res.json()["status"] == "APPROVED"

    # Cannot approve/reject a second time
    conflict_res = client.post(
        f"/api/v1/manager/bookings/{b1['id']}/reject",
        headers=_auth_header(manager_token),
        json={},
    )
    assert conflict_res.status_code == 409

    # Visitor receives in-app notification
    notifs = client.get("/api/v1/notifications", headers=_auth_header(v1_token)).json()
    assert notifs["unread_count"] >= 2
    assert any(n["event_type"] == "BOOKING_APPROVED" for n in notifs["items"])

    # Other trainer (Aria) cannot view or mark attendance on Marcus's class
    assert (
        client.get(f"/api/v1/trainer/schedules/{schedule_id}", headers=_auth_header(aria_token)).status_code
        == 403
    )

    # Assigned trainer (Marcus) marks attendance PRESENT
    att_res = client.post(
        f"/api/v1/trainer/schedules/{schedule_id}/attendance",
        headers=_auth_header(marcus_token),
        json={"booking_id": b1["id"], "status": "PRESENT"},
    )
    assert att_res.status_code == 200
    assert att_res.json()["present_count"] == 1

    # Manager sees attendance count
    overview = client.get("/api/v1/manager/overview", headers=_auth_header(manager_token)).json()
    assert overview["total_present"] == 1
    assert overview["approved_bookings"] == 1

    # Visitor cancels booking -> releases capacity so Visitor 2 can book
    cancel_res = client.post(
        f"/api/v1/bookings/{b1['id']}/cancel",
        headers=_auth_header(v1_token),
        json={"reason": "Travel"},
    )
    assert cancel_res.status_code == 200
    assert cancel_res.json()["status"] == "CANCELLED"

    # Status lookup reflects CANCELLED
    status_cancelled = client.get(f"/api/v1/bookings/status/{b1['booking_code']}").json()
    assert status_cancelled["status"] == "CANCELLED"

    # Seat released -> Visitor 2 can now book
    b2_res = client.post(
        "/api/v1/bookings",
        headers=_auth_header(v2_token),
        json={"schedule_id": schedule_id},
    )
    assert b2_res.status_code == 201
    b2 = b2_res.json()

    # Manager rejects Visitor 2 -> seat released again
    rej_res = client.post(
        f"/api/v1/manager/bookings/{b2['id']}/reject",
        headers=_auth_header(manager_token),
        json={},
    )
    assert rej_res.status_code == 200
    assert rej_res.json()["status"] == "REJECTED"


def test_chatbot_honestly_reports_unavailable(client: TestClient, monkeypatch):
    from app.core.config import get_settings

    settings = get_settings()
    monkeypatch.setattr(settings, "GROQ_API_KEY", "")

    status_res = client.get("/api/v1/chatbot/status")
    assert status_res.status_code == 200
    assert status_res.json()["available"] is False
    assert "unavailable" in status_res.json()["message"].lower()

    msg_res = client.post("/api/v1/chatbot/message", json={"message": "What classes do you have?"})
    assert msg_res.status_code == 200
    assert msg_res.json()["available"] is False


def test_email_templates_render_all_five_events():
    from app.services.email_templates import (
        render_booking_approved_email,
        render_booking_cancelled_email,
        render_booking_rejected_email,
        render_booking_submitted_email,
        render_welcome_email,
    )

    s1, h1, t1 = render_welcome_email(full_name="Jordan Ellis", frontend_url="http://localhost:3000")
    assert "Welcome" in s1 and "MONOLITH" in h1 and "Jordan Ellis" in t1

    s2, h2, _ = render_booking_submitted_email(
        full_name="Jordan Ellis",
        booking_code="GYM-TEST01",
        class_name="Yoga",
        schedule_date="2026-12-30",
        time_range="10:00 - 11:00",
        room="Studio A",
        frontend_url="http://localhost:3000",
    )
    assert "GYM-TEST01" in s2 and "PENDING" in h2

    s3, h3, _ = render_booking_approved_email(
        full_name="Jordan Ellis",
        booking_code="GYM-TEST01",
        class_name="Yoga",
        trainer_name="Aria Sato",
        schedule_date="2026-12-30",
        time_range="10:00 - 11:00",
        room="Studio A",
        note="See you soon",
        frontend_url="http://localhost:3000",
    )
    assert "Approved" in s3 and "Aria Sato" in h3

    s4, h4, _ = render_booking_rejected_email(
        full_name="Jordan Ellis",
        booking_code="GYM-TEST01",
        class_name="Yoga",
        schedule_date="2026-12-30",
        time_range="10:00 - 11:00",
        note="Session full",
        frontend_url="http://localhost:3000",
    )
    assert "REJECTED" in h4 and "Session full" in h4

    s5, h5, _ = render_booking_cancelled_email(
        full_name="Jordan Ellis",
        booking_code="GYM-TEST01",
        class_name="Yoga",
        schedule_date="2026-12-30",
        time_range="10:00 - 11:00",
        reason="Schedule conflict",
        frontend_url="http://localhost:3000",
    )
    assert "Cancelled" in s5 and "Schedule conflict" in h5


def test_schedule_validation_and_upcoming_sessions_filtering(client: TestClient):
    manager_token = _login(client, "manager@monolithclub.com", "Manager@2026!")
    classes = client.get("/api/v1/manager/classes", headers=_auth_header(manager_token)).json()
    trainers = client.get("/api/v1/manager/trainers", headers=_auth_header(manager_token)).json()
    class_id = classes[0]["id"]
    trainer_id = trainers[0]["id"]

    # Past date rejected with informative 400 error message
    yesterday = (date.today() - timedelta(days=1)).isoformat()
    past_res = client.post(
        "/api/v1/manager/schedules",
        headers=_auth_header(manager_token),
        json={
            "class_id": class_id,
            "trainer_id": trainer_id,
            "schedule_date": yesterday,
            "start_time": "09:00",
            "end_time": "10:00",
            "room": "Main Studio",
            "capacity": 10,
            "is_active": True,
        },
    )
    assert past_res.status_code == 400
    assert "past" in past_res.json()["detail"].lower()
    assert yesterday in past_res.json()["detail"]

    # Invalid time range rejected with clear 422 message
    future_date = (date.today() + timedelta(days=2)).isoformat()
    bad_time_res = client.post(
        "/api/v1/manager/schedules",
        headers=_auth_header(manager_token),
        json={
            "class_id": class_id,
            "trainer_id": trainer_id,
            "schedule_date": future_date,
            "start_time": "14:00",
            "end_time": "13:00",
            "room": "Main Studio",
            "capacity": 10,
            "is_active": True,
        },
    )
    assert bad_time_res.status_code == 422
    assert "end time" in bad_time_res.json()["detail"].lower()

    # Non-positive capacity rejected
    bad_cap_res = client.post(
        "/api/v1/manager/schedules",
        headers=_auth_header(manager_token),
        json={
            "class_id": class_id,
            "trainer_id": trainer_id,
            "schedule_date": future_date,
            "start_time": "14:00",
            "end_time": "15:00",
            "room": "Main Studio",
            "capacity": 0,
            "is_active": True,
        },
    )
    assert bad_cap_res.status_code == 422

    # Valid future schedule appears in both manager list and visitor Upcoming Sessions
    ok_res = client.post(
        "/api/v1/manager/schedules",
        headers=_auth_header(manager_token),
        json={
            "class_id": class_id,
            "trainer_id": trainer_id,
            "schedule_date": future_date,
            "start_time": "14:00",
            "end_time": "15:00",
            "room": "Main Studio",
            "capacity": 8,
            "is_active": True,
        },
    )
    assert ok_res.status_code == 201, ok_res.text
    sched_id = ok_res.json()["id"]

    upcoming = client.get("/api/v1/schedules").json()
    assert any(s["id"] == sched_id for s in upcoming)

    # Deactivated schedule disappears from Upcoming Sessions
    del_res = client.delete(f"/api/v1/manager/schedules/{sched_id}", headers=_auth_header(manager_token))
    assert del_res.status_code == 200
    upcoming_after = client.get("/api/v1/schedules").json()
    assert not any(s["id"] == sched_id for s in upcoming_after)
