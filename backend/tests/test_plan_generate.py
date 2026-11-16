"""计划按议题动态生成（Stage 03 计划契约不再固定 5 项种子）。

覆盖：
- plan_service.generate_plan：规则草拟按共识推导任务项，项数随议题变化
  （只谈竞品调研的共识 → 只生成 1 项，而不是固定 5 项）；
- 规范化：type/level/agent/fail_strategy 收敛到 plan_item 的 CHECK 枚举内；
  code 重编号连续、deps 只保留指向更早项的依赖；
- execution_service.confirm_plan(items=...)：按前端确认的最终计划 upsert
  plan_item（新增/更新/删除多余种子项），并按 codes 落 is_on；
- 动态裁剪后推进不空转：只剩 1 项时仍走自适应写入（不回退原剧本）。

自包含临时 SQLite（不污染 mission.db）。
Joe 本机：cd backend && python -m pytest tests/test_plan_generate.py -q
"""
from __future__ import annotations

import os
import tempfile

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine
from sqlalchemy.orm import sessionmaker

from models import Base
from models.discussion_item import DiscussionItem
from models.exec_step import ExecStep
from models.mission import Mission
from models.mission_consensus import MissionConsensus
from models.plan_item import PlanItem
from models.task_runtime import TaskRuntime

from app.services import execution_service, plan_service

_TS = "2026-11-15 00:00:00"

# 只谈竞品调研的共识（真实议题 15 的共识形态）
CONSENSUS_RESEARCH = (
    "3天内完成竞品调研（原14天压缩）：经应用商店、官网等公开渠道人工试用TOP5同类产品"
    "并抽样差评，不爬虫。先定调研要回答的决策——差异化打哪点、哪些功能不做，"
    "明确对比口径与竞品清单；产出结构化对比表，结论标注来源与采集时点。"
)
# 议题只要求竞品调研，但种子有 5 项（竞品/合规/原型/埋点/发布）——超出议题范围
SEED = [
    ("P1", "竞品调研与能力对比矩阵", "research", "read", "research"),
    ("P2", "上线合规红线清单", "compliance", "read", "legal"),
    ("P3", "MVP 原型构建与冒烟验证", "build", "sandbox", "eng"),
    ("P4", "转化与留存埋点方案", "analytics", "sandbox", "data"),
    ("P5", "落地页文案与发布", "content", "external", "content"),
]
EXEC_TEXT = [
    (1, "info", "路由任务", None), (2, "ok", "研究返回", None),
    (3, "warn", "工程阻塞", None), (4, "info", "重试", None),
    (5, "ok", "合规产出", None), (6, "gate", "请求授权", "Gate 2"),
    (7, "ok", "收尾", None), (8, "info", "汇总", None),
]


def _mk_db():
    fd, path = tempfile.mkstemp(suffix=".db")
    os.close(fd)
    engine = create_async_engine(f"sqlite+aiosqlite:///{path}")
    return engine, path


def _mk_session(engine):
    return sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)


async def _seed(session: AsyncSession, mid: int, *,
                consensus: str = CONSENSUS_RESEARCH,
                with_seed: bool = True) -> None:
    session.add(Mission(
        id=mid, topic="为「AI 梦想本」做上线前准备：完成竞品调研",
        budget="¥1,000", deadline="14 天", forbid="不做爬虫比价",
        roles_json='["pm"]', stage=3, max_stage=5, clock=542, exec_step=0, seq=0,
        gate_open=0, gate_done=0, gate_manual=0, verified=0, auto=0,
        auto_running=0, auto_paused_by_gate=0, auto_steps=0,
        created_at=_TS, updated_at=_TS,
    ))
    if with_seed:
        for i, (code, title, ty, lv, ag) in enumerate(SEED):
            session.add(PlanItem(
                mission_id=mid, seq=i + 1, code=code, title=title, type=ty,
                deps_json="[]", dod="dod", level=lv, agent=ag,
                is_parallel=1, is_on=1, fail_strategy="重试",
            ))
    session.add(MissionConsensus(
        mission_id=mid, text=consensus, role_count=2, agreement_pct=0, rounds=1,
        version=1,
    ))
    session.add(DiscussionItem(
        mission_id=mid, tm="09:09", role_code="pm", stance="cond",
        text="竞品调研不需要 14 天，压缩到 3 天足够。", sort_order=101,
    ))
    for no, k, lt, g in EXEC_TEXT:
        session.add(ExecStep(
            mission_id=mid, step_no=no, kind=k, log_text=lt, gate=g,
            upd_json=None, alt_kind=None, alt_log_text=None,
        ))
    await session.commit()


# —— plan_service.generate_plan ——

@pytest.mark.asyncio
async def test_generate_plan_rule_only_one_task_for_single_purpose_consensus():
    """只谈竞品调研的共识 → 只生成 1 项（不再固定 5 项种子）。"""
    engine, path = _mk_db()
    try:
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
        async with _mk_session(engine)() as session:
            await _seed(session, 1)
            out = await plan_service.generate_plan(session, 1, mode="dry_run")
            assert out["source"] == "rule"
            assert len(out["tasks"]) == 1, out["tasks"]
            t = out["tasks"][0]
            assert t["code"] == "P1"
            assert t["type"] == "research"
            assert t["agent"] == "research"
            assert t["level"] == "read"
            assert "竞品调研" in t["title"]
            assert "对比表" in t["dod"]
    finally:
        await engine.dispose()
        os.unlink(path)


@pytest.mark.asyncio
async def test_generate_plan_never_exceeds_consensus_scope():
    """生成项数不得超过共识涉及的任务类型（不会凭空长出合规/原型/埋点/发布）。"""
    engine, path = _mk_db()
    try:
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
        async with _mk_session(engine)() as session:
            await _seed(session, 1)
            out = await plan_service.generate_plan(session, 1, mode="dry_run")
            types = {t["type"] for t in out["tasks"]}
            assert types <= {"research"}, types
    finally:
        await engine.dispose()
        os.unlink(path)


def test_normalize_drafts_converges_to_check_enums():
    """非法枚举值必须收敛到 plan_item 的 CHECK 约束内（否则落库被数据库拒绝）。"""
    drafts = plan_service.normalize_drafts([
        {"code": "P1", "title": "A", "type": "非法类型", "level": "越权",
         "agent": "外星", "fail_strategy": "随便", "is_parallel": 1},
        {"code": "P2", "title": "B", "type": "build", "level": "sandbox",
         "agent": "eng", "fail_strategy": "重试", "is_parallel": 0},
    ])
    assert drafts[0].type in plan_service.TYPES
    assert drafts[0].level in plan_service.LEVELS
    assert drafts[0].agent in plan_service.AGENTS
    assert drafts[0].fail_strategy in plan_service.FAIL_STRATEGIES
    assert drafts[1].type == "build"


def test_normalize_drafts_renumbers_and_prunes_deps():
    """code 重编号为连续 P1..Pn；deps 只保留指向更早项的依赖（无环、不悬空）。"""
    drafts = plan_service.normalize_drafts([
        {"code": "P7", "title": "先做", "deps": ["P9"], "type": "research"},
        {"code": "P3", "title": "后做", "deps": ["P7", "P1"], "type": "build"},
    ])
    assert [d.code for d in drafts] == ["P1", "P2"]
    assert drafts[0].deps == []
    assert drafts[1].deps == ["P1"]


# —— execution_service.confirm_plan(items=...) ——

@pytest.mark.asyncio
async def test_confirm_with_items_replaces_seed_plan():
    """confirm 传 items → plan_item 被替换为用户确认的计划（删除多余种子项）。"""
    engine, path = _mk_db()
    try:
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
        async with _mk_session(engine)() as session:
            await _seed(session, 1)
            items = [{
                "code": "P1", "title": "完成竞品调研", "type": "research",
                "deps": [], "dod": "产出结构化对比表，结论标注来源与采集时点",
                "level": "read", "agent": "research", "fail_strategy": "重试",
                "is_parallel": 1,
            }]
            out = await execution_service.confirm_plan(
                session, 1, codes=["P1"], items=items,
            )
            assert out.confirmed == ["P1"]
            rows = (await session.execute(
                select(PlanItem).where(PlanItem.mission_id == 1)
            )).scalars().all()
            assert len(rows) == 1, [r.code for r in rows]
            assert rows[0].title == "完成竞品调研"
            assert rows[0].dod.startswith("产出结构化对比表")
            assert rows[0].is_on == 1
            trs = (await session.execute(
                select(TaskRuntime).where(TaskRuntime.mission_id == 1)
            )).scalars().all()
            assert len(trs) == 1
    finally:
        await engine.dispose()
        os.unlink(path)


@pytest.mark.asyncio
async def test_confirm_with_items_marks_unchecked_as_off():
    """items 含未勾选项 → 落库 is_on=0（后端从此知道真实产物范围）。"""
    engine, path = _mk_db()
    try:
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
        async with _mk_session(engine)() as session:
            await _seed(session, 1)
            items = [
                {"code": "P1", "title": "调研", "type": "research", "deps": [],
                 "dod": "d1", "level": "read", "agent": "research",
                 "fail_strategy": "重试", "is_parallel": 1},
                {"code": "P2", "title": "合规", "type": "compliance", "deps": [],
                 "dod": "d2", "level": "read", "agent": "legal",
                 "fail_strategy": "转人工", "is_parallel": 1},
            ]
            out = await execution_service.confirm_plan(
                session, 1, codes=["P1"], items=items,
            )
            assert out.confirmed == ["P1"]
            rows = {r.code: r for r in (await session.execute(
                select(PlanItem).where(PlanItem.mission_id == 1)
            )).scalars().all()}
            assert set(rows) == {"P1", "P2"}
            assert rows["P1"].is_on == 1
            assert rows["P2"].is_on == 0
    finally:
        await engine.dispose()
        os.unlink(path)


@pytest.mark.asyncio
async def test_confirm_without_items_keeps_legacy_behaviour():
    """不传 items → 旧行为不变（只按 codes 建 runtime，不动 plan_item）。"""
    engine, path = _mk_db()
    try:
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
        async with _mk_session(engine)() as session:
            await _seed(session, 1)
            out = await execution_service.confirm_plan(
                session, 1, codes=["P1", "P2"],
            )
            assert out.confirmed == ["P1", "P2"]
            assert out.plan_items == []
            rows = (await session.execute(
                select(PlanItem).where(PlanItem.mission_id == 1)
            )).scalars().all()
            assert len(rows) == 5  # 种子未被改动
            assert all(r.is_on == 1 for r in rows)
    finally:
        await engine.dispose()
        os.unlink(path)


@pytest.mark.asyncio
async def test_advance_after_dynamic_trim_still_progresses():
    """动态裁剪到只剩 1 项后推进不空转：仍走自适应写入（不回退原剧本）。"""
    engine, path = _mk_db()
    try:
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
        async with _mk_session(engine)() as session:
            await _seed(session, 1)
            m = (await session.execute(
                select(Mission).where(Mission.id == 1)
            )).scalars().first()
            m.stage = 4
            await session.commit()
            items = [{
                "code": "P1", "title": "完成竞品调研", "type": "research",
                "deps": [], "dod": "产出结构化对比表", "level": "read",
                "agent": "research", "fail_strategy": "重试", "is_parallel": 1,
            }]
            await execution_service.confirm_plan(session, 1, codes=["P1"], items=items)
            out = await execution_service.advance(session, 1)
            assert out.advanced is True
            codes = {t["code"] for t in out.task_runtimes}
            assert codes == {"P1"}
            p1 = next(t for t in out.task_runtimes if t["code"] == "P1")
            assert p1["status"] == "running" and p1["progress"] == 12
    finally:
        await engine.dispose()
        os.unlink(path)


@pytest.mark.asyncio
async def test_advance_after_dynamic_trim_progress_is_monotonic():
    """关键守护：裁剪后连续推进，进度必须单调不倒退。

    逐步判定会让 step2 走原剧本（done100）而其余步走自适应（running45），
    出现「完成又倒退」的诡异状态；判定必须是议题级一致。
    """
    engine, path = _mk_db()
    try:
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
        async with _mk_session(engine)() as session:
            await _seed(session, 1)
            m = (await session.execute(
                select(Mission).where(Mission.id == 1)
            )).scalars().first()
            m.stage = 4
            await session.commit()
            items = [{
                "code": "P1", "title": "完成竞品调研", "type": "research",
                "deps": [], "dod": "产出结构化对比表", "level": "read",
                "agent": "research", "fail_strategy": "重试", "is_parallel": 1,
            }]
            await execution_service.confirm_plan(session, 1, codes=["P1"], items=items)
            seen = []
            for _ in range(5):
                out = await execution_service.advance(session, 1)
                if not out.advanced:
                    break
                p1 = next(t for t in out.task_runtimes if t["code"] == "P1")
                seen.append(p1["progress"])
            assert seen == [12, 28, 45, 60, 75], seen
            assert seen == sorted(seen)
    finally:
        await engine.dispose()
        os.unlink(path)
