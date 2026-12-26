"""Typed settings read from the environment (NestJS: ConfigModule)."""

from functools import lru_cache

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore", env_ignore_empty=True)

    app_name: str = "support-platform"
    docs_enabled: bool = False
    # Recorded on each new assistant version.
    answer_model: str = "claude-sonnet-5-6"
    # One credit, in nano-USD: 10,000,000 is $0.01. The markup is on the provider's price.
    credit_nanos: int = Field(default=10_000_000, ge=1)
    credit_markup_percent: int = Field(default=100, ge=100)
    # Tracing is off unless both keys are set.
    langfuse_public_key: str | None = None
    langfuse_secret_key: SecretStr | None = None
    langfuse_base_url: str = "https://cloud.langfuse.com"
    anthropic_api_key: SecretStr | None = None
    openai_api_key: SecretStr | None = None
    # The app logs in as a member of app_rw. It owns no tables and cannot bypass RLS.
    database_url: SecretStr | None = None
    # The worker's own login, a member of app_worker: the queue and the waiting emails.
    worker_database_url: SecretStr | None = None
    # Migrations only: creates roles, so it needs a superuser.
    migration_database_url: SecretStr | None = None

    # Login is Better Auth in the dashboard. The API only verifies its JWTs.
    auth_jwks_url: str = "http://localhost:3000/api/auth/jwks"
    auth_issuer: str = "http://localhost:3000"
    auth_audience: str = "http://localhost:3000"

    # Links in emails point here.
    dashboard_url: str = "http://localhost:3000"
    invitation_ttl_days: int = Field(default=7, ge=1, le=30)
    invitations_per_user_per_hour: int = Field(default=30, ge=1)
    invitations_per_recipient_per_hour: int = Field(default=5, ge=1)

    # The defaults are Mailpit from the Compose file.
    smtp_host: str = "127.0.0.1"
    smtp_port: int = 1025
    smtp_username: str | None = None
    smtp_password: SecretStr | None = None
    smtp_starttls: bool = False
    email_from: str = "no-reply@support-platform.local"

    # Connection pool, per process. API plus worker processes times
    # (size + overflow) must stay below Postgres max_connections (100 by default).
    db_pool_size: int = Field(default=5, ge=1)  # connections kept open
    db_max_overflow: int = Field(default=10, ge=0)  # extra ones under load
    db_pool_timeout: float = Field(default=30, gt=0)  # seconds to wait for a free one
    db_pool_recycle: int = Field(default=1800, ge=-1)  # replace after this age; -1 never
    db_pool_pre_ping: bool = True  # test a connection before handing it out


@lru_cache
def get_settings() -> Settings:
    return Settings()
