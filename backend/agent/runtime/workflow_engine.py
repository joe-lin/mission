"""通用工作流 DAG 执行引擎（event 驱动，状态投影写 audit_log）。

按 depends_on 拓扑波次推进，支持重试 / human_gate 暂停待审批 /
失败降级（on_failure=skip|abort）。节点 handler 通过注册表注入。
"""
from __future__ import annotations

import asyncio
import hashlib
import json
import logging
import os
import re
import signal
import subprocess
import sys
import uuid
from collections.abc import Awaitable, Callable
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import settings
from sqlalchemy.ext.asyncio import AsyncSession

from agent.runtime import metrics
from app.repositories import chat_repo

logger = logging.getLogger(__name__)
from app.schemas.workflow import (
    WorkflowDefinition, WorkflowNode, WorkflowRunState,
)

NodeHandler = Callable[[dict, dict], Awaitable[tuple[str, str]]]


class StaleWorkflowStateError(RuntimeError):
    """运行状态在本次执行期间已被其它 Worker / 请求推进，禁止覆盖写回。

    outbox 租约可能短于 LLM 节点耗时，导致同一 run 被重复认领并并发推进。
    若不做版本校验，旧执行的终点快照会把已 `succeeded` 的运行态覆盖回
    `waiting`，并让聊天卡片与实例页互相矛盾。
    """

    def __init__(self, run_id: str, expected_id: int, actual_id: int):
        super().__init__(
            f"工作流 run {run_id} 状态已变更（期望投影 {expected_id}，最新 {actual_id}），丢弃过期推进"
        )
        self.run_id = run_id
        self.expected_id = expected_id
        self.actual_id = actual_id


def _now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")


# 节点入参快照上限：状态投影写 audit_log，不能把上游节点正文复制 N 遍。
_INPUT_SENSITIVE_KEYS = (
    "token", "secret", "api_key", "apikey", "password", "passwd",
    "authorization", "approval_ref", "execution_approval_ref",
)
_INPUT_VALUE_MAX_CHARS = 1200
_INPUT_UPSTREAM_MAX_CHARS = 300
_INPUT_SNAPSHOT_MAX_CHARS = 8000
_INPUT_SNAPSHOT_MAX_KEYS = 40


def _snapshot_node_inputs(
    inputs: dict[str, Any], *, node_ids: set[str] | None = None,
) -> dict[str, str]:
    """生成节点入参快照（脱敏 + 截断），随 node_states 持久化供日志查看。

    上游节点产出（与 node_id 同名或 artifact:*）只留短预览，完整正文看对应
    节点自己的产出；启动入参与其它键值按单值上限保留，敏感键打码。
    """
    node_ids = node_ids or set()
    out: dict[str, str] = {}
    total = 0
    for key, value in inputs.items():
        name = str(key)
        if len(out) >= _INPUT_SNAPSHOT_MAX_KEYS or total >= _INPUT_SNAPSHOT_MAX_CHARS:
            out["__truncated__"] = "入参快照已达上限，仅展示部分键"
            break
        if any(s in name.lower() for s in _INPUT_SENSITIVE_KEYS):
            out[name] = "<redacted>"
            total += len(name) + len("<redacted>")
            continue
        is_upstream = name in node_ids or name.startswith("artifact:")
        limit = _INPUT_UPSTREAM_MAX_CHARS if is_upstream else _INPUT_VALUE_MAX_CHARS
        text = value if isinstance(value, str) else json.dumps(
            value, ensure_ascii=False, default=str
        )
        shown = text[:limit] + ("…（已截断）" if len(text) > limit else "")
        out[name] = shown
        total += len(name) + len(shown)
    return out


def topological_waves(definition: WorkflowDefinition) -> list[list[WorkflowNode]]:
    nodes = {n.id: n for n in definition.nodes}
    if not nodes:
        return []
    remaining = dict(nodes)
    waves: list[list[WorkflowNode]] = []
    while remaining:
        ready = [n for n in remaining.values() if all(d not in remaining for d in n.depends_on)]
        if not ready:
            raise ValueError("工作流存在依赖环")
        ready.sort(key=lambda n: n.id)
        waves.append(ready)
        for n in ready:
            remaining.pop(n.id, None)
    return waves


def _review_config(node: WorkflowNode) -> dict:
    """读取人工审核配置；兼容早期 meta.approval 写法。"""
    raw = node.meta.get("human_review") or node.meta.get("approval") or {}
    if not isinstance(raw, dict):
        raw = {}
    return {
        "prompt": str(raw.get("prompt") or ""),
        "risk_level": str(raw.get("risk_level") or "medium"),
        "on_reject": str(raw.get("on_reject") or "abort"),
        "max_retries": max(0, min(int(raw.get("max_retries") or 1), 5)),
        "requires_reason": bool(raw.get("requires_reason", False)),
        "rerun_node": str(raw.get("rerun_node") or ""),
    }


def _review_target(definition: WorkflowDefinition, gate: WorkflowNode) -> str:
    """驳回重跑目标：显式 rerun_node 优先，否则取闸门前的最后一个执行节点。"""
    config = _review_config(gate)
    ids = [n.id for n in definition.nodes]
    target = config.get("rerun_node") or ""
    if target in ids:
        return target
    try:
        idx = ids.index(gate.id)
    except ValueError:
        return ""
    for node in reversed(definition.nodes[:idx]):
        if node.kind != "human_gate":
            return node.id
    return ""


def _attachment_prompt(inputs: dict) -> str:
    """把聊天附件本地路径转成 agent 可执行读取的提示，避免只传文件名。"""
    data = inputs.get("attachments")
    if not isinstance(data, dict) or not data:
        return ""
    lines: list[str] = []
    file_data = data.get("file")
    if isinstance(file_data, dict) and file_data.get("path"):
        lines.append(
            f"用户上传文件「{file_data.get('name') or 'attachment'}」已落盘到 "
            f"{file_data['path']}；请据此完成本节点任务。"
        )
        extracted = str(file_data.get("text") or "").strip()
        if extracted:
            lines.append(
                "【附件正文（服务端从文件提取，必须据此，禁止编造其它内容）】\n"
                + extracted[:50000]
                + "\n（正文结束）"
            )
    elif isinstance(file_data, str) and file_data:
        lines.append(f"用户上传图片已落盘到 {file_data}；请用可用工具读取并分析。")
    image = data.get("image")
    if isinstance(image, str) and image:
        lines.append(f"用户上传图片已落盘到 {image}；请用可用工具读取并分析。")
    if not lines:
        return ""
    return "【用户附件（必须读取真实内容）】\n" + "\n".join(lines) + "\n禁止以“附件未出现在上下文”为由拒绝或编造内容。"


def _existing_file_prompt(inputs: dict) -> str:
    """任务要求“保持样式/在现有文件上修改”时，把目标文件现有内容注入上下文。

    否则执行节点看不到原文件，会重新生成一份无样式版本并在落盘时覆盖掉
    用户精心设计的原文件（典型症状：execute 输出里写“原始文件未在上下文中提供”）。
    只读取 backend 根目录下、request 里显式点名且真实存在的目标文件。
    """
    request = str(inputs.get("request") or inputs.get("input") or "")
    # 判断是否“在现有文件上改”而非“从零生成”。
    in_place = re.search(
        r"保持样式|保持.*不变|在现有|基于现有|在.*基础上|修改|填充|写入.*内容|追加|替换.*内容|沿用",
        request,
    )
    if not in_place:
        return ""
    try:
        from app.workflows.default_task.materialize import pick_filename
    except Exception:  # noqa: BLE001
        return ""
    filename = pick_filename(request)
    if not filename:
        return ""
    base = _SCRIPT_BASE
    path = Path(filename)
    if path.is_absolute() or path.name != filename or ".." in path.parts:
        return ""
    target = (base / filename).resolve()
    if target.parent != base or not target.is_file():
        return ""
    try:
        content = target.read_text(encoding="utf-8")[:50000]
    except Exception:  # noqa: BLE001
        return ""
    if not content.strip():
        return ""
    return (
        f"【目标文件现有内容（用户要求在它上面修改，必须保留原有样式/结构，只替换或写入指定内容，"
        f"不要从零重写、不要丢失现有 CSS/版式）】\n"
        f"文件名：{filename}\n"
        f"{content}\n"
        f"（现有文件内容结束）"
    )


class WorkflowEngine:
    def __init__(self, handlers: dict[str, NodeHandler] | None = None):
        self._handlers: dict[str, NodeHandler] = dict(handlers or {})
        self._handlers.setdefault("echo", _echo_handler)
        self._handlers.setdefault("script", _script_handler)
        self._handlers.setdefault("agent", _agent_handler)
        self._handlers.setdefault("agent_flow", _agent_flow_handler)
        self._real_agent_handler = _real_agent_handler

    def register(self, kind_or_ref: str, handler: NodeHandler) -> None:
        self._handlers[kind_or_ref] = handler

    async def start(
        self, session: AsyncSession, definition: WorkflowDefinition, workflow_id: str,
        *, event_id: str = "", inputs: dict | None = None, actor_ref: str = "",
        request_id: str = "", run_id: str = "", session_id: str = "",
        mode: str = "dry_run", approval_ref: str = "", execution_approval_ref: str = "",
    ) -> WorkflowRunState:
        run_id = run_id or uuid.uuid4().hex[:16]
        state = WorkflowRunState(
            run_id=run_id, workflow_id=workflow_id, event_id=event_id,
            session_id=session_id, workflow_version=definition.version,
            mode=mode, trace_id=request_id, inputs=dict(inputs or {}),
            approval_ref=str(approval_ref or ""),
            execution_approval_ref=str(execution_approval_ref or ""),
            definition_snapshot=definition.model_dump(mode="json"),
            node_states=[{"node_id": n.id, "status": "pending"} for n in definition.nodes],
            events=[{"at": _now(), "event": "run_started", "run_id": run_id}],
            history=[{
                "at": _now(), "from": "", "to": "running",
                "reason": "run_started", "actor_ref": actor_ref, "request_id": request_id,
            }],
        )
        await self._persist(session, run_id, workflow_id, state, event_id, actor_ref, request_id)
        return state

    def prepare_node_rerun(
        self, definition: WorkflowDefinition, state: WorkflowRunState, node_id: str,
        *, actor_ref: str = "", request_id: str = "", only_node: bool = False,
        reason: str = "",
    ) -> tuple[WorkflowRunState, dict[str, str]]:
        if node_id not in {n.id for n in definition.nodes}:
            raise ValueError(f"未知节点: {node_id}")
        affected = {node_id}
        if not only_node:
            changed = True
            while changed:
                changed = False
                for node in definition.nodes:
                    if node.id in affected:
                        continue
                    if any(dep in affected for dep in node.depends_on):
                        affected.add(node.id)
                        changed = True
        for item in state.node_states:
            if item.node_id in affected:
                item.status = "pending"
                item.inputs = {}
                item.output = ""
                item.error = ""
                item.attempts = 0
                item.artifact_id = ""
        state.approved = [x for x in state.approved if x not in affected]
        state.rejected = [x for x in state.rejected if x not in affected]
        rerun_reason = reason or f"node_rerun:{node_id}"
        state.transition("running", reason=rerun_reason, actor_ref=actor_ref, request_id=request_id)
        state.events.append({
            "at": _now(), "event": "node_rerun", "node_id": node_id,
            "downstream": sorted(affected - {node_id}),
            "only_node": only_node, "reason": rerun_reason, "trace_id": state.trace_id,
        })
        inputs = {
            item.node_id: item.output for item in state.node_states
            if item.output and item.node_id not in affected
        }
        return state, inputs

    async def rerun_node(
        self, session: AsyncSession, definition: WorkflowDefinition,
        state: WorkflowRunState, node_id: str, *, workflow_id: str,
        actor_ref: str = "", request_id: str = "", only_node: bool = False,
        expected_state_id: int | None = None, rerun_unbound: bool = False,
    ) -> WorkflowRunState:
        state, inputs = self.prepare_node_rerun(
            definition, state, node_id, actor_ref=actor_ref, request_id=request_id,
            only_node=only_node,
        )
        return await self.run(
            session, definition, state, workflow_id=workflow_id,
            inputs=inputs, actor_ref=actor_ref, request_id=request_id,
            expected_state_id=expected_state_id, rerun_unbound=rerun_unbound,
        )

    async def run(
        self, session: AsyncSession, definition: WorkflowDefinition,
        state: WorkflowRunState, *, workflow_id: str, inputs: dict | None = None,
        actor_ref: str = "", request_id: str = "",
        expected_state_id: int | None = None, rerun_unbound: bool = False,
    ) -> WorkflowRunState:
        if state.status == "failed":
            state.transition("running", reason="rerun", actor_ref=actor_ref, request_id=request_id)
            state.events.append({"at": _now(), "event": "run_rerun", "trace_id": state.trace_id})
        # 初始 inputs（symbol/日期等）持久化在 state 上，worker 分次推进时复用；
        # 调用方显式传入的同名键优先（审批续跑/重跑可覆盖）。
        merged_inputs = dict(getattr(state, "inputs", {}) or {})
        merged_inputs.update(dict(inputs or {}))
        inputs = merged_inputs
        status_by_id = {s.node_id: s.status for s in state.node_states}
        outputs = {s.node_id: s.output for s in state.node_states if s.output}
        # 人工闸门/失败后恢复时，已完成节点的输出已落库但不会再次执行，
        # 需要回填到 inputs，否则下游脚本读不到上游产出。
        for node_id, output in outputs.items():
            inputs.setdefault(node_id, output)
        attempts_by_id = {s.node_id: s.attempts for s in state.node_states}
        error_by_id: dict[str, str] = {}
        inputs_by_id: dict[str, dict[str, str]] = {}
        artifact_by_id: dict[str, str] = {s.node_id: s.artifact_id for s in state.node_states if s.artifact_id}
        node_ids = {n.id for n in definition.nodes}

        def sync() -> None:
            for s in state.node_states:
                s.status = status_by_id.get(s.node_id, s.status)
                if s.node_id in inputs_by_id:
                    s.inputs = inputs_by_id[s.node_id]
                if s.node_id in outputs:
                    s.output = outputs[s.node_id]
                if s.node_id in error_by_id:
                    s.error = error_by_id[s.node_id]
                if s.node_id in artifact_by_id:
                    s.artifact_id = artifact_by_id[s.node_id]
                s.attempts = attempts_by_id.get(s.node_id, s.attempts)

        async def finish() -> WorkflowRunState:
            sync()
            return await self._persist_and_return(
                session, state, workflow_id, actor_ref, request_id,
                expected_state_id=expected_state_id,
            )

        for wave in topological_waves(definition):
            for node in wave:
                if status_by_id.get(node.id) in ("succeeded", "skipped", "rejected"):
                    continue
                inputs_by_id[node.id] = _snapshot_node_inputs(inputs, node_ids=node_ids)
                if node.kind == "human_gate":
                    review = _review_config(node)
                    if node.id in state.approved:
                        status_by_id[node.id] = "succeeded"
                        state.events.append({"at": _now(), "event": "gate_approved", "node_id": node.id})
                        continue
                    if node.id in state.rejected:
                        status_by_id[node.id] = "rejected"
                        state.transition("rejected", reason=f"gate_rejected:{node.id}", actor_ref=actor_ref, request_id=request_id)
                        state.events.append({"at": _now(), "event": "gate_rejected", "node_id": node.id,
                                             "reason": str(state.approval_feedback.get(node.id) or "")})
                        return await finish()
                    was_waiting = status_by_id.get(node.id) == "waiting"
                    status_by_id[node.id] = "waiting"
                    state.transition("waiting", reason=f"gate_waiting:{node.id}", actor_ref=actor_ref, request_id=request_id)
                    if not was_waiting:
                        metrics.inc("workflow.gate_waiting")
                        preview = str(outputs.get(_review_target(definition, node)) or "")[:4000]
                        state.events.append({
                            "at": _now(), "event": "gate_waiting", "node_id": node.id,
                            "review": {
                                **review,
                                "rerun_node": _review_target(definition, node),
                                "preview": preview,
                            },
                        })
                        # C 端一句话决策小卡：经用户自建通知渠道确认后直接推进该闸门
                        if actor_ref and not str(actor_ref).startswith("sys:"):
                            try:
                                from app.services import decision_service

                                await decision_service.request_decision(
                                    session, owner_ref=str(actor_ref), category="human_gate",
                                    question=review.get("prompt") or f"工作流「{workflow_id}」需要你决策：{node.name or node.id}",
                                    context=preview[:1000], suggestion="确认后继续工作流",
                                    options=[{"id": "approve", "label": "通过（推荐）", "recommended": True},
                                             {"id": "reject", "label": "拒绝"}],
                                    bound_hash=f"human_gate:{state.run_id}:{node.id}",
                                    source="human_gate", actor_ref=actor_ref, request_id=request_id,
                                    group_id=str(state.inputs.get("group_id") or ""),
                                    chat_session_id=str(state.inputs.get("chat_session_id") or ""),
                                    extra={"kind": "human_gate", "workflow_id": workflow_id,
                                           "run_id": state.run_id, "node_id": node.id},
                                )
                            except Exception:  # noqa: BLE001 - 决策通知失败不影响画布原有 human_gate 审批卡
                                logger.warning("human_gate decision notify failed: %s/%s", state.run_id, node.id, exc_info=True)
                    return await finish()

                real_agent = node.kind == "agent" and (
                    state.mode == "live" or bool(node.meta.get("use_llm"))
                )
                handler_key = node.ref or node.kind
                handler = (self._real_agent_handler if real_agent else None) \
                    or self._handlers.get(handler_key) or self._handlers.get(node.kind)
                if handler is None:
                    status_by_id[node.id] = "failed"
                    state.events.append({"at": _now(), "event": "node_failed", "node_id": node.id, "reason": "无处理器"})
                    state.transition("failed", reason=f"no_handler:{node.id}", actor_ref=actor_ref, request_id=request_id)
                    return await finish()

                attempts = 0
                output, error = "", ""
                metrics.timer_start(f"node:{state.run_id}:{node.id}")
                while attempts <= node.retry:
                    attempts += 1
                    attempts_by_id[node.id] = attempts
                    try:
                        # 节点顶层 script_* 字段与 meta 等价：页面配置面板读写 meta，
                        # 代码内定义/旧数据可能只填顶层字段，二者都交给处理器。
                        script_meta = {
                            "script_language": node.script_language,
                            "script": node.script,
                            "script_path": node.script_path,
                            "timeout_s": node.timeout_s,
                            "cwd": node.cwd,
                            "env_allowlist": list(node.env_allowlist),
                        }
                        call_meta = {
                            **script_meta, **node.meta,
                            "_ctx": {
                                "session": session, "run_id": state.run_id,
                                "session_id": state.session_id, "node_id": node.id,
                                "workflow_id": workflow_id, "event_id": state.event_id,
                                "mode": state.mode, "actor_ref": actor_ref,
                                "request_id": request_id,
                                "rerun_unbound": rerun_unbound,
                                "approval_ref": state.approval_ref,
                                "execution_approval_ref": state.execution_approval_ref,
                                "emit": lambda evt: state.events.append({"at": _now(), **evt}),
                            },
                        }
                        output, error = await handler(inputs, call_meta)
                    except Exception as exc:  # noqa: BLE001
                        error = f"{type(exc).__name__}: {exc}"
                    if not error:
                        break
                    if attempts <= node.retry:
                        await __import__("asyncio").sleep(0)
                        state.events.append({"at": _now(), "event": "node_retry", "node_id": node.id, "attempt": attempts})

                if error:
                    status_by_id[node.id] = "failed"
                    error_by_id[node.id] = error
                    metrics.timer_end(f"node:{state.run_id}:{node.id}", "workflow.node_duration_ms")
                    metrics.inc("workflow.node_failed")
                    state.events.append({"at": _now(), "event": "node_failed", "node_id": node.id, "reason": error})
                    if str(node.meta.get("on_failure") or "abort") == "skip":
                        status_by_id[node.id] = "skipped"
                        state.events.append({"at": _now(), "event": "node_skipped", "node_id": node.id})
                        continue
                    state.transition("failed", reason=f"node_failed:{node.id}", actor_ref=actor_ref, request_id=request_id)
                    return await finish()

                status_by_id[node.id] = "succeeded"
                error_by_id[node.id] = ""
                outputs[node.id] = output
                inputs[node.id] = output
                artifact_id = ""
                if output and session is not None and hasattr(session, "add"):
                    artifact_id = f"art-{state.run_id}-{node.id}"
                    await chat_repo.save_artifact(
                        session, artifact_id=artifact_id, run_id=state.run_id,
                        node_id=node.id, name=str(node.name or node.id), content=str(output),
                        sha256=hashlib.sha256(str(output).encode("utf-8")).hexdigest(),
                        actor_ref=actor_ref, request_id=request_id,
                    )
                    artifact_by_id[node.id] = artifact_id
                    inputs[f"artifact:{node.id}"] = artifact_id
                metrics.timer_end(f"node:{state.run_id}:{node.id}", "workflow.node_duration_ms")
                metrics.inc("workflow.node_succeeded")
                state.events.append({
                    "at": _now(), "event": "node_succeeded", "node_id": node.id,
                    "attempts": attempts, "artifact_id": artifact_id,
                    "trace_id": state.trace_id,
                })

        state.transition("succeeded", reason="all_nodes_completed", actor_ref=actor_ref, request_id=request_id)
        state.events.append({"at": _now(), "event": "run_succeeded"})
        return await finish()

    async def approve(
        self, session: AsyncSession, state: WorkflowRunState, node_id: str, decision: str,
        *, workflow_id: str, definition: WorkflowDefinition | None = None,
        reason: str = "", scope: str = "once", modified_args: dict | None = None,
        actor_ref: str = "", request_id: str = "",
        expected_state_id: int | None = None,
    ) -> WorkflowRunState:
        clean_reason = str(reason or "")[:1000]
        if isinstance(modified_args, dict) and modified_args:
            state.inputs.update(modified_args)
        gate = None
        if definition is not None:
            gate = next((n for n in definition.nodes if n.id == node_id and n.kind == "human_gate"), None)
        review = _review_config(gate) if gate is not None else {}

        if decision == "approve":
            if node_id not in state.approved:
                state.approved.append(node_id)
            state.rejected = [x for x in state.rejected if x != node_id]
            state.transition("running", reason=f"gate_approve:{node_id}", actor_ref=actor_ref, request_id=request_id)
            state.events.append({
                "at": _now(), "event": "gate_approve", "node_id": node_id,
                "reason": clean_reason, "scope": scope,
            })
            return await self._persist_and_return(
                session, state, workflow_id, actor_ref, request_id,
                expected_state_id=expected_state_id,
            )

        state.approval_feedback[node_id] = clean_reason
        if review.get("on_reject") == "rerun" and definition is not None and gate is not None:
            retries = int(state.approval_retries.get(node_id) or 0)
            if retries < int(review.get("max_retries") or 1):
                target = _review_target(definition, gate)
                if target:
                    state.approval_retries[node_id] = retries + 1
                    state.rejected = [x for x in state.rejected if x != node_id]
                    state.inputs[f"approval_feedback:{target}"] = clean_reason
                    state.inputs["approval_feedback"] = clean_reason
                    state, _ = self.prepare_node_rerun(
                        definition, state, target,
                        actor_ref=actor_ref, request_id=request_id,
                        reason=f"approval_rerun:{node_id}:{target}",
                    )
                    state.events.append({
                        "at": _now(), "event": "approval_rerun", "node_id": node_id,
                        "rerun_node": target, "attempt": retries + 1,
                        "reason": clean_reason, "trace_id": state.trace_id,
                    })
                    return await self._persist_and_return(
                        session, state, workflow_id, actor_ref, request_id,
                        expected_state_id=expected_state_id,
                    )

        if node_id not in state.rejected:
            state.rejected.append(node_id)
        state.transition("running", reason=f"gate_reject:{node_id}", actor_ref=actor_ref, request_id=request_id)
        state.events.append({
            "at": _now(), "event": "gate_reject", "node_id": node_id,
            "reason": clean_reason, "scope": scope,
        })
        return await self._persist_and_return(
            session, state, workflow_id, actor_ref, request_id,
            expected_state_id=expected_state_id,
        )

    async def _persist_and_return(
        self, session, state, workflow_id, actor_ref, request_id,
        *, expected_state_id: int | None = None,
    ):
        await self._persist(
            session, state.run_id, workflow_id, state, state.event_id, actor_ref, request_id,
            expected_state_id=expected_state_id,
        )
        return state

    async def _persist(
        self, session, run_id, workflow_id, state, event_id, actor_ref, request_id,
        *, expected_state_id: int | None = None,
    ):
        if expected_state_id is not None:
            latest_id = await chat_repo.latest_workflow_run_id(session, run_id)
            if latest_id != expected_state_id:
                raise StaleWorkflowStateError(run_id, expected_state_id, latest_id)
        from agent.roles.prompt_bundle import loaded_prompt_refs
        state.prompt_refs = loaded_prompt_refs()
        await chat_repo.insert_workflow_run(
            session, run_id, workflow_id, state.model_dump(mode="json"),
            event_id=event_id, actor_ref=actor_ref, request_id=request_id,
        )
        if state.session_id:
            try:
                from app.repositories import session_repo
                await session_repo.append(
                    session, state.session_id, "run",
                    {"run_id": run_id, "workflow_id": workflow_id,
                     "status": state.status, "event_id": event_id},
                    event_id=event_id, actor_ref=actor_ref, request_id=request_id,
                )
            except Exception:  # noqa: BLE001
                pass
        await session.commit()


async def _echo_handler(inputs: dict, meta: dict) -> tuple[str, str]:
    return str(meta.get("output") or inputs.get("input") or ""), ""


_SCRIPT_BASE = Path(__file__).resolve().parents[2]  # backend/
_SCRIPT_OUTPUT_MAX = 65536


def _script_scratch_dir() -> Path:
    """沙箱内脚本唯一可写目录。优先用部署配置，否则 backend/.script_scratch。"""
    configured = str(settings.agent_script_scratch_dir or "").strip()
    path = Path(configured) if configured else (_SCRIPT_BASE / ".script_scratch")
    if not path.is_absolute():
        path = (_SCRIPT_BASE / path).resolve()
    try:
        path.mkdir(parents=True, exist_ok=True)
    except OSError as exc:
        raise RuntimeError(f"无法创建脚本沙箱可写目录 {path}: {exc}") from exc
    return path


def _resolve_script_path(value: str) -> Path:
    path = Path(value)
    if path.is_absolute() or ".." in path.parts:
        raise ValueError("script_path/cwd 必须是相对 backend 根目录且不含 .. 的路径")
    resolved = (_SCRIPT_BASE / path).resolve()
    if resolved != _SCRIPT_BASE and _SCRIPT_BASE not in resolved.parents:
        raise ValueError("路径越出 backend 根目录")
    return resolved


def _render_script_template(text: str, inputs: dict) -> str:
    return re.sub(
        r"\{\{([A-Za-z0-9_-]+)\}\}",
        lambda m: str(inputs.get(m.group(1), "")),
        text,
    )


def _script_env(meta: dict) -> dict[str, str]:
    env = {
        "PATH": os.environ.get("PATH", ""),
        "LANG": os.environ.get("LANG", ""),
        "PYTHONIOENCODING": "utf-8",
        "PYTHONPATH": str(_SCRIPT_BASE),
    }
    # env_allowlist 禁止 *_KEY / *_TOKEN / *_SECRET / *_PASSWORD 类变量透传（§5.3）
    sensitive_env = re.compile(r"(KEY|TOKEN|SECRET|PASSWORD|PASSWD|CREDENTIAL)", re.IGNORECASE)
    for key in meta.get("env_allowlist") or []:
        if not isinstance(key, str) or not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", key):
            continue
        if sensitive_env.search(key):
            logger.warning("script env_allowlist rejected sensitive key: %s", key)
            continue
        if key in os.environ:
            env[key] = os.environ[key]
    return env


def _execute_script_sync(
    *, language: str, script: str, script_path: Path | None,
    cwd: Path, timeout_s: int, env: dict[str, str], inputs: dict,
    sandbox: dict | None = None,
) -> tuple[str, str]:
    if script_path is not None:
        argv = [sys.executable, str(script_path)] if language == "python" else ["/bin/sh", str(script_path)]
    else:
        argv = [sys.executable, "-c", script] if language == "python" else ["/bin/sh", "-c", script]

    popen_kwargs: dict = {}
    ruleset_fd = -1
    if sandbox:
        from agent.runtime import landlock_guard

        # 父进程准备 ruleset；fork 后子进程只做一次 restrict_self syscall，
        # 避免在多线程进程里用 preexec_fn 触发 Python 锁死锁。
        ruleset_fd = landlock_guard.prepare_ruleset(
            sandbox["writable_dir"], allow_net=bool(sandbox.get("allow_net"))
        )

        def _apply_sandbox() -> None:
            landlock_guard.apply_rlimits(cpu_s=timeout_s + 5)
            landlock_guard.apply_ruleset(ruleset_fd)

        popen_kwargs["preexec_fn"] = _apply_sandbox

    try:
        proc = subprocess.Popen(
            argv, cwd=str(cwd), env=env,
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
            text=True, start_new_session=True, **popen_kwargs,
        )
    finally:
        # 子进程已继承 fd，父进程持有的副本立即关闭，避免 fd 泄漏。
        if ruleset_fd >= 0:
            os.close(ruleset_fd)
    try:
        out, err = proc.communicate(input=json.dumps(inputs or {}, ensure_ascii=False), timeout=timeout_s)
    except subprocess.TimeoutExpired:
        try:
            os.killpg(os.getpgid(proc.pid), signal.SIGKILL)
        except Exception:  # noqa: BLE001 - 进程可能已退出
            proc.kill()
        out, err = proc.communicate()
        raise RuntimeError(f"脚本执行超时（{timeout_s}s）") from None
    if proc.returncode != 0:
        raise RuntimeError(f"脚本退出码 {proc.returncode}: {(err or out)[-500:]}")
    # 正常返回也清理同进程组残留子进程，避免孤儿进程泄漏（§5.3）
    try:
        os.killpg(os.getpgid(proc.pid), signal.SIGKILL)
    except Exception:  # noqa: BLE001 - 进程组可能已退出
        pass
    # stderr 只是诊断流（AKShare tqdm 进度条、第三方库 warning 都写这里），
    # 不是节点错误信号；stdout 才是节点输出契约。非零退出码已在上面判失败。
    if err and err.strip():
        logger.debug("script stderr (ignored): %s", err[-500:])
    return out[-_SCRIPT_OUTPUT_MAX:], ""


async def _script_handler(inputs: dict, meta: dict) -> tuple[str, str]:
    # 兼容旧节点：只填 template 时仍走纯模板替换，不执行外部进程。
    inline = str(meta.get("script") or "")
    path_value = str(meta.get("script_path") or "")
    if not inline.strip() and not path_value:
        return _render_script_template(str(meta.get("template") or ""), inputs), ""

    language = str(meta.get("script_language") or "python").lower()
    if language not in ("python", "shell"):
        raise ValueError(f"不支持的脚本语言: {language}")
    script_path = _resolve_script_path(path_value) if path_value else None
    if script_path is not None and not script_path.is_file():
        raise ValueError(f"脚本文件不存在: {path_value}")
    cwd_value = str(meta.get("cwd") or "")
    cwd = _resolve_script_path(cwd_value) if cwd_value else _SCRIPT_BASE
    if not cwd.is_dir():
        raise ValueError(f"脚本工作目录不存在: {cwd_value}")
    timeout_s = max(1, min(int(meta.get("timeout_s") or 30), 300))
    rendered = _render_script_template(inline, inputs)
    env = _script_env(meta)
    ctx = meta.get("_ctx") or {}

    if not _effective_live(ctx):
        reason = "dry_run：未执行" if ctx.get("mode") != "live" else "服务端 live 总闸未开启：未执行"
        preview_source = script_path.read_text(encoding="utf-8", errors="replace") if script_path else rendered
        return f"[{reason} · {language} 脚本预览]\n{_render_script_template(preview_source, inputs)[:2000]}", ""

    # Landlock 脚本沙箱：开关开启时必须能建沙箱，否则 fail-closed。
    # 默认禁网：仅 permissions.yaml:script_network_whitelist 登记的预置脚本放行网络，
    # meta.script_allow_net 只能进一步收紧，不能为未登记脚本放宽。
    sandbox = None
    allow_net = False
    if settings.agent_script_sandbox_enabled:
        from agent.runtime import landlock_guard
        from app.core import policy
        if not landlock_guard.available():
            raise RuntimeError(
                "脚本沙箱已开启但内核 Landlock ABI < 4，拒绝执行脚本（fail-closed）"
            )
        scratch = _script_scratch_dir()
        allow_net = policy.script_network_whitelisted(path_value) and bool(meta.get("script_allow_net", True))
        sandbox = {"writable_dir": str(scratch), "allow_net": allow_net}

    emit = ctx.get("emit")
    if callable(emit):
        emit({
            "event": "script_exec", "language": language,
            "timeout_s": timeout_s, "script_path": path_value,
            "sandboxed": bool(sandbox), "allow_net": allow_net,
        })
    output, error = await asyncio.to_thread(
        _execute_script_sync, language=language, script=rendered,
        script_path=script_path, cwd=cwd, timeout_s=timeout_s,
        env=env, inputs=inputs, sandbox=sandbox,
    )
    # 兜底：脚本以退出码 0 但 stdout JSON 里带 ❌ 错误结果时，判为节点失败，
    # 避免「输出明明失败、状态却 succeeded」（如发布类脚本返回错误字符串而非抛异常）。
    if not error:
        error = _semantic_error_from_output(output)
    return output, error


def _semantic_error_from_output(output: str) -> str:
    """从脚本 stdout 里识别语义失败：JSON.result/error 字段带 ❌ 或 ok=false。"""
    text = str(output or "").strip()
    if not text.startswith("{"):
        return ""
    try:
        data = json.loads(text)
    except (ValueError, TypeError):
        return ""
    if not isinstance(data, dict):
        return ""
    if data.get("ok") is False:
        return str(data.get("error") or data.get("result") or "脚本输出标记 ok=false")
    for key in ("result", "error"):
        value = str(data.get(key) or "").lstrip()
        if value.startswith("❌"):
            return value[:500]
    return ""


async def _agent_handler(inputs: dict, meta: dict) -> tuple[str, str]:
    template = str(meta.get("template") or "")
    if template:
        import re
        return re.sub(
            r"\{\{([A-Za-z0-9_-]+)\}\}",
            lambda m: str(inputs.get(m.group(1), "")),
            template,
        ), ""
    explicit = str(meta.get("output") or "")
    if explicit:
        return explicit, ""
    text = str(inputs.get("input") or "")
    materials = str(inputs.get("materials") or "")
    if text and materials:
        return f"{text}\n\n{materials}", ""
    return text or materials, ""


def _effective_live(ctx: dict) -> bool:
    """统一 live 总闸：agent / agent_flow / script 节点共用，禁止绕过总闸。"""
    from app.core import policy
    import settings

    return policy.effective_mode(
        str(ctx.get("mode") or "dry_run"),
        live_enabled=bool(settings.agent_live_enabled),
    ) == "live"


async def _live_authorization(session, ctx: dict) -> object | None:
    """从已验证审批票据派生 live Authorization，禁止 handler 自签。

    策略例外：permissions.yaml 明确关闭 live_gate.require_bound_approval_on_rerun 时，
    免票据重跑与聊天触发的无票 live 启动由引擎派生一次性 live 授权（不绑定审批决策、
    claim_key 为空，不参与防重放），使历史无票运行重跑及聊天发起的 live 工作流
    不会在 agent/agent_flow 节点才报缺少绑定审批票据。
    """
    from agent.runtime.contracts import Authorization, SideEffect
    from app.core import policy
    from app.services import approval_service

    scopes = frozenset({SideEffect.AGENT_CALL.value, SideEffect.LLM.value})
    if ctx.get("rerun_unbound") and not policy.require_bound_approval_on_rerun():
        return Authorization(
            actor_ref=str(ctx.get("actor_ref") or ""),
            approval_ref="",
            scopes=scopes,
            claim_key="",
        )
    return await approval_service.bound_authorization(session, ctx=ctx, scopes=scopes)


async def _real_agent_handler(inputs: dict, meta: dict) -> tuple[str, str]:
    """真实 agent 节点（event 驱动）：live 需 event_id 与绑定审批票据，dry_run 走 RunSpec(DRY_RUN)。"""
    from agent.runtime.contracts import RunMode, RunSpec
    from agent.runtime.runner import runner
    from app.services.agent_catalog_service import resolve_agent_prompt

    ctx = dict(meta.get("_ctx") or {})
    session = ctx.get("session")
    if session is None:
        return "", "真实 agent 节点缺少运行上下文"
    event_id = str(ctx.get("event_id") or "")
    live = _effective_live(ctx)
    if live and not event_id:
        # 聊天/CLI 启动的工作流没有事件来源；用 run_id 派生稳定 event_id，
        # 让 agent 节点能在 live 模式运行（runner 用它做幂等与审计关联）。
        run_id = str(ctx.get("run_id") or "")
        if not run_id:
            return "", "live 模式必须指定 event_id 或 run_id"
        event_id = f"wf-{run_id}"[:64]

    agent_id = str(meta.get("agent_id") or meta.get("ref") or "")
    persona = ""
    agent_name = agent_id or "agent"
    if agent_id:
        persona, display = await resolve_agent_prompt(session, agent_id)
        if display:
            agent_name = display
        if not persona:
            return "", f"未知 agent_id: {agent_id}"

    context = "\n".join(
        f"[{k}] {v}" for k, v in inputs.items()
        if k not in ("input", "skills") and isinstance(v, str) and v
    )
    user_input = str(inputs.get("input") or "")
    prompt_parts = [f"【你的角色与人设】\n{persona}"] if persona else []
    if user_input:
        prompt_parts.append(f"【本轮输入】\n{user_input}")
    attachment_block = _attachment_prompt(inputs)
    if attachment_block:
        prompt_parts.append(attachment_block)
    prompt_parts.append(f"【工作流上下文】\n{context}" if context else "")
    try:
        from app.services.memory_service import recall_text
        memory_block = await recall_text(
            session, f"{user_input}\n{meta.get('prompt') or ''}",
            actor_ref=str(ctx.get("actor_ref") or ""),
        )
        if memory_block:
            prompt_parts.append(f"【长期记忆】\n{memory_block}")
    except Exception:  # noqa: BLE001
        pass
    # 结构化技能意图：把用户明确要求的技能正文真正注入 prompt。
    # skills 来自启动 inputs（detect_requested_skills 的产物），也兼容节点 meta.skills 静态声明。
    raw_skills = list(inputs.get("skills") or [])
    meta_skills = list(meta.get("skills") or [])
    skill_names = [str(s).strip() for s in [*raw_skills, *meta_skills] if str(s or "").strip()]
    if skill_names:
        from agent.runtime.tool_registry import prompt_only_skill_prompt
        skill_block = prompt_only_skill_prompt(skill_names)
        if skill_block:
            prompt_parts.append(skill_block)
    prompt_parts.append(f"【本节点任务】\n{meta.get('prompt') or '请基于以上输入与上下文完成任务'}")
    target_id = str(ctx.get("node_id") or meta.get("id") or "")
    feedback = str(
        inputs.get(f"approval_feedback:{target_id}") or inputs.get("approval_feedback") or ""
    ).strip()
    if feedback:
        prompt_parts.append(f"【人工审核驳回意见（请据此修正）】\n{feedback}")
    prompt = "\n\n".join(p for p in prompt_parts if p)

    authorization = None
    if live:
        authorization = await _live_authorization(session, ctx)
        if authorization is None:
            return "", "live agent 节点缺少绑定审批票据（禁止 handler 自签 Authorization）"
    spec = RunSpec(
        event_id=event_id, prompt=prompt, agent_name=agent_name,
        mode=RunMode.LIVE if live else RunMode.DRY_RUN,
        authorization=authorization,
        request_id=str(ctx.get("request_id") or ""),
        run_id=f"{ctx.get('run_id')}-{meta.get('id', 'agent')}"[:64],
        adapter_id=str(meta.get("adapter_id") or ctx.get("adapter_id") or ""),
        adapter_config=dict(meta.get("adapter_config") or {}) if isinstance(meta.get("adapter_config"), dict) else {},
        session_id=str(ctx.get("session_id") or ""),
    )
    outcome = await runner.run(session, spec)
    emit = ctx.get("emit")
    if callable(emit) and outcome.token_usage:
        emit({"event": "llm_usage", "node_id": meta.get("id", ""),
              "model": outcome.model, "usage": outcome.token_usage})
    if outcome.status != "completed":
        return "", outcome.reason or f"agent 执行{outcome.status}"
    return outcome.answer, ""


async def _agent_flow_handler(inputs: dict, meta: dict) -> tuple[str, str]:
    """AgentFlow 节点：由 PraisonAI 编排 step，仍走 Mission 权限与审计边界。"""
    import asyncio

    from agent.runtime import agentflow_executor
    from agent.runtime.contracts import RunMode, RunSpec

    ctx = dict(meta.get("_ctx") or {})
    session = ctx.get("session")
    if session is None:
        return "", "AgentFlow 节点缺少运行上下文"
    live = _effective_live(ctx)
    event_id = str(ctx.get("event_id") or "")
    if live and not event_id:
        run_id = str(ctx.get("run_id") or "")
        if not run_id:
            return "", "live 模式必须指定 event_id 或 run_id"
        event_id = f"wf-{run_id}"[:64]

    steps = meta.get("steps")
    if not isinstance(steps, list) or not steps:
        return "", "AgentFlow 节点缺少 steps 配置"

    authorization = None
    if live:
        authorization = await _live_authorization(session, ctx)
        if authorization is None:
            return "", "live AgentFlow 节点缺少绑定审批票据（禁止 handler 自签 Authorization）"
    spec = RunSpec(
        event_id=event_id,
        prompt=str(meta.get("prompt") or "AgentFlow pipeline"),
        agent_name=str(meta.get("agent_id") or meta.get("name") or "AgentFlowAgent"),
        mode=RunMode.LIVE if live else RunMode.DRY_RUN,
        authorization=authorization,
        request_id=str(ctx.get("request_id") or ""),
        run_id=f"{ctx.get('run_id')}-{meta.get('id', 'agentflow')}"[:64],
        adapter_id="", adapter_config={},
        session_id=str(ctx.get("session_id") or ""),
    )
    from app.contracts import get_permission_provider
    verdict = await get_permission_provider().check(session, spec)
    await session.commit()
    if not verdict.allowed:
        return "", verdict.reason

    flow_inputs = dict(inputs or {})
    attachment_block = _attachment_prompt(flow_inputs)
    if attachment_block:
        flow_inputs["attachment_prompt"] = attachment_block
    existing_block = _existing_file_prompt(flow_inputs)
    if existing_block:
        flow_inputs["existing_file_prompt"] = existing_block
    compose_output = bool(meta.get("compose_output"))
    kwargs = dict(
        steps=steps, inputs=flow_inputs,
        request_id=str(ctx.get("request_id") or ""),
        run_id=str(ctx.get("run_id") or ""),
        compose_output=compose_output,
    )
    if live:
        loop = asyncio.get_running_loop()
        result = await loop.run_in_executor(
            None,
            lambda: agentflow_executor.run_pipeline(mode="live", **kwargs),
        )
    else:
        result = agentflow_executor.run_pipeline(mode="dry_run", **kwargs)

    from app.repositories import chat_repo, event_action_repo
    step_labels = {
        str(s.get("id") or s.get("name") or "step"): str(s.get("name") or s.get("id") or "step")
        for s in steps if isinstance(s, dict)
    }
    for step_id, output in (result.get("outputs") or {}).items():
        inputs[step_id] = str(output)
        inputs["execute"] = str(output)
        await event_action_repo.record(
            session, event_id=event_id, action="agent_run",
            actor_type="agent", actor_ref=str(step_id), status="succeeded",
            detail={
                "run_id": ctx.get("run_id", ""), "agent_name": step_id,
                "model": "agentflow", "status": "succeeded",
                "answer_chars": len(str(output or "")),
                "run_mode": "live" if live else "dry_run",
            }, request_id=str(ctx.get("request_id") or ""),
        )
        # 逐 step 落制品：让中间角色（如交易员提案）正文可追溯、可见，
        # 不再只留最后一个 step 或汇总文本。
        if output and session is not None and hasattr(session, "add"):
            sid = str(step_id)
            artifact_id = f"art-{ctx.get('run_id', '')}-{meta.get('id', 'agentflow')}-{sid}"
            await chat_repo.save_artifact(
                session, artifact_id=artifact_id, run_id=str(ctx.get("run_id") or ""),
                node_id=sid, name=step_labels.get(sid, sid), content=str(output),
                actor_ref=str(ctx.get("actor_ref") or ""),
                request_id=str(ctx.get("request_id") or ""),
            )
    await session.commit()

    final_output = str(result.get("output") or "")
    if not final_output and (result.get("outputs") or {}):
        # 兼容历史保存的定义快照：未开启 compose_output 时 flow.start() 的
        # result["output"] 常为空，但各 step 正文已在 result["outputs"] 中，
        # 兜底汇总，避免节点 succeeded 却「产出 0 字节」。
        from agent.runtime.agentflow_executor import _compose_output
        final_output = _compose_output(result.get("outputs") or {}, steps)
    emit = ctx.get("emit")
    if callable(emit):
        emit({
            "event": "agentflow_done", "node_id": meta.get("id", ""),
            "steps": [str(k) for k in (result.get("outputs") or {}).keys()],
        })
    return final_output, ""


engine = WorkflowEngine()
