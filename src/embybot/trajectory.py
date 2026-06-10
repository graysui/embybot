from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime

from embybot.schemas import EmbyEvent, EventType

TICKS_PER_SECOND = 10_000_000
SEEK_THRESHOLD_TICKS = 8 * TICKS_PER_SECOND


@dataclass(frozen=True)
class CalculatedSegment:
    kind: str
    start_ticks: int
    end_ticks: int
    playback_rate: float
    occurred_at: datetime
    detail: str | None = None


@dataclass(frozen=True)
class TrajectoryResult:
    segments: tuple[CalculatedSegment, ...]
    latest_changes: frozenset[str]
    watched_ticks: int


def calculate_trajectory(events: list[EmbyEvent]) -> TrajectoryResult:
    """按发生时间重放事件，得到可重复计算的播放轨迹。"""

    if not events:
        return TrajectoryResult((), frozenset(), 0)

    ordered = sorted(events, key=lambda item: item.occurred_at)
    segments: list[CalculatedSegment] = []
    latest_changes: set[str] = set()
    open_start: int | None = None
    open_rate = 1.0
    previous: EmbyEvent | None = None

    for index, current in enumerate(ordered):
        current_position = current.position_ticks or 0
        current_changes: set[str] = set()

        if previous is None:
            if current.event_type != EventType.PLAYBACK_STOP and not current.is_paused:
                open_start = current_position
                open_rate = current.playback_rate
            previous = current
            if index == len(ordered) - 1:
                latest_changes = current_changes
            continue

        previous_position = previous.position_ticks or 0
        elapsed_seconds = max(
            0.0,
            (current.occurred_at - previous.occurred_at).total_seconds(),
        )
        expected_position = previous_position
        if not previous.is_paused:
            expected_position += int(elapsed_seconds * previous.playback_rate * TICKS_PER_SECOND)

        is_seek = abs(current_position - expected_position) > SEEK_THRESHOLD_TICKS
        paused_now = not previous.is_paused and current.is_paused
        resumed_now = previous.is_paused and not current.is_paused
        rate_changed = abs(previous.playback_rate - current.playback_rate) > 0.001
        is_stop = current.event_type == EventType.PLAYBACK_STOP
        should_split = is_seek or paused_now or resumed_now or rate_changed or is_stop

        if should_split and open_start is not None:
            # 跳转时用上一次可靠位置收尾，避免把跳过的内容算成观看。
            end_position = previous_position if is_seek else current_position
            if end_position > open_start:
                segments.append(
                    CalculatedSegment(
                        kind="watched",
                        start_ticks=open_start,
                        end_ticks=end_position,
                        playback_rate=open_rate,
                        occurred_at=current.occurred_at,
                    )
                )
            open_start = None

        if is_seek:
            segments.append(
                CalculatedSegment(
                    kind="seek",
                    start_ticks=previous_position,
                    end_ticks=current_position,
                    playback_rate=current.playback_rate,
                    occurred_at=current.occurred_at,
                )
            )
            current_changes.add("seek")

        if paused_now:
            segments.append(
                CalculatedSegment(
                    kind="pause",
                    start_ticks=current_position,
                    end_ticks=current_position,
                    playback_rate=current.playback_rate,
                    occurred_at=current.occurred_at,
                )
            )
            current_changes.add("pause")

        if resumed_now:
            segments.append(
                CalculatedSegment(
                    kind="resume",
                    start_ticks=current_position,
                    end_ticks=current_position,
                    playback_rate=current.playback_rate,
                    occurred_at=current.occurred_at,
                )
            )
            current_changes.add("resume")

        if rate_changed:
            segments.append(
                CalculatedSegment(
                    kind="rate",
                    start_ticks=current_position,
                    end_ticks=current_position,
                    playback_rate=current.playback_rate,
                    occurred_at=current.occurred_at,
                    detail=f"{previous.playback_rate:g}x → {current.playback_rate:g}x",
                )
            )
            current_changes.add("rate")

        if should_split and not current.is_paused and not is_stop:
            open_start = current_position
            open_rate = current.playback_rate

        previous = current
        if index == len(ordered) - 1:
            latest_changes = current_changes

    latest = ordered[-1]
    if open_start is not None and (latest.position_ticks or 0) > open_start:
        segments.append(
            CalculatedSegment(
                kind="watched",
                start_ticks=open_start,
                end_ticks=latest.position_ticks or 0,
                playback_rate=open_rate,
                occurred_at=latest.occurred_at,
            )
        )

    watched_ticks = sum(
        max(0, segment.end_ticks - segment.start_ticks)
        for segment in segments
        if segment.kind == "watched"
    )
    return TrajectoryResult(tuple(segments), frozenset(latest_changes), watched_ticks)
