from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    environment: str = "development"
    secret_key: str = "dev-secret-change-me"  # noqa: S105 - dev default, override via env
    access_token_expire_minutes: int = 15
    refresh_token_expire_days: int = 7

    database_url: str = "postgresql+asyncpg://djs:djs@localhost:5432/djs"
    database_url_sync: str = "postgresql+psycopg2://djs:djs@localhost:5432/djs"

    rabbitmq_url: str = "amqp://djs:djs@localhost:5672/"
    redis_url: str = "redis://localhost:6379/0"

    cors_origins: str = "http://localhost:5173"
    auth_rate_limit: str = "10/minute"
    # Optional bearer token guarding GET /metrics. When unset the endpoint is
    # open (dev default) — set it in production and configure Prometheus with
    # `bearer_token` in the scrape config.
    metrics_token: str | None = None

    worker_concurrency: int = 4
    worker_heartbeat_interval: int = 10
    scheduler_poll_interval: int = 5
    scheduler_batch_size: int = 100
    execution_lease_seconds: int = 300
    max_retry_delay_seconds: int = 3600

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()
