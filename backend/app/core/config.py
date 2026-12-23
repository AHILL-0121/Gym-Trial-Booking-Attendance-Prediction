"""Application settings loaded from environment variables."""

from functools import lru_cache
from typing import List

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    APP_NAME: str = "Gym Trial Booking & Attendance Prediction API"
    APP_VERSION: str = "0.1.0"
    ENVIRONMENT: str = "development"
    DEBUG: bool = True
    API_V1_PREFIX: str = "/api/v1"

    # Supports PostgreSQL (postgresql+psycopg://...) or SQLite local fallback (sqlite:///./gym_trial.db)
    DATABASE_URL: str = "sqlite:///./gym_trial.db"

    # Security / JWT
    SECRET_KEY: str = "local-dev-change-this-secret-key-before-production"
    JWT_ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 480
    COOKIE_SECURE: bool = False
    COOKIE_SAMESITE: str = "lax"

    # CORS
    CORS_ORIGINS: str = "http://localhost:3000,http://127.0.0.1:3000"

    # Business rule constants
    BOOKING_CHANGE_CUTOFF_HOURS: int = 2
    WAITLIST_OFFER_HOLD_MINUTES: int = 30
    DEFAULT_TRIAL_CAPACITY: int = 12
    TIMEZONE: str = "Asia/Kolkata"

    # Background task scheduler
    SCHEDULER_ENABLED: bool = False

    @property
    def cors_origins_list(self) -> List[str]:
        return [origin.strip() for origin in self.CORS_ORIGINS.split(",") if origin.strip()]

    @property
    def is_sqlite(self) -> bool:
        return self.DATABASE_URL.lower().startswith("sqlite")

    @property
    def database_backend(self) -> str:
        if self.is_sqlite:
            return "sqlite"
        if "postgres" in self.DATABASE_URL.lower():
            return "postgresql"
        return self.DATABASE_URL.split(":", 1)[0]


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
