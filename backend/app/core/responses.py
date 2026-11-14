"""统一响应包裹：{ code, data, message }（与前端 repository 归一化契约一致）。

code=0 表示成功；非零为业务错误码。错误详情由 main 的全局处理器统一产出，
此处仅提供成功包裹构造。
"""
from __future__ import annotations

from typing import Any


def success(data: Any = None, message: str = "ok") -> dict:
    return {"code": 0, "data": data, "message": message}


def fail(code: int, message: str, data: Any = None) -> dict:
    return {"code": code, "data": data, "message": message}
