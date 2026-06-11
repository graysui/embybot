from __future__ import annotations

from fastapi import APIRouter, Request, status

from embybot import __version__
from embybot.crypto import decrypt_event
from embybot.schemas import DataResponse, EncryptedEnvelope, EventAccepted

router = APIRouter()


@router.get("/health")
async def health(request: Request) -> dict:
    container = request.app.state.container
    async with container.database.session_factory() as db:
        await db.connection()
    return {"status": "ok", "version": __version__}


@router.post(
    "/api/v1/events",
    response_model=DataResponse,
    status_code=status.HTTP_202_ACCEPTED,
)
async def receive_event(
    envelope: EncryptedEnvelope,
    request: Request,
) -> DataResponse:
    container = request.app.state.container
    event = decrypt_event(
        envelope,
        container.settings.shared_key_bytes,
        container.settings.request_max_age_seconds,
    )
    result = await container.event_service.process(envelope.event_id, event)
    return DataResponse(data=EventAccepted(duplicate=result.duplicate))
