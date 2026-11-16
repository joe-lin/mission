"""B10 · 真实副作用闸门：授权校验 / 审计 / 结果作废（可撤销路径）。

依据 `signoff-b10-sideeffects-adr.md` §3 四条铁律：
1. 禁物理删除历史行 —— 本模块只 INSERT audit_log，作废也是新增一行；
2. 禁明文密钥 —— 审计 payload 只取 `RunOutcome.audit_summary()`，无 key、无 prompt 全文；
3. 可追溯 —— 每条审计带 `request_id` / `actor_ref` / before / after；
4. 授权不连带 —— `gate_done=1` 只是发布类已过 Gate 2 的**基线闸门**，
   不构成 LLM 推理（外部 API 调用）的授权，后者必须显式给 `scope='llm'`。

不新增表：授权决策复用 B09 的 `gate_approval`，审计复用 `audit_log`。
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

import settings as app_settings
from agent.runtime.contracts import (
    AgentRunError,
    RunOutcome,
    RunSpec,
    RunStatus,
    SideEffect,
)
from app.repositories import audit_repo, execution_repo, mission_repo
from models.audit_log import AuditLog
from models.gate_approval import GateApproval

# 外部推理无法物理撤销，按 10.2 给「结果作废 + 重跑」+ escalated 兜底。
REVOCATION = {
    "llm": (
        "调用结果作废（新增 agent_run_invalidated 审计行，不改历史行）+ 以新 run_id 重跑；"
        "外部推理本身不可物理撤销，失败/超时按 retryable 三级处置，必要时 escalated 兜底"
    ),
    "publish": "B10 未接线发布类副作用",
    "notify": "B10 未接线通知类副作用",
    "deliberation": (
        "D4 议事授权作废 = 新增 deliberation_revoked 审计行（不改历史行）；"
        "已生成发言不物理删除，前端回落离线基线后需重新授权再跑一轮"
    ),
    "execution": (
        "D4 执行授权作废 = 新增 execution_revoked 审计行（不改历史行）；"
        "已产出的 draft 不物理删除，前端回落离线基线后需重新授权再跑一轮"
    ),
}

# D4 · ① A：议事专用授权票据有效期。票据本身是 secrets.token_urlsafe 随机串
# （不可枚举），且一轮议事结束后追加 consumed 行，故不可复用。
DELIBERATION_GRANT_TTL_S = 600
# D4 执行专用授权票据有效期（与议事同源设计：一次性、有 TTL、不新增表）。
#
# TTL 需覆盖**整轮执行**的耗时：5 步编排的 Step 4 会把计划书逐个任务真实派发，
# 14 个子任务串行（每任务一次真实 LLM 调用，实测 30–60s）合计 10–17 分钟。
# 原 600s 会让后半程子任务全部撞 `execution_not_expired`（实测 T1–T6 成功、
# T7 起批量失败）。「一票一轮」的约束由 consumed 行保证（整轮结束才写），
# TTL 只是「签了不用的票会自然失效」的保护，放宽到 1 小时不改变该语义。
EXECUTION_GRANT_TTL_S = 3600


async def _grant_check(
    session: AsyncSession, mission_id: int, ref: str,
    target_type: str, action: str, ttl_s: int = DELIBERATION_GRANT_TTL_S,
) -> dict[str, bool]:
    """在**同一个 guard.check 内**校验专用授权，而不是另起旁路。

    授权行 / 消费行 / 作废行全部落在已有 `audit_log`（append-only，只 INSERT）。
    `target_type` 区分 deliberation / execution；`action` 为对应的 *_authorized。
    B10 其余硬约束（总闸、actor_ref、scope=llm、publish/notify 拒绝）仍然生效。
    """
    out = {"exists": False, "unused": False, "not_revoked": False, "not_expired": False}
    if not ref:
        return out
    rows = (await session.execute(
        select(AuditLog).where(
            AuditLog.mission_id == mission_id,
            AuditLog.target_type == target_type,
            AuditLog.target_id == ref,
        ).order_by(AuditLog.id)
    )).scalars().all()
    grants = [r for r in rows if r.action == action]
    actions = {r.action for r in rows}
    out["exists"] = bool(grants)
    out["unused"] = f"{target_type}_consumed" not in actions
    out["not_revoked"] = f"{target_type}_revoked" not in actions
    if grants:
        try:
            born = datetime.strptime(
                grants[-1].occurred_at, "%Y-%m-%d %H:%M:%S"
            ).replace(tzinfo=timezone.utc)
            out["not_expired"] = (
                datetime.now(timezone.utc) - born
            ).total_seconds() <= ttl_s
        except (TypeError, ValueError):
            out["not_expired"] = False
    return out


def _now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")


def _approval_id(ref: str) -> int | None:
    """把授权引用解析为 gate_approval.id；兼容 '12' 与 'gate-approval-12'。

    待拍板子决策 ③（`A-PLAN.md:839`）落地前的默认保守实现：引用必须能指向
    一条真实决策行，不接受任意自报字符串。
    """
    raw = (ref or "").strip()
    if raw.isdigit():
        return int(raw)
    prefix = "gate-approval-"
    tail = raw[len(prefix):] if raw.startswith(prefix) else ""
    return int(tail) if tail.isdigit() else None


@dataclass
class GuardVerdict:
    allowed: bool
    reason: str = ""
    checks: list[dict] = field(default_factory=list)

    def to_dict(self) -> dict:
        return {"allowed": self.allowed, "reason": self.reason, "checks": self.checks}


async def check(session: AsyncSession, spec: RunSpec) -> GuardVerdict:
    """真实副作用执行前的唯一闸门；dry_run 放行但仍在 run() 里写审计。"""
    checks: list[dict] = []

    def ck(name: str, ok: bool, note: str) -> None:
        checks.append({"name": name, "ok": bool(ok), "note": note})

    if not spec.is_live:
        ck("mode", True, "dry_run 不产生任何真实外部调用")
        return GuardVerdict(True, "", checks)

    auth = spec.authorization
    # D4 · ① A（Joe 2026-11-15 签字）：Stage 02 议事发生在 Gate 2（Stage 04）之前，
    # 此时 gate_done=0 且无任何 gate_approval 行，B10 的三项 Gate 2 基线不成立。
    # 这里仍是唯一闸门 guard.check()，只在本函数内为「议事专用授权」开一条
    # 合法替代分支：不另起旁路、不削弱 scope=llm 显式授权、不削弱 ③ A 的
    # 强制绑定（原分支一字未改），也不放开 publish / notify。
    deliberation = bool(auth and auth.allows(SideEffect.DELIBERATION))
    execution = bool(auth and auth.allows(SideEffect.EXECUTION))
    ck("live_total_switch", app_settings.agent_live_enabled,
       "AGENT_LIVE_ENABLED 服务端总闸未打开（F04 可用性测试 + B10 ADR 放行前置）")
    ck("authorization_present", auth is not None, "live 必须携带逐项显式授权")
    ck("actor_ref", bool(auth and auth.actor_ref), "会话级匿名标识必填")
    ck("approval_ref", bool(auth and auth.approval_ref), "授权记录引用必填，不新增表")
    ck("scope_llm_explicit", bool(auth and auth.allows(SideEffect.LLM)),
       "LLM 外部调用须单独授权，不继承 Gate 2 发布授权")
    if deliberation:
        ck("scope_deliberation_explicit", True,
           "D4 议事专用 scope 逐项显式给出；仍须同时显式给 llm")
    elif execution:
        ck("scope_execution_explicit", True,
           "D4 执行专用 scope 逐项显式给出；仍须同时显式给 llm")

    mission = await mission_repo.get(session, spec.mission_id)
    ck("mission_exists", mission is not None, "议题必须存在")

    if deliberation:
        grant = await _grant_check(
            session, spec.mission_id, auth.approval_ref if auth else "",
            "deliberation", "deliberation_authorized", DELIBERATION_GRANT_TTL_S,
        )
        ck("deliberation_authorization_bound", grant["exists"],
           "授权引用须指向本议题的 deliberation_authorized 审计行（不新增表）")
        ck("deliberation_authorization_unused", grant["unused"],
           "一张议事授权票据只可用于一轮议事（consumed 行追加后失效）")
        ck("deliberation_not_revoked", grant["not_revoked"],
           "议事授权被 revoked 后须重新授权")
        ck("deliberation_not_expired", grant["not_expired"],
           f"议事授权票据超过 {DELIBERATION_GRANT_TTL_S}s 有效期")
    elif execution:
        grant = await _grant_check(
            session, spec.mission_id, auth.approval_ref if auth else "",
            "execution", "execution_authorized", EXECUTION_GRANT_TTL_S,
        )
        ck("execution_authorization_bound", grant["exists"],
           "授权引用须指向本议题的 execution_authorized 审计行（不新增表）")
        ck("execution_authorization_unused", grant["unused"],
           "一张执行授权票据只可用于一轮执行（consumed 行追加后失效）")
        ck("execution_not_revoked", grant["not_revoked"],
           "执行授权被 revoked 后须重新授权")
        ck("execution_not_expired", grant["not_expired"],
           f"执行授权票据超过 {EXECUTION_GRANT_TTL_S}s 有效期")
    else:
        ck("gate_done", bool(mission and mission.gate_done == 1),
           "Gate 2 基线闸门：gate_done=1（发布类授权已闭环）")

        last = (await session.execute(
            select(GateApproval)
            .where(GateApproval.mission_id == spec.mission_id)
            .order_by(GateApproval.id.desc())
            .limit(1)
        )).scalars().first()
        ck("latest_decision_approved", bool(last and last.decision == "approved"),
           "最近一条 gate_approval 决策须为 approved（撤销后须重新授权）")

        # ③ A（Joe 2026-11-15 签字）：授权引用必须绑定「本议题最近一条 approved
        # 决策行」，既防请求体自报伪造，也防撤销后拿旧的 approved 行复用。
        # 强制校验、不可配置关闭（原先的 agent_require_bound_approval 开关已移除）。
        ref_id = _approval_id(auth.approval_ref) if auth else None
        bound = None
        if ref_id is not None:
            bound = (await session.execute(
                select(GateApproval).where(
                    GateApproval.id == ref_id,
                    GateApproval.mission_id == spec.mission_id,
                    GateApproval.decision == "approved",
                )
            )).scalars().first()
        ck("approval_ref_bound",
           bool(bound is not None and last is not None and bound.id == last.id),
           "授权引用须绑定本议题最近一条 approved 决策行（防自报伪造 / 撤销后复用）")

    ext_pi = await execution_repo.get_external_plan_item(session, spec.mission_id)
    if ext_pi is not None:
        ext_tr = await execution_repo.get_task_runtime(
            session, spec.mission_id, ext_pi.id
        )
        ck("external_not_escalated", not (ext_tr and ext_tr.status == "escalated"),
           "external 任务已转人工时不得自动推进")

    # 发布 / 通知尚未接线：显式请求这两类 scope 一律拒绝，防止「先授权再偷偷实现」。
    for effect, label in ((SideEffect.PUBLISH, "publish"), (SideEffect.NOTIFY, "notify")):
        if auth and auth.allows(effect):
            ck(f"{label}_not_wired", False,
               f"{label} 类真实副作用 B10 未接线（待 F04 / 单独 ADR 放行）")

    failed = [c["name"] for c in checks if not c["ok"]]
    # reason 同时给出**校验名**（供程序判读，如 execution_not_expired）与
    # **人话 note**（如「执行授权票据超过 3600s 有效期」）——此前只给校验名，
    # 用户在界面上看到的是裸的校验代码，无法判断该怎么办。
    reason_parts = []
    for c in checks:
        if not c["ok"]:
            note = (c.get("note") or "").strip()
            reason_parts.append(f"{c['name']}: {note}" if note else c["name"])
    return GuardVerdict(not failed, "; ".join(reason_parts), checks)


async def record(
    session: AsyncSession,
    spec: RunSpec,
    outcome: RunOutcome,
    verdict: GuardVerdict,
) -> int:
    """只 INSERT 一条审计；before 记请求元数据（不含 prompt 全文 / 密钥）。"""
    auth = spec.authorization
    before = {
        "run_id": spec.run_id,
        "mode": spec.mode.value,
        "agent_name": spec.agent_name,
        "prompt_chars": len(spec.prompt),
        "approval_ref": auth.approval_ref if auth else "",
        "scopes": sorted(auth.scopes) if auth else [],
        "gate_checks": verdict.checks,
    }
    after = outcome.audit_summary()
    after["endpoint"] = outcome.model
    action = f"agent_run_{outcome.status}"
    row = await audit_repo.insert_audit(
        session,
        {
            "mission_id": spec.mission_id,
            "action": action,
            "target_type": "agent_run",
            "occurred_at": _now(),
            "target_id": spec.run_id,
            "before_json": json.dumps(before, ensure_ascii=False),
            "after_json": json.dumps(after, ensure_ascii=False),
            "actor_ref": auth.actor_ref if auth else "",
            "request_id": spec.request_id,
        },
    )
    return row.id


async def record_escalation(
    session: AsyncSession, spec: RunSpec, outcome: RunOutcome
) -> int | None:
    """live 失败 / 超时的 escalated 兜底：只新增一条 append-only 审计行。

    依据 10.2「不可撤销项须 escalated 兜底」。刻意不改 task_runtime.status
    （B08 的推进语义不归 B10 改），只把「需人工介入」登记为可追溯事实。
    """
    if not spec.is_live or outcome.status != RunStatus.FAILED.value:
        return None
    payload = {
        "run_id": spec.run_id,
        "status": "escalated",
        "trigger": outcome.status,
        "reason": outcome.reason,
        "retryable": "10.2 三级处置（重试 / 作废重跑 / 转人工）",
        "undo": REVOCATION["llm"],
        "note": "外部推理可能已出域；后台线程不可强制终止，结果不采信、不写业务状态",
        "request_id": spec.request_id,
    }
    row = await audit_repo.insert_audit(
        session,
        {
            "mission_id": spec.mission_id,
            "action": "agent_run_escalated",
            "target_type": "agent_run",
            "occurred_at": _now(),
            "target_id": spec.run_id,
            "before_json": json.dumps({"run_id": spec.run_id}, ensure_ascii=False),
            "after_json": json.dumps(payload, ensure_ascii=False),
            "actor_ref": spec.authorization.actor_ref if spec.authorization else "",
            "request_id": spec.request_id,
        },
    )
    return row.id


async def invalidate(
    session: AsyncSession,
    mission_id: int,
    run_id: str,
    *,
    actor_ref: str = "",
    request_id: str = "",
    reason: str = "",
    revoke_gate: bool = False,
) -> dict:
    """「调用结果作废 + 重跑」路径：新增一行审计，绝不改删历史行。

    `revoke_gate=True` 时联动新增 `decision='revoked'` 决策行（复用 B09 语义）；
    默认 False —— 作废一次运行结果不等于撤销整个议题的发布授权。
    """
    rows = (await session.execute(
        select(AuditLog).where(
            AuditLog.mission_id == mission_id,
            AuditLog.target_type == "agent_run",
            AuditLog.target_id == run_id,
        )
    )).scalars().all()
    actions = {r.action for r in rows}
    if "agent_run_completed" not in actions:
        raise AgentRunError(f"无可作废的已完成运行: {run_id}")
    if "agent_run_invalidated" in actions:
        raise AgentRunError(f"该运行已作废: {run_id}")

    row = await audit_repo.insert_audit(
        session,
        {
            "mission_id": mission_id,
            "action": "agent_run_invalidated",
            "target_type": "agent_run",
            "occurred_at": _now(),
            "target_id": run_id,
            "before_json": json.dumps({"run_id": run_id, "status": "completed"}, ensure_ascii=False),
            "after_json": json.dumps(
                {
                    "run_id": run_id,
                    "status": "voided",
                    "reason": reason or "调用结果作废",
                    "rerun": "以新 run_id 重新提交执行",
                    "undo": REVOCATION["llm"],
                },
                ensure_ascii=False,
            ),
            "actor_ref": actor_ref,
            "request_id": request_id,
        },
    )

    revoked_gate_id = None
    if revoke_gate:
        last = (await session.execute(
            select(GateApproval)
            .where(GateApproval.mission_id == mission_id)
            .order_by(GateApproval.id.desc())
            .limit(1)
        )).scalars().first()
        mission = await mission_repo.get(session, mission_id)
        if mission is not None:
            mission.gate_done = 0
            mission.gate_open = 1
        ga = await audit_repo.insert_gate_approval(
            session,
            {
                "mission_id": mission_id,
                "plan_item_code": last.plan_item_code if last else "",
                "level": last.level if last else "",
                "impact_scope": last.impact_scope if last else "",
                "dod_snapshot": last.dod_snapshot if last else "",
                "dep_state": last.dep_state if last else "",
                "decision": "revoked",
                "decided_at": _now(),
                "actor_ref": actor_ref or "server",
                "reason": reason or "B10 运行结果作废，联动撤销 Gate 2 授权",
            },
        )
        revoked_gate_id = ga.id
        await audit_repo.insert_audit(
            session,
            {
                "mission_id": mission_id,
                "action": "gate_revoked_by_agent_run",
                "target_type": "agent_run",
                "occurred_at": _now(),
                "target_id": run_id,
                "before_json": json.dumps({"run_id": run_id}, ensure_ascii=False),
                "after_json": json.dumps(
                    {"run_id": run_id, "gate_approval_id": ga.id, "decision": "revoked"},
                    ensure_ascii=False,
                ),
                "actor_ref": actor_ref,
                "request_id": request_id,
            },
        )

    await session.commit()
    return {
        "run_id": run_id,
        "status": "voided",
        "audit_id": row.id,
        "revoked_gate_id": revoked_gate_id,
        "undo": REVOCATION["llm"],
        "rerun": "以新 run_id 重新提交执行",
    }
