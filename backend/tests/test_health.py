"""Smoke tests for API and database health endpoints."""

from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


def test_root_endpoint() -> None:
    response = client.get("/")
    assert response.status_code == 200
    payload = response.json()
    assert payload["health"] == "/api/v1/health"
    assert payload["database_health"] == "/api/v1/health/db"


def test_api_health() -> None:
    response = client.get("/api/v1/health")
    assert response.status_code == 200
    payload = response.json()
    assert payload["status"] == "ok"
    assert payload["database_backend"] in {"sqlite", "postgresql"}


def test_database_health_returns_all_core_tables() -> None:
    response = client.get("/api/v1/health/db")
    assert response.status_code == 200
    payload = response.json()
    assert payload["status"] == "ok"
    assert payload["tables_count"] >= 17
    for expected in ("roles", "users", "trainers", "trial_classes", "class_schedules", "bookings", "waitlists", "attendance_records", "message_outbox", "follow_up_records", "active_offers", "holiday_closures", "ai_predictions", "enquiry_records", "audit_logs"):
        assert expected in payload["tables"]
