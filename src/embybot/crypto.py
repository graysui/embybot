from __future__ import annotations

import base64
import json
import secrets
import time
from datetime import datetime

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from embybot.errors import ExpiredEnvelopeError, InvalidEnvelopeError
from embybot.schemas import EmbyEvent, EncryptedEnvelope


def _aad(event_id: str, timestamp: int, version: str) -> bytes:
    """AAD 不加密，但会参与身份校验，任何改动都会导致解密失败。"""

    return f"embybot:v{version}:{event_id}:{timestamp}".encode()


def encrypt_event(
    event: EmbyEvent,
    key: bytes,
    event_id: str,
    timestamp: int | None = None,
) -> EncryptedEnvelope:
    """主要用于测试和联调脚本；C# 插件使用完全相同的算法。"""

    sent_at = timestamp or int(time.time())
    nonce = secrets.token_bytes(12)
    plaintext = event.model_dump_json(exclude_none=True).encode()
    ciphertext = AESGCM(key).encrypt(nonce, plaintext, _aad(event_id, sent_at, "1"))
    return EncryptedEnvelope(
        event_id=event_id,
        timestamp=sent_at,
        nonce=base64.b64encode(nonce).decode(),
        ciphertext=base64.b64encode(ciphertext).decode(),
    )


def decrypt_event(
    envelope: EncryptedEnvelope,
    key: bytes,
    max_age_seconds: int,
    now: datetime | None = None,
) -> EmbyEvent:
    """验证时间戳和 GCM 标签后，才解析内部业务数据。"""

    current_timestamp = int((now or datetime.now().astimezone()).timestamp())
    if abs(current_timestamp - envelope.timestamp) > max_age_seconds:
        raise ExpiredEnvelopeError()

    try:
        nonce = base64.b64decode(envelope.nonce, validate=True)
        ciphertext = base64.b64decode(envelope.ciphertext, validate=True)
        if len(nonce) != 12:
            raise ValueError("nonce 长度错误")
        plaintext = AESGCM(key).decrypt(
            nonce,
            ciphertext,
            _aad(envelope.event_id, envelope.timestamp, envelope.version),
        )
        raw_event = json.loads(plaintext)
        return EmbyEvent.model_validate(raw_event)
    except (InvalidTag, ValueError, json.JSONDecodeError) as exc:
        raise InvalidEnvelopeError() from exc
