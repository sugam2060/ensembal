"""Typed settings read from the environment (NestJS: ConfigModule)."""

from functools import lru_cache
from pathlib import Path
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from pydantic import Field, SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

from core.keep_awake import parse_hours


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore", env_ignore_empty=True)

    app_name: str = "support-platform"
    docs_enabled: bool = False
    # For hosts with no separate worker (docs/decisions/0020-deployment.md). Linux only.
    run_worker_in_api: bool = False
    # Addresses to request so a host does not put the service to sleep, comma separated.
    # Empty: off. The hours are local to the timezone; the same start and end mean all day.
    keep_awake_urls: str = ""
    keep_awake_hours: str = "08:00-19:00"
    keep_awake_timezone: str = "UTC"
    # Recorded on each new assistant version.
    answer_model: str = "claude-sonnet-5-6"
    # One credit, in nano-USD: 10,000,000 is $0.01. The markup is on the provider's price.
    credit_nanos: int = Field(default=10_000_000, ge=1)
    # The publish gate (handoff 3.9)
    eval_min_cases: int = 20
    eval_min_pass_rate: float = 0.90
    # Send document text from eval runs to tracing. It stays there after a document is deleted.
    eval_trace_text: bool = False
    eval_max_drop: float = 0.05
    # The website widget. Its script tag points at public_url.
    # `npm run build` in apps/widget. In the image it is copied to /app/widget.
    widget_dist_dir: Path = Path(__file__).parents[3] / "widget" / "dist"
    public_url: str = "http://localhost:8000"
    # The header the host's proxy always overwrites with the visitor's address.
    client_ip_header: str | None = None
    widget_messages_per_minute: int = Field(default=10, ge=1)  # per visitor session
    widget_turns_per_conversation: int = Field(default=30, ge=1)
    widget_max_replies: int = Field(default=50, ge=1)  # being written at once, per process
    widget_max_replies_per_assistant: int = Field(default=10, ge=1)  # so one cannot take all

    credit_markup_percent: int = Field(default=100, ge=100)
    # Uploaded files and what parsing made of them. The API and worker must share it.
    storage_dir: Path = Path(__file__).parents[2] / "var"
    storage_prefix: str = "ensemble"  # the folder everything of this application is in
    # Cloudflare R2. All four, or none and files stay on local disk.
    r2_endpoint_url: str | None = None  # https://<account id>.r2.cloudflarestorage.com
    r2_access_key_id: SecretStr | None = None
    r2_secret_access_key: SecretStr | None = None
    r2_bucket: str | None = None
    # LlamaParse. Without the key, parsing fails as "not_configured".
    llama_cloud_api_key: SecretStr | None = None
    llama_cloud_base_url: str = "https://api.cloud.llamaindex.ai"  # .eu. for the EU region
    llama_parse_version: str = "2026-12-15"  # pinned, so the same file parses the same way
    # Agentic tier: 10 of their credits a page, at $1.25 per 1,000.
    parse_nanos_per_page: int = Field(default=12_500_000, gt=0)
    # Under the 15 minutes after which a hold counts as abandoned.
    parse_timeout_seconds: float = Field(default=600, gt=0, le=840)
    # One vector space per model: changing it means embedding every document again.
    embedding_model: str = "text-embedding-3-small"
    caption_model: str = "claude-haiku-5-5"  # describes figures
    # Tracing is off unless both keys are set.
    langfuse_public_key: str | None = None
    langfuse_secret_key: SecretStr | None = None
    langfuse_base_url: str = "https://cloud.langfuse.com"
    voyage_api_key: SecretStr | None = None  # reranking search results
    rerank_model: str = "rerank-3"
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

    @model_validator(mode="after")
    def readable_window(self) -> "Settings":
        """A typing mistake here would otherwise only show as a slow site."""
        parse_hours(self.keep_awake_hours)
        try:
            ZoneInfo(self.keep_awake_timezone)
        except ZoneInfoNotFoundError as error:
            raise ValueError(f"unknown timezone {self.keep_awake_timezone}") from error
        return self

    @model_validator(mode="after")
    def whole_bucket(self) -> "Settings":
        """Half of them would put files on local disk while looking set up."""
        r2 = (self.r2_endpoint_url, self.r2_access_key_id, self.r2_secret_access_key)
        if any((*r2, self.r2_bucket)) and not all((*r2, self.r2_bucket)):
            raise ValueError(
                "set all of R2_ENDPOINT_URL, R2_ACCESS_KEY_ID, R2_SECRET_ACCESS_KEY "
                "and R2_BUCKET, or none"
            )
        return self


@lru_cache
def get_settings() -> Settings:
    return Settings()
