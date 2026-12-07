"""Application configuration loaded from environment variables."""

from functools import lru_cache
from pathlib import Path
from typing import List

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parent.parent


class Settings(BaseSettings):
    """Runtime settings for the LaunchReach backend API."""

    model_config = SettingsConfigDict(
        env_file=str(BACKEND_DIR / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = Field(default="PitchCraft API")
    app_env: str = Field(default="development")
    app_version: str = Field(default="0.1.0")

    database_url: str = Field(default=f"sqlite:///{(BACKEND_DIR / 'data' / 'launchreach.db').as_posix()}")
    db_pool_size: int = Field(default=5, ge=1, le=50)
    db_max_overflow: int = Field(default=10, ge=0, le=100)
    db_pool_recycle: int = Field(default=300, ge=30, le=3600)
    cors_origins: str = Field(default="http://localhost:5173,http://127.0.0.1:5173")
    cors_origin_regex: str = Field(default="")
    seed_demo_data: bool = Field(default=True)

    # Embedding & Resume Config
    embedding_model_name: str = Field(default="all-MiniLM-L6-v2")
    max_resume_size_mb: int = Field(default=5, ge=1, le=25)

    # Local Ollama Config
    ollama_base_url: str = Field(default="http://localhost:11434")
    ollama_model: str = Field(default="llama3.2")
    ollama_timeout_seconds: float = Field(default=20.0, ge=1.0, le=120.0)

    # SMTP Test Email Config (Strictly Verified Test Recipients Only)
    smtp_host: str = Field(default="")
    smtp_port: int = Field(default=587, ge=1, le=65535)
    smtp_username: str = Field(default="")
    smtp_password: str = Field(default="")
    smtp_use_tls: bool = Field(default=True)
    smtp_from_email: str = Field(default="")

    # Strictly enforced single test recipient email (no real founders may ever receive email)
    test_recipient_email: str = Field(default="")

    # Optional legacy comma-separated list (TEST_RECIPIENT_EMAIL takes strict precedence)
    verified_test_emails: str = Field(default="")

    # Optional Contact Discovery & Enrichment Providers (never hardcode credentials)
    hunter_api_key: str = Field(default="")
    hunter_base_url: str = Field(default="https://api.hunter.io/v2")
    enrichment_api_key: str = Field(default="")
    enrichment_api_url: str = Field(default="")
    discovery_timeout_seconds: float = Field(default=6.0, ge=1.0, le=30.0)
    discovery_rate_limit_seconds: float = Field(default=0.75, ge=0.0, le=10.0)
    mx_lookup_timeout_seconds: float = Field(default=3.0, ge=0.5, le=15.0)

    # Gmail OAuth 2.0 & User-Authorised Real Email Delivery Config (never hardcode secrets)
    google_client_id: str = Field(default="")
    google_client_secret: str = Field(default="")
    google_oauth_redirect_uri: str = Field(
        default="http://127.0.0.1:8000/api/email-accounts/gmail/callback"
    )
    oauth_frontend_redirect_url: str = Field(default="http://127.0.0.1:5173/settings")
    oauth_token_encryption_key: str = Field(default="")
    oauth_provider_timeout_seconds: float = Field(default=12.0, ge=2.0, le=60.0)
    real_send_rate_limit_per_hour: int = Field(default=10, ge=1, le=200)
    real_send_min_interval_seconds: int = Field(default=15, ge=0, le=3600)
    real_send_allowed_verification_statuses: str = Field(
        default="provider_verified,publicly_listed"
    )

    @field_validator("database_url", mode="before")
    @classmethod
    def resolve_database_url(cls, value: str) -> str:
        raw = str(value or "").strip()
        if raw.startswith("sqlite:///./"):
            rel_part = raw[len("sqlite:///./") :]
            return f"sqlite:///{(BACKEND_DIR / rel_part).as_posix()}"
        if raw.startswith("postgres://"):
            return "postgresql+psycopg://" + raw[len("postgres://") :]
        if raw.startswith("postgresql://"):
            return "postgresql+psycopg://" + raw[len("postgresql://") :]
        return raw

    @property
    def cors_origin_list(self) -> List[str]:
        """Return normalized list of allowed CORS origins."""
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]

    @property
    def resolved_test_recipient_email(self) -> str | None:
        """Return the single configured TEST_RECIPIENT_EMAIL (normalized lowercase) or None."""
        primary = self.test_recipient_email.strip().lower()
        if primary and "@" in primary:
            return primary
        legacy = self.verified_test_email_list
        return legacy[0] if legacy else None

    @property
    def verified_test_email_list(self) -> List[str]:
        """Return deduplicated lowercase allowlist including TEST_RECIPIENT_EMAIL if configured."""
        seen = set()
        result: List[str] = []
        primary = self.test_recipient_email.strip().lower()
        if primary and "@" in primary:
            seen.add(primary)
            result.append(primary)
            return result
        for raw in self.verified_test_emails.split(","):
            email = raw.strip().lower()
            if email and "@" in email and email not in seen:
                seen.add(email)
                result.append(email)
        return result

    @property
    def effective_smtp_from_email(self) -> str:
        """Return sender address (SMTP_FROM_EMAIL or fallback to SMTP_USERNAME)."""
        return self.smtp_from_email.strip() or self.smtp_username.strip()

    @property
    def smtp_configured(self) -> bool:
        """Return True when minimum SMTP settings are configured."""
        return bool(self.smtp_host.strip() and self.effective_smtp_from_email)

    @property
    def hunter_configured(self) -> bool:
        """Return True when an optional Hunter.io API key is configured."""
        return bool(self.hunter_api_key.strip())

    @property
    def custom_enrichment_configured(self) -> bool:
        """Return True when an optional external enrichment API URL is configured."""
        return bool(self.enrichment_api_url.strip())

    @property
    def google_oauth_configured(self) -> bool:
        """Return True when Google OAuth client credentials are configured."""
        return bool(self.google_client_id.strip() and self.google_client_secret.strip())

    @property
    def allowed_real_send_verification_set(self) -> set[str]:
        """Return lowercase set of recipient verification statuses eligible for real sending."""
        return {
            item.strip().lower()
            for item in self.real_send_allowed_verification_statuses.split(",")
            if item.strip()
        }

    @property
    def max_resume_size_bytes(self) -> int:
        """Return maximum allowed resume upload size in bytes."""
        return self.max_resume_size_mb * 1024 * 1024

    def ensure_sqlite_dir(self) -> None:
        """Create parent directory if database_url points to a local SQLite file."""
        prefix = "sqlite:///"
        if self.database_url.startswith(prefix) and not self.database_url.endswith(":memory:"):
            db_path = self.database_url[len(prefix) :]
            if db_path and not db_path.startswith(":"):
                Path(db_path).parent.mkdir(parents=True, exist_ok=True)


@lru_cache
def get_settings() -> Settings:
    """Return cached Settings instance."""
    settings = Settings()
    settings.ensure_sqlite_dir()
    return settings
