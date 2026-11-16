"""计划项按议题动态生成（Stage 03 计划契约不再固定 5 项种子）。

背景：新建议题时 mission_repo.ensure_baseline 会复制 B05 的 5 项演示种子
（竞品/合规/原型/埋点/发布），与议题内容无关 —— 只要求「完成竞品调研」的议题
也会拿到 P1–P5 五项产物清单。本服务改为按「议题 + 议事共识」推导计划项。

两条路径：
- live：经 runner.run(RunSpec) → guard.check() 唯一闸门调用 LLM，产出结构化
  计划项；需一次性票据（scope 显式 {deliberation, llm}）。
- dry_run：不出网的规则草拟，按共识文本里的目标/产出句推导任务类型与验收标准，
  作为 LLM 不可用时的降级；仍产出「项数随议题变化」的草稿，而非固定 5 项。

落库不在本服务：生成只返回草稿，真正的 plan_item 写入发生在 Gate 1 确认时
（execution_service.confirm_plan 的 items 参数），用户保留编辑权。

不改表结构、不新增 scope / guard 分支、不新增 .vue。
"""
from __future__ import annotations

import json
import re
from typing import Optional

from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from agent.runtime.contracts import (
    AgentRunError,
    Authorization,
    RunMode,
    RunSpec,
    SideEffect,
)
from agent.runtime.runner import runner
from models.discussion_item import DiscussionItem
from models.mission import Mission
from models.mission_consensus import MissionConsensus

# plan_item 的 CHECK 枚举（models/plan_item.py）—— 生成侧必须落在这些集合内，
# 否则落库会被数据库约束拒绝。
TYPES = ("research", "compliance", "build", "content", "analytics")
LEVELS = ("read", "sandbox", "external")
AGENTS = ("research", "eng", "legal", "content", "data")
FAIL_STRATEGIES = ("重试", "转人工")

# type → 默认 agent / level / fail_strategy（规则降级与 LLM 缺字段时兜底）
_TYPE_DEFAULTS: dict[str, tuple[str, str, str]] = {
    "research": ("research", "read", "重试"),
    "compliance": ("legal", "read", "转人工"),
    "build": ("eng", "sandbox", "重试"),
    "content": ("content", "external", "转人工"),
    "analytics": ("data", "sandbox", "重试"),
}

# 关键词 → type（规则降级用；顺序即优先级）
_TYPE_KEYWORDS: tuple[tuple[str, str], ...] = (
    ("竞品", "research"), ("调研", "research"), ("对比", "research"), ("试用", "research"),
    ("访谈", "research"), ("用户研究", "research"), ("市场", "research"),
    ("合规", "compliance"), ("法务", "compliance"), ("红线", "compliance"),
    ("法规", "compliance"), ("隐私", "compliance"), ("安全审查", "compliance"),
    ("原型", "build"), ("开发", "build"), ("实现", "build"), ("构建", "build"),
    ("冒烟", "build"), ("联调", "build"), ("MVP", "build"),
    ("文案", "content"), ("落地页", "content"), ("发布", "content"), ("宣发", "content"),
    ("埋点", "analytics"), ("指标", "analytics"), ("数据看板", "analytics"),
    ("留存", "analytics"), ("转化", "analytics"), ("增长", "analytics"),
)

# 外部副作用词 → level=external（发布/通知/写外部系统）
_EXTERNAL_HINTS = ("发布", "上线", "推送", "通知", "发版", "投放", "对外发送", "群发")
# 本地产物词 → level=sandbox
_SANDBOX_HINTS = ("原型", "构建", "实现", "冒烟", "看板", "脚本", "埋点方案", "本地")

# 规则降级用的句子修饰词：标题剥时间状语与括注；DoD 优先取产出动词句
_TIME_PREFIX = re.compile(r"^\s*\d+\s*(?:天|周|个月|小时|日)内?\s*")
_PAREN_NOTE = re.compile(r"（[^）]*）|\([^)]*\)")
_DOD_VERB_HINTS = ("产出", "输出", "交付", "形成", "生成", "提交", "汇总")
_DOD_NOUN_HINTS = ("清单", "对比表", "报告", "方案", "文档", "矩阵")

# 序号化 code（用于依赖先后比较；字符串比较会让 P10 < P2）
_CODE_NUM = re.compile(r"^P(\d+)$")


class PlanItemDraft(BaseModel):
    """单个计划项草稿（字段名与 plan_item 列一一对应）。"""

    code: str = ""
    title: str = ""
    type: str = "research"
    deps: list[str] = Field(default_factory=list)
    dod: str = ""
    level: str = "read"
    agent: str = "research"
    fail_strategy: str = "重试"
    is_parallel: int = 1


class PlanDraft(BaseModel):
    tasks: list[PlanItemDraft] = Field(default_factory=list)


_PROMPT = (
    "你是资深项目经理。依据【议题】与【议事共识】把目标拆成可派发的计划契约。\n"
    "严格只输出 JSON：{\"tasks\": [{\"code\": str, \"title\": str, \"type\": str, "
    "\"deps\": [str], \"dod\": str, \"level\": str, \"agent\": str, "
    "\"fail_strategy\": str, \"is_parallel\": 0|1}]}。\n"
    "约束：\n"
    "1. type 只能取 research/compliance/build/content/analytics；"
    "level 只能取 read/sandbox/external；"
    "agent 只能取 research/eng/legal/content/data；"
    "fail_strategy 只能取「重试」或「转人工」。\n"
    "2. code 用 P1、P2… 顺序编号；deps 只能引用本列表中更早出现的 code。\n"
    "3. 任务数量必须由议题与共识决定：共识只谈一件事时只生成一项，"
    "不要机械凑满 5 条，也不要超出共识范围自行扩张。\n"
    "4. title 是具体可执行的交付物名称；dod 是可判定的验收标准（一条，含产出形态）。\n"
    "5. 仅当共识明确要求对外发布/通知时才用 level=external。\n"
)


def _as_json(text: str) -> Optional[dict]:
    """从模型输出里抠 JSON（与 mission_flow._as_json 同策略）。"""
    if not text:
        return None
    fenced = re.search(r"```(?:json)?\s*([\s\S]*?)```", text, re.I)
    if fenced:
        text = fenced.group(1)
    first, last = text.find("{"), text.rfind("}")
    if first == -1 or last <= first:
        return None
    try:
        obj = json.loads(text[first:last + 1])
        return obj if isinstance(obj, dict) else None
    except ValueError:
        return None


def _norm_code(raw: str, index: int) -> str:
    """规范化 code：只允许 P+数字，非法则按序号重编。"""
    m = re.match(r"^\s*[Pp]?(\d+)\s*$", raw or "")
    return f"P{int(m.group(1))}" if m else f"P{index + 1}"


def _norm_draft(d: PlanItemDraft, index: int) -> PlanItemDraft:
    """把一条草稿收敛到 CHECK 枚举内，并修好字段缺失。"""
    t = d.type if d.type in TYPES else "research"
    da, dl, df = _TYPE_DEFAULTS[t]
    level = d.level if d.level in LEVELS else dl
    agent = d.agent if d.agent in AGENTS else da
    fail = d.fail_strategy if d.fail_strategy in FAIL_STRATEGIES else df
    try:
        parallel = 1 if int(d.is_parallel) == 1 else 0
    except (TypeError, ValueError):
        parallel = 0
    return PlanItemDraft(
        code=_norm_code(d.code, index),
        title=(d.title or "未命名任务项").strip()[:120],
        type=t,
        deps=list(d.deps or []),
        dod=(d.dod or "补充验收标准").strip()[:300],
        level=level,
        agent=agent,
        fail_strategy=fail,
        is_parallel=parallel,
    )


def _dedupe(drafts: list[PlanItemDraft]) -> list[PlanItemDraft]:
    """去重 + 重编号 + 修依赖（只保留指向更早存在项的依赖）。"""
    seen: set[str] = set()
    out: list[PlanItemDraft] = []
    for i, d in enumerate(drafts):
        d = _norm_draft(d, i)
        if d.code in seen or not d.title:
            continue
        seen.add(d.code)
        out.append(d)
    # 重编号为 P1..Pn 连续（code 唯一约束），并建立「原 code → 新 code」映射，
    # 供依赖改写使用（依赖必须指向重编号后的 code）。
    remap = {d.code: f"P{i + 1}" for i, d in enumerate(out)}
    for i, d in enumerate(out):
        d.code = f"P{i + 1}"
    idx = {d.code: i for i, d in enumerate(out)}
    for d in out:
        deps: list[str] = []
        for x in d.deps:
            nx = remap.get(x or "")
            if nx is None or nx not in idx:
                continue
            # 只保留指向更早项的依赖（无环、不悬空）
            if idx[nx] < idx[d.code] and nx not in deps:
                deps.append(nx)
        d.deps = deps
    return out


def normalize_drafts(items: list[dict]) -> list[PlanItemDraft]:
    """把任意来源的计划项草稿规范化成合法 plan_item 字段集（单一事实源）。

    生成路径（LLM / 规则）与确认落库路径（前端回传）共用此函数，保证两条路径
    产出的字段都落在 plan_item 的 CHECK 约束内。
    """
    drafts: list[PlanItemDraft] = []
    for i, raw in enumerate(items or []):
        drafts.append(PlanItemDraft(
            code=str(raw.get("code") or ""),
            title=str(raw.get("title") or ""),
            type=str(raw.get("type") or "research"),
            deps=list(raw.get("deps") or []),
            dod=str(raw.get("dod") or ""),
            level=str(raw.get("level") or "read"),
            agent=str(raw.get("agent") or "research"),
            fail_strategy=str(raw.get("fail_strategy") or "重试"),
            is_parallel=raw.get("is_parallel", 1),
        ))
    return _dedupe(drafts)


async def _load_context(session: AsyncSession, mission: Mission) -> tuple[str, str]:
    """取议事共识与发言，拼成生成上下文。"""
    consensus = await session.get(MissionConsensus, mission.id)
    cons_text = (consensus.text or "") if consensus else ""
    speeches = (
        await session.execute(
            select(DiscussionItem)
            .where(DiscussionItem.mission_id == mission.id)
            .order_by(DiscussionItem.sort_order)
        )
    ).scalars().all()
    # 只取动态段（sort_order>=101）—— seed 基线发言是固定演示文本，
    # 真实生成不应被演示内容带偏。
    live = [s for s in speeches if s.sort_order >= 101]
    lines = [f"- {s.role_code}（{s.stance}）：{s.text}" for s in live]
    return cons_text, "\n".join(lines)


def _rule_draft(topic: str, consensus: str, speeches: str) -> list[PlanItemDraft]:
    """规则降级：按共识的目标/产出句推导任务项（不出网）。

    做法：把共识按标点切成句，逐句判类型（关键词命中 type 映射），同一 type 的
    多句合并成一项（一个任务常由「目标句 + 产出句 + 方法句」组成）。
    这样议题只谈一件事时只生成一项，而不是固定 5 项。
    """
    text = consensus or ""
    if not text.strip() and topic:
        text = topic
    if not text.strip():
        return []
    sentences = [s for s in re.split(r"[。；;\n]", text) if s.strip()]
    buckets: dict[str, list[str]] = {}
    order: list[str] = []
    for sent in sentences:
        low = sent.lower()
        hit = None
        for kw, t in _TYPE_KEYWORDS:
            if kw.lower() in low:
                hit = t
                break
        if hit is None:
            continue
        if hit not in buckets:
            buckets[hit] = []
            order.append(hit)
        buckets[hit].append(sent.strip())
    if not order:
        # 共识没有可识别关键词时，退回一项 research（至少让议题有交付物）
        order, buckets = ["research"], {"research": [topic or "完成本议题目标"]}

    drafts: list[PlanItemDraft] = []
    for t in order:
        sents = buckets[t]
        agent, level, fail = _TYPE_DEFAULTS[t]
        joined = " ".join(sents)
        if any(h in joined for h in _EXTERNAL_HINTS):
            level = "external"
        elif any(h in joined for h in _SANDBOX_HINTS):
            level = "sandbox"
        drafts.append(PlanItemDraft(
            code=f"P{len(drafts) + 1}", title=_rule_title(t, sents), type=t,
            deps=[], dod=_rule_dod(sents), level=level, agent=agent,
            fail_strategy=fail, is_parallel=1,
        ))
    return drafts


def _rule_title(t: str, sents: list[str]) -> str:
    """从句子里取一个短标题：剥掉时间状语与括注，只留「动作+对象」。"""
    for s in sents:
        s = s.strip()
        cleaned = _TIME_PREFIX.sub("", s)
        cleaned = _PAREN_NOTE.sub("", cleaned).strip(" 　，,。；;")
        for sep in ("：", ":", "——", "，", ","):
            if sep in cleaned:
                head = cleaned.split(sep)[0].strip()
                if 4 <= len(head) <= 30:
                    return head
        if 4 <= len(cleaned) <= 30:
            return cleaned
    fallback = {
        "research": "竞品与现状调研",
        "compliance": "合规红线核查",
        "build": "实现与冒烟验证",
        "content": "对外文案产出",
        "analytics": "指标与埋点方案",
    }
    return fallback.get(t, "任务项")


def _rule_dod(sents: list[str]) -> str:
    """取「产出/交付」类句子作为 DoD；产出动词优先于名词类（清单/表/报告）。"""
    for hints in (_DOD_VERB_HINTS, _DOD_NOUN_HINTS):
        for s in sents:
            if any(k in s for k in hints):
                return s.strip()[:300]
    return "按共识要求交付可核对的结果"


def _llm_prompt(topic: str, consensus: str, speeches: str,
                budget: str, deadline: str, forbid: str) -> str:
    ctx = (
        f"【议题】{topic}\n"
        f"【预算】{budget}\n"
        f"【交付周期】{deadline}\n"
        f"【禁止事项】{forbid or '无'}\n"
        f"【议事共识】{consensus or '（无）'}\n"
        f"【议事发言】\n{speeches or '（无）'}\n"
    )
    return f"{_PROMPT}\n\n{ctx}"


async def _llm_draft(session: AsyncSession, mission: Mission, *,
                     auth: Authorization, mode: RunMode,
                     consensus: str, speeches: str,
                     request_id: str) -> list[PlanItemDraft]:
    """真实生成：RunSpec → runner.run（内部 guard.check）。"""
    spec = RunSpec(
        mission_id=mission.id,
        prompt=_llm_prompt(mission.topic, consensus, speeches,
                           mission.budget, mission.deadline, mission.forbid or ""),
        agent_name="项目规划师",
        mode=mode,
        authorization=auth,
        request_id=request_id,
    )
    outcome = await runner.run(session, spec)
    if outcome.status != "completed":
        raise AgentRunError(f"计划生成失败：{outcome.reason or outcome.status}")
    obj = _as_json(outcome.answer or "")
    if obj is None:
        raise AgentRunError("计划生成未返回可解析 JSON")
    try:
        plan = PlanDraft.model_validate(obj)
    except Exception as exc:  # pydantic 校验失败 → 规则降级
        raise AgentRunError(f"计划生成结构不合规：{exc}") from exc
    return _dedupe(list(plan.tasks))


async def generate_plan(
    session: AsyncSession, mission_id: int, *,
    mode: str = "dry_run",
    approval_ref: str = "",
    actor_ref: str = "",
    request_id: str = "",
) -> dict:
    """按议题 + 议事共识生成计划项草稿（不落库）。

    返回 {"mission_id", "mode", "source", "tasks": [...]}，source ∈ llm | rule。
    live 需要有效票据（scope {deliberation, llm}），否则由 guard 拦截。
    """
    mission = await session.get(Mission, mission_id)
    if mission is None:
        raise AgentRunError("议题不存在")
    consensus, speeches = await _load_context(session, mission)

    source = "rule"
    drafts: list[PlanItemDraft] = []
    if mode == "live":
        auth = Authorization(
            actor_ref=actor_ref or "plan-generator",
            approval_ref=approval_ref,
            scopes=frozenset({SideEffect.DELIBERATION.value, SideEffect.LLM.value}),
        )
        try:
            drafts = await _llm_draft(
                session, mission, auth=auth, mode=RunMode.LIVE,
                consensus=consensus, speeches=speeches, request_id=request_id,
            )
            source = "llm"
        except AgentRunError:
            # LLM 失败降级到规则草拟（不出网），不让 Stage 03 卡死
            drafts = []
    if not drafts:
        drafts = _dedupe(_rule_draft(mission.topic, consensus, speeches))
        source = "rule"

    return {
        "mission_id": mission_id,
        "mode": mode,
        "source": source,
        "tasks": [
            {
                "code": d.code,
                "title": d.title,
                "type": d.type,
                "deps": d.deps,
                "dod": d.dod,
                "level": d.level,
                "agent": d.agent,
                "fail_strategy": d.fail_strategy,
                "is_parallel": d.is_parallel,
            }
            for d in drafts
        ],
    }
