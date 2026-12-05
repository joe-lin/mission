"""全量重建为 event-centric 模型。

删除全部议题相关表，历史数据全部清空；新建 event / event_action_log /
event_approval / event_route_rule，改造 audit_log 为 event_id 关联。
action / actor_type 枚举写入 registry_item 字典（可配置）。
"""
from alembic import op
import sqlalchemy as sa

revision = "e5f6a7b8c9d0"
down_revision = "d4f6a8b0c2e3"
branch_labels = None
depends_on = None

_JSON = sa.Text()


def _drop_all():
    for table in (
        "audit_log", "event_action_log", "event_approval", "event_route_rule",
        "event", "gate_approval", "task_runtime", "plan_item",
        "mission_consensus", "discussion_item", "event_log", "topic_template",
        "mission", "registry_item",
    ):
        op.execute(f"DROP TABLE IF EXISTS {table}")


def upgrade():
    _drop_all()

    op.create_table(
        "registry_item",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("version", sa.Integer(), nullable=False, default=1),
        sa.Column("kind", sa.Text(), nullable=False),
        sa.Column("code", sa.Text(), nullable=False),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("extra_json", _JSON, nullable=True),
        sa.Column("sort_order", sa.Integer(), nullable=False, default=0),
        sa.CheckConstraint("version >= 1", name="ck_registry_item_version"),
        sa.UniqueConstraint("kind", "code", name="uq_registry_item_kind_code"),
    )

    op.create_table(
        "event",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("version", sa.Integer(), nullable=False, default=1),
        sa.Column("event_id", sa.Text(), nullable=False),
        sa.Column("source", sa.Text(), nullable=False),
        sa.Column("type", sa.Text(), nullable=False),
        sa.Column("subject", sa.Text(), nullable=False, default=""),
        sa.Column("link", sa.Text(), nullable=False, default=""),
        sa.Column("tx", sa.Text(), nullable=False, default=""),
        sa.Column("payload_json", _JSON, nullable=True),
        sa.Column("status", sa.Text(), nullable=False, server_default="pending"),
        sa.Column("agent_id", sa.Text(), nullable=True),
        sa.Column("session_id", sa.Text(), nullable=True),
        sa.Column("resolved", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("attempts", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("available_at", sa.Text(), nullable=True),
        sa.Column("created_at", sa.Text(), nullable=False),
        sa.Column("updated_at", sa.Text(), nullable=False),
        sa.CheckConstraint(
            "status IN ('pending','processing','done','failed','dropped')",
            name="ck_event_status",
        ),
        sa.CheckConstraint("version >= 1", name="ck_event_version"),
        sa.UniqueConstraint("event_id", name="uq_event_event_id"),
    )
    op.create_index("ix_event_status_available", "event", ["status", "available_at"])
    op.create_index("ix_event_source_type", "event", ["source", "type"])

    op.create_table(
        "event_action_log",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("version", sa.Integer(), nullable=False, default=1),
        sa.Column("event_id", sa.Text(), nullable=False),
        sa.Column("seq", sa.Integer(), nullable=False),
        sa.Column("action", sa.Text(), nullable=False),
        sa.Column("actor_type", sa.Text(), nullable=False, server_default="system"),
        sa.Column("actor_ref", sa.Text(), nullable=True),
        sa.Column("status", sa.Text(), nullable=False, server_default="started"),
        sa.Column("detail_json", _JSON, nullable=True),
        sa.Column("request_id", sa.Text(), nullable=True),
        sa.Column("occurred_at", sa.Text(), nullable=False),
        sa.CheckConstraint(
            "status IN ('started','succeeded','failed','waiting','skipped')",
            name="ck_event_action_log_status",
        ),
        sa.CheckConstraint("version >= 1", name="ck_event_action_log_version"),
        sa.UniqueConstraint("event_id", "seq", name="uq_event_action_log_event_seq"),
    )
    op.create_index("ix_event_action_log_event_occurred", "event_action_log", ["event_id", "occurred_at"])
    op.create_index("ix_event_action_log_event_action", "event_action_log", ["event_id", "action"])
    op.create_index("ix_event_action_log_action_status", "event_action_log", ["action", "status"])

    op.create_table(
        "event_approval",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("version", sa.Integer(), nullable=False, default=1),
        sa.Column("event_id", sa.Text(), nullable=False),
        sa.Column("action_type", sa.Text(), nullable=False),
        sa.Column("decision", sa.Text(), nullable=False),
        sa.Column("approver_ref", sa.Text(), nullable=True),
        sa.Column("reason", sa.Text(), nullable=True),
        sa.Column("decided_at", sa.Text(), nullable=False),
        sa.CheckConstraint(
            "decision IN ('approved','rejected','cancelled','reopened','revoked')",
            name="ck_event_approval_decision",
        ),
        sa.CheckConstraint("version >= 1", name="ck_event_approval_version"),
    )
    op.create_index("ix_event_approval_event_decided", "event_approval", ["event_id", "decided_at"])

    op.create_table(
        "event_route_rule",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("version", sa.Integer(), nullable=False, default=1),
        sa.Column("source", sa.Text(), nullable=False),
        sa.Column("types_json", _JSON, nullable=False),
        sa.Column("priority", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("target_agent_id", sa.Text(), nullable=False, default=""),
        sa.Column("target_mode", sa.Text(), nullable=False, server_default="live"),
        sa.Column("target_group_id", sa.Text(), nullable=False, default=""),
        sa.Column("enabled", sa.Integer(), nullable=False, server_default="1"),
        sa.CheckConstraint("enabled IN (0,1)", name="ck_event_route_rule_enabled"),
        sa.CheckConstraint("version >= 1", name="ck_event_route_rule_version"),
    )
    op.create_index("ix_event_route_rule_lookup", "event_route_rule", ["enabled", "source", "priority"])

    op.create_table(
        "audit_log",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("version", sa.Integer(), nullable=False, default=1),
        sa.Column("event_id", sa.Text(), nullable=True),
        sa.Column("action", sa.Text(), nullable=False),
        sa.Column("target_type", sa.Text(), nullable=False),
        sa.Column("occurred_at", sa.Text(), nullable=False),
        sa.Column("target_id", sa.Text(), nullable=True),
        sa.Column("before_json", _JSON, nullable=True),
        sa.Column("after_json", _JSON, nullable=True),
        sa.Column("actor_ref", sa.Text(), nullable=True),
        sa.Column("request_id", sa.Text(), nullable=True),
        sa.CheckConstraint("version >= 1", name="ck_audit_log_version"),
    )
    op.create_index("ix_audit_log_event_occurred", "audit_log", ["event_id", "occurred_at"])

    actions = [
        "ingest", "route", "dispatch", "agent_run", "ask", "ask_answered",
        "notify", "approval_request", "approval_decision", "gate_waiting",
        "deploy", "verify", "status_change", "resolve", "overdue",
    ]
    actor_types = ["system", "agent", "human", "webhook"]
    for i, code in enumerate(actions):
        op.execute(
            "INSERT INTO registry_item (version, kind, code, name, extra_json, sort_order) "
            f"VALUES (1, 'event_action', '{code}', '{code}', NULL, {i})"
        )
    for i, code in enumerate(actor_types):
        op.execute(
            "INSERT INTO registry_item (version, kind, code, name, extra_json, sort_order) "
            f"VALUES (1, 'event_actor_type', '{code}', '{code}', NULL, {i})"
        )


def downgrade():
    _drop_all()
