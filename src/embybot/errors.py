class AppError(Exception):
    """可以安全返回给 API 调用方的业务错误。"""

    def __init__(self, message: str, code: str, status_code: int = 400):
        super().__init__(message)
        self.code = code
        self.status_code = status_code


class InvalidEnvelopeError(AppError):
    def __init__(self, message: str = "加密事件验证失败"):
        super().__init__(message, "invalid_envelope", 401)


class ExpiredEnvelopeError(AppError):
    def __init__(self):
        super().__init__("请求时间戳已经过期", "expired_envelope", 401)
