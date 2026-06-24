from __future__ import annotations

import base64
from datetime import datetime

import pytest

from embybot.schemas import EmbyEvent, EventType
from embybot.trajectory import TICKS_PER_SECOND


def ticks(minutes: int, seconds: int = 0) -> int:
    return (minutes * 60 + seconds) * TICKS_PER_SECOND


def make_playback_event(
    event_type: EventType,
    occurred_at: datetime,
    position: int,
) -> EmbyEvent:
    return EmbyEvent(
        event_type=event_type,
        occurred_at=occurred_at,
        server_id="server-1",
        session_id="session-1",
        play_session_id="play-1",
        user_id="user-1",
        username="gray",
        device_id="device-1",
        device_name="Apple TV",
        remote_ip="192.168.1.8",
        item_id="item-1",
        item_name="\u6d4b\u8bd5\u7535\u5f71",
        runtime_ticks=ticks(120),
        position_ticks=position,
    )


@pytest.fixture
def shared_key() -> bytes:
    return bytes(range(32))


@pytest.fixture
def shared_key_base64(shared_key: bytes) -> str:
    return base64.b64encode(shared_key).decode()
