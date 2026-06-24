from __future__ import annotations

from datetime import datetime, timedelta, timezone
from unittest.mock import AsyncMock

import pytest

from embybot.config import Settings
from embybot.db import repository
from embybot.db.models import PlaybackSession
from embybot.db.session import Database
from embybot.schemas import EmbyEvent, EventType
from embybot.services.maintenance import MaintenanceService
from embybot.trajectory import TICKS_PER_SECOND

UTC = timezone.utc


def ticks(minutes: int, seconds: int = 0) -> int:
    return (minutes * 60 + seconds) * TICKS_PER_SECOND


@pytest.fixture
def shared_key_base64() -> str:
    import base64

    return base64.b64encode(bytes(range(32))).decode()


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
    mock.notify_plugin_offline = AsyncMock()
    mock.refresh_playback_message = AsyncMock()
    return mock


@pytest.fixture
def settings(shared_key_base64, tmp_path) -> Settings:
    return Settings(
        shared_key=shared_key_base64,
        database_url=f"sqlite+aiosqlite:///{tmp_path / 'test.db'}",
        plugin_offline_seconds=60,
        history_retention_days=30,
    )


# ---------- _check_plugin_connectivity ----------


@pytest.mark.asyncio
async def test_check_plugin_online_no_action(db, settings, notifier) -> None:
    """When plugin is online and heartbeat is recent, no notification."""
    async with db.session_factory() as session:
        await repository.set_system_state(session, "plugin_online", "true")
        await repository.set_system_state(
            session, "plugin_last_heartbeat", datetime.now(UTC).isoformat()
        )
        await session.commit()

    service = MaintenanceService(settings, db, notifier)
    await service._check_plugin_connectivity()
    notifier.notify_plugin_offline.assert_not_awaited()


@pytest.mark.asyncio
async def test_check_plugin_goes_offline(db, settings, notifier) -> None:
    """When heartbeat is too old, plugin should be marked offline."""
    old_heartbeat = datetime.now(UTC) - timedelta(seconds=120)
    async with db.session_factory() as session:
        await repository.set_system_state(session, "plugin_online", "true")
        await repository.set_system_state(
            session, "plugin_last_heartbeat", old_heartbeat.isoformat()
        )
        await repository.set_system_state(
            session,
            "plugin_info",
            {"server_id": "s1", "server_name": "Test Emby", "queue_size": 0},
        )
        await session.commit()

    service = MaintenanceService(settings, db, notifier)
    await service._check_plugin_connectivity()

    notifier.notify_plugin_offline.assert_awaited_once()
    async with db.session_factory() as session:
        state = await repository.get_system_state(session, "plugin_online")
    assert state.value == "false"


@pytest.mark.asyncio
async def test_check_plugin_no_heartbeat_yet(db, settings, notifier) -> None:
    """If no heartbeat has been recorded yet, do nothing."""
    service = MaintenanceService(settings, db, notifier)
    await service._check_plugin_connectivity()
    notifier.notify_plugin_offline.assert_not_awaited()


@pytest.mark.asyncio
async def test_check_plugin_already_offline(db, settings, notifier) -> None:
    """If plugin is already offline, don't notify again."""
    async with db.session_factory() as session:
        await repository.set_system_state(session, "plugin_online", "false")
        await repository.set_system_state(
            session,
            "plugin_last_heartbeat",
            (datetime.now(UTC) - timedelta(seconds=120)).isoformat(),
        )
        await session.commit()

    service = MaintenanceService(settings, db, notifier)
    await service._check_plugin_connectivity()
    notifier.notify_plugin_offline.assert_not_awaited()


@pytest.mark.asyncio
async def test_check_plugin_offline_interrupts_active_sessions(db, settings, notifier) -> None:
    """When plugin goes offline, active sessions should be interrupted."""
    old_heartbeat = datetime.now(UTC) - timedelta(seconds=120)
    started = datetime(2026, 6, 10, 12, 0, tzinfo=UTC)

    async with db.session_factory() as session:
        await repository.set_system_state(session, "plugin_online", "true")
        await repository.set_system_state(
            session, "plugin_last_heartbeat", old_heartbeat.isoformat()
        )
        await repository.set_system_state(
            session,
            "plugin_info",
            {"server_id": "s1", "server_name": "Test Emby", "queue_size": 0},
        )
        event = EmbyEvent(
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
        await repository.save_raw_playback_event(session, "evt-1", event)
        await repository.rebuild_playback_session(session, "play-1")
        await session.commit()

    service = MaintenanceService(settings, db, notifier)
    await service._check_plugin_connectivity()

    notifier.refresh_playback_message.assert_awaited_once_with("play-1")
    async with db.session_factory() as session:
        playback = await session.get(PlaybackSession, "play-1")
    assert playback.status == "interrupted"


# ---------- _cleanup_history ----------


@pytest.mark.asyncio
async def test_cleanup_history_sets_last_cleanup_state(db, settings, notifier) -> None:
    service = MaintenanceService(settings, db, notifier)
    await service._cleanup_history()

    async with db.session_factory() as session:
        state = await repository.get_system_state(session, "last_cleanup")
    assert state is not None


# ---------- start / stop ----------


@pytest.mark.asyncio
async def test_maintenance_start_and_stop(db, settings, notifier) -> None:
    service = MaintenanceService(settings, db, notifier)
    await service.start()
    assert service._task is not None

    await service.stop()
    assert service._task.done()


@pytest.mark.asyncio
async def test_check_plugin_heartbeat_without_timezone(db, settings, notifier) -> None:
    """Heartbeat stored without timezone info should still work."""
    old_heartbeat = datetime.now(UTC) - timedelta(seconds=120)
    naive_iso = old_heartbeat.replace(tzinfo=None).isoformat()
    async with db.session_factory() as session:
        await repository.set_system_state(session, "plugin_online", "true")
        await repository.set_system_state(session, "plugin_last_heartbeat", naive_iso)
        await repository.set_system_state(
            session,
            "plugin_info",
            {"server_id": "s1", "server_name": "Test Emby", "queue_size": 0},
        )
        await session.commit()

    service = MaintenanceService(settings, db, notifier)
    await service._check_plugin_connectivity()
    notifier.notify_plugin_offline.assert_awaited_once()
