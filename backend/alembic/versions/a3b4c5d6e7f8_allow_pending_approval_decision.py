"""allow pending approval decision (approval gate)

审批门禁需要写入 pending 状态：Agent 请求审批 → event_worker 挂起事件。
原 ck_event_approval_decision 只允许终态，导致门禁逻辑不可达。

Revision ID: a3b4c5d6e7f8
Revises: f7a2c9d4e8b1
"""
from typing import Sequence, Union

from alembic import op

revision: str = 'a3b4c5d6e7f8'
down_revision: Union[str, None] = 'f7a2c9d4e8b1'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

_NEW = "decision IN ('pending','waiting','approved','rejected','cancelled','reopened','revoked')"
_OLD = "decision IN ('approved','rejected','cancelled','reopened','revoked')"


def _rebuild(decision_sql: str) -> None:
    # 显式 SQL 重建：SQLite 的 batch_alter_table 会二次加表名前缀导致约束名不匹配。
    op.execute("ALTER TABLE event_approval RENAME TO event_approval_old")
    op.execute(f"""
        CREATE TABLE event_approval (
            id INTEGER NOT NULL,
            version INTEGER NOT NULL,
            event_id TEXT NOT NULL,
            action_type TEXT NOT NULL,
            decision TEXT NOT NULL,
            approver_ref TEXT,
            reason TEXT,
            decided_at TEXT NOT NULL,
            CONSTRAINT pk_event_approval PRIMARY KEY (id),
            CONSTRAINT ck_event_approval_ck_event_approval_decision CHECK ({decision_sql}),
            CONSTRAINT ck_event_approval_ck_event_approval_version CHECK (version >= 1)
        )
    """)
    op.execute("""
        INSERT INTO event_approval
            (id, version, event_id, action_type, decision, approver_ref, reason, decided_at)
        SELECT id, version, event_id, action_type, decision, approver_ref, reason, decided_at
        FROM event_approval_old
    """)
    op.execute("DROP TABLE event_approval_old")
    op.execute("CREATE INDEX IF NOT EXISTS ix_event_approval_event_decided "
               "ON event_approval (event_id, decided_at)")


def upgrade() -> None:
    if op.get_bind().dialect.name == "postgresql":
        # PG 支持在线 ALTER CONSTRAINT；保留 SERIAL/IDENTITY，避免显式重建丢掉自增序列。
        # 传基础名即可：MetaData 的 ck 命名约定会自动补成 ck_event_approval_ck_event_approval_decision。
        with op.batch_alter_table("event_approval", schema=None) as batch_op:
            batch_op.drop_constraint("ck_event_approval_decision", type_="check")
            batch_op.create_check_constraint("ck_event_approval_decision", _NEW)
    else:
        _rebuild(_NEW)


def downgrade() -> None:
    if op.get_bind().dialect.name == "postgresql":
        with op.batch_alter_table("event_approval", schema=None) as batch_op:
            batch_op.drop_constraint("ck_event_approval_decision", type_="check")
            batch_op.create_check_constraint("ck_event_approval_decision", _OLD)
    else:
        _rebuild(_OLD)
