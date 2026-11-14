"""JSON 字符串守卫类型 · P1-4 修复（走法 C spike）。

9.3.4 要求 JSON 字段做校验，原模型用裸 Text 不做校验，畸形 JSON 进 DB 后
前端 JSON.parse 失败会白屏。JSONText 在写入端强制 json.loads 合法，
读端原样返回 str（不自动反序列化，避免改变既有 str 语义）。

impl=Text → 数据库 DDL 层仍是 TEXT，autogenerate 不会产生类型变更迁移。
"""
import json
from typing import Optional

from sqlalchemy import Text, TypeDecorator


class JSONText(TypeDecorator):
    impl = Text
    cache_ok = True

    def process_bind_param(self, value, dialect):
        if value is None:
            return None
        if isinstance(value, str):
            try:
                json.loads(value)
            except (ValueError, TypeError):
                raise ValueError(
                    "JSONText 字段收到非法 JSON 字符串，已拒绝写入（P1-4 守卫）"
                )
            return value
        # 非字符串（dict/list）先序列化再落库，保证存储的一定是合法 JSON。
        try:
            return json.dumps(value, ensure_ascii=False)
        except (ValueError, TypeError):
            raise ValueError("JSONText 字段收到不可序列化对象（P1-4 守卫）")

    def process_result_value(self, value, dialect):
        # 读端保持 str 语义，不自动反序列化。
        return value
