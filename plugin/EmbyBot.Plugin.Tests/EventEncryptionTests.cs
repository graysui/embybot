using System.Security.Cryptography;
using System.Text;
using System.Text.Json;
using EmbyBot.Plugin.Models;
using EmbyBot.Plugin.Services;

namespace EmbyBot.Plugin.Tests;

public sealed class EventEncryptionTests
{
    [Fact]
    public void EncryptedEnvelopeCanBeDecryptedWithProtocolRules()
    {
        var key = Enumerable.Range(0, 32).Select(value => (byte)value).ToArray();
        var sharedKey = Convert.ToBase64String(key);
        var queuedEvent = new QueuedEvent(
            "cross-language-event-1",
            new EmbyBotEvent
            {
                EventType = "heartbeat",
                OccurredAt = DateTimeOffset.Parse("2026-06-10T12:00:00Z"),
                ServerId = "server-1",
                ServerVersion = "4.9.1.90",
                QueueSize = 3,
            }
        );

        var envelope = EventEncryption.Encrypt(queuedEvent, sharedKey);

        var nonce = Convert.FromBase64String(envelope.Nonce);
        var combined = Convert.FromBase64String(envelope.Ciphertext);
        var ciphertext = combined[..^16];
        var tag = combined[^16..];
        var plaintext = new byte[ciphertext.Length];
        var aad = Encoding.UTF8.GetBytes(
            $"embybot:v1:{envelope.EventId}:{envelope.Timestamp}"
        );
        using var aes = new AesGcm(key, tag.Length);
        aes.Decrypt(nonce, ciphertext, tag, plaintext, aad);

        using var json = JsonDocument.Parse(plaintext);
        Assert.Equal("heartbeat", json.RootElement.GetProperty("event_type").GetString());
        Assert.Equal("4.9.1.90", json.RootElement.GetProperty("server_version").GetString());
    }
}

