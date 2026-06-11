#!/usr/bin/env bash
set -euo pipefail

# 这个脚本用于安装 GitHub Release 中已经构建好的 Python wheel。
PACKAGE_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
WHEEL_FILE="$(find "${PACKAGE_ROOT}" -maxdepth 1 -type f -name 'embybot-*.whl' -print -quit)"

if [[ "$(id -u)" -ne 0 ]]; then
  echo "请使用 sudo 运行：sudo bash install.sh"
  exit 1
fi

if [[ -z "${WHEEL_FILE}" ]]; then
  echo "安装包中没有找到 embybot-*.whl。请重新下载完整的 Linux ZIP。"
  exit 1
fi

if ! command -v python3 >/dev/null 2>&1; then
  echo "没有找到 python3。请先安装 Python 3.12 或更高版本。"
  exit 1
fi

if ! python3 -c 'import sys; raise SystemExit(sys.version_info < (3, 12))'; then
  echo "Python 版本过低。EmbyBot 需要 Python 3.12 或更高版本。"
  python3 --version
  exit 1
fi

if ! python3 -m venv --help >/dev/null 2>&1; then
  echo "当前系统缺少 Python venv 模块。"
  echo "Ubuntu / Debian 可以运行：sudo apt install -y python3-venv"
  exit 1
fi

if ! id embybot >/dev/null 2>&1; then
  # 创建不能登录系统的专用账号，避免服务使用 root 权限运行。
  useradd --system --home /var/lib/embybot --shell /usr/sbin/nologin embybot
fi

mkdir -p /opt/embybot/scripts /opt/embybot/release /etc/embybot /var/lib/embybot

# 只更新程序文件，不删除 /etc 中的配置，也不删除 /var/lib 中的数据库。
install -m 0644 "${WHEEL_FILE}" "/opt/embybot/release/$(basename "${WHEEL_FILE}")"
install -m 0644 "${PACKAGE_ROOT}/notify_service_failure.py" \
  /opt/embybot/scripts/notify_service_failure.py
install -m 0644 "${PACKAGE_ROOT}/embybot.service" \
  /etc/systemd/system/embybot.service

if [[ ! -f /etc/embybot/embybot.env ]]; then
  install -m 0600 "${PACKAGE_ROOT}/embybot.env.example" /etc/embybot/embybot.env
  echo
  echo "已经创建配置文件：/etc/embybot/embybot.env"
  echo "请填写共享密钥、Telegram Bot Token 和管理员用户 ID，然后再次运行本脚本。"
  echo
  echo "编辑命令：sudo nano /etc/embybot/embybot.env"
  exit 2
fi

# 每次安装都重新建立虚拟环境，避免旧依赖残留影响新版本。
systemctl stop embybot.service 2>/dev/null || true
rm -rf /opt/embybot/.venv
python3 -m venv /opt/embybot/.venv
/opt/embybot/.venv/bin/python -m pip install --upgrade pip
/opt/embybot/.venv/bin/python -m pip install \
  "/opt/embybot/release/$(basename "${WHEEL_FILE}")"

chown -R root:root /opt/embybot
chown -R embybot:embybot /var/lib/embybot
chmod 600 /etc/embybot/embybot.env

systemctl daemon-reload
# 如果之前因配置错误触发了启动频率限制，重新安装时先清除失败状态。
systemctl reset-failed embybot.service 2>/dev/null || true
systemctl enable --now embybot.service

echo
echo "EmbyBot 安装完成。"
echo "健康检查：curl http://127.0.0.1:8765/health"
echo "查看日志：sudo journalctl -u embybot -f"
echo
systemctl --no-pager --full status embybot.service
