# src/settings/api.py

from pydantic import Field, AnyHttpUrl
from pydantic_settings import BaseSettings, SettingsConfigDict


class ApiSettings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_prefix="API_",
        extra="ignore",
    )

    allowed_origins: list[str] = Field(min_length=1)
    auth_cookie_secure: bool = True
    frontend_url: AnyHttpUrl

    auth_rate_limit: int = Field(default=30, gt=0)
    auth_rate_window_seconds: int = Field(default=60, gt=0)

    base_url: AnyHttpUrl

