using System.Collections.Concurrent;

namespace EmbyBot.Plugin.Services;

public sealed class ProgressLimiter
{
    private readonly ConcurrentDictionary<string, DateTimeOffset> _lastSent = new();

    public bool ShouldSend(string playSessionId, int intervalSeconds, bool isKeyEvent)
    {
        if (isKeyEvent)
        {
            _lastSent[playSessionId] = DateTimeOffset.UtcNow;
            return true;
        }

        var now = DateTimeOffset.UtcNow;
        var last = _lastSent.GetOrAdd(playSessionId, DateTimeOffset.MinValue);
        if ((now - last).TotalSeconds < intervalSeconds)
        {
            return false;
        }

        _lastSent[playSessionId] = now;
        return true;
    }

    public void Remove(string playSessionId) => _lastSent.TryRemove(playSessionId, out _);
}

