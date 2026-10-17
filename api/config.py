"""Application settings loaded from environment variables."""

from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict

from worker.languages import LANGUAGES


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    database_url: str = "postgresql+psycopg2://judge_user:judge_password@localhost:5432/judge_db"
    redis_url: str = "redis://localhost:6379/0"
    supported_languages: tuple[str, ...] = tuple(LANGUAGES)


@lru_cache
def get_settings() -> Settings:
    return Settings()
