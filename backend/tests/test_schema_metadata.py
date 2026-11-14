"""B11 · ORM 元数据即 schema 唯一来源（Base.metadata）的静态断言（无需 DB）。

alembic 由 Base.metadata autogenerate；若 model 与迁移漂移，alembic check 会报。
本测试直接校验 11 张表与关键约束存在，作为 CI 前的轻量护栏。
"""
from models import Base

EXPECTED_TABLES = {
    "mission", "registry_item", "discussion_item", "mission_consensus",
    "plan_item", "task_runtime", "exec_step", "event_log",
    "gate_approval", "audit_log", "topic_template",
}


def test_eleven_tables_present():
    assert EXPECTED_TABLES.issubset(set(Base.metadata.tables.keys()))


def test_unique_constraints_present():
    # 幂等 seed 依赖自然键 UNIQUE；缺失会导致非空库重跑撞 UNIQUE。
    for name in ("topic_template", "registry_item", "plan_item", "exec_step", "discussion_item"):
        table = Base.metadata.tables[name]
        uniques = [c for c in table.constraints if c.__class__.__name__ == "UniqueConstraint"]
        assert uniques, f"{name} 缺少 UNIQUE 约束（幂等 seed 依赖自然键 UNIQUE）"


def test_foreign_keys_present():
    for name in (
        "discussion_item", "plan_item", "exec_step", "event_log",
        "gate_approval", "audit_log", "task_runtime", "mission_consensus",
    ):
        table = Base.metadata.tables[name]
        fks = [c for c in table.constraints if c.__class__.__name__ == "ForeignKeyConstraint"]
        assert fks, f"{name} 缺少外键（mission_id 关联 mission）"
