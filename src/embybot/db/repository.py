from __future__ import annotations

import hashlib
import json
from datetime import datetime, timedelta, timezone

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from embybot.db.models import (
    Account,
    LoginSource,
    PlaybackSession,
    ProcessedEvent,
    RawPlaybackEvent,
    SystemState,
    TrajectorySegment,
)
from embybot.schemas import EmbyEvent, EventType
from embybot.trajectory import TrajectoryResult, calculate_trajectory

UTC = timezone.utc


async def get_or_create_account(db: AsyncSession, event: EmbyEvent) -> Account:
    result = await db.execute(select(Account).where(Account.emby_user_id == event.user_id))
    account = result.scalar_one_or_none()
    now = datetime.now(UTC)
    if account is None:
        account = Account(
            emby_user_id=event.user_id or "",
            username=event.username or "",
            created_at=now,
            updated_at=now,
        )
        db.add(account)
        await db.flush()
    else:
        account.username = event.username or account.username
        account.updated_at = now
    return account


async def register_login_source(
    db: AsyncSession,
    account: Account,
    event: EmbyEvent,
) -> bool:
    """返回 True 表示首次出现这个“账号 + 设备 + IP”组合。"""

    fingerprint = hashlib.sha256(
        f"{event.user_id}\0{event.device_id}\0{event.remote_ip}".encode()
    ).hexdigest()
    result = await db.execute(select(LoginSource).where(LoginSource.fingerprint == fingerprint))
    source = result.scalar_one_or_none()
    if source is None:
        db.add(
            LoginSource(
                account_id=account.id,
                fingerprint=fingerprint,
                device_id=event.device_id or "",
                device_name=event.device_name,
                remote_ip=event.remote_ip or "",
                first_seen_at=event.occurred_at,
                last_seen_at=event.occurred_at,
            )
        )
        return True
    source.last_seen_at = event.occurred_at
    source.device_name = event.device_name
    return False


async def event_was_processed(db: AsyncSession, event_id: str) -> bool:
    return await db.get(ProcessedEvent, event_id) is not None


async def mark_event_processed(
    db: AsyncSession,
    event_id: str,
    occurred_at: datetime,
) -> None:
    db.add(
        ProcessedEvent(
            event_id=event_id,
            occurred_at=occurred_at,
            processed_at=datetime.now(UTC),
        )
    )


async def save_raw_playback_event(
    db: AsyncSession,
    event_id: str,
    event: EmbyEvent,
) -> None:
    db.add(
        RawPlaybackEvent(
            event_id=event_id,
            play_session_id=event.play_session_id or "",
            event_type=event.event_type.value,
            occurred_at=event.occurred_at,
            payload_json=event.model_dump_json(exclude_none=True),
        )
    )


async def rebuild_playback_session(
    db: AsyncSession,
    play_session_id: str,
) -> tuple[PlaybackSession, TrajectoryResult]:
    result = await db.execute(
        select(RawPlaybackEvent)
        .where(RawPlaybackEvent.play_session_id == play_session_id)
        .order_by(RawPlaybackEvent.occurred_at, RawPlaybackEvent.id)
    )
    raw_events = list(result.scalars())
    events = [EmbyEvent.model_validate_json(item.payload_json) for item in raw_events]
    if not events:
        raise ValueError("播放会话没有原始事件")

    first = events[0]
    latest = events[-1]
    # Emby 在停止事件触发时可能已经清空 NowPlayingItem。
    # 从最近一个仍带媒体信息的事件补齐，避免停止事件被误判为无效。
    media_event = next(
        (
            item
            for item in reversed(events)
            if item.item_id is not None and item.item_name is not None
        ),
        first,
    )
    account = await get_or_create_account(db, latest)
    trajectory = calculate_trajectory(events)
    session = await db.get(PlaybackSession, play_session_id)

    values = {
        "session_id": latest.session_id or "",
        "account_id": account.id,
        "server_id": latest.server_id,
        "username": latest.username or "",
        "device_id": latest.device_id,
        "device_name": latest.device_name,
        "client_name": latest.client_name,
        "remote_ip": latest.remote_ip,
        "item_id": latest.item_id or media_event.item_id or f"unknown:{play_session_id}",
        "item_name": latest.item_name or media_event.item_name or "未知媒体",
        "item_type": latest.item_type or media_event.item_type,
        "series_name": latest.series_name or media_event.series_name,
        "season_number": (
            latest.season_number
            if latest.season_number is not None
            else media_event.season_number
        ),
        "episode_number": (
            latest.episode_number
            if latest.episode_number is not None
            else media_event.episode_number
        ),
        "production_year": (
            latest.production_year
            if latest.production_year is not None
            else media_event.production_year
        ),
        "runtime_ticks": (
            latest.runtime_ticks
            if latest.runtime_ticks is not None
            else media_event.runtime_ticks
        ),
        "current_position_ticks": latest.position_ticks or 0,
        "playback_rate": latest.playback_rate,
        "is_paused": latest.is_paused,
        "status": ("completed" if latest.event_type == EventType.PLAYBACK_STOP else "active"),
        "end_reason": ("stopped" if latest.event_type == EventType.PLAYBACK_STOP else None),
        "started_at": first.occurred_at,
        "last_event_at": latest.occurred_at,
        "ended_at": (latest.occurred_at if latest.event_type == EventType.PLAYBACK_STOP else None),
    }

    if session is None:
        session = PlaybackSession(play_session_id=play_session_id, **values)
        db.add(session)
    else:
        for name, value in values.items():
            setattr(session, name, value)

    await db.flush()
    await db.execute(
        delete(TrajectorySegment).where(TrajectorySegment.play_session_id == play_session_id)
    )
    for sequence, segment in enumerate(trajectory.segments, start=1):
        db.add(
            TrajectorySegment(
                play_session_id=play_session_id,
                sequence=sequence,
                kind=segment.kind,
                start_ticks=segment.start_ticks,
                end_ticks=segment.end_ticks,
                playback_rate=segment.playback_rate,
                occurred_at=segment.occurred_at,
                detail=segment.detail,
            )
        )
    return session, trajectory


async def get_session_segments(
    db: AsyncSession,
    play_session_id: str,
) -> list[TrajectorySegment]:
    result = await db.execute(
        select(TrajectorySegment)
        .where(TrajectorySegment.play_session_id == play_session_id)
        .order_by(TrajectorySegment.sequence)
    )
    return list(result.scalars())


async def set_system_state(
    db: AsyncSession,
    key: str,
    value: str | dict | int | bool,
) -> None:
    state = await db.get(SystemState, key)
    serialized = value if isinstance(value, str) else json.dumps(value, ensure_ascii=False)
    now = datetime.now(UTC)
    if state is None:
        db.add(SystemState(key=key, value=serialized, updated_at=now))
    else:
        state.value = serialized
        state.updated_at = now


async def get_system_state(db: AsyncSession, key: str) -> SystemState | None:
    return await db.get(SystemState, key)


async def mark_active_sessions_interrupted(
    db: AsyncSession,
) -> list[PlaybackSession]:
    result = await db.execute(
        select(PlaybackSession).where(
            PlaybackSession.status == "active",
        )
    )
    sessions = list(result.scalars())
    now = datetime.now(UTC)
    for session in sessions:
        session.status = "interrupted"
        session.end_reason = "connection_lost"
        session.ended_at = now
    return sessions


async def cleanup_old_data(db: AsyncSession, retention_days: int) -> None:
    cutoff = datetime.now(UTC) - timedelta(days=retention_days)
    old_sessions = select(PlaybackSession.play_session_id).where(
        PlaybackSession.started_at < cutoff,
        PlaybackSession.status != "active",
    )
    await db.execute(
        delete(RawPlaybackEvent).where(RawPlaybackEvent.play_session_id.in_(old_sessions))
    )
    await db.execute(
        delete(PlaybackSession).where(
            PlaybackSession.started_at < cutoff,
            PlaybackSession.status != "active",
        )
    )
    await db.execute(delete(ProcessedEvent).where(ProcessedEvent.processed_at < cutoff))
