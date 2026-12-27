from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Request, status
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, joinedload

from app.core.config import get_settings
from app.core.database import get_db
from app.core.deps import get_current_user
from app.core.rate_limit import get_client_ip, rate_limiter
from app.core.security import create_access_token, hash_password, verify_password
from app.models.entities import Role, RoleName, User
from app.schemas.schemas import LoginRequest, RegisterRequest, TokenResponse, UserResponse
from app.services.email_hooks import email_hooks

router = APIRouter(prefix="/auth", tags=["Authentication"])
settings = get_settings()


def _to_user_response(user: User) -> UserResponse:
    return UserResponse(
        id=user.id,
        full_name=user.full_name,
        email=user.email,
        mobile=user.mobile,
        role=user.role.name,
        is_active=user.is_active,
        trainer_id=user.trainer_profile.id if user.trainer_profile else None,
        created_at=user.created_at,
    )


@router.post("/register", response_model=TokenResponse, status_code=status.HTTP_201_CREATED)
def register(
    payload: RegisterRequest,
    request: Request,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
):
    rate_limiter.check(f"register:{get_client_ip(request)}", limit=settings.RATE_LIMIT_AUTH_PER_MINUTE)

    normalized_email = payload.email.lower().strip()
    normalized_mobile = payload.mobile.strip()

    if db.query(User.id).filter(User.email == normalized_email).first():
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An account with this email address already exists.",
        )

    if db.query(User.id).filter(User.mobile == normalized_mobile).first():
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An account with this mobile number already exists.",
        )

    visitor_role = db.query(Role).filter(Role.name == RoleName.VISITOR).first()
    if not visitor_role:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Visitor role is not initialized.",
        )

    user = User(
        full_name=payload.full_name,
        email=normalized_email,
        mobile=normalized_mobile,
        password_hash=hash_password(payload.password),
        role_id=visitor_role.id,
        is_active=True,
    )
    db.add(user)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An account with this email address or mobile number already exists.",
        )

    user = (
        db.query(User)
        .options(joinedload(User.role), joinedload(User.trainer_profile))
        .filter(User.id == user.id)
        .first()
    )
    token = create_access_token(subject=str(user.id), role=user.role.name.value)
    background_tasks.add_task(
        email_hooks.on_user_registered,
        recipient_email=user.email,
        full_name=user.full_name,
    )
    return TokenResponse(access_token=token, user=_to_user_response(user))


@router.post("/login", response_model=TokenResponse)
def login(payload: LoginRequest, request: Request, db: Session = Depends(get_db)):
    rate_limiter.check(f"login:{get_client_ip(request)}", limit=settings.RATE_LIMIT_AUTH_PER_MINUTE)

    normalized_email = payload.email.lower().strip()
    user = (
        db.query(User)
        .options(joinedload(User.role), joinedload(User.trainer_profile))
        .filter(User.email == normalized_email)
        .first()
    )
    if not user or not verify_password(payload.password, user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email address or password.",
        )
    if not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="This account has been deactivated. Please contact the club manager.",
        )

    token = create_access_token(subject=str(user.id), role=user.role.name.value)
    return TokenResponse(access_token=token, user=_to_user_response(user))


@router.get("/me", response_model=UserResponse)
def me(current_user: User = Depends(get_current_user)):
    return _to_user_response(current_user)


@router.post("/logout")
def logout():
    return {"message": "Logged out successfully."}
