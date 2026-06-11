# EmbyBot GitHub Release 发布设计

## 目标

普通用户不需要安装 .NET SDK，也不需要从 Python 源码构建项目。用户只需下载
GitHub Release 中已经构建好的文件，即可完成安装。

## 发布内容

每个 Release 提供以下附件，其中版本号随发布版本变化：

| 文件 | 用途 |
|---|---|
| `EmbyBot.Plugin.dll` | 直接复制到 Emby 数据目录的 `plugins` 文件夹 |
| `embybot-linux-v版本号.zip` | Linux 通知服务完整安装包 |
| `embybot-版本号-py3-none-any.whl` | Python wheel，供熟悉 Python 的用户手动安装 |
| `SHA256SUMS.txt` | 检查下载文件是否完整 |

Linux 安装包包含：

```text
embybot-linux-v版本号/
├── embybot-版本号-py3-none-any.whl
├── install.sh
├── embybot.env.example
├── embybot.service
├── generate_shared_key.py
└── notify_service_failure.py
```

## 安装流程

普通用户执行：

1. 从 GitHub Release 下载 Linux ZIP。
2. 解压并进入目录。
3. 执行 `sudo bash install.sh`。
4. 第一次运行创建 `/etc/embybot/embybot.env` 后退出。
5. 用户填写共享密钥、Telegram Bot Token 和管理员用户 ID。
6. 再次执行 `sudo bash install.sh`，启动 systemd 服务。

安装脚本只更新 `/usr/local/lib/embybot` 中的程序和虚拟环境，不删除：

- `/etc/embybot/embybot.env`
- `/var/lib/embybot/embybot.db`

因此同一个安装包也可以用于覆盖升级。

## 安全边界

- Release 不包含真实 `.env`、Token、共享密钥或数据库。
- `data/` 目录不参与构建、发布或安装。
- 安装脚本不自动开放防火墙。
- Git 仓库不提交 `dist/` 二进制产物，构建产物只作为 Release 附件发布。

## 验证

发布前执行：

1. Python 自动测试。
2. C# 插件自动测试。
3. shell 脚本语法检查。
4. 在全新虚拟环境中安装 wheel 并导入 `embybot`。
5. 检查 ZIP 内容和所有 Release 附件的 SHA-256。
6. 等待 systemd 健康接口真正响应后，才显示安装成功。
