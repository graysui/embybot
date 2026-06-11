# EmbyBot v0.1.0

第一个可直接安装的公开版本。

## 下载哪个文件

- `EmbyBot.Plugin.dll`：Emby Server 插件，适配 Emby `4.9.1.90`。
- `embybot-linux-v0.1.0.zip`：推荐下载，包含 Linux 一键安装脚本和 Python wheel。
- `embybot-0.1.0-py3-none-any.whl`：供熟悉 Python 的用户手动安装。
- `SHA256SUMS.txt`：文件完整性校验值。

## 主要功能

- 记录账号、登录设备和来源 IP。
- 记录播放账号、设备、IP 和媒体信息。
- 记录暂停、继续、跳转、倍速和停止事件。
- 汇总一个视频内的完整观看区间。
- 每个 Emby 账号可以单独选择监控内容。
- Telegram Bot 查询当前播放、历史轨迹和系统状态。
- 插件离线、恢复以及 Python 服务启动、异常退出通知。
- Python 服务由 systemd 后台运行、开机启动并在异常退出后自动重启。

## 环境要求

- Emby Server `4.9.1.90`
- Linux 通知服务器
- Python `3.12` 或更高版本
- 通知服务器可以访问 Telegram API 和 Python Package Index

本版本不需要 Docker，也不需要用户自行编译插件。
