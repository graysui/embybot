#!/usr/bin/env bash
set -euo pipefail

# 这个脚本供开发者从源码安装；普通用户应使用 Release 中的 install.sh。
PROJECT_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
APP_ROOT="/usr/local/lib/embybot"
VENV_ROOT="${APP_ROOT}/.venv"

if [[ "$(id -u)" -ne 0 ]]; then
  echo "请使用 sudo 运行：sudo bash scripts/install_linux.sh"
  exit 1
fi

if ! python3 -c 'import sys; raise SystemExit(sys.version_info < (3, 10))'; then
  echo "EmbyBot 需要 Python 3.10 或更高版本。"
  python3 --version
  exit 1
fi

if ! id embybot >/dev/null 2>&1; then
  useradd --system --home /var/lib/embybot --shell /usr/sbin/nologin embybot
fi

install -d -m 0755 "${APP_ROOT}" /etc/embybot /var/lib/embybot

# rsync 可以排除开发缓存，避免把密钥和无关文件复制到生产目录。
rsync -a --delete \
  --exclude '.git' \
  --exclude '.venv' \
  --exclude '.tools' \
  --exclude '.env' \
  --exclude 'runtime' \
  --exclude 'data' \
  "${PROJECT_ROOT}/" "${APP_ROOT}/"

if [[ "${VENV_ROOT}" != "/usr/local/lib/embybot/.venv" ]]; then
  echo "拒绝清理非预期的虚拟环境目录：${VENV_ROOT}"
  exit 1
fi
rm -rf "${VENV_ROOT}"
python3 -m venv --copies "${VENV_ROOT}"
"${VENV_ROOT}/bin/python" -m pip install --upgrade pip
"${VENV_ROOT}/bin/python" -m pip install "${APP_ROOT}"

if [[ ! -f /etc/embybot/embybot.env ]]; then
  install -m 0600 "${APP_ROOT}/deploy/embybot.env.example" /etc/embybot/embybot.env
  echo "已创建 /etc/embybot/embybot.env，请填写配置后再次运行本脚本。"
  exit 2
fi

chown -R root:root "${APP_ROOT}"
chown -R embybot:embybot /var/lib/embybot
chmod 600 /etc/embybot/embybot.env
install -m 0644 "${APP_ROOT}/deploy/systemd/embybot.service" \
  /etc/systemd/system/embybot.service

if ! runuser -u embybot -- "${VENV_ROOT}/bin/python" -c "import embybot"; then
  echo "安装失败：embybot 用户无法执行 Python 虚拟环境。"
  exit 1
fi

systemctl daemon-reload
systemctl reset-failed embybot.service 2>/dev/null || true
systemctl enable embybot.service
systemctl restart embybot.service

HEALTH_URL="$("${VENV_ROOT}/bin/python" - <<'PY'
from pathlib import Path

host = "127.0.0.1"
port = "8765"
for raw_line in Path("/etc/embybot/embybot.env").read_text(encoding="utf-8").splitlines():
    line = raw_line.strip()
    if line.startswith("EMBYBOT_HOST="):
        configured_host = line.split("=", 1)[1].strip()
        if configured_host not in {"", "0.0.0.0"}:
            host = "[::1]" if configured_host == "::" else configured_host
    elif line.startswith("EMBYBOT_PORT="):
        port = line.split("=", 1)[1].strip()
print(f"http://{host}:{port}/health")
PY
)"
HEALTHY=0
for _attempt in $(seq 1 30); do
  if "${VENV_ROOT}/bin/python" -c \
    "import urllib.request; urllib.request.urlopen('${HEALTH_URL}', timeout=2)" \
    >/dev/null 2>&1; then
    HEALTHY=1
    break
  fi
  sleep 1
done

if [[ "${HEALTHY}" -ne 1 ]]; then
  echo "EmbyBot 启动失败：30 秒内没有通过健康检查。"
  systemctl --no-pager --full status embybot.service || true
  journalctl -u embybot.service -n 100 --no-pager || true
  exit 1
fi

echo "EmbyBot 安装完成，并已通过健康检查。"
systemctl --no-pager --full status embybot.service
