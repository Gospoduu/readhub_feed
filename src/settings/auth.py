# src/settings/auth.py

from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class AuthVerificationSettings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file='.env',
        extra='ignore',
        env_prefix='AUTH_',
    )

    issuer: str = Field(min_length=1)
    audience: str = Field(min_length=1)
    public_key_paths: dict[str, Path] = Field(min_length=1)