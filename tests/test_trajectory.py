from __future__ import annotations

from datetime import datetime, timedelta

from conftest import make_playback_event, ticks

from embybot import UTC
from embybot.schemas import EventType
from embybot.trajectory import calculate_trajectory


def test_requested_playback_trajectory() -> None:
    started = datetime(2026, 6, 10, 12, 0, tzinfo=UTC)
    events = [
        make_playback_event(EventType.PLAYBACK_START, started, ticks(5, 30)),
        make_playback_event(
            EventType.PLAYBACK_PROGRESS,
            started + timedelta(minutes=4, seconds=50),
            ticks(10, 20),
        ),
        make_playback_event(
            EventType.PLAYBACK_PROGRESS,
            started + timedelta(minutes=4, seconds=51),
            ticks(15, 30),
        ),
        make_playback_event(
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
    playing = make_playback_event(EventType.PLAYBACK_START, started, ticks(1))
    paused = make_playback_event(
        EventType.PLAYBACK_PROGRESS,
        started + timedelta(seconds=10),
        ticks(1, 10),
    )
    paused.is_paused = True
    resumed = make_playback_event(
        EventType.PLAYBACK_PROGRESS,
        started + timedelta(seconds=20),
        ticks(1, 10),
    )
    resumed.is_paused = False
    faster = make_playback_event(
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
