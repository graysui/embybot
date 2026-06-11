from __future__ import annotations

from datetime import datetime, timezone

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import select

from embybot import __version__
from embybot.config import Settings
from embybot.crypto import encrypt_event
from embybot.db.models import (
    PlaybackSession,
    ProcessedEvent,
    SystemState,
    TrajectorySegment,
)
from embybot.main import create_app
from embybot.schemas import EmbyEvent, EventType
from embybot.trajectory import TICKS_PER_SECOND

UTC = timezone.utc


@pytest.mark.asyncio
async def test_api_accepts_encrypted_event_and_deduplicates(
    tmp_path,
    shared_key: bytes,
    shared_key_base64: str,
) -> None:
    settings = Settings(
        shared_key=shared_key_base64,
        database_url=f"sqlite+aiosqlite:///{tmp_path / 'test.db'}",
    )
    app = create_app(settings)
    event = EmbyEvent(
        event_type=EventType.HEARTBEAT,
        occurred_at=datetime.now(UTC),
        server_id="server-1",
        server_name="Test Emby",
        server_version="4.9.1.90",
        plugin_version="0.1.0",
        queue_size=2,
    )
    envelope = encrypt_event(event, shared_key, "heartbeat-1")

    async with app.router.lifespan_context(app):
        async with AsyncClient(
            transport=ASGITransport(app=app),
            base_url="http://test",
        ) as client:
            first = await client.post("/api/v1/events", json=envelope.model_dump())
            second = await client.post("/api/v1/events", json=envelope.model_dump())
            health = await client.get("/health")

        assert first.status_code == 202
        assert first.json()["data"]["duplicate"] is False
        assert second.status_code == 202
        assert second.json()["data"]["duplicate"] is True
        assert health.json()["status"] == "ok"
        assert health.json()["version"] == __version__

        database = app.state.container.database
        async with database.session_factory() as db:
            processed = list((await db.execute(select(ProcessedEvent))).scalars())
            plugin_online = await db.get(SystemState, "plugin_online")
        assert len(processed) == 1
        assert plugin_online.value == "true"


@pytest.mark.asyncio
async def test_full_encrypted_playback_pipeline(
    tmp_path,
    shared_key: bytes,
    shared_key_base64: str,
) -> None:
    settings = Settings(
        shared_key=shared_key_base64,
        database_url=f"sqlite+aiosqlite:///{tmp_path / 'playback.db'}",
    )
    app = create_app(settings)
    started = datetime(2026, 6, 10, 12, 0, tzinfo=UTC)

    def ticks(minutes: int, seconds: int = 0) -> int:
        return (minutes * 60 + seconds) * TICKS_PER_SECOND

    def event(event_type: EventType, when: datetime, position: int) -> EmbyEvent:
        return EmbyEvent(
            event_type=event_type,
            occurred_at=when,
            server_id="server-1",
            session_id="session-1",
            play_session_id="play-1",
            user_id="user-1",
            username="gray",
            device_id="device-1",
            device_name="Apple TV",
            remote_ip="192.168.1.8",
            item_id="item-1",
            item_name="测试电影",
            runtime_ticks=ticks(120),
            position_ticks=position,
        )

    events = [
        event(EventType.PLAYBACK_START, started, ticks(5, 30)),
        event(
            EventType.PLAYBACK_PROGRESS,
            started.replace(minute=4, second=50),
            ticks(10, 20),
        ),
        event(
            EventType.PLAYBACK_PROGRESS,
            started.replace(minute=4, second=51),
            ticks(15, 30),
        ),
        event(
            EventType.PLAYBACK_STOP,
            started.replace(minute=9, second=36),
            ticks(20, 15),
        ),
    ]
    # Emby 在停止瞬间可能已经清空媒体信息，服务应沿用前面的播放资料。
    events[-1].item_id = None
    events[-1].item_name = None
    events[-1].runtime_ticks = None

    async with app.router.lifespan_context(app):
        async with AsyncClient(
            transport=ASGITransport(app=app),
            base_url="http://test",
        ) as client:
            for index, item in enumerate(events):
                envelope = encrypt_event(item, shared_key, f"playback-{index}")
                response = await client.post("/api/v1/events", json=envelope.model_dump())
                assert response.status_code == 202

        database = app.state.container.database
        async with database.session_factory() as db:
            session = await db.get(PlaybackSession, "play-1")
            result = await db.execute(
                select(TrajectorySegment)
                .where(TrajectorySegment.play_session_id == "play-1")
                .order_by(TrajectorySegment.sequence)
            )
            segments = list(result.scalars())

        assert session.status == "completed"
        assert session.item_id == "item-1"
        assert session.item_name == "测试电影"
        assert session.runtime_ticks == ticks(120)
        assert [item.kind for item in segments] == ["watched", "seek", "watched"]
        watched_ticks = sum(
            item.end_ticks - item.start_ticks for item in segments if item.kind == "watched"
        )
        assert watched_ticks == ticks(9, 35)
