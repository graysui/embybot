from __future__ import annotations

import pytest
from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine

from embybot.db.migrations import run_migrations


@pytest.mark.asyncio
async def test_run_migrations_creates_all_tables(tmp_path) -> None:
    url = f"sqlite+aiosqlite:///{tmp_path / 'migration.db'}"
    engine = create_async_engine(url)

    await run_migrations(engine)

    async with engine.connect() as conn:
        result = await conn.execute(
            text("SELECT name FROM sqlite_master WHERE type='table' ORDER BY name")
        )
        tables = sorted(row[0] for row in result)

    expected = {
        "accounts",
        "login_sources",
        "playback_sessions",
        "processed_events",
        "raw_playback_events",
        "schema_migrations",
        "system_state",
        "trajectory_segments",
    }
    assert expected.issubset(set(tables))
    await engine.dispose()


@pytest.mark.asyncio
async def test_run_migrations_is_idempotent(tmp_path) -> None:
    url = f"sqlite+aiosqlite:///{tmp_path / 'migration.db'}"
    engine = create_async_engine(url)

    await run_migrations(engine)
    await run_migrations(engine)

    async with engine.connect() as conn:
        result = await conn.execute(text("SELECT COUNT(*) FROM schema_migrations"))
        count = result.scalar()

    assert count == 1
    await engine.dispose()


@pytest.mark.asyncio
async def test_run_migrations_records_version(tmp_path) -> None:
    url = f"sqlite+aiosqlite:///{tmp_path / 'migration.db'}"
    engine = create_async_engine(url)

    await run_migrations(engine)

    async with engine.connect() as conn:
        result = await conn.execute(
            text("SELECT version, name FROM schema_migrations")
        )
        row = result.one()

    assert row[0] == 1
    assert row[1] == "initial_schema"
    await engine.dispose()
