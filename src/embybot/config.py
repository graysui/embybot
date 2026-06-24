from __future__ import annotations

import base64
from functools import lru_cache
from pathlib import Path

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """集中读取环境变量，启动时就发现配置错误。"""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_prefix="EMBYBOT_",
        extra="ignore",
    )

    shared_key: str = Field(min_length=1)
    telegram_bot_token: str | None = None
    telegram_admin_user_id: int | None = None
    database_url: str = "sqlite+aiosqlite:///./runtime/embybot.db"
    host: str = "0.0.0.0"
    port: int = Field(default=8765, ge=1, le=65535)
    log_level: str = "INFO"
    enable_docs: bool = False
    request_max_age_seconds: int = Field(default=300, ge=30, le=3600)
    plugin_offline_seconds: int = Field(default=90, ge=30, le=3600)
    history_retention_days: int = Field(default=30, ge=1, le=3650)
    telegram_edit_interval_seconds: int = Field(default=5, ge=1, le=60)

    @field_validator("shared_key")
    @classmethod
    def validate_shared_key(cls, value: str) -> str:
        """AES-256 必须使用刚好 32 字节的密钥。"""

        try:
            raw_key = base64.b64decode(value, validate=True)
        except ValueError as exc:
            raise ValueError("共享密钥必须是有效的 Base64 字符串") from exc
        if len(raw_key) != 32:
            raise ValueError("共享密钥解码后必须正好是 32 字节")
        return value

    @property
    def shared_key_bytes(self) -> bytes:
        return base64.b64decode(self.shared_key)

    def ensure_runtime_directory(self) -> None:
        """开发环境使用相对 SQLite 路径时，自动建立 runtime 目录。"""

        prefix = "sqlite+aiosqlite:///"
        if not self.database_url.startswith(prefix):
            return
        raw_path = self.database_url.removeprefix(prefix)
        if raw_path.startswith("/"):
            return
        Path(raw_path).parent.mkdir(parents=True, exist_ok=True)


@lru_cache
def get_settings() -> Settings:
    return Settings()
