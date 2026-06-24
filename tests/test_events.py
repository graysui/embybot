from __future__ import annotations

from datetime import datetime, timezone
from unittest.mock import AsyncMock

import pytest

from embybot.db import repository
from embybot.db.session import Database
from embybot.schemas import EmbyEvent, EventType
from embybot.services.events import EventService
from embybot.trajectory import TICKS_PER_SECOND

UTC = timezone.utc


def ticks(minutes: int, seconds: int = 0) -> int:
    return (minutes * 60 + seconds) * TICKS_PER_SECOND


def _heartbeat_event(now: datetime | None = None) -> EmbyEvent:
    return EmbyEvent(
        event_type=EventType.HEARTBEAT,
        occurred_at=now or datetime.now(UTC),
        server_id="server-1",
        server_name="My Emby",
        server_version="4.9.1.90",
        plugin_version="0.1.0",
        queue_size=0,
    )


def _login_event() -> EmbyEvent:
    return EmbyEvent(
        event_type=EventType.LOGIN,
        occurred_at=datetime.now(UTC),
        server_id="server-1",
        user_id="user-1",
        username="gray",
        device_id="device-1",
        device_name="Apple TV",
        remote_ip="192.168.1.8",
    )


def _playback_start_event(started: datetime) -> EmbyEvent:
    return EmbyEvent(
        event_type=EventType.PLAYBACK_START,
        occurred_at=started,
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
        position_ticks=ticks(5),
    )


@pytest.fixture
async def db(tmp_path):
    database = Database(f"sqlite+aiosqlite:///{tmp_path / 'test.db'}")
    await database.initialize()
    try:
        yield database
    finally:
        await database.close()


@pytest.fixture
def notifier():
    mock = AsyncMock()
    mock.notify_plugin_recovered = AsyncMock()
    mock.notify_login = AsyncMock()
    mock.update_playback = AsyncMock()
    return mock


# ---------- heartbeat processing ----------


@pytest.mark.asyncio
async def test_process_heartbeat_sets_plugin_online(db, notifier) -> None:
    service = EventService(db, notifier)
    result = await service.process("hb-1", _heartbeat_event())

    assert result.duplicate is False
    assert result.plugin_recovered is False

    async with db.session_factory() as session:
        state = await repository.get_system_state(session, "plugin_online")
    assert state.value == "true"


@pytest.mark.asyncio
async def test_process_heartbeat_detects_recovery(db, notifier) -> None:
    service = EventService(db, notifier)

    async with db.session_factory() as session:
        await repository.set_system_state(session, "plugin_online", "false")
        await session.commit()

    result = await service.process("hb-1", _heartbeat_event())
    assert result.plugin_recovered is True
    notifier.notify_plugin_recovered.assert_awaited_once()


@pytest.mark.asyncio
async def test_process_heartbeat_no_recovery_on_first_heartbeat(db, notifier) -> None:
    service = EventService(db, notifier)
    result = await service.process("hb-1", _heartbeat_event())
    assert result.plugin_recovered is False
    notifier.notify_plugin_recovered.assert_not_awaited()


# ---------- deduplication ----------


@pytest.mark.asyncio
async def test_process_duplicate_event(db, notifier) -> None:
    service = EventService(db, notifier)
    await service.process("hb-1", _heartbeat_event())
    result = await service.process("hb-1", _heartbeat_event())
    assert result.duplicate is True


# ---------- login processing ----------


@pytest.mark.asyncio
async def test_process_login_creates_account_and_source(db, notifier) -> None:
    service = EventService(db, notifier)
    result = await service.process("login-1", _login_event())

    assert result.account_id is not None
    assert result.new_login_source is True
    notifier.notify_login.assert_awaited_once()
    call_args = notifier.notify_login.await_args
    assert call_args[0][0] == result.account_id
    assert call_args[0][1].event_type == EventType.LOGIN
    assert call_args[0][1].user_id == "user-1"


@pytest.mark.asyncio
async def test_process_login_duplicate_source_no_notification(db, notifier) -> None:
    service = EventService(db, notifier)
    await service.process("login-1", _login_event())
    notifier.reset_mock()

    result = await service.process("login-2", _login_event())
    assert result.new_login_source is False
    notifier.notify_login.assert_not_awaited()


# ---------- playback processing ----------


@pytest.mark.asyncio
async def test_process_playback_start(db, notifier) -> None:
    service = EventService(db, notifier)
    started = datetime(2026, 6, 10, 12, 0, tzinfo=UTC)
    result = await service.process("play-evt-1", _playback_start_event(started))

    assert result.play_session_id == "play-1"
    assert result.trajectory is not None
    notifier.update_playback.assert_awaited_once()
