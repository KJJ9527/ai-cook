"""应用配置：所有环境变量集中在这里，业务代码不直接读 os.environ。"""

from functools import lru_cache

from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    app_name: str = "ai-cook"

    # 阿里云百炼（DashScope）OpenAI 兼容模式
    dashscope_api_key: str = "EMPTY"
    dashscope_base_url: str = "https://dashscope.aliyuncs.com/compatible-mode/v1"
    model_name: str = "qwen-plus"
    vision_model_name: str = "qwen3-vl-plus"
    temperature: float = 0.3

    @field_validator("dashscope_api_key", mode="after")
    @classmethod
    def _placeholder_key(cls, value: str) -> str:
        # .env 里留空时给个占位值，保证服务能启动；真正调用模型前需要填入真实 Key
        return value or "EMPTY"

    # 上下文管理：未摘要的历史超过阈值就压缩，始终保留最近 N 条原文
    history_keep_messages: int = 12
    summary_trigger_tokens: int = 6000

    # 附件存储：本地磁盘，数据库只存 /media/... 相对路径
    media_dir: str = "data/uploads"
    max_upload_mb: int = 20

    database_url: str = "sqlite+aiosqlite:///./ai_cook.db"
    jwt_secret_key: str = "dev-only-change-me-32-bytes-minimum-secret"
    jwt_algorithm: str = "HS256"
    access_token_expire_minutes: int = 30
    refresh_token_expire_days: int = 7


@lru_cache
def get_settings() -> Settings:
    return Settings()
