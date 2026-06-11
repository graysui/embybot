#!/usr/bin/env bash
set -euo pipefail

# 这个脚本用于安装 GitHub Release 中已经构建好的 Python wheel。
PACKAGE_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
WHEEL_FILE="$(find "${PACKAGE_ROOT}" -maxdepth 1 -type f -name 'embybot-*.whl' -print -quit)"
APP_ROOT="/usr/local/lib/embybot"
VENV_ROOT="${APP_ROOT}/.venv"

if [[ "$(id -u)" -ne 0 ]]; then
  echo "请使用 sudo 运行：sudo bash install.sh"
  exit 1
fi

if [[ -z "${WHEEL_FILE}" ]]; then
  echo "安装包中没有找到 embybot-*.whl。请重新下载完整的 Linux ZIP。"
  exit 1
fi

if ! command -v python3 >/dev/null 2>&1; then
  echo "没有找到 python3。请先安装 Python 3.10 或更高版本。"
  exit 1
fi

if ! python3 -c 'import sys; raise SystemExit(sys.version_info < (3, 10))'; then
  echo "Python 版本过低。EmbyBot 需要 Python 3.10 或更高版本。"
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

install -d -m 0755 "${APP_ROOT}" "${APP_ROOT}/scripts" "${APP_ROOT}/release"
install -d -m 0755 /etc/embybot /var/lib/embybot

# 只更新程序文件，不删除 /etc 中的配置，也不删除 /var/lib 中的数据库。
install -m 0644 "${WHEEL_FILE}" "${APP_ROOT}/release/$(basename "${WHEEL_FILE}")"
install -m 0644 "${PACKAGE_ROOT}/notify_service_failure.py" \
  "${APP_ROOT}/scripts/notify_service_failure.py"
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
if [[ "${VENV_ROOT}" != "/usr/local/lib/embybot/.venv" ]]; then
  echo "拒绝清理非预期的虚拟环境目录：${VENV_ROOT}"
  exit 1
fi
rm -rf "${VENV_ROOT}"
# 使用真实文件而不是符号链接，兼容部分精简系统和特殊挂载环境。
python3 -m venv --copies "${VENV_ROOT}"
"${VENV_ROOT}/bin/python" -m pip install --upgrade pip
"${VENV_ROOT}/bin/python" -m pip install \
  "${APP_ROOT}/release/$(basename "${WHEEL_FILE}")"

chown -R root:root "${APP_ROOT}"
chown -R embybot:embybot /var/lib/embybot
chmod 600 /etc/embybot/embybot.env

# 在交给 systemd 之前，先确认专用账号能执行 Python 并导入程序。
if ! runuser -u embybot -- "${VENV_ROOT}/bin/python" -c "import embybot"; then
  echo
  echo "EmbyBot 安装失败：embybot 用户无法执行 Python 虚拟环境。"
  echo "请运行下面命令查看目录权限和挂载参数："
  echo "namei -l ${VENV_ROOT}/bin/python"
  echo "findmnt -T ${APP_ROOT} -o TARGET,FSTYPE,OPTIONS"
  exit 1
fi

systemctl daemon-reload
# 如果之前因配置错误触发了启动频率限制，重新安装时先清除失败状态。
systemctl reset-failed embybot.service 2>/dev/null || true
systemctl enable embybot.service
systemctl start embybot.service

# systemctl start 只代表“已提交启动请求”，还要等待健康接口真正响应。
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
  echo
  echo "EmbyBot 启动失败：30 秒内没有通过健康检查。"
  echo
  systemctl --no-pager --full status embybot.service || true
  journalctl -u embybot.service -n 100 --no-pager || true
  exit 1
fi

echo
echo "EmbyBot 安装完成。"
echo "健康检查：curl ${HEALTH_URL}"
echo "查看日志：sudo journalctl -u embybot -f"
echo
systemctl --no-pager --full status embybot.service
