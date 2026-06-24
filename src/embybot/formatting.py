from __future__ import annotations

import html
from datetime import datetime, tzinfo

from embybot import UTC
from embybot.db.models import PlaybackSession, TrajectorySegment
from embybot.trajectory import TICKS_PER_SECOND


def format_local_datetime(
    value: datetime | str | None,
    fallback: str = "未知",
    *,
    target_timezone: tzinfo | None = None,
) -> str:
    """把数据库中的 UTC 时间统一转换为服务器本地时间。"""

    if value is None or value == "":
        return fallback
    try:
        parsed = datetime.fromisoformat(value) if isinstance(value, str) else value
    except ValueError:
        return str(value)
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=UTC)
    return parsed.astimezone(target_timezone).strftime("%Y-%m-%d %H:%M:%S")


def _ticks_to_hms(ticks: int | None) -> tuple[int, int, int]:
    total_seconds = max(0, int((ticks or 0) / TICKS_PER_SECOND))
    hours, remainder = divmod(total_seconds, 3600)
    minutes, seconds = divmod(remainder, 60)
    return hours, minutes, seconds


def format_ticks(ticks: int | None) -> str:
    hours, minutes, seconds = _ticks_to_hms(ticks)
    if hours:
        return f"{hours:02d}:{minutes:02d}:{seconds:02d}"
    return f"{minutes:02d}:{seconds:02d}"


def format_duration_chinese(ticks: int) -> str:
    hours, minutes, seconds = _ticks_to_hms(ticks)
    parts: list[str] = []
    if hours:
        parts.append(f"{hours}小时")
    if minutes:
        parts.append(f"{minutes}分")
    parts.append(f"{seconds}秒")
    return "".join(parts)


def media_title(session: PlaybackSession) -> str:
    if session.series_name and session.episode_number is not None:
        season = session.season_number or 0
        episode = f"S{season:02d}E{session.episode_number:02d}"
        return f"{session.series_name} · {episode} {session.item_name}"
    year = f" ({session.production_year})" if session.production_year else ""
    return f"{session.item_name}{year}"


def build_playback_message(
    session: PlaybackSession,
    segments: list[TrajectorySegment],
) -> str:
    title = html.escape(media_title(session))
    status_icon = {
        "active": "⏸" if session.is_paused else "▶️",
        "completed": "⏹",
        "interrupted": "🔌",
    }.get(session.status, "▶️")
    status_text = {
        "active": "已暂停" if session.is_paused else "正在播放",
        "completed": "播放结束",
        "interrupted": "连接中断结束",
    }.get(session.status, session.status)

    lines = [
        f"<b>{status_icon} {html.escape(status_text)} · {title}</b>",
        (
            f"👤 {html.escape(session.username)}　"
            f"📺 {html.escape(session.device_name or session.client_name or '未知设备')}"
        ),
        f"🌐 {html.escape(session.remote_ip or '未知 IP')}",
        (
            f"📍 媒体进度：{format_ticks(session.current_position_ticks)}"
            f" / {format_ticks(session.runtime_ticks)}"
        ),
        f"🕘 数据更新：{format_local_datetime(session.last_event_at)}",
    ]

    watched_ticks = 0
    if segments:
        lines.append("")
    for segment in segments:
        start = format_ticks(segment.start_ticks)
        end = format_ticks(segment.end_ticks)
        if segment.kind == "watched":
            watched_ticks += max(0, segment.end_ticks - segment.start_ticks)
            suffix = (
                f"（{segment.playback_rate:g}x）"
                if abs(segment.playback_rate - 1.0) > 0.001
                else ""
            )
            lines.append(f"👀 观看：{start} → {end}{suffix}")
        elif segment.kind == "seek":
            lines.append(f"↪️ 进度跳转：{start} → {end}")
        elif segment.kind == "pause":
            lines.append(f"⏸ 暂停：{start}")
        elif segment.kind == "resume":
            lines.append(f"▶️ 继续：{start}")
        elif segment.kind == "rate":
            lines.append(f"⏩ 倍速播放：{html.escape(segment.detail or '')}")

    lines.extend(["", f"🔥 有效观看片段合计：{format_duration_chinese(watched_ticks)}"])
    return "\n".join(lines)
