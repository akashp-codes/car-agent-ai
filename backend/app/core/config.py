
from pathlib import Path
from urllib.parse import quote_plus

from pydantic import Field, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

# Project root: f:\car agent ai
PROJECT_ROOT = Path(__file__).resolve().parents[3]
ENV_FILE_PATH = PROJECT_ROOT / ".env"


class Settings(BaseSettings):
    """Application settings loaded from environment variables and optional .env file."""

    app_name: str = "Car Agent AI"
    app_env: str = "development"
    backend_host: str = "127.0.0.1"
    backend_port: int = 8000

    # Authentication
    admin_api_key: str | None = None
    auth_secret_key: str | None = None
    customer_session_ttl_seconds: int = 3600
    admin_session_ttl_seconds: int = 1800
    admin_cookie_name: str = "car_agent_admin_session"
    admin_csrf_cookie_name: str = "car_agent_admin_csrf"
    cookie_secure: bool | None = None
    admin_username: str | None = None
    admin_password_hash: str | None = None

    # Customer OTP verification
    otp_mock_sms_enabled: bool = False
    otp_expiry_seconds: int = Field(default=300, ge=60, le=900)
    otp_resend_cooldown_seconds: int = Field(default=60, ge=15, le=300)
    otp_max_attempts: int = Field(default=5, ge=1, le=10)
    otp_request_rate_limit_max_requests: int = Field(
        default=5, ge=1, le=20
    )
    otp_request_rate_limit_window_seconds: int = Field(
        default=900, ge=60, le=3600
    )

    # Rate limiting & request abuse protection
    rate_limit_enabled: bool = True
    rate_limit_window_seconds: int = 60
    rate_limit_chat_max_requests: int = 20
    rate_limit_write_max_requests: int = 30
    max_request_body_bytes: int = 65_536
    trust_proxy_headers: bool = False
    trusted_proxy_ips: str = "127.0.0.1,::1"

    # CORS
    cors_origins: str = (
        "http://localhost:5173,"
        "http://127.0.0.1:5173,"
        "http://localhost:5174,"
        "http://127.0.0.1:5174,"
        "http://localhost:5175,"
        "http://127.0.0.1:5175"
    )

    # Database
    postgres_host: str = "localhost"
    postgres_port: int = 5432
    postgres_db: str = "car_agent_ai"
    postgres_user: str = "postgres"
    postgres_password: str = ""
    database_url: str | None = None

    model_config = SettingsConfigDict(
        env_file=str(ENV_FILE_PATH),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    @property
    def is_production(self) -> bool:
        """Return True when running in production mode."""
        return self.app_env.strip().lower() == "production"

    @model_validator(mode="after")
    def validate_otp_configuration(self):
        """Prevent development mock OTP delivery in production."""
        if self.is_production and self.otp_mock_sms_enabled:
            raise ValueError(
                "Mock OTP delivery must be disabled in production."
            )
        return self

    @property
    def trusted_proxy_ip_list(self) -> list[str]:
        """Return configured trusted reverse-proxy IP/CIDR strings."""
        return [
            entry.strip()
            for entry in self.trusted_proxy_ips.split(",")
            if entry.strip()
        ]

    @property
    def cors_origin_list(self) -> list[str]:
        """Parse comma-separated CORS origins into a safe, non-wildcard list."""
        origins = [
            origin.strip().rstrip("/")
            for origin in self.cors_origins.split(",")
            if origin.strip() and origin.strip() != "*"
        ]
        if origins:
            return origins
        if self.is_production:
            return []
        return [
            "http://localhost:5173",
            "http://127.0.0.1:5173",
            "http://localhost:5174",
            "http://127.0.0.1:5174",
            "http://localhost:5175",
            "http://127.0.0.1:5175",
        ]

    @property
    def sqlalchemy_database_url(self) -> str:
        """Return DATABASE_URL if set, otherwise build a PostgreSQL URL from components."""
        if self.database_url and self.database_url.strip():
            return self.database_url.strip()

        user = quote_plus(self.postgres_user)
        password = quote_plus(self.postgres_password)
        auth = f"{user}:{password}" if self.postgres_password else user

        return (
            f"postgresql://{auth}@{self.postgres_host}:"
            f"{self.postgres_port}/{self.postgres_db}"
        )


settings = Settings()
