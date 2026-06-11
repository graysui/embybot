# EmbyBot 简版安装说明

这份说明使用 GitHub Release 中已经构建好的文件。普通用户不需要下载源码，也不需要编译。

## 一、准备 Telegram Bot

1. 在 Telegram 联系 `@BotFather`。
2. 发送 `/newbot`，按提示创建 Bot。
3. 保存 Bot Token，它相当于 Bot 的密码。
4. 联系 `@userinfobot`，获取自己的 Telegram 数字用户 ID。
5. 给刚创建的 Bot 发送一次 `/start`。

## 二、安装 Python 通知服务

通知服务器需要：

- Linux，推荐 Ubuntu 24.04。
- Python 3.10 或更高版本。
- 可以访问 `https://api.telegram.org`。
- 可以访问 Python Package Index，以便安装 wheel 的依赖。

Ubuntu 可以先安装基础工具：

```bash
sudo apt update
sudo apt install -y python3 python3-venv python3-pip wget unzip curl
```

下载并解压：

```bash
wget https://github.com/graysui/embybot/releases/latest/download/embybot-linux-v0.1.2.zip
unzip embybot-linux-v0.1.2.zip
cd embybot-linux-v0.1.2
```

生成共享密钥：

```bash
python3 generate_shared_key.py
```

请保存输出结果。这个密钥就像插件和通知服务共同使用的“暗号”，两边必须完全相同。

第一次运行安装脚本：

```bash
sudo bash install.sh
```

脚本会创建 `/etc/embybot/embybot.env`，然后提示你填写配置：

```bash
sudo nano /etc/embybot/embybot.env
```

填写下面三项：

```env
EMBYBOT_SHARED_KEY=刚才生成的共享密钥
EMBYBOT_TELEGRAM_BOT_TOKEN=BotFather给你的Token
EMBYBOT_TELEGRAM_ADMIN_USER_ID=你的Telegram数字用户ID
```

在 nano 中按 `Ctrl+O` 保存，按 Enter 确认，再按 `Ctrl+X` 退出。

第二次运行安装脚本：

```bash
sudo bash install.sh
```

检查是否正常：

```bash
curl http://127.0.0.1:8765/health
sudo systemctl status embybot --no-pager
```

健康接口返回下面内容即为成功：

```json
{"status":"ok","version":"0.1.2"}
```

Python 程序由 Linux 的 `systemd` 在后台管理：

- 关闭 SSH 窗口后仍会继续运行。
- Linux 重启后会自动启动。
- 程序意外退出后等待 5 秒自动重启。
- 使用 `sudo systemctl stop embybot` 可以主动停止，不会被强行拉起。

## 三、安装 Emby 插件

从 [最新版本下载页面](https://github.com/graysui/embybot/releases/latest) 下载
`EmbyBot.Plugin.dll`。

1. 登录 Emby 管理后台，找到服务器的“数据目录”。
2. 打开数据目录下面的 `plugins` 文件夹。
3. 把 `EmbyBot.Plugin.dll` 放进去。
4. 重启 Emby Server。
5. 在 Emby 后台打开 `EmbyBot` 插件设置。

插件设置填写：

```text
启用插件：开启

Python 服务接收地址：
http://通知服务器IP:8765/api/v1/events

共享密钥：
与 /etc/embybot/embybot.env 中完全相同

服务器显示名称：
例如“家庭 Emby”
```

保存后再次重启 Emby。

## 四、第一次测试

1. Python 服务启动后，Telegram 应收到服务启动通知。
2. 等待约 30 秒，让插件发送心跳。
3. 给 Bot 发送 `/menu`。
4. 打开“系统状态”，检查插件是否在线。
5. 用一个 Emby 账号登录并播放视频。
6. 在 Telegram 的“账号监控”中找到这个账号。
7. 开启需要的登录、播放或完整轨迹通知。

新账号默认关闭全部通知，目的是避免第一次运行时刷屏。

## 五、升级

升级 Python 服务：

1. 下载并解压新版 `embybot-linux-v版本号.zip`。
2. 在新版目录运行 `sudo bash install.sh`。
3. 原配置和数据库会保留。

升级 Emby 插件：

1. 下载新版 `EmbyBot.Plugin.dll`。
2. 覆盖 Emby `plugins` 文件夹中的旧 DLL。
3. 重启 Emby。

## 六、常用命令

```bash
sudo systemctl status embybot             # 查看服务状态
sudo systemctl restart embybot            # 重启服务
sudo journalctl -u embybot -f             # 实时日志
sudo journalctl -u embybot -n 100 --no-pager  # 最近 100 行日志
```

配置文件：

```text
/etc/embybot/embybot.env
```

数据库：

```text
/var/lib/embybot/embybot.db
```

更详细的防火墙、Telegram 菜单、播放轨迹和故障排查说明，请阅读
[完整使用手册](user-guide.md)。
