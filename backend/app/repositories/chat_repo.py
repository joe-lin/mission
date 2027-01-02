"""对话链路审计读取（只读；写入统一走 audit_repo.insert_audit）。

不新增表：会话消息、两轮确认、plan.md 版本全部从既有 audit_log 派生。
"""
from __future__ import annotations

import json
import time
from datetime import datetime, timezone

from sqlalchemy import and_, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core import scope as actor_scope
from models.audit_log import AuditLog

_CHAT_ACTIONS = ("chat_turn", "intake_brief")
_CONFIRM_ACTIONS = (
    "intake_confirmed", "intake_reopened",
    "deliberation_confirmed", "deliberation_rejected",
    "deliberation_summary",
)


def _now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")


def payload(row: AuditLog) -> dict:
    raw = row.after_json
    if isinstance(raw, dict):
        return raw
    try:
        value = json.loads(raw or "{}")
    except (ValueError, TypeError):
        return {}
    return value if isinstance(value, dict) else {}


def _scope(actor_ref: str | None = None) -> str:
    return actor_scope.resolve_actor_ref(actor_ref)


def _scoped_stmt(
    stmt, actor_ref: str, *, principal=None, request_id: str = "", session_id: str = "",
):
    """三段式归属隔离 + legacy:unowned 灰度派生分支（§3.3 / Blocker 4、7）。

    1. 本人资源：owner_ref == actor_ref（兼容 owner_ref 尚未回填的旧行）；
    2. 同团队可见：visibility == team-visible AND org_id/team_id 与 Principal 一致；
    3. admin 全量：config:global 直接放行；
    4. 灰度派生分支：LEGACY_EMPTY_VISIBILITY=shared 时，legacy:unowned 行
       若 request_id / (group_id, session_id) 命中当前会话链路则本人可捞回；
       收口 admin_only 后关闭该分支。
    """
    if not actor_ref:
        return stmt
    from app.core.ownership import LEGACY_UNOWNED, legacy_empty_visibility
    from app.core.principal import principal_scope

    p = principal or principal_scope.current()
    if p is not None and "config:global" in p.scopes:
        return stmt
    clauses = [
        AuditLog.owner_ref == actor_ref,
        and_(AuditLog.owner_ref.is_(None), AuditLog.actor_ref == actor_ref),
    ]
    if p is not None and p.org_id and p.team_id:
        clauses.append(and_(
            AuditLog.visibility == "team-visible",
            AuditLog.org_id == p.org_id,
            AuditLog.team_id == p.team_id,
        ))
    if legacy_empty_visibility() == "shared" and (request_id or session_id):
        link = []
        if request_id:
            link.append(AuditLog.request_id == request_id)
        if session_id:
            link.append(AuditLog.target_id == session_id)
        clauses.append(and_(
            or_(
                AuditLog.owner_ref == LEGACY_UNOWNED,
                AuditLog.owner_ref.is_(None),
                AuditLog.owner_ref == "",
            ),
            AuditLog.visibility == "private",
            or_(*link),
        ))
    return stmt.where(or_(*clauses))


def _owned(row: AuditLog, actor_ref: str) -> bool:
    return not actor_ref or (row.actor_ref or "") in ("", actor_ref)


async def latest_global_memory(
    session: AsyncSession, actor_ref: str | None = None, *, strict: bool = False,
) -> AuditLog | None:
    """读取最新一条记忆配置。

    strict=True 时只查本人 actor_ref 的行（每个用户独立全局记忆）；
    strict=False 保留旧行为（本人 + 空 actor_ref 历史全局行），供兼容调用。
    """
    actor = _scope(actor_ref)
    stmt = (
        select(AuditLog)
        .where(
            AuditLog.event_id.is_(None),
            AuditLog.target_type == "app_config",
            AuditLog.action == "global_memory",
        )
        .order_by(AuditLog.id.desc())
        .limit(1)
    )
    if strict:
        stmt = stmt.where(AuditLog.actor_ref == actor)
        return (await session.execute(stmt)).scalars().first()
    return (await session.execute(_scoped_stmt(stmt, actor))).scalars().first()


async def insert_global_memory(
    session: AsyncSession,
    text: str,
    *,
    version: int,
    entries: list | None = None,
    index: str = "",
    actor_ref: str = "",
    request_id: str = "",
) -> AuditLog:
    """追加一条全局记忆配置行；只 INSERT，不改历史（后行覆盖前行）。

    entries 为分层条目（可选）；index 为 dreaming 生成的轻量索引；老格式只写 text。
    """
    from app.repositories import audit_repo

    after = {"text": text, "version": version, "at": _now()}
    if entries is not None:
        after["entries"] = entries
    if index:
        after["index"] = index
    return await audit_repo.insert_audit(session, {
        "event_id": None,
        "action": "global_memory",
        "target_type": "app_config",
        "target_id": "global_memory",
        "occurred_at": _now(),
        "before_json": json.dumps({}, ensure_ascii=False),
        "after_json": json.dumps(after, ensure_ascii=False),
        "actor_ref": actor_ref,
        "request_id": request_id,
    })


async def latest_workflow(
    session: AsyncSession, workflow_id: str, actor_ref: str | None = None,
) -> AuditLog | None:
    """读取工作流最新投影（append-only 配置行，后行覆盖前行）。

    最新一行是 workflow_deleted 时返回 None（已删除）。用户自建工作流按 actor_ref 隔离。
    """
    row = await latest_workflow_row(session, workflow_id, actor_ref)
    return None if row is not None and row.action == "workflow_deleted" else row


async def latest_workflow_row(
    session: AsyncSession, workflow_id: str, actor_ref: str | None = None,
) -> AuditLog | None:
    """读取工作流最新原始行（含删除墓碑），不把墓碑过滤成 None。"""
    actor = _scope(actor_ref)
    stmt = (
        select(AuditLog)
        .where(
            AuditLog.event_id.is_(None),
            AuditLog.target_type == "workflow",
            AuditLog.action.in_(["workflow_definition", "workflow_deleted"]),
            AuditLog.target_id == workflow_id,
        )
        .order_by(AuditLog.id.desc())
        .limit(1)
    )
    return (await session.execute(_scoped_stmt(stmt, actor))).scalars().first()


async def workflow_is_deleted(
    session: AsyncSession, workflow_id: str, actor_ref: str | None = None,
) -> bool:
    """最新一行是否为删除墓碑（用于预置工作流列表补齐判断）。"""
    row = await latest_workflow_row(session, workflow_id, actor_ref)
    return row is not None and row.action == "workflow_deleted"


async def list_workflow_versions(
    session: AsyncSession, workflow_id: str, actor_ref: str | None = None,
) -> list[dict]:
    """列出某工作流的所有定义版本（append-only 快照按 version 去重取最新）。"""
    actor = _scope(actor_ref)
    stmt = (
        select(AuditLog)
        .where(
            AuditLog.event_id.is_(None),
            AuditLog.target_type == "workflow",
            AuditLog.action == "workflow_definition",
            AuditLog.target_id == workflow_id,
        )
        .order_by(AuditLog.id)
    )
    rows = (await session.execute(_scoped_stmt(stmt, actor))).scalars().all()
    by_version: dict[int, dict] = {}
    for row in rows:
        data = payload(row)
        definition = data.get("definition") or {}
        try:
            version = int(definition.get("version") or 0)
        except (TypeError, ValueError):
            version = 0
        if version <= 0:
            continue
        by_version[version] = {
            "workflow_id": workflow_id,
            "version": version,
            "name": str(definition.get("name") or workflow_id),
            "definition": definition,
            "updated_at": str(data.get("at") or row.occurred_at or ""),
        }
    return [by_version[v] for v in sorted(by_version, reverse=True)]


async def get_workflow_version(
    session: AsyncSession, workflow_id: str, version: int
) -> dict | None:
    """读取指定版本定义；不存在返回 None。"""
    for item in await list_workflow_versions(session, workflow_id):
        if item["version"] == version:
            return item
    return None


async def list_workflows(
    session: AsyncSession, actor_ref: str | None = None, *, limit: int = 200,
) -> list[AuditLog]:
    """列出所有未删除工作流的最新定义（每个 workflow_id 取最新一行；deleted 为 tombstone）。

    target_id 即 workflow_id，可直接按列去重，无需逐行 json.loads(after_json) 拿 workflow_id。
    倒序扫描：每个 workflow 首遇即最新，命中 deleted 则视为墓碑跳过；集齐 limit 个有效
    工作流即停，避免 append-only 审计表随编辑次数线性拖慢首屏目录。
    """
    actor = _scope(actor_ref)
    stmt = (
        select(AuditLog)
        .where(
            AuditLog.event_id.is_(None),
            AuditLog.target_type == "workflow",
            AuditLog.action.in_(["workflow_definition", "workflow_deleted"]),
        )
        .order_by(AuditLog.id.desc())
    )
    rows = (await session.execute(_scoped_stmt(stmt, actor))).scalars().all()
    seen: set[str] = set()
    out: list[AuditLog] = []
    for row in rows:
        wid = str(row.target_id or "")
        if not wid or wid in seen:
            continue
        seen.add(wid)
        if row.action == "workflow_deleted":
            continue  # 最新一条是墓碑 → 该工作流已删除
        out.append(row)
        if len(out) >= limit:
            break
    return out


async def insert_workflow_deleted(
    session: AsyncSession, workflow_id: str, *, actor_ref: str = "", request_id: str = ""
) -> AuditLog:
    """追加删除 tombstone（不物理删历史，audit_log 保持 append-only）。"""
    from app.repositories import audit_repo

    return await audit_repo.insert_audit(session, {
        "event_id": None,
        "action": "workflow_deleted",
        "target_type": "workflow",
        "target_id": workflow_id,
        "occurred_at": _now(),
        "before_json": json.dumps({}, ensure_ascii=False),
        "after_json": json.dumps(
            {"workflow_id": workflow_id, "deleted": True, "at": _now()}, ensure_ascii=False
        ),
        "actor_ref": actor_ref,
        "request_id": request_id,
    })


async def insert_workflow(
    session: AsyncSession,
    workflow_id: str,
    definition: dict,
    *,
    actor_ref: str = "",
    request_id: str = "",
) -> AuditLog:
    """追加一条工作流定义快照；只 INSERT，不改历史。"""
    from app.repositories import audit_repo

    return await audit_repo.insert_audit(session, {
        "event_id": None,
        "action": "workflow_definition",
        "target_type": "workflow",
        "target_id": workflow_id,
        "occurred_at": _now(),
        "before_json": json.dumps({}, ensure_ascii=False),
        "after_json": json.dumps(
            {"workflow_id": workflow_id, "definition": definition, "at": _now()},
            ensure_ascii=False,
        ),
        "actor_ref": actor_ref,
        "request_id": request_id,
    })


async def latest_workflow_run(
    session: AsyncSession, run_id: str, actor_ref: str | None = None,
) -> AuditLog | None:
    """读取某次运行的最新状态投影。"""
    actor = _scope(actor_ref)
    stmt = (
        select(AuditLog)
        .where(
            AuditLog.target_type == "workflow_run",
            AuditLog.action == "workflow_run_state",
            AuditLog.target_id == run_id,
        )
        .order_by(AuditLog.id.desc())
        .limit(1)
    )
    return (await session.execute(_scoped_stmt(stmt, actor))).scalars().first()


async def latest_workflow_run_id(
    session: AsyncSession, run_id: str, actor_ref: str | None = None,
) -> int:
    """读取某次运行状态投影的最新审计行 id（乐观并发校验用）；无记录返回 0。"""
    actor = _scope(actor_ref)
    stmt = (
        select(AuditLog.id)
        .where(
            AuditLog.target_type == "workflow_run",
            AuditLog.action == "workflow_run_state",
            AuditLog.target_id == run_id,
        )
        .order_by(AuditLog.id.desc())
        .limit(1)
    )
    row_id = (await session.execute(_scoped_stmt(stmt, actor))).scalars().first()
    return int(row_id or 0)


async def list_workflow_runs(
    session: AsyncSession, workflow_id: str, workflow_version: int | None = None,
    actor_ref: str | None = None, *, limit: int | None = None,
) -> list:
    """列出某工作流（可选指定版本）的运行投影，每条 run 取最新一行。

    workflow_id / workflow_version 通过 JSON 提取下推到 SQL（配合部分表达式索引），
    并用 row_number() 在 SQL 侧按 run_id 取最新行后 LIMIT，避免把 append-only
    审计表中的全部历史状态快照拉进 Python 逐行反序列化。
    """
    from sqlalchemy import JSON, cast, func

    actor = _scope(actor_ref)
    # SQLite 没有真 JSON 类型，CAST(... AS JSON) 会走 NUMERIC 亲和导致提取恒为 NULL；
    # 按方言分别生成 JSON 提取表达式，PG 侧命中部分表达式索引。
    sqlite = session.get_bind().dialect.name == "sqlite"
    if sqlite:
        def _json_text(path: str):
            return func.json_extract(AuditLog.after_json, f"$.{path}")
    else:
        after = cast(AuditLog.after_json, JSON)
        def _json_text(path: str):
            node = after
            for part in path.split("."):
                node = node[part]
            return node.as_string()
    # 用窗口函数在 SQL 侧先按 run_id 取最新一行，再 LIMIT：
    # 否则每次状态迁移都会 append 一条完整快照，Python 侧倒序早停前
    # 仍需把整个工作流的全部历史行 / after_json 拉进内存。
    base = select(
        AuditLog.id.label("id"),
        AuditLog.after_json.label("after_json"),
        func.row_number().over(
            partition_by=_json_text("run_id"),
            order_by=AuditLog.id.desc(),
        ).label("rn"),
    ).where(
        AuditLog.target_type == "workflow_run",
        AuditLog.action == "workflow_run_state",
        _json_text("workflow_id") == workflow_id,
    )
    if workflow_version is not None:
        base = base.where(
            _json_text("state.workflow_version") == (
                workflow_version if sqlite else str(workflow_version)
            )
        )
    base = _scoped_stmt(base, actor).subquery()
    stmt = (
        select(base.c.id, base.c.after_json)
        .where(base.c.rn == 1)
        .order_by(base.c.id.desc())
    )
    if limit is not None:
        stmt = stmt.limit(limit)
    return list((await session.execute(stmt)).all())


async def insert_workflow_run(
    session: AsyncSession,
    run_id: str,
    workflow_id: str,
    state: dict,
    *,
    event_id: str | None = None,
    session_id: str = "",
    actor_ref: str = "",
    request_id: str = "",
) -> AuditLog:
    """追加一条运行状态快照；只 INSERT，不改历史。"""
    from app.repositories import audit_repo

    sid = str(session_id or state.get("session_id") or "") if isinstance(state, dict) else str(session_id or "")
    # 运行状态是执行事实源（definition_snapshot 会被重跑/继续直接复用）：
    # 保留完整嵌套层级与长文本，只做凭证/base64 脱敏；深度上限靠循环检测兜底，
    # 避免默认 max_depth=8 把 definition_snapshot.meta.steps 变成 "[max_depth]"。
    return await audit_repo.insert_audit(session, {
        "event_id": event_id,
        "action": "workflow_run_state",
        "target_type": "workflow_run",
        "target_id": run_id,
        "occurred_at": _now(),
        "before_json": json.dumps({}, ensure_ascii=False),
        "after_json": json.dumps(
            {"run_id": run_id, "workflow_id": workflow_id, "state": state,
             "session_id": sid, "at": _now()},
            ensure_ascii=False,
        ),
        "actor_ref": actor_ref,
        "request_id": request_id,
    }, max_depth=64, max_str=0)


async def latest_catalog_snapshot(
    session: AsyncSession, kind: str, actor_ref: str | None = None,
) -> AuditLog | None:
    """读取目录快照（custom_agent / custom_team / custom_skill）：按用户隔离的最新全量列表。"""
    actor = _scope(actor_ref)
    stmt = (
        select(AuditLog)
        .where(
            AuditLog.event_id.is_(None),
            AuditLog.target_type == "app_config",
            AuditLog.action == "catalog_snapshot",
            AuditLog.target_id == kind,
        )
        .order_by(AuditLog.id.desc())
        .limit(1)
    )
    return (await session.execute(_scoped_stmt(stmt, actor))).scalars().first()


async def insert_catalog_snapshot(
    session: AsyncSession,
    kind: str,
    items: list,
    *,
    actor_ref: str = "",
    request_id: str = "",
) -> AuditLog:
    """追加一条目录快照（全量 items + 版本号）；只 INSERT，不改历史。"""
    from app.repositories import audit_repo

    return await audit_repo.insert_audit(session, {
        "event_id": None,
        "action": "catalog_snapshot",
        "target_type": "app_config",
        "target_id": kind,
        "occurred_at": _now(),
        "before_json": json.dumps({}, ensure_ascii=False),
        "after_json": json.dumps(
            {"items": items, "version": len(items), "at": _now()}, ensure_ascii=False
        ),
        "actor_ref": actor_ref,
        "request_id": request_id,
    })


async def claim_grant(
    session: AsyncSession,
    event_id: str,
    ref: str,
    target_type: str,
    claim_key: str,
    *,
    actor_ref: str = "",
    request_id: str = "",
) -> bool:
    """原子占用票据：命中同 claim_key 幂等成功，否则追加唯一 claimed 行。

    依赖现有 SQLite 单进程 WAL 与 append-only audit_log；重复占用先查后写，
    写入后立即 commit，使第二个并发 run 在校验阶段即可看到 claimed 行。
    """
    from app.repositories import audit_repo

    rows = (await session.execute(
        select(AuditLog).where(
            AuditLog.event_id == event_id,
            AuditLog.target_type == target_type,
            AuditLog.target_id == ref,
            AuditLog.action == f"{target_type}_claimed",
        ).order_by(AuditLog.id)
    )).scalars().all()
    for row in rows:
        if payload(row).get("claim_key") == claim_key:
            return True
    await audit_repo.insert_audit(session, {
        "event_id": event_id,
        "action": f"{target_type}_claimed",
        "target_type": target_type,
        "target_id": ref,
        "occurred_at": _now(),
        "before_json": json.dumps({}, ensure_ascii=False),
        "after_json": json.dumps({
            "claim_key": claim_key, "at": _now()
        }, ensure_ascii=False),
        "actor_ref": actor_ref,
        "request_id": request_id,
    })
    await session.commit()
    return True


async def insert_workflow_decision_receipt(
    session: AsyncSession,
    run_id: str,
    workflow_id: str,
    receipt: dict,
    *,
    event_id: str | None = None,
    actor_ref: str = "",
    request_id: str = "",
) -> AuditLog:
    """追加结构化人工审批回执；与运行状态快照分离，便于审计检索。"""
    from app.repositories import audit_repo

    row = await audit_repo.insert_audit(session, {
        "event_id": event_id,
        "action": "workflow_gate_decision",
        "target_type": "workflow_run",
        "target_id": run_id,
        "occurred_at": _now(),
        "before_json": json.dumps({"workflow_id": workflow_id}, ensure_ascii=False),
        "after_json": json.dumps(receipt, ensure_ascii=False),
        "actor_ref": actor_ref,
        "request_id": request_id,
    })
    await session.commit()
    return row


async def save_artifact(
    session: AsyncSession, *, artifact_id: str, run_id: str, node_id: str,
    name: str, content: str, mime: str = "text/markdown", version: int = 1,
    sha256: str = "", actor_ref: str = "", request_id: str = "",
) -> dict:
    """追加工作流制品快照（零新增表）；同一 artifact_id 可重复引用，sha256 不变。"""
    from app.repositories import audit_repo

    record = {
        "artifact_id": artifact_id, "run_id": run_id, "node_id": node_id,
        "name": name, "mime": mime, "version": version,
        "sha256": sha256, "content": content, "at": _now(),
    }
    await audit_repo.insert_audit(session, {
        "event_id": None,
        "action": "workflow_artifact",
        "target_type": "workflow_artifact",
        "target_id": artifact_id,
        "occurred_at": _now(),
        "before_json": json.dumps({"run_id": run_id, "node_id": node_id}, ensure_ascii=False),
        "after_json": json.dumps(record, ensure_ascii=False),
        "actor_ref": actor_ref,
        "request_id": request_id,
    }, max_depth=64, max_str=0)
    await session.commit()
    return record


async def get_artifact(session: AsyncSession, artifact_id: str) -> dict | None:
    row = (await session.execute(
        select(AuditLog).where(
            AuditLog.target_type == "workflow_artifact",
            AuditLog.target_id == artifact_id,
            AuditLog.action == "workflow_artifact",
        ).order_by(AuditLog.id.desc()).limit(1)
    )).scalars().first()
    return ({**payload(row), "owner_ref": row.owner_ref or ""} if row else None)


async def list_artifacts(
    session: AsyncSession, run_id: str = "", *, owner_ref: str = "",
) -> list[dict]:
    rows = (await session.execute(
        select(AuditLog).where(
            AuditLog.target_type == "workflow_artifact",
            AuditLog.action == "workflow_artifact",
        ).order_by(AuditLog.id)
    )).scalars().all()
    items = [{**payload(r), "owner_ref": r.owner_ref or ""} for r in rows]
    return [
        i for i in items
        if (not run_id or i.get("run_id") == run_id)
        and (not owner_ref or i.get("owner_ref") == owner_ref)
    ]


async def insert_tool_call_audit(
    session: AsyncSession,
    *,
    event_id: str | None,
    run_id: str,
    agent_id: str,
    tool_name: str,
    version: str,
    request_id: str,
    actor_ref: str = "",
    invocation_id: str = "",
    status: str = "succeeded",
    duration_ms: int = 0,
    error: str = "",
    arguments: dict | None = None,
) -> AuditLog:
    """追加工具级审计：任意调用可追溯 agent_id + tool_name + version + request_id。"""
    from app.repositories import audit_repo

    return await audit_repo.insert_audit(session, {
        "event_id": event_id,
        "action": "agent_tool_call",
        "target_type": "agent_tool_call",
        "target_id": invocation_id or tool_name,
        "occurred_at": _now(),
        "before_json": json.dumps({"run_id": run_id, "agent_id": agent_id}, ensure_ascii=False),
        "after_json": json.dumps({
            "agent_id": agent_id, "tool_name": tool_name, "version": version,
            "request_id": request_id, "invocation_id": invocation_id,
            "status": status, "duration_ms": duration_ms, "error": error,
            "arguments": arguments or {}, "at": _now(),
        }, ensure_ascii=False),
        "actor_ref": actor_ref,
        "request_id": request_id,
    })


async def get_idempotency(
    session: AsyncSession, scope: str, key: str,
) -> dict | None:
    """读取幂等结果快照；scope + key 唯一标识一次业务调用。"""
    if not key:
        return None
    row = (await session.execute(
        select(AuditLog).where(
            AuditLog.target_type == "idempotency",
            AuditLog.target_id == f"{scope}:{key}",
            AuditLog.action == "idempotency_result",
        ).order_by(AuditLog.id.desc()).limit(1)
    )).scalars().first()
    if row is None:
        return None
    return payload(row)


async def save_idempotency(
    session: AsyncSession, scope: str, key: str, result: dict,
    *, actor_ref: str = "", request_id: str = "",
) -> None:
    """追加幂等结果快照（只 INSERT）；同 scope+key 重放直接返回旧结果。"""
    from app.repositories import audit_repo

    if not key:
        return
    await audit_repo.insert_audit(session, {
        "event_id": None,
        "action": "idempotency_result",
        "target_type": "idempotency",
        "target_id": f"{scope}:{key}",
        "occurred_at": _now(),
        "before_json": json.dumps({}, ensure_ascii=False),
        "after_json": json.dumps({
            "scope": scope, "key": key, "result": result, "at": _now()
        }, ensure_ascii=False),
        "actor_ref": actor_ref,
        "request_id": request_id,
    })
    await session.commit()


async def insert_chat_audit(
    session: AsyncSession,
    event_id: str,
    action: str,
    data: dict,
    *,
    target_type: str = "mission_chat",
    actor_ref: str = "",
    request_id: str = "",
) -> AuditLog:
    """统一追加审计行；只 INSERT，不改历史。"""
    from app.repositories import audit_repo

    return await audit_repo.insert_audit(session, {
        "event_id": event_id,
        "action": action,
        "target_type": target_type,
        "target_id": str(data.get("target_id") or ""),
        "occurred_at": data.get("at") or _now(),
        "before_json": json.dumps(data.get("before") or {}, ensure_ascii=False),
        "after_json": json.dumps(data.get("after") or {}, ensure_ascii=False),
        "actor_ref": actor_ref,
        "request_id": request_id,
    })


# ---------------------------------------------------------------------------
# Plan A · L1 事实底座 / 水位 / 指令配置（零新增表：全部复用 audit_log app_config）
# ---------------------------------------------------------------------------

_DREAMING_SOURCE_ACTIONS = ("chat_turn", "group_chat_turn")


async def list_dreaming_source_rows(
    session: AsyncSession, *, since_id: int = 0, limit: int = 200
) -> list[dict]:
    """按 audit id 升序读取 L1 会话记录（单聊 + 群聊），供 Dreaming 增量抽取。

    只读、零新增表；返回项带 audit_id 供 source_audit_id 与水位推进。
    空正文行过滤掉，避免把图片占位消息当成事实素材。
    """
    since = int(since_id or 0)
    cap = max(1, min(int(limit or 200), 1000))
    if since > 0:
        # 增量：从水位之后按 id 升序取最早的 cap 条，逐批推进。
        stmt = (
            select(AuditLog)
            .where(AuditLog.action.in_(_DREAMING_SOURCE_ACTIONS), AuditLog.id > since)
            .order_by(AuditLog.id)
            .limit(cap)
        )
    else:
        # 冷启动（无水位）：取最新的 cap 条，避免历史旧议题占满预算。
        # 查出后按 id 升序返回，保留对话时序供 LLM 理解上下文。
        stmt = (
            select(AuditLog)
            .where(AuditLog.action.in_(_DREAMING_SOURCE_ACTIONS))
            .order_by(AuditLog.id.desc())
            .limit(cap)
        )
    rows = list((await session.execute(stmt)).scalars().all())
    if since == 0:
        rows.reverse()
    out: list[dict] = []
    for row in rows:
        wrapper = payload(row)
        # insert_chat_audit 把正文放在 after 键；老格式直接平铺。两种都兼容。
        data = wrapper.get("after") if isinstance(wrapper.get("after"), dict) else wrapper
        text = str(data.get("text") or "").strip()
        if not text:
            continue
        out.append({
            "audit_id": int(row.id),
            "action": str(row.action),
            "role": str(data.get("role") or ""),
            "agent_id": str(data.get("agent_id") or ""),
            "text": text,
            "at": str(data.get("at") or row.occurred_at or ""),
            "session_id": str(data.get("session_id") or ""),
        })
    return out


async def latest_app_config(
    session: AsyncSession, target_id: str, actor_ref: str | None = None,
) -> AuditLog | None:
    """读取最新一条 app_config 行（按 target_id 区分用途），用户自建配置按 actor_ref 隔离。"""
    actor = _scope(actor_ref)
    stmt = (
        select(AuditLog)
        .where(
            AuditLog.event_id.is_(None),
            AuditLog.target_type == "app_config",
            AuditLog.target_id == target_id,
        )
        .order_by(AuditLog.id.desc())
        .limit(1)
    )
    return (await session.execute(_scoped_stmt(stmt, actor))).scalars().first()


async def insert_app_config(
    session: AsyncSession, target_id: str, data: dict, *,
    actor_ref: str = "", request_id: str = "",
) -> AuditLog:
    """追加一条 app_config 配置行；只 INSERT，不改历史（后行覆盖前行）。"""
    from app.repositories import audit_repo

    return await audit_repo.insert_audit(session, {
        "event_id": None,
        "action": data.get("action") or "app_config",
        "target_type": "app_config",
        "target_id": target_id,
        "occurred_at": _now(),
        "before_json": json.dumps({}, ensure_ascii=False),
        "after_json": json.dumps(data, ensure_ascii=False),
        "actor_ref": actor_ref,
        "request_id": request_id,
    })


async def get_dreaming_watermark(
    session: AsyncSession, actor_ref: str | None = None,
) -> int:
    """Dreaming 已处理的最后一条会话 audit id（按 owner 隔离）；缺省 0。

    水位行 target_id 携带 actor_ref，禁止全局单条水位——否则多用户会互相推进水位、串读他人会话行。
    """
    target = f"memory_dreaming:{_scope(actor_ref) if actor_ref else 'legacy'}"
    row = await latest_app_config(session, target, actor_ref=actor_ref)
    if row is None:
        return 0
    try:
        return max(0, int(payload(row).get("audit_id") or 0))
    except (ValueError, TypeError):
        return 0


async def save_dreaming_watermark(
    session: AsyncSession, audit_id: int, *, actor_ref: str = "", request_id: str = "",
) -> None:
    """推进水位（append-only，按 owner 隔离）；调用方须保证抽取成功后才调用。"""
    owner = _scope(actor_ref) if actor_ref else "legacy"
    await insert_app_config(
        session, f"memory_dreaming:{owner}",
        {"action": "dreaming_state", "audit_id": int(audit_id or 0), "at": _now()},
        actor_ref=actor_ref, request_id=request_id,
    )
    await session.commit()


async def get_dreaming_instruction(session: AsyncSession, default: str = "") -> str:
    """读取可配置 Dreaming 指令；无配置行时返回内置默认指令。"""
    row = await latest_app_config(session, "dreaming_instruction")
    if row is None:
        return default
    return str(payload(row).get("instruction") or "") or default


async def save_dreaming_instruction(
    session: AsyncSession, instruction: str, *, actor_ref: str = "", request_id: str = "",
) -> None:
    """覆盖 Dreaming 指令（append-only 新行），不改历史。"""
    await insert_app_config(
        session, "dreaming_instruction",
        {"action": "memory_config", "instruction": str(instruction or ""), "at": _now()},
        actor_ref=actor_ref, request_id=request_id,
    )
    await session.commit()


# ---------------------------------------------------------------------------
# Plan B Phase 2 · 钉钉 Stream：sessionWebhook 与 allowlist（零新增表，app_config）
# ---------------------------------------------------------------------------

async def get_dingtalk_session_webhooks(session: AsyncSession) -> dict[str, str]:
    """读取钉钉会话 → 一次性回复 webhook 映射（最新配置行覆盖前文）。"""
    row = await latest_app_config(session, "dingtalk_session_webhooks")
    if row is None:
        return {}
    data = payload(row)
    raw = data.get("webhooks")
    if not isinstance(raw, dict):
        return {}
    # 兼容历史 str 值与增强后的 dict 值（dict 里 webhook 字段才是地址）。
    out: dict[str, str] = {}
    for k, v in raw.items():
        if isinstance(v, dict):
            v = v.get("webhook")
        if k and v:
            out[str(k)] = str(v)
    return out


async def get_dingtalk_channel_meta(session: AsyncSession) -> dict[str, dict]:
    """读取钉钉会话元信息（群名/单聊标记/最近发送者与消息，来自入站消息）。"""
    row = await latest_app_config(session, "dingtalk_session_webhooks")
    if row is None:
        return {}
    raw = payload(row).get("meta")
    return {str(k): dict(v) for k, v in raw.items() if isinstance(v, dict)} if isinstance(raw, dict) else {}


async def save_dingtalk_session_webhook(
    session: AsyncSession, chat_id: str, webhook: str, *,
    meta: dict | None = None, actor_ref: str = "", request_id: str = "",
) -> None:
    """持久化单条会话 webhook（读最新→合并→append 新行），不改历史。

    meta 是入站消息携带的会话元信息（title/chat_type/last_sender/last_text），
    用于前端绑定弹窗的「群名联想」；缺省时仅更新 webhook、保留已有 meta。
    """
    if not chat_id or not webhook:
        return
    row = await latest_app_config(session, "dingtalk_session_webhooks")
    data = payload(row) if row is not None else {}
    webhooks = dict(data.get("webhooks") or {})
    # 兼容历史 str 值：统一收敛为 dict 存储（webhook + meta）。
    for k, v in list(webhooks.items()):
        if not isinstance(v, dict):
            webhooks[k] = {"webhook": str(v)}
    metas = dict(data.get("meta") or {})
    cid = str(chat_id)
    webhooks[cid] = {"webhook": str(webhook)}
    if meta:
        prev = metas.get(cid) if isinstance(metas.get(cid), dict) else {}
        metas[cid] = {**prev, **{k: str(v or "") for k, v in meta.items()}, "at": _now()}
    await insert_app_config(
        session, "dingtalk_session_webhooks",
        {"action": "dingtalk_state", "webhooks": webhooks, "meta": metas, "at": _now()},
        actor_ref=actor_ref, request_id=request_id,
    )
    await session.commit()


async def get_dingtalk_allowlist(session: AsyncSession) -> dict:
    """读取钉钉 allowlist；无配置行时返回空（由调用方叠加 env 初始值）。"""
    row = await latest_app_config(session, "dingtalk_stream_allowlist")
    if row is None:
        return {"user_ids": [], "allow_all": False, "chat_ids": []}
    data = payload(row)
    user_ids = data.get("user_ids")
    chat_ids = data.get("chat_ids")
    return {
        "user_ids": [str(x) for x in user_ids] if isinstance(user_ids, list) else [],
        "chat_ids": [str(x) for x in chat_ids] if isinstance(chat_ids, list) else [],
        "allow_all": bool(data.get("allow_all", False)),
    }


async def save_dingtalk_allowlist(
    session: AsyncSession, *, user_ids: list[str] | None = None,
    chat_ids: list[str] | None = None, allow_all: bool = False,
    actor_ref: str = "", request_id: str = "",
) -> dict:
    """覆盖钉钉 allowlist（append-only）；空名单 = 拒绝全部。"""
    data = {
        "action": "allowlist_config",
        "user_ids": [str(x) for x in (user_ids or [])],
        "chat_ids": [str(x) for x in (chat_ids or [])],
        "allow_all": bool(allow_all),
        "at": _now(),
    }
    await insert_app_config(
        session, "dingtalk_stream_allowlist", data,
        actor_ref=actor_ref, request_id=request_id,
    )
    await session.commit()
    return data


# ---------------------------------------------------------------------------
# 聊天窗口 session ↔ 钉钉会话绑定（零新增表，app_config 双向 append-only 投影）
# ---------------------------------------------------------------------------

_BINDING_MODES = ("relay", "assist")


def _binding_forward_target(session_id: str) -> str:
    return f"dingtalk_chat_binding:{session_id}"


def _binding_reverse_target(conversation_id: str) -> str:
    return f"dingtalk_conversation_binding:{conversation_id}"


def _normalize_conversation_id(value: str) -> str:
    cid = str(value or "").strip()
    if cid.startswith("dingtalk:"):
        cid = cid[len("dingtalk:"):].strip()
    return cid


def _binding_view(data: dict, owner_ref: str = "") -> dict:
    cid = str(data.get("conversation_id") or "")
    mode = str(data.get("mode") or "relay")
    return {
        "session_id": str(data.get("session_id") or ""),
        "conversation_id": cid,
        "channel": str(data.get("channel") or (f"dingtalk:{cid}" if cid else "")),
        "bot_id": str(data.get("bot_id") or ""),
        "mode": mode if mode in _BINDING_MODES else "relay",
        "status": str(data.get("status") or "active"),
        "owner_ref": str(owner_ref or data.get("owner_ref") or ""),
        "bound_at": str(data.get("bound_at") or data.get("at") or ""),
    }


async def get_dingtalk_chat_binding(
    session: AsyncSession, session_id: str, *, actor_ref: str | None = None,
) -> dict | None:
    """按前端 chat session_id 读取 active 绑定；未绑定/已解绑返回 None。"""
    sid = str(session_id or "").strip()
    if not sid:
        return None
    row = await latest_app_config(
        session, _binding_forward_target(sid), actor_ref=actor_ref
    )
    if row is None:
        return None
    data = payload(row)
    if data.get("status") != "active":
        return None
    return _binding_view(data, str(row.owner_ref or ""))


async def get_dingtalk_chat_binding_by_conversation(
    session: AsyncSession, conversation_id: str,
) -> dict | None:
    """按钉钉 conversationId 反查 active 绑定（Stream 侧无登录态，不按 actor_ref 过滤）。"""
    cid = _normalize_conversation_id(conversation_id)
    if not cid:
        return None
    row = await latest_app_config(session, _binding_reverse_target(cid), actor_ref=None)
    if row is None:
        return None
    data = payload(row)
    if data.get("status") != "active":
        return None
    return _binding_view(data, str(row.owner_ref or ""))


async def bind_dingtalk_chat_session(
    session: AsyncSession,
    *,
    session_id: str,
    conversation_id: str,
    bot_id: str = "",
    mode: str = "relay",
    actor_ref: str = "",
    request_id: str = "",
) -> dict:
    """追加正反向绑定投影（同一事务、后行覆盖前行，不修改历史）。

    一个 session 至多一个 active 绑定；一个 conversationId 至多被一个 session 占用，
    避免多窗口串台或重复自动回复。重复提交同绑定幂等返回现有值。
    """
    sid = str(session_id or "").strip()
    cid = _normalize_conversation_id(conversation_id)
    if not sid or not cid or len(sid) > 128 or len(cid) > 128:
        raise ValueError("invalid_binding_target")
    mode = mode if mode in _BINDING_MODES else "relay"
    btid = str(bot_id or "").strip()[:128]

    existing = await get_dingtalk_chat_binding(session, sid, actor_ref=actor_ref)
    if (
        existing
        and existing["conversation_id"] == cid
        and existing["mode"] == mode
        and existing["bot_id"] == btid
    ):
        return existing
    if not actor_ref and existing:
        # 匿名态只允许多次幂等提交，禁止无主会话静默改绑他人会话。
        raise ValueError("conversation_already_bound")
    reverse = await get_dingtalk_chat_binding_by_conversation(session, cid)
    if reverse is not None and reverse["session_id"] != sid:
        raise ValueError("conversation_already_bound")

    now = _now()
    forward = {
        "action": "dingtalk_chat_binding",
        "session_id": sid,
        "conversation_id": cid,
        "channel": f"dingtalk:{cid}",
        "bot_id": btid,
        "mode": mode,
        "status": "active",
        "bound_by": "user",
        "bound_at": now,
        "at": now,
    }
    fwd_row = await insert_app_config(
        session, _binding_forward_target(sid), forward,
        actor_ref=actor_ref, request_id=request_id,
    )
    owner = str(fwd_row.owner_ref or actor_ref or "")
    backward = {
        "action": "dingtalk_conversation_binding",
        "session_id": sid,
        "conversation_id": cid,
        "channel": f"dingtalk:{cid}",
        "bot_id": btid,
        "mode": mode,
        "status": "active",
        "owner_ref": owner,
        "bound_at": now,
        "at": now,
    }
    await insert_app_config(
        session, _binding_reverse_target(cid), backward,
        actor_ref=actor_ref, request_id=request_id,
    )
    await session.commit()
    return _binding_view(forward, owner)


async def unbind_dingtalk_chat_session(
    session: AsyncSession, session_id: str, *,
    actor_ref: str = "", request_id: str = "",
) -> bool:
    """追加解绑墓碑（正反向同事务）；无 active 绑定返回 False。"""
    binding = await get_dingtalk_chat_binding(session, session_id, actor_ref=actor_ref)
    if binding is None:
        return False
    now = _now()
    owner = binding["owner_ref"] or actor_ref
    await insert_app_config(
        session, _binding_forward_target(binding["session_id"]),
        {
            "action": "dingtalk_chat_binding",
            "session_id": binding["session_id"],
            "conversation_id": binding["conversation_id"],
            "status": "unbound",
            "owner_ref": owner,
            "at": now,
        },
        actor_ref=owner or actor_ref, request_id=request_id,
    )
    await insert_app_config(
        session, _binding_reverse_target(binding["conversation_id"]),
        {
            "action": "dingtalk_conversation_binding",
            "session_id": binding["session_id"],
            "conversation_id": binding["conversation_id"],
            "status": "unbound",
            "owner_ref": owner,
            "at": now,
        },
        actor_ref=owner or actor_ref, request_id=request_id,
    )
    await session.commit()
    return True


async def list_dingtalk_chat_bindings(
    session: AsyncSession, actor_ref: str | None = None, *,
    session_id: str = "", limit: int = 200,
) -> list[dict]:
    """列出本人 active 绑定（倒序扫描每个 target_id 取最新一行，墓碑即跳过）。"""
    actor = _scope(actor_ref)
    stmt = (
        select(AuditLog)
        .where(
            AuditLog.event_id.is_(None),
            AuditLog.target_type == "app_config",
            AuditLog.action == "dingtalk_chat_binding",
            AuditLog.target_id.like("dingtalk_chat_binding:%"),
        )
        .order_by(AuditLog.id.desc())
        .limit(max(1, min(int(limit or 200), 1000)))
    )
    rows = (await session.execute(_scoped_stmt(stmt, actor))).scalars().all()
    seen: set[str] = set()
    out: list[dict] = []
    for row in rows:
        key = str(row.target_id or "")
        if key in seen:
            continue
        seen.add(key)
        data = payload(row)
        if data.get("status") != "active":
            continue
        view = _binding_view(data, str(row.owner_ref or ""))
        if session_id and view["session_id"] != session_id:
            continue
        out.append(view)
    return out


async def list_recent_dingtalk_channels(
    session: AsyncSession, *, limit: int = 20,
) -> list[dict]:
    """基于已见过的 sessionWebhook 返回候选钉钉会话（脱敏，不返回 webhook URL）。

    附带入站消息记录的元信息（群名/单聊标记/最近发送者与消息），
    前端绑定弹窗据此做「群名联想」，用户无需手动找 conversationId。
    """
    webhooks = await get_dingtalk_session_webhooks(session)
    metas = await get_dingtalk_channel_meta(session)
    cap = max(1, min(int(limit or 20), 50))
    bindings = await list_dingtalk_chat_bindings(session, actor_ref=None, limit=500)
    by_cid = {b["conversation_id"]: b for b in bindings}
    # 最近一次保存的会话排在前面；webhook 字典按首次写入保序，故反转取新。
    out: list[dict] = []
    for cid in list(reversed(list(webhooks.keys())))[:cap]:
        binding = by_cid.get(cid)
        meta = metas.get(cid) or {}
        out.append({
            "conversation_id": cid,
            "channel": f"dingtalk:{cid}",
            "title": str(meta.get("title") or ""),
            "chat_type": str(meta.get("chat_type") or ""),
            "last_sender": str(meta.get("last_sender") or ""),
            "last_text": str(meta.get("last_text") or "")[:80],
            "last_seen_at": str(meta.get("at") or ""),
            "bound": binding is not None,
            "bound_session_id": binding["session_id"] if binding else "",
        })
    return out


# ---------------------------------------------------------------------------
# 聊天窗口会话目录（零新增表，app_config 按用户隔离 append-only 投影）
# 只存会话元数据；消息事实源仍为 audit_log.group_chat_turn，绑定事实源仍为绑定投影。
# ---------------------------------------------------------------------------

def _chat_session_target(session_id: str) -> str:
    return f"chat_session:{session_id}"


def _session_view(data: dict, owner_ref: str = "") -> dict:
    return {
        "session_id": str(data.get("session_id") or ""),
        "name": str(data.get("name") or "新会话"),
        "agent_id": str(data.get("agent_id") or ""),
        "agent_name": str(data.get("agent_name") or ""),
        "pinned": bool(data.get("pinned", False)),
        "preview": str(data.get("preview") or ""),
        "created_at": int(data.get("created_at") or 0),
        "updated_at": int(data.get("updated_at") or 0),
        "status": str(data.get("status") or "active"),
        "owner_ref": str(owner_ref or data.get("owner_ref") or ""),
    }


async def get_chat_session(
    session: AsyncSession, session_id: str, *, actor_ref: str | None = None,
) -> dict | None:
    """读取单个 active 会话元数据；不存在/已删除返回 None。"""
    sid = str(session_id or "").strip()
    if not sid:
        return None
    row = await latest_app_config(session, _chat_session_target(sid), actor_ref=actor_ref)
    if row is None or str(row.action or "") != "chat_session_catalog":
        return None
    data = payload(row)
    if data.get("status") != "active":
        return None
    return _session_view(data, str(row.owner_ref or ""))


async def save_chat_session(
    session: AsyncSession,
    *,
    session_id: str,
    name: str = "新会话",
    agent_id: str = "",
    agent_name: str = "",
    pinned: bool = False,
    preview: str = "",
    created_at: int = 0,
    updated_at: int = 0,
    actor_ref: str = "",
    request_id: str = "",
) -> dict:
    """追加一条会话目录快照（只 INSERT，不改历史；后行覆盖前行）。"""
    sid = str(session_id or "").strip()
    if not sid or len(sid) > 128:
        raise ValueError("invalid_chat_session_id")
    # 墓碑不可被普通 upsert 复活：会话 id 不复用，避免在途持久化（如 LLM 回复
    # 完成后的预览更新）把用户已删除的会话重新写回目录。
    latest = await latest_app_config(session, _chat_session_target(sid), actor_ref=actor_ref)
    if latest is not None and payload(latest).get("status") == "deleted":
        return _session_view(payload(latest), str(latest.owner_ref or ""))
    now_ms = int(time.time() * 1000)
    record = {
        "action": "chat_session_catalog",
        "session_id": sid,
        "name": (str(name or "新会话").strip()[:80] or "新会话"),
        "agent_id": str(agent_id or "")[:128],
        "agent_name": str(agent_name or "")[:128],
        "pinned": bool(pinned),
        "preview": str(preview or "")[:200],
        "created_at": int(created_at or now_ms),
        "updated_at": int(updated_at or now_ms),
        "status": "active",
        "at": _now(),
    }
    row = await insert_app_config(
        session, _chat_session_target(sid), record,
        actor_ref=actor_ref, request_id=request_id,
    )
    await session.commit()
    return _session_view(record, str(row.owner_ref or actor_ref or ""))


async def delete_chat_session(
    session: AsyncSession, session_id: str, *,
    actor_ref: str = "", request_id: str = "",
) -> bool:
    """追加删除墓碑（不物理删历史）；无 active 会话返回 False。"""
    existing = await get_chat_session(session, session_id, actor_ref=actor_ref)
    if existing is None:
        return False
    await insert_app_config(
        session, _chat_session_target(existing["session_id"]),
        {
            "action": "chat_session_catalog",
            "session_id": existing["session_id"],
            "name": existing["name"],
            "status": "deleted",
            "created_at": existing["created_at"],
            "updated_at": int(time.time() * 1000),
            "at": _now(),
        },
        actor_ref=actor_ref or existing["owner_ref"],
        request_id=request_id,
    )
    await session.commit()
    return True


async def list_chat_sessions(
    session: AsyncSession, actor_ref: str | None = None, *, limit: int = 200,
) -> list[dict]:
    """列出本人的 active 会话目录（每个 session_id 取最新一行，墓碑跳过）。

    会话目录是个人对话元数据：严格按 owner 隔离，不走 _scoped_stmt 的
    admin 全量旁路（否则 admin 登录会在聊天窗口看到所有用户的会话）。
    """
    actor = _scope(actor_ref)
    stmt = (
        select(AuditLog)
        .where(
            AuditLog.event_id.is_(None),
            AuditLog.target_type == "app_config",
            AuditLog.action == "chat_session_catalog",
            AuditLog.target_id.like("chat_session:%"),
        )
        .order_by(AuditLog.id.desc())
        .limit(max(1, min(int(limit or 200), 1000)))
    )
    stmt = stmt.where(or_(
        AuditLog.owner_ref == actor,
        and_(AuditLog.owner_ref.is_(None), AuditLog.actor_ref == actor),
    ))
    rows = (await session.execute(stmt)).scalars().all()
    seen: set[str] = set()
    out: list[dict] = []
    for row in rows:
        key = str(row.target_id or "")
        if key in seen:
            continue
        seen.add(key)
        data = payload(row)
        if data.get("status") != "active":
            continue
        out.append(_session_view(data, str(row.owner_ref or "")))
    out.sort(key=lambda s: (s["pinned"], s["updated_at"]), reverse=True)
    return out
