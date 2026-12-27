import json
from typing import Any, Dict, Optional

from sqlalchemy.orm import Session

from app.models.entities import AuditLog, User


def record_audit_log(
    db: Session,
    *,
    actor: Optional[User],
    action: str,
    entity_type: str,
    entity_id: Optional[str | int] = None,
    details: Optional[Dict[str, Any]] = None,
) -> AuditLog:
    entry = AuditLog(
        actor_id=actor.id if actor else None,
        actor_role=actor.role.name.value if actor and actor.role else None,
        action=action,
        entity_type=entity_type,
        entity_id=str(entity_id) if entity_id is not None else None,
        details_json=json.dumps(details) if details else None,
    )
    db.add(entry)
    return entry
