"""Audit logging service for recording security-critical and domain actions."""

from typing import Any, Dict, Optional

from fastapi import Request
from sqlalchemy.orm import Session

from app.models.entities import AuditLog, User


def extract_client_ip(request: Optional[Request]) -> Optional[str]:
    if request is None:
        return None
    forwarded = request.headers.get("x-forwarded-for")
    if forwarded:
        return forwarded.split(",", 1)[0].strip()[:64]
    if request.client:
        return str(request.client.host)[:64]
    return None


def log_audit_event(
    db: Session,
    *,
    action: str,
    entity_type: str,
    entity_id: Optional[str] = None,
    actor: Optional[User] = None,
    actor_role: Optional[str] = None,
    details: Optional[Dict[str, Any]] = None,
    request: Optional[Request] = None,
    commit: bool = True,
) -> AuditLog:
    resolved_role = actor_role
    if resolved_role is None:
        if actor is not None and actor.role is not None:
            resolved_role = actor.role.name
        else:
            resolved_role = "anonymous"

    entry = AuditLog(
        actor_user_id=actor.id if actor is not None else None,
        actor_role=resolved_role,
        action=action,
        entity_type=entity_type,
        entity_id=str(entity_id) if entity_id is not None else None,
        details=details or {},
        ip_address=extract_client_ip(request),
    )
    db.add(entry)
    if commit:
        db.commit()
        db.refresh(entry)
    else:
        db.flush()
    return entry
