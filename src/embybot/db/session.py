from __future__ import annotations

import sqlite3
from collections.abc import AsyncIterator
from datetime import datetime

from sqlalchemy import event
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

from embybot.db.migrations import run_migrations


class Database:
    """管理数据库连接；业务代码只向它申请短生命周期 Session。"""

    def __init__(self, database_url: str):
        if database_url.startswith("sqlite"):
            # Python 3.12 已弃用 sqlite3 默认日期适配器，显式注册可避免未来行为变化。
            sqlite3.register_adapter(datetime, lambda value: value.isoformat())
        self.engine: AsyncEngine = create_async_engine(database_url, pool_pre_ping=True)
        self.session_factory = async_sessionmaker(self.engine, expire_on_commit=False)

        if database_url.startswith("sqlite"):
            # SQLite 默认不启用外键约束，这里显式打开。
            @event.listens_for(self.engine.sync_engine, "connect")
            def set_sqlite_pragma(dbapi_connection, _connection_record) -> None:
                cursor = dbapi_connection.cursor()
                cursor.execute("PRAGMA foreign_keys=ON")
                cursor.close()

    async def initialize(self) -> None:
        await run_migrations(self.engine)

    async def close(self) -> None:
        await self.engine.dispose()

    async def session(self) -> AsyncIterator[AsyncSession]:
        async with self.session_factory() as db_session:
            yield db_session
