from typing import Literal

from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    google_maps_api_key: str
    frontend_origins: str = "http://localhost:5173"
    log_format: Literal["plain", "json"] = "plain"
    route_weather_rate_limit: str = "30/minute"
    sentry_dsn_backend: str | None = None
    sentry_environment: str = "development"
    sentry_release: str | None = None
    cache_backend: Literal["memory", "redis"] = "memory"
    redis_url: str | None = None
    # /metrics is only served to requests with "Authorization: Bearer <token>".
    # Unset (the default) disables the endpoint.
    metrics_token: str | None = None

    model_config = {"env_file": ".env"}

    @property
    def allowed_origins(self) -> list[str]:
        return [o.strip() for o in self.frontend_origins.split(",") if o.strip()]


settings = Settings()
