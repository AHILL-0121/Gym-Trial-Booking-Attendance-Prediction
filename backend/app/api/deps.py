"""Authentication & Role-Based Access Control (RBAC) FastAPI dependencies."""

from typing import Callable, Optional, Sequence

import jwt
from fastapi import Depends, HTTPException, Request, status
from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from app.core.security import decode_access_token
from app.db.session import get_db
from app.models.entities import User
from app.models.enums import RoleName
from app.services.audit import log_audit_event

AUTH_COOKIE_NAME = "apex_access_token"


def _extract_token(request: Request) -> Optional[str]:
    auth_header = request.headers.get("authorization")
    if auth_header and auth_header.lower().startswith("bearer "):
        token = auth_header.split(" ", 1)[1].strip()
        if token:
            return token
    cookie_token = request.cookies.get(AUTH_COOKIE_NAME)
    if cookie_token:
        return cookie_token.strip()
    return None


def get_optional_current_user(
    request: Request,
    db: Session = Depends(get_db),
) -> Optional[User]:
    token = _extract_token(request)
    if not token:
        return None
    try:
        payload = decode_access_token(token)
        user_id = int(payload.get("sub", ""))
    except (jwt.PyJWTError, ValueError, TypeError):
        return None
    user = db.execute(
        select(User)
        .options(joinedload(User.role), joinedload(User.trainer_profile))
        .where(User.id == user_id, User.is_active.is_(True))
    ).scalar_one_or_none()
    return user


def get_current_user(
    request: Request,
    db: Session = Depends(get_db),
) -> User:
    token = _extract_token(request)
    if not token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication required. Please sign in.",
        )
    try:
        payload = decode_access_token(token)
        user_id = int(payload.get("sub", ""))
    except jwt.ExpiredSignatureError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Session expired. Please sign in again.",
        ) from exc
    except (jwt.PyJWTError, ValueError, TypeError) as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid authentication token.",
        ) from exc

    user = db.execute(
        select(User)
        .options(joinedload(User.role), joinedload(User.trainer_profile))
        .where(User.id == user_id)
    ).scalar_one_or_none()

    if user is None or not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="User account not found or inactive.",
        )
    return user


def require_roles(*allowed_roles: RoleName) -> Callable[[Request, User, Session], User]:
    allowed_values: Sequence[str] = tuple(r.value for r in allowed_roles)

    def _dependency(
        request: Request,
        current_user: User = Depends(get_current_user),
        db: Session = Depends(get_db),
    ) -> User:
        user_role = current_user.role.name if current_user.role else ""
        if user_role not in allowed_values:
            log_audit_event(
                db,
                action="auth.forbidden_access",
                entity_type="endpoint",
                entity_id=request.url.path,
                actor=current_user,
                details={
                    "method": request.method,
                    "required_roles": list(allowed_values),
                    "user_role": user_role,
                },
                request=request,
            )
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="You do not have permission to access this resource.",
            )
        return current_user

    return _dependency


def user_to_profile_dict(user: User) -> dict:
    return {
        "id": user.id,
        "email": user.email,
        "full_name": user.full_name,
        "role": user.role.name if user.role else RoleName.VISITOR.value,
        "is_active": user.is_active,
        "trainer_id": user.trainer_profile.id if user.trainer_profile else None,
        "last_login_at": user.last_login_at,
    }
