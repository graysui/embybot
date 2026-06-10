using System.ComponentModel;
using Emby.Web.GenericEdit;
using MediaBrowser.Model.Attributes;

namespace EmbyBot.Plugin;

public sealed class PluginOptions : EditableOptionsBase
{
    public override string EditorTitle => "EmbyBot 通知插件";

    public override string EditorDescription =>
        "把登录和播放事件加密后发送到独立的 EmbyBot Python 服务。";

    [DisplayName("启用插件")]
    [Description("关闭后不再采集和发送事件。")]
    public bool Enabled { get; set; } = true;

    [DisplayName("Python 服务接收地址")]
    [Description("例如：http://通知服务器IP:8765/api/v1/events")]
    public string ReceiverUrl { get; set; } = string.Empty;

    [DisplayName("共享密钥")]
    [Description("与 Python 服务 EMBYBOT_SHARED_KEY 完全相同的 Base64 字符串。")]
    [IsPassword]
    public string SharedKey { get; set; } = string.Empty;

    [DisplayName("服务器显示名称")]
    [Description("显示在 Telegram 连通性通知中，例如：客厅 Emby。")]
    public string ServerName { get; set; } = "Emby Server";

    [DisplayName("普通进度发送间隔（秒）")]
    [Description("暂停、继续、跳转、停止等关键变化不受此间隔限制。")]
    public int ProgressIntervalSeconds { get; set; } = 5;
}
