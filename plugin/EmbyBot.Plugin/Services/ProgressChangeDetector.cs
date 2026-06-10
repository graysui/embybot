using System.Collections.Concurrent;

namespace EmbyBot.Plugin.Services;

public sealed class ProgressChangeDetector
{
    private const long TicksPerSecond = 10_000_000;
    private const long SeekThresholdTicks = 8 * TicksPerSecond;
    private readonly ConcurrentDictionary<string, Snapshot> _snapshots = new();

    public bool IsKeyChange(
        string playSessionId,
        long positionTicks,
        bool isPaused,
        double playbackRate,
        DateTimeOffset occurredAt
    )
    {
        var current = new Snapshot(positionTicks, isPaused, playbackRate, occurredAt);
        if (!_snapshots.TryGetValue(playSessionId, out var previous))
        {
            _snapshots[playSessionId] = current;
            return true;
        }

        var elapsedSeconds = Math.Max(0, (occurredAt - previous.OccurredAt).TotalSeconds);
        var expectedPosition = previous.PositionTicks;
        if (!previous.IsPaused)
        {
            expectedPosition += (long)(elapsedSeconds * previous.PlaybackRate * TicksPerSecond);
        }

        var isSeek = Math.Abs(positionTicks - expectedPosition) > SeekThresholdTicks;
        var pauseChanged = previous.IsPaused != isPaused;
        var rateChanged = Math.Abs(previous.PlaybackRate - playbackRate) > 0.001;
        _snapshots[playSessionId] = current;
        return isSeek || pauseChanged || rateChanged;
    }

    public void Remove(string playSessionId) => _snapshots.TryRemove(playSessionId, out _);

    private sealed record Snapshot(
        long PositionTicks,
        bool IsPaused,
        double PlaybackRate,
        DateTimeOffset OccurredAt
    );
}

