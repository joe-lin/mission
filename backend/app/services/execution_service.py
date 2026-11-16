"""B08 · 执行推进业务逻辑（服务端复刻 FR-13 / BR-13 授权拦截 + 三级失败处置）。

推进模型：mission.exec_step 从 0 推进到 8，每步读 exec_step 表的 writes（upd_json；
B05 seed 当前为 None，用 EXEC_WRITES 兜底，prd.md 2.5 复刻），按任务 code 回写
task_runtime 的 status/progress，受 FR-13 拦截；并写 event_log 与 audit_log（只 INSERT）。
"""
from __future__ import annotations

import json
from datetime import datetime, timezone
from typing import Optional

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import NotFoundError
from app.repositories import audit_repo, execution_repo, mission_repo
from app.schemas.execution import AdvanceResult, PlanConfirmResult
from app.schemas.mission import EventLogOut
from app.services import plan_service
from models.mission import Mission
from models.plan_item import PlanItem
from models.task_runtime import TaskRuntime

import secrets
from agent.runtime import guard
from agent.runtime.contracts import (
    AgentRunError,
    Authorization,
    RunMode,
    RunSpec,
    RunStatus,
    SideEffect,
)
from agent.runtime.runner import runner
import settings as app_settings

# prd.md 2.5 复刻的 8 步 writes（exec_step.upd_json 在 B05 seed 中为 None，此处兜底；
# 若 seed 补全 upd_json 则优先用 DB 值）。任务 code → [status, progress]。
EXEC_WRITES: dict[int, dict] = {
    1: {"P1": ["running", 25], "P2": ["running", 22], "P3": ["queued", 0], "P4": ["queued", 0], "P5": ["queued", 0]},
    2: {"P1": ["done", 100]},
    3: {"P3": ["blocked", 18]},
    4: {"P3": ["running", 45], "P4": ["running", 30]},
    5: {"P2": ["done", 100], "P3": ["done", 100]},
    6: {"P5": ["review", 80]},
    7: {"P4": ["done", 100], "P5": ["done", 100]},
    8: {},
}

# 原剧本 8 步涉及的全部 code —— 「全选」判定的基准集（issue 级一致性）。
_SCRIPT_CODES: set[str] = set()
for _w in EXEC_WRITES.values():
    _SCRIPT_CODES |= set(_w.keys())


def _script_applies(enabled_codes: set[str]) -> bool:
    """原剧本是否适用于当前已派发任务集合。

    ① 已派发任务不得超出原剧本 code 集（P6+ 等新增项原剧本不会写它们）；
    ② 原剧本每一步（除汇总步 8）都必须有写入命中已派发任务，否则该步会完全落空。
    """
    if not enabled_codes:
        return True
    if not enabled_codes <= _SCRIPT_CODES:
        return False
    for step_no in range(1, 8):
        writes = EXEC_WRITES.get(step_no, {})
        if not any(code in enabled_codes for code in writes):
            return False
    return True

# 三级失败处置文案（plan_item.fail_strategy：重试 / 转人工）。
_FAIL_NOTE = {
    "重试": "主 Agent 按失败策略自动重试",
    "转人工": "已转人工接管，记为未完成项",
}

# P1-P5 → (agent_name 标签, prompts/*.txt 相对路径)。映射可依 Joe 决策细化；
# 真实调用统一走 LLMService.invoke(LIVE)（只读前缀，不 import agent_factory）。
REAL_MAP: dict[str, tuple[str, str]] = {
    "P1": ("researcher", app_settings.product_expert_prompt),
    "P2": ("counsel", app_settings.senior_counsel_prompt),
    "P3": ("engineer", app_settings.senior_engineer_prompt),
    "P4": ("data_analyst", app_settings.data_analyst_prompt),
    "P5": ("productor", app_settings.product_expert_prompt),
}


def _execution_prompt(mission, code: str) -> str:
    """拼只读 Agent 指令 + 议题上下文；P5 额外约束「只产出 draft，不发布」。"""
    _, rel = REAL_MAP[code]
    try:
        base = (app_settings.backend_dir / rel).read_text(encoding="utf-8").strip()
    except OSError:
        base = "你是任务执行 Agent，只依据用户给出的信息作答，不联网、不发布、不写外部系统。"
    ctx = (
        f"【本次议题】{mission.topic}\n"
        f"【预算上限】{mission.budget}\n"
        f"【交付周期】{mission.deadline}\n"
        f"【禁止事项】{mission.forbid or '无'}\n"
    )
    if code == "P5":
        ctx += "【任务】只产出待发布的文案 draft，严禁调用任何发布 / 通知接口，严禁真正对外发送。\n"
    return (
        f"{base}\n\n{ctx}\n【你的任务代号】{code}\n"
        "请基于以上信息完成本任务，输出精炼结果。"
    )


async def authorize_execution(
    session: AsyncSession, mission_id: int, *, tasks: list[str],
    actor_ref: str, request_id: str,
) -> dict:
    """D4 执行前显式授权一次，产出一次性、有 TTL 的票据（approval_ref）。

    票据落在已有 audit_log.target_id；不新增表、不建用户体系。与 D4 议事票据
    同源设计：不可枚举、consumed 后失效、revoked 须重授权。
    """
    ref = "exec-" + secrets.token_urlsafe(24)
    row = await audit_repo.insert_audit(
        session,
        {
            "mission_id": mission_id,
            "action": "execution_authorized",
            "target_type": "execution",
            "target_id": ref,
            "occurred_at": _now(),
            "before_json": json.dumps({"scope": "execution", "tasks": tasks}, ensure_ascii=False),
            "after_json": json.dumps(
                {"status": "authorized", "tasks": tasks, "actor_ref": actor_ref},
                ensure_ascii=False,
            ),
            "actor_ref": actor_ref,
            "request_id": request_id,
        },
    )
    await session.commit()
    return {
        "approval_ref": ref,
        "audit_id": row.id,
        "expires_in_s": guard.EXECUTION_GRANT_TTL_S,
        "tasks": tasks,
    }


async def revoke_execution(
    session: AsyncSession, mission_id: int, approval_ref: str, *,
    actor_ref: str, request_id: str, reason: str = "",
) -> dict:
    """授权作废 = 新增一行 execution_revoked，不改删历史行。"""
    row = await audit_repo.insert_audit(
        session,
        {
            "mission_id": mission_id,
            "action": "execution_revoked",
            "target_type": "execution",
            "target_id": approval_ref,
            "occurred_at": _now(),
            "before_json": json.dumps({"approval_ref": approval_ref}, ensure_ascii=False),
            "after_json": json.dumps(
                {"approval_ref": approval_ref, "reason": reason or "执行授权作废"},
                ensure_ascii=False,
            ),
            "actor_ref": actor_ref,
            "request_id": request_id,
        },
    )
    await session.commit()
    return {"approval_ref": approval_ref, "status": "revoked", "undo": guard.REVOCATION["execution"]}


async def _run_real_task(
    session: AsyncSession, mission, code: str, auth: Authorization, now: str,
) -> Optional[dict]:
    """单任务真实执行：构造 RunSpec → runner.run（含 guard 校验 + 审计）。

    返回 {status, progress, draft}；授权不通过 / 调用失败返回 None（调用方回落
    EXEC_WRITES，不写真实状态）。P5 仅产出 draft（status=review，不破 FR-13：
    gate_done=0 时 external 任务不得标记完成）。
    """
    agent_name, _ = REAL_MAP[code]
    spec = RunSpec(
        mission_id=mission.id,
        prompt=_execution_prompt(mission, code),
        agent_name=agent_name,
        mode=RunMode.LIVE,
        authorization=auth,
        plan_item_code=code,
        execution_stage="pre_gate2",
    )
    try:
        outcome = await runner.run(session, spec)
    except AgentRunError:
        return None
    if outcome.status != RunStatus.COMPLETED:
        return None
    if code == "P5":
        return {"status": "review", "progress": 80, "draft": outcome.answer or ""}
    return {"status": "done", "progress": 100, "draft": None}


def _now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")


async def _upsert_plan_items(
    session: AsyncSession, mission_id: int, items: list, codes: list[str]
) -> list[dict]:
    """按前端确认的最终计划 upsert plan_item（实现「计划按议题动态生成」）。

    - 规范化走 plan_service.normalize_drafts（单一事实源，字段必落在 CHECK 约束内）。
    - items 是**全量**计划列表（含未勾选项）；codes 是勾选集 → is_on 按 codes 落库，
      后端从此知道真实产物范围，不再只能靠 runtime 存在性反推。
    - 不再出现在 items 里的既有计划项会被删除，其 task_runtime 一并删除（计划已改，
      旧派发作废）；历史事实仍保留在 audit_log（append-only）。
    """
    drafts = plan_service.normalize_drafts([
        i.model_dump() if hasattr(i, "model_dump") else dict(i)
        for i in items
    ])
    if not drafts:
        return []
    on_codes = set(codes)
    rows = (
        await session.execute(
            select(PlanItem).where(PlanItem.mission_id == mission_id)
        )
    ).scalars().all()
    by_code = {p.code: p for p in rows}
    keep = {d.code for d in drafts}

    # ① 删除不再出现的计划项（连同其 runtime）
    for p in rows:
        if p.code in keep:
            continue
        trs = (
            await session.execute(
                select(TaskRuntime).where(TaskRuntime.plan_item_id == p.id)
            )
        ).scalars().all()
        for t in trs:
            await session.delete(t)
        await session.delete(p)
    await session.flush()

    # ② 两阶段改 seq：先把保留项挪到临时高位，避开 (mission_id, seq) 唯一约束
    tmp_base = 1000
    for i, d in enumerate(drafts):
        p = by_code.get(d.code)
        if p is None:
            p = PlanItem(mission_id=mission_id, code=d.code, seq=tmp_base + i, version=1)
            session.add(p)
            by_code[d.code] = p
        else:
            p.seq = tmp_base + i
    await session.flush()

    # ③ 落最终字段
    out: list[dict] = []
    for i, d in enumerate(drafts):
        p = by_code[d.code]
        p.seq = i + 1
        p.title = d.title
        p.type = d.type
        p.deps_json = json.dumps(d.deps, ensure_ascii=False)
        p.dod = d.dod
        p.level = d.level
        p.agent = d.agent
        p.fail_strategy = d.fail_strategy
        p.is_parallel = d.is_parallel
        p.is_on = 1 if d.code in on_codes else 0
        p.version = (p.version or 1) + 1
        out.append({
            "id": p.id, "code": p.code, "seq": p.seq, "title": p.title,
            "type": p.type, "deps": d.deps, "dod": p.dod, "level": p.level,
            "agent": p.agent, "fail_strategy": p.fail_strategy,
            "is_parallel": p.is_parallel, "is_on": p.is_on,
        })
    await session.flush()
    return out


async def confirm_plan(
    session: AsyncSession,
    mission_id: int,
    *,
    codes: list[str],
    items: Optional[list] = None,
    actor_ref: str = "",
    request_id: str = "",
) -> PlanConfirmResult:
    """Gate 1 计划确认派发：把前端启用项落为服务端 task_runtime 初始行。

    幂等语义：已存在的 runtime 不重置（刷新 / 重放 confirm 不把进度打回 queued），
    仅对「启用但缺行」的 code 建 queued 初始行。跳过不存在的 / is_on=0 的 code（BR-02）。
    初始态固定 queued/0，不接受客户端传 status/progress。写一条 plan_confirm audit（append-only）。
    不触碰真实出域、不调用任何 live 端点。

    items 非空时：先把前端确认的最终计划 upsert 进 plan_item（新增/更新/删除多余项、
    按 codes 落 is_on），再按 codes 建 runtime —— 落库的计划就是用户在 Stage 03
    看到的最终计划，实现「计划按议题动态生成」而非固定 5 项种子。
    """
    mission = await mission_repo.get(session, mission_id)
    if mission is None:
        raise NotFoundError(f"mission {mission_id} 不存在")

    now = _now()
    plan_items: list[dict] = []
    if items:
        plan_items = await _upsert_plan_items(session, mission_id, items, codes)
    enabled = await execution_repo.list_enabled_plan_items_by_codes(session, mission_id, codes)
    enabled_by_code = {p.code: p for p in enabled}
    confirmed: list[str] = []
    skipped: list[str] = []
    for code in dict.fromkeys(codes):  # 去重保序
        pi = enabled_by_code.get(code)
        if pi is None:
            skipped.append(code)
            continue
        await execution_repo.ensure_task_runtime(session, mission_id, pi.id, now)
        confirmed.append(code)

    audit = await execution_repo.insert_audit(
        session,
        {
            "mission_id": mission_id,
            "action": "plan_confirm",
            "target_type": "mission",
            "occurred_at": now,
            "target_id": str(mission_id),
            "after_json": json.dumps({"confirmed": confirmed, "skipped": skipped}, ensure_ascii=False),
            "actor_ref": actor_ref,
            "request_id": request_id,
        },
    )
    await session.commit()

    trs = await execution_repo.list_task_runtimes(session, mission_id)
    return PlanConfirmResult(
        mission_id=mission_id,
        confirmed=confirmed,
        skipped=skipped,
        plan_items=plan_items,
        task_runtimes=[
            {
                "id": t.id,
                "mission_id": t.mission_id,
                "plan_item_id": t.plan_item_id,
                "status": t.status,
                "progress": t.progress,
                "note": t.note,
                "out_count": t.out_count,
                "updated_at": t.updated_at,
                "version": t.version,
            }
            for t in trs
        ],
        audit={
            "id": audit.id,
            "action": audit.action,
            "target_type": audit.target_type,
            "occurred_at": audit.occurred_at,
        },
    )


def _mission_dict(m: Mission) -> dict:
    return {
        "id": m.id,
        "version": m.version,
        "topic": m.topic,
        "budget": m.budget,
        "deadline": m.deadline,
        "forbid": m.forbid,
        "roles": m.roles_json,
        "stage": m.stage,
        "max_stage": m.max_stage,
        "clock": m.clock,
        "exec_step": m.exec_step,
        "seq": m.seq,
        "gate_open": m.gate_open,
        "gate_done": m.gate_done,
        "gate_manual": m.gate_manual,
        "verified": m.verified,
        "auto": m.auto,
        "auto_running": m.auto_running,
        "auto_paused_by_gate": m.auto_paused_by_gate,
        "auto_steps": m.auto_steps,
        "created_at": m.created_at,
        "updated_at": m.updated_at,
    }


def _note_for(status: str) -> str:
    return {
        "queued": "等待主 Agent 派发",
        "assigned": "已派发",
        "running": "执行中",
        "review": "等待人工授权",
        "blocked": "阻塞，等待处置",
        "done": "已完成",
        "escalated": "已转人工，记为未完成项",
    }.get(status, "")


def _parse_writes(upd_json: Optional[str]) -> dict:
    if not upd_json:
        return {}
    try:
        data = json.loads(upd_json)
        return data if isinstance(data, dict) else {}
    except (ValueError, TypeError):
        return {}


# 部分确认计划时的自适应进度阶梯（step1..step6），与前端 engine.js 的
# ADAPTIVE_LADDER 镜像一致。全选走原 EXEC_WRITES（FR-05 基线逐字不变）。
_ADAPTIVE_LADDER = [12, 28, 45, 60, 75, 88]


async def _enabled_plan_items(session: AsyncSession, mission_id: int) -> list[PlanItem]:
    """启用集合：有 task_runtime 行（Gate 1 真正派发）优先；无则退到 is_on。

    baseline 建题时 5 项 is_on 恒为 1，故单靠 is_on 无法区分「只勾 P4」与「全选」。
    老议题以 runtime 存在性为事实源；动态计划落库后 is_on 才是真实勾选集。
    两处（写入解析 / 事件文案）共用本函数，保证同一步走同一条路径。
    """
    all_items = (
        await session.execute(
            select(PlanItem).where(PlanItem.mission_id == mission_id)
        )
    ).scalars().all()
    if not all_items:
        return []
    dispatched_ids = set(
        (
            await session.execute(
                select(TaskRuntime.plan_item_id).where(
                    TaskRuntime.mission_id == mission_id
                )
            )
        ).scalars().all()
    )
    enabled = [p for p in all_items if p.id in dispatched_ids]
    if not enabled:
        enabled = [p for p in all_items if p.is_on == 1]
    return enabled


async def _resolve_writes(
    session: AsyncSession,
    mission_id: int,
    step_no: int,
    original: dict,
    enabled: Optional[list[PlanItem]] = None,
) -> dict:
    """部分确认时按已派发任务动态生成写入，避免「STEP 在走、进度恒 0%」。

    全选（派发数 == 计划总数）返回 original 走原脚本（FR-05 基线逐字不变）；
    部分派发时生成单调递进的进度阶梯：step6 的 external 任务进 review（保留
    Gate 2 语义），step7 收尾 done（仍由 _apply_write 的 FR-13 拦截 external
    未完成授权的情况）。
    """
    if enabled is None:
        enabled = await _enabled_plan_items(session, mission_id)
    # 未派发（还没 confirm）→ 走原脚本（此时推进本就没有合法目标）
    if not enabled:
        return original
    # 全选判定按**议题级**一致性：原剧本是为 P1–P5 编排的 8 步叙事，只有当
    # ①已派发任务都在原剧本 code 内、且②原剧本每一步（除汇总步）都有写入命中
    # 已派发任务时，整个 8 步才走原剧本（FR-05 基线逐字不变）。
    # 否则全程走自适应阶梯：原剧本会「部分步完全落空」（动态裁剪后 step3 写 P3、
    # step4 写 P4 —— 这些任务已不存在），表现为「STEP 在走、任务不动」。
    # 判定必须是议题级而非逐步：逐步判定会让不同步走不同路径，
    # 进度忽高忽低（如 done100 又退回 running45）。
    enabled_codes = {p.code for p in enabled}
    if _script_applies(enabled_codes):
        return original
    if step_no >= 8:
        return {}
    if step_no == 7:
        return {p.code: ["done", 100] for p in enabled}
    progress = _ADAPTIVE_LADDER[step_no - 1]
    return {
        p.code: (
            ["review", 80]
            if step_no == 6 and p.level == "external"
            else ["running", progress]
        )
        for p in enabled
    }


def _advance_tm(clock: int, step_no: int) -> str:
    total = clock + step_no
    h, m = divmod(total, 60)
    return f"{h:02d}:{m:02d}"


def _adaptive_event(
    step_no: int, enabled: list[PlanItem], tr_by_code: dict[str, TaskRuntime]
) -> tuple[str, str]:
    """自适应路径的事件文案：只引用本议题真实启用的 code。

    原剧本 log_text 逐字提到 P1–P5（含「5 项任务」「P3 阻塞」「P5 发布完成」），
    动态裁剪后这些任务根本不存在，事件流会变成别的议题的记录，甚至虚报发布完成。
    本函数按实际启用任务与回写后的 runtime 生成文案，且永不写「发布完成」字样
    （FR-13 / BR-13：该字样只允许原剧本授权通过路径逐字出现）。
    """
    codes = [p.code for p in enabled]
    label = "、".join(codes)
    snapshot = "；".join(
        f"{c} {(tr_by_code[c].status if c in tr_by_code else 'queued')} "
        f"{tr_by_code[c].progress if c in tr_by_code else 0}%"
        for c in codes
    )
    if step_no >= 8:
        return "info", f"主 Agent 汇总执行结果：本议题 {len(codes)} 项任务（{label}）"
    if step_no == 6:
        # Gate 2 是 step6 的固有语义（与是否有 external 任务无关），但文案不得
        # 借用原剧本的「发布落地页」——本议题可能根本没有 P5。
        return "gate", f"Gate 2 人工授权关口：{label} 阶段产出待确认"
    if step_no == 7:
        done = sum(
            1 for c in codes if c in tr_by_code and tr_by_code[c].status == "done"
        )
        return (
            "ok" if done == len(codes) else "info",
            f"本议题 {done}/{len(codes)} 项任务收敛完成（{label}）",
        )
    if step_no == 1:
        return "info", f"主 Agent 已按能力注册表路由 {len(codes)} 项任务（{label}），开始执行"
    return "info", f"主 Agent 推进 {label}：{snapshot}"


async def _snapshot(session: AsyncSession, mission_id: int) -> str:
    mission = await mission_repo.get(session, mission_id)
    trs = (
        await session.execute(
            select(TaskRuntime).where(TaskRuntime.mission_id == mission_id)
        )
    ).scalars().all()
    return json.dumps(
        {
            "mission": _mission_dict(mission),
            "task_runtimes": [
                {
                    "plan_item_id": t.plan_item_id,
                    "status": t.status,
                    "progress": t.progress,
                    "out_count": t.out_count,
                }
                for t in trs
            ],
        },
        ensure_ascii=False,
    )


async def _log_blocked(session: AsyncSession, mission_id: int, mission: Mission) -> bool:
    """FR-13 日志层拦截判定：gate_done=0 或 external 任务已 escalated。"""
    if mission.gate_done == 0:
        return True
    ext_pi = await execution_repo.get_external_plan_item(session, mission_id)
    if ext_pi is None:
        return False
    ext_tr = await execution_repo.get_task_runtime(session, mission_id, ext_pi.id)
    return ext_tr is not None and ext_tr.status == "escalated"


def _apply_write(session, tr, pi, status, progress, mission, events, now) -> None:
    """复刻前端 applyWrite + FR-13 拦截 + 三级失败处置。"""
    if tr.status == "escalated":
        # BR-06 / FR-05：escalated 拒绝后续自动推进
        events.append({"kind": "warn", "tx": f"{pi.code} 已转人工接管，主 Agent 不再自动推进"})
        return
    if pi.level == "external" and mission.gate_done == 0 and status == "done":
        # FR-13：仅跳过该任务的 upd 项，STEP 照常推进、其余任务正常回写
        events.append({"kind": "warn", "tx": "未获授权的外部动作不得标记完成"})
        return
    # 进度单调：已完成的务不接受倒退回写（否则会出现 done100 又变 running45）。
    if tr.status == "done" and status != "done":
        return
    if progress < (tr.progress or 0):
        return
    tr.status = status
    tr.progress = progress
    tr.note = _note_for(status)
    tr.out_count = 1 if status == "done" else tr.out_count
    tr.updated_at = now
    # 三级失败处置：失败态（blocked / escalated）按 fail_strategy 追加日志
    if status in ("blocked", "escalated") and pi.fail_strategy in _FAIL_NOTE:
        tr.note = f"{_note_for(status)}；{_FAIL_NOTE[pi.fail_strategy]} {pi.code}"
        events.append({"kind": "warn", "tx": f"{_FAIL_NOTE[pi.fail_strategy]} {pi.code}"})
    session.add(tr)


async def advance(
    session: AsyncSession,
    mission_id: int,
    *,
    execution_auth: Optional[dict] = None,
    request_id: Optional[str] = None,
) -> AdvanceResult:
    """推进 1 步；execution_auth 提供且 mode=live 时，命中 REAL_MAP 的任务走真实 Agent 执行。

    真实通道：每任务构造 RunSpec（scope=execution+llm）→ runner.run → guard 校验
    （pre-Gate-2 执行授权分支）→ LLMService.invoke(LIVE)；结果回写 task_runtime，
    draft 仅入 AdvanceResult.real（A1 不持久化）。授权缺失 / 调用失败按三级处置回落
    EXEC_WRITES。不突破 publish/notify；P5 仅产出 draft（FR-13：gate_done=0 不标记完成）。
    """
    mission = await mission_repo.get(session, mission_id)
    if mission is None:
        raise NotFoundError(f"mission {mission_id} 不存在")

    # BR-11（服务端纵深防御）：验收后一切推进类动作不可用。此前仅前端 engine 守卫，
    # 切到服务端驱动推进后必须在服务端也挡住，避免绕过闸门直接改 runtime。
    if mission.verified == 1:
        return AdvanceResult(
            mission=_mission_dict(mission), advanced=False, reason="verified",
            task_runtimes=await execution_repo.task_runtime_snapshot(session, mission_id),
        )
    # FR-06：闸门 2 打开时「推进执行」不可用（无操作，明确告知前端）
    if mission.gate_open == 1:
        return AdvanceResult(
            mission=_mission_dict(mission), advanced=False, reason="gate_open",
            task_runtimes=await execution_repo.task_runtime_snapshot(session, mission_id),
        )
    # 8 步已尽
    if mission.exec_step >= 8:
        return AdvanceResult(
            mission=_mission_dict(mission), advanced=False, reason="completed",
            task_runtimes=await execution_repo.task_runtime_snapshot(session, mission_id),
        )

    now = _now()
    step_no = mission.exec_step + 1
    step = await execution_repo.get_exec_step(session, mission_id, step_no)
    original_writes = _parse_writes(step.upd_json if step else None) or EXEC_WRITES.get(step_no, {})
    # 部分确认计划时按启用任务动态生成写入（全选走原脚本，基线不变）。
    # 启用集合只算一次，写入解析与事件文案共用同一判据，避免两者走不同路径。
    enabled = await _enabled_plan_items(session, mission_id)
    adaptive = bool(enabled) and not _script_applies({p.code for p in enabled})
    writes = await _resolve_writes(
        session, mission_id, step_no, original_writes, enabled=enabled
    )

    before = await _snapshot(session, mission_id)

    events: list[dict] = []
    real_payloads: list[dict] = []

    # 真实执行授权：仅当调用方显式提供且 mode=live（runner.run 内 guard 再次校验）
    auth = None
    if execution_auth and execution_auth.get("mode") == "live":
        auth = Authorization(
            actor_ref=execution_auth.get("actor_ref", ""),
            approval_ref=execution_auth.get("approval_ref", ""),
            scopes=frozenset({SideEffect.EXECUTION.value, SideEffect.LLM.value}),
        )

    for code, payload in writes.items():
        status, progress = payload[0], payload[1]
        pi = await execution_repo.get_plan_item_by_code(session, mission_id, code)
        if pi is None or pi.is_on != 1:
            continue  # BR-02：on=0 不参与回写
        tr = await execution_repo.ensure_task_runtime(session, mission_id, pi.id, now)

        real = None
        if auth is not None and code in REAL_MAP:
            real = await _run_real_task(session, mission, code, auth, now)
        if real is not None:
            status, progress = real["status"], real["progress"]
            if real.get("draft") is not None:
                real_payloads.append({
                    "code": code,
                    "status": status,
                    "progress": progress,
                    "draft": real["draft"],
                })
        _apply_write(session, tr, pi, status, progress, mission, events, now)

    mission.exec_step = step_no
    if step and step.gate == "Gate 2":
        mission.gate_open = 1
    # 乐观锁：服务端是 advance 的唯一写入方，version 必须前进，否则前端拿返回
    # 刷新 missionVersion 后会回退，后续 PUT /missions/{id} 触发 409。
    mission.version = mission.version + 1
    mission.updated_at = now

    # 事件文案：自适应路径只写本议题真实启用的任务；全选仍取 PRD 逐字 log_text。
    # 原剧本的 STEP 7 条件化（FR-13 / prd.md 2.5 白名单例外）只适用于后者——
    # 自适应文案本身永不含「发布完成」，无需替换。
    if adaptive:
        trs = (
            await session.execute(
                select(TaskRuntime).where(TaskRuntime.mission_id == mission_id)
            )
        ).scalars().all()
        pi_by_id = {p.id: p for p in enabled}
        tr_by_code = {
            pi_by_id[tr.plan_item_id].code: tr
            for tr in trs if tr.plan_item_id in pi_by_id
        }
        kind, tx = _adaptive_event(step_no, enabled, tr_by_code)
    else:
        tx, kind = (step.log_text if step else "", step.kind if step else "info")
        if step and await _log_blocked(session, mission_id, mission) and "发布完成" in (step.log_text or ""):
            tx = step.alt_log_text or step.log_text
            kind = step.alt_kind or "warn"

    ev = await mission_repo.append_event(
        session,
        mission_id,
        {"tm": _advance_tm(mission.clock, step_no), "kind": kind, "tx": tx},
    )
    for e in events:
        await mission_repo.append_event(
            session,
            mission_id,
            {"tm": _advance_tm(mission.clock, step_no), "kind": e["kind"], "tx": e["tx"]},
        )

    after = await _snapshot(session, mission_id)
    audit = await execution_repo.insert_audit(
        session,
        {
            "mission_id": mission_id,
            "action": "advance",
            "target_type": "mission",
            "occurred_at": now,
            "target_id": str(mission_id),
            "before_json": before,
            "after_json": after,
            "request_id": request_id,
        },
    )

    await session.commit()
    await session.refresh(mission)
    ev_out = EventLogOut.model_validate(
        {
            "id": ev.id,
            "mission_id": ev.mission_id,
            "seq": ev.seq,
            "tm": ev.tm,
            "kind": ev.kind,
            "tx": ev.tx,
            "created_at": ev.created_at,
            "version": ev.version,
        }
    )
    return AdvanceResult(
        mission=_mission_dict(mission),
        advanced=True,
        step_no=step_no,
        events=[ev_out.model_dump()],
        audit={
            "id": audit.id,
            "action": audit.action,
            "target_type": audit.target_type,
            "occurred_at": audit.occurred_at,
            "request_id": audit.request_id,
        },
        real=real_payloads,
        task_runtimes=await execution_repo.task_runtime_snapshot(session, mission_id),
    )
