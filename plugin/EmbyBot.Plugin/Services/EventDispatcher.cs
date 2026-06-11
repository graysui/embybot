using System.Net.Http.Json;
using System.Security.Cryptography;
using System.Text.Json;
using System.Threading.Channels;
using EmbyBot.Plugin.Models;
using MediaBrowser.Model.Logging;

namespace EmbyBot.Plugin.Services;

public sealed class EventDispatcher : IAsyncDisposable
{
    private const int MaxQueueEvents = 10_000;
    private const long MaxQueueBytes = 50L * 1024 * 1024;

    private static readonly JsonSerializerOptions JsonOptions = new(JsonSerializerDefaults.Web)
    {
        WriteIndented = false,
    };

    private readonly Plugin _plugin;
    private readonly ILogger _logger;
    private readonly HttpClient _httpClient;
    private readonly Channel<QueuedEvent> _channel;
    private readonly SemaphoreSlim _diskGate = new(1, 1);
    private readonly string _queueDirectory;
    private readonly CancellationTokenSource _cancellation = new();
    private readonly Task _worker;

    public EventDispatcher(Plugin plugin, ILogger logger)
    {
        _plugin = plugin;
        _logger = logger;
        _httpClient = new HttpClient { Timeout = TimeSpan.FromSeconds(10) };
        _channel = Channel.CreateBounded<QueuedEvent>(
            new BoundedChannelOptions(2_000)
            {
                FullMode = BoundedChannelFullMode.Wait,
                SingleReader = true,
                SingleWriter = false,
            }
        );
        _queueDirectory = Path.Combine(plugin.DataFolderPath, "pending-events");
        Directory.CreateDirectory(_queueDirectory);
        _worker = Task.Run(() => RunAsync(_cancellation.Token));
    }

    public int PendingFileCount
    {
        get
        {
            try
            {
                return Directory.EnumerateFiles(_queueDirectory, "*.json").Count();
            }
            catch
            {
                return 0;
            }
        }
    }

    public void Enqueue(EmbyBotEvent payload, bool important = false)
    {
        var queuedEvent = new QueuedEvent(
            Guid.NewGuid().ToString("N"),
            payload,
            important
        );
        if (_channel.Writer.TryWrite(queuedEvent))
        {
            return;
        }

        if (important)
        {
            _ = Task.Run(async () =>
            {
                try
                {
                    await PersistAsync(queuedEvent, CancellationToken.None)
                        .ConfigureAwait(false);
                }
                catch (Exception exception)
                {
                    _logger.ErrorException("EmbyBot 关键事件无法写入磁盘队列。", exception);
                }
            });
        }
        else
        {
            _logger.Warn("EmbyBot 内存队列已满，丢弃当前普通进度事件。");
        }
    }

    private async Task RunAsync(CancellationToken cancellationToken)
    {
        var retryDelay = TimeSpan.FromSeconds(5);
        while (!cancellationToken.IsCancellationRequested)
        {
            QueuedEvent? activeEvent = null;
            try
            {
                await FlushPendingFilesAsync(cancellationToken).ConfigureAwait(false);

                activeEvent = await _channel.Reader.ReadAsync(cancellationToken)
                    .ConfigureAwait(false);
                if (await TrySendAsync(activeEvent, cancellationToken).ConfigureAwait(false))
                {
                    activeEvent = null;
                    retryDelay = TimeSpan.FromSeconds(5);
                    continue;
                }

                await PersistAsync(activeEvent, cancellationToken).ConfigureAwait(false);
                activeEvent = null;
                await Task.Delay(retryDelay, cancellationToken).ConfigureAwait(false);
                retryDelay = NextDelay(retryDelay);
            }
            catch (OperationCanceledException) when (cancellationToken.IsCancellationRequested)
            {
                if (activeEvent is not null)
                {
                    await PersistAsync(activeEvent, CancellationToken.None)
                        .ConfigureAwait(false);
                }
                break;
            }
            catch (Exception exception)
            {
                _logger.ErrorException("EmbyBot 后台发送任务异常。", exception);
                await Task.Delay(retryDelay, cancellationToken).ConfigureAwait(false);
                retryDelay = NextDelay(retryDelay);
            }
        }
    }

    private async Task FlushPendingFilesAsync(CancellationToken cancellationToken)
    {
        await _diskGate.WaitAsync(cancellationToken).ConfigureAwait(false);
        try
        {
            foreach (
                var file in Directory
                    .EnumerateFiles(_queueDirectory, "*.json")
                    .OrderBy(x => x)
            )
            {
                QueuedEvent? queuedEvent;
                try
                {
                    await using var stream = File.OpenRead(file);
                    queuedEvent = await JsonSerializer.DeserializeAsync<QueuedEvent>(
                        stream,
                        JsonOptions,
                        cancellationToken
                    )
                    .ConfigureAwait(false);
                }
                catch (Exception exception)
                {
                    _logger.ErrorException($"无法读取 EmbyBot 队列文件：{file}", exception);
                    File.Move(file, file + ".invalid", true);
                    continue;
                }

                if (queuedEvent is null
                    || !await TrySendAsync(queuedEvent, cancellationToken)
                        .ConfigureAwait(false))
                {
                    return;
                }

                File.Delete(file);
            }
        }
        finally
        {
            _diskGate.Release();
        }
    }

    private async Task<bool> TrySendAsync(
        QueuedEvent queuedEvent,
        CancellationToken cancellationToken
    )
    {
        var options = _plugin.CurrentOptions;
        if (!options.Enabled
            || string.IsNullOrWhiteSpace(options.ReceiverUrl)
            || string.IsNullOrWhiteSpace(options.SharedKey))
        {
            return false;
        }

        try
        {
            var eventToSend = queuedEvent.Payload.EventType == "heartbeat"
                ? queuedEvent with
                {
                    Payload = queuedEvent.Payload with
                    {
                        OccurredAt = DateTimeOffset.UtcNow,
                        QueueSize = PendingFileCount,
                    },
                }
                : queuedEvent;
            var envelope = EventEncryption.Encrypt(eventToSend, options.SharedKey);
            using var response = await _httpClient.PostAsJsonAsync(
                    options.ReceiverUrl,
                    envelope,
                    JsonOptions,
                    cancellationToken
                )
                .ConfigureAwait(false);
            if (response.IsSuccessStatusCode)
            {
                return true;
            }

            var errorCode = await ReadErrorCodeAsync(response, cancellationToken)
                .ConfigureAwait(false);
            _logger.Warn(
                "EmbyBot 接收端返回 HTTP {0}（{1}），事件类型：{2}，稍后重试。",
                (int)response.StatusCode,
                DescribeError(errorCode),
                queuedEvent.Payload.EventType
            );
        }
        catch (Exception exception) when (
            exception is HttpRequestException or TaskCanceledException or CryptographicException
        )
        {
            _logger.Warn("EmbyBot 发送失败：{0}", exception.Message);
        }

        return false;
    }

    private static async Task<string?> ReadErrorCodeAsync(
        HttpResponseMessage response,
        CancellationToken cancellationToken
    )
    {
        try
        {
            var content = await response.Content.ReadAsStringAsync(cancellationToken)
                .ConfigureAwait(false);
            using var document = JsonDocument.Parse(content);
            if (
                document.RootElement.TryGetProperty("error", out var error)
                && error.TryGetProperty("code", out var code)
            )
            {
                return code.GetString();
            }
            return null;
        }
        catch (JsonException)
        {
            return null;
        }
    }

    private static string DescribeError(string? errorCode) =>
        errorCode switch
        {
            "invalid_envelope" => "加密验证失败，请检查共享密钥",
            "expired_envelope" => "请求时间过期，请校准两台服务器时间",
            "invalid_event_payload" => "事件字段不兼容，请查看 Python 日志",
            null or "" => "未返回错误代码",
            _ => errorCode,
        };

    private async Task PersistAsync(QueuedEvent queuedEvent, CancellationToken cancellationToken)
    {
        await _diskGate.WaitAsync(cancellationToken).ConfigureAwait(false);
        try
        {
            if (queuedEvent.Payload.EventType == "heartbeat")
            {
                foreach (var oldHeartbeat in Directory.EnumerateFiles(
                         _queueDirectory,
                         "*_heartbeat_*.json"
                     ))
                {
                    File.Delete(oldHeartbeat);
                }
            }

            var timestamp = queuedEvent.Payload.OccurredAt.ToUnixTimeMilliseconds();
            var eventType = SanitizeFilePart(queuedEvent.Payload.EventType);
            var file = Path.Combine(
                _queueDirectory,
                $"{timestamp:D20}_{eventType}_{queuedEvent.EventId}.json"
            );
            await using var stream = File.Create(file);
            await JsonSerializer.SerializeAsync(
                stream,
                queuedEvent,
                JsonOptions,
                cancellationToken
            )
            .ConfigureAwait(false);
            await PruneQueueAsync(cancellationToken).ConfigureAwait(false);
        }
        finally
        {
            _diskGate.Release();
        }
    }

    private async Task PruneQueueAsync(CancellationToken cancellationToken)
    {
        var files = Directory.EnumerateFiles(_queueDirectory, "*.json")
            .Select(path => new FileInfo(path))
            .OrderBy(info => info.CreationTimeUtc)
            .ToList();
        var totalBytes = files.Sum(info => info.Length);
        if (files.Count <= MaxQueueEvents && totalBytes <= MaxQueueBytes)
        {
            return;
        }

        // 普通进度可以被后续位置替代，队列超限时优先删除它们。
        foreach (
            var file in files
                .Where(info => info.Name.Contains("_playback_progress_"))
                .ToList()
        )
        {
            cancellationToken.ThrowIfCancellationRequested();
            totalBytes -= file.Length;
            file.Delete();
            files.Remove(file);
            if (files.Count <= MaxQueueEvents && totalBytes <= MaxQueueBytes)
            {
                return;
            }
            await Task.Yield();
        }

        while (files.Count > MaxQueueEvents || totalBytes > MaxQueueBytes)
        {
            var oldest = files[0];
            totalBytes -= oldest.Length;
            oldest.Delete();
            files.RemoveAt(0);
            _logger.Error(
                "EmbyBot 队列已达到硬上限，被迫删除关键事件文件：{0}",
                oldest.Name
            );
        }
    }

    private static string SanitizeFilePart(string value) =>
        string.Concat(value.Where(character => char.IsLetterOrDigit(character) || character == '_'));

    private static TimeSpan NextDelay(TimeSpan current)
    {
        var seconds = current.TotalSeconds switch
        {
            < 15 => 15,
            < 30 => 30,
            < 60 => 60,
            _ => 300,
        };
        return TimeSpan.FromSeconds(seconds);
    }

    public async ValueTask DisposeAsync()
    {
        _channel.Writer.TryComplete();
        _cancellation.Cancel();
        try
        {
            await _worker.ConfigureAwait(false);
        }
        catch (OperationCanceledException)
        {
        }
        while (_channel.Reader.TryRead(out var queuedEvent))
        {
            await PersistAsync(queuedEvent, CancellationToken.None).ConfigureAwait(false);
        }
        _httpClient.Dispose();
        _diskGate.Dispose();
        _cancellation.Dispose();
    }
}
