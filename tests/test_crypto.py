from __future__ import annotations

import base64
import json
from datetime import datetime, timedelta, timezone

import pytest
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from embybot.crypto import decrypt_event, encrypt_event
from embybot.errors import (
    ExpiredEnvelopeError,
    InvalidEnvelopeError,
    InvalidEventPayloadError,
)
from embybot.schemas import EmbyEvent, EncryptedEnvelope, EventType

UTC = timezone.utc


def heartbeat(now: datetime) -> EmbyEvent:
    return EmbyEvent(
        event_type=EventType.HEARTBEAT,
        occurred_at=now,
        server_id="server-1",
        server_name="My Emby",
        server_version="4.9.1.90",
        plugin_version="0.1.0",
        queue_size=0,
    )


def test_encrypt_and_decrypt_event(shared_key: bytes) -> None:
    now = datetime.now(UTC)
    envelope = encrypt_event(heartbeat(now), shared_key, "event-123")

    decoded = decrypt_event(envelope, shared_key, max_age_seconds=300, now=now)

    assert decoded.event_type == EventType.HEARTBEAT
    assert decoded.server_version == "4.9.1.90"


def test_tampered_ciphertext_is_rejected(shared_key: bytes) -> None:
    now = datetime.now(UTC)
    envelope = encrypt_event(heartbeat(now), shared_key, "event-123")
    envelope.ciphertext = envelope.ciphertext[:-2] + "AA"

    with pytest.raises(InvalidEnvelopeError):
        decrypt_event(envelope, shared_key, max_age_seconds=300, now=now)


def test_expired_envelope_is_rejected(shared_key: bytes) -> None:
    old = datetime.now(UTC) - timedelta(minutes=10)
    envelope = encrypt_event(
        heartbeat(old),
        shared_key,
        "event-123",
        timestamp=int(old.timestamp()),
    )

    with pytest.raises(ExpiredEnvelopeError):
        decrypt_event(
            envelope,
            shared_key,
            max_age_seconds=300,
            now=datetime.now(UTC),
        )


def test_decrypted_but_invalid_event_has_separate_error(shared_key: bytes) -> None:
    now = datetime.now(UTC)
    event_id = "invalid-playback-1"
    timestamp = int(now.timestamp())
    nonce = bytes(range(12))
    payload = {
        "event_type": "playback_start",
        "occurred_at": now.isoformat(),
        "server_id": "server-1",
    }
    aad = f"embybot:v1:{event_id}:{timestamp}".encode()
    ciphertext = AESGCM(shared_key).encrypt(
        nonce,
        json.dumps(payload).encode(),
        aad,
    )
    envelope = EncryptedEnvelope(
        event_id=event_id,
        timestamp=timestamp,
        nonce=base64.b64encode(nonce).decode(),
        ciphertext=base64.b64encode(ciphertext).decode(),
    )

    with pytest.raises(InvalidEventPayloadError) as error:
        decrypt_event(envelope, shared_key, max_age_seconds=300, now=now)

    assert any("user_id" in item for item in error.value.invalid_fields)
