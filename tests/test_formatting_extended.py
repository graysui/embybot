from __future__ import annotations

from datetime import datetime, timezone

from embybot.db.models import PlaybackSession, TrajectorySegment
from embybot.formatting import (
    build_playback_message,
    format_duration_chinese,
    format_ticks,
    media_title,
)
from embybot.trajectory import TICKS_PER_SECOND

UTC = timezone.utc


def ticks(minutes: int, seconds: int = 0) -> int:
    return (minutes * 60 + seconds) * TICKS_PER_SECOND


def _make_session(**overrides) -> PlaybackSession:
    defaults = dict(
        play_session_id="play-1",
        session_id="session-1",
        account_id=1,
        server_id="server-1",
        username="gray",
        device_id="device-1",
        device_name="Apple TV",
        client_name=None,
        remote_ip="192.168.1.8",
        item_id="item-1",
        item_name="测试电影",
        item_type=None,
        series_name=None,
        season_number=None,
        episode_number=None,
        production_year=None,
        runtime_ticks=ticks(120),
        current_position_ticks=ticks(10),
        playback_rate=1.0,
        is_paused=False,
        status="active",
        end_reason=None,
        started_at=datetime(2026, 6, 10, 12, 0, tzinfo=UTC),
        last_event_at=datetime(2026, 6, 10, 12, 10, tzinfo=UTC),
        ended_at=None,
        telegram_message_id=None,
        telegram_last_edit_at=None,
    )
    defaults.update(overrides)
    session = PlaybackSession()
    for key, value in defaults.items():
        setattr(session, key, value)
    return session


def _make_segment(
    kind: str,
    start_min: int,
    end_min: int,
    *,
    playback_rate: float = 1.0,
    detail: str | None = None,
) -> TrajectorySegment:
    segment = TrajectorySegment()
    segment.id = 1
    segment.play_session_id = "play-1"
    segment.sequence = 1
    segment.kind = kind
    segment.start_ticks = ticks(start_min)
    segment.end_ticks = ticks(end_min)
    segment.playback_rate = playback_rate
    segment.occurred_at = datetime(2026, 6, 10, 12, 0, tzinfo=UTC)
    segment.detail = detail
    return segment


# ---------- format_ticks ----------


def test_format_ticks_minutes_only() -> None:
    assert format_ticks(ticks(5, 30)) == "05:30"


def test_format_ticks_with_hours() -> None:
    assert format_ticks(ticks(65, 10)) == "01:05:10"


def test_format_ticks_zero() -> None:
    assert format_ticks(0) == "00:00"


def test_format_ticks_none() -> None:
    assert format_ticks(None) == "00:00"


def test_format_ticks_negative_clamped_to_zero() -> None:
    assert format_ticks(-10) == "00:00"


# ---------- format_duration_chinese ----------


def test_format_duration_chinese_seconds_only() -> None:
    assert format_duration_chinese(30 * TICKS_PER_SECOND) == "30秒"


def test_format_duration_chinese_minutes_and_seconds() -> None:
    assert format_duration_chinese(ticks(2, 15)) == "2分15秒"


def test_format_duration_chinese_hours_minutes_seconds() -> None:
    assert format_duration_chinese(ticks(90, 5)) == "1小时30分5秒"


def test_format_duration_chinese_exact_minutes() -> None:
    assert format_duration_chinese(ticks(3)) == "3分0秒"


def test_format_duration_chinese_zero() -> None:
    assert format_duration_chinese(0) == "0秒"


# ---------- media_title ----------


def test_media_title_movie_no_year() -> None:
    session = _make_session(item_name="Inception")
    assert media_title(session) == "Inception"


def test_media_title_movie_with_year() -> None:
    session = _make_session(item_name="Inception", production_year=2010)
    assert media_title(session) == "Inception (2010)"


def test_media_title_episode() -> None:
    session = _make_session(
        series_name="Breaking Bad",
        season_number=1,
        episode_number=3,
        item_name="...And the Bag's in the River",
    )
    assert media_title(session) == "Breaking Bad · S01E03 ...And the Bag's in the River"


def test_media_title_episode_no_season() -> None:
    session = _make_session(
        series_name="Special",
        season_number=None,
        episode_number=5,
        item_name="Pilot",
    )
    assert media_title(session) == "Special · S00E05 Pilot"


# ---------- build_playback_message ----------


def test_build_playback_message_active_playing() -> None:
    session = _make_session(status="active", is_paused=False)
    segments = [_make_segment("watched", 5, 10)]
    text = build_playback_message(session, segments)
    assert "正在播放" in text
    assert "gray" in text
    assert "Apple TV" in text
    assert "192.168.1.8" in text
    assert "观看" in text


def test_build_playback_message_active_paused() -> None:
    session = _make_session(status="active", is_paused=True)
    text = build_playback_message(session, [])
    assert "已暂停" in text


def test_build_playback_message_completed() -> None:
    session = _make_session(status="completed")
    text = build_playback_message(session, [])
    assert "播放结束" in text


def test_build_playback_message_interrupted() -> None:
    session = _make_session(status="interrupted")
    text = build_playback_message(session, [])
    assert "连接中断" in text


def test_build_playback_message_segments_all_kinds() -> None:
    session = _make_session()
    segments = [
        _make_segment("watched", 5, 10),
        _make_segment("seek", 10, 15),
        _make_segment("pause", 15, 15),
        _make_segment("resume", 15, 15),
        _make_segment("rate", 15, 15, detail="1x → 2x"),
    ]
    text = build_playback_message(session, segments)
    assert "观看" in text
    assert "跳转" in text
    assert "暂停" in text
    assert "继续" in text
    assert "倍速" in text


def test_build_playback_message_watched_with_rate() -> None:
    session = _make_session()
    segments = [_make_segment("watched", 5, 10, playback_rate=2.0)]
    text = build_playback_message(session, segments)
    assert "2x" in text


def test_build_playback_message_no_device_name() -> None:
    session = _make_session(device_name=None, client_name=None)
    text = build_playback_message(session, [])
    assert "未知设备" in text


def test_build_playback_message_uses_client_name_fallback() -> None:
    session = _make_session(device_name=None, client_name="Emby Web")
    text = build_playback_message(session, [])
    assert "Emby Web" in text


def test_build_playback_message_no_ip() -> None:
    session = _make_session(remote_ip=None)
    text = build_playback_message(session, [])
    assert "未知 IP" in text
