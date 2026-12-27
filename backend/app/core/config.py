from functools import lru_cache
from pathlib import Path
from typing import List

from pydantic_settings import BaseSettings, PydanticBaseSettingsSource, SettingsConfigDict

_BACKEND_DIR = Path(__file__).resolve().parents[2]
_ENV_FILE = _BACKEND_DIR / ".env"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=str(_ENV_FILE),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    APP_NAME: str = "MONOLITH Athletic API"
    API_V1_PREFIX: str = "/api/v1"

    DATABASE_URL: str = "sqlite:///./monolith_gym.db"

    # Dev fallback; MUST be overridden via .env in production
    JWT_SECRET_KEY: str = "monolith-local-dev-secret-change-me-before-production-64bytes"
    JWT_ALGORITHM: str = "HS256"
    JWT_ACCESS_TOKEN_EXPIRE_MINUTES: int = 120

    CORS_ORIGINS: str = "http://localhost:3000,http://127.0.0.1:3000"
    FRONTEND_URL: str = "http://localhost:3000"
    RATE_LIMIT_SEARCH_PER_MINUTE: int = 20
    RATE_LIMIT_AUTH_PER_MINUTE: int = 25

    SEED_DEMO_ACCOUNTS: bool = True

    # Groq AI (server-side only)
    GROQ_API_KEY: str = ""
    GROQ_MODEL: str = "openai/gpt-oss-120b"

    # Brevo SMTP (server-side only)
    BREVO_SMTP_HOST: str = "smtp-relay.brevo.com"
    BREVO_SMTP_PORT: int = 587
    BREVO_SMTP_LOGIN: str = ""
    BREVO_SMTP_KEY: str = ""
    BREVO_SENDER_EMAIL: str = ""
    BREVO_SENDER_NAME: str = "Gym Booking"
    EMAIL_ENABLED: bool = True

    @classmethod
    def settings_customise_sources(
        cls,
        settings_cls: type[BaseSettings],
        init_settings: PydanticBaseSettingsSource,
        env_settings: PydanticBaseSettingsSource,
        dotenv_settings: PydanticBaseSettingsSource,
        file_secret_settings: PydanticBaseSettingsSource,
    ) -> tuple[PydanticBaseSettingsSource, ...]:
        # Prefer project backend/.env over stale machine-level OS environment variables
        return (init_settings, dotenv_settings, env_settings, file_secret_settings)

    @property
    def cors_origin_list(self) -> List[str]:
        return [origin.strip() for origin in self.CORS_ORIGINS.split(",") if origin.strip()]

    @property
    def is_groq_configured(self) -> bool:
        return bool(self.GROQ_API_KEY and self.GROQ_API_KEY.strip())

    @property
    def is_smtp_configured(self) -> bool:
        return bool(
            self.EMAIL_ENABLED
            and self.BREVO_SMTP_HOST.strip()
            and self.BREVO_SMTP_LOGIN.strip()
            and self.BREVO_SMTP_KEY.strip()
            and self.BREVO_SENDER_EMAIL.strip()
        )


@lru_cache
def get_settings() -> Settings:
    return Settings()
