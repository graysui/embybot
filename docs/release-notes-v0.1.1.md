# EmbyBot v0.1.1

这是针对 Linux 安装问题的修正版。

## 修复内容

- 修复部分 Linux 系统中 `/opt` 文件系统禁止执行，导致 systemd 报
  `status=203/EXEC` 的问题。
- Python 虚拟环境改为安装到 `/usr/local/lib/embybot/.venv`。
- 创建虚拟环境时复制 Python 可执行文件，避免特殊系统中的符号链接失效。
- systemd 改为通过 `python -m embybot` 启动，不再依赖控制台入口脚本。
- 安装脚本会先验证 `embybot` 系统账号能够执行 Python。
- 安装后等待健康接口真正成功；启动失败时打印 systemd 状态和最近日志，不再误报成功。
- 最低 Python 版本从 3.12 降到 3.10，兼容 Ubuntu 22.04、Debian 12 和更新系统。
- 健康接口版本号改为读取程序真实版本。

## 升级方法

从 Release 下载 `embybot-linux-v0.1.1.zip`，解压后重新运行：

```bash
sudo bash install.sh
```

原有 `/etc/embybot/embybot.env` 配置和 `/var/lib/embybot/embybot.db`
数据库会保留，不需要重新配置 Telegram Bot。
