"""D4 · 动态议事业务规则层（Joe 2026-11-15 四项签字后实施，见 ADR §4）。

边界（signoff-d4-dynamic-deliberation-adr.md §6 / §7.1）：

- ② A：只复用 `backend/prompts/*.txt` 的角色指令文本 + `LLMService.invoke(LIVE)`。
  **不 import `agent.agent_factory`**；也不 import `utils.prompt_loader`，因为后者
  在 import 期会经 `utils.logger_handler` 执行 `os.makedirs(logs/)`，属于额外的
  文件系统副作用。人设经 `roles` 注册表的 `resolved_prompt()` 读取（内部仍是
  `backend_dir / 相对路径` 读同一批逐字纯文本，且 import 期不读盘），比 ADR §7.4
  的准备口径更保守，复用的是同一批逐字原文。
- ① A：逐角色 `RunSpec(agent_name=...)` 全部经 `runner.run()` → `guard.check()`
  的**议事专用授权分支**，每位独立 `run_id` / 独立审计；真实出域仍只走
  `LLMService.invoke(LIVE)`，不另起调用链。
- ③ B / `prd.md:170` 豁免：`fixtures.js` / `seed.py` 的 4 条发言 + 1 条共识逐字
  不动；断网 / 失败 / dry_run 一律回落离线基线。动态结果写 `discussion_item`
  的 `sort_order >= 101` 段，与 seed 的 1..4 基线共存、不覆盖。
- 档位 B：不新增表、不装依赖、不起常驻进程；审计只 INSERT；密钥不进本模块。
"""
from __future__ import annotations

import json
import re
import secrets
from datetime import datetime, timezone

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from agent.runtime import guard
from agent.runtime.contracts import (
    AgentRunError,
    Authorization,
    RunSpec,
    SideEffect,
)
from agent.runtime.runner import runner
from app.repositories import audit_repo, mission_repo
from models.audit_log import AuditLog
from models.discussion_item import DiscussionItem
from models.mission_consensus import MissionConsensus

# 一轮生成的终态审计动作；用于推导「是否仍在途」，不新增表 / 不新增状态列。
_TERMINAL_ACTIONS = (
    "deliberation_generated", "deliberation_failed", "deliberation_dry_run",
)

# 前端 registry.js 的 6 位角色（role_code）→ 统一角色资产 id。
# 事实源已收敛到 roles/registry.py；此处只保留 role_code 到角色 id 的映射，
# agent_name 与人设路径由注册表派生（第一梯队 #2 方案 B）。
# researcher 按 ADR §6 ②「最小范围不纳入」（前端 ROLES 仅 6 位）。
from roles import DELIBERATION_RULES as _DELIBERATION_RULES  # noqa: E402
from roles import ROLES as _ROLE_REGISTRY, get_role, role_agent_name  # noqa: E402

_ROLE_CODE_TO_ID: dict[str, str] = {
    spec.role_code: rid
    for rid, spec in _ROLE_REGISTRY.items()
    if spec.role_code
}

# 保持既有结构 {role_code: (agent_name, prompt_path)}，供调用方与测试继续使用。
ROLE_PROMPTS: dict[str, tuple[str, str]] = {
    code: (role_agent_name(rid), _ROLE_REGISTRY[rid].prompt_path)
    for code, rid in _ROLE_CODE_TO_ID.items()
}

# 动态段与 seed 的 1..4 基线隔离；GET 只消费本段，基线零漂移。
DYNAMIC_SORT_BASE = 101
MAX_SPEECH_CHARS = 400
MAX_CONSENSUS_CHARS = 500
_STANCES = ("support", "against", "cond", "close")

# 议事输出规则与主持人提示统一由 roles/ 注册表派生（与原文逐字一致）。
# rules 是全局单一常量（6 位议事专家共用），主持人在 ROLES 内，统一 get_role 查找。
_ROLE_RULES = _DELIBERATION_RULES
_MODERATOR_RULES = get_role("moderator").prompt


def _now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")


def _role_prompt(role: str) -> str:
    """经注册表取人设：spec.prompt 覆盖优先，否则读 prompt_path 文本。

    不再直接读 ROLE_PROMPTS[role][1]（独立评审 P1-2）——这样在 registry 里给
    角色设置 prompt 覆盖即可生效，人设定义真正单一事实源。import 期不读盘。
    """
    rid = _ROLE_CODE_TO_ID[role]
    try:
        return get_role(rid).resolved_prompt()
    except OSError as exc:
        raise AgentRunError(f"角色指令文本不可读: {type(exc).__name__}") from exc


def _context(mission) -> str:
    return (
        f"【本次议题】{mission.topic}\n"
        f"【预算上限】{mission.budget}\n"
        f"【交付周期】{mission.deadline}\n"
        f"【禁止事项】{mission.forbid or '无'}\n"
    )


def _tm(clock: int, offset: int) -> str:
    """由 mission.clock 派生 HH:MM；clamp 到 23:59 以满足表 CHECK。"""
    total = max(0, min(23 * 60 + 59, int(clock or 542) + offset * 3))
    return f"{total // 60:02d}:{total % 60:02d}"


def _clean_text(answer: str, limit: int) -> tuple[str, str]:
    """解析「第一行立场标签 + 正文」；模型不守格式时退化为 cond 并保留全文。"""
    lines = (answer or "").strip().splitlines()
    stance = "cond"
    if lines:
        m = re.match(r"^\s*(support|against|cond|close)\b", lines[0], re.I)
        if m:
            stance = m.group(1).lower()
            lines = lines[1:]
    text = re.sub(r"\s+", " ", " ".join(x.strip() for x in lines if x.strip())).strip()
    text = text.lstrip("#*>-　 ").strip()
    if not text:
        raise AgentRunError("角色发言正文为空")
    return stance, text[:limit]


async def _audit_event(
    session: AsyncSession,
    mission_id: int,
    action: str,
    payload: dict,
    *,
    target_id: str = "",
    actor_ref: str = "",
    request_id: str = "",
) -> int:
    """D4 事件只 INSERT 一行 append-only 审计；不记 prompt 全文 / 密钥。"""
    row = await audit_repo.insert_audit(
        session,
        {
            "mission_id": mission_id,
            "action": action,
            "target_type": "deliberation",
            "target_id": target_id,
            "occurred_at": _now(),
            "before_json": json.dumps({"action": action}, ensure_ascii=False),
            "after_json": json.dumps(payload, ensure_ascii=False),
            "actor_ref": actor_ref,
            "request_id": request_id,
        },
    )
    return row.id


async def authorize(
    session: AsyncSession,
    mission_id: int,
    *,
    roles: list[str],
    actor_ref: str,
    request_id: str,
) -> dict:
    """① A：Stage 01→02 前显式授权一次，产出不可枚举、一次性、有 TTL 的票据。

    票据本身就是 `approval_ref`，落在已有 `audit_log.target_id`；不新增表、
    不建用户体系。B10 的 `X-Agent-Token` 仍适用于通用 agent-runs 端点，
    D4 专用端点以本票据为凭证（仅本机 / 可信网络，见 ADR §7.1 #1）。
    """
    ref = "delib-" + secrets.token_urlsafe(24)
    row = await audit_repo.insert_audit(
        session,
        {
            "mission_id": mission_id,
            "action": "deliberation_authorized",
            "target_type": "deliberation",
            "target_id": ref,
            "occurred_at": _now(),
            "before_json": json.dumps(
                {"scope": "deliberation", "roles": roles}, ensure_ascii=False
            ),
            "after_json": json.dumps(
                {"status": "authorized", "roles": roles, "actor_ref": actor_ref},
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
        "expires_in_s": guard.DELIBERATION_GRANT_TTL_S,
        "roles": roles,
    }


async def revoke(
    session: AsyncSession,
    mission_id: int,
    approval_ref: str,
    *,
    actor_ref: str,
    request_id: str,
    reason: str = "",
) -> dict:
    """授权作废 = 新增一行 `deliberation_revoked`，不改删历史行。"""
    await _audit_event(
        session,
        mission_id,
        "deliberation_revoked",
        {"approval_ref": approval_ref, "reason": reason or "议事授权作废"},
        target_id=approval_ref,
        actor_ref=actor_ref,
        request_id=request_id,
    )
    await session.commit()
    return {"approval_ref": approval_ref, "status": "revoked", "undo": guard.REVOCATION["deliberation"]}


async def _persist(
    session: AsyncSession,
    mission,
    speeches: list[dict],
    consensus_text: str,
) -> None:
    """写已有两张表：动态发言落在 sort_order>=101 段，共识 upsert 单行。"""
    existing = (await session.execute(
        select(DiscussionItem).where(
            DiscussionItem.mission_id == mission.id,
            DiscussionItem.sort_order >= DYNAMIC_SORT_BASE,
        )
    )).scalars().all()
    by_sort = {r.sort_order: r for r in existing}
    for i, sp in enumerate(speeches):
        sort_order = DYNAMIC_SORT_BASE + i
        row = by_sort.get(sort_order)
        if row is None:
            row = DiscussionItem(mission_id=mission.id, sort_order=sort_order, version=1)
            session.add(row)
        row.tm = sp["tm"]
        row.role_code = sp["role"]
        row.stance = sp["stance"]
        row.text = sp["tx"]

    consensus = await session.get(MissionConsensus, mission.id)
    if consensus is None:
        consensus = MissionConsensus(mission_id=mission.id, version=1)
        session.add(consensus)
    consensus.text = consensus_text
    consensus.role_count = len(speeches)
    # 动态模式不做人工共识度评分，0 = 未评估（不编造 86% 之类的指标）。
    consensus.agreement_pct = 0
    consensus.rounds = 1


def _iso_utc(raw: str | None) -> str | None:
    """audit_log.occurred_at 是 UTC 的 'YYYY-MM-DD HH:MM:SS' → 带时区 ISO。"""
    if not raw:
        return None
    try:
        datetime.strptime(raw, "%Y-%m-%d %H:%M:%S")
    except (TypeError, ValueError):
        return None
    return raw.replace(" ", "T") + "Z"


async def _real_times(
    session: AsyncSession, mission_id: int, count: int
) -> tuple[str | None, list[str | None]]:
    """回溯逐角色发言的**真实生成时刻**（UTC ISO），不新增表 / 列。

    `discussion_item.tm` 受 ADR-012 表 CHECK 限制只能存 HH:MM 的模拟时钟，
    无法承载日期；真实时刻改由 `deliberation_generated.run_ids` 关联
    `agent_run_completed.occurred_at` 推导。已生成的历史轮次同样可回溯。
    """
    generated = (await session.execute(
        select(AuditLog).where(
            AuditLog.mission_id == mission_id,
            AuditLog.action == "deliberation_generated",
        ).order_by(AuditLog.id.desc()).limit(1)
    )).scalars().first()
    if generated is None:
        return None, [None] * count
    run_ids = json.loads(generated.after_json or "{}").get("run_ids", [])
    times: list[str | None] = []
    for i in range(count):
        rid = run_ids[i] if i < len(run_ids) else None
        if not rid:
            times.append(None)
            continue
        occurred_at = (await session.execute(
            select(AuditLog.occurred_at).where(
                AuditLog.mission_id == mission_id,
                AuditLog.action == "agent_run_completed",
                AuditLog.target_id == rid,
            ).order_by(AuditLog.id).limit(1)
        )).scalar_one_or_none()
        times.append(_iso_utc(occurred_at))
    return _iso_utc(generated.occurred_at), times


async def _in_flight(session: AsyncSession, mission_id: int) -> tuple[bool, dict | None]:
    """从 append-only 审计行推导「本轮生成是否仍在途」与逐角色进度。

    逐角色真实调用可能持续数分钟；生成期间页面已切到 Stage 02，刷新后必须能
    据此处跟进，而不是只显示离线基线让用户误判「没变化」。不新增表 / 状态列。
    超过票据 TTL 两倍仍无终态行（如进程被中断）视为已结束，避免永久「生成中」。
    """
    started = (await session.execute(
        select(AuditLog).where(
            AuditLog.mission_id == mission_id,
            AuditLog.target_type == "deliberation",
            AuditLog.action == "deliberation_started",
        ).order_by(AuditLog.id.desc()).limit(1)
    )).scalars().first()
    if started is None:
        return False, None
    terminal = (await session.execute(
        select(AuditLog.id).where(
            AuditLog.mission_id == mission_id,
            AuditLog.target_type == "deliberation",
            AuditLog.target_id == started.target_id,
            AuditLog.action.in_(_TERMINAL_ACTIONS),
        ).limit(1)
    )).first()
    if terminal is not None:
        return False, None
    try:
        born = datetime.strptime(
            started.occurred_at, "%Y-%m-%d %H:%M:%S"
        ).replace(tzinfo=timezone.utc)
        stale = (datetime.now(timezone.utc) - born).total_seconds() > guard.DELIBERATION_GRANT_TTL_S * 2
    except (TypeError, ValueError):
        stale = True
    if stale:
        return False, None
    expected = json.loads(started.after_json or "{}").get("expected_runs", 0)
    done = (await session.execute(
        select(func.count(AuditLog.id)).where(
            AuditLog.mission_id == mission_id,
            AuditLog.action == "agent_run_completed",
            AuditLog.request_id == started.request_id,
        )
    )).scalar_one()
    return True, {"done": int(done), "total": int(expected)}


async def read(session: AsyncSession, mission_id: int) -> dict:
    """供前端 `getDeliberation(id)` 读取；无动态段时明确返回 fixture 回落。"""
    in_progress, progress = await _in_flight(session, mission_id)
    base = {
        "source": "fixture", "discussion": [], "consensus": None,
        "in_progress": in_progress, "progress": progress, "generated_at": None,
    }
    consensus = await session.get(MissionConsensus, mission_id)
    if consensus is None or not consensus.role_count:
        return base
    rows = (await session.execute(
        select(DiscussionItem)
        .where(
            DiscussionItem.mission_id == mission_id,
            DiscussionItem.sort_order >= DYNAMIC_SORT_BASE,
        )
        .order_by(DiscussionItem.sort_order)
        .limit(consensus.role_count)
    )).scalars().all()
    if not rows:
        return base
    generated_at, times = await _real_times(session, mission_id, len(rows))
    return {
        **base,
        "source": "dynamic",
        "generated_at": generated_at,
        "discussion": [
            {
                # tm 是库内 HH:MM 字段（受表 CHECK 约束，仅为模拟时钟）；
                # 真实生成时刻由 at 承载，前端动态模式只用 at 渲染。
                "tm": r.tm,
                "at": times[i],
                "role": r.role_code,
                "stance": r.stance,
                "tx": r.text,
            }
            for i, r in enumerate(rows)
        ],
        "consensus": {
            "tx": consensus.text,
            "meta": {
                "roles": consensus.role_count,
                "degree": "未评估" if consensus.agreement_pct == 0 else f"{consensus.agreement_pct}%",
                "rounds": consensus.rounds,
            },
        },
    }


async def run(
    session: AsyncSession,
    mission_id: int,
    *,
    roles: list[str],
    approval_ref: str,
    mode: str,
    actor_ref: str,
    request_id: str,
) -> dict:
    """逐角色真实调用 → 收敛共识 → 写库；任一环节失败即不写库、回落 fixtures。"""
    mission = await mission_repo.get(session, mission_id)
    if mission is None:
        raise AgentRunError("议题不存在")
    known = [r for r in dict.fromkeys(roles) if r in ROLE_PROMPTS]
    if not known:
        raise AgentRunError("未提供可映射的专家角色")
    if not approval_ref:
        raise AgentRunError("缺少议事专用授权引用")

    auth = Authorization(
        actor_ref=actor_ref,
        approval_ref=approval_ref,
        scopes=frozenset({SideEffect.DELIBERATION.value, SideEffect.LLM.value}),
    )
    # 逐角色真实调用可能持续数分钟：先登记「在途」，让刷新后的页面能跟进进度，
    # 而不是只显示离线基线。终态由 generated / failed / dry_run 行闭环。
    await _audit_event(
        session, mission_id, "deliberation_started",
        {"approval_ref": approval_ref, "expected_runs": len(known) + 1},
        target_id=approval_ref, actor_ref=actor_ref, request_id=request_id,
    )
    await session.commit()
    context = _context(mission)
    runs: list[dict] = []
    speeches: list[dict] = []

    async def _call(agent_name: str, prompt: str) -> tuple[str, str]:
        spec = RunSpec(
            mission_id=mission_id,
            prompt=prompt,
            agent_name=agent_name,
            mode=mode,
            authorization=auth,
            request_id=request_id,
        )
        outcome = await runner.run(session, spec)
        runs.append({
            "agent_name": spec.agent_name,
            "run_id": spec.run_id,
            "status": outcome.status,
        })
        if outcome.status != "completed":
            return outcome.status, outcome.reason
        return outcome.status, outcome.answer or ""

    for i, role in enumerate(known):
        agent_name, _ = ROLE_PROMPTS[role]
        prompt = (
            f"{_role_prompt(role)}\n\n{context}\n"
            f"【你的角色代码】{role}\n{_ROLE_RULES}"
        )
        status, answer = await _call(agent_name, prompt)
        if status != "completed":
            await _audit_event(
                session, mission_id, "deliberation_failed",
                {"role": role, "run_id": runs[-1]["run_id"], "reason": answer,
                 "note": "结果不采信，不写业务表，前端回落离线基线"},
                target_id=approval_ref, actor_ref=actor_ref, request_id=request_id,
            )
            await session.commit()
            return {"source": "failed", "reason": answer, "runs": runs, "roles": known}
        try:
            stance, tx = _clean_text(answer, MAX_SPEECH_CHARS)
        except AgentRunError as exc:
            await _audit_event(
                session, mission_id, "deliberation_failed",
                {"role": role, "reason": str(exc)},
                target_id=approval_ref, actor_ref=actor_ref, request_id=request_id,
            )
            await session.commit()
            return {"source": "failed", "reason": str(exc), "runs": runs, "roles": known}
        speeches.append({
            "tm": _tm(mission.clock, i),
            "role": role,
            "stance": stance,
            "tx": tx,
        })

    digest = "\n".join(f"- {s['role']}（{s['stance']}）：{s['tx']}" for s in speeches)
    status, consensus_answer = await _call(
        "moderator", f"{_MODERATOR_RULES}\n\n{context}\n【逐角色发言】\n{digest}"
    )
    if status != "completed":
        await _audit_event(
            session, mission_id, "deliberation_failed",
            {"phase": "consensus", "run_id": runs[-1]["run_id"], "reason": consensus_answer},
            target_id=approval_ref, actor_ref=actor_ref, request_id=request_id,
        )
        await session.commit()
        return {"source": "failed", "reason": consensus_answer, "runs": runs, "roles": known}
    try:
        _, consensus_text = _clean_text(consensus_answer, MAX_CONSENSUS_CHARS)
    except AgentRunError as exc:
        await _audit_event(
            session, mission_id, "deliberation_failed",
            {"phase": "consensus", "reason": str(exc)},
            target_id=approval_ref, actor_ref=actor_ref, request_id=request_id,
        )
        await session.commit()
        return {"source": "failed", "reason": str(exc), "runs": runs, "roles": known}

    # dry_run 不写业务表：③ B 明确 dry_run 回落离线基线，不污染事实源。
    if mode != "live":
        await _audit_event(
            session, mission_id, "deliberation_dry_run",
            {"runs": len(runs), "note": "未发起真实外部调用，未写业务表"},
            target_id=approval_ref, actor_ref=actor_ref, request_id=request_id,
        )
        await session.commit()
        return {"source": "dry_run", "runs": runs, "roles": known}

    await _persist(session, mission, speeches, consensus_text)
    await _audit_event(
        session, mission_id, "deliberation_generated",
        {"roles": known, "run_ids": [r["run_id"] for r in runs],
         "speech_chars": [len(s["tx"]) for s in speeches],
         "consensus_chars": len(consensus_text),
         "note": "写已有 discussion_item / mission_consensus，不新增表"},
        target_id=approval_ref, actor_ref=actor_ref, request_id=request_id,
    )
    # 票据一次性：整轮结束后追加 consumed 行，guard 后续将拒绝复用。
    await _audit_event(
        session, mission_id, "deliberation_consumed",
        {"approval_ref": approval_ref, "runs": len(runs)},
        target_id=approval_ref, actor_ref=actor_ref, request_id=request_id,
    )
    await session.commit()
    out = await read(session, mission_id)
    out["runs"] = runs
    out["roles"] = known
    return out
