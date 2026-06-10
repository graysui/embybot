#!/usr/bin/env bash
set -euo pipefail

# 这个脚本需要在项目目录中使用 root 权限运行。
PROJECT_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"

if [[ "$(id -u)" -ne 0 ]]; then
  echo "请使用 sudo 运行：sudo bash scripts/install_linux.sh"
  exit 1
fi

if ! id embybot >/dev/null 2>&1; then
  useradd --system --home /var/lib/embybot --shell /usr/sbin/nologin embybot
fi

mkdir -p /opt/embybot /etc/embybot /var/lib/embybot

# rsync 可以排除开发缓存，避免把密钥和无关文件复制到生产目录。
rsync -a --delete \
  --exclude '.git' \
  --exclude '.venv' \
  --exclude '.tools' \
  --exclude '.env' \
  --exclude 'runtime' \
  --exclude 'data' \
  "${PROJECT_ROOT}/" /opt/embybot/

python3 -m venv /opt/embybot/.venv
/opt/embybot/.venv/bin/python -m pip install --upgrade pip
/opt/embybot/.venv/bin/python -m pip install /opt/embybot

if [[ ! -f /etc/embybot/embybot.env ]]; then
  cp /opt/embybot/deploy/embybot.env.example /etc/embybot/embybot.env
  chmod 600 /etc/embybot/embybot.env
  echo "已创建 /etc/embybot/embybot.env，请填写配置后再次运行本脚本。"
  exit 2
fi

chown -R embybot:embybot /opt/embybot /var/lib/embybot
cp /opt/embybot/deploy/systemd/embybot.service /etc/systemd/system/embybot.service

systemctl daemon-reload
systemctl enable --now embybot.service
systemctl --no-pager --full status embybot.service

