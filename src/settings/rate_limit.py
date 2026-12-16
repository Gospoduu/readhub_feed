from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class RateLimitSettings(BaseSettings):
    model_config = SettingsConfigDict(env_file='.env', env_prefix='API_', extra='ignore')

    rate_limit: int = Field(default=120, gt=0)
    rate_window_seconds: int = Field(default=60, gt=0)
    internal_rate_limit: int = Field(default=1200, gt=0)
    webhook_rate_limit: int = Field(default=300, gt=0)
