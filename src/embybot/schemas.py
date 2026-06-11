from __future__ import annotations

from datetime import datetime, timezone
from enum import Enum

from pydantic import BaseModel, ConfigDict, Field, model_validator

UTC = timezone.utc


class EventType(str, Enum):
    LOGIN = "login"
    PLAYBACK_START = "playback_start"
    PLAYBACK_PROGRESS = "playback_progress"
    PLAYBACK_STOP = "playback_stop"
    HEARTBEAT = "heartbeat"


class EncryptedEnvelope(BaseModel):
    """公网 HTTP 中传输的只有密文和解密所需元数据。"""

    model_config = ConfigDict(extra="forbid")

    version: str = "1"
    event_id: str = Field(min_length=8, max_length=100)
    timestamp: int = Field(gt=0)
    nonce: str = Field(min_length=16, max_length=32)
    ciphertext: str = Field(min_length=16)


class EmbyEvent(BaseModel):
    """插件与 Python 服务共同遵守的事件格式。"""

    model_config = ConfigDict(extra="forbid")

    event_type: EventType
    occurred_at: datetime
    server_id: str = Field(min_length=1, max_length=200)
    server_name: str | None = Field(default=None, max_length=200)
    server_version: str | None = Field(default=None, max_length=50)

    session_id: str | None = Field(default=None, max_length=200)
    play_session_id: str | None = Field(default=None, max_length=200)
    user_id: str | None = Field(default=None, max_length=200)
    username: str | None = Field(default=None, max_length=200)
    device_id: str | None = Field(default=None, max_length=300)
    device_name: str | None = Field(default=None, max_length=300)
    client_name: str | None = Field(default=None, max_length=200)
    remote_ip: str | None = Field(default=None, max_length=100)

    item_id: str | None = Field(default=None, max_length=200)
    item_name: str | None = Field(default=None, max_length=500)
    item_type: str | None = Field(default=None, max_length=100)
    series_name: str | None = Field(default=None, max_length=500)
    season_number: int | None = None
    episode_number: int | None = None
    production_year: int | None = None
    runtime_ticks: int | None = Field(default=None, ge=0)

    position_ticks: int | None = Field(default=None, ge=0)
    is_paused: bool = False
    playback_rate: float = Field(default=1.0, gt=0, le=16)
    progress_event: str | None = Field(default=None, max_length=100)
    played_to_completion: bool | None = None

    plugin_version: str | None = Field(default=None, max_length=50)
    queue_size: int | None = Field(default=None, ge=0)

    @model_validator(mode="after")
    def validate_event_fields(self) -> EmbyEvent:
        if self.occurred_at.tzinfo is None:
            self.occurred_at = self.occurred_at.replace(tzinfo=UTC)

        if self.event_type == EventType.HEARTBEAT:
            return self

        if not self.user_id or not self.username:
            raise ValueError("非心跳事件必须包含 user_id 和 username")

        if self.event_type == EventType.LOGIN:
            if not self.device_id or not self.remote_ip:
                raise ValueError("登录事件必须包含 device_id 和 remote_ip")
            return self

        required = {
            "play_session_id": self.play_session_id,
            "session_id": self.session_id,
            "position_ticks": self.position_ticks,
        }
        if self.event_type == EventType.PLAYBACK_START:
            required.update(
                {
                    "item_id": self.item_id,
                    "item_name": self.item_name,
                }
            )
        missing = [name for name, value in required.items() if value is None]
        if missing:
            raise ValueError(f"播放事件缺少字段：{', '.join(missing)}")
        return self


class EventAccepted(BaseModel):
    accepted: bool = True
    duplicate: bool = False


class DataResponse(BaseModel):
    data: EventAccepted
