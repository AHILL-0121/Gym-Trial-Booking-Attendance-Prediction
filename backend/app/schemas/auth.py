"""Authentication and RBAC Pydantic schemas."""

import re
from datetime import datetime
from typing import List, Optional

from pydantic import BaseModel, ConfigDict, Field, field_validator

_EMAIL_PATTERN = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


class LoginRequest(BaseModel):
    email: str = Field(min_length=5, max_length=255)
    password: str = Field(min_length=6, max_length=128)

    @field_validator("email")
    @classmethod
    def validate_email_format(cls, value: str) -> str:
        normalized = value.strip().lower()
        if not _EMAIL_PATTERN.match(normalized):
            raise ValueError("Enter a valid email address.")
        return normalized


class UserProfile(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    email: str
    full_name: str
    role: str
    is_active: bool
    trainer_id: Optional[int] = None
    last_login_at: Optional[datetime] = None


class LoginResponse(BaseModel):
    message: str
    user: UserProfile
    access_token: str
    token_type: str = "bearer"
    expires_in_minutes: int


class LogoutResponse(BaseModel):
    message: str


class AuditLogItem(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    actor_user_id: Optional[int]
    actor_role: str
    action: str
    entity_type: str
    entity_id: Optional[str]
    details: Optional[dict]
    ip_address: Optional[str]
    created_at: datetime


class DemoAccountInfo(BaseModel):
    role: str
    email: str
    full_name: str
    note: str


class AuthMetaResponse(BaseModel):
    roles: List[str]
    cookie_name: str
    demo_accounts: List[DemoAccountInfo]
