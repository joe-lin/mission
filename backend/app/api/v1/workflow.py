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

from agent.runtime.workflow_bridge import (
    CODE_DELIVERY_ID, STOCK_INVESTMENT_ID, code_delivery_workflow,
    default_workflow, stock_investment_workflow,
)
from agent.runtime.workflow_engine import engine, topological_waves
from app.core.actor_ref import server_actor_ref
from app.core.errors import NotFoundError, ValidationError
from app.core.responses import success
from app.repositories import chat_repo
from app.services import outbox_service
from app.schemas.workflow import (
    WorkflowApproveIn, WorkflowCloneIn, WorkflowContinueIn, WorkflowDefinition,
    WorkflowNodeRerunIn, WorkflowOut, WorkflowRenameIn, WorkflowRunIn, WorkflowSaveIn,
)
from dependencies import get_session

router = APIRouter(prefix="/workflows", tags=["workflow"])

DEFAULT_ID = "default-five-step"

# 预置工作流：无快照时回落到代码内定义，始终出现在列表中。
_BUILTIN: dict[str, callable] = {
    DEFAULT_ID: default_workflow,
    STOCK_INVESTMENT_ID: stock_investment_workflow,
    CODE_DELIVERY_ID: code_delivery_workflow,
}


def _builtin(workflow_id: str) -> WorkflowDefinition | None:
    factory = _BUILTIN.get(workflow_id)
    return factory() if factory else None


def _ctx(request: Request) -> tuple[str, str]:
    return server_actor_ref(request), request.headers.get("x-request-id", "")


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
        return WorkflowDefinition.model_validate(raw)
    except (ValueError, TypeError):
        return None


async def _resolve_definition(
    session: AsyncSession, workflow_id: str, version: int | None = None
) -> WorkflowDefinition:
    """按指定版本（或最新版）读取定义；默认工作流无快照时回落内置定义。"""
    builtin = _builtin(workflow_id)
    if version is not None:
        item = await chat_repo.get_workflow_version(session, workflow_id, version)
        if item is not None:
            return WorkflowDefinition.model_validate(item["definition"])
        if builtin is None:
            raise NotFoundError()
        return builtin
    definition = _definition_from_row(await chat_repo.latest_workflow(session, workflow_id))
    if definition is None and builtin is None:
        raise NotFoundError()
    return definition or builtin


async def _persist_definition(
    session: AsyncSession, workflow_id: str, definition: WorkflowDefinition,
    *, actor_ref: str, request_id: str,
) -> WorkflowDefinition:
    """追加定义快照并保持版本单调递增；历史版本与实例绑定不受影响。"""
    prev = await chat_repo.latest_workflow(session, workflow_id)
    prev_version = int(chat_repo.payload(prev).get("definition", {}).get("version") or 0) if prev else 0
    definition.version = max(definition.version, prev_version + 1)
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
        out.append(WorkflowOut(
            workflow_id=wid, name=definition.name, version=definition.version,
            definition=definition, updated_at=chat_repo.payload(row).get("at", ""),
        ).model_dump())
    # 预置工作流始终在列：已保存快照用快照，未保存用内置定义，排在最前。
    for wid in reversed(list(_BUILTIN)):
        if wid not in seen:
            row = await chat_repo.latest_workflow(session, wid)
            definition = _definition_from_row(row) or _builtin(wid)
            out.insert(0, WorkflowOut(
                workflow_id=wid, name=definition.name, version=definition.version,
                definition=definition, updated_at=chat_repo.payload(row).get("at", "") if row else "",
            ).model_dump())
    return success(out)


@router.get("/{workflow_id}/versions")
async def list_workflow_versions(workflow_id: str, session: AsyncSession = Depends(get_session)):
    """列出工作流所有已保存版本（倒序），供实例页选择。"""
    items = await chat_repo.list_workflow_versions(session, workflow_id)
    builtin = _builtin(workflow_id)
    if not items and builtin is not None:
        items = [{
            "workflow_id": workflow_id, "version": builtin.version,
            "name": builtin.name, "definition": builtin.model_dump(mode="json"),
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
    ).model_dump())


@router.put("/{workflow_id}")
async def save_workflow(
    workflow_id: str, body: WorkflowSaveIn, request: Request,
    session: AsyncSession = Depends(get_session),
):
    actor_ref, request_id = _ctx(request)
    definition = body.definition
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
    """删除自定义工作流（append-only tombstone）；预置默认工作流不可删除。"""
    if workflow_id in _BUILTIN:
        raise ValidationError("预置工作流不可删除")
    actor_ref, request_id = _ctx(request)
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

    run_id = uuid.uuid4().hex[:16]
    state = await engine.start(
        session, definition, workflow_id, event_id=body.event_id,
        inputs=body.input, actor_ref=actor_ref, request_id=request_id, run_id=run_id,
        session_id=body.session_id, mode=body.mode,
    )
    # 阶段 3：先登记 outbox，再立即推进；中途崩溃可由 /runtime/outbox/drain 恢复。
    task_id = f"run-{run_id}"
    await outbox_service.enqueue(
        session, topic="workflow_advance", task_id=task_id, run_id=run_id,
        payload_data={
            "workflow_id": workflow_id, "run_id": run_id,
            "mode": body.mode, "input": body.input,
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
            state = await engine.run(
                session, definition, state, workflow_id=workflow_id,
                inputs=body.input, actor_ref=actor_ref, request_id=request_id,
            )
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
    session: AsyncSession = Depends(get_session),
):
    rows = await chat_repo.list_workflow_runs(session, workflow_id, workflow_version)
    out = []
    for row in rows:
        data = chat_repo.payload(row)
        state = data.get("state")
        if isinstance(state, dict):
            out.append(state)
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
    definition = await _resolve_definition(session, workflow_id, state.workflow_version)
    state = await engine.run(
        session, definition, state, workflow_id=workflow_id,
        actor_ref=actor_ref, request_id=request_id,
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
    """重跑指定节点及其全部下游节点；可同时刷新 guard 票据。"""
    actor_ref, request_id = _ctx(request)
    idem_key = _idem_key(request, body)
    idem_scope = f"workflow_node_rerun:{run_id}:{node_id}"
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
    definition = await _resolve_definition(session, workflow_id, state.workflow_version)
    try:
        if body.background:
            # 只重置 + 落库，LLM 推进交给 Worker：HTTP 不再等待整轮真实调用。
            state, _ = engine.prepare_node_rerun(
                definition, state, node_id, actor_ref=actor_ref, request_id=request_id,
            )
            await engine._persist(
                session, run_id, workflow_id, state, state.event_id, actor_ref, request_id,
            )
            # task_id / 幂等键带 node + request_id，避免与启动任务的 run:{id} 冲突导致重跑不入队。
            task_id = f"node-rerun-{run_id}-{node_id}-{request_id[:8] or 'bg'}"
            await outbox_service.enqueue(
                session, topic="workflow_advance", task_id=task_id, run_id=run_id,
                payload_data={
                    "workflow_id": workflow_id, "run_id": run_id,
                    "mode": state.mode, "input": {},
                    "approval_ref": state.approval_ref,
                    "execution_approval_ref": state.execution_approval_ref,
                },
                idempotency_key=idem_key or f"node-rerun:{run_id}:{node_id}:{request_id[:8]}",
                event_id=state.event_id, actor_ref=actor_ref, request_id=request_id,
            )
            from app.services import event_worker
            event_worker.notify()
        else:
            state = await engine.rerun_node(
                session, definition, state, node_id,
                workflow_id=workflow_id, actor_ref=actor_ref, request_id=request_id,
            )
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
        "decision": body.decision,
        "context_id": f"{run_id}:{body.node_id}:{waiting_at or 'unknown'}",
        "actor_ref": actor_ref, "request_id": request_id,
    }
    state = await engine.approve(
        session, state, body.node_id, body.decision, workflow_id=workflow_id,
        actor_ref=actor_ref, request_id=request_id,
    )
    await chat_repo.insert_workflow_decision_receipt(
        session, run_id, workflow_id, receipt,
        event_id=state.event_id, actor_ref=actor_ref, request_id=request_id,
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
    saved = await engine._persist_and_return(session, state, workflow_id, actor_ref, request_id)
    await outbox_service.cancel(session, f"run-{run_id}", reason="user_cancel")
    return success(saved.model_dump())


@router.get("/{workflow_id}/runs/{run_id}/stream")
async def stream_run(
    workflow_id: str, run_id: str, request: Request,
    session: AsyncSession = Depends(get_session),
):
    """SSE 推送运行进度；断线后客户端可重新订阅并重放全量事件。"""
    async def events():
        last_count = -1
        for _ in range(300):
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
            if await request.is_disconnected():
                break
            await asyncio.sleep(0.5)

    return StreamingResponse(events(), media_type="text/event-stream")
