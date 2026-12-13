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

import settings
from sqlalchemy.ext.asyncio import AsyncSession

from agent.runtime import metrics
from app.repositories import chat_repo

logger = logging.getLogger(__name__)
from app.schemas.workflow import (
    WorkflowDefinition, WorkflowNode, WorkflowRunState,
)

NodeHandler = Callable[[dict, dict], Awaitable[tuple[str, str]]]


def _now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")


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


class WorkflowEngine:
    def __init__(self, handlers: dict[str, NodeHandler] | None = None):
        self._handlers: dict[str, NodeHandler] = dict(handlers or {})
        self._handlers.setdefault("echo", _echo_handler)
        self._handlers.setdefault("script", _script_handler)
        self._handlers.setdefault("agent", _agent_handler)
        self._real_agent_handler = _real_agent_handler

    def register(self, kind_or_ref: str, handler: NodeHandler) -> None:
        self._handlers[kind_or_ref] = handler

    async def start(
        self, session: AsyncSession, definition: WorkflowDefinition, workflow_id: str,
        *, event_id: str = "", inputs: dict | None = None, actor_ref: str = "",
        request_id: str = "", run_id: str = "", session_id: str = "",
        mode: str = "dry_run",
    ) -> WorkflowRunState:
        run_id = run_id or uuid.uuid4().hex[:16]
        state = WorkflowRunState(
            run_id=run_id, workflow_id=workflow_id, event_id=event_id,
            session_id=session_id, workflow_version=definition.version,
            mode=mode, trace_id=request_id, inputs=dict(inputs or {}),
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
                item.output = ""
                item.error = ""
                item.attempts = 0
                item.artifact_id = ""
        state.approved = [x for x in state.approved if x not in affected]
        state.rejected = [x for x in state.rejected if x not in affected]
        state.transition("running", reason=f"node_rerun:{node_id}", actor_ref=actor_ref, request_id=request_id)
        state.events.append({
            "at": _now(), "event": "node_rerun", "node_id": node_id,
            "downstream": sorted(affected - {node_id}),
            "only_node": only_node, "trace_id": state.trace_id,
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
    ) -> WorkflowRunState:
        state, inputs = self.prepare_node_rerun(
            definition, state, node_id, actor_ref=actor_ref, request_id=request_id,
            only_node=only_node,
        )
        return await self.run(
            session, definition, state, workflow_id=workflow_id,
            inputs=inputs, actor_ref=actor_ref, request_id=request_id,
        )

    async def run(
        self, session: AsyncSession, definition: WorkflowDefinition,
        state: WorkflowRunState, *, workflow_id: str, inputs: dict | None = None,
        actor_ref: str = "", request_id: str = "",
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
        artifact_by_id: dict[str, str] = {s.node_id: s.artifact_id for s in state.node_states if s.artifact_id}

        def sync() -> None:
            for s in state.node_states:
                s.status = status_by_id.get(s.node_id, s.status)
                if s.node_id in outputs:
                    s.output = outputs[s.node_id]
                if s.node_id in error_by_id:
                    s.error = error_by_id[s.node_id]
                if s.node_id in artifact_by_id:
                    s.artifact_id = artifact_by_id[s.node_id]
                s.attempts = attempts_by_id.get(s.node_id, s.attempts)

        async def finish() -> WorkflowRunState:
            sync()
            return await self._persist_and_return(session, state, workflow_id, actor_ref, request_id)

        for wave in topological_waves(definition):
            for node in wave:
                if status_by_id.get(node.id) in ("succeeded", "skipped", "rejected"):
                    continue
                if node.kind == "human_gate":
                    if node.id in state.approved:
                        status_by_id[node.id] = "succeeded"
                        state.events.append({"at": _now(), "event": "gate_approved", "node_id": node.id})
                        continue
                    if node.id in state.rejected:
                        status_by_id[node.id] = "rejected"
                        state.transition("rejected", reason=f"gate_rejected:{node.id}", actor_ref=actor_ref, request_id=request_id)
                        state.events.append({"at": _now(), "event": "gate_rejected", "node_id": node.id})
                        return await finish()
                    was_waiting = status_by_id.get(node.id) == "waiting"
                    status_by_id[node.id] = "waiting"
                    state.transition("waiting", reason=f"gate_waiting:{node.id}", actor_ref=actor_ref, request_id=request_id)
                    if not was_waiting:
                        metrics.inc("workflow.gate_waiting")
                        state.events.append({"at": _now(), "event": "gate_waiting", "node_id": node.id})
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
                                "session_id": state.session_id,
                                "workflow_id": workflow_id, "event_id": state.event_id,
                                "mode": state.mode, "actor_ref": actor_ref,
                                "request_id": request_id,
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
        *, workflow_id: str, actor_ref: str = "", request_id: str = "",
    ) -> WorkflowRunState:
        if decision == "approve":
            if node_id not in state.approved:
                state.approved.append(node_id)
        else:
            if node_id not in state.rejected:
                state.rejected.append(node_id)
        state.transition("running", reason=f"gate_{decision}:{node_id}", actor_ref=actor_ref, request_id=request_id)
        state.events.append({"at": _now(), "event": f"gate_{decision}", "node_id": node_id})
        return await self._persist_and_return(session, state, workflow_id, actor_ref, request_id)

    async def _persist_and_return(self, session, state, workflow_id, actor_ref, request_id):
        await self._persist(
            session, state.run_id, workflow_id, state, state.event_id, actor_ref, request_id
        )
        return state

    async def _persist(self, session, run_id, workflow_id, state, event_id, actor_ref, request_id):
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
    for key in meta.get("env_allowlist") or []:
        if isinstance(key, str) and re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", key) and key in os.environ:
            env[key] = os.environ[key]
    return env


def _execute_script_sync(
    *, language: str, script: str, script_path: Path | None,
    cwd: Path, timeout_s: int, env: dict[str, str], inputs: dict,
) -> tuple[str, str]:
    if script_path is not None:
        argv = [sys.executable, str(script_path)] if language == "python" else ["/bin/sh", str(script_path)]
    else:
        argv = [sys.executable, "-c", script] if language == "python" else ["/bin/sh", "-c", script]
    proc = subprocess.Popen(
        argv, cwd=str(cwd), env=env,
        stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
        text=True, start_new_session=True,
    )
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

    if ctx.get("mode") != "live" or not settings.agent_live_enabled:
        reason = "dry_run：未执行" if ctx.get("mode") != "live" else "服务端 live 总闸未开启：未执行"
        preview_source = script_path.read_text(encoding="utf-8", errors="replace") if script_path else rendered
        return f"[{reason} · {language} 脚本预览]\n{_render_script_template(preview_source, inputs)[:2000]}", ""

    emit = ctx.get("emit")
    if callable(emit):
        emit({
            "event": "script_exec", "language": language,
            "timeout_s": timeout_s, "script_path": path_value,
        })
    output, error = await asyncio.to_thread(
        _execute_script_sync, language=language, script=rendered,
        script_path=script_path, cwd=cwd, timeout_s=timeout_s,
        env=env, inputs=inputs,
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


async def _real_agent_handler(inputs: dict, meta: dict) -> tuple[str, str]:
    """真实 agent 节点（event 驱动）：live 需 event_id，dry_run 走 RunSpec(DRY_RUN)。"""
    from agent.runtime.contracts import Authorization, RunMode, RunSpec, SideEffect
    from agent.runtime.runner import runner
    from app.services.agent_catalog_service import resolve_agent_prompt

    ctx = dict(meta.get("_ctx") or {})
    session = ctx.get("session")
    if session is None:
        return "", "真实 agent 节点缺少运行上下文"
    mode = str(ctx.get("mode") or "dry_run")
    event_id = str(ctx.get("event_id") or "")
    live = mode == "live"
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
        f"[{k}] {v}" for k, v in inputs.items() if k != "input" and isinstance(v, str) and v
    )
    user_input = str(inputs.get("input") or "")
    prompt_parts = [f"【你的角色与人设】\n{persona}"] if persona else []
    if user_input:
        prompt_parts.append(f"【本轮输入】\n{user_input}")
    prompt_parts.append(f"【工作流上下文】\n{context}" if context else "")
    try:
        from app.services.memory_service import recall_text
        memory_block = await recall_text(session, f"{user_input}\n{meta.get('prompt') or ''}")
        if memory_block:
            prompt_parts.append(f"【长期记忆】\n{memory_block}")
    except Exception:  # noqa: BLE001
        pass
    prompt_parts.append(f"【本节点任务】\n{meta.get('prompt') or '请基于以上输入与上下文完成任务'}")
    prompt = "\n\n".join(p for p in prompt_parts if p)

    spec = RunSpec(
        event_id=event_id, prompt=prompt, agent_name=agent_name,
        mode=RunMode.LIVE if live else RunMode.DRY_RUN,
        authorization=Authorization(
            actor_ref=str(ctx.get("actor_ref") or ""),
            approval_ref=str(ctx.get("request_id") or ""),
            scopes=frozenset({SideEffect.AGENT_CALL.value, SideEffect.LLM.value}),
            claim_key=str(ctx.get("run_id") or ""),
        ) if live else None,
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


engine = WorkflowEngine()
