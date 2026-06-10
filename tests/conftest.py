from __future__ import annotations

import base64

import pytest


@pytest.fixture
def shared_key() -> bytes:
    return bytes(range(32))


@pytest.fixture
def shared_key_base64(shared_key: bytes) -> str:
    return base64.b64encode(shared_key).decode()
