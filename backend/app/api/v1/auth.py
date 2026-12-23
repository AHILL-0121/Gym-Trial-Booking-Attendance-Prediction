"""Authentication routes: login, logout, current session, and RBAC audit logs."""

from datetime import datetime, timezone
from typing import List

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response, status
from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from app.api.deps import (
    AUTH_COOKIE_NAME,
    get_current_user,
    get_optional_current_user,
    require_roles,
    user_to_profile_dict,
)
from app.core.config import settings
from app.core.security import create_access_token, verify_password
from app.db.session import get_db
from app.models.entities import AuditLog, Role, User
from app.models.enums import RoleName
from app.schemas.auth import (
    AuditLogItem,
    AuthMetaResponse,
    DemoAccountInfo,
    LoginRequest,
    LoginResponse,
    LogoutResponse,
    UserProfile,
)
from app.services.audit import log_audit_event

router = APIRouter(prefix="/auth", tags=["Authentication & RBAC"])


@router.get("/meta", response_model=AuthMetaResponse, summary="List supported roles and local demo accounts")
def auth_meta(db: Session = Depends(get_db)) -> AuthMetaResponse:
    roles = list(db.execute(select(Role.name).order_by(Role.id)).scalars().all())
    demo_accounts = (
        [
            DemoAccountInfo(
                role=RoleName.MANAGER.value,
                email="manager@apexpulse.local",
                full_name="Priya Ramanathan",
                note="Full timetable, trainer, holiday, offer & analytics access",
            ),
            DemoAccountInfo(
                role=RoleName.FRONT_DESK.value,
                email="frontdesk@apexpulse.local",
                full_name="Karthik Subramanian",
                note="Bookings, check-ins, waitlists, outbox & follow-ups",
            ),
            DemoAccountInfo(
                role=RoleName.TRAINER.value,
                email="arjun.trainer@apexpulse.local",
                full_name="Arjun Krishnan",
                note="Strength Training classes & own attendance only",
            ),
            DemoAccountInfo(
                role=RoleName.TRAINER.value,
                email="meera.trainer@apexpulse.local",
                full_name="Meera Sundaram",
                note="Yoga classes & own attendance only",
            ),
        ]
        if settings.ENVIRONMENT == "development"
        else []
    )
    return AuthMetaResponse(
        roles=roles,
        cookie_name=AUTH_COOKIE_NAME,
        demo_accounts=demo_accounts,
    )


@router.post("/login", response_model=LoginResponse, summary="Sign in and issue HttpOnly JWT session cookie")
def login(
    payload: LoginRequest,
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
) -> LoginResponse:
    normalized_email = payload.email.strip().lower()
    user = db.execute(
        select(User)
        .options(joinedload(User.role), joinedload(User.trainer_profile))
        .where(User.email == normalized_email)
    ).scalar_one_or_none()

    if user is None or not verify_password(payload.password, user.password_hash):
        log_audit_event(
            db,
            action="auth.login_failed",
            entity_type="user",
            entity_id=str(user.id) if user else None,
            actor_role="anonymous",
            details={"email": normalized_email, "reason": "invalid_credentials"},
            request=request,
        )
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password.",
        )

    if not user.is_active:
        log_audit_event(
            db,
            action="auth.login_failed",
            entity_type="user",
            entity_id=str(user.id),
            actor=user,
            details={"email": normalized_email, "reason": "inactive_account"},
            request=request,
        )
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="This account is inactive. Contact the gym manager.",
        )

    user.last_login_at = datetime.now(timezone.utc)
    db.flush()

    token = create_access_token(
        subject=str(user.id),
        role=user.role.name,
        extra_claims={
            "email": user.email,
            "trainer_id": user.trainer_profile.id if user.trainer_profile else None,
        },
    )

    log_audit_event(
        db,
        action="auth.login_success",
        entity_type="user",
        entity_id=str(user.id),
        actor=user,
        details={"email": user.email, "role": user.role.name},
        request=request,
        commit=True,
    )

    response.set_cookie(
        key=AUTH_COOKIE_NAME,
        value=token,
        max_age=settings.ACCESS_TOKEN_EXPIRE_MINUTES * 60,
        httponly=True,
        secure=settings.COOKIE_SECURE,
        samesite=settings.COOKIE_SAMESITE,
        path="/",
    )

    return LoginResponse(
        message="Signed in successfully.",
        user=UserProfile(**user_to_profile_dict(user)),
        access_token=token,
        expires_in_minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES,
    )


@router.post("/logout", response_model=LogoutResponse, summary="Clear session cookie and audit logout")
def logout(
    request: Request,
    response: Response,
    current_user: User | None = Depends(get_optional_current_user),
    db: Session = Depends(get_db),
) -> LogoutResponse:
    if current_user is not None:
        log_audit_event(
            db,
            action="auth.logout",
            entity_type="user",
            entity_id=str(current_user.id),
            actor=current_user,
            details={"email": current_user.email},
            request=request,
        )
    response.delete_cookie(key=AUTH_COOKIE_NAME, path="/")
    return LogoutResponse(message="Signed out successfully.")


@router.get("/me", response_model=UserProfile, summary="Return currently authenticated user profile")
def get_me(current_user: User = Depends(get_current_user)) -> UserProfile:
    return UserProfile(**user_to_profile_dict(current_user))


@router.get(
    "/audit-logs",
    response_model=List[AuditLogItem],
    summary="List recent security and system audit logs (Manager only)",
)
def list_audit_logs(
    limit: int = Query(default=50, ge=1, le=200),
    _manager: User = Depends(require_roles(RoleName.MANAGER)),
    db: Session = Depends(get_db),
) -> List[AuditLogItem]:
    logs = db.execute(
        select(AuditLog).order_by(AuditLog.created_at.desc(), AuditLog.id.desc()).limit(limit)
    ).scalars().all()
    return [AuditLogItem.model_validate(item) for item in logs]
