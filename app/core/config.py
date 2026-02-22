from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    app_name: str = "Endpoint Tracker"
    api_prefix: str = "/api/v1"
    database_url: str = "postgresql+psycopg://sa:root@localhost:15432/endpoint-tracker"

    jwt_secret_key: str = "change-me"
    jwt_algorithm: str = "HS256"
    access_token_expire_minutes: int = 30
    refresh_token_expire_days: int = 14

    invite_expiration_minutes: int = 10
    upload_dir: Path = Path("uploads")
    max_upload_size_bytes: int = 5 * 1024 * 1024
    frontend_base_url: str = "http://localhost:5173"


@lru_cache
def get_settings() -> Settings:
    settings = Settings()
    settings.upload_dir.mkdir(parents=True, exist_ok=True)
    return settings
