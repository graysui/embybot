from __future__ import annotations

import html
import json
import logging
from datetime import datetime, timezone

from sqlalchemy import select
from telegram import InlineKeyboardButton, InlineKeyboardMarkup, Update
from telegram.constants import ParseMode
from telegram.error import BadRequest, TelegramError
from telegram.ext import (
    Application,
    CallbackQueryHandler,
    CommandHandler,
    ContextTypes,
)

from embybot.config import Settings
from embybot.db import repository
from embybot.db.models import Account, PlaybackSession, SystemState
from embybot.db.session import Database
from embybot.formatting import (
    build_playback_message,
    format_local_datetime,
    media_title,
)
from embybot.schemas import EmbyEvent, EventType

logger = logging.getLogger(__name__)
UTC = timezone.utc

TOGGLE_FIELDS = {
    "login": ("monitor_login", "新来源登录"),
    "start": ("monitor_start", "开始播放"),
    "pause": ("monitor_pause_resume", "暂停 / 继续"),
    "seek": ("monitor_seek", "进度跳转"),
    "rate": ("monitor_rate", "倍速变化"),
    "stop": ("monitor_stop", "播放结束"),
    "trajectory": ("monitor_trajectory", "完整观看轨迹"),
}


class TelegramService:
    """封装 Telegram API；没有配置 Token 时自动进入安静模式，方便本地测试。"""

    def __init__(self, settings: Settings, database: Database):
        self.settings = settings
        self.database = database
        self.application: Application | None = None

        if settings.telegram_bot_token:
            self.application = Application.builder().token(settings.telegram_bot_token).build()
            self.application.add_handler(CommandHandler("start", self._menu_command))
            self.application.add_handler(CommandHandler("menu", self._menu_command))
            self.application.add_handler(CallbackQueryHandler(self._button))
            self.application.add_error_handler(self._error_handler)

    @property
    def enabled(self) -> bool:
        return self.application is not None and self.settings.telegram_admin_user_id is not None

    async def start(self) -> None:
        if not self.application:
            logger.warning("未配置 Telegram Bot Token，通知功能处于关闭状态")
            return
        await self.application.initialize()
        await self.application.start()
        if self.application.updater:
            await self.application.updater.start_polling(drop_pending_updates=False)
        logger.info("Telegram Bot 已启动")

    async def stop(self) -> None:
        if not self.application:
            return
        if self.application.updater and self.application.updater.running:
            await self.application.updater.stop()
        if self.application.running:
            await self.application.stop()
        await self.application.shutdown()

    async def _send_admin(self, text: str, **kwargs):
        if not self.enabled or not self.application:
            logger.info("Telegram 未启用，跳过消息：%s", text.splitlines()[0])
            return None
        try:
            message = await self.application.bot.send_message(
                chat_id=self.settings.telegram_admin_user_id,
                text=text,
                parse_mode=ParseMode.HTML,
                **kwargs,
            )
            await self._record_telegram_status("ok")
            return message
        except TelegramError:
            await self._record_telegram_status("error")
            logger.exception("发送 Telegram 消息失败")
            return None

    async def _record_telegram_status(self, status: str) -> None:
        async with self.database.session_factory() as db:
            await repository.set_system_state(db, "telegram_last_status", status)
            await db.commit()

    async def notify_login(self, account_id: int | None, event: EmbyEvent) -> None:
        if account_id is None:
            return
        async with self.database.session_factory() as db:
            account = await db.get(Account, account_id)
            if not account or not account.monitor_login:
                return
        text = "\n".join(
            [
                "<b>🔐 发现新的登录来源</b>",
                f"👤 账号：{html.escape(event.username or '')}",
                f"📺 设备：{html.escape(event.device_name or event.client_name or '未知设备')}",
                f"🌐 IP：{html.escape(event.remote_ip or '未知 IP')}",
                f"🕘 时间：{format_local_datetime(event.occurred_at)}",
            ]
        )
        await self._send_admin(text)

    async def update_playback(
        self,
        account_id: int | None,
        play_session_id: str,
        event: EmbyEvent,
        latest_changes: frozenset[str],
    ) -> None:
        if account_id is None:
            return
        async with self.database.session_factory() as db:
            account = await db.get(Account, account_id)
            session = await db.get(PlaybackSession, play_session_id)
            if not account or not session:
                return
            segments = await repository.get_session_segments(db, play_session_id)

            should_notify = account.monitor_trajectory
            if event.event_type == EventType.PLAYBACK_START:
                should_notify = should_notify or account.monitor_start
            elif event.event_type == EventType.PLAYBACK_STOP:
                should_notify = should_notify or account.monitor_stop
            else:
                should_notify = should_notify or (
                    bool({"pause", "resume"} & latest_changes) and account.monitor_pause_resume
                )
                should_notify = should_notify or ("seek" in latest_changes and account.monitor_seek)
                should_notify = should_notify or ("rate" in latest_changes and account.monitor_rate)

            if not should_notify and session.telegram_message_id is None:
                return

            text = build_playback_message(session, segments)
            now = datetime.now(UTC)
            is_key_event = event.event_type in {
                EventType.PLAYBACK_START,
                EventType.PLAYBACK_STOP,
            } or bool(latest_changes)
            if (
                session.telegram_last_edit_at
                and not is_key_event
                and (now - session.telegram_last_edit_at.replace(tzinfo=UTC)).total_seconds()
                < self.settings.telegram_edit_interval_seconds
            ):
                return

            if session.telegram_message_id is None:
                message = await self._send_admin(text)
                if message is not None:
                    session.telegram_message_id = message.message_id
                    session.telegram_last_edit_at = now
                    await db.commit()
                return

            if not self.enabled or not self.application:
                return
            try:
                await self.application.bot.edit_message_text(
                    chat_id=self.settings.telegram_admin_user_id,
                    message_id=session.telegram_message_id,
                    text=text,
                    parse_mode=ParseMode.HTML,
                )
                session.telegram_last_edit_at = now
                await repository.set_system_state(db, "telegram_last_status", "ok")
                await db.commit()
            except BadRequest as exc:
                if "message is not modified" in str(exc).lower():
                    return
                logger.warning("原 Telegram 消息无法编辑，将创建替代消息：%s", exc)
                replacement = await self._send_admin(text)
                if replacement is not None:
                    session.telegram_message_id = replacement.message_id
                    session.telegram_last_edit_at = now
                    await db.commit()
            except TelegramError:
                logger.exception(
                    "编辑 Telegram 播放消息失败 (message_id=%s, session=%s)",
                    session.telegram_message_id,
                    play_session_id,
                )
                await repository.set_system_state(db, "telegram_last_status", "error")
                await db.commit()

    async def refresh_playback_message(self, play_session_id: str) -> None:
        """异常收尾时强制刷新已经存在的播放消息。"""

        async with self.database.session_factory() as db:
            session = await db.get(PlaybackSession, play_session_id)
            if (
                not session
                or session.telegram_message_id is None
                or not self.enabled
                or not self.application
            ):
                return
            segments = await repository.get_session_segments(db, play_session_id)
            try:
                await self.application.bot.edit_message_text(
                    chat_id=self.settings.telegram_admin_user_id,
                    message_id=session.telegram_message_id,
                    text=build_playback_message(session, segments),
                    parse_mode=ParseMode.HTML,
                )
                session.telegram_last_edit_at = datetime.now(UTC)
                await db.commit()
            except BadRequest as exc:
                if "message is not modified" not in str(exc).lower():
                    logger.warning("刷新异常结束消息失败：%s", exc)
            except TelegramError:
                logger.exception("刷新异常结束消息失败")

    async def notify_plugin_offline(
        self,
        last_heartbeat: datetime,
        server_info: dict,
    ) -> None:
        text = "\n".join(
            [
                "<b>🔴 Emby 插件连接中断</b>",
                (
                    "🖥 服务器："
                    + html.escape(
                        server_info.get("server_name") or server_info.get("server_id") or "未知"
                    )
                ),
                f"🕘 最后心跳：{format_local_datetime(last_heartbeat)}",
                f"📤 最近队列：{server_info.get('queue_size', 0)} 个事件",
                f"已连续 {self.settings.plugin_offline_seconds} 秒未收到插件心跳",
            ]
        )
        await self._send_admin(text)

    async def notify_plugin_recovered(self, event: EmbyEvent) -> None:
        await self._send_admin(
            "\n".join(
                [
                    "<b>🟢 Emby 插件连接已恢复</b>",
                    f"🖥 服务器：{html.escape(event.server_name or event.server_id)}",
                    f"📥 插件待发送事件：{event.queue_size or 0}",
                ]
            )
        )

    async def notify_service_started(self) -> None:
        await self._send_admin(
            "<b>🟢 EmbyBot 服务已启动</b>\n♻️ 未完成会话已加载\n🤖 Telegram Bot 已连接"
        )

    def _is_admin(self, update: Update) -> bool:
        return bool(
            update.effective_user
            and update.effective_user.id == self.settings.telegram_admin_user_id
        )

    async def _deny(self, update: Update) -> None:
        if update.callback_query:
            await update.callback_query.answer("没有操作权限", show_alert=True)
        elif update.effective_message:
            await update.effective_message.reply_text("没有操作权限")

    async def _menu_command(
        self,
        update: Update,
        _context: ContextTypes.DEFAULT_TYPE,
    ) -> None:
        if not self._is_admin(update):
            await self._deny(update)
            return
        await update.effective_message.reply_text(
            "🤖 <b>Emby 监控助手</b>\n请选择要执行的操作：",
            parse_mode=ParseMode.HTML,
            reply_markup=self._main_menu(),
        )

    def _main_menu(self) -> InlineKeyboardMarkup:
        return InlineKeyboardMarkup(
            [
                [
                    InlineKeyboardButton("👤 账号监控", callback_data="menu:accounts"),
                    InlineKeyboardButton("▶️ 当前播放", callback_data="menu:current"),
                ],
                [
                    InlineKeyboardButton("🕘 历史记录", callback_data="menu:history"),
                    InlineKeyboardButton("⚙️ 系统状态", callback_data="menu:status"),
                ],
            ]
        )

    async def _button(
        self,
        update: Update,
        _context: ContextTypes.DEFAULT_TYPE,
    ) -> None:
        if not self._is_admin(update):
            await self._deny(update)
            return
        query = update.callback_query
        await query.answer()
        data = query.data or ""

        if data == "menu:main":
            await query.edit_message_text(
                "🤖 <b>Emby 监控助手</b>\n请选择要执行的操作：",
                parse_mode=ParseMode.HTML,
                reply_markup=self._main_menu(),
            )
        elif data == "menu:accounts":
            await self._show_accounts(query)
        elif data.startswith("account:"):
            await self._show_account(query, int(data.split(":")[1]))
        elif data.startswith("toggle:"):
            _, account_id, toggle_key = data.split(":", 2)
            await self._toggle_account(query, int(account_id), toggle_key)
        elif data == "menu:current":
            await self._show_current(query)
        elif data == "menu:history":
            await self._show_history_accounts(query)
        elif data.startswith("history:"):
            await self._show_history(query, int(data.split(":")[1]))
        elif data.startswith("historysession:"):
            await self._show_history_session(query, data.removeprefix("historysession:"))
        elif data == "menu:status":
            await self._show_status(query)

    async def _show_accounts(self, query) -> None:
        async with self.database.session_factory() as db:
            result = await db.execute(select(Account).order_by(Account.username))
            accounts = list(result.scalars())
        rows = [
            [InlineKeyboardButton(f"👤 {item.username}", callback_data=f"account:{item.id}")]
            for item in accounts
        ]
        rows.append([InlineKeyboardButton("⬅️ 返回", callback_data="menu:main")])
        await query.edit_message_text(
            "👤 <b>账号监控</b>\n选择一个 Emby 账号："
            if accounts
            else "尚未发现 Emby 账号。插件上报事件后会自动出现。",
            parse_mode=ParseMode.HTML,
            reply_markup=InlineKeyboardMarkup(rows),
        )

    async def _show_account(self, query, account_id: int) -> None:
        async with self.database.session_factory() as db:
            account = await db.get(Account, account_id)
        if not account:
            await query.edit_message_text("账号不存在", reply_markup=self._main_menu())
            return
        rows = []
        for key, (field, label) in TOGGLE_FIELDS.items():
            enabled = getattr(account, field)
            rows.append(
                [
                    InlineKeyboardButton(
                        f"{'✅' if enabled else '❌'} {label}",
                        callback_data=f"toggle:{account.id}:{key}",
                    )
                ]
            )
        rows.append([InlineKeyboardButton("⬅️ 返回账号列表", callback_data="menu:accounts")])
        await query.edit_message_text(
            f"👤 <b>{html.escape(account.username)}</b>\n点击按钮开启或关闭监控：",
            parse_mode=ParseMode.HTML,
            reply_markup=InlineKeyboardMarkup(rows),
        )

    async def _toggle_account(self, query, account_id: int, toggle_key: str) -> None:
        if toggle_key not in TOGGLE_FIELDS:
            await query.answer("未知设置", show_alert=True)
            return
        field, _label = TOGGLE_FIELDS[toggle_key]
        async with self.database.session_factory() as db:
            account = await db.get(Account, account_id)
            if not account:
                return
            setattr(account, field, not getattr(account, field))
            account.updated_at = datetime.now(UTC)
            await db.commit()
        await self._show_account(query, account_id)

    async def _show_current(self, query) -> None:
        async with self.database.session_factory() as db:
            result = await db.execute(
                select(PlaybackSession)
                .where(PlaybackSession.status == "active")
                .order_by(PlaybackSession.started_at.desc())
            )
            sessions = list(result.scalars())
        if not sessions:
            text = "▶️ <b>当前播放</b>\n目前没有正在播放的会话。"
        else:
            lines = ["▶️ <b>当前播放</b>"]
            for session in sessions:
                state = "暂停" if session.is_paused else "播放"
                lines.append(
                    f"\n• {html.escape(session.username)} · "
                    f"{html.escape(media_title(session))}\n"
                    f"  {state} · {html.escape(session.device_name or '未知设备')}\n"
                    f"  进度更新：{format_local_datetime(session.last_event_at)}"
                )
            text = "\n".join(lines)
        await query.edit_message_text(
            text,
            parse_mode=ParseMode.HTML,
            reply_markup=InlineKeyboardMarkup(
                [[InlineKeyboardButton("⬅️ 返回", callback_data="menu:main")]]
            ),
        )

    async def _show_history_accounts(self, query) -> None:
        async with self.database.session_factory() as db:
            result = await db.execute(select(Account).order_by(Account.username))
            accounts = list(result.scalars())
        rows = [
            [InlineKeyboardButton(item.username, callback_data=f"history:{item.id}")]
            for item in accounts
        ]
        rows.append([InlineKeyboardButton("⬅️ 返回", callback_data="menu:main")])
        await query.edit_message_text(
            "🕘 <b>历史记录</b>\n选择账号：",
            parse_mode=ParseMode.HTML,
            reply_markup=InlineKeyboardMarkup(rows),
        )

    async def _show_history(self, query, account_id: int) -> None:
        async with self.database.session_factory() as db:
            account = await db.get(Account, account_id)
            result = await db.execute(
                select(PlaybackSession)
                .where(PlaybackSession.account_id == account_id)
                .order_by(PlaybackSession.started_at.desc())
                .limit(10)
            )
            sessions = list(result.scalars())
        title = f"🕘 <b>{html.escape(account.username if account else '账号')} 最近记录</b>"
        rows = []
        for session in sessions:
            button_title = (
                f"{format_local_datetime(session.started_at)[5:16]} "
                f"{media_title(session)[:28]}"
            )
            rows.append(
                [
                    InlineKeyboardButton(
                        button_title,
                        callback_data=f"historysession:{session.play_session_id}",
                    )
                ]
            )
        if not sessions:
            title += "\n\n暂无记录。"
        rows.append([InlineKeyboardButton("⬅️ 返回", callback_data="menu:history")])
        await query.edit_message_text(
            title,
            parse_mode=ParseMode.HTML,
            reply_markup=InlineKeyboardMarkup(rows),
        )

    async def _show_history_session(self, query, play_session_id: str) -> None:
        async with self.database.session_factory() as db:
            session = await db.get(PlaybackSession, play_session_id)
            if session is None:
                await query.edit_message_text("这条播放记录已经被清理。")
                return
            segments = await repository.get_session_segments(db, play_session_id)
        await query.edit_message_text(
            build_playback_message(session, segments),
            parse_mode=ParseMode.HTML,
            reply_markup=InlineKeyboardMarkup(
                [
                    [
                        InlineKeyboardButton(
                            "⬅️ 返回账号历史",
                            callback_data=f"history:{session.account_id}",
                        )
                    ]
                ]
            ),
        )

    async def _show_status(self, query) -> None:
        async with self.database.session_factory() as db:
            result = await db.execute(select(SystemState))
            states = {item.key: item.value for item in result.scalars()}
        try:
            plugin_info = json.loads(states.get("plugin_info", "{}"))
        except (json.JSONDecodeError, TypeError):
            logger.warning("插件信息 JSON 解析失败，使用空字典")
            plugin_info = {}
        online = states.get("plugin_online") == "true"
        lines = [
            "⚙️ <b>系统状态</b>",
            f"{'🟢' if online else '🔴'} Emby 插件：{'在线' if online else '离线或尚未连接'}",
            f"🕘 最后心跳：{format_local_datetime(states.get('plugin_last_heartbeat'), '无')}",
            f"📤 插件积压：{plugin_info.get('queue_size', 0)}",
            f"🤖 Telegram：{html.escape(states.get('telegram_last_status', '尚未发送'))}",
            f"🚀 Python 启动：{format_local_datetime(states.get('service_started_at'))}",
            f"🧹 最近清理：{format_local_datetime(states.get('last_cleanup'), '尚未执行')}",
        ]
        await query.edit_message_text(
            "\n".join(lines),
            parse_mode=ParseMode.HTML,
            reply_markup=InlineKeyboardMarkup(
                [[InlineKeyboardButton("⬅️ 返回", callback_data="menu:main")]]
            ),
        )

    async def _error_handler(
        self,
        _update: object,
        context: ContextTypes.DEFAULT_TYPE,
    ) -> None:
        logger.error("处理 Telegram 更新时发生异常", exc_info=context.error)
