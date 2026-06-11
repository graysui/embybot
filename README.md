# EmbyBot

Emby 播放监控 → Telegram 通知系统，由两部分组成：

- **Emby 插件**（C#）：监听播放事件，加密后推送到 Python 服务
- **Python 服务**（Linux）：接收事件、记录轨迹、发送 Telegram 通知

## 架构

```
Emby Server
  └─ EmbyBot.Plugin (C#)
       │  加密 HTTP POST
       ▼
  Python 服务 :8765
       │  保存播放记录
       ▼
  SQLite + Telegram Bot
```

---

## 快速开始

### 1. 准备 Telegram Bot

1. 在 Telegram 找 [@BotFather](https://t.me/BotFather)，创建 Bot，获得 Token
2. 找 [@userinfobot](https://t.me/userinfobot)，获得你的数字用户 ID

### 2. 部署 Python 服务（Linux）

```bash
git clone <repo-url> /opt/embybot-src
cd /opt/embybot-src

# 生成共享密钥（插件与服务必须使用同一个密钥）
python3 scripts/generate_shared_key.py

# 一键安装，首次运行会创建配置文件后退出
sudo bash scripts/install_linux.sh
```

填写 `/etc/embybot/embybot.env`：

```env
EMBYBOT_SHARED_KEY=上面生成的密钥
EMBYBOT_TELEGRAM_BOT_TOKEN=BotFather给的Token
EMBYBOT_TELEGRAM_ADMIN_USER_ID=你的数字用户ID
```

再次运行安装脚本启动服务：

```bash
sudo bash scripts/install_linux.sh
curl http://localhost:8765/health  # {"status":"ok"}
```

### 3. 安装 Emby 插件

1. 编译插件：

   ```bash
   cd plugin
   dotnet publish EmbyBot.Plugin/EmbyBot.Plugin.csproj -c Release
   ```

2. 将 `plugin/EmbyBot.Plugin/bin/Release/net8.0/publish/` 下的 dll 复制到 Emby 插件目录（通常为 `/var/lib/embyserver/plugins/`）

3. 重启 Emby Server，在后台 → 插件 → EmbyBot 填写：
   - **服务地址**：`http://<Python服务IP>:8765`
   - **共享密钥**：与 `EMBYBOT_SHARED_KEY` 相同的值

### 4. 本地开发（Windows）

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e ".[dev]"
.\.venv\Scripts\python.exe scripts\generate_shared_key.py
copy .env.example .env   # 填写密钥、Token、用户ID
.\.venv\Scripts\embybot.exe
```

访问 `http://localhost:8765/health` 确认正常。

---

## 配置项

| 变量 | 说明 | 默认值 |
|------|------|--------|
| `EMBYBOT_SHARED_KEY` | 插件与服务共享的加密密钥（必填） | — |
| `EMBYBOT_TELEGRAM_BOT_TOKEN` | Telegram Bot Token（必填） | — |
| `EMBYBOT_TELEGRAM_ADMIN_USER_ID` | 接收通知的用户 ID（必填） | — |
| `EMBYBOT_DATABASE_URL` | SQLite 数据库路径 | `sqlite+aiosqlite:///./runtime/embybot.db` |
| `EMBYBOT_PORT` | 服务监听端口 | `8765` |
| `EMBYBOT_PLUGIN_OFFLINE_SECONDS` | 插件心跳超时判定离线（秒） | `90` |
| `EMBYBOT_HISTORY_RETENTION_DAYS` | 播放记录保留天数 | `30` |

> `.env` 和 `/etc/embybot/embybot.env` 含密钥，已被 Git 忽略，**不要提交到仓库**。

---

## 常用命令

```bash
systemctl status embybot        # 查看服务状态
journalctl -u embybot -f        # 实时日志
sudo systemctl restart embybot  # 重启服务
```
