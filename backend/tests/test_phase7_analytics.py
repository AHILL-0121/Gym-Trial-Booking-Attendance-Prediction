"""Phase 7 tests: Manager analytics API aggregates and RBAC enforcement."""

from fastapi.testclient import TestClient

from app.main import app


def test_analytics_requires_manager_role() -> None:
    anon = TestClient(app)
    assert anon.get("/api/v1/analytics/overview").status_code == 401

    fd = TestClient(app)
    assert fd.post("/api/v1/auth/login", json={"email": "frontdesk@apexpulse.local", "password": "FrontDesk@123"}).status_code == 200
    assert fd.get("/api/v1/analytics/overview").status_code == 403


def test_analytics_returns_all_ten_real_datasets_and_filters() -> None:
    mgr = TestClient(app)
    assert mgr.post("/api/v1/auth/login", json={"email": "manager@apexpulse.local", "password": "Manager@123"}).status_code == 200

    res = mgr.get("/api/v1/analytics/overview")
    assert res.status_code == 200
    data = res.json()
    assert data["summary"]["total_bookings"] >= 1500
    for key in (
        "bookings_by_month",
        "attendance_vs_no_show",
        "show_up_by_class",
        "conversion_by_class",
        "bookings_by_weekday",
        "bookings_by_time_of_day",
        "lead_time_analysis",
        "waitlist_demand",
        "monthly_follow_up_outcomes",
        "not_joining_reasons",
    ):
        assert key in data

    assert len(data["bookings_by_month"]) >= 6
    assert len(data["show_up_by_class"]) == 5
    assert len(data["bookings_by_weekday"]) == 7

    # Filter by class_slug
    yoga = mgr.get("/api/v1/analytics/overview?class_slug=yoga")
    assert yoga.status_code == 200
    assert yoga.json()["summary"]["total_bookings"] < data["summary"]["total_bookings"]
    assert len(yoga.json()["show_up_by_class"]) == 1
