"""手工联调工具：读取 C# 生成的 envelope JSON 并验证能否解密。"""

from __future__ import annotations

import argparse
import json

from embybot.crypto import decrypt_event
from embybot.schemas import EncryptedEnvelope


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("envelope_file")
    parser.add_argument("shared_key_base64")
    args = parser.parse_args()

    envelope = EncryptedEnvelope.model_validate_json(
        open(args.envelope_file, encoding="utf-8").read()
    )
    event = decrypt_event(
        envelope,
        __import__("base64").b64decode(args.shared_key_base64),
        max_age_seconds=3600,
    )
    print(json.dumps(event.model_dump(mode="json"), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
