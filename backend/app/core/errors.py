"""类型化错误体系（P1-3 错误归一化）。

所有可预期的业务/校验错误继承 AppError；全局处理器把它映射成统一 JSON 包裹，
绝不向客户端泄露堆栈或内部细节。未预期的异常由 main 的兜底处理器收敛为 50000。
"""
from __future__ import annotations


class AppError(Exception):
    """可预期的应用错误。

    code: 业务码（前端据此做可读映射）；http_status: 对应 HTTP 状态码。
    """

    def __init__(self, code: int, message: str, http_status: int = 400) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.http_status = http_status


class NotFoundError(AppError):
    def __init__(self, message: str = "资源不存在") -> None:
        super().__init__(code=40400, message=message, http_status=404)


class ConflictError(AppError):
    """乐观锁冲突等并发写冲突。"""

    def __init__(self, message: str = "资源版本冲突，请刷新后重试") -> None:
        super().__init__(code=40900, message=message, http_status=409)


class ValidationError(AppError):
    def __init__(self, message: str = "入参校验失败") -> None:
        super().__init__(code=42200, message=message, http_status=422)
