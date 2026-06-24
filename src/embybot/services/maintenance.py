from __future__ import annotations

import asyncio
import json
import logging
from datetime import datetime, timedelta, timezone

from embybot.config import Settings
from embybot.db import repository
from embybot.db.session import Database

logger = logging.getLogger(__name__)
UTC = timezone.utc


class MaintenanceService:
    def __init__(self, settings: Settings, database: Database, notifier):
        self.settings = settings
        self.database = database
        self.notifier = notifier
        self._task: asyncio.Task | None = None
        self._stopping = asyncio.Event()

    async def start(self) -> None:
        self._task = asyncio.create_task(self._run(), name="embybot-maintenance")

    async def stop(self) -> None:
        self._stopping.set()
        if self._task:
            await self._task

    async def _run(self) -> None:
        last_cleanup_date = None
        while not self._stopping.is_set():
            try:
                await self._check_plugin_connectivity()
            except Exception:
                logger.exception("插件连接状态检查失败")
            try:
                today = datetime.now(UTC).date()
                if last_cleanup_date != today:
                    await self._cleanup_history()
                    last_cleanup_date = today
            except Exception:
                logger.exception("历史数据清理失败")
            try:
                await asyncio.wait_for(self._stopping.wait(), timeout=15)
            except TimeoutError:
                pass

    async def _check_plugin_connectivity(self) -> None:
        async with self.database.session_factory() as db:
            heartbeat = await repository.get_system_state(db, "plugin_last_heartbeat")
            online = await repository.get_system_state(db, "plugin_online")
            if heartbeat is None or online is None or online.value != "true":
                return

            try:
                last_heartbeat = datetime.fromisoformat(heartbeat.value)
            except (ValueError, TypeError) as exc:
                logger.error("插件心跳时间戳格式异常：%s", exc)
                return
            if last_heartbeat.tzinfo is None:
                last_heartbeat = last_heartbeat.replace(tzinfo=UTC)
            cutoff = datetime.now(UTC) - timedelta(seconds=self.settings.plugin_offline_seconds)
            if last_heartbeat >= cutoff:
                return

            info_state = await repository.get_system_state(db, "plugin_info")
            try:
                server_info = json.loads(info_state.value) if info_state else {}
            except (json.JSONDecodeError, TypeError) as exc:
                logger.warning("插件信息 JSON 解析失败，使用空字典：%s", exc)
                server_info = {}
            await repository.set_system_state(db, "plugin_online", "false")
            interrupted_sessions = await repository.mark_active_sessions_interrupted(db)
            await db.commit()

        await self.notifier.notify_plugin_offline(last_heartbeat, server_info)
        for session in interrupted_sessions:
            try:
                await self.notifier.refresh_playback_message(session.play_session_id)
            except Exception:
                logger.exception(
                    "刷新中断会话 %s 的播放消息失败",
                    session.play_session_id,
                )

    async def _cleanup_history(self) -> None:
        async with self.database.session_factory() as db:
            await repository.cleanup_old_data(db, self.settings.history_retention_days)
            await repository.set_system_state(db, "last_cleanup", datetime.now(UTC).isoformat())
            await db.commit()
