# 安装说明

本文是简版安装清单。第一次部署建议阅读：

[EmbyBot 完整使用手册](user-guide.md)

## 一、准备 Telegram Bot

1. 在 Telegram 中联系 `@BotFather`。
2. 发送 `/newbot`，按提示创建 Bot。
3. 保存 Bot Token。
4. 获取自己的 Telegram 数字用户 ID，并写入配置。

Bot 只允许这个数字用户 ID 操作。其他人无法查看 Emby 记录。

## 二、安装 Python 通知服务

通知服务器需要 Linux、Python 3.12 或更高版本，以及能访问 Telegram API 的网络。

### 1. 生成共享密钥

在项目目录运行：

```bash
python3 scripts/generate_shared_key.py
```

保存输出结果。这个密钥稍后要同时填入 Python 服务和 Emby 插件。

### 2. 首次安装

```bash
sudo bash scripts/install_linux.sh
```

第一次运行会创建：

```text
/etc/embybot/embybot.env
```

打开它并填写：

```bash
sudo nano /etc/embybot/embybot.env
```

最重要的三项：

```text
EMBYBOT_SHARED_KEY=刚才生成的共享密钥
EMBYBOT_TELEGRAM_BOT_TOKEN=BotFather提供的Token
EMBYBOT_TELEGRAM_ADMIN_USER_ID=你的Telegram数字用户ID
```

填写后再次运行安装脚本：

```bash
sudo bash scripts/install_linux.sh
```

### 3. 检查运行状态

```bash
sudo systemctl status embybot
sudo journalctl -u embybot -f
```

在浏览器中访问：

```text
http://通知服务器IP:8765/health
```

看到以下内容表示 Python 服务正常：

```json
{"status":"ok","version":"0.1.0"}
```

### 4. 开放防火墙端口

如果 Linux 使用 UFW：

```bash
sudo ufw allow 8765/tcp
```

由于当前使用公网 HTTP，端口只传输 AES-256-GCM 密文，但仍建议在云服务商防火墙中
只允许 Emby 服务器 IP 访问 `8765` 端口。

## 三、构建 Emby 插件

在装有 .NET 8 SDK 的电脑上运行：

```powershell
.\scripts\build_plugin.ps1
```

生成文件：

```text
dist\EmbyBot.Plugin.dll
```

## 四、安装 Emby 插件

1. 在 Emby 管理后台查看“数据目录”位置。
2. 找到数据目录下面的 `plugins` 文件夹。
3. 将 `EmbyBot.Plugin.dll` 放进该文件夹。
4. 重启 Emby Server。
5. 打开 Emby 管理后台的“插件”，进入 `EmbyBot` 设置。

填写：

```text
Python 服务接收地址：
http://通知服务器公网IP:8765/api/v1/events

共享密钥：
与 /etc/embybot/embybot.env 中完全相同

服务器显示名称：
例如“家庭 Emby”
```

保存后再次重启 Emby。

## 五、验证连接

1. 启动后等待约 30 秒。
2. Telegram 应收到“EmbyBot 服务已启动”或“Emby 插件连接已恢复”。
3. 给 Bot 发送 `/menu`。
4. 打开“系统状态”，确认 Emby 插件为在线。
5. 使用一个 Emby 账号播放视频。
6. 在“账号监控”中找到该账号并开启需要的通知项目。

新发现的账号默认关闭全部通知，这是为了避免第一次运行时刷屏。

## 六、常用维护命令

```bash
# 重启 Python 服务
sudo systemctl restart embybot

# 查看最近 100 行日志
sudo journalctl -u embybot -n 100 --no-pager

# 实时查看日志
sudo journalctl -u embybot -f

# 停止服务
sudo systemctl stop embybot
```

数据库位于：

```text
/var/lib/embybot/embybot.db
```

项目不会使用或修改 `data/` 目录。
