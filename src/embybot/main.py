from __future__ import annotations

import logging
from contextlib import asynccontextmanager
from dataclasses import dataclass
from datetime import datetime, timezone

import uvicorn
from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from embybot import __version__
from embybot.api import router
from embybot.config import Settings, get_settings
from embybot.db import repository
from embybot.db.session import Database
from embybot.errors import AppError
from embybot.services.events import EventService
from embybot.services.maintenance import MaintenanceService
from embybot.services.telegram import TelegramService

logger = logging.getLogger(__name__)
UTC = timezone.utc


@dataclass
class Container:
    settings: Settings
    database: Database
    telegram: TelegramService
    event_service: EventService
    maintenance: MaintenanceService


def build_container(settings: Settings) -> Container:
    settings.ensure_runtime_directory()
    database = Database(settings.database_url)
    telegram = TelegramService(settings, database)
    event_service = EventService(database, telegram)
    maintenance = MaintenanceService(settings, database, telegram)
    return Container(settings, database, telegram, event_service, maintenance)


def create_app(settings: Settings | None = None) -> FastAPI:
    resolved_settings = settings or get_settings()
    container = build_container(resolved_settings)

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        app.state.container = container
        await container.database.initialize()
        async with container.database.session_factory() as db:
            await repository.set_system_state(
                db, "service_started_at", datetime.now(UTC).isoformat()
            )
            await db.commit()
        await container.telegram.start()
        await container.maintenance.start()
        await container.telegram.notify_service_started()
        try:
            yield
        finally:
            await container.maintenance.stop()
            await container.telegram.stop()
            await container.database.close()

    app = FastAPI(
        title="EmbyBot",
        version=__version__,
        lifespan=lifespan,
        docs_url="/docs" if resolved_settings.enable_docs else None,
        redoc_url=None,
        openapi_url="/openapi.json" if resolved_settings.enable_docs else None,
    )
    app.state.container = container
    app.include_router(router)

    @app.middleware("http")
    async def reject_oversized_requests(request: Request, call_next):
        content_length = request.headers.get("content-length")
        if content_length:
            try:
                length = int(content_length)
            except ValueError:
                return JSONResponse(
                    status_code=400,
                    content={
                        "error": {
                            "code": "invalid_content_length",
                            "message": "Content-Length 格式无效",
                        }
                    },
                )
            if length > 256 * 1024:
                return JSONResponse(
                    status_code=413,
                    content={
                        "error": {
                            "code": "request_too_large",
                            "message": "请求内容过大",
                        }
                    },
                )
        return await call_next(request)

    @app.exception_handler(AppError)
    async def app_error_handler(request: Request, exc: AppError) -> JSONResponse:
        invalid_fields = getattr(exc, "invalid_fields", [])
        field_text = f"，字段：{', '.join(invalid_fields)}" if invalid_fields else ""
        logger.warning(
            "拒绝请求：code=%s path=%s client=%s%s",
            exc.code,
            request.url.path,
            request.client.host if request.client else "unknown",
            field_text,
        )
        return JSONResponse(
            status_code=exc.status_code,
            content={"error": {"code": exc.code, "message": str(exc)}},
        )

    @app.exception_handler(RequestValidationError)
    async def validation_error_handler(
        _request: Request,
        exc: RequestValidationError,
    ) -> JSONResponse:
        return JSONResponse(
            status_code=422,
            content={
                "error": {
                    "code": "validation_error",
                    "message": "请求数据格式不正确",
                    "details": exc.errors(),
                }
            },
        )

    @app.exception_handler(Exception)
    async def unexpected_error_handler(
        _request: Request,
        exc: Exception,
    ) -> JSONResponse:
        logger.exception("未处理的服务异常", exc_info=exc)
        return JSONResponse(
            status_code=500,
            content={
                "error": {
                    "code": "internal_error",
                    "message": "服务内部发生错误",
                }
            },
        )

    return app


def run() -> None:
    settings = get_settings()
    logging.basicConfig(
        level=getattr(logging, settings.log_level.upper(), logging.INFO),
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    # httpx 的 INFO 日志会把 Telegram Bot Token 放进请求 URL，生产环境必须关闭。
    logging.getLogger("httpx").setLevel(logging.WARNING)
    uvicorn.run(
        create_app(settings),
        host=settings.host,
        port=settings.port,
        log_level=settings.log_level.lower(),
    )
