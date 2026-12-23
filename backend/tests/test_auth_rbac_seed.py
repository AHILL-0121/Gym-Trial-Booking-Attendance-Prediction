"""Phase 2 tests: Synthetic seed integrity, Argon2id/JWT auth, RBAC, trainer isolation & audit logs."""

from datetime import date

from fastapi.testclient import TestClient
from sqlalchemy import func, select

from app.api.deps import AUTH_COOKIE_NAME
from app.db.session import SessionLocal
from app.main import app
from app.models.entities import (
    ActiveOffer,
    Attendance,
    AuditLog,
    Booking,
    ClassSchedule,
    EnquiryRecord,
    FollowUpRecord,
    Role,
    Trainer,
    TrialClass,
)
from app.models.enums import BookingStatus, FollowUpOutcome


def _login(client: TestClient, email: str, password: str):
    return client.post("/api/v1/auth/login", json={"email": email, "password": password})


def test_synthetic_seed_minimums_and_invariants() -> None:
    db = SessionLocal()
    try:
        roles = set(db.execute(select(Role.name)).scalars().all())
        assert roles == {"visitor", "front_desk", "trainer", "manager"}
        assert int(db.execute(select(func.count(TrialClass.id))).scalar_one()) == 5
        assert int(db.execute(select(func.count(Trainer.id))).scalar_one()) == 5
        assert int(db.execute(select(func.count(Booking.id))).scalar_one()) >= 1500
        assert int(db.execute(select(func.count(Attendance.id))).scalar_one()) >= 1000
        assert int(db.execute(select(func.count(EnquiryRecord.id))).scalar_one()) >= 200
        assert int(db.execute(select(func.count(FollowUpRecord.id))).scalar_one()) >= 150
        assert int(db.execute(select(func.count(ActiveOffer.id)).where(ActiveOffer.is_active.is_(True))).scalar_one()) >= 1

        # Verify all three outcome types exist
        outcomes = set(
            db.execute(select(Booking.outcome).where(Booking.outcome.is_not(None))).scalars().all()
        )
        assert {
            FollowUpOutcome.JOINED.value,
            FollowUpOutcome.THINKING.value,
            FollowUpOutcome.NOT_INTERESTED.value,
        }.issubset(outcomes)

        # Verify zero overbooked slots
        overbooked = int(
            db.execute(
                select(func.count(ClassSchedule.id)).where(
                    ClassSchedule.booked_count > ClassSchedule.max_capacity
                )
            ).scalar_one()
        )
        assert overbooked == 0

        # Verify no mobile number holds two upcoming confirmed trial bookings
        today = date.today()
        dup_upcoming = db.execute(
            select(Booking.mobile_number, func.count(Booking.id))
            .join(ClassSchedule, Booking.schedule_id == ClassSchedule.id)
            .where(
                ClassSchedule.session_date >= today,
                Booking.status == BookingStatus.CONFIRMED.value,
            )
            .group_by(Booking.mobile_number)
            .having(func.count(Booking.id) > 1)
        ).all()
        assert dup_upcoming == []
    finally:
        db.close()


def test_login_cookie_me_and_logout() -> None:
    client = TestClient(app)
    resp = _login(client, "manager@apexpulse.local", "Manager@123")
    assert resp.status_code == 200
    body = resp.json()
    assert "password_hash" not in str(body)
    assert body["user"]["role"] == "manager"
    assert AUTH_COOKIE_NAME in resp.cookies

    me = client.get("/api/v1/auth/me")
    assert me.status_code == 200
    assert me.json()["email"] == "manager@apexpulse.local"

    logout = client.post("/api/v1/auth/logout")
    assert logout.status_code == 200

    after_logout = client.get("/api/v1/auth/me")
    assert after_logout.status_code == 401


def test_invalid_login_and_tampered_token_rejected_and_audited() -> None:
    client = TestClient(app)
    bad = _login(client, "manager@apexpulse.local", "WrongPassword!")
    assert bad.status_code == 401

    tampered = client.get(
        "/api/v1/auth/me",
        headers={"Authorization": "Bearer not.a.valid.jwt"},
    )
    assert tampered.status_code == 401

    db = SessionLocal()
    try:
        failed_log = db.execute(
            select(AuditLog)
            .where(AuditLog.action == "auth.login_failed")
            .order_by(AuditLog.id.desc())
            .limit(1)
        ).scalar_one_or_none()
        assert failed_log is not None
    finally:
        db.close()


def test_unauthenticated_dashboards_require_login() -> None:
    client = TestClient(app)
    for path in (
        "/api/v1/dashboard/front-desk",
        "/api/v1/dashboard/trainer",
        "/api/v1/dashboard/manager",
        "/api/v1/auth/audit-logs",
    ):
        assert client.get(path).status_code == 401


def test_rbac_matrix_and_trainer_isolation() -> None:
    # Front desk checks
    fd_client = TestClient(app)
    assert _login(fd_client, "frontdesk@apexpulse.local", "FrontDesk@123").status_code == 200
    assert fd_client.get("/api/v1/dashboard/front-desk").status_code == 200
    assert fd_client.get("/api/v1/dashboard/manager").status_code == 403
    assert fd_client.get("/api/v1/dashboard/trainer").status_code == 403
    assert fd_client.get("/api/v1/auth/audit-logs").status_code == 403

    # Trainer checks (Arjun = Strength Training)
    tr_client = TestClient(app)
    login_tr = _login(tr_client, "arjun.trainer@apexpulse.local", "Trainer@123")
    assert login_tr.status_code == 200
    arjun_trainer_id = login_tr.json()["user"]["trainer_id"]
    assert arjun_trainer_id is not None

    own = tr_client.get("/api/v1/dashboard/trainer")
    assert own.status_code == 200
    own_data = own.json()
    assert own_data["scoped_trainer"]["id"] == arjun_trainer_id
    for cls in own_data["upcoming_classes"]:
        assert cls["trainer_name"] == "Arjun Krishnan"

    # Attempt to read another trainer's schedule must be denied
    other_id = arjun_trainer_id + 1
    assert tr_client.get(f"/api/v1/dashboard/trainer?trainer_id={other_id}").status_code == 403
    assert tr_client.get("/api/v1/dashboard/front-desk").status_code == 403
    assert tr_client.get("/api/v1/dashboard/manager").status_code == 403

    # Manager checks
    mgr_client = TestClient(app)
    assert _login(mgr_client, "manager@apexpulse.local", "Manager@123").status_code == 200
    assert mgr_client.get("/api/v1/dashboard/front-desk").status_code == 200
    assert mgr_client.get("/api/v1/dashboard/trainer").status_code == 200
    mgr_data = mgr_client.get("/api/v1/dashboard/manager").json()
    assert mgr_data["kpis"]["total_bookings"] >= 1500
    assert mgr_client.get("/api/v1/auth/audit-logs").status_code == 200

    # Confirm forbidden access was logged to audit_logs
    db = SessionLocal()
    try:
        forbidden = db.execute(
            select(AuditLog).where(AuditLog.action == "auth.forbidden_access").limit(1)
        ).scalar_one_or_none()
        assert forbidden is not None
    finally:
        db.close()
