using System.Text.Json.Serialization;

namespace EmbyBot.Plugin.Models;

public sealed record EmbyBotEvent
{
    [JsonPropertyName("event_type")]
    public required string EventType { get; init; }

    [JsonPropertyName("occurred_at")]
    public DateTimeOffset OccurredAt { get; init; } = DateTimeOffset.UtcNow;

    [JsonPropertyName("server_id")]
    public required string ServerId { get; init; }

    [JsonPropertyName("server_name")]
    public string? ServerName { get; init; }

    [JsonPropertyName("server_version")]
    public string? ServerVersion { get; init; }

    [JsonPropertyName("session_id")]
    public string? SessionId { get; init; }

    [JsonPropertyName("play_session_id")]
    public string? PlaySessionId { get; init; }

    [JsonPropertyName("user_id")]
    public string? UserId { get; init; }

    [JsonPropertyName("username")]
    public string? Username { get; init; }

    [JsonPropertyName("device_id")]
    public string? DeviceId { get; init; }

    [JsonPropertyName("device_name")]
    public string? DeviceName { get; init; }

    [JsonPropertyName("client_name")]
    public string? ClientName { get; init; }

    [JsonPropertyName("remote_ip")]
    public string? RemoteIp { get; init; }

    [JsonPropertyName("item_id")]
    public string? ItemId { get; init; }

    [JsonPropertyName("item_name")]
    public string? ItemName { get; init; }

    [JsonPropertyName("item_type")]
    public string? ItemType { get; init; }

    [JsonPropertyName("series_name")]
    public string? SeriesName { get; init; }

    [JsonPropertyName("season_number")]
    public int? SeasonNumber { get; init; }

    [JsonPropertyName("episode_number")]
    public int? EpisodeNumber { get; init; }

    [JsonPropertyName("production_year")]
    public int? ProductionYear { get; init; }

    [JsonPropertyName("runtime_ticks")]
    public long? RuntimeTicks { get; init; }

    [JsonPropertyName("position_ticks")]
    public long? PositionTicks { get; init; }

    [JsonPropertyName("is_paused")]
    public bool IsPaused { get; init; }

    [JsonPropertyName("playback_rate")]
    public double PlaybackRate { get; init; } = 1.0;

    [JsonPropertyName("progress_event")]
    public string? ProgressEvent { get; init; }

    [JsonPropertyName("played_to_completion")]
    public bool? PlayedToCompletion { get; init; }

    [JsonPropertyName("plugin_version")]
    public string? PluginVersion { get; init; }

    [JsonPropertyName("queue_size")]
    public int? QueueSize { get; init; }
}
