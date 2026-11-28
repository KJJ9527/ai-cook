"""应用配置：所有环境变量集中在这里，业务代码不直接读 os.environ。"""

from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    app_name: str = "ai-cook"
    model_name: str = "gpt-4o-mini"
    openai_api_key: str = "EMPTY"
    openai_base_url: str | None = None
    temperature: float = 0.3

    database_url: str = "sqlite+aiosqlite:///./ai_cook.db"
    jwt_secret_key: str = "dev-only-change-me-32-bytes-minimum-secret"
    jwt_algorithm: str = "HS256"
    access_token_expire_minutes: int = 30
    refresh_token_expire_days: int = 7


@lru_cache
def get_settings() -> Settings:
    return Settings()
