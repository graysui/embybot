import base64
import secrets

# 生成 32 字节随机密钥，再编码为适合写进环境变量的 Base64。
print(base64.b64encode(secrets.token_bytes(32)).decode())
