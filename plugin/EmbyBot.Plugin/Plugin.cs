using MediaBrowser.Common;
using MediaBrowser.Common.Plugins;
using MediaBrowser.Controller.Plugins;
using MediaBrowser.Model.Plugins;

namespace EmbyBot.Plugin;

public sealed class Plugin : BasePluginSimpleUI<PluginOptions>
{
    private const string PasswordMask = "********";

    public Plugin(IApplicationHost applicationHost)
        : base(applicationHost)
    {
    }

    public override string Name => "EmbyBot";

    public override string Description => "监控 Emby 登录与播放轨迹，并推送到 Telegram。";

    public override Guid Id => Guid.Parse("6f803920-5a5d-4d73-b2a5-f87d9180d4ea");

    public PluginOptions CurrentOptions => GetOptions();

    protected override PluginOptions OnBeforeShowUI(PluginOptions options)
    {
        // 返回副本，防止设置页的星号覆盖插件正在使用的真实密钥。
        return new PluginOptions
        {
            Enabled = options.Enabled,
            ReceiverUrl = options.ReceiverUrl,
            SharedKey = string.IsNullOrWhiteSpace(options.SharedKey)
                ? string.Empty
                : PasswordMask,
            ServerName = options.ServerName,
            ProgressIntervalSeconds = options.ProgressIntervalSeconds,
        };
    }

    protected override bool OnOptionsSaving(PluginOptions options)
    {
        if (options.SharedKey == PasswordMask)
        {
            options.SharedKey = GetOptions().SharedKey;
        }

        if (options.Enabled)
        {
            ValidateOptions(options);
        }
        return true;
    }

    private static void ValidateOptions(PluginOptions options)
    {
        if (!Uri.TryCreate(options.ReceiverUrl, UriKind.Absolute, out var endpoint)
            || endpoint.Scheme is not ("http" or "https"))
        {
            throw new InvalidOperationException("接收地址必须是完整的 HTTP 或 HTTPS 地址。");
        }

        byte[] key;
        try
        {
            key = Convert.FromBase64String(options.SharedKey);
        }
        catch (FormatException exception)
        {
            throw new InvalidOperationException("共享密钥不是有效的 Base64 字符串。", exception);
        }

        if (key.Length != 32)
        {
            throw new InvalidOperationException("共享密钥解码后必须正好是 32 字节。");
        }

        if (options.ProgressIntervalSeconds is < 1 or > 60)
        {
            throw new InvalidOperationException("普通进度发送间隔必须在 1 到 60 秒之间。");
        }
    }
}
