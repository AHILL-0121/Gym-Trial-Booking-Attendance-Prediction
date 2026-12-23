"""Background job status and manual trigger endpoints (Manager only)."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.api.deps import require_roles
from app.db.session import get_db
from app.models.entities import User
from app.models.enums import RoleName
from app.services.audit import log_audit_event
from app.services.jobs import JOB_DEFINITIONS, execute_tracked_job, get_jobs_snapshot
from app.tasks.scheduler import is_scheduler_running

router = APIRouter(prefix="/jobs", tags=["Background Jobs"])


@router.get("/status", summary="Inspect APScheduler status and background job history (Manager only)")
def jobs_status(_manager: User = Depends(require_roles(RoleName.MANAGER))) -> dict:
    return get_jobs_snapshot(is_scheduler_running())


@router.post("/{job_name}/run", summary="Manually trigger a background job (Manager only)")
def run_job_now(
    job_name: str,
    manager: User = Depends(require_roles(RoleName.MANAGER)),
    db: Session = Depends(get_db),
) -> dict:
    if job_name not in JOB_DEFINITIONS:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Unknown job '{job_name}'. Available: {', '.join(JOB_DEFINITIONS.keys())}",
        )
    state = execute_tracked_job(job_name, db)
    log_audit_event(
        db,
        action="scheduler.manual_run",
        entity_type="system_job",
        entity_id=job_name,
        actor=manager,
        details={"result": state.get("last_result")},
    )
    return {"message": f"Job '{state['label']}' completed.", "job": state}
