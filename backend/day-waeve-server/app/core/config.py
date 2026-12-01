from pathlib import Path

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_ROOT = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    database_url: str
    session_ttl_seconds: int = 604800
    login_rate_limit_max_requests: int = 5
    login_rate_limit_window_seconds: int = 60

    llm_api_key: SecretStr | None = Field(
        default=None,
        validation_alias="DASHSCOPE_API_KEY",
    )

    llm_base_url: str | None = Field(
        default=None,
        validation_alias="DASHSCOPE_BASE_URL",
    )

    llm_model: str = "qwen3.8-flash"

    llm_timeout: float = Field(
        default=60.0,
        gt=0,
    )

    model_config = SettingsConfigDict(
        env_file=BACKEND_ROOT / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )
    postgres_db: str = Field(
        default="dayweave",
        validation_alias="POSTGRES_DB",
    )


settings = Settings()
