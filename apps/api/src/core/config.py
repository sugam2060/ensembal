"""Typed settings read from the environment (NestJS: ConfigModule)."""

from functools import lru_cache

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    app_name: str = "support-platform"
    docs_enabled: bool = False
    # The app logs in as a member of app_rw. It owns no tables and cannot bypass RLS.
    database_url: SecretStr | None = None
    # Migrations only: creates roles, so it needs a superuser.
    migration_database_url: SecretStr | None = None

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
