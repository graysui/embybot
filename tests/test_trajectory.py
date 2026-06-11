from __future__ import annotations

from datetime import datetime, timedelta, timezone

from embybot.schemas import EmbyEvent, EventType
from embybot.trajectory import TICKS_PER_SECOND, calculate_trajectory

UTC = timezone.utc


def ticks(minutes: int, seconds: int = 0) -> int:
    return (minutes * 60 + seconds) * TICKS_PER_SECOND


def playback_event(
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
        item_name="测试电影",
        runtime_ticks=ticks(120),
        position_ticks=position,
    )


def test_requested_playback_trajectory() -> None:
    started = datetime(2026, 6, 10, 12, 0, tzinfo=UTC)
    events = [
        playback_event(EventType.PLAYBACK_START, started, ticks(5, 30)),
        playback_event(
            EventType.PLAYBACK_PROGRESS,
            started + timedelta(minutes=4, seconds=50),
            ticks(10, 20),
        ),
        playback_event(
            EventType.PLAYBACK_PROGRESS,
            started + timedelta(minutes=4, seconds=51),
            ticks(15, 30),
        ),
        playback_event(
            EventType.PLAYBACK_STOP,
            started + timedelta(minutes=9, seconds=36),
            ticks(20, 15),
        ),
    ]

    result = calculate_trajectory(events)

    assert [(item.kind, item.start_ticks, item.end_ticks) for item in result.segments] == [
        ("watched", ticks(5, 30), ticks(10, 20)),
        ("seek", ticks(10, 20), ticks(15, 30)),
        ("watched", ticks(15, 30), ticks(20, 15)),
    ]
    assert result.watched_ticks == ticks(9, 35)


def test_pause_resume_and_rate_change_are_separate_segments() -> None:
    started = datetime(2026, 6, 10, 12, 0, tzinfo=UTC)
    playing = playback_event(EventType.PLAYBACK_START, started, ticks(1))
    paused = playback_event(
        EventType.PLAYBACK_PROGRESS,
        started + timedelta(seconds=10),
        ticks(1, 10),
    )
    paused.is_paused = True
    resumed = playback_event(
        EventType.PLAYBACK_PROGRESS,
        started + timedelta(seconds=20),
        ticks(1, 10),
    )
    resumed.is_paused = False
    faster = playback_event(
        EventType.PLAYBACK_PROGRESS,
        started + timedelta(seconds=30),
        ticks(1, 20),
    )
    faster.playback_rate = 2.0

    result = calculate_trajectory([playing, paused, resumed, faster])

    kinds = [item.kind for item in result.segments]
    assert "pause" in kinds
    assert "resume" in kinds
    assert "rate" in kinds
