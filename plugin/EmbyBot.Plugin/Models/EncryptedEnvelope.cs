using System.Text.Json.Serialization;

namespace EmbyBot.Plugin.Models;

public sealed class EncryptedEnvelope
{
    [JsonPropertyName("version")]
    public string Version { get; init; } = "1";

    [JsonPropertyName("event_id")]
    public required string EventId { get; init; }

    [JsonPropertyName("timestamp")]
    public long Timestamp { get; init; }

    [JsonPropertyName("nonce")]
    public required string Nonce { get; init; }

    [JsonPropertyName("ciphertext")]
    public required string Ciphertext { get; init; }
}

