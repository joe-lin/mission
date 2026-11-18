"""Mission Control · 5 步 Agent 编排（参考 agent/praisonai_mission.py）。

与实验脚本的差别（**全部守住既有 B10/D4 治理边界**）：
- 真实 LLM 调用一律经 `runner.run(session, RunSpec)` → `guard.check()` 唯一闸门；
  不直接 `LLMService.invoke(LIVE)`，不另起旁路。
- 复用 D4「议事专用授权票据」`delib-*`（`{deliberation, llm}` 两个显式 scope），
  不新增 scope、不改 guard 分支、不新增表。
- 结构化产物**只写 audit_log.after_json**（append-only，只 INSERT），
  不写业务表：避免污染 seed / advance 的演示事实源；11 张表固定，
  `alembic check` 零漂移。前端刷新从 `GET /flow` 复原。
- 步骤间用 `state` 串联（step1 约束 → step2 议事 → step3 计划 → step4 执行
  → step5 验收），与参考实现一致；每步的 prompt 只含上一步产物文本，
  不带数据库行、不带密钥。
- 默认 `dry_run`（不联网）；`live` 需总闸 + 有效票据。任一步失败即中止，
  已完成步骤的产物保留（append-only），返回明确 status/reason。

产物契约（与 praisonai_mission.py 的 5 个 Pydantic 模型同形）：
  step1 MissionConstraints / step2 {research, compliance, tech} /
  step3 ExecutionPlan / step4 execution_result / step5 FinalReport
"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any

from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from agent.runtime.contracts import AgentRunError, Authorization, RunMode, RunSpec, SideEffect
from agent.runtime.runner import runner  # 模块级单例（与 deliberation.py 同源）
from app.repositories import audit_repo, mission_repo
from models.audit_log import AuditLog


# ── 步骤契约（与参考实现同形，供前端按 step_no 展示）───────────────────
class MissionConstraints(BaseModel):
    topic: str = ""
    goals: list[str] = Field(default_factory=list)
    constraints: list[str] = Field(default_factory=list)


class ResearchResult(BaseModel):
    competitors: list[str] = Field(default_factory=list)
    market_gap: str = ""
    recommendations: list[str] = Field(default_factory=list)


class ComplianceResult(BaseModel):
    risk_items: list[str] = Field(default_factory=list)
    passed: bool = True
    fix_suggestions: list[str] = Field(default_factory=list)


class ExecutionPlan(BaseModel):
    tasks: list[dict] = Field(default_factory=list)
    deadline: str = ""
    owner: str = ""


class FinalReport(BaseModel):
    status: str = "PENDING"
    summary: str = ""
    issues: list[str] = Field(default_factory=list)


# 第1项：确定性验收机检（不依赖 LLM，不产生外部副作用，纯函数）。
# 与 check:tokens / pytest / eval 同属「设计约束机器可检」思想的编排内落地：
# 把 status 枚举与 issues/verified 不变量编译成断言，输出结构化结果写审计留痕。
_VERDICT_STATUSES = frozenset({"PASS", "REJECTED"})


def acceptance_checks(report: FinalReport, dispatch_summary: dict, *, dry_run: bool = False) -> dict:
    """对 Step 5 验收报告做确定性机检，返回 {ok, checks[]}。

    两条硬不变量（来自 loopforge-comparison.md 第一梯队 #1）：
    - status 合法：live 只能是 PASS / REJECTED；dry_run 演练未真实调用 LLM，
      其终态恒为 PENDING，属合法演练结论，故 dry_run 下额外接受 PENDING；
    - issues 非空时不得判定为 PASS（有未解决问题却放行属自相矛盾）。
    另附派发统计一致性：summary 有 failed/blocked 却判 PASS 也不通过。
    不修改 report、不写库、不发请求——结果由调用方写 append-only 审计。
    """
    failed = int(dispatch_summary.get("failed", 0) or 0)
    blocked = int(dispatch_summary.get("blocked", 0) or 0)
    allowed = set(_VERDICT_STATUSES) | ({"PENDING"} if dry_run else set())
    checks = [
        {
            "id": "status_enum",
            "ok": report.status in allowed,
            "detail": f"status={report.status!r}，要求 {sorted(allowed)}"
                      + ("（dry_run 演练允许 PENDING）" if dry_run else ""),
        },
        {
            "id": "issues_guard",
            "ok": not (report.issues and report.status == "PASS"),
            "detail": f"issues={len(report.issues)} 条，status={report.status!r}",
        },
        {
            "id": "dispatch_guard",
            "ok": not ((failed or blocked) and report.status == "PASS"),
            "detail": f"failed={failed} blocked={blocked}，status={report.status!r}",
        },
    ]
    return {"ok": all(c["ok"] for c in checks), "checks": checks}


FLOW_TARGET_TYPE = "mission_flow"
FLOW_ACTIONS = ("mission_flow_step", "mission_flow_started", "mission_flow_completed")

# #5：步骤名事实源收敛到声明式 spec（本地别名保持既有 import 契约）。
from agent.runtime.flow_spec import (  # noqa: E402
    DEFAULT_FLOW_SPEC, FlowSpec, StepKind, STEP_NAMES as _SPEC_STEP_NAMES,
)

STEP_NAMES = _SPEC_STEP_NAMES

# 每步的只读指令；要求模型输出严格 JSON，便于 as_model 解析。
# 事实源收敛到 roles/ 注册表（第一梯队 #2 方案 B）；这里按 FLOW_STEPS 映射派生，
# 运行时字符串与改造前逐字一致，dry_run 基线与 as_model fallback 均不受影响。
from roles import FLOW_STEPS as _FLOW_STEPS, get_role as _ROLE  # noqa: E402

_STEP_PROMPTS = {
    step_key: _ROLE(role_id).resolved_prompt()
    for step_key, role_id in _FLOW_STEPS.items()
}
# 各步 agent_name 同样由注册表取，消除「角色名散落 7 处」的漂移。
_STEP_AGENT = {
    step_key: _ROLE(role_id).agent_name
    for step_key, role_id in _FLOW_STEPS.items()
}


def _now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")


def _as_json(text: str) -> dict | None:
    """从模型输出里提取 JSON 对象；失败返回 None（不抛，让步骤可降级）。"""
    if not text:
        return None
    # 优先去掉 markdown 代码围栏
    fenced = re.search(r"```(?:json)?\s*([\s\S]*?)```", text, re.I)
    candidates = [fenced.group(1)] if fenced else []
    candidates.append(text)
    # 再尝试截取第一个 { ... 最后一个 }
    first, last = text.find("{"), text.rfind("}")
    if first >= 0 and last > first:
        candidates.append(text[first:last + 1])
    for raw in candidates:
        try:
            obj = json.loads(raw.strip())
            if isinstance(obj, dict):
                return obj
        except (ValueError, TypeError):
            continue
    return None


def as_model(text: str, model_cls: type[BaseModel], *, fallback_text: str = "") -> BaseModel:
    """把 runner 返回的纯文本归一化为契约实例。

    真实模型偶尔会输出散文/代码围栏，解析失败时用 `fallback_text` 兜底，
    保证 5 步流程不因单步格式问题中断；兜底结果会标记 `parse="fallback"`。
    """
    obj = _as_json(text)
    if obj is not None:
        try:
            return model_cls.model_validate(obj)
        except Exception:  # noqa: BLE001 - 字段不合契约时降级
            pass
    fb = (fallback_text or text or "").strip()[:500]
    if model_cls is MissionConstraints:
        return MissionConstraints(topic=fb, goals=[], constraints=[])
    if model_cls is ResearchResult:
        return ResearchResult(competitors=[], market_gap=fb, recommendations=[])
    if model_cls is ComplianceResult:
        return ComplianceResult(risk_items=[], passed=False, fix_suggestions=[fb] if fb else [])
    if model_cls is ExecutionPlan:
        return ExecutionPlan(tasks=[], deadline="", owner=fb)
    return FinalReport(status="PENDING", summary=fb, issues=[])


# ── Step 4 真派发：拓扑分层 + 逐任务真实调用 ────────────────────────────
def _topo_layers(tasks: list[dict]) -> list[list[dict]]:
    """按 deps 拓扑排序成分层波次；同层无相互依赖，可并行（本实现按序 await）。

    悬空依赖 / 环按失败收敛：把无法解析的任务单独放最后一层并标 unresolved，
    由调用方记为未执行，不无限循环、不静默丢弃。
    """
    codes = {str(t.get("code", "")).strip() for t in tasks if str(t.get("code", "")).strip()}
    by_code = {
        str(t.get("code", "")).strip(): t
        for t in tasks if str(t.get("code", "")).strip()
    }
    pending = dict(by_code)
    layers: list[list[dict]] = []
    unresolved: list[dict] = []
    done: set[str] = set()
    while pending:
        layer = [
            t for code, t in pending.items()
            if all(d in done for d in (t.get("deps") or []))
        ]
        if not layer:
            unresolved.extend(pending.values())
            break
        layer_codes = [str(t.get("code", "")).strip() for t in layer]
        layers.append(layer)
        done.update(layer_codes)
        for code in layer_codes:
            pending.pop(code, None)
    if unresolved:
        layers.append([{**t, "_unresolved": True} for t in unresolved])
    return layers


def _dispatch_prompt(
    task: dict, *, topic: str, constraints: MissionConstraints,
    research: ResearchResult, compliance: ComplianceResult, tech: str,
    upstream: dict[str, str],
) -> str:
    """子任务派发 prompt：只含前序结构化产物 + 上游结果摘要，不含数据库行/密钥。"""
    task_code = str(task.get("code", "")).strip()
    deps = task.get("deps") or []
    dep_ctx = "\n".join(
        f"- {d}：{(upstream.get(d) or '')[:400]}" for d in deps
    ) or "（无上游任务）"
    return (
        "你是子任务执行 Agent。基于以下项目上下文完成分配给你的任务，输出精炼结果。\n"
        f"【任务代号】{task_code}\n【任务标题】{task.get('title', '')}\n"
        f"【项目目标】{topic}\n"
        f"【约束】{constraints.constraints}\n"
        f"【竞品调研结论】{research.model_dump_json()}\n"
        f"【合规结论】{compliance.model_dump_json()}\n"
        f"【技术评估（摘要）】{tech[:1200]}\n"
        f"【上游任务结果】\n{dep_ctx}"
    )


async def _dispatch_tasks(
    session: AsyncSession, mission_id: int, tasks: list[dict], *,
    auth: Authorization, mode: RunMode, flow_id: str, request_id: str,
    topic: str, constraints: MissionConstraints, research: ResearchResult,
    compliance: ComplianceResult, tech: str,
    prior: dict[str, dict] | None = None,
) -> tuple[str, str, list[str]]:
    """真派发：按拓扑层逐任务 runner.run（guard 唯一闸门），汇总结构化执行结果。

    返回 (结构化明细, 汇总文本, 全部 run_ids)。dry_run 下 runner 走假 LLM，
    live 下每个子任务经 guard.check + 真实出域。

    prior：断点续跑时已成功的子任务（code → record）。命中则跳过真实调用，
    复用其 answer 作为下游上下文，并写一条复用审计行（不重复扣 LLM 成本）。
    """
    prior = prior or {}
    layers = _topo_layers(tasks)
    results: dict[str, str] = {}
    records: list[dict] = []
    sub_runs: list[str] = []
    for layer_no, layer in enumerate(layers, start=1):
        for task in layer:
            code = str(task.get("code", "")).strip()
            if task.get("_unresolved"):
                records.append({
                    "code": code, "title": task.get("title", ""), "status": "blocked",
                    "reason": "依赖悬空或存在环，未派发", "run_id": "",
                })
                results[code] = "阻塞：依赖悬空或存在环，未派发"
                continue
            if code in prior and prior[code].get("status") == "done":
                done_rec = prior[code]
                answer = (done_rec.get("answer") or "").strip()
                results[code] = answer[:500]
                records.append({**done_rec, "reused": True})
                await _audit(session, mission_id, "mission_flow_dispatch", {
                    "flow_id": flow_id, "step_no": 4, "code": code,
                    "status": "done", "reused": True, "run_id": done_rec.get("run_id", ""),
                }, flow_id=flow_id, actor_ref="resume", request_id=request_id)
                continue
            spec = RunSpec(
                mission_id=mission_id,
                prompt=_dispatch_prompt(
                    task, topic=topic, constraints=constraints, research=research,
                    compliance=compliance, tech=tech, upstream=results,
                ),
                agent_name=f"子任务执行官-{code}",
                mode=mode,
                authorization=auth,
                request_id=request_id,
            )
            # 第4项：任务级调用轨迹——真实调用前后计时，记录 agent/model/时刻/耗时。
            _t0 = datetime.now(timezone.utc)
            outcome = await runner.run(session, spec)
            _elapsed_ms = int((datetime.now(timezone.utc) - _t0).total_seconds() * 1000)
            sub_runs.append(spec.run_id)
            if outcome.status != "completed":
                rec = {
                    "code": code, "title": task.get("title", ""), "status": "failed",
                    "reason": outcome.reason or outcome.status, "run_id": spec.run_id,
                    "agent": spec.agent_name, "model": outcome.model,
                    "at": _now(), "elapsed_ms": _elapsed_ms,
                }
                records.append(rec)
                results[code] = f"失败：{outcome.reason or outcome.status}"
                await _audit(session, mission_id, "mission_flow_dispatch", {
                    "flow_id": flow_id, "step_no": 4, **rec,
                }, flow_id=flow_id, actor_ref="dispatch", request_id=request_id)
                continue
            answer = (outcome.answer or "").strip()
            results[code] = answer[:500]
            rec = {
                "code": code, "title": task.get("title", ""), "status": "done",
                "answer": answer[:500], "run_id": spec.run_id, "wave": layer_no,
                "agent": spec.agent_name, "model": outcome.model,
                "at": _now(), "elapsed_ms": _elapsed_ms,
            }
            records.append(rec)
            # 断点就绪：每个子任务完成后即追加审计行，失败/中断后可从此处复原。
            await _audit(session, mission_id, "mission_flow_dispatch", {
                "flow_id": flow_id, "step_no": 4, **rec,
            }, flow_id=flow_id, actor_ref="dispatch", request_id=request_id)

    done_n = sum(1 for r in records if r["status"] == "done")
    failed_n = sum(1 for r in records if r["status"] == "failed")
    blocked_n = sum(1 for r in records if r["status"] == "blocked")
    report = (
        f"【真实派发执行结果】共 {len(records)} 项任务，"
        f"完成 {done_n} / 失败 {failed_n} / 阻塞 {blocked_n}。\n"
        + "\n".join(
            f"- {r['code']} {r['title']}：{r['status']}"
            + (f" —— {r.get('answer') or r.get('reason', '')}" if r["status"] != "done" else "")
            for r in records
        )
    )
    # 结构化明细写入 RunSpec 之外的一个「汇总」run（dry_run 也可追踪），
    # 供 audit_log.after_json 与前端逐步 artifact 消费。
    summary_spec = RunSpec(
        mission_id=mission_id,
        prompt=(
            f"{_STEP_PROMPTS[4]}\n这是由 {done_n} 项真实派发结果生成的汇总，"
            "请据此生成执行总结（不得虚构未派发任务的成果）。\n" + report
        ),
        agent_name=_STEP_AGENT[4], mode=mode, authorization=auth,
        request_id=request_id,
    )
    summary = await runner.run(session, summary_spec)
    sub_runs.append(summary_spec.run_id)
    detail = {
        "execution_result": report[:4000],
        "tasks": records,
        "summary": {
            "total": len(records), "done": done_n,
            "failed": failed_n, "blocked": blocked_n,
        },
        "dispatch": "real_topological" if tasks else "empty",
        "source": "runner.run",
    }
    ans4_text = (summary.answer or "").strip()[:4000] or report[:4000]
    return detail, ans4_text, sub_runs


async def _infer_resumable_flow(session: AsyncSession, mission_id: int) -> str:
    """取最近一轮「有 started/resumed 但未成功 completed」的 flow_id。

    以 completed 行的 status=='completed' 为完成标志（append-only：一轮可能因失败
    写 completed=failed，再续跑写 completed=completed）。从后往前找最后一个未完成
    的 started/resumed 轮次。
    """
    rows = (await session.execute(
        select(AuditLog).where(
            AuditLog.mission_id == mission_id,
            AuditLog.target_type == FLOW_TARGET_TYPE,
        ).order_by(AuditLog.id)
    )).scalars().all()

    def payload(r: AuditLog) -> dict:
        try:
            return json.loads(r.after_json or "{}")
        except (ValueError, TypeError):
            return {}

    completed_ok: set[str] = set()
    started: list[str] = []
    for r in rows:
        p = payload(r)
        if r.action == "mission_flow_completed" and p.get("status") == "completed":
            completed_ok.add(str(p.get("flow_id") or r.target_id or ""))
        elif r.action in ("mission_flow_started", "mission_flow_resumed"):
            fid = str(p.get("flow_id") or r.target_id or "")
            if fid and fid not in started:
                started.append(fid)
    for fid in reversed(started):
        if fid not in completed_ok:
            return fid
    return ""


def _audit_payload(r: AuditLog) -> dict:
    try:
        return json.loads(r.after_json or "{}")
    except (ValueError, TypeError):
        return {}


def _collect_flow_steps(
    rows: list[AuditLog], flow_id: str
) -> tuple[list[dict], dict[str, dict]]:
    """按审计流还原某轮次的**有效**步骤与已成功子任务。

    单阶段重跑不删历史行（append-only），而是追加一条 `mission_flow_truncated`
    标记「从第 N 步起作废」。本函数遇到该标记即丢弃 step_no >= N 的步骤；
    若 N <= 4 则 Step 4 的子任务进度一并作废（N == 5 时 Step 4 仍有效）。
    之后重跑产生的新 step / dispatch 行照常追加，最终得到「有效步骤序列」。

    返回 (有效 step 行列表, code → 已成功子任务记录)。
    """
    steps: list[dict] = []
    dispatch_done: dict[str, dict] = {}
    for r in rows:
        p = _audit_payload(r)
        if not (r.target_id == flow_id or p.get("flow_id") == flow_id):
            continue
        if r.action == "mission_flow_truncated":
            from_step = int(p.get("from_step") or 0)
            if from_step > 0:
                steps = [
                    s for s in steps if int(s.get("step_no", 0)) < from_step
                ]
                if from_step <= 4:
                    dispatch_done.clear()
        elif r.action == "mission_flow_step":
            steps.append(p)
        elif r.action == "mission_flow_dispatch" and p.get("status") == "done":
            dispatch_done[str(p.get("code", ""))] = p
    return steps, dispatch_done


def _rollback_entries(rows, flow_id: str = "") -> list[dict]:
    """从 append-only 审计提取退回记录（不改历史行，供追溯视图）。

    flow_id 非空时只返回该轮的记录；旧数据缺新字段时按 rerun 口径兜底。
    """
    out: list[dict] = []
    for r in rows:
        if r.action != "mission_flow_truncated":
            continue
        p = _audit_payload(r)
        if flow_id and str(p.get("flow_id") or "") != flow_id:
            continue
        out.append({
            "from_step": int(p.get("from_step") or 0),
            "reason": str(p.get("rollback_reason") or p.get("reason") or ""),
            "actor_ref": str(p.get("actor_ref") or ""),
            "at": r.occurred_at,
            "kind": str(p.get("kind") or "rerun"),
        })
    return out


def _restore_step_state(artifact: dict, step_no: int) -> dict | None:
    """把某步 artifact 还原为 state 片段（断点续跑用），失败返回 None 由调用方降级重跑。"""
    try:
        if step_no == 1:
            return {"constraints": MissionConstraints.model_validate(artifact)}
        if step_no == 2:
            return {
                "research": ResearchResult.model_validate(artifact["research"]),
                "compliance": ComplianceResult.model_validate(artifact["compliance"]),
                "tech": artifact.get("tech", ""),
            }
        if step_no == 3:
            return {"plan": ExecutionPlan.model_validate(artifact)}
        if step_no == 4:
            detail = {
                "execution_result": artifact.get("execution_result", ""),
                "tasks": artifact.get("tasks", []),
                "summary": artifact.get("summary", {}),
                "dispatch": artifact.get("dispatch", ""),
                "source": artifact.get("source", ""),
            }
            return {"execution_result": detail, "ans4": detail["execution_result"]}
        if step_no == 5:
            return {"final_report": FinalReport.model_validate(artifact)}
    except (KeyError, ValueError, TypeError):
        return None
    return None


async def _resume_from_audit(
    session: AsyncSession, mission_id: int, flow_id: str,
) -> tuple[dict, list[dict], list[str], dict[str, dict]]:
    """从指定 flow 的 append-only 审计复原 state / steps / run_ids / 已成功子任务。

    只读审计，不改历史行；续跑写新行（resumed / dispatch reused），原轮次完整可追溯。
    """
    rows = (await session.execute(
        select(AuditLog).where(
            AuditLog.mission_id == mission_id,
            AuditLog.target_type == FLOW_TARGET_TYPE,
        ).order_by(AuditLog.id)
    )).scalars().all()

    step_rows, dispatch_done = _collect_flow_steps(rows, flow_id)
    state: dict = {}
    run_ids: list[str] = []
    for p in step_rows:
        run_ids.extend(p.get("run_ids") or [])
        restored = _restore_step_state(p.get("artifact") or {}, int(p.get("step_no", 0)))
        if restored:
            state.update(restored)
    if not step_rows and not dispatch_done:
        raise AgentRunError(f"未找到可续跑的 flow：{flow_id}")
    return state, step_rows, run_ids, dispatch_done


async def _feedback_to_business(
    session: AsyncSession, mission_id: int, report: FinalReport,
    summary: dict, *, flow_id: str, actor_ref: str, request_id: str,
    acceptance: dict | None = None,
) -> None:
    """真反馈：把 Flow 验收结果回灌到既有业务事实源（不新增表）。

    - event_log（append-only）：PASS→ok / REJECTED→warn，一条验收轨迹；
    - mission.verified：PASS 且子任务无失败/阻塞时置 1，作为 Stage 05 的
      服务端事实支撑；REJECTED 或有阻塞时不动（保留原值，不造假达成）。
    verdict 也写一条 mission_flow 审计行，供 GET /flow 之外独立追溯。
    """
    passed = report.status == "PASS"
    clean = summary.get("failed", 0) == 0 and summary.get("blocked", 0) == 0
    # 第1项：确定性机检不通过时不得造假达成——即使 LLM 判 PASS 也不置 verified。
    # acceptance 缺省（如旧调用方直接调本函数）时保持原行为，不因缺字段误伤。
    checks_ok = acceptance is not None and bool(acceptance.get("ok"))
    # 只有显式传入的机检才参与判定：None = legacy 旧路径（无确定性机检概念），
    # 保持原行为（视为通过）；空 {} 也是显式机检但无结果，按不通过处理，不造假放行。
    if acceptance is None:
        checks_ok = True
    passed = passed and checks_ok
    kind = "ok" if passed else "warn"
    tx = (
        f"5 步编排验收 {report.status}：{report.summary[:240]}"
        + (f"（子任务 {summary.get('done', 0)}/{summary.get('total', 0)} 完成）" if clean else "")
        + ("" if checks_ok else "（确定性机检未通过，不予验收放行）")
    )
    await mission_repo.append_event(session, mission_id, {
        "tm": _advance_tm(542, 8), "kind": kind, "tx": tx[:500],
    })
    if passed and clean:
        mission = await mission_repo.get(session, mission_id)
        if mission is not None and mission.verified != 1:
            mission.verified = 1
            mission.updated_at = _now()
            session.add(mission)
    # target_id 必须写真实 flow_id：历史提案列表按 flow_id 关联 verdict，
    # 旧数据里这行是空串，read_all() 另按审计 id 区间兜底归属。
    await _audit(session, mission_id, "mission_flow_verdict", {
        "flow_id": flow_id,
        "status": report.status, "summary": report.summary[:500],
        "issues": report.issues[:20], "dispatch_summary": summary,
        "verified": passed and clean,
        "acceptance": (
            {"ok": True, "checks": [], "note": "legacy_call"}
            if acceptance is None else acceptance
        ),
    }, flow_id=flow_id, actor_ref=actor_ref, request_id=request_id)


def _advance_tm(clock: int, step_no: int) -> str:
    total = clock + step_no
    h, m = divmod(total, 60)
    return f"{h:02d}:{m:02d}"


async def _audit(
    session: AsyncSession, mission_id: int, action: str, payload: dict,
    *, flow_id: str, actor_ref: str, request_id: str,
) -> None:
    await audit_repo.insert_audit(session, {
        "mission_id": mission_id,
        "action": action,
        "target_type": FLOW_TARGET_TYPE,
        "target_id": flow_id,
        "occurred_at": _now(),
        "before_json": json.dumps({"action": action}, ensure_ascii=False),
        "after_json": json.dumps(payload, ensure_ascii=False),
        "actor_ref": actor_ref,
        "request_id": request_id,
    })
    await session.commit()


async def _call(
    session: AsyncSession, mission_id: int, *, agent_name: str, prompt: str,
    auth: Authorization, mode: RunMode, flow_id: str, request_id: str,
) -> tuple[str, str]:
    """单步真实调用：构造 RunSpec → runner.run（内部 guard.check）。"""
    spec = RunSpec(
        mission_id=mission_id,
        prompt=prompt,
        agent_name=agent_name,
        mode=mode,
        authorization=auth,
        request_id=request_id,
    )
    outcome = await runner.run(session, spec)
    if outcome.status != "completed":
        raise AgentRunError(f"{agent_name} 调用失败：{outcome.reason or outcome.status}")
    return outcome.answer or "", outcome.run_id


# ── #5 阶段 2：按 kind 分派的执行体 ──────────────────────────────────────
# 每个 handler 只依赖 ctx（步骤间共享状态），run() 按 spec 顺序调度。
# 5 段 agent 执行体从原 run() 逐字搬来；step_no / artifact / 审计顺序不变，
# 以 test_mission_flow.py 的 30+ golden 为行为等价安全网。
@dataclass
class _StepCtx:
    session: AsyncSession
    mission_id: int
    flow_id: str
    run_mode: RunMode
    actor_ref: str
    request_id: str
    topic: str
    auth: Authorization          # 议事 scope（Step 1/2/3/5）
    exec_auth: Authorization     # 执行 scope（Step 4 真派发）
    state: dict[str, Any]
    steps: list[dict]
    runs: list[str]
    dispatch_done: dict[str, dict]
    completed: set[int]
    ran_steps: set[int] = field(default_factory=set)   # 本次真正执行的 step_no
    acceptance_result: dict | None = None


async def _record_step(
    ctx: _StepCtx, step_no: int, artifact: dict, run_ids: list[str]
) -> None:
    entry = {
        "flow_id": ctx.flow_id, "step_no": step_no, "name": STEP_NAMES[step_no],
        "artifact": artifact, "run_ids": run_ids, "at": _now(),
    }
    ctx.steps.append(entry)
    await _audit(ctx.session, ctx.mission_id, "mission_flow_step", entry,
                 flow_id=ctx.flow_id, actor_ref=ctx.actor_ref, request_id=ctx.request_id)


async def _step_constraints(ctx: _StepCtx) -> None:
    """Step 1 · 约束解析。completed 时复用 state，不重跑、不重复审计。"""
    if 1 in ctx.completed:
        return
    ans1, rid1 = await _call(
        ctx.session, ctx.mission_id, agent_name=_STEP_AGENT[1],
        prompt=f"{_STEP_PROMPTS[1]}\n\n【议题】\n{ctx.topic}",
        auth=ctx.auth, mode=ctx.run_mode, flow_id=ctx.flow_id, request_id=ctx.request_id,
    )
    ctx.runs.append(rid1)
    constraints = as_model(ans1, MissionConstraints, fallback_text=ctx.topic)
    ctx.state["constraints"] = constraints
    ctx.ran_steps.add(1)
    await _record_step(ctx, 1, constraints.model_dump(), [rid1])


async def _step_deliberation(ctx: _StepCtx) -> None:
    """Step 2 · 调研 + 合规 + 技术（同一次执行内三次调用，一条 step 审计）。"""
    if 2 in ctx.completed:
        return
    constraints = ctx.state["constraints"]
    ctx_text = (
        f"项目：{constraints.topic}\n目标：{constraints.goals}\n"
        f"约束：{constraints.constraints}"
    )
    # 按序 await：复用同一 AsyncSession，避免并发协程争抢 SQLite 事务。
    res_text, rid_r = await _call(
        ctx.session, ctx.mission_id, agent_name=_STEP_AGENT["2_research"],
        prompt=f"{_STEP_PROMPTS['2_research']}\n\n{ctx_text}",
        auth=ctx.auth, mode=ctx.run_mode, flow_id=ctx.flow_id, request_id=ctx.request_id,
    )
    comp_text, rid_c = await _call(
        ctx.session, ctx.mission_id, agent_name=_STEP_AGENT["2_compliance"],
        prompt=f"{_STEP_PROMPTS['2_compliance']}\n\n{ctx_text}",
        auth=ctx.auth, mode=ctx.run_mode, flow_id=ctx.flow_id, request_id=ctx.request_id,
    )
    research = as_model(res_text, ResearchResult)
    compliance = as_model(comp_text, ComplianceResult)
    tech_text, rid_t = await _call(
        ctx.session, ctx.mission_id, agent_name=_STEP_AGENT["2_tech"],
        prompt=(
            f"{_STEP_PROMPTS['2_tech']}\n\n竞品结论：{research.model_dump_json()}\n"
            f"合规结论：{compliance.model_dump_json()}"
        ),
        auth=ctx.auth, mode=ctx.run_mode, flow_id=ctx.flow_id, request_id=ctx.request_id,
    )
    ctx.runs += [rid_r, rid_c, rid_t]
    ctx.state["research"], ctx.state["compliance"], ctx.state["tech"] = research, compliance, tech_text
    ctx.ran_steps.add(2)
    await _record_step(ctx, 2, {
        "research": research.model_dump(),
        "compliance": compliance.model_dump(),
        "tech": tech_text[:2000],
    }, [rid_r, rid_c, rid_t])


async def _step_plan(ctx: _StepCtx) -> None:
    """Step 3 · 编译执行契约。"""
    if 3 in ctx.completed:
        return
    constraints = ctx.state["constraints"]
    research = ctx.state["research"]
    compliance = ctx.state["compliance"]
    tech_text = ctx.state["tech"]
    plan_ctx = (
        f"竞品调研：{research.model_dump_json()}\n"
        f"合规审核：{compliance.model_dump_json()}\n"
        f"技术评估：{tech_text}\n"
        f"原始约束：{constraints.model_dump_json()}"
    )
    ans3, rid3 = await _call(
        ctx.session, ctx.mission_id, agent_name=_STEP_AGENT[3],
        prompt=f"{_STEP_PROMPTS[3]}\n\n{plan_ctx}",
        auth=ctx.auth, mode=ctx.run_mode, flow_id=ctx.flow_id, request_id=ctx.request_id,
    )
    ctx.runs.append(rid3)
    plan = as_model(ans3, ExecutionPlan)
    ctx.state["plan"] = plan
    ctx.ran_steps.add(3)
    await _record_step(ctx, 3, plan.model_dump(), [rid3])


async def _step_dispatch(ctx: _StepCtx) -> None:
    """Step 4 · 真派发（拓扑序逐任务 runner.run）。"""
    if 4 in ctx.completed:
        return
    plan = ctx.state["plan"]
    constraints = ctx.state["constraints"]
    research = ctx.state["research"]
    compliance = ctx.state["compliance"]
    tech_text = ctx.state["tech"]
    dispatch_detail, ans4, dispatch_runs = await _dispatch_tasks(
        ctx.session, ctx.mission_id, plan.tasks,
        auth=ctx.exec_auth, mode=ctx.run_mode, flow_id=ctx.flow_id, request_id=ctx.request_id,
        topic=ctx.topic, constraints=constraints, research=research,
        compliance=compliance, tech=tech_text, prior=ctx.dispatch_done,
    )
    ctx.runs.extend(dispatch_runs)
    ctx.state["execution_result"] = dispatch_detail
    # 等价性关键：原实现 ans4 是 Step 4 局部变量（_dispatch_tasks 的汇总文本），
    # 拆分 handler 后须经 state 传给 Step 5；不能省略，否则 Step 5 会 fallback 到
    # execution_result（原始报告），改变默认 prompt。resume 时此键由 _restore_step_state
    # 置为原始报告，Step 4 handler 早退不覆盖，口径与旧代码 completed 分支一致。
    ctx.state["ans4"] = ans4
    ctx.ran_steps.add(4)
    await _record_step(ctx, 4, dispatch_detail, dispatch_runs)


async def _step_acceptance_report(ctx: _StepCtx) -> None:
    """Step 5 · 汇总验收（注入前序全部产物 + 真实执行结果）。"""
    if 5 in ctx.completed:
        return
    constraints = ctx.state["constraints"]
    research = ctx.state["research"]
    compliance = ctx.state["compliance"]
    tech_text = ctx.state["tech"]
    plan = ctx.state["plan"]
    dispatch_detail = ctx.state["execution_result"]
    ans4 = ctx.state.get("ans4") or dispatch_detail.get("execution_result", "")
    acceptance_ctx = (
        f"原始约束：{constraints.model_dump_json()}\n"
        f"竞品调研结论：{research.model_dump_json()}\n"
        f"合规结论：{compliance.model_dump_json()}\n"
        f"技术评估（摘要）：{tech_text[:1200]}\n"
        f"执行计划：{plan.model_dump_json()}\n"
        f"真实派发执行结果：{ans4}\n"
        f"派发统计：{json.dumps(dispatch_detail['summary'], ensure_ascii=False)}\n"
        "说明：竞品调研已在专家议事阶段真实完成，请将其计入目标达成判断；"
        "只按原始数据隐私/合规风险与执行阻塞点如实给出结论。"
    )
    ans5, rid5 = await _call(
        ctx.session, ctx.mission_id, agent_name=_STEP_AGENT[5],
        prompt=f"{_STEP_PROMPTS[5]}\n\n{acceptance_ctx}",
        auth=ctx.auth, mode=ctx.run_mode, flow_id=ctx.flow_id, request_id=ctx.request_id,
    )
    ctx.runs.append(rid5)
    report = as_model(ans5, FinalReport)
    ctx.state["final_report"] = report
    ctx.ran_steps.add(5)
    await _record_step(ctx, 5, report.model_dump(), [rid5])


async def _run_deterministic_checks(ctx: _StepCtx) -> None:
    """验收机检 + 真反馈（原 Step 5 之后的确定性副作用，kind=script 的默认实现）。

    只在本次真正跑了 Step 5 时执行，避免续跑跳过时重复写事件。
    """
    if 5 not in ctx.ran_steps:
        return
    report = ctx.state["final_report"]
    summary = ctx.state["execution_result"]["summary"]
    acceptance = acceptance_checks(
        report, summary, dry_run=(ctx.run_mode == RunMode.DRY_RUN),
    )
    ctx.acceptance_result = acceptance
    await _audit(ctx.session, ctx.mission_id, "mission_flow_checks", {
        "flow_id": ctx.flow_id,
        "status": report.status,
        "ok": acceptance["ok"],
        "checks": acceptance["checks"],
    }, flow_id=ctx.flow_id, actor_ref=ctx.actor_ref, request_id=ctx.request_id)
    await _feedback_to_business(
        ctx.session, ctx.mission_id, report, summary,
        flow_id=ctx.flow_id, actor_ref=ctx.actor_ref, request_id=ctx.request_id,
        acceptance=acceptance,
    )


async def _human_gate(ctx: _StepCtx, ref: str = "gate_open") -> None:
    """kind=human_gate：检查 Gate 是否已人工放行（复用 mission.gate_open 事实源）。

    gate_open==1（待审批）→ 抛错中止，由调用方转 failed；否则放行并留痕。
    默认 spec 不启用，不改变既有 5 步行为；不新增表、不改 guard。
    """
    mission = await mission_repo.get(ctx.session, ctx.mission_id)
    if mission is None:
        raise AgentRunError("人工关口检查失败：议题不存在")
    if int(getattr(mission, "gate_open", 0) or 0) == 1:
        raise AgentRunError(
            f"人工关口未放行（{ref}）：请先完成 Gate 审批（mission.gate_open=1）"
        )
    await _audit(ctx.session, ctx.mission_id, "mission_flow_human_gate", {
        "flow_id": ctx.flow_id, "gate": ref, "status": "passed",
    }, flow_id=ctx.flow_id, actor_ref=ctx.actor_ref, request_id=ctx.request_id)


# agent 步按 step_no 分派（同一步多角色调用由一个 handler 整体完成，保证审计行数不变）。
_AGENT_HANDLERS = {
    1: _step_constraints,
    2: _step_deliberation,
    3: _step_plan,
    4: _step_dispatch,
    5: _step_acceptance_report,
}
# 非 agent kind 的分派（默认 spec 中均 enabled=False，显式启用才执行）。
_KIND_HANDLERS = {
    "acceptance_checks": lambda ctx, ref: _run_deterministic_checks(ctx),
    "gate_open": lambda ctx, ref: _human_gate(ctx, ref),
}


async def run(
    session: AsyncSession,
    mission_id: int,
    *,
    approval_ref: str,
    mode: str = "dry_run",
    actor_ref: str = "",
    request_id: str = "",
    flow_id: str = "",
    user_input: str = "",
    execution_approval_ref: str = "",
    resume: bool = False,
    restart_from: int = 0,
    retry_tasks: list[str] | None = None,
    rollback_reason: str = "",
    spec: FlowSpec | None = None,
) -> dict:
    """完整跑 5 步；返回逐步产物与终态。任一步失败即中止并保留已完成步骤。

    execution_approval_ref：Step 4 真派发子任务的 D4 执行专用票据。live 模式必填
    （guard 走 execution 分支），dry_run 可空（guard 对非 live 直接放行）。复用既有
    exec-* 票据机制，不新增 scope、不改 guard 分支。

    resume=True：从 flow_id 指定的历史审计复原已完成步骤与子任务，只跑缺失部分。
    断点 state 全部来自 append-only 审计（不新增表），已成功子任务跳过真实调用。

    restart_from=N（配合 resume）：单阶段重跑——作废第 N 步及其后续步骤的产物，
    复用第 1..N-1 步，从第 N 步重跑到第 5 步。不删历史行，只追加 truncate 标记。

    retry_tasks=[codes]（配合 resume）：任务级失败重跑——作废 Step 4/5 产物，
    复用其余已成功子任务，只重派发指定子任务（未指定的失败任务同样会被重派发，
    因为它们本来就不在「已成功」集合里）。解决执行票据过期导致的后半程批量失败。

    rollback_reason（配合 restart_from）：退回业务的**用户原文**，只写 truncate 审计，
    绝不进入任何 Step prompt（防止业务意见污染 LLM 产物）。缺省时保持旧口径。
    """
    # #5 声明式规格：缺省走与旧 5 步逐字等价的 DEFAULT_FLOW_SPEC。
    # 自定义 spec 尚未开放给 HTTP（执行仍需 1..5 golden 路径），这里先校验结构，
    # 并把步骤名 / 执行顺序 / auth_scope 的选择权交给 spec，默认不改任何行为。
    flow_spec = spec or DEFAULT_FLOW_SPEC
    spec_nos = flow_spec.step_nos()
    if spec_nos != [1, 2, 3, 4, 5]:
        raise AgentRunError("当前引擎仅支持 1..5 步的声明式规格（step_no 为兼容键）")
    retry_tasks = [c.strip() for c in (retry_tasks or []) if c and c.strip()]
    rollback_reason = (rollback_reason or "").strip()
    if rollback_reason:
        if len(rollback_reason) > 200:
            raise AgentRunError("退回原因不能超过 200 字")
        if not restart_from:
            raise AgentRunError("退回原因必须配合 restart_from（退回到指定步骤）")
    mission = await mission_repo.get(session, mission_id)
    if mission is None:
        raise AgentRunError("议题不存在")
    if not approval_ref:
        raise AgentRunError("缺少议事专用授权引用（需先调用 /deliberation/authorize）")
    if resume and not flow_id:
        # 便利路径：未指定 flow_id 时，从最近一条 started/resumed 但无后续
        # completed(status=completed) 的轮次推断。append-only 审计中取最后一个
        # 未完成轮次；找不到则报错，不擅自从头跑（续跑语义必须明确目标）。
        flow_id = await _infer_resumable_flow(session, mission_id)
        if not flow_id:
            raise AgentRunError("未找到未完成的编排轮次，断点续跑需指定 flow_id")

    run_mode = RunMode(mode)
    # D4 ① A 议事专用授权：scope 逐项显式给出，与 deliberation.run 完全一致。
    auth = Authorization(
        actor_ref=actor_ref or "mission-flow",
        approval_ref=approval_ref,
        scopes=frozenset({SideEffect.DELIBERATION.value, SideEffect.LLM.value}),
    )
    # Step 4 真派发：D4 执行专用票据（live 必填）。dry_run 下 guard 直接放行，
    # 票据可空；仍构造 auth 供 RunSpec 契约完整，不写 consumed（与普通执行一致）。
    exec_auth = Authorization(
        actor_ref=actor_ref or "mission-flow",
        approval_ref=execution_approval_ref,
        scopes=frozenset({SideEffect.EXECUTION.value, SideEffect.LLM.value}),
    )
    if run_mode == RunMode.LIVE and not execution_approval_ref:
        raise AgentRunError(
            "live 模式缺少执行专用授权引用（Step 4 真派发需先调用 /execution-authorize）"
        )
    topic = (user_input or mission.topic or "").strip()

    state: dict[str, Any] = {}
    steps: list[dict] = []
    runs: list[str] = []
    dispatch_done: dict[str, dict] = {}
    completed: set[int] = set()
    status, reason = "completed", ""

    if resume:
        # 任务级失败重跑：只重派发指定子任务，其余已成功子任务复用。
        # 截断点固定在 Step 4（派发）——Step 5 验收依赖派发结果，必须级联重跑。
        if retry_tasks and not restart_from:
            restart_from = 4
        if retry_tasks and restart_from != 4:
            raise AgentRunError("retry_tasks 仅适用于 Step 4 派发重跑（restart_from=4）")
        # 单阶段重跑：先追加 truncate 标记（作废第 N 步及后续产物），
        # 随后的复原按标记截断 —— 历史行不删，append-only 保持。
        if restart_from:
            if not 1 <= restart_from <= 5:
                raise AgentRunError("restart_from 只能是 1..5")
            await _audit(session, mission_id, "mission_flow_truncated", {
                "flow_id": flow_id, "from_step": restart_from,
                "reason": (
                    rollback_reason
                    or (
                        f"任务级失败重跑：仅重派发 {'、'.join(retry_tasks)}"
                        if retry_tasks else "单阶段重跑：作废该步及后续产物"
                    )
                ),
                # 新增字段对旧版 read/_collect_flow_steps 透明（它们只读 from_step）。
                "rollback_reason": rollback_reason,
                "actor_ref": actor_ref,
                "kind": "rollback" if rollback_reason else "rerun",
                "retry_tasks": retry_tasks,
            }, flow_id=flow_id, actor_ref=actor_ref, request_id=request_id)
        # 从历史审计复原；复用同一 flow_id（追加新行，不改历史）。
        state, steps, runs, dispatch_done = await _resume_from_audit(
            session, mission_id, flow_id
        )
        # 指定重跑的任务即使此前成功也要重派发 → 从复用集合里剔除。
        if retry_tasks:
            wanted = set(retry_tasks)
            dispatch_done = {
                k: v for k, v in dispatch_done.items() if k not in wanted
            }
        completed = {int(s.get("step_no", 0)) for s in steps}
        await _audit(session, mission_id, "mission_flow_resumed", {
            "flow_id": flow_id, "mode": run_mode.value,
            "completed_steps": sorted(completed),
            "reused_tasks": sorted(dispatch_done.keys()),
        }, flow_id=flow_id, actor_ref=actor_ref, request_id=request_id)
    else:
        flow_id = flow_id or f"flow-{mission_id}-{_now().replace(' ', 'T').replace(':', '')}"
        await _audit(session, mission_id, "mission_flow_started", {
            "flow_id": flow_id, "mode": run_mode.value, "topic": topic,
            "approval_ref": approval_ref, "steps": list(STEP_NAMES.keys()),
        }, flow_id=flow_id, actor_ref=actor_ref, request_id=request_id)

    # #5 阶段 2：run() 只做调度，执行体在 handler 里按 kind/ref 分派。
    # ctx 持有步骤间共享状态（state/runs/steps/completed），audit 形状与调用顺序不变。
    ctx = _StepCtx(
        session=session, mission_id=mission_id, flow_id=flow_id,
        run_mode=run_mode, actor_ref=actor_ref, request_id=request_id,
        topic=topic, auth=auth, exec_auth=exec_auth,
        state=state, steps=steps, runs=runs,
        dispatch_done=dispatch_done, completed=completed,
    )
    acceptance_result: dict | None = None

    try:
        # agent 步按 spec 顺序调度（step_no 去重；同一步多角色调用由一个 handler 整体完成）。
        for step_no in flow_spec.step_nos():
            handler = _AGENT_HANDLERS.get(step_no)
            if handler is None:
                raise AgentRunError(f"声明式规格引用未知 agent 步骤号: {step_no}")
            await handler(ctx)

        # after_step kind（script/human_gate）：spec 显式 enabled 才执行。
        # 确定性机检默认总执行；spec 显式启用 acceptance_checks script 时改由它
        # 调度，避免同一轮重复写 checks / verdict 审计。
        after_steps = sorted(
            (
                s for s in flow_spec.enabled_steps()
                if s.kind is not StepKind.AGENT and s.after_step
            ),
            key=lambda s: s.no,  # 关口(no=4)先于验收(no=5)：未放行不写 verdict
        )
        for step in after_steps:
            kind_handler = _KIND_HANDLERS.get(step.ref)
            if kind_handler is None:
                raise AgentRunError(
                    f"未支持的声明式步骤 kind/ref: {step.kind.value}/{step.ref}"
                )
            await kind_handler(ctx, step.ref)
        if not any(s.ref == "acceptance_checks" for s in after_steps):
            await _run_deterministic_checks(ctx)

        acceptance_result = ctx.acceptance_result

    except AgentRunError as exc:
        status, reason = "failed", str(exc)
    except Exception as exc:  # noqa: BLE001 - 收敛，不泄漏堆栈
        # 保留类名 + 位置，便于本机排障；返回体不含堆栈与密钥。
        status, reason = "failed", f"编排异常: {type(exc).__name__}: {exc}"[:300]

    await _audit(session, mission_id, "mission_flow_completed", {
        "flow_id": flow_id, "status": status, "reason": reason,
        "steps_done": len(steps), "run_ids": runs,
    }, flow_id=flow_id, actor_ref=actor_ref, request_id=request_id)

    # 一票一轮：所有步骤结束后消费票据，恢复 D4「一次性票据」语义。
    # 必须在此处（而非中途）写 consumed，否则后续步骤的 guard.check 会因
    # "unused=false" 被拦截。target_type/target_id 与 _grant_check 的查询口径一致。
    await audit_repo.insert_audit(session, {
        "mission_id": mission_id,
        "action": "deliberation_consumed",
        "target_type": "deliberation",
        "target_id": approval_ref,
        "occurred_at": _now(),
        "before_json": json.dumps({"flow_id": flow_id}, ensure_ascii=False),
        "after_json": json.dumps({
            "status": status, "steps_done": len(steps), "flow_id": flow_id,
        }, ensure_ascii=False),
        "actor_ref": actor_ref,
        "request_id": request_id,
    })
    await session.commit()

    # 退回链随本次 run 一并返回：前端退回完成后无需二次刷新即可显示「沿用待复核」。
    # 与 read() 同口径（从 append-only 审计复原），不新增表、不进 LLM prompt。
    rollback_rows = (await session.execute(
        select(AuditLog).where(
            AuditLog.mission_id == mission_id,
            AuditLog.target_type == FLOW_TARGET_TYPE,
        ).order_by(AuditLog.id)
    )).scalars().all()

    return {
        "flow_id": flow_id,
        "mission_id": mission_id,
        "mode": run_mode.value,
        "status": status,
        "reason": reason,
        "steps_done": len(steps),
        "steps": steps,
        "final_report": (
            state["final_report"].model_dump() if "final_report" in state else None
        ),
        "acceptance": acceptance_result,
        "rollbacks": _rollback_entries(rollback_rows, flow_id),
    }


async def read(session: AsyncSession, mission_id: int) -> dict:
    """从 append-only 审计复原最近一轮 Flow 产物（前端刷新用，不新增表）。"""
    if await mission_repo.get(session, mission_id) is None:
        raise AgentRunError("议题不存在")
    rows = (await session.execute(
        select(AuditLog).where(
            AuditLog.mission_id == mission_id,
            AuditLog.target_type == FLOW_TARGET_TYPE,
        ).order_by(AuditLog.id)
    )).scalars().all()
    if not rows:
        return {"source": "none", "flow_id": "", "status": "", "steps": [], "final_report": None}

    def _payload(r: AuditLog) -> dict:
        try:
            return json.loads(r.after_json or "{}")
        except (ValueError, TypeError):
            return {}

    flow_id = ""
    terminal: dict = {}
    verdict: dict | None = None
    for r in rows:
        p = _payload(r)
        if r.action in ("mission_flow_started", "mission_flow_resumed"):
            fid = p.get("flow_id") or r.target_id or ""
            # 换 flow_id（新一轮）才清空终态；同 flow_id 续跑保留待重算。
            if fid != flow_id:
                terminal = {}
                verdict = None
            flow_id = fid
        elif r.action == "mission_flow_completed":
            terminal = p
        elif r.action == "mission_flow_verdict":
            verdict = p
    # 有效步骤（含 truncate 截断）——与 _resume_from_audit 同源。
    step_rows, _ = _collect_flow_steps(rows, flow_id)
    # final_report 只认第 5 步的产物：中止在第 3 步时 step_rows[-1] 是计划书，
    # 不能当成验收报告返回（否则前端把 plan 当 final_report 显示）。
    report_artifact = None
    has_step5 = False
    for s in step_rows:
        if int(s.get("step_no", 0)) == 5:
            report_artifact = s.get("artifact")
            has_step5 = True
    # 机检/验收证据属于 Step 5：若本轮 Step 5 已被 truncate 作废且未重跑，
    # 旧 verdict（含上一轮 acceptance.ok=true）不得冒充本轮结论（独立评审 P1-1）。
    if verdict is not None and (
        not has_step5 or str(verdict.get("flow_id") or "") != flow_id
    ):
        verdict = None
    return {
        "source": "audit",
        "flow_id": flow_id,
        "status": terminal.get("status", "in_progress"),
        "reason": terminal.get("reason", ""),
        "steps_done": len(step_rows),
        "steps": step_rows,
        "final_report": report_artifact,
        "verdict": verdict,
        "rollbacks": _rollback_entries(rows, flow_id),
    }


async def read_all(session: AsyncSession, mission_id: int) -> dict:
    """从 append-only 审计复原该议题的**全部** Flow 轮次（历史提案入口）。

    与 read() 的差别：read() 每遇 started 就覆盖，只返回最近一轮；这里按
    started 行切成多轮，逐轮还原有效步骤与验收结论。旧数据的 verdict 行
    target_id 是空串，按审计 id 区间归属，历史轮次也能调出当时结论。
    """
    if await mission_repo.get(session, mission_id) is None:
        raise AgentRunError("议题不存在")
    rows = (await session.execute(
        select(AuditLog).where(
            AuditLog.mission_id == mission_id,
            AuditLog.target_type == FLOW_TARGET_TYPE,
        ).order_by(AuditLog.id)
    )).scalars().all()
    if not rows:
        return {"source": "none", "mission_id": mission_id, "flows": [], "total": 0}

    starts = [r for r in rows if r.action == "mission_flow_started"]
    if not starts:
        # 极旧数据没有 started 行：全部审计行合成一轮，不丢历史结论。
        starts = [rows[0]]
    rounds = []
    for idx, start in enumerate(starts):
        p = _audit_payload(start)
        fid = str(p.get("flow_id") or start.target_id or "")
        end_id = starts[idx + 1].id if idx + 1 < len(starts) else 2**63
        sub = [r for r in rows if start.id <= r.id < end_id]
        steps, _ = _collect_flow_steps(sub, fid)
        terminal: dict = {}
        verdict = None
        completed_at = ""
        for r in sub:
            if r.action == "mission_flow_completed":
                terminal = _audit_payload(r)
                completed_at = r.occurred_at
            elif r.action == "mission_flow_verdict":
                verdict = _audit_payload(r)
        report_artifact = None
        for s in steps:
            if int(s.get("step_no", 0)) == 5:
                report_artifact = s.get("artifact")
        rounds.append({
            "flow_id": fid,
            "mode": str(p.get("mode") or ""),
            "topic": str(p.get("topic") or ""),
            "status": str(terminal.get("status") or "in_progress"),
            "reason": str(terminal.get("reason") or ""),
            "steps_done": int(terminal.get("steps_done") or len(steps)),
            "started_at": start.occurred_at,
            "completed_at": completed_at,
            "final_report": report_artifact,
            "verdict": verdict,
            "rollbacks": _rollback_entries(sub, fid),
        })
    rounds.reverse()  # 最近一轮在前
    return {
        "source": "audit",
        "mission_id": mission_id,
        "flows": rounds,
        "total": len(rounds),
    }
