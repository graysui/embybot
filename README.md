# EmbyBot

通过 Emby 插件采集账号、设备、IP 和播放轨迹，再由 Python 服务发送 Telegram 通知。

支持 Emby Server `4.9.1.90`。普通用户可以直接下载构建好的插件和 Python 安装包，
不需要安装 .NET SDK，也不需要从源码编译。

## 主要功能

- 记录账号的新设备、新 IP 登录来源。
- 记录播放账号、播放设备、来源 IP 和媒体名称。
- 记录开始、暂停、继续、停止、进度跳转和倍速变化。
- 汇总一个视频内的观看区间，例如 `05:30 → 10:20`、跳转后 `15:30 → 20:15`。
- 每个 Emby 账号可以单独开启或关闭监控项目。
- Telegram 查询当前播放、最近历史和插件在线状态。
- 插件离线、恢复以及 Python 服务启动、异常退出通知。

## 直接下载安装

进入 [最新版本下载页面](https://github.com/graysui/embybot/releases/latest)，下载：

| 文件 | 用途 |
|---|---|
| `embybot-linux-v0.1.2.zip` | 推荐，Linux 通知服务完整安装包 |
| `EmbyBot.Plugin.dll` | Emby 插件 |
| `SHA256SUMS.txt` | 可选，用于检查下载文件是否完整 |

### 1. 安装 Python 通知服务

通知服务器需要 Linux 和 Python 3.10 或更高版本。

```bash
# 下载预构建安装包
wget https://github.com/graysui/embybot/releases/latest/download/embybot-linux-v0.1.2.zip

# 解压并进入安装包目录
unzip embybot-linux-v0.1.2.zip
cd embybot-linux-v0.1.2

# 生成共享密钥，保存屏幕上输出的内容
python3 generate_shared_key.py

# 第一次运行会创建配置文件
sudo bash install.sh
```

编辑配置：

```bash
sudo nano /etc/embybot/embybot.env
```

只需要重点填写三项：

```env
EMBYBOT_SHARED_KEY=刚才生成的共享密钥
EMBYBOT_TELEGRAM_BOT_TOKEN=BotFather给你的Token
EMBYBOT_TELEGRAM_ADMIN_USER_ID=你的Telegram数字用户ID
```

保存后再次安装：

```bash
sudo bash install.sh
curl http://127.0.0.1:8765/health
```

看到 `{"status":"ok","version":"0.1.2"}` 表示服务正常。

安装脚本会把 Python 程序注册成 `systemd` 服务：它会在后台持续运行、开机自动启动，
意外退出后等待 5 秒自动重启。关闭 SSH 窗口不会影响服务。

### 2. 安装 Emby 插件

1. 下载 [`EmbyBot.Plugin.dll`](https://github.com/graysui/embybot/releases/latest/download/EmbyBot.Plugin.dll)。
2. 把 DLL 放进 Emby 数据目录下面的 `plugins` 文件夹。
3. 重启 Emby Server。
4. 在 Emby 后台打开 `EmbyBot` 插件设置。
5. 服务地址填写 `http://通知服务器IP:8765/api/v1/events`。
6. 共享密钥填写与 `/etc/embybot/embybot.env` 完全相同的值。
7. 保存设置并再次重启 Emby。

插件每 30 秒发送一次心跳。稍等片刻后，给 Bot 发送 `/menu`，在“系统状态”中应看到插件在线。

## 文档

- [简版安装说明](docs/installation.md)
- [完整使用和故障排查手册](docs/user-guide.md)
- [系统设计文档](docs/superpowers/specs/2026-06-10-emby-telegram-monitor-design.md)

## 架构

```text
Emby Server
  └─ EmbyBot.Plugin
       │  AES-256-GCM 加密事件
       ▼
  Python 服务 :8765
       ├─ SQLite 播放记录
       └─ Telegram Bot 通知
```

## 常用维护命令

```bash
sudo systemctl status embybot        # 查看服务状态
sudo journalctl -u embybot -f        # 实时查看日志
sudo systemctl restart embybot       # 重启服务
```

配置保存在 `/etc/embybot/embybot.env`，数据库保存在
`/var/lib/embybot/embybot.db`。重新运行新版安装包不会删除这两个文件。

## 从源码开发

下面内容只面向开发者，普通用户不需要执行。

```powershell
# 构建 Emby 插件
.\scripts\build_plugin.ps1

# 生成 Linux Release ZIP 和校验文件
.\scripts\build_release.ps1
```

```powershell
# Windows 本地运行 Python 服务
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e ".[dev]"
copy .env.example .env
.\.venv\Scripts\embybot.exe
```

> `.env` 和 `/etc/embybot/embybot.env` 包含密钥与 Token，请勿提交到 Git。

## 许可证

[MIT License](LICENSE)
