"""Health check and database connectivity diagnostic endpoints."""

import time
from datetime import datetime, timezone
from typing import Dict, List

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import inspect, text
from sqlalchemy.orm import Session

from app.core.config import settings
from app.db.session import get_db
from app.schemas.health import ApiHealthResponse, DatabaseHealthResponse

router = APIRouter(prefix="/health", tags=["Health"])

# Whitelist of tables to report row counts for (prevents any dynamic SQL interpolation risk).
_ALLOWED_COUNT_TABLES = [
    "roles",
    "users",
    "trainers",
    "trial_classes",
    "weekly_schedule_templates",
    "class_schedules",
    "bookings",
    "booking_history",
    "waitlists",
    "attendance_records",
    "message_outbox",
    "active_offers",
    "follow_up_records",
    "holiday_closures",
    "ai_predictions",
    "enquiry_records",
    "audit_logs",
]


@router.get("", response_model=ApiHealthResponse, summary="API liveness check")
def api_health() -> ApiHealthResponse:
    return ApiHealthResponse(
        status="ok",
        service=settings.APP_NAME,
        version=settings.APP_VERSION,
        environment=settings.ENVIRONMENT,
        database_backend=settings.database_backend,
        timestamp=datetime.now(timezone.utc),
    )


@router.get("/db", response_model=DatabaseHealthResponse, summary="Database connectivity & schema check")
def database_health(db: Session = Depends(get_db)) -> DatabaseHealthResponse:
    started = time.perf_counter()
    try:
        db.execute(text("SELECT 1"))
        inspector = inspect(db.bind)
        existing_tables: List[str] = sorted(inspector.get_table_names())
        existing_set = set(existing_tables)

        row_counts: Dict[str, int] = {}
        for table_name in _ALLOWED_COUNT_TABLES:
            if table_name in existing_set:
                count_val = db.execute(text(f'SELECT COUNT(*) FROM "{table_name}"')).scalar_one()
                row_counts[table_name] = int(count_val)

        latency_ms = round((time.perf_counter() - started) * 1000, 2)
        return DatabaseHealthResponse(
            status="ok",
            database_backend=settings.database_backend,
            latency_ms=latency_ms,
            tables_count=len([t for t in existing_tables if t != "alembic_version"]),
            tables=existing_tables,
            row_counts=row_counts,
            checked_at=datetime.now(timezone.utc),
        )
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=f"Database connectivity check failed: {type(exc).__name__}",
        ) from exc
