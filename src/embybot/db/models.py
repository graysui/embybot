from __future__ import annotations

from datetime import datetime

from sqlalchemy import Boolean, DateTime, Float, ForeignKey, Index, Integer, String, Text
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class Base(DeclarativeBase):
    pass


class Account(Base):
    __tablename__ = "accounts"

    id: Mapped[int] = mapped_column(primary_key=True)
    emby_user_id: Mapped[str] = mapped_column(String(200), unique=True)
    username: Mapped[str] = mapped_column(String(200))
    monitor_login: Mapped[bool] = mapped_column(Boolean, default=False)
    monitor_start: Mapped[bool] = mapped_column(Boolean, default=False)
    monitor_pause_resume: Mapped[bool] = mapped_column(Boolean, default=False)
    monitor_seek: Mapped[bool] = mapped_column(Boolean, default=False)
    monitor_rate: Mapped[bool] = mapped_column(Boolean, default=False)
    monitor_stop: Mapped[bool] = mapped_column(Boolean, default=False)
    monitor_trajectory: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class LoginSource(Base):
    __tablename__ = "login_sources"

    id: Mapped[int] = mapped_column(primary_key=True)
    account_id: Mapped[int] = mapped_column(ForeignKey("accounts.id", ondelete="CASCADE"))
    fingerprint: Mapped[str] = mapped_column(String(64), unique=True)
    device_id: Mapped[str] = mapped_column(String(300))
    device_name: Mapped[str | None] = mapped_column(String(300))
    remote_ip: Mapped[str] = mapped_column(String(100))
    first_seen_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    last_seen_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class ProcessedEvent(Base):
    __tablename__ = "processed_events"

    event_id: Mapped[str] = mapped_column(String(100), primary_key=True)
    occurred_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    processed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))

    __table_args__ = (Index("ix_processed_events_processed_at", "processed_at"),)


class RawPlaybackEvent(Base):
    __tablename__ = "raw_playback_events"

    id: Mapped[int] = mapped_column(primary_key=True)
    event_id: Mapped[str] = mapped_column(String(100), unique=True)
    play_session_id: Mapped[str] = mapped_column(String(200), index=True)
    event_type: Mapped[str] = mapped_column(String(50))
    occurred_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    payload_json: Mapped[str] = mapped_column(Text)

    __table_args__ = (
        Index(
            "ix_raw_playback_events_session_time",
            "play_session_id",
            "occurred_at",
            "id",
        ),
    )


class PlaybackSession(Base):
    __tablename__ = "playback_sessions"

    play_session_id: Mapped[str] = mapped_column(String(200), primary_key=True)
    session_id: Mapped[str] = mapped_column(String(200))
    account_id: Mapped[int] = mapped_column(ForeignKey("accounts.id", ondelete="CASCADE"))
    server_id: Mapped[str] = mapped_column(String(200))
    username: Mapped[str] = mapped_column(String(200))
    device_id: Mapped[str | None] = mapped_column(String(300))
    device_name: Mapped[str | None] = mapped_column(String(300))
    client_name: Mapped[str | None] = mapped_column(String(200))
    remote_ip: Mapped[str | None] = mapped_column(String(100))
    item_id: Mapped[str] = mapped_column(String(200))
    item_name: Mapped[str] = mapped_column(String(500))
    item_type: Mapped[str | None] = mapped_column(String(100))
    series_name: Mapped[str | None] = mapped_column(String(500))
    season_number: Mapped[int | None] = mapped_column(Integer)
    episode_number: Mapped[int | None] = mapped_column(Integer)
    production_year: Mapped[int | None] = mapped_column(Integer)
    runtime_ticks: Mapped[int | None] = mapped_column(Integer)
    current_position_ticks: Mapped[int] = mapped_column(Integer, default=0)
    playback_rate: Mapped[float] = mapped_column(Float, default=1.0)
    is_paused: Mapped[bool] = mapped_column(Boolean, default=False)
    status: Mapped[str] = mapped_column(String(50), default="active", index=True)
    end_reason: Mapped[str | None] = mapped_column(String(100))
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    last_event_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    ended_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    telegram_message_id: Mapped[int | None] = mapped_column(Integer)
    telegram_last_edit_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class TrajectorySegment(Base):
    __tablename__ = "trajectory_segments"

    id: Mapped[int] = mapped_column(primary_key=True)
    play_session_id: Mapped[str] = mapped_column(
        ForeignKey("playback_sessions.play_session_id", ondelete="CASCADE"),
        index=True,
    )
    sequence: Mapped[int] = mapped_column(Integer)
    kind: Mapped[str] = mapped_column(String(50))
    start_ticks: Mapped[int] = mapped_column(Integer)
    end_ticks: Mapped[int] = mapped_column(Integer)
    playback_rate: Mapped[float] = mapped_column(Float, default=1.0)
    occurred_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    detail: Mapped[str | None] = mapped_column(String(200))

    __table_args__ = (
        Index(
            "ux_trajectory_segments_session_sequence",
            "play_session_id",
            "sequence",
            unique=True,
        ),
    )


class SystemState(Base):
    __tablename__ = "system_state"

    key: Mapped[str] = mapped_column(String(100), primary_key=True)
    value: Mapped[str] = mapped_column(Text)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
