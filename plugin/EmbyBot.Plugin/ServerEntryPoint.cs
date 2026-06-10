using EmbyBot.Plugin.Models;
using EmbyBot.Plugin.Services;
using MediaBrowser.Common;
using MediaBrowser.Controller.Library;
using MediaBrowser.Controller.Plugins;
using MediaBrowser.Controller.Session;
using MediaBrowser.Model.Dto;
using MediaBrowser.Model.Logging;

namespace EmbyBot.Plugin;

public sealed class ServerEntryPoint : IServerEntryPoint
{
    private readonly ISessionManager _sessionManager;
    private readonly IApplicationHost _applicationHost;
    private readonly Plugin _plugin;
    private readonly ILogger _logger;
    private readonly EventDispatcher _dispatcher;
    private readonly ProgressLimiter _progressLimiter = new();
    private readonly ProgressChangeDetector _changeDetector = new();
    private readonly CancellationTokenSource _cancellation = new();
    private readonly Task _heartbeatTask;

    public ServerEntryPoint(
        ISessionManager sessionManager,
        IApplicationHost applicationHost,
        ILogManager logManager
    )
    {
        _sessionManager = sessionManager;
        _applicationHost = applicationHost;
        _plugin = applicationHost.Plugins.OfType<Plugin>().Single();
        _logger = logManager.GetLogger("EmbyBot");
        _dispatcher = new EventDispatcher(_plugin, _logger);

        _sessionManager.SessionStarted += OnSessionStarted;
        _sessionManager.PlaybackStart += OnPlaybackStart;
        _sessionManager.PlaybackProgress += OnPlaybackProgress;
        _sessionManager.PlaybackStopped += OnPlaybackStopped;
        _heartbeatTask = Task.Run(() => HeartbeatLoopAsync(_cancellation.Token));
        _logger.Info("EmbyBot 插件事件监听已启动。");
    }

    private void OnSessionStarted(object? sender, SessionEventArgs eventArgs)
    {
        var session = eventArgs.SessionInfo;
        if (!ShouldCapture(session))
        {
            return;
        }

        _dispatcher.Enqueue(
            BuildBaseEvent("login", session) with
            {
                PositionTicks = null,
                PlaybackRate = 1.0,
            },
            important: true
        );
    }

    private void OnPlaybackStart(object? sender, PlaybackProgressEventArgs eventArgs)
    {
        if (!ShouldCapture(eventArgs.Session))
        {
            return;
        }

        var payload = BuildPlaybackEvent("playback_start", eventArgs);
        _changeDetector.IsKeyChange(
            payload.PlaySessionId!,
            payload.PositionTicks ?? 0,
            payload.IsPaused,
            payload.PlaybackRate,
            payload.OccurredAt
        );
        _progressLimiter.ShouldSend(
            payload.PlaySessionId!,
            _plugin.CurrentOptions.ProgressIntervalSeconds,
            true
        );
        _dispatcher.Enqueue(payload, important: true);
    }

    private void OnPlaybackProgress(object? sender, PlaybackProgressEventArgs eventArgs)
    {
        if (!ShouldCapture(eventArgs.Session))
        {
            return;
        }

        var payload = BuildPlaybackEvent("playback_progress", eventArgs);
        var isKeyChange = _changeDetector.IsKeyChange(
            payload.PlaySessionId!,
            payload.PositionTicks ?? 0,
            payload.IsPaused,
            payload.PlaybackRate,
            payload.OccurredAt
        );
        if (
            _progressLimiter.ShouldSend(
                payload.PlaySessionId!,
                _plugin.CurrentOptions.ProgressIntervalSeconds,
                isKeyChange
            )
        )
        {
            _dispatcher.Enqueue(payload, important: isKeyChange);
        }
    }

    private void OnPlaybackStopped(object? sender, PlaybackStopEventArgs eventArgs)
    {
        if (!ShouldCapture(eventArgs.Session))
        {
            return;
        }

        var payload = BuildPlaybackEvent("playback_stop", eventArgs);
        _dispatcher.Enqueue(payload, important: true);
        _progressLimiter.Remove(payload.PlaySessionId!);
        _changeDetector.Remove(payload.PlaySessionId!);
    }

    private bool ShouldCapture(SessionInfo? session) =>
        _plugin.CurrentOptions.Enabled
        && session is not null
        && !string.IsNullOrWhiteSpace(session.UserId)
        && !string.IsNullOrWhiteSpace(session.UserName);

    private EmbyBotEvent BuildPlaybackEvent(
        string eventType,
        PlaybackProgressEventArgs eventArgs
    )
    {
        var session = eventArgs.Session;
        var item = eventArgs.PlaySession?.NowPlayingItem ?? session.NowPlayingItem;
        return BuildBaseEvent(eventType, session) with
        {
            PlaySessionId = eventArgs.PlaySessionId,
            ItemId = item?.Id,
            ItemName = item?.Name,
            ItemType = item?.Type,
            SeriesName = item?.SeriesName,
            SeasonNumber = item?.ParentIndexNumber,
            EpisodeNumber = item?.IndexNumber,
            ProductionYear = item?.ProductionYear,
            RuntimeTicks = item?.RunTimeTicks,
            PositionTicks = eventArgs.PlaybackPositionTicks,
            IsPaused = eventArgs.IsPaused,
            PlaybackRate = GetPlaybackRate(eventArgs.PlaySession, session),
            ProgressEvent = eventArgs.EventName.ToString(),
        };
    }

    private EmbyBotEvent BuildPlaybackEvent(
        string eventType,
        PlaybackStopEventArgs eventArgs
    )
    {
        var session = eventArgs.Session;
        var item = eventArgs.PlaySession?.NowPlayingItem ?? session.NowPlayingItem;
        return BuildBaseEvent(eventType, session) with
        {
            PlaySessionId = eventArgs.PlaySessionId,
            ItemId = item?.Id,
            ItemName = item?.Name,
            ItemType = item?.Type,
            SeriesName = item?.SeriesName,
            SeasonNumber = item?.ParentIndexNumber,
            EpisodeNumber = item?.IndexNumber,
            ProductionYear = item?.ProductionYear,
            RuntimeTicks = item?.RunTimeTicks,
            PositionTicks = eventArgs.PlaybackPositionTicks,
            IsPaused = eventArgs.IsPaused,
            PlaybackRate = GetPlaybackRate(eventArgs.PlaySession, session),
            PlayedToCompletion = eventArgs.PlayedToCompletion,
        };
    }

    private EmbyBotEvent BuildBaseEvent(string eventType, SessionInfo session) =>
        new()
        {
            EventType = eventType,
            OccurredAt = DateTimeOffset.UtcNow,
            ServerId = _applicationHost.SystemId,
            ServerName = _plugin.CurrentOptions.ServerName,
            ServerVersion = _applicationHost.ApplicationVersion.ToString(),
            SessionId = session.Id,
            UserId = session.UserId,
            Username = session.UserName,
            DeviceId = session.DeviceId,
            DeviceName = session.DeviceName,
            ClientName = session.Client,
            RemoteIp = session.RemoteEndPoint?.ToString(),
        };

    private static double GetPlaybackRate(PlaySessionInfo? playSession, SessionInfo session)
    {
        var rate = playSession?.PlayState?.PlaybackRate ?? session.PlayState?.PlaybackRate;
        return rate.GetValueOrDefault(1.0);
    }

    private async Task HeartbeatLoopAsync(CancellationToken cancellationToken)
    {
        while (!cancellationToken.IsCancellationRequested)
        {
            try
            {
                if (_plugin.CurrentOptions.Enabled)
                {
                    _dispatcher.Enqueue(
                        new EmbyBotEvent
                        {
                            EventType = "heartbeat",
                            ServerId = _applicationHost.SystemId,
                            ServerName = _plugin.CurrentOptions.ServerName,
                            ServerVersion = _applicationHost.ApplicationVersion.ToString(),
                            PluginVersion = typeof(Plugin).Assembly.GetName().Version?.ToString(),
                            QueueSize = _dispatcher.PendingFileCount,
                        }
                    );
                }

                await Task.Delay(TimeSpan.FromSeconds(30), cancellationToken)
                    .ConfigureAwait(false);
            }
            catch (OperationCanceledException) when (cancellationToken.IsCancellationRequested)
            {
                break;
            }
            catch (Exception exception)
            {
                _logger.ErrorException("EmbyBot 心跳任务异常。", exception);
                await Task.Delay(TimeSpan.FromSeconds(30), cancellationToken)
                    .ConfigureAwait(false);
            }
        }
    }

    public void Run()
    {
        // Emby 4.9 通过构造函数完成事件注册，Run 保留为空即可。
    }

    public void Dispose()
    {
        _sessionManager.SessionStarted -= OnSessionStarted;
        _sessionManager.PlaybackStart -= OnPlaybackStart;
        _sessionManager.PlaybackProgress -= OnPlaybackProgress;
        _sessionManager.PlaybackStopped -= OnPlaybackStopped;
        _cancellation.Cancel();
        try
        {
            _heartbeatTask.GetAwaiter().GetResult();
            _dispatcher.DisposeAsync().AsTask().GetAwaiter().GetResult();
        }
        catch (OperationCanceledException)
        {
        }
        _cancellation.Dispose();
        _logger.Info("EmbyBot 插件事件监听已停止。");
    }
}
