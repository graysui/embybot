from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine

UTC = timezone.utc


@dataclass(frozen=True)
class Migration:
    version: int
    name: str
    statements: tuple[str, ...]


# 每次修改数据库结构都新增一个迁移，已经发布的迁移不要再改。
MIGRATIONS = (
    Migration(
        version=1,
        name="initial_schema",
        statements=(
            """
            CREATE TABLE accounts (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                emby_user_id VARCHAR(200) NOT NULL UNIQUE,
                username VARCHAR(200) NOT NULL,
                monitor_login BOOLEAN NOT NULL DEFAULT 0,
                monitor_start BOOLEAN NOT NULL DEFAULT 0,
                monitor_pause_resume BOOLEAN NOT NULL DEFAULT 0,
                monitor_seek BOOLEAN NOT NULL DEFAULT 0,
                monitor_rate BOOLEAN NOT NULL DEFAULT 0,
                monitor_stop BOOLEAN NOT NULL DEFAULT 0,
                monitor_trajectory BOOLEAN NOT NULL DEFAULT 0,
                created_at DATETIME NOT NULL,
                updated_at DATETIME NOT NULL
            )
            """,
            """
            CREATE TABLE login_sources (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                account_id INTEGER NOT NULL REFERENCES accounts(id) ON DELETE CASCADE,
                fingerprint VARCHAR(64) NOT NULL UNIQUE,
                device_id VARCHAR(300) NOT NULL,
                device_name VARCHAR(300),
                remote_ip VARCHAR(100) NOT NULL,
                first_seen_at DATETIME NOT NULL,
                last_seen_at DATETIME NOT NULL
            )
            """,
            """
            CREATE TABLE processed_events (
                event_id VARCHAR(100) PRIMARY KEY,
                occurred_at DATETIME NOT NULL,
                processed_at DATETIME NOT NULL
            )
            """,
            "CREATE INDEX ix_processed_events_processed_at ON processed_events(processed_at)",
            """
            CREATE TABLE raw_playback_events (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                event_id VARCHAR(100) NOT NULL UNIQUE,
                play_session_id VARCHAR(200) NOT NULL,
                event_type VARCHAR(50) NOT NULL,
                occurred_at DATETIME NOT NULL,
                payload_json TEXT NOT NULL
            )
            """,
            """
            CREATE INDEX ix_raw_playback_events_play_session_id
            ON raw_playback_events(play_session_id)
            """,
            "CREATE INDEX ix_raw_playback_events_occurred_at ON raw_playback_events(occurred_at)",
            """
            CREATE INDEX ix_raw_playback_events_session_time
            ON raw_playback_events(play_session_id, occurred_at, id)
            """,
            """
            CREATE TABLE playback_sessions (
                play_session_id VARCHAR(200) PRIMARY KEY,
                session_id VARCHAR(200) NOT NULL,
                account_id INTEGER NOT NULL REFERENCES accounts(id) ON DELETE CASCADE,
                server_id VARCHAR(200) NOT NULL,
                username VARCHAR(200) NOT NULL,
                device_id VARCHAR(300),
                device_name VARCHAR(300),
                client_name VARCHAR(200),
                remote_ip VARCHAR(100),
                item_id VARCHAR(200) NOT NULL,
                item_name VARCHAR(500) NOT NULL,
                item_type VARCHAR(100),
                series_name VARCHAR(500),
                season_number INTEGER,
                episode_number INTEGER,
                production_year INTEGER,
                runtime_ticks INTEGER,
                current_position_ticks INTEGER NOT NULL DEFAULT 0,
                playback_rate FLOAT NOT NULL DEFAULT 1.0,
                is_paused BOOLEAN NOT NULL DEFAULT 0,
                status VARCHAR(50) NOT NULL DEFAULT 'active',
                end_reason VARCHAR(100),
                started_at DATETIME NOT NULL,
                last_event_at DATETIME NOT NULL,
                ended_at DATETIME,
                telegram_message_id INTEGER,
                telegram_last_edit_at DATETIME
            )
            """,
            "CREATE INDEX ix_playback_sessions_status ON playback_sessions(status)",
            "CREATE INDEX ix_playback_sessions_last_event_at ON playback_sessions(last_event_at)",
            """
            CREATE TABLE trajectory_segments (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                play_session_id VARCHAR(200) NOT NULL
                    REFERENCES playback_sessions(play_session_id) ON DELETE CASCADE,
                sequence INTEGER NOT NULL,
                kind VARCHAR(50) NOT NULL,
                start_ticks INTEGER NOT NULL,
                end_ticks INTEGER NOT NULL,
                playback_rate FLOAT NOT NULL DEFAULT 1.0,
                occurred_at DATETIME NOT NULL,
                detail VARCHAR(200)
            )
            """,
            """
            CREATE INDEX ix_trajectory_segments_play_session_id
            ON trajectory_segments(play_session_id)
            """,
            """
            CREATE UNIQUE INDEX ux_trajectory_segments_session_sequence
            ON trajectory_segments(play_session_id, sequence)
            """,
            """
            CREATE TABLE system_state (
                key VARCHAR(100) PRIMARY KEY,
                value TEXT NOT NULL,
                updated_at DATETIME NOT NULL
            )
            """,
        ),
    ),
)


async def run_migrations(engine: AsyncEngine) -> None:
    """按版本执行迁移，确保已有数据库可以安全升级。"""

    async with engine.begin() as connection:
        await connection.execute(
            text(
                """
                CREATE TABLE IF NOT EXISTS schema_migrations (
                    version INTEGER PRIMARY KEY,
                    name VARCHAR(200) NOT NULL,
                    applied_at DATETIME NOT NULL
                )
                """
            )
        )
        result = await connection.execute(text("SELECT version FROM schema_migrations"))
        applied_versions = set(result.scalars())

        for migration in MIGRATIONS:
            if migration.version in applied_versions:
                continue
            for statement in migration.statements:
                await connection.execute(text(statement))
            await connection.execute(
                text(
                    """
                    INSERT INTO schema_migrations(version, name, applied_at)
                    VALUES (:version, :name, :applied_at)
                    """
                ),
                {
                    "version": migration.version,
                    "name": migration.name,
                    "applied_at": datetime.now(UTC),
                },
            )
