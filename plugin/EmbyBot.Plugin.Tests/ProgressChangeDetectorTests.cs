using EmbyBot.Plugin.Services;

namespace EmbyBot.Plugin.Tests;

public sealed class ProgressChangeDetectorTests
{
    [Fact]
    public void DetectsSeekPauseAndRateChanges()
    {
        var detector = new ProgressChangeDetector();
        var started = DateTimeOffset.Parse("2026-06-10T12:00:00Z");

        Assert.True(detector.IsKeyChange("play-1", 0, false, 1.0, started));
        Assert.False(
            detector.IsKeyChange(
                "play-1",
                TimeSpan.FromSeconds(5).Ticks,
                false,
                1.0,
                started.AddSeconds(5)
            )
        );
        Assert.True(
            detector.IsKeyChange(
                "play-1",
                TimeSpan.FromMinutes(5).Ticks,
                false,
                1.0,
                started.AddSeconds(6)
            )
        );
        Assert.True(
            detector.IsKeyChange(
                "play-1",
                TimeSpan.FromMinutes(5).Ticks,
                true,
                1.0,
                started.AddSeconds(7)
            )
        );
        Assert.True(
            detector.IsKeyChange(
                "play-1",
                TimeSpan.FromMinutes(5).Ticks,
                true,
                2.0,
                started.AddSeconds(8)
            )
        );
    }
}

