from __future__ import annotations

from datetime import datetime, timedelta, timezone

from embybot import UTC
from embybot.formatting import format_local_datetime

CHINA_STANDARD_TIME = timezone(timedelta(hours=8))


def test_format_local_datetime_converts_utc_to_china_time() -> None:
    value = datetime(2026, 6, 11, 3, 41, 47, tzinfo=UTC)

    formatted = format_local_datetime(
        value,
        target_timezone=CHINA_STANDARD_TIME,
    )

    assert formatted == "2026-06-11 11:41:47"


def test_format_local_datetime_accepts_iso_text() -> None:
    formatted = format_local_datetime(
        "2026-06-11T03:35:14.301556+00:00",
        target_timezone=CHINA_STANDARD_TIME,
    )

    assert formatted == "2026-06-11 11:35:14"
