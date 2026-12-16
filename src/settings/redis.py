from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class RedisSettings(BaseSettings):
    model_config = SettingsConfigDict(env_file='.env', env_prefix='REDIS_', extra='ignore')

    url: str = Field(default='redis://localhost:6379/0', min_length=1, repr=False)
    max_connections: int = Field(default=40, gt=0)
    socket_timeout_seconds: float = Field(default=2, gt=0, le=30)
