from __future__ import annotations

import logging
from dataclasses import dataclass

from embybot.db import repository
from embybot.db.session import Database
from embybot.schemas import EmbyEvent, EventType
from embybot.trajectory import TrajectoryResult

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class ProcessResult:
    duplicate: bool = False
    account_id: int | None = None
    new_login_source: bool = False
    play_session_id: str | None = None
    trajectory: TrajectoryResult | None = None
    plugin_recovered: bool = False


class EventService:
    def __init__(self, database: Database, notifier):
        self.database = database
        self.notifier = notifier

    async def process(self, event_id: str, event: EmbyEvent) -> ProcessResult:
        async with self.database.session_factory() as db:
            if await repository.event_was_processed(db, event_id):
                return ProcessResult(duplicate=True)

            result = ProcessResult()
            if event.event_type == EventType.HEARTBEAT:
                previous = await repository.get_system_state(db, "plugin_online")
                recovered = previous is not None and previous.value == "false"
                await repository.set_system_state(
                    db, "plugin_last_heartbeat", event.occurred_at.isoformat()
                )
                await repository.set_system_state(db, "plugin_online", "true")
                await repository.set_system_state(
                    db,
                    "plugin_info",
                    {
                        "server_id": event.server_id,
                        "server_name": event.server_name,
                        "server_version": event.server_version,
                        "plugin_version": event.plugin_version,
                        "queue_size": event.queue_size or 0,
                    },
                )
                result = ProcessResult(plugin_recovered=recovered)

            elif event.event_type == EventType.LOGIN:
                account = await repository.get_or_create_account(db, event)
                is_new = await repository.register_login_source(db, account, event)
                result = ProcessResult(
                    account_id=account.id,
                    new_login_source=is_new,
                )

            else:
                account = await repository.get_or_create_account(db, event)
                await repository.save_raw_playback_event(db, event_id, event)
                session, trajectory = await repository.rebuild_playback_session(
                    db, event.play_session_id or ""
                )
                result = ProcessResult(
                    account_id=account.id,
                    play_session_id=session.play_session_id,
                    trajectory=trajectory,
                )

            await repository.mark_event_processed(db, event_id, event.occurred_at)
            await db.commit()

        # 数据提交成功后再通知 Telegram，避免消息存在但数据库没有记录。
        # 通知失败不应该让 API 返回 500，因为核心数据已经持久化。
        try:
            if result.plugin_recovered:
                await self.notifier.notify_plugin_recovered(event)
            if event.event_type == EventType.LOGIN and result.new_login_source:
                await self.notifier.notify_login(result.account_id, event)
            if result.play_session_id:
                await self.notifier.update_playback(
                    result.account_id,
                    result.play_session_id,
                    event,
                    result.trajectory.latest_changes if result.trajectory else frozenset(),
                )
        except Exception:
            logger.exception(
                "事件 %s 数据已提交，但发送通知时出错",
                event_id,
            )
        return result
