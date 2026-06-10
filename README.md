# EmbyBot

EmbyBot 由两部分组成：

- `plugin/EmbyBot.Plugin`：安装在 Emby Server 4.9.1.90 中的 C# 插件。
- `src/embybot`：运行在 Linux 上的 Python 服务，负责保存轨迹和发送 Telegram。

当前项目正在实现中，完整安装步骤会在联调完成后补充到 `docs/`。

## 本地启动 Python 服务

1. 创建虚拟环境并安装依赖：

   ```powershell
   python -m venv .venv
   .\.venv\Scripts\python.exe -m pip install -e ".[dev]"
   ```

2. 生成共享密钥：

   ```powershell
   .\.venv\Scripts\python.exe scripts\generate_shared_key.py
   ```

3. 复制 `.env.example` 为 `.env`，填入共享密钥、Bot Token 和 Telegram 用户 ID。

4. 启动：

   ```powershell
   .\.venv\Scripts\embybot.exe
   ```

5. 浏览器打开 `http://localhost:8765/health`，看到 `status: ok` 表示服务正常。

> `.env` 包含密钥，已经被 Git 忽略，不要提交到仓库。

