"""systemd 在主程序异常退出后调用的独立 Telegram 通知器。"""

from __future__ import annotations

import json
import os
import urllib.parse
import urllib.request


def main() -> None:
    service_result = os.getenv("SERVICE_RESULT", "unknown")
    if service_result in {"success", "unknown"}:
        # 手工停止服务时不报警；unknown 方便在普通终端中试跑脚本。
        return

    token = os.getenv("EMBYBOT_TELEGRAM_BOT_TOKEN")
    admin_id = os.getenv("EMBYBOT_TELEGRAM_ADMIN_USER_ID")
    if not token or not admin_id:
        return

    text = "\n".join(
        [
            "🔴 EmbyBot 服务异常退出",
            f"结果：{service_result}",
            f"退出类型：{os.getenv('EXIT_CODE', 'unknown')}",
            f"退出状态：{os.getenv('EXIT_STATUS', 'unknown')}",
            "systemd 将按配置尝试自动重启。",
        ]
    )
    body = urllib.parse.urlencode({"chat_id": admin_id, "text": text}).encode()
    request = urllib.request.Request(
        f"https://api.telegram.org/bot{token}/sendMessage",
        data=body,
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=10) as response:
            json.loads(response.read())
    except Exception as exception:
        # 该脚本由 systemd 调用，输出会进入 journalctl，不能静默吞掉错误。
        print(f"发送 EmbyBot 故障通知失败：{exception}")


if __name__ == "__main__":
    main()
