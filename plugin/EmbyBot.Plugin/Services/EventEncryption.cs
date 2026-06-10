using System.Security.Cryptography;
using System.Text;
using System.Text.Json;
using EmbyBot.Plugin.Models;

namespace EmbyBot.Plugin.Services;

public static class EventEncryption
{
    private static readonly JsonSerializerOptions JsonOptions = new(JsonSerializerDefaults.Web);

    public static EncryptedEnvelope Encrypt(QueuedEvent queuedEvent, string sharedKey)
    {
        var key = Convert.FromBase64String(sharedKey);
        if (key.Length != 32)
        {
            throw new InvalidOperationException("共享密钥必须是 32 字节。");
        }

        var timestamp = DateTimeOffset.UtcNow.ToUnixTimeSeconds();
        var nonce = RandomNumberGenerator.GetBytes(12);
        var plaintext = JsonSerializer.SerializeToUtf8Bytes(queuedEvent.Payload, JsonOptions);
        var ciphertext = new byte[plaintext.Length];
        var tag = new byte[16];
        var aad = Encoding.UTF8.GetBytes($"embybot:v1:{queuedEvent.EventId}:{timestamp}");

        using var aes = new AesGcm(key, tag.Length);
        aes.Encrypt(nonce, plaintext, ciphertext, tag, aad);

        // Python cryptography 的 AESGCM 使用“密文 + 16 字节标签”的组合格式。
        var combined = new byte[ciphertext.Length + tag.Length];
        Buffer.BlockCopy(ciphertext, 0, combined, 0, ciphertext.Length);
        Buffer.BlockCopy(tag, 0, combined, ciphertext.Length, tag.Length);

        return new EncryptedEnvelope
        {
            EventId = queuedEvent.EventId,
            Timestamp = timestamp,
            Nonce = Convert.ToBase64String(nonce),
            Ciphertext = Convert.ToBase64String(combined),
        };
    }
}

