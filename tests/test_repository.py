from __future__ import annotations

from datetime import datetime, timedelta, timezone

import pytest

from embybot.db import repository
from embybot.db.models import (
    PlaybackSession,
    ProcessedEvent,
    RawPlaybackEvent,
)
from embybot.db.session import Database
from embybot.schemas import EmbyEvent, EventType
from embybot.trajectory import TICKS_PER_SECOND

UTC = timezone.utc


def ticks(minutes: int, seconds: int = 0) -> int:
    return (minutes * 60 + seconds) * TICKS_PER_SECOND


def _login_event(user_id: str = "user-1", username: str = "gray") -> EmbyEvent:
    return EmbyEvent(
        event_type=EventType.LOGIN,
        occurred_at=datetime.now(UTC),
        server_id="server-1",
        user_id=user_id,
        username=username,
        device_id="device-1",
        device_name="Apple TV",
        remote_ip="192.168.1.8",
    )


def _playback_event(
    event_type: EventType,
    occurred_at: datetime,
    position: int,
    play_session_id: str = "play-1",
) -> EmbyEvent:
    return EmbyEvent(
        event_type=event_type,
        occurred_at=occurred_at,
        server_id="server-1",
        session_id="session-1",
        play_session_id=play_session_id,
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


@pytest.fixture
async def db(tmp_path):
    database = Database(f"sqlite+aiosqlite:///{tmp_path / 'test.db'}")
    await database.initialize()
    try:
        yield database
    finally:
        await database.close()


# ---------- get_or_create_account ----------


@pytest.mark.asyncio
async def test_get_or_create_account_creates_new(db) -> None:
    event = _login_event()
    async with db.session_factory() as session:
        account = await repository.get_or_create_account(session, event)
        await session.commit()
    assert account.id is not None
    assert account.emby_user_id == "user-1"
    assert account.username == "gray"


@pytest.mark.asyncio
async def test_get_or_create_account_returns_existing(db) -> None:
    event = _login_event()
    async with db.session_factory() as session:
        first = await repository.get_or_create_account(session, event)
        await session.commit()

    async with db.session_factory() as session:
        second = await repository.get_or_create_account(session, event)
        await session.commit()

    assert first.id == second.id


@pytest.mark.asyncio
async def test_get_or_create_account_updates_username(db) -> None:
    async with db.session_factory() as session:
        await repository.get_or_create_account(session, _login_event(username="old_name"))
        await session.commit()

    async with db.session_factory() as session:
        account = await repository.get_or_create_account(
            session, _login_event(username="new_name")
        )
        await session.commit()

    assert account.username == "new_name"


# ---------- register_login_source ----------


@pytest.mark.asyncio
async def test_register_login_source_new_returns_true(db) -> None:
    event = _login_event()
    async with db.session_factory() as session:
        account = await repository.get_or_create_account(session, event)
        is_new = await repository.register_login_source(session, account, event)
        await session.commit()

    assert is_new is True


@pytest.mark.asyncio
async def test_register_login_source_duplicate_returns_false(db) -> None:
    event = _login_event()
    async with db.session_factory() as session:
        account = await repository.get_or_create_account(session, event)
        await repository.register_login_source(session, account, event)
        await session.commit()

    async with db.session_factory() as session:
        account = await repository.get_or_create_account(session, event)
        is_new = await repository.register_login_source(session, account, event)
        await session.commit()

    assert is_new is False


# ---------- event_was_processed / mark_event_processed ----------


@pytest.mark.asyncio
async def test_event_not_processed_initially(db) -> None:
    async with db.session_factory() as session:
        assert await repository.event_was_processed(session, "evt-1") is False


@pytest.mark.asyncio
async def test_mark_event_processed_makes_it_detectable(db) -> None:
    async with db.session_factory() as session:
        await repository.mark_event_processed(session, "evt-1", datetime.now(UTC))
        await session.commit()

    async with db.session_factory() as session:
        assert await repository.event_was_processed(session, "evt-1") is True


# ---------- save_raw_playback_event ----------


@pytest.mark.asyncio
async def test_save_raw_playback_event(db) -> None:
    event = _playback_event(EventType.PLAYBACK_START, datetime.now(UTC), ticks(5))
    async with db.session_factory() as session:
        await repository.save_raw_playback_event(session, "evt-play-1", event)
        await session.commit()

    async with db.session_factory() as session:
        raw = await session.get(RawPlaybackEvent, 1)
    assert raw is not None
    assert raw.play_session_id == "play-1"
    assert raw.event_type == "playback_start"


# ---------- rebuild_playback_session ----------


@pytest.mark.asyncio
async def test_rebuild_playback_session_creates_session(db) -> None:
    started = datetime(2026, 6, 10, 12, 0, tzinfo=UTC)
    events = [
        ("evt-1", _playback_event(EventType.PLAYBACK_START, started, ticks(5))),
        (
            "evt-2",
            _playback_event(
                EventType.PLAYBACK_STOP,
                started + timedelta(minutes=5),
                ticks(10),
            ),
        ),
    ]
    async with db.session_factory() as session:
        for event_id, event in events:
            await repository.save_raw_playback_event(session, event_id, event)
        playback, trajectory = await repository.rebuild_playback_session(session, "play-1")
        await session.commit()

    assert playback.play_session_id == "play-1"
    assert playback.status == "completed"
    assert playback.item_name == "测试电影"
    assert trajectory.watched_ticks > 0


@pytest.mark.asyncio
async def test_rebuild_playback_session_updates_existing(db) -> None:
    started = datetime(2026, 6, 10, 12, 0, tzinfo=UTC)
    async with db.session_factory() as session:
        await repository.save_raw_playback_event(
            session, "evt-1", _playback_event(EventType.PLAYBACK_START, started, ticks(5))
        )
        await repository.rebuild_playback_session(session, "play-1")
        await session.commit()

    async with db.session_factory() as session:
        await repository.save_raw_playback_event(
            session,
            "evt-2",
            _playback_event(
                EventType.PLAYBACK_STOP,
                started + timedelta(minutes=5),
                ticks(10),
            ),
        )
        playback, _ = await repository.rebuild_playback_session(session, "play-1")
        await session.commit()

    assert playback.status == "completed"


@pytest.mark.asyncio
async def test_rebuild_playback_session_stop_with_missing_media(db) -> None:
    """Emby clears media info at stop; rebuild should use earlier event's info."""
    started = datetime(2026, 6, 10, 12, 0, tzinfo=UTC)
    start_event = _playback_event(EventType.PLAYBACK_START, started, ticks(5))
    stop_event = _playback_event(
        EventType.PLAYBACK_STOP, started + timedelta(minutes=5), ticks(10)
    )
    stop_event.item_id = None
    stop_event.item_name = None
    stop_event.runtime_ticks = None

    async with db.session_factory() as session:
        await repository.save_raw_playback_event(session, "evt-1", start_event)
        await repository.save_raw_playback_event(session, "evt-2", stop_event)
        playback, _ = await repository.rebuild_playback_session(session, "play-1")
        await session.commit()

    assert playback.item_id == "item-1"
    assert playback.item_name == "测试电影"
    assert playback.runtime_ticks == ticks(120)


# ---------- set_system_state / get_system_state ----------


@pytest.mark.asyncio
async def test_set_and_get_system_state(db) -> None:
    async with db.session_factory() as session:
        await repository.set_system_state(session, "test_key", "test_value")
        await session.commit()

    async with db.session_factory() as session:
        state = await repository.get_system_state(session, "test_key")
    assert state is not None
    assert state.value == "test_value"


@pytest.mark.asyncio
async def test_set_system_state_dict_serialized(db) -> None:
    async with db.session_factory() as session:
        await repository.set_system_state(session, "info", {"name": "test"})
        await session.commit()

    async with db.session_factory() as session:
        state = await repository.get_system_state(session, "info")
    assert state is not None
    assert '"name"' in state.value


@pytest.mark.asyncio
async def test_set_system_state_updates_existing(db) -> None:
    async with db.session_factory() as session:
        await repository.set_system_state(session, "key", "v1")
        await session.commit()

    async with db.session_factory() as session:
        await repository.set_system_state(session, "key", "v2")
        await session.commit()

    async with db.session_factory() as session:
        state = await repository.get_system_state(session, "key")
    assert state.value == "v2"


@pytest.mark.asyncio
async def test_get_system_state_returns_none_for_missing(db) -> None:
    async with db.session_factory() as session:
        state = await repository.get_system_state(session, "nonexistent")
    assert state is None


# ---------- get_session_segments ----------


@pytest.mark.asyncio
async def test_get_session_segments(db) -> None:
    started = datetime(2026, 6, 10, 12, 0, tzinfo=UTC)
    events = [
        ("evt-1", _playback_event(EventType.PLAYBACK_START, started, ticks(5))),
        (
            "evt-2",
            _playback_event(
                EventType.PLAYBACK_PROGRESS,
                started + timedelta(minutes=4, seconds=50),
                ticks(10),
            ),
        ),
        (
            "evt-3",
            _playback_event(
                EventType.PLAYBACK_PROGRESS,
                started + timedelta(minutes=4, seconds=51),
                ticks(15),
            ),
        ),
    ]
    async with db.session_factory() as session:
        for event_id, event in events:
            await repository.save_raw_playback_event(session, event_id, event)
        await repository.rebuild_playback_session(session, "play-1")
        await session.commit()

    async with db.session_factory() as session:
        segments = await repository.get_session_segments(session, "play-1")
    assert len(segments) > 0
    assert all(segment.play_session_id == "play-1" for segment in segments)


# ---------- mark_active_sessions_interrupted ----------


@pytest.mark.asyncio
async def test_mark_active_sessions_interrupted(db) -> None:
    started = datetime(2026, 6, 10, 12, 0, tzinfo=UTC)
    async with db.session_factory() as session:
        await repository.save_raw_playback_event(
            session, "evt-1", _playback_event(EventType.PLAYBACK_START, started, ticks(5))
        )
        await repository.rebuild_playback_session(session, "play-1")
        await session.commit()

    async with db.session_factory() as session:
        interrupted = await repository.mark_active_sessions_interrupted(session)
        await session.commit()

    assert len(interrupted) == 1
    assert interrupted[0].status == "interrupted"
    assert interrupted[0].end_reason == "connection_lost"


@pytest.mark.asyncio
async def test_mark_active_sessions_interrupted_skips_completed(db) -> None:
    started = datetime(2026, 6, 10, 12, 0, tzinfo=UTC)
    async with db.session_factory() as session:
        await repository.save_raw_playback_event(
            session, "evt-1", _playback_event(EventType.PLAYBACK_START, started, ticks(5))
        )
        await repository.save_raw_playback_event(
            session,
            "evt-2",
            _playback_event(
                EventType.PLAYBACK_STOP, started + timedelta(minutes=5), ticks(10)
            ),
        )
        await repository.rebuild_playback_session(session, "play-1")
        await session.commit()

    async with db.session_factory() as session:
        interrupted = await repository.mark_active_sessions_interrupted(session)
        await session.commit()

    assert len(interrupted) == 0


# ---------- cleanup_old_data ----------


@pytest.mark.asyncio
async def test_cleanup_old_data_removes_old_sessions(db) -> None:
    old_date = datetime.now(UTC) - timedelta(days=60)
    async with db.session_factory() as session:
        await repository.save_raw_playback_event(
            session,
            "evt-old",
            _playback_event(EventType.PLAYBACK_START, old_date, ticks(5)),
        )
        await repository.save_raw_playback_event(
            session,
            "evt-old-stop",
            _playback_event(
                EventType.PLAYBACK_STOP,
                old_date + timedelta(minutes=5),
                ticks(10),
            ),
        )
        await repository.rebuild_playback_session(session, "play-1")
        # Insert a ProcessedEvent with old processed_at so cleanup can find it.
        session.add(
            ProcessedEvent(
                event_id="evt-old",
                occurred_at=old_date,
                processed_at=old_date,
            )
        )
        await session.commit()

    async with db.session_factory() as session:
        await repository.cleanup_old_data(session, retention_days=30)
        await session.commit()

    async with db.session_factory() as session:
        playback = await session.get(PlaybackSession, "play-1")
        processed = await session.get(ProcessedEvent, "evt-old")
    assert playback is None
    assert processed is None


@pytest.mark.asyncio
async def test_cleanup_old_data_keeps_recent_sessions(db) -> None:
    recent_date = datetime.now(UTC) - timedelta(days=5)
    async with db.session_factory() as session:
        await repository.save_raw_playback_event(
            session,
            "evt-recent",
            _playback_event(EventType.PLAYBACK_START, recent_date, ticks(5)),
        )
        await repository.save_raw_playback_event(
            session,
            "evt-recent-stop",
            _playback_event(
                EventType.PLAYBACK_STOP,
                recent_date + timedelta(minutes=5),
                ticks(10),
            ),
        )
        await repository.rebuild_playback_session(session, "play-1")
        await session.commit()

    async with db.session_factory() as session:
        await repository.cleanup_old_data(session, retention_days=30)
        await session.commit()

    async with db.session_factory() as session:
        playback = await session.get(PlaybackSession, "play-1")
    assert playback is not None
