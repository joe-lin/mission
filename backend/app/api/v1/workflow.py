"""通用工作流 API（零新增表；定义与运行状态均为 audit_log 投影）。"""
from __future__ import annotations

import asyncio
import json
import uuid
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, Query, Request
from fastapi.responses import StreamingResponse
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from agent.runtime.workflow_engine import StaleWorkflowStateError, engine, topological_waves
from app.core.actor_ref import server_actor_ref
from app.core.errors import ConflictError, NotFoundError, ValidationError
from app.core.responses import success
from app.repositories import chat_repo
from app.services import outbox_service
from app.workflows import (
    CODE_DELIVERY_ID, DEFAULT_ID, DEFAULT_TASK_ID, PICTURE_BOOK_ID, STOCK_INVESTMENT_ID,
    WECHAT_ARTICLE_ID, code_delivery_workflow, default_workflow, default_task_workflow,
    picture_book_workflow, stock_investment_workflow, wechat_article_workflow,
)
from app.schemas.workflow import (
    WorkflowApproveIn, WorkflowCloneIn, WorkflowContinueIn, WorkflowDefinition,
    WorkflowNodeRerunIn, WorkflowOut, WorkflowRenameIn, WorkflowRunIn, WorkflowSaveIn,
)
from dependencies import get_session

router = APIRouter(prefix="/workflows", tags=["workflow"])

# 预置工作流：无快照时回落到代码内定义，始终出现在列表中。
_BUILTIN: dict[str, callable] = {
    DEFAULT_ID: default_workflow,
    DEFAULT_TASK_ID: default_task_workflow,
    STOCK_INVESTMENT_ID: stock_investment_workflow,
    CODE_DELIVERY_ID: code_delivery_workflow,
    PICTURE_BOOK_ID: picture_book_workflow,
    WECHAT_ARTICLE_ID: wechat_article_workflow,
}


def _normalize_script_meta(definition: WorkflowDefinition) -> WorkflowDefinition:
    """把节点顶层 script_* 字段回填到 meta，供配置面板展示与处理器读取。

    历史快照可能只写了顶层字段；meta 中已有值（用户在页面上改过）优先保留。
    """
    for node in definition.nodes:
        if node.kind != "script":
            continue
        node.meta.setdefault("script_language", node.script_language)
        node.meta.setdefault("script_path", node.script_path)
        node.meta.setdefault("timeout_s", node.timeout_s)
        node.meta.setdefault("cwd", node.cwd)
        node.meta.setdefault("env_allowlist", list(node.env_allowlist))
    return definition


def _brief_definition(definition: WorkflowDefinition) -> dict:
    """列表/版本下拉用的轻量定义：去掉脚本正文、meta 与坐标等大字段。

    实例页的版本配置展示只需要节点 id/name/kind/depends_on 与边端点；
    画布编辑所需的完整定义由 GET /workflows/{id} 按需获取。
    """
    return {
        "version": definition.version,
        "name": definition.name,
        "nodes": [
            {
                "id": n.id, "name": n.name, "kind": n.kind,
                "depends_on": list(n.depends_on),
            }
            for n in definition.nodes
        ],
        "edges": [
            {
                "id": e.id, "source": e.source, "target": e.target,
                "when": e.when, "label": e.label,
            }
            for e in definition.edges
        ],
    }


def _run_summary(state: dict) -> dict:
    """运行列表摘要投影：省略 definition_snapshot / inputs / events / history 等大字段。

    展开某条运行时前端再按需 GET /workflows/{id}/runs/{run_id} 拉完整快照，
    避免 200 条运行把几十 MB 状态一次性塞进列表响应。
    """
    started_at = ""
    for e in state.get("events") or []:
        if isinstance(e, dict) and e.get("event") == "run_started":
            started_at = str(e.get("at") or "")
            break
    nodes = []
    for n in state.get("node_states") or []:
        if not isinstance(n, dict):
            continue
        nodes.append({
            "node_id": n.get("node_id", ""),
            "status": n.get("status", ""),
            "error": n.get("error", ""),
            "attempts": n.get("attempts", 0),
            "artifact_id": n.get("artifact_id", ""),
            "has_inputs": bool(n.get("inputs")),
            "has_output": bool(n.get("output")),
        })
    return {
        "run_id": state.get("run_id", ""),
        "workflow_id": state.get("workflow_id", ""),
        "workflow_version": state.get("workflow_version"),
        "status": state.get("status", ""),
        "mode": state.get("mode", ""),
        "started_at": started_at,
        "node_states": nodes,
        "summary": True,
    }


def _builtin(workflow_id: str) -> WorkflowDefinition | None:
    factory = _BUILTIN.get(workflow_id)
    return _normalize_script_meta(factory()) if factory else None


def _ctx(request: Request) -> tuple[str, str]:
    return server_actor_ref(request), request.headers.get("x-request-id", "")


def _is_admin(request: Request) -> bool:
    """P1 兼容别名：判定统一收敛到 roles.require_config_scope（config:global）。"""
    from app.core.errors import AppError
    from app.core.roles import require_config_scope
    try:
        require_config_scope(request)
        return True
    except AppError:
        return False


def _now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")


def _idem_key(request: Request, body=None) -> str:
    """幂等键优先取请求体，兼容 X-Idempotency-Key 头。"""
    return str(
        getattr(body, "idempotency_key", "") or request.headers.get("x-idempotency-key", "") or ""
    ).strip()


def _definition_from_row(row) -> WorkflowDefinition | None:
    if row is None:
        return None
    data = chat_repo.payload(row)
    raw = data.get("definition")
    if not isinstance(raw, dict):
        return None
    try:
        return _normalize_script_meta(WorkflowDefinition.model_validate(raw))
    except (ValueError, TypeError):
        return None


async def _resolve_definition(
    session: AsyncSession, workflow_id: str, version: int | None = None,
    *, prefer_builtin: bool = False,
) -> WorkflowDefinition:
    """按指定版本（或最新版）读取定义；默认工作流无快照时回落内置定义。

    prefer_builtin=True：聊天/CLI 工具触发时用内置定义，避免 DB 里同 id 的
    历史脏快照（如 stock-investment 下存了别的工作流）覆盖内置流程。
    """
    builtin = _builtin(workflow_id)
    if prefer_builtin and builtin is not None:
        return builtin
    if version is not None:
        item = await chat_repo.get_workflow_version(session, workflow_id, version)
        if item is not None:
            return _normalize_script_meta(WorkflowDefinition.model_validate(item["definition"]))
        if builtin is None:
            raise NotFoundError()
        return builtin
    definition = _definition_from_row(await chat_repo.latest_workflow(session, workflow_id))
    if definition is None and builtin is None:
        raise NotFoundError()
    return definition or builtin


def _snapshot_steps_intact(snap: dict) -> bool:
    """历史快照曾被写库脱敏 max_depth=8 截断成 "[max_depth]"，这类快照不可用于重跑。"""
    for node in snap.get("nodes") or []:
        if not isinstance(node, dict) or node.get("kind") != "agent_flow":
            continue
        steps = ((node.get("meta") or {}).get("steps") or []) if isinstance(node.get("meta"), dict) else []
        if not isinstance(steps, list) or not steps:
            continue
        for step in steps:
            if not isinstance(step, dict) or any(str(v) == "[max_depth]" for v in step.values()):
                return False
    return True


async def _definition_for_state(session, state) -> WorkflowDefinition:
    """运行实例优先复用启动时落库的 definition_snapshot。

    工作流后续编辑会生成新版本；若重跑/继续按 state.workflow_version 重新解析，
    可能拿到不含该节点的旧版本，导致「未知节点: xxx」。实例自身快照才是该 run
    的真实定义，缺失、不可解析或含历史脱敏占位符时回退按版本解析。
    """
    snap = getattr(state, "definition_snapshot", None) or {}
    if (
        isinstance(snap, dict) and isinstance(snap.get("nodes"), list) and snap["nodes"]
        and _snapshot_steps_intact(snap)
    ):
        try:
            return _normalize_script_meta(WorkflowDefinition.model_validate(snap))
        except (ValueError, TypeError):
            pass
    return await _resolve_definition(session, state.workflow_id, state.workflow_version)


async def _persist_definition(
    session: AsyncSession, workflow_id: str, definition: WorkflowDefinition,
    *, actor_ref: str, request_id: str,
) -> WorkflowDefinition:
    """追加定义快照；只有当前版本已被实例跑过才递增版本号。

    未被运行过的版本允许被多次保存覆盖（快照按 version 去重取最新），
    因此「v1 跑过 → 后续改动都算 v2 → v2 跑过才升 v3」。
    """
    prev = await chat_repo.latest_workflow(session, workflow_id)
    prev_version = int(chat_repo.payload(prev).get("definition", {}).get("version") or 0) if prev else 0
    if prev_version <= 0:
        # 预置工作流没有保存快照时以代码内版本为基线，避免其历史实例被覆盖。
        builtin = _builtin(workflow_id)
        prev_version = builtin.version if builtin is not None else 0
    if prev_version <= 0:
        definition.version = 1
    else:
        # 只需判断该版本是否跑过：limit=1 命中即停，无需扫描全部历史。
        runs = await chat_repo.list_workflow_runs(session, workflow_id, prev_version, limit=1)
        definition.version = prev_version + 1 if runs else prev_version
    await chat_repo.insert_workflow(
        session, workflow_id, definition.model_dump(mode="json"),
        actor_ref=actor_ref, request_id=request_id,
    )
    return definition


@router.get("")
async def list_workflows(session: AsyncSession = Depends(get_session)):
    """列出所有已保存工作流；五步编排作为预置实例始终在列。"""
    rows = await chat_repo.list_workflows(session)
    out: list[dict] = []
    seen: set[str] = set()
    for row in rows:
        wid = str(chat_repo.payload(row).get("workflow_id") or row.target_id or "")
        definition = _definition_from_row(row)
        if definition is None:
            continue
        seen.add(wid)
        out.append({
            "workflow_id": wid, "name": definition.name, "version": definition.version,
            "definition": _brief_definition(definition),
            "updated_at": chat_repo.payload(row).get("at", ""),
            "is_builtin": wid in _BUILTIN,
        })
    # 预置工作流始终在列：已保存快照用快照，未保存用内置定义，排在最前。
    # 已被管理员删除（墓碑）的预置项不再补回。
    for wid in reversed(list(_BUILTIN)):
        if wid not in seen and not await chat_repo.workflow_is_deleted(session, wid):
            row = await chat_repo.latest_workflow(session, wid)
            definition = _definition_from_row(row) or _builtin(wid)
            out.insert(0, {
                "workflow_id": wid, "name": definition.name, "version": definition.version,
                "definition": _brief_definition(definition),
                "updated_at": chat_repo.payload(row).get("at", "") if row else "",
                "is_builtin": True,
            })
    return success(out)


@router.get("/{workflow_id}/versions")
async def list_workflow_versions(
    workflow_id: str,
    include_definition: bool = Query(False, description="返回完整定义（含脚本正文）；默认只返回轻量摘要"),
    session: AsyncSession = Depends(get_session),
):
    """列出工作流所有已保存版本（倒序），供实例页选择。"""
    items = await chat_repo.list_workflow_versions(session, workflow_id)
    for item in items:
        raw = item.get("definition")
        if isinstance(raw, dict):
            try:
                definition = _normalize_script_meta(WorkflowDefinition.model_validate(raw))
                item["definition"] = (
                    definition.model_dump(mode="json") if include_definition
                    else _brief_definition(definition)
                )
            except (ValueError, TypeError):
                pass
    builtin = _builtin(workflow_id)
    if not items and builtin is not None:
        items = [{
            "workflow_id": workflow_id, "version": builtin.version,
            "name": builtin.name,
            "definition": builtin.model_dump(mode="json") if include_definition else _brief_definition(builtin),
            "updated_at": "",
        }]
    return success(items)


@router.get("/{workflow_id}")
async def get_workflow(
    workflow_id: str, version: int | None = None,
    session: AsyncSession = Depends(get_session),
):
    definition = await _resolve_definition(session, workflow_id, version)
    updated_at = ""
    if version is None:
        row = await chat_repo.latest_workflow(session, workflow_id)
        updated_at = chat_repo.payload(row).get("at", "") if row else ""
    else:
        item = await chat_repo.get_workflow_version(session, workflow_id, version)
        updated_at = (item or {}).get("updated_at", "")
    return success(WorkflowOut(
        workflow_id=workflow_id, name=definition.name, version=definition.version,
        definition=definition, updated_at=updated_at,
        is_builtin=workflow_id in _BUILTIN,
    ).model_dump())


@router.put("/{workflow_id}")
async def save_workflow(
    workflow_id: str, body: WorkflowSaveIn, request: Request,
    session: AsyncSession = Depends(get_session),
):
    if workflow_id in _BUILTIN and not _is_admin(request):
        raise ValidationError("预置工作流不可保存修改，仅管理员可操作（需重新登录刷新角色）")
    actor_ref, request_id = _ctx(request)
    definition = _normalize_script_meta(body.definition)
    definition.name = body.name or definition.name
    definition = await _persist_definition(
        session, workflow_id, definition, actor_ref=actor_ref, request_id=request_id
    )
    await session.commit()
    return success(WorkflowOut(
        workflow_id=workflow_id, name=definition.name, version=definition.version,
        definition=definition,
    ).model_dump())


@router.put("/{workflow_id}/rename")
async def rename_workflow(
    workflow_id: str, body: WorkflowRenameIn, request: Request,
    session: AsyncSession = Depends(get_session),
):
    """只改名称：沿用最新节点定义追加新版本，历史实例仍绑定原版本。"""
    if workflow_id in _BUILTIN and not _is_admin(request):
        raise ValidationError("预置工作流不可改名，仅管理员可操作（需重新登录刷新角色）")
    actor_ref, request_id = _ctx(request)
    name = body.name.strip()
    if not name:
        raise ValidationError("工作流名称不能为空")
    definition = await _resolve_definition(session, workflow_id)
    definition.name = name
    definition = await _persist_definition(
        session, workflow_id, definition, actor_ref=actor_ref, request_id=request_id
    )
    await session.commit()
    return success(WorkflowOut(
        workflow_id=workflow_id, name=definition.name, version=definition.version,
        definition=definition,
    ).model_dump())


@router.delete("/{workflow_id}")
async def delete_workflow(
    workflow_id: str, request: Request,
    session: AsyncSession = Depends(get_session),
):
    """删除自定义工作流（append-only tombstone）；预置工作流仅管理员可删。"""
    if workflow_id in _BUILTIN and not _is_admin(request):
        raise ValidationError("预置工作流不可删除，仅管理员可操作（需重新登录刷新角色）")
    actor_ref, request_id = _ctx(request)
    # 预置工作流默认无快照，允许直接写墓碑（admin 专属）；自定义项须存在。
    if workflow_id not in _BUILTIN:
        row = await chat_repo.latest_workflow(session, workflow_id)
        if row is None:
            raise NotFoundError()
    await chat_repo.insert_workflow_deleted(
        session, workflow_id, actor_ref=actor_ref, request_id=request_id
    )
    await session.commit()
    return success({"workflow_id": workflow_id, "deleted": True})


@router.post("/{workflow_id}/clone")
async def clone_workflow(
    workflow_id: str, body: WorkflowCloneIn, request: Request,
    session: AsyncSession = Depends(get_session),
):
    """从现有定义复制出新工作流；历史运行与版本仍归原工作流。"""
    actor_ref, request_id = _ctx(request)
    definition = await _resolve_definition(session, workflow_id, body.version)
    definition.name = body.name.strip() or f"{definition.name or workflow_id} 副本"
    new_id = f"wf-{uuid.uuid4().hex[:12]}"
    while await chat_repo.latest_workflow(session, new_id) is not None:
        new_id = f"wf-{uuid.uuid4().hex[:12]}"
    definition = await _persist_definition(
        session, new_id, definition, actor_ref=actor_ref, request_id=request_id
    )
    await session.commit()
    return success(WorkflowOut(
        workflow_id=new_id, name=definition.name, version=definition.version,
        definition=definition,
    ).model_dump())


@router.post("/{workflow_id}/runs")
async def start_run(
    workflow_id: str, body: WorkflowRunIn, request: Request,
    session: AsyncSession = Depends(get_session),
):
    from app.core.principal_invalidation import enforce_principal_freshness

    await enforce_principal_freshness(request)
    actor_ref, request_id = _ctx(request)
    idem_key = _idem_key(request, body)
    idem_scope = f"workflow_start:{workflow_id}"
    cached = await chat_repo.get_idempotency(session, idem_scope, idem_key)
    if cached is not None:
        return success(cached.get("result") or {})
    definition = await _resolve_definition(session, workflow_id, body.workflow_version)
    # 通用引擎校验：DAG 必须可拓扑求解（无环），不绑定五步结构。
    try:
        topological_waves(definition)
    except ValueError as exc:
        raise ValidationError(str(exc))

    # live 启动不再要求绑定审批票据：无票据时由引擎按显式策略
    # (live_gate.require_bound_approval_on_rerun: false) 派生一次性 live 授权；
    # 若调用方显式携带 execution_approval_ref，则仍按绑定票据严格校验。
    unbound_live = not bool(body.execution_approval_ref)

    run_id = uuid.uuid4().hex[:16]
    state = await engine.start(
        session, definition, workflow_id, event_id=body.event_id,
        inputs=body.input, actor_ref=actor_ref, request_id=request_id, run_id=run_id,
        session_id=body.session_id, mode=body.mode,
        approval_ref=body.approval_ref, execution_approval_ref=body.execution_approval_ref,
    )
    # 阶段 3：先登记 outbox，再立即推进；中途崩溃可由 /runtime/outbox/drain 恢复。
    task_id = f"run-{run_id}"
    await outbox_service.enqueue(
        session, topic="workflow_advance", task_id=task_id, run_id=run_id,
        payload_data={
            "workflow_id": workflow_id, "run_id": run_id,
            "mode": body.mode, "input": body.input,
            "rerun_unbound": unbound_live,
        },
        idempotency_key=f"run:{run_id}", event_id=body.event_id,
        actor_ref=actor_ref, request_id=request_id,
    )
    if body.background:
        # Run 化：启动即返回 run_id，推进交给 Worker（需 EVENT_WORKER_ENABLED 或手动 drain）。
        # outbox task 已登记，崩溃/未开 Worker 均可由 /runtime/outbox/drain 恢复。
        from app.services import event_worker
        event_worker.notify()
    else:
        try:
            # 立即推进：run() 遇 human_gate 会停在 waiting 并返回，不会一直 pending。
            base_id = await chat_repo.latest_workflow_run_id(session, run_id)
            state = await engine.run(
                session, definition, state, workflow_id=workflow_id,
                inputs=body.input, actor_ref=actor_ref, request_id=request_id,
                expected_state_id=base_id, rerun_unbound=unbound_live,
            )
        except StaleWorkflowStateError as exc:
            raise ConflictError(str(exc)) from exc
        except Exception as exc:  # noqa: BLE001 - 交给 outbox 按退避恢复
            await outbox_service.fail(session, task_id, f"{type(exc).__name__}: {exc}")
            raise
        await outbox_service.complete(
            session, task_id,
            {"run_id": run_id, "status": state.status, "trace_id": state.trace_id},
        )
    result = state.model_dump()
    await chat_repo.save_idempotency(
        session, idem_scope, idem_key, result, actor_ref=actor_ref, request_id=request_id
    )
    return success(result)


@router.get("/{workflow_id}/runs")
async def list_runs(
    workflow_id: str, workflow_version: int | None = None,
    limit: int = Query(200, ge=1, le=1000),
    summary: bool = Query(True, description="默认返回轻量摘要；传 false 返回完整运行态"),
    session: AsyncSession = Depends(get_session),
):
    # SQL 侧按 run_id 取最新一行并 LIMIT，列表默认只返回轻量摘要；
    # 展开某条运行再由前端按需拉完整快照，避免运行数与状态体积线性放大。
    rows = await chat_repo.list_workflow_runs(session, workflow_id, workflow_version, limit=limit)
    out = []
    for row in rows:
        data = chat_repo.payload(row)
        state = data.get("state")
        if isinstance(state, dict):
            out.append(_run_summary(state) if summary else state)
    return success(out)


@router.get("/{workflow_id}/runs/{run_id}")
async def get_run(workflow_id: str, run_id: str, session: AsyncSession = Depends(get_session)):
    row = await chat_repo.latest_workflow_run(session, run_id)
    if row is None:
        raise NotFoundError()
    data = chat_repo.payload(row)
    state = data.get("state") or {}
    if state.get("workflow_id") and state.get("workflow_id") != workflow_id:
        raise NotFoundError()
    return success(state)


@router.get("/{workflow_id}/runs/{run_id}/wait")
async def wait_run(
    workflow_id: str, run_id: str,
    timeout: float = Query(30, ge=0, le=300),
    interval: float = Query(0.5, ge=0.1, le=5),
    session: AsyncSession = Depends(get_session),
):
    """Run 化：等待 run 到终态（后台 Worker 推进时供 HTTP 侧 wait）。

    返回当前 state；超时未终态返回 status='running' 与 waited/timed_out 标记。
    不在这里驱动引擎——推进职责只在 Worker / continue 端点。
    """
    from app.schemas.workflow import TERMINAL_STATUSES

    deadline = asyncio.get_running_loop().time() + timeout
    last = None
    while True:
        row = await chat_repo.latest_workflow_run(session, run_id)
        if row is not None:
            data = chat_repo.payload(row)
            state = dict(data.get("state") or {})
            if state.get("workflow_id") and state.get("workflow_id") != workflow_id:
                raise NotFoundError()
            last = state
            if state.get("status") in TERMINAL_STATUSES:
                return success({**state, "waited": True, "timed_out": False})
        now = asyncio.get_running_loop().time()
        if last is None:
            raise NotFoundError()
        if now >= deadline:
            return success({**last, "waited": True, "timed_out": True})
        await asyncio.sleep(interval)


@router.post("/{workflow_id}/runs/{run_id}/continue")
async def continue_run(
    workflow_id: str, run_id: str, body: WorkflowContinueIn,
    request: Request, session: AsyncSession = Depends(get_session),
):
    actor_ref, request_id = _ctx(request)
    idem_key = _idem_key(request)
    idem_scope = f"workflow_continue:{run_id}"
    cached = await chat_repo.get_idempotency(session, idem_scope, idem_key)
    if cached is not None:
        return success(cached.get("result") or {})
    row = await chat_repo.latest_workflow_run(session, run_id)
    if row is None:
        raise NotFoundError()
    data = chat_repo.payload(row)
    from app.schemas.workflow import WorkflowRunState
    try:
        state = WorkflowRunState.model_validate(data.get("state") or {})
    except (ValueError, TypeError):
        raise ValidationError("运行状态损坏")
    if state.workflow_id != workflow_id:
        raise NotFoundError()
    # 失败重跑时允许刷新票据：过期/已被占用的票据不更新会再次失败。
    if body.approval_ref:
        state.approval_ref = body.approval_ref
    if body.execution_approval_ref:
        state.execution_approval_ref = body.execution_approval_ref
    # 旧 run 无 workflow_version 时回落最新版，保证历史数据可用。
    definition = await _definition_for_state(session, state)
    try:
        state = await engine.run(
            session, definition, state, workflow_id=workflow_id,
            actor_ref=actor_ref, request_id=request_id,
            expected_state_id=int(row.id),
            # 运行级「重跑 / 继续」同样属于重跑：历史无票运行按显式策略降级，
            # 与单节点重跑一致，避免实例页点「重跑」仍报缺少绑定审批票据。
            rerun_unbound=not bool(state.execution_approval_ref),
        )
    except StaleWorkflowStateError as exc:
        raise ConflictError(str(exc)) from exc
    from app.services import workflow_chat_service
    if workflow_chat_service.is_chat_source(state.inputs):
        await workflow_chat_service.post_card(
            session, state,
            chat_session_id=str((getattr(state, "inputs", {}) or {}).get("chat_session_id") or ""),
            actor_ref=actor_ref, request_id=request_id, title=definition.name,
        )
    result = state.model_dump()
    await chat_repo.save_idempotency(
        session, idem_scope, idem_key, result, actor_ref=actor_ref, request_id=request_id
    )
    return success(result)


@router.post("/{workflow_id}/runs/{run_id}/nodes/{node_id}/rerun")
async def rerun_workflow_node(
    workflow_id: str, run_id: str, node_id: str, body: WorkflowNodeRerunIn,
    request: Request, session: AsyncSession = Depends(get_session),
):
    """重跑指定节点；默认连带下游，only_node=True 时只重跑当前节点。"""
    actor_ref, request_id = _ctx(request)
    idem_key = _idem_key(request, body)
    idem_scope = f"workflow_node_rerun:{run_id}:{node_id}:{'only' if body.only_node else 'downstream'}"
    cached = await chat_repo.get_idempotency(session, idem_scope, idem_key)
    if cached is not None:
        return success(cached.get("result") or {})

    row = await chat_repo.latest_workflow_run(session, run_id)
    if row is None:
        raise NotFoundError()
    data = chat_repo.payload(row)
    from app.schemas.workflow import WorkflowRunState
    try:
        state = WorkflowRunState.model_validate(data.get("state") or {})
    except (ValueError, TypeError):
        raise ValidationError("运行状态损坏")
    if state.workflow_id != workflow_id:
        raise NotFoundError()

    if body.approval_ref:
        state.approval_ref = body.approval_ref
    if body.execution_approval_ref:
        state.execution_approval_ref = body.execution_approval_ref
    definition = await _definition_for_state(session, state)
    try:
        if body.background:
            # 只重置 + 落库，LLM 推进交给 Worker：HTTP 不再等待整轮真实调用。
            state, _ = engine.prepare_node_rerun(
                definition, state, node_id, actor_ref=actor_ref, request_id=request_id,
                only_node=body.only_node,
            )
            await engine._persist(
                session, run_id, workflow_id, state, state.event_id, actor_ref, request_id,
                expected_state_id=int(row.id),
            )
            # task_id / 幂等键必须每次重跑唯一：前端通常不传 request_id，若用
            # request_id[:8] or 'bg' 作后缀，同一节点第二次重跑会因幂等键命中
            # 被 enqueue 去重而不再入队，节点状态重置为 pending 后永远没人推进。
            # 用 uuid 后缀保证每次重跑都能入队；调用方显式给的 idempotency_key 仍优先。
            rerun_token = (request_id[:8] or "") + uuid.uuid4().hex[:8]
            task_id = f"node-rerun-{run_id}-{node_id}-{rerun_token}"
            await outbox_service.enqueue(
                session, topic="workflow_advance", task_id=task_id, run_id=run_id,
                payload_data={
                    "workflow_id": workflow_id, "run_id": run_id,
                    "mode": state.mode, "input": {},
                    "rerun_unbound": not bool(state.execution_approval_ref),
                    "approval_ref": state.approval_ref,
                    "execution_approval_ref": state.execution_approval_ref,
                },
                idempotency_key=idem_key or f"node-rerun:{run_id}:{node_id}:{rerun_token}",
                event_id=state.event_id, actor_ref=actor_ref, request_id=request_id,
            )
            from app.services import event_worker
            event_worker.notify()
        else:
            state = await engine.rerun_node(
                session, definition, state, node_id,
                workflow_id=workflow_id, actor_ref=actor_ref, request_id=request_id,
                only_node=body.only_node, expected_state_id=int(row.id),
                rerun_unbound=not bool(state.execution_approval_ref),
            )
    except StaleWorkflowStateError as exc:
        raise ConflictError(str(exc)) from exc
    except ValueError as exc:
        raise ValidationError(str(exc))

    result = state.model_dump()
    await chat_repo.save_idempotency(
        session, idem_scope, idem_key, result, actor_ref=actor_ref, request_id=request_id
    )
    return success(result)


@router.post("/{workflow_id}/runs/{run_id}/decision")
async def decide_gate(
    workflow_id: str, run_id: str, body: WorkflowApproveIn, request: Request,
    session: AsyncSession = Depends(get_session),
):
    from app.core.principal_invalidation import enforce_principal_freshness

    await enforce_principal_freshness(request)
    actor_ref, request_id = _ctx(request)
    idem_key = _idem_key(request, body)
    idem_scope = f"workflow_decision:{run_id}:{body.node_id}:{body.decision}"
    cached = await chat_repo.get_idempotency(session, idem_scope, idem_key)
    if cached is not None:
        return success(cached.get("result") or {})
    row = await chat_repo.latest_workflow_run(session, run_id)
    if row is None:
        raise NotFoundError()
    data = chat_repo.payload(row)
    from app.schemas.workflow import WorkflowRunState
    try:
        state = WorkflowRunState.model_validate(data.get("state") or {})
    except (ValueError, TypeError):
        raise ValidationError("运行状态损坏")
    waiting_at = next(
        (e.get("at", "") for e in reversed(state.events)
         if e.get("event") == "gate_waiting" and e.get("node_id") == body.node_id),
        "",
    )
    receipt = {
        "run_id": run_id, "workflow_id": workflow_id, "node_id": body.node_id,
        "decision": body.decision, "reason": body.reason, "scope": body.scope,
        "modified_args": body.modified_args or {},
        "context_id": f"{run_id}:{body.node_id}:{waiting_at or 'unknown'}",
        "actor_ref": actor_ref, "request_id": request_id,
    }
    definition = await _definition_for_state(session, state)
    try:
        state = await engine.approve(
            session, state, body.node_id, body.decision, workflow_id=workflow_id,
            definition=definition, reason=body.reason, scope=body.scope,
            modified_args=body.modified_args, actor_ref=actor_ref, request_id=request_id,
            expected_state_id=int(row.id),
        )
    except StaleWorkflowStateError as exc:
        raise ConflictError(str(exc)) from exc
    await chat_repo.insert_workflow_decision_receipt(
        session, run_id, workflow_id, receipt,
        event_id=state.event_id, actor_ref=actor_ref, request_id=request_id,
    )
    from app.services import workflow_chat_service
    if workflow_chat_service.is_chat_source(state.inputs):
        await workflow_chat_service.post_card(
            session, state,
            chat_session_id=str((getattr(state, "inputs", {}) or {}).get("chat_session_id") or ""),
            actor_ref=actor_ref, request_id=request_id,
            text=(
                f"已记录审批：{body.node_id} → {body.decision}"
                + (f"\n原因：{body.reason}" if body.reason else "")
            ),
        )
    result = {"state": state.model_dump(), "receipt": receipt}
    await chat_repo.save_idempotency(
        session, idem_scope, idem_key, result, actor_ref=actor_ref, request_id=request_id
    )
    return success(result)


@router.post("/{workflow_id}/runs/{run_id}/cancel")
async def cancel_run(
    workflow_id: str, run_id: str, request: Request,
    session: AsyncSession = Depends(get_session),
):
    """阶段 3：显式取消运行；终态不可取消，同时取消对应 outbox 任务。"""
    actor_ref, request_id = _ctx(request)
    row = await chat_repo.latest_workflow_run(session, run_id)
    if row is None:
        raise NotFoundError()
    from app.schemas.workflow import WorkflowRunState
    state = WorkflowRunState.model_validate(chat_repo.payload(row).get("state") or {})
    try:
        state.transition("cancelled", reason="user_cancel", actor_ref=actor_ref, request_id=request_id)
    except ValueError as exc:
        raise ValidationError(str(exc))
    state.events.append({"at": _now(), "event": "run_cancelled", "trace_id": state.trace_id})
    try:
        saved = await engine._persist_and_return(
            session, state, workflow_id, actor_ref, request_id,
            expected_state_id=int(row.id),
        )
    except StaleWorkflowStateError as exc:
        raise ConflictError(str(exc)) from exc
    await outbox_service.cancel(session, f"run-{run_id}", reason="user_cancel")
    return success(saved.model_dump())


@router.get("/{workflow_id}/runs/{run_id}/stream")
async def stream_run(
    workflow_id: str, run_id: str, request: Request,
):
    """SSE 推送运行进度；断线后客户端可重新订阅并重放全量事件。

    不注入 Depends(get_session)：SSE 是长连接，若整条流持有同一个 AsyncSession，
    其数据库连接会被独占到流结束（最多 150s），多标签页/反复重连将耗尽连接池，
    拖慢普通刷新请求。每轮轮询用独立短会话，查询完立即归还连接。
    """
    import settings
    from app.core.errors import AppError

    # §2 fail-closed 红线 1：认证态下 SSE 必须持有在 middleware reset 前捕获的 Principal
    if settings.AUTH_ENABLED and settings.mission_policy_startup_check:
        if getattr(request.state, "principal", None) is None:
            raise AppError(code=40100, message="SSE 缺少已验证 Principal，拒绝建立流", http_status=401)

    from models import AsyncSessionFactory

    async def events():
        last_count = -1
        for _ in range(300):
            if await request.is_disconnected():
                break
            async with AsyncSessionFactory() as session:
                row = await chat_repo.latest_workflow_run(session, run_id)
            if row is None:
                break
            state = chat_repo.payload(row).get("state") or {}
            evts = state.get("events") or []
            for evt in evts[last_count + 1:] if len(evts) > last_count else []:
                yield f"data: {json.dumps(evt, ensure_ascii=False)}\n\n"
            last_count = len(evts) - 1
            if state.get("status") in ("succeeded", "failed", "cancelled", "rejected"):
                yield f"data: {json.dumps({'event': 'run_end', 'status': state['status']}, ensure_ascii=False)}\n\n"
                break
            await asyncio.sleep(0.5)

    return StreamingResponse(
        events(), media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )
