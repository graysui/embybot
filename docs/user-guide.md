# EmbyBot 完整使用手册

这份手册面向第一次部署服务的用户。所有步骤按顺序执行，每一步都附带检查方法。

项目由两部分组成：

- **Emby 插件**：安装在 Emby Server 中，负责采集登录和播放事件。
- **Python 服务**：安装在另一台 Linux 服务器，负责保存记录和发送 Telegram 消息。

可以把它理解为：

```text
Emby 插件 = 观察员
Python 服务 = 记录员
Telegram Bot = 通知窗口
```

## 目录

1. [功能说明](#一功能说明)
2. [部署前准备](#二部署前准备)
3. [创建 Telegram Bot](#三创建-telegram-bot)
4. [生成共享密钥](#四生成共享密钥)
5. [部署 Python 服务](#五部署-python-服务)
6. [检查网络和防火墙](#六检查网络和防火墙)
7. [构建 Emby 插件](#七构建-emby-插件)
8. [安装和配置 Emby 插件](#八安装和配置-emby-插件)
9. [第一次联调](#九第一次联调)
10. [使用 Telegram 菜单](#十使用-telegram-菜单)
11. [通知和轨迹说明](#十一通知和轨迹说明)
12. [配置项说明](#十二配置项说明)
13. [日常维护](#十三日常维护)
14. [升级](#十四升级)
15. [备份与恢复](#十五备份与恢复)
16. [常见故障](#十六常见故障)
17. [安全建议](#十七安全建议)
18. [卸载](#十八卸载)

## 一、功能说明

当前版本支持：

- 成功登录来源通知。
- 账号、设备名称、设备 ID 和来源 IP 记录。
- 开始播放、暂停、继续、停止播放。
- 进度跳转记录。
- 倍速变化记录。
- 完整观看区间记录。
- 当前播放查询。
- 最近播放历史查询。
- 插件在线、离线和恢复通知。
- Python 服务启动和异常退出通知。
- 每个 Emby 账号单独设置监控项目。
- 历史记录自动保留 30 天。

当前版本不包含：

- 登录失败通知。
- 登出通知。
- 转码状态。
- 网页管理后台。
- Telegram 群组通知。
- Docker 部署。

## 二、部署前准备

### 2.1 需要两台服务器

| 服务器 | 用途 | 必要条件 |
|---|---|---|
| Emby 服务器 | 运行 Emby 和 C# 插件 | Emby Server `4.9.1.90`，有管理员权限 |
| 通知服务器 | 运行 Python 服务 | 推荐 Ubuntu 24.04，Python 3.12 或更高 |

两台服务器可以不在同一个网络，但 Emby 服务器必须能访问：

```text
http://通知服务器IP:8765
```

通知服务器还必须能访问：

```text
https://api.telegram.org
```

### 2.2 推荐的通知服务器环境

推荐使用：

```text
Ubuntu 24.04 LTS
Python 3.12+
至少 1 核 CPU
至少 512 MB 内存
至少 1 GB 可用磁盘
```

本项目数据量不大。正常家庭使用时，SQLite 数据库通常只占少量空间。

### 2.3 检查 Python 版本

在通知服务器运行：

```bash
# 查看 Python 版本
python3 --version
```

需要看到 `Python 3.12` 或更高版本。

如果版本低于 3.12，请先升级操作系统的 Python。不要删除系统自带 Python。

### 2.4 安装 Linux 基础工具

Ubuntu 24.04 可以执行：

```bash
# 更新软件包索引
sudo apt update

# 安装 Python 虚拟环境、Git、文件同步、下载和解压工具
sudo apt install -y python3 python3-venv python3-pip git rsync curl unzip
```

## 三、创建 Telegram Bot

### 3.1 使用 BotFather 创建 Bot

1. 在 Telegram 搜索 `@BotFather`。
2. 打开对话，发送：

   ```text
   /newbot
   ```

3. 按提示填写 Bot 显示名称。
4. 再填写以 `bot` 结尾的用户名，例如：

   ```text
   my_emby_notice_bot
   ```

5. BotFather 会返回一段 Token，例如：

   ```text
   1234567890:AAExampleToken
   ```

这段 Token 相当于 Bot 的密码，不要发给别人，也不要提交到 Git。

### 3.2 获取自己的 Telegram 用户 ID

最简单的方法：

1. 在 Telegram 搜索 `@userinfobot`。
2. 给它发送任意消息。
3. 记录返回的数字 ID。

示例：

```text
Id: 123456789
```

项目只允许这个用户 ID 操作 Bot。即使别人找到你的 Bot，也看不到播放记录。

### 3.3 先给自己创建的 Bot 发消息

找到刚创建的 Bot，点击“开始”或发送：

```text
/start
```

此时 Bot 还没有连接 Python 服务，所以可能暂时没有回复。这是正常的。

## 四、生成共享密钥

共享密钥用于加密 Emby 插件发往 Python 服务的数据。

它就像“两台服务器共同知道的暗号”：

- Emby 插件用它加密。
- Python 服务用它解密。
- 两边必须完全一致。

在项目目录运行：

```bash
# 生成随机的 32 字节 AES-256 密钥
python3 scripts/generate_shared_key.py
```

会得到类似：

```text
HhHkExampleBase64KeyDoNotUseThisValue1234567890=
```

请临时保存在安全位置。后面需要填写两次：

1. Linux 的 `/etc/embybot/embybot.env`。
2. Emby 后台的插件设置。

不要手工修改密钥中的字符，也不要在前后加空格。

## 五、部署 Python 服务

### 5.1 把项目上传到通知服务器

如果项目还没有远程 Git 仓库，可以在 Windows 项目目录运行：

```powershell
# 把当前 Git 提交打包为 zip，不包含 .venv、密钥和编译缓存
git archive --format=zip --output=embybot-source.zip HEAD

# 上传到通知服务器；请替换用户名和服务器 IP
scp .\embybot-source.zip root@通知服务器IP:/tmp/
```

然后登录通知服务器：

```bash
# 登录通知服务器
ssh root@通知服务器IP

# 建立临时源码目录
mkdir -p /tmp/embybot-src

# 解压源码
unzip /tmp/embybot-source.zip -d /tmp/embybot-src

# 进入源码目录
cd /tmp/embybot-src
```

如果以后把项目放到了 GitHub 或其他 Git 服务，也可以直接：

```bash
# 把地址替换为你的真实仓库地址
git clone 你的仓库地址 /tmp/embybot-src

# 进入源码目录
cd /tmp/embybot-src
```

### 5.2 第一次运行安装脚本

```bash
# 创建系统用户、程序目录和配置模板
sudo bash scripts/install_linux.sh
```

第一次运行通常会显示：

```text
已创建 /etc/embybot/embybot.env，请填写配置后再次运行本脚本。
```

这是正常流程，不是安装失败。

安装脚本会创建：

```text
/opt/embybot                 程序文件
/opt/embybot/.venv           Python 虚拟环境
/etc/embybot/embybot.env     配置和密钥
/var/lib/embybot             SQLite 数据库和运行数据
```

### 5.3 编辑配置

运行：

```bash
# 使用 nano 编辑配置
sudo nano /etc/embybot/embybot.env
```

填写示例：

```env
# 第四步生成的共享密钥
EMBYBOT_SHARED_KEY=你的Base64共享密钥

# BotFather 提供的 Bot Token
EMBYBOT_TELEGRAM_BOT_TOKEN=你的BotToken

# 你的 Telegram 数字用户 ID
EMBYBOT_TELEGRAM_ADMIN_USER_ID=123456789

# SQLite 数据库保存位置；正式环境不要改成项目 data/ 目录
EMBYBOT_DATABASE_URL=sqlite+aiosqlite:////var/lib/embybot/embybot.db

# 监听所有网卡，让另一台 Emby 服务器可以连接
EMBYBOT_HOST=0.0.0.0

# HTTP 监听端口
EMBYBOT_PORT=8765

# 日志级别，正常使用 INFO 即可
EMBYBOT_LOG_LEVEL=INFO

# 加密请求最多允许相差 300 秒
EMBYBOT_REQUEST_MAX_AGE_SECONDS=300

# 90 秒收不到插件心跳，就判断插件离线
EMBYBOT_PLUGIN_OFFLINE_SECONDS=90

# 历史记录保存 30 天
EMBYBOT_HISTORY_RETENTION_DAYS=30

# 普通播放进度最多每 5 秒编辑一次 Telegram 消息
EMBYBOT_TELEGRAM_EDIT_INTERVAL_SECONDS=5
```

在 nano 中：

```text
Ctrl + O    保存
Enter       确认文件名
Ctrl + X    退出
```

### 5.4 检查配置文件权限

```bash
# 配置文件应该只有 root 可以读写
sudo chmod 600 /etc/embybot/embybot.env

# 查看权限
sudo ls -l /etc/embybot/embybot.env
```

预期类似：

```text
-rw------- 1 root root ...
```

### 5.5 再次运行安装脚本

```bash
# 安装依赖、注册 systemd 并启动服务
sudo bash scripts/install_linux.sh
```

安装脚本会自动：

1. 创建 `embybot` 系统用户。
2. 把程序复制到 `/opt/embybot`。
3. 创建 Python 虚拟环境。
4. 安装固定版本的 Python 依赖。
5. 安装 `systemd` 服务。
6. 设置开机启动。
7. 启动 EmbyBot。

### 5.6 检查服务状态

```bash
# 查看 systemd 状态
sudo systemctl status embybot --no-pager
```

正常状态应包含：

```text
Active: active (running)
```

再测试健康接口：

```bash
# 在通知服务器本机测试 HTTP 服务
curl http://127.0.0.1:8765/health
```

正常返回：

```json
{"status":"ok","version":"0.1.0"}
```

## 六、检查网络和防火墙

### 6.1 只允许 Emby 服务器访问

当前使用公网 HTTP，但业务内容已经通过 `AES-256-GCM` 加密。

仍然建议只允许 Emby 服务器的公网 IP 访问端口。

使用 UFW 时：

```bash
# 先把 1.2.3.4 替换为 Emby 服务器的真实公网 IP
sudo ufw allow from 1.2.3.4 to any port 8765 proto tcp

# 查看防火墙规则
sudo ufw status numbered
```

不要在不需要时直接对全网开放：

```bash
# 不推荐：任何人都可以访问 8765 端口
sudo ufw allow 8765/tcp
```

如果使用云服务器，还要在云厂商“安全组”中添加相同的来源 IP 规则。

### 6.2 从 Emby 服务器测试

在 Emby 服务器上运行：

```bash
# 替换为通知服务器的公网 IP
curl http://通知服务器公网IP:8765/health
```

如果返回：

```json
{"status":"ok","version":"0.1.0"}
```

说明两台服务器网络已经打通。

如果连接超时，先检查：

1. 通知服务是否正在运行。
2. Linux 防火墙。
3. 云服务器安全组。
4. 填写的是不是通知服务器公网 IP。
5. 运营商或机房是否屏蔽了端口。

## 七、构建 Emby 插件

插件目标版本：

```text
Emby Server 4.9.1.90
.NET 8
```

### 7.1 安装 .NET 8 SDK

在 Windows PowerShell 运行：

```powershell
# 查看是否已经安装 .NET SDK
dotnet --version
```

如果显示 `8.x.x`，可以继续。

如果提示找不到命令，请安装 Microsoft .NET 8 SDK。注意是 **SDK**，不是只有 Runtime。

### 7.2 运行构建脚本

在项目根目录运行：

```powershell
# 编译插件，并复制到 dist 目录
.\scripts\build_plugin.ps1
```

成功后会生成：

```text
dist\EmbyBot.Plugin.dll
```

构建脚本会：

1. 优先使用项目中的 `.tools\dotnet\dotnet.exe`。
2. 如果项目内没有 SDK，则使用系统安装的 `dotnet`。
3. 使用 Release 模式编译。
4. 把最终 DLL 复制到 `dist`。

### 7.3 构建失败时检查

运行：

```powershell
# 确认 SDK 列表中存在 8.x
dotnet --list-sdks

# 直接编译插件，查看更完整的错误
dotnet build .\plugin\EmbyBot.Plugin\EmbyBot.Plugin.csproj -c Release
```

## 八、安装和配置 Emby 插件

### 8.1 找到 Emby 数据目录

不要盲目猜插件目录。最稳妥的方法：

1. 登录 Emby 管理后台。
2. 打开“控制台”或“服务器信息”。
3. 找到“数据目录”。
4. 在数据目录下面找到 `plugins` 文件夹。

结构通常类似：

```text
Emby 数据目录/
└── plugins/
```

不同安装方式路径可能不同，所以以后台显示的数据目录为准。

### 8.2 复制插件

将下面的文件：

```text
dist\EmbyBot.Plugin.dll
```

复制到：

```text
Emby 数据目录/plugins/EmbyBot.Plugin.dll
```

Linux 示例：

```bash
# 示例路径，请替换为你的真实 Emby 数据目录
sudo cp EmbyBot.Plugin.dll /真实数据目录/plugins/

# 确认 Emby 进程可以读取插件
sudo chmod 644 /真实数据目录/plugins/EmbyBot.Plugin.dll
```

### 8.3 重启 Emby

使用系统服务安装的 Emby，通常运行：

```bash
# 服务名可能是 emby-server 或 embyserver，请以实际环境为准
sudo systemctl restart emby-server
```

如果使用 Emby 后台提供的重启按钮，也可以直接使用。

### 8.4 打开插件设置

重启后：

1. 进入 Emby 管理后台。
2. 打开“插件”。
3. 找到 `EmbyBot`。
4. 打开设置页面。

填写：

```text
启用插件：
开启

Python 服务接收地址：
http://通知服务器公网IP:8765/api/v1/events

共享密钥：
与 /etc/embybot/embybot.env 中 EMBYBOT_SHARED_KEY 完全相同

服务器显示名称：
例如“家庭 Emby”

普通进度发送间隔：
5
```

注意，接收地址必须包含：

```text
/api/v1/events
```

错误示例：

```text
http://通知服务器IP:8765
```

正确示例：

```text
http://通知服务器IP:8765/api/v1/events
```

保存配置后，建议再次重启 Emby。

## 九、第一次联调

### 9.1 检查 Telegram 启动通知

Python 服务启动成功后，Telegram 应收到：

```text
🟢 EmbyBot 服务已启动
```

如果没收到，先查看：

```bash
# 查看最近 100 行 Python 服务日志
sudo journalctl -u embybot -n 100 --no-pager
```

### 9.2 等待插件心跳

插件每 30 秒发送一次心跳。

给 Bot 发送：

```text
/menu
```

点击：

```text
⚙️ 系统状态
```

正常应该看到：

```text
🟢 Emby 插件：在线
```

### 9.3 让 Emby 产生第一条账号记录

账号不会预先从 Emby 全量读取。它在插件发现登录或播放事件后自动出现。

操作步骤：

1. 用需要监控的账号登录 Emby。
2. 播放任意视频 10 秒以上。
3. 回到 Telegram。
4. 发送 `/menu`。
5. 打开“账号监控”。

此时应该看到该 Emby 账号。

### 9.4 开启监控项目

新发现的账号默认全部关闭，这是为了防止第一次安装时大量刷屏。

点击账号后，可以分别开启：

```text
新来源登录
开始播放
暂停 / 继续
进度跳转
倍速变化
播放结束
完整观看轨迹
```

建议第一次测试全部开启。

### 9.5 完整测试流程

可以按下面步骤测试：

1. 从视频 `05:30` 开始播放。
2. 看到 `10:20`。
3. 拖动到 `15:30`。
4. 看到 `20:15`。
5. 停止播放。

最终消息应类似：

```text
⏹ 播放结束 · 视频名称
👤 gray　📺 Apple TV
🌐 192.168.1.8
📍 20:15 / 01:40:00

👀 观看：05:30 → 10:20
↪️ 进度跳转：10:20 → 15:30
👀 观看：15:30 → 20:15

🔥 实际观看：9分35秒
```

## 十、使用 Telegram 菜单

Bot 支持两个命令：

```text
/start
/menu
```

两个命令都会打开主菜单。

### 10.1 账号监控

路径：

```text
/menu → 账号监控 → 选择账号
```

按钮含义：

| 按钮 | 说明 |
|---|---|
| `新来源登录` | 同一账号出现新设备或新 IP 时通知 |
| `开始播放` | 开始播放媒体时创建通知 |
| `暂停 / 继续` | 播放状态改变时立即更新 |
| `进度跳转` | 播放位置突然变化超过阈值时记录 |
| `倍速变化` | 1.0x、1.5x、2.0x 等速度变化 |
| `播放结束` | 正常停止或播放结束 |
| `完整观看轨迹` | 持续维护同一条播放轨迹消息 |

状态图标：

```text
✅ 已开启
❌ 已关闭
```

### 10.2 当前播放

路径：

```text
/menu → 当前播放
```

会显示：

- 正在播放的账号。
- 媒体名称。
- 播放或暂停状态。
- 设备名称。

### 10.3 历史记录

路径：

```text
/menu → 历史记录 → 选择账号 → 选择播放记录
```

每个账号菜单显示最近 10 条播放记录。

点进某条记录后，可以查看：

- 最后播放位置。
- 观看区间。
- 跳转区间。
- 暂停和继续。
- 倍速变化。
- 实际观看时长。

数据库会保留最近 30 天记录，但 Telegram 菜单每次只展示最新 10 条。

### 10.4 系统状态

路径：

```text
/menu → 系统状态
```

会显示：

- 插件在线或离线。
- 最后心跳时间。
- 插件积压事件数量。
- Telegram 最近发送状态。
- Python 服务启动时间。
- 最近历史清理时间。

## 十一、通知和轨迹说明

### 11.1 登录来源如何去重

登录来源按下面三个值组合判断：

```text
Emby 账号 + 设备 ID + IP
```

例如：

```text
gray + Apple TV + 1.1.1.1
gray + Android + 2.2.2.2
```

这是两个不同来源，会分别通知。

同一账号、同一设备、同一 IP 短暂重连时，不会反复通知。

### 11.2 为什么播放进度不是每秒上报

普通进度默认最多每 5 秒发送一次。

这样做是为了：

- 减少网络请求。
- 减少 SQLite 写入。
- 避免 Telegram 频繁编辑消息。
- 不影响 Emby 播放线程。

以下关键事件会立即发送，不等待 5 秒：

- 开始。
- 暂停。
- 继续。
- 跳转。
- 倍速变化。
- 停止。

### 11.3 跳转如何判断

系统会计算“正常播放应该到达的位置”。

如果实际上报的位置与预期位置相差超过 8 秒，就记为：

```text
↪️ 进度跳转
```

计算时会考虑：

- 实际经过时间。
- 是否暂停。
- 当前播放速度。

### 11.4 倍速和跳转的区别

如果客户端明确上报播放速度：

```text
⏩ 倍速播放：1.0x → 2.0x
```

如果只是播放位置突然变化：

```text
↪️ 进度跳转：10:20 → 15:30
```

少数客户端上报信息不完整时，系统会保守地记录为“进度跳转”。

### 11.5 插件断线会怎样

插件每 30 秒发送心跳。

连续 90 秒没有心跳时：

1. Telegram 通知插件离线。
2. 正在播放的会话标记为“连接中断结束”。
3. 最后可靠进度作为临时结束位置。

网络恢复后：

1. 插件发送恢复通知。
2. 本地积压事件按顺序补发。
3. Python 服务根据迟到事件重新计算轨迹。
4. 原 Telegram 消息会被修正。

## 十二、配置项说明

配置文件：

```text
/etc/embybot/embybot.env
```

| 配置项 | 是否必填 | 默认值 | 说明 |
|---|---:|---:|---|
| `EMBYBOT_SHARED_KEY` | 是 | 无 | Base64 编码的 32 字节共享密钥 |
| `EMBYBOT_TELEGRAM_BOT_TOKEN` | 是 | 无 | BotFather 提供的 Token |
| `EMBYBOT_TELEGRAM_ADMIN_USER_ID` | 是 | 无 | 唯一允许操作 Bot 的用户 ID |
| `EMBYBOT_DATABASE_URL` | 否 | 开发路径 | 正式环境建议使用 `/var/lib/embybot/embybot.db` |
| `EMBYBOT_HOST` | 否 | `0.0.0.0` | HTTP 监听地址 |
| `EMBYBOT_PORT` | 否 | `8765` | HTTP 监听端口 |
| `EMBYBOT_LOG_LEVEL` | 否 | `INFO` | 日志等级 |
| `EMBYBOT_REQUEST_MAX_AGE_SECONDS` | 否 | `300` | 加密请求允许的最大时间偏差 |
| `EMBYBOT_PLUGIN_OFFLINE_SECONDS` | 否 | `90` | 插件离线判断时间 |
| `EMBYBOT_HISTORY_RETENTION_DAYS` | 否 | `30` | 历史记录保留天数 |
| `EMBYBOT_TELEGRAM_EDIT_INTERVAL_SECONDS` | 否 | `5` | 普通消息编辑最小间隔 |

修改配置后要重启：

```bash
# 让新配置生效
sudo systemctl restart embybot
```

## 十三、日常维护

### 13.1 查看状态

```bash
# 查看服务是否运行
sudo systemctl status embybot --no-pager
```

### 13.2 查看实时日志

```bash
# 持续显示新日志，按 Ctrl+C 退出
sudo journalctl -u embybot -f
```

### 13.3 查看最近日志

```bash
# 查看最近 100 行
sudo journalctl -u embybot -n 100 --no-pager
```

### 13.4 重启服务

```bash
# 修改配置或升级程序后使用
sudo systemctl restart embybot
```

### 13.5 查看端口

```bash
# 查看 8765 端口是否监听
sudo ss -lntp | grep 8765
```

### 13.6 查看数据库文件

```bash
# 查看数据库大小和权限
sudo ls -lh /var/lib/embybot/embybot.db
```

不要在服务运行时手工修改 SQLite 数据库。

## 十四、升级

### 14.1 升级 Python 服务

先把新版本源码上传到通知服务器，然后：

```bash
# 进入新版本源码目录
cd /tmp/embybot-src

# 脚本会保留 /etc/embybot 配置和 /var/lib/embybot 数据库
sudo bash scripts/install_linux.sh
```

升级后检查：

```bash
# 检查服务状态
sudo systemctl status embybot --no-pager

# 检查健康接口
curl http://127.0.0.1:8765/health

# 查看最新日志
sudo journalctl -u embybot -n 50 --no-pager
```

### 14.2 升级 Emby 插件

1. 重新运行 `scripts/build_plugin.ps1`。
2. 停止或重启 Emby。
3. 用新的 `EmbyBot.Plugin.dll` 覆盖旧文件。
4. 重启 Emby。
5. 在 Telegram 系统状态中检查心跳恢复。

插件设置保存在 Emby 数据目录中，覆盖 DLL 不会自动删除设置。

## 十五、备份与恢复

### 15.1 需要备份什么

至少备份：

```text
/etc/embybot/embybot.env
/var/lib/embybot/embybot.db
```

第一个文件包含密钥和 Telegram Token。
第二个文件包含账号设置和播放历史。

### 15.2 安全备份

```bash
# 停止服务，确保 SQLite 文件处于一致状态
sudo systemctl stop embybot

# 创建备份目录
sudo mkdir -p /root/embybot-backup

# 备份配置
sudo cp -a /etc/embybot/embybot.env /root/embybot-backup/

# 备份数据库
sudo cp -a /var/lib/embybot/embybot.db /root/embybot-backup/

# 重新启动服务
sudo systemctl start embybot
```

### 15.3 恢复

```bash
# 停止服务
sudo systemctl stop embybot

# 恢复配置
sudo cp -a /root/embybot-backup/embybot.env /etc/embybot/embybot.env

# 恢复数据库
sudo cp -a /root/embybot-backup/embybot.db /var/lib/embybot/embybot.db

# 修正权限
sudo chmod 600 /etc/embybot/embybot.env
sudo chown embybot:embybot /var/lib/embybot/embybot.db

# 启动服务
sudo systemctl start embybot
```

## 十六、常见故障

### 16.1 Python 服务无法启动

检查：

```bash
# 查看完整状态
sudo systemctl status embybot --no-pager -l

# 查看最近错误
sudo journalctl -u embybot -n 100 --no-pager
```

常见原因：

- 共享密钥不是有效 Base64。
- 共享密钥解码后不是 32 字节。
- Telegram 用户 ID 不是纯数字。
- 8765 端口已被其他程序占用。
- Python 版本低于 3.12。
- 配置文件格式错误。

### 16.2 健康接口无法访问

先在通知服务器本机运行：

```bash
curl http://127.0.0.1:8765/health
```

本机能访问、Emby 服务器不能访问，通常是：

- Linux 防火墙。
- 云安全组。
- 公网 IP 填写错误。
- 端口未开放。

本机也不能访问，检查：

```bash
sudo systemctl status embybot --no-pager
sudo ss -lntp | grep 8765
```

### 16.3 Telegram 没有启动通知

检查通知服务器能否访问 Telegram：

```bash
# 只检查网络是否可达，不包含 Token
curl -I https://api.telegram.org
```

再检查配置：

```bash
# 只查看变量名，避免把密钥和 Token 输出到屏幕
sudo grep -E '^[A-Z0-9_]+=' /etc/embybot/embybot.env | cut -d= -f1
```

重点确认：

- `EMBYBOT_TELEGRAM_BOT_TOKEN`
- `EMBYBOT_TELEGRAM_ADMIN_USER_ID`

如果通知服务器所在网络无法访问 Telegram API，需要先解决网络连通问题。

### 16.4 `/menu` 没有回复

检查：

1. 发消息的 Telegram 账号是否和配置 ID 一致。
2. Bot Token 是否正确。
3. 是否先给 Bot 点击了“开始”。
4. Python 服务是否正在运行。
5. 日志中是否有 Telegram API 错误。

其他 Telegram 用户访问时会被拒绝，这是正常安全行为。

### 16.5 Emby 后台看不到插件

检查：

1. DLL 是否复制到了真实数据目录下的 `plugins`。
2. 文件名是否为 `EmbyBot.Plugin.dll`。
3. 是否完整重启了 Emby Server。
4. Emby 版本是否为 `4.9.1.90`。
5. Emby 日志中是否有插件加载错误。

### 16.6 插件一直显示离线

按顺序检查：

1. 在 Emby 服务器运行：

   ```bash
   curl http://通知服务器IP:8765/health
   ```

2. 检查插件接收地址是否包含：

   ```text
   /api/v1/events
   ```

3. 检查两边共享密钥是否完全一致。
4. 检查两台服务器时间是否准确。
5. 查看 Python 日志是否出现 `invalid_envelope` 或 `expired_envelope`。

时间同步可以检查：

```bash
# 查看系统时间和 NTP 状态
timedatectl status
```

### 16.7 日志出现 `invalid_envelope`

通常表示：

- 两边共享密钥不同。
- 数据在传输中被修改。
- 插件配置保存时密钥粘贴不完整。

处理方法：

1. 重新生成共享密钥。
2. 同时更新 Linux 配置和 Emby 插件配置。
3. 重启 Python 服务。
4. 重启 Emby。

### 16.8 日志出现 `expired_envelope`

表示插件事件时间与通知服务器时间相差太大。

检查两台服务器：

```bash
timedatectl status
```

确保 NTP 时间同步已经开启。

默认允许误差是 300 秒，不建议为了掩盖服务器时间错误而无限调大。

### 16.9 账号列表为空

账号只有在产生事件后才会自动出现。

请执行：

1. 确认插件在线。
2. 使用该账号登录 Emby。
3. 播放视频至少 10 秒。
4. 重新打开 Telegram 的“账号监控”。

### 16.10 有历史记录但没有通知

新账号默认关闭全部监控。

打开：

```text
/menu → 账号监控 → 账号名称
```

将需要的项目切换为 `✅`。

### 16.11 播放轨迹有几秒误差

Emby 客户端通常不是每秒上报进度。项目默认每 5 秒采集普通进度，因此最后位置可能有几秒误差。

暂停、继续、跳转和停止属于关键事件，会立即上报。

### 16.12 Python 服务异常退出通知没有发送

故障通知由 `systemd` 的 `ExecStopPost` 脚本发送。

检查：

```bash
# 查看服务定义是否包含 ExecStopPost
systemctl cat embybot

# 查看故障脚本输出
sudo journalctl -u embybot -n 100 --no-pager
```

如果通知服务器本身断网或断电，当然无法发送 Telegram 通知。恢复启动后会发送服务启动消息。

## 十七、安全建议

### 17.1 不要提交密钥

以下文件或内容不要提交到 Git：

```text
.env
/etc/embybot/embybot.env
Telegram Bot Token
共享密钥
```

### 17.2 限制防火墙来源

只允许 Emby 服务器公网 IP 访问 8765。

虽然业务数据已经加密，但公网仍能看到：

- 通知服务器 IP。
- Emby 服务器 IP。
- 请求时间和频率。

条件允许时，未来仍建议升级到：

- HTTPS。
- Tailscale。
- WireGuard。
- 其他 VPN。

### 17.3 定期更换共享密钥

更换时：

1. 生成新密钥。
2. 修改 `/etc/embybot/embybot.env`。
3. 重启 Python 服务。
4. 修改 Emby 插件设置。
5. 重启 Emby。

两边切换期间可能短暂出现发送失败，插件会把事件放入本地队列，连接恢复后补发。

### 17.4 Bot Token 泄露后的处理

如果 Bot Token 泄露：

1. 立即在 `@BotFather` 中撤销旧 Token。
2. 生成新 Token。
3. 修改 `/etc/embybot/embybot.env`。
4. 重启 EmbyBot：

   ```bash
   sudo systemctl restart embybot
   ```

## 十八、卸载

### 18.1 卸载 Python 服务

先停止和禁用：

```bash
# 停止服务
sudo systemctl disable --now embybot

# 删除 systemd 服务文件
sudo rm /etc/systemd/system/embybot.service

# 重新加载 systemd
sudo systemctl daemon-reload
```

如果确认不再需要程序：

```bash
# 删除程序文件
sudo rm -rf /opt/embybot
```

配置和数据库建议先备份。确认不要历史后再删除：

```bash
# 删除配置，包含 Token 和共享密钥
sudo rm -rf /etc/embybot

# 删除数据库和历史记录
sudo rm -rf /var/lib/embybot

# 删除系统用户
sudo userdel embybot
```

### 18.2 卸载 Emby 插件

1. 停止 Emby Server。
2. 从 Emby 数据目录的 `plugins` 文件夹删除：

   ```text
   EmbyBot.Plugin.dll
   ```

3. 重新启动 Emby Server。

删除插件前，建议先在插件设置中关闭“启用插件”，避免卸载过程中继续产生待发送事件。
