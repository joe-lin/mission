"""Mission Control · 5 步 Agent 编排契约测试（dry_run，不联网、不真实出域）。

覆盖：
- dry_run 5 步串通、步骤间 state 串联（step5 context 含前序产物）；
- 产物只写 audit_log（8 行 append-only：含真反馈 verdict）、不新增表、不碰 plan_item/task_runtime；
- Step 4 真派发：拓扑分层、逐任务 runner.run、结构化明细；Step 5 验收注入前序产物；
- 真反馈：验收事件写 event_log，PASS+无阻塞才置 mission.verified；
- read() 从审计复原最近一轮（含多轮只取最后一轮）；
- 失败路径（票据为空 / 议题不存在 / live 缺执行票据）返回明确错误；
- HTTP 端点 POST/GET 与非法 mode 422、execution_approval_ref 透传。

Joe 本机：cd backend && python -m pytest tests/test_mission_flow.py -q
"""
from __future__ import annotations

import asyncio
import json
import os
import tempfile

import pytest
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine
from sqlalchemy.orm import sessionmaker

from models import Base
from models.audit_log import AuditLog
from models.event_log import EventLog
from models.mission import Mission
from models.plan_item import PlanItem
from models.task_runtime import TaskRuntime

from agent.runtime import mission_flow
from agent.runtime.contracts import (
    AgentRunError, Authorization, RunMode, SideEffect,
)

_TS = "2026-11-16 00:00:00"


def _mk_db():
    fd, path = tempfile.mkstemp(suffix=".db")
    os.close(fd)
    return create_async_engine(f"sqlite+aiosqlite:///{path}"), path


async def _seed(session: AsyncSession, mid: int = 1) -> None:
    session.add(Mission(
        id=mid, topic="AI 选品助手", budget="¥20,000", deadline="14 天",
        forbid=None, roles_json="[]", stage=1, max_stage=1, clock=542,
        exec_step=0, seq=0, gate_open=0, gate_done=0, gate_manual=0,
        verified=0, auto=0, auto_running=0, auto_paused_by_gate=0,
        auto_steps=0, created_at=_TS, updated_at=_TS,
    ))
    await session.commit()


@pytest.mark.asyncio
async def test_dry_run_completes_five_steps_and_persists_only_audit():
    engine, path = _mk_db()
    try:
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
        S = sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
        async with S() as s:
            await _seed(s)
            out = await mission_flow.run(
                s, 1, approval_ref="delib-test", mode="dry_run",
                actor_ref="joe", request_id="r1",
            )
            assert out["status"] == "completed", out["reason"]
            assert out["steps_done"] == 5
            assert [x["step_no"] for x in out["steps"]] == [1, 2, 3, 4, 5]
            assert out["final_report"] is not None
            # 每步都有契约产物字段
            assert "topic" in out["steps"][0]["artifact"]
            assert "research" in out["steps"][1]["artifact"]
            assert "tasks" in out["steps"][2]["artifact"]
            assert "execution_result" in out["steps"][3]["artifact"]
            assert "status" in out["steps"][4]["artifact"]

            rows = (await s.execute(
                select(AuditLog).where(AuditLog.target_type == "mission_flow")
            )).scalars().all()
            # started + 5 step + checks(确定性机检) + verdict(真反馈) + completed = 9
            assert len(rows) == 9
            assert [r.action for r in rows][0] == "mission_flow_started"
            assert "mission_flow_checks" in [r.action for r in rows]
            assert "mission_flow_verdict" in [r.action for r in rows]
            # verdict 写在 completed 之前（Step5 验收后立即回灌业务事实源）
            assert [r.action for r in rows][-1] == "mission_flow_completed"
            # 第1项：机检证据随 run 返回，并写入 verdict 审计（append-only）
            assert out["acceptance"] is not None
            assert len(out["acceptance"]["checks"]) == 3
            verdict_row = next(r for r in rows if r.action == "mission_flow_verdict")
            assert "acceptance" in json.loads(verdict_row.after_json)
            checks_row = next(r for r in rows if r.action == "mission_flow_checks")
            assert len(json.loads(checks_row.after_json)["checks"]) == 3
            # 一票一轮：结束后追加 consumed（D4 一次性票据语义，不新增表/action）
            consumed = (await s.execute(
                select(AuditLog).where(
                    AuditLog.mission_id == 1,
                    AuditLog.action == "deliberation_consumed",
                    AuditLog.target_id == "delib-test",
                )
            )).scalars().all()
            assert len(consumed) == 1
            # 不碰业务表（不新增表、不污染演示事实源）
            assert (await s.execute(select(func.count(PlanItem.id)))).scalar_one() == 0
            assert (await s.execute(select(func.count(TaskRuntime.id)))).scalar_one() == 0

            rd = await mission_flow.read(s, 1)
            assert rd["source"] == "audit" and rd["status"] == "completed"
            assert rd["steps_done"] == 5 and rd["flow_id"] == out["flow_id"]
    finally:
        await engine.dispose()
        os.unlink(path)


@pytest.mark.asyncio
async def test_read_returns_last_round_only():
    engine, path = _mk_db()
    try:
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
        S = sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
        async with S() as s:
            await _seed(s)
            first = await mission_flow.run(s, 1, approval_ref="t1", mode="dry_run", flow_id="flow-A")
            second = await mission_flow.run(s, 1, approval_ref="t2", mode="dry_run", flow_id="flow-B")
            rd = await mission_flow.read(s, 1)
            assert rd["flow_id"] == second["flow_id"] == "flow-B"
            assert rd["steps_done"] == 5
            assert first["flow_id"] == "flow-A"
    finally:
        await engine.dispose()
        os.unlink(path)


@pytest.mark.asyncio
async def test_missing_ticket_or_mission_raises():
    engine, path = _mk_db()
    try:
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
        S = sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
        async with S() as s:
            await _seed(s)
            with pytest.raises(AgentRunError, match="缺少议事专用授权"):
                await mission_flow.run(s, 1, approval_ref="", mode="dry_run")
            with pytest.raises(AgentRunError, match="议题不存在"):
                await mission_flow.run(s, 999, approval_ref="t", mode="dry_run")
    finally:
        await engine.dispose()
        os.unlink(path)


@pytest.mark.asyncio
async def test_http_endpoints_dry_run(app_client, migrated_engine):
    from sqlalchemy.ext.asyncio import async_sessionmaker
    from httpx import AsyncClient  # noqa: F401 - app_client fixture 已提供

    SM = async_sessionmaker(migrated_engine, expire_on_commit=False)
    async with SM() as s:
        m = Mission(
            topic="T", budget="B", deadline="D", forbid=None, roles_json="[]",
            stage=1, max_stage=1, clock=542, exec_step=0, seq=0,
            gate_open=0, gate_done=0, gate_manual=0, verified=0, auto=0,
            auto_running=0, auto_paused_by_gate=0, auto_steps=0,
            created_at=_TS, updated_at=_TS,
        )
        s.add(m)
        await s.flush()
        mid = m.id
        await s.commit()

    r = await app_client.post(f"/api/v1/missions/{mid}/flow", json={
        "approval_ref": "delib-test", "mode": "dry_run", "topic": "AI 选品助手",
    })
    assert r.status_code == 200
    out = r.json()["data"]
    assert out["status"] == "completed" and out["steps_done"] == 5

    g = await app_client.get(f"/api/v1/missions/{mid}/flow")
    assert g.status_code == 200
    assert g.json()["data"]["steps_done"] == 5

    bad = await app_client.post(f"/api/v1/missions/{mid}/flow", json={
        "approval_ref": "x", "mode": "bogus",
    })
    assert bad.status_code == 422


# —— Step 4 真派发 + Step 5 验收闭环 ——
def test_topo_layers_orders_deps_and_isolates_cycles():
    tasks = [
        {"code": "T1", "deps": []},
        {"code": "T2", "deps": ["T1"]},
        {"code": "T3", "deps": ["T1"]},
        {"code": "T4", "deps": ["T2", "T3"]},
        {"code": "T5", "deps": ["T9"]},          # 悬空依赖
        {"code": "T6", "deps": ["T7"]},
        {"code": "T7", "deps": ["T6"]},          # 与 T6 成环
    ]
    layers = mission_flow._topo_layers(tasks)
    codes = [[t["code"] for t in layer] for layer in layers]
    assert codes[0] == ["T1"]
    assert set(codes[1]) == {"T2", "T3"}
    assert codes[2] == ["T4"]
    # 悬空 / 成环项落到最后一层并标 unresolved，不无限循环
    last = codes[-1]
    assert set(last) == {"T5", "T6", "T7"}
    assert all(t.get("_unresolved") for t in layers[-1])


@pytest.mark.asyncio
async def test_dispatch_tasks_calls_each_task_and_summarizes():
    """真派发核心：每个任务一次 runner.run（dry_run 假 LLM），结构化明细可追溯。"""
    engine, path = _mk_db()
    try:
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
        S = sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
        async with S() as s:
            await _seed(s)
            auth = Authorization(
                actor_ref="joe", approval_ref="exec-test",
                scopes=frozenset({SideEffect.EXECUTION.value, SideEffect.LLM.value}),
            )
            tasks = [
                {"code": "T1", "title": "竞品调研", "deps": []},
                {"code": "T2", "title": "合规整改", "deps": []},
                {"code": "T3", "title": "依赖 T1 的接入", "deps": ["T1"]},
            ]
            detail, ans4, run_ids = await mission_flow._dispatch_tasks(
                s, 1, tasks, auth=auth, mode=RunMode.DRY_RUN,
                flow_id="flow-x", request_id="r1", topic="小ai导购",
                constraints=mission_flow.MissionConstraints(topic="小ai导购"),
                research=mission_flow.ResearchResult(competitors=["A"]),
                compliance=mission_flow.ComplianceResult(passed=False),
                tech="技术可行",
            )
            assert detail["dispatch"] == "real_topological"
            assert detail["source"] == "runner.run"
            assert detail["summary"]["total"] == 3
            # 3 个子任务 + 1 个执行主管汇总 = 4 个真实 run
            assert len(run_ids) == 4
            assert len({r["code"] for r in detail["tasks"]}) == 3
            assert all(r["status"] == "done" for r in detail["tasks"])
            assert ans4  # 汇总文本非空
    finally:
        await engine.dispose()
        os.unlink(path)


@pytest.mark.asyncio
async def test_feedback_writes_event_and_sets_verified_only_on_clean_pass():
    """真反馈：PASS+无阻塞 → ok 事件 + verified=1；REJECTED → warn 事件 + 不动 verified。"""
    engine, path = _mk_db()
    try:
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
        S = sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
        async with S() as s:
            await _seed(s)
            clean = {"total": 2, "done": 2, "failed": 0, "blocked": 0}
            await mission_flow._feedback_to_business(
                s, 1, mission_flow.FinalReport(status="PASS", summary="达标"),
                clean, flow_id="flow-test-1", actor_ref="joe", request_id="r1",
            )
            verdict = (await s.execute(
                select(AuditLog).where(AuditLog.action == "mission_flow_verdict")
            )).scalars().first()
            assert verdict.target_id == "flow-test-1"
            assert json.loads(verdict.after_json)["flow_id"] == "flow-test-1"
            evs = (await s.execute(
                select(EventLog).where(EventLog.mission_id == 1)
            )).scalars().all()
            assert len(evs) == 1 and evs[0].kind == "ok"
            m = (await s.execute(select(Mission).where(Mission.id == 1))).scalars().first()
            assert m.verified == 1

            # 再来一次 REJECTED（另起议题避免 verified 已是 1 的干扰）
            await _seed(s, 2)
            await mission_flow._feedback_to_business(
                s, 2, mission_flow.FinalReport(status="REJECTED", summary="不达标"),
                clean, flow_id="flow-test-2", actor_ref="joe", request_id="r2",
            )
            m2 = (await s.execute(select(Mission).where(Mission.id == 2))).scalars().first()
            assert m2.verified == 0
            ev2 = (await s.execute(
                select(EventLog).where(EventLog.mission_id == 2)
            )).scalars().all()
            assert len(ev2) == 1 and ev2[0].kind == "warn"
    finally:
        await engine.dispose()
        os.unlink(path)


@pytest.mark.asyncio
async def test_live_mode_requires_execution_ticket(app_client, migrated_engine):
    """live 模式缺执行票据 → 422（guard 走 execution 分支前的显式校验）。"""
    from sqlalchemy.ext.asyncio import async_sessionmaker

    SM = async_sessionmaker(migrated_engine, expire_on_commit=False)
    async with SM() as s:
        m = Mission(
            topic="T", budget="B", deadline="D", forbid=None, roles_json="[]",
            stage=1, max_stage=1, clock=542, exec_step=0, seq=0,
            gate_open=0, gate_done=0, gate_manual=0, verified=0, auto=0,
            auto_running=0, auto_paused_by_gate=0, auto_steps=0,
            created_at=_TS, updated_at=_TS,
        )
        s.add(m)
        await s.commit()
        mid = m.id

    r = await app_client.post(f"/api/v1/missions/{mid}/flow", json={
        "approval_ref": "delib-x", "mode": "live",
    })
    assert r.status_code == 422
    assert "执行专用授权" in r.json()["message"]


# —— 断点续跑 ——
@pytest.mark.asyncio
async def test_resume_skips_completed_steps_and_reuses_state():
    """步骤级断点：先跑完整轮拿 artifact，构造「只完成 1-3 步」的断点，
    resume 后只补跑 4-5 步，前 3 步 run_id 不变、state 正确复原。"""
    engine, path = _mk_db()
    try:
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
        S = sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
        async with S() as s:
            await _seed(s)
            full = await mission_flow.run(s, 1, approval_ref="t", mode="dry_run")
            assert full["status"] == "completed"
            baseline_steps = full["steps"]

            # 构造断点：删掉该 flow 的 step4/5、completed、verdict、consumed，
            # 只保留 started + step1-3（模拟在第 4 步中断）。
            flow_id = full["flow_id"]
            rows = (await s.execute(
                select(AuditLog).where(AuditLog.mission_id == 1).order_by(AuditLog.id)
            )).scalars().all()
            for r in rows:
                p = json.loads(r.after_json or "{}")
                if r.action in ("mission_flow_step",) and p.get("step_no", 0) >= 4:
                    await s.delete(r)
                elif r.action in ("mission_flow_completed", "mission_flow_verdict",
                                  "deliberation_consumed"):
                    await s.delete(r)
            await s.commit()

            # 续跑（复用原 flow_id）
            resumed = await mission_flow.run(
                s, 1, approval_ref="t2", mode="dry_run",
                flow_id=flow_id, resume=True,
            )
            assert resumed["status"] == "completed"
            assert resumed["steps_done"] == 5
            # 前 3 步的 run_id 必须与原轮次一致（未重复调用）
            for i in range(3):
                assert resumed["steps"][i]["run_ids"] == baseline_steps[i]["run_ids"]
            # 有 resumed 审计行
            actions = [r.action for r in (await s.execute(
                select(AuditLog).where(AuditLog.mission_id == 1)
            )).scalars().all()]
            assert "mission_flow_resumed" in actions
    finally:
        await engine.dispose()
        os.unlink(path)


@pytest.mark.asyncio
async def test_resume_reuses_done_subtasks_from_dispatch_audit():
    """子任务级断点：dispatch 审计里已成功的子任务，resume 跳过真实调用并标 reused。"""
    engine, path = _mk_db()
    try:
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
        S = sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
        async with S() as s:
            await _seed(s)
            auth = Authorization(
                actor_ref="joe", approval_ref="exec-r",
                scopes=frozenset({SideEffect.EXECUTION.value, SideEffect.LLM.value}),
            )
            tasks = [
                {"code": "T1", "title": "A", "deps": []},
                {"code": "T2", "title": "B", "deps": []},
            ]
            # 第一次真派发：2 个子任务都成功，各自写了 dispatch 审计行
            _, _, runs1 = await mission_flow._dispatch_tasks(
                s, 1, tasks, auth=auth, mode=RunMode.DRY_RUN,
                flow_id="flow-r", request_id="r1", topic="T",
                constraints=mission_flow.MissionConstraints(topic="T"),
                research=mission_flow.ResearchResult(competitors=["A"]),
                compliance=mission_flow.ComplianceResult(passed=False), tech="x",
            )
            # 复原出已成功子任务（模拟断点）
            _, _, _, done = await mission_flow._resume_from_audit(s, 1, "flow-r")
            assert set(done.keys()) == {"T1", "T2"}

            # 第二次：传 prior=done，应跳过调用，run_ids 只有 1 个汇总 run
            detail2, _, runs2 = await mission_flow._dispatch_tasks(
                s, 1, tasks, auth=auth, mode=RunMode.DRY_RUN,
                flow_id="flow-r2", request_id="r2", topic="T",
                constraints=mission_flow.MissionConstraints(topic="T"),
                research=mission_flow.ResearchResult(competitors=["A"]),
                compliance=mission_flow.ComplianceResult(passed=False), tech="x",
                prior=done,
            )
            assert all(t.get("reused") for t in detail2["tasks"])
            # 复用不产生子任务 run，只剩执行主管汇总那 1 个
            assert len(runs2) == 1
    finally:
        await engine.dispose()
        os.unlink(path)


@pytest.mark.asyncio
async def test_resume_requires_flow_id_when_not_inferable(app_client, migrated_engine):
    """无未完成轮次时 resume=True → 422（不擅自从头跑）。"""
    from sqlalchemy.ext.asyncio import async_sessionmaker

    SM = async_sessionmaker(migrated_engine, expire_on_commit=False)
    async with SM() as s:
        m = Mission(
            topic="T", budget="B", deadline="D", forbid=None, roles_json="[]",
            stage=1, max_stage=1, clock=542, exec_step=0, seq=0,
            gate_open=0, gate_done=0, gate_manual=0, verified=0, auto=0,
            auto_running=0, auto_paused_by_gate=0, auto_steps=0,
            created_at=_TS, updated_at=_TS,
        )
        s.add(m)
        await s.commit()
        mid = m.id

    r = await app_client.post(f"/api/v1/missions/{mid}/flow", json={
        "approval_ref": "delib-x", "resume": True,
    })
    assert r.status_code == 422
    assert "未完成" in r.json()["message"] or "flow_id" in r.json()["message"]


@pytest.mark.asyncio
async def test_resume_matches_legacy_step_rows_without_flow_id_field():
    """兼容性：加 flow_id 字段之前写入的历史 step 行 payload 无 flow_id，
    仍须能用 target_id（审计行的 flow_id 落点）复原出来。"""
    engine, path = _mk_db()
    try:
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
        S = sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
        async with S() as s:
            await _seed(s)
            full = await mission_flow.run(s, 1, approval_ref="t", mode="dry_run")
            flow_id = full["flow_id"]

            # 模拟老数据：把 step 行 payload 里的 flow_id 抹掉（target_id 保留）
            rows = (await s.execute(
                select(AuditLog).where(AuditLog.mission_id == 1).order_by(AuditLog.id)
            )).scalars().all()
            for r in rows:
                p = json.loads(r.after_json or "{}")
                if r.action == "mission_flow_step":
                    p.pop("flow_id", None)
                    r.after_json = json.dumps(p, ensure_ascii=False)
            await s.commit()

            state, steps, runs, done = await mission_flow._resume_from_audit(
                s, 1, flow_id
            )
            assert len(steps) == 5
            assert "constraints" in state and "plan" in state
            assert state["final_report"].status in ("PASS", "PENDING")
    finally:
        await engine.dispose()
        os.unlink(path)


# —— 单阶段重跑 ——
@pytest.mark.asyncio
async def test_restart_from_step3_truncates_later_steps_and_reruns():
    """单阶段重跑第 3 步：第 1-2 步产物复用（run_id 不变），第 3 步及之后重跑。"""
    engine, path = _mk_db()
    try:
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
        S = sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
        async with S() as s:
            await _seed(s)
            full = await mission_flow.run(s, 1, approval_ref="t", mode="dry_run")
            assert full["status"] == "completed"
            base = full["steps"]
            flow_id = full["flow_id"]

            out = await mission_flow.run(
                s, 1, approval_ref="t2", mode="dry_run",
                flow_id=flow_id, resume=True, restart_from=3,
            )
            assert out["status"] == "completed"
            assert out["steps_done"] == 5
            # 前 2 步复用原 run_id（未重复调用）
            assert out["steps"][0]["run_ids"] == base[0]["run_ids"]
            assert out["steps"][1]["run_ids"] == base[1]["run_ids"]
            # 第 3 步是新跑的（run_id 不同）
            assert out["steps"][2]["run_ids"] != base[2]["run_ids"]
            # 审计里有 truncate 标记
            actions = [r.action for r in (await s.execute(
                select(AuditLog).where(AuditLog.mission_id == 1)
            )).scalars().all()]
            assert "mission_flow_truncated" in actions
            # read() 复原出的有效步骤仍是 5 条（不是 8 条）
            rd = await mission_flow.read(s, 1)
            assert len(rd["steps"]) == 5
            assert [x["step_no"] for x in rd["steps"]] == [1, 2, 3, 4, 5]
    finally:
        await engine.dispose()
        os.unlink(path)


@pytest.mark.asyncio
async def test_restart_from_step5_only_reruns_acceptance():
    """单阶段重跑第 5 步：前 4 步全复用（run_id 不变），只有验收重跑。"""
    engine, path = _mk_db()
    try:
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
        S = sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
        async with S() as s:
            await _seed(s)
            full = await mission_flow.run(s, 1, approval_ref="t", mode="dry_run")
            base = full["steps"]
            out = await mission_flow.run(
                s, 1, approval_ref="t2", mode="dry_run",
                flow_id=full["flow_id"], resume=True, restart_from=5,
            )
            assert out["status"] == "completed"
            for i in range(4):
                assert out["steps"][i]["run_ids"] == base[i]["run_ids"]
            assert out["steps"][4]["run_ids"] != base[4]["run_ids"]
    finally:
        await engine.dispose()
        os.unlink(path)


@pytest.mark.asyncio
async def test_read_final_report_only_from_step5():
    """final_report 只认第 5 步产物：中止在第 3 步时不得把计划书当验收报告。"""
    engine, path = _mk_db()
    try:
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
        S = sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
        async with S() as s:
            await _seed(s)
            full = await mission_flow.run(s, 1, approval_ref="t", mode="dry_run")
            rows = (await s.execute(
                select(AuditLog).where(AuditLog.mission_id == 1).order_by(AuditLog.id)
            )).scalars().all()
            for r in rows:
                p = json.loads(r.after_json or "{}")
                if r.action == "mission_flow_step" and int(p.get("step_no", 0)) >= 4:
                    await s.delete(r)
                elif r.action in ("mission_flow_completed", "mission_flow_verdict"):
                    await s.delete(r)
            await s.commit()
            rd = await mission_flow.read(s, 1)
            assert len(rd["steps"]) == 3
            assert rd["final_report"] is None
    finally:
        await engine.dispose()
        os.unlink(path)


@pytest.mark.asyncio
async def test_restart_from_invalid_value_rejected(app_client, migrated_engine):
    """restart_from 越界 → 422。"""
    from sqlalchemy.ext.asyncio import async_sessionmaker

    SM = async_sessionmaker(migrated_engine, expire_on_commit=False)
    async with SM() as s:
        m = Mission(
            topic="T", budget="B", deadline="D", forbid=None, roles_json="[]",
            stage=1, max_stage=1, clock=542, exec_step=0, seq=0,
            gate_open=0, gate_done=0, gate_manual=0, verified=0, auto=0,
            auto_running=0, auto_paused_by_gate=0, auto_steps=0,
            created_at=_TS, updated_at=_TS,
        )
        s.add(m)
        await s.commit()
        mid = m.id

    r = await app_client.post(f"/api/v1/missions/{mid}/flow", json={
        "approval_ref": "delib-x", "resume": True, "flow_id": "f1",
        "restart_from": 9,
    })
    assert r.status_code == 422


# —— 任务级失败重跑 ——
@pytest.mark.asyncio
async def test_retry_tasks_reruns_only_specified_task_and_reuses_rest():
    """任务级失败重跑：指定 T02 重派发，已成功的 T01 复用（不重复调用）。"""
    engine, path = _mk_db()
    try:
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
        S = sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
        async with S() as s:
            await _seed(s)
            auth = Authorization(
                actor_ref="joe", approval_ref="exec-r",
                scopes=frozenset({SideEffect.EXECUTION.value, SideEffect.LLM.value}),
            )
            tasks = [{"code": "T01", "title": "A", "deps": []},
                     {"code": "T02", "title": "B", "deps": []}]
            await mission_flow._dispatch_tasks(
                s, 1, tasks, auth=auth, mode=RunMode.DRY_RUN,
                flow_id="flow-r", request_id="r1", topic="T",
                constraints=mission_flow.MissionConstraints(topic="T"),
                research=mission_flow.ResearchResult(competitors=["A"]),
                compliance=mission_flow.ComplianceResult(passed=False), tech="x",
            )
            _, _, _, done = await mission_flow._resume_from_audit(s, 1, "flow-r")
            assert set(done.keys()) == {"T01", "T02"}

            # 指定重跑 T02 → prior 里剔除 T02 → 只重派发 T02
            wanted = {"T02"}
            prior = {k: v for k, v in done.items() if k not in wanted}
            detail, _, runs = await mission_flow._dispatch_tasks(
                s, 1, tasks, auth=auth, mode=RunMode.DRY_RUN,
                flow_id="flow-r2", request_id="r2", topic="T",
                constraints=mission_flow.MissionConstraints(topic="T"),
                research=mission_flow.ResearchResult(competitors=["A"]),
                compliance=mission_flow.ComplianceResult(passed=False), tech="x",
                prior=prior,
            )
            t1 = next(t for t in detail["tasks"] if t["code"] == "T01")
            t2 = next(t for t in detail["tasks"] if t["code"] == "T02")
            assert t1.get("reused") is True
            assert t2.get("reused") is None
            # 复用的 T01 复用原 run_id；T02 是新 run
            assert t1["run_id"] == done["T01"]["run_id"]
            assert t2["run_id"] != done["T02"]["run_id"]
    finally:
        await engine.dispose()
        os.unlink(path)


@pytest.mark.asyncio
async def test_retry_tasks_via_run_truncates_step4_and_keeps_earlier_steps():
    """经 run() 的任务级重跑：截断到 Step 4，前 1-3 步产物复用。"""
    engine, path = _mk_db()
    try:
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
        S = sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
        async with S() as s:
            await _seed(s)
            full = await mission_flow.run(s, 1, approval_ref="t", mode="dry_run")
            base = full["steps"]
            out = await mission_flow.run(
                s, 1, approval_ref="t2", mode="dry_run",
                flow_id=full["flow_id"], resume=True, retry_tasks=["T01"],
            )
            assert out["status"] == "completed"
            assert out["steps_done"] == 5
            # 前 3 步复用
            for i in range(3):
                assert out["steps"][i]["run_ids"] == base[i]["run_ids"]
            # truncate 标记记录了重跑的任务
            rows = (await s.execute(
                select(AuditLog).where(AuditLog.mission_id == 1)
            )).scalars().all()
            trunc = [json.loads(r.after_json or "{}") for r in rows
                     if r.action == "mission_flow_truncated"]
            assert trunc and trunc[-1]["from_step"] == 4
            assert trunc[-1]["retry_tasks"] == ["T01"]
    finally:
        await engine.dispose()
        os.unlink(path)


@pytest.mark.asyncio
async def test_retry_tasks_with_other_restart_from_rejected(app_client, migrated_engine):
    """retry_tasks 只能配合 restart_from=4（任务级重跑只作用派发步）。"""
    from sqlalchemy.ext.asyncio import async_sessionmaker

    SM = async_sessionmaker(migrated_engine, expire_on_commit=False)
    async with SM() as s:
        m = Mission(
            topic="T", budget="B", deadline="D", forbid=None, roles_json="[]",
            stage=1, max_stage=1, clock=542, exec_step=0, seq=0,
            gate_open=0, gate_done=0, gate_manual=0, verified=0, auto=0,
            auto_running=0, auto_paused_by_gate=0, auto_steps=0,
            created_at=_TS, updated_at=_TS,
        )
        s.add(m)
        await s.commit()
        mid = m.id

    r = await app_client.post(f"/api/v1/missions/{mid}/flow", json={
        "approval_ref": "delib-x", "resume": True, "flow_id": "f1",
        "restart_from": 2, "retry_tasks": ["T01"],
    })
    assert r.status_code == 422
    assert "Step 4" in r.json()["message"]


def test_execution_grant_ttl_covers_full_dispatch_round():
    """执行票据 TTL 必须覆盖一整轮派发（14 子任务串行实测 10–17 分钟）。"""
    from agent.runtime import guard
    assert guard.EXECUTION_GRANT_TTL_S >= 1800
    assert guard.DELIBERATION_GRANT_TTL_S == 600


@pytest.mark.asyncio
async def test_read_all_returns_every_round_with_own_verdict():
    """历史提案：多轮编排全部可回溯，每轮结论独立、最近一轮在前。"""
    engine, path = _mk_db()
    try:
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
        S = sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
        async with S() as s:
            await _seed(s)
            r1 = await mission_flow.run(
                s, 1, approval_ref="delib-h1", mode="dry_run",
                flow_id="history-round-1", actor_ref="joe", request_id="h1",
            )
            r2 = await mission_flow.run(
                s, 1, approval_ref="delib-h2", mode="dry_run",
                flow_id="history-round-2", actor_ref="joe", request_id="h2",
            )
            assert r1["flow_id"] != r2["flow_id"]
            out = await mission_flow.read_all(s, 1)
            assert out["source"] == "audit" and out["total"] == 2
            assert [f["flow_id"] for f in out["flows"]] == [
                r2["flow_id"], r1["flow_id"]
            ]
            for f in out["flows"]:
                assert f["status"] == "completed" and f["steps_done"] == 5
                # dry_run 的结论是 PENDING（未真实调用 LLM），live 才是 PASS/REJECTED；
                # 这里只断言两路结论同源、各自完整，不锁死具体取值。
                assert f["final_report"]["status"] == f["verdict"]["status"]
                assert f["verdict"]["summary"] and f["verdict"]["flow_id"] == f["flow_id"]
                assert f["started_at"] and f["completed_at"]
    finally:
        await engine.dispose()
        os.unlink(path)


@pytest.mark.asyncio
async def test_read_all_legacy_verdict_without_flow_id_still_attached():
    """旧数据的 verdict 行 target_id 为空：按审计 id 区间仍能归属到正确轮次。"""
    engine, path = _mk_db()
    try:
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
        S = sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
        async with S() as s:
            await _seed(s)
            out1 = await mission_flow.run(
                s, 1, approval_ref="delib-legacy", mode="dry_run",
                actor_ref="joe", request_id="hl",
            )
            verdict = (await s.execute(
                select(AuditLog).where(AuditLog.action == "mission_flow_verdict")
            )).scalars().first()
            verdict.target_id = ""
            payload = json.loads(verdict.after_json or "{}")
            payload.pop("flow_id", None)
            verdict.after_json = json.dumps(payload, ensure_ascii=False)
            await s.commit()

            out = await mission_flow.read_all(s, 1)
            assert out["total"] == 1
            assert out["flows"][0]["flow_id"] == out1["flow_id"]
            assert out["flows"][0]["verdict"]["status"] == out1["final_report"]["status"]
    finally:
        await engine.dispose()
        os.unlink(path)


@pytest.mark.asyncio
async def test_history_list_and_flows_endpoints(app_client, migrated_engine):
    """两个只读端点：列表带最近一轮结论；/flows 返回该议题全部轮次。"""
    from sqlalchemy.ext.asyncio import async_sessionmaker

    SM = async_sessionmaker(migrated_engine, expire_on_commit=False)
    async with SM() as s:
        m = Mission(
            topic="历史提案验收", budget="B", deadline="D", forbid=None,
            roles_json="[]", stage=1, max_stage=1, clock=542, exec_step=0,
            seq=0, gate_open=0, gate_done=0, gate_manual=0, verified=0,
            auto=0, auto_running=0, auto_paused_by_gate=0, auto_steps=0,
            created_at=_TS, updated_at=_TS,
        )
        s.add(m)
        await s.commit()
        mid = m.id

    for i in (1, 2):
        r = await app_client.post(f"/api/v1/missions/{mid}/flow", json={
            "approval_ref": f"delib-list{i}", "mode": "dry_run",
            "flow_id": f"history-api-round-{i}",
        })
        assert r.status_code == 200, r.text

    lr = await app_client.get("/api/v1/missions", params={"limit": 100, "offset": 0})
    assert lr.status_code == 200, lr.text
    data = lr.json()["data"]
    row = next(x for x in data["items"] if x["id"] == mid)
    assert data["total"] >= 1 and data["limit"] == 100
    assert row["flow_status"] == "completed"
    assert row["verdict_status"] in ("PASS", "PENDING", "REJECTED")
    assert row["verdict_summary"] and row["steps_done"] == 5

    fr = await app_client.get(f"/api/v1/missions/{mid}/flows")
    assert fr.status_code == 200, fr.text
    fd = fr.json()["data"]
    assert fd["source"] == "audit" and fd["total"] == 2
    assert fd["flows"][0]["flow_id"] == "history-api-round-2"
    assert fd["flows"][0]["final_report"]["status"] == fd["flows"][0]["verdict"]["status"]
    assert fd["flows"][0]["steps_done"] == 5

    nr = await app_client.get("/api/v1/missions/999999/flows")
    assert nr.status_code == 404

    bad = await app_client.get("/api/v1/missions", params={"limit": 0})
    assert bad.status_code == 422


@pytest.mark.asyncio
async def test_archive_mission_is_append_only_and_hides_from_list(app_client, migrated_engine):
    """逻辑删除：列表不再展示、数据不删、审计只追加一行、直链仍可追溯。"""
    from sqlalchemy.ext.asyncio import async_sessionmaker

    SM = async_sessionmaker(migrated_engine, expire_on_commit=False)
    async with SM() as s:
        m = Mission(
            topic="待删除的历史议题", budget="B", deadline="D", forbid=None,
            roles_json="[]", stage=1, max_stage=1, clock=542, exec_step=0,
            seq=0, gate_open=0, gate_done=0, gate_manual=0, verified=0,
            auto=0, auto_running=0, auto_paused_by_gate=0, auto_steps=0,
            created_at=_TS, updated_at=_TS,
        )
        s.add(m)
        await s.commit()
        mid = m.id

    async def _list_ids():
        r = await app_client.get("/api/v1/missions", params={"limit": 100, "offset": 0})
        assert r.status_code == 200, r.text
        return [x["id"] for x in r.json()["data"]["items"]]

    assert mid in await _list_ids()
    async with SM() as s:
        before = (await s.execute(
            select(func.count(AuditLog.id)).where(AuditLog.mission_id == mid)
        )).scalar_one()

    r = await app_client.post(f"/api/v1/missions/{mid}/archive")
    assert r.status_code == 200, r.text
    assert r.json()["data"] == {"mission_id": mid, "archived": True}

    assert mid not in await _list_ids()
    async with SM() as s:
        rows = (await s.execute(
            select(AuditLog).where(AuditLog.mission_id == mid).order_by(AuditLog.id)
        )).scalars().all()
        assert len(rows) == before + 1
        assert rows[-1].action == "mission_archived"
        assert rows[-1].target_type == "mission_lifecycle"
        assert json.loads(rows[-1].after_json)["archived"] is True

    # 数据原样保留：直链仍可读，不是物理删除
    direct = await app_client.get(f"/api/v1/missions/{mid}")
    assert direct.status_code == 200
    assert direct.json()["data"]["mission"]["topic"] == "待删除的历史议题"

    missing = await app_client.post("/api/v1/missions/999999/archive")
    assert missing.status_code == 404


@pytest.mark.asyncio
async def test_delete_mission_auto_split_by_audit_history(app_client, migrated_engine):
    """未编排且无审计/闸门 → 物理删；有审计 → 软删归档，数据保留。"""
    from sqlalchemy.ext.asyncio import async_sessionmaker

    SM = async_sessionmaker(migrated_engine, expire_on_commit=False)

    async def _mk(topic):
        async with SM() as s:
            m = Mission(
                topic=topic, budget="B", deadline="D", forbid=None, roles_json="[]",
                stage=1, max_stage=1, clock=542, exec_step=0, seq=0,
                gate_open=0, gate_done=0, gate_manual=0, verified=0, auto=0,
                auto_running=0, auto_paused_by_gate=0, auto_steps=0,
                created_at=_TS, updated_at=_TS,
            )
            s.add(m)
            await s.commit()
            return m.id

    # ① 无任何审计/闸门记录：物理删除
    hard_id = await _mk("分流-无历史")
    r = await app_client.delete(f"/api/v1/missions/{hard_id}")
    assert r.status_code == 200, r.text
    assert r.json()["data"]["mode"] == "hard"
    direct = await app_client.get(f"/api/v1/missions/{hard_id}")
    assert direct.status_code == 404

    # ② 有审计行：只能软删，审计只追加一行，数据仍可读
    soft_id = await _mk("分流-有审计")
    async with SM() as s:
        s.add(AuditLog(
            mission_id=soft_id, action="test_seed", target_type="test",
            occurred_at=_TS, target_id="", before_json=None,
            after_json=None, actor_ref="joe", request_id="r",
        ))
        await s.commit()
    r = await app_client.delete(f"/api/v1/missions/{soft_id}")
    assert r.status_code == 200, r.text
    assert r.json()["data"]["mode"] == "soft"
    async with SM() as s:
        rows = (await s.execute(
            select(AuditLog).where(AuditLog.mission_id == soft_id).order_by(AuditLog.id)
        )).scalars().all()
        assert [x.action for x in rows] == ["test_seed", "mission_archived"]
    direct = await app_client.get(f"/api/v1/missions/{soft_id}")
    assert direct.status_code == 200

    # ③ 列表向前端暴露删除模式
    lr = await app_client.get("/api/v1/missions", params={"limit": 100, "offset": 0})
    assert lr.status_code == 200, lr.text
    by_id = {x["id"]: x for x in lr.json()["data"]["items"]}
    assert soft_id not in by_id  # 已归档，不在列表
    fresh_id = await _mk("分流-列表标记")
    lr2 = await app_client.get("/api/v1/missions", params={"limit": 100, "offset": 0})
    by_id2 = {x["id"]: x for x in lr2.json()["data"]["items"]}
    assert by_id2[fresh_id]["delete_mode"] == "hard"


@pytest.mark.asyncio
async def test_rollback_reason_recorded_in_audit_and_not_in_prompt():
    """T1-1：退回原因进 truncate 审计、read() 可回溯，且不污染任何 Step 产物。"""
    engine, path = _mk_db()
    try:
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
        S = sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
        async with S() as s:
            await _seed(s)
            full = await mission_flow.run(s, 1, approval_ref="t", mode="dry_run")
            out = await mission_flow.run(
                s, 1, approval_ref="t2", mode="dry_run",
                flow_id=full["flow_id"], resume=True, restart_from=3,
                rollback_reason="验收发现合规结论缺佐证", actor_ref="joe",
            )
            assert out["status"] == "completed"
            # run() 直接返回本轮退回链，前端退回完成后无需二次刷新即可显示「沿用待复核」。
            assert len(out["rollbacks"]) == 1
            assert out["rollbacks"][0]["reason"] == "验收发现合规结论缺佐证"
            assert out["rollbacks"][0]["from_step"] == 3
            trunc = (await s.execute(
                select(AuditLog).where(AuditLog.action == "mission_flow_truncated")
                .order_by(AuditLog.id.desc())
            )).scalars().first()
            p = json.loads(trunc.after_json)
            assert p["kind"] == "rollback"
            assert p["rollback_reason"] == "验收发现合规结论缺佐证"
            assert p["actor_ref"] == "joe"
            assert p["from_step"] == 3

            rd = await mission_flow.read(s, 1)
            assert len(rd["rollbacks"]) == 1
            assert rd["rollbacks"][0]["reason"] == "验收发现合规结论缺佐证"
            assert rd["rollbacks"][0]["from_step"] == 3

            # 隔离边界：业务原因绝不进入 LLM 产物
            assert all(
                "验收发现合规结论缺佐证" not in json.dumps(st.get("artifact", {}), ensure_ascii=False)
                for st in out["steps"]
            )
    finally:
        await engine.dispose()
        os.unlink(path)


@pytest.mark.asyncio
async def test_rollback_reason_requires_restart_from():
    """T1-2：填了退回原因但没指定退回步骤 → 422（业务层 AgentRunError）。"""
    from agent.runtime.contracts import AgentRunError
    engine, path = _mk_db()
    try:
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
        S = sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
        async with S() as s:
            await _seed(s)
            with pytest.raises(AgentRunError, match="必须配合 restart_from"):
                await mission_flow.run(
                    s, 1, approval_ref="t", mode="dry_run",
                    rollback_reason="没有目标步骤的退回",
                )
            with pytest.raises(AgentRunError, match="200"):
                await mission_flow.run(
                    s, 1, approval_ref="t", mode="dry_run",
                    restart_from=3, rollback_reason="原" * 201,
                )
    finally:
        await engine.dispose()
        os.unlink(path)


@pytest.mark.asyncio
async def test_rollback_keeps_prior_steps_and_reruns_tail():
    """T1-3：退回到 Step 3 → 前 2 步复用，第 3–5 步全新。"""
    engine, path = _mk_db()
    try:
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
        S = sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
        async with S() as s:
            await _seed(s)
            full = await mission_flow.run(s, 1, approval_ref="t", mode="dry_run")
            base = full["steps"]
            out = await mission_flow.run(
                s, 1, approval_ref="t2", mode="dry_run",
                flow_id=full["flow_id"], resume=True, restart_from=3,
                rollback_reason="专家议事结论需补充合规佐证",
            )
            assert out["status"] == "completed" and out["steps_done"] == 5
            assert out["steps"][0]["run_ids"] == base[0]["run_ids"]
            assert out["steps"][1]["run_ids"] == base[1]["run_ids"]
            for i in (2, 3, 4):
                assert out["steps"][i]["run_ids"] != base[i]["run_ids"]
    finally:
        await engine.dispose()
        os.unlink(path)


@pytest.mark.asyncio
async def test_rollback_multiple_rounds_traceable():
    """T1-4：连续两次退回 → read_all() 保留完整退回链，审计只增不减。"""
    engine, path = _mk_db()
    try:
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
        S = sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
        async with S() as s:
            await _seed(s)
            full = await mission_flow.run(s, 1, approval_ref="t", mode="dry_run")
            fid = full["flow_id"]
            for step, why in ((3, "第一次退回：合规缺佐证"), (5, "第二次退回：摘要漏列问题")):
                out = await mission_flow.run(
                    s, 1, approval_ref=f"t{step}", mode="dry_run",
                    flow_id=fid, resume=True, restart_from=step, rollback_reason=why,
                )
                assert out["status"] == "completed"

            all_rows = (await s.execute(
                select(AuditLog).where(AuditLog.mission_id == 1)
            )).scalars().all()
            assert sum(r.action == "mission_flow_truncated" for r in all_rows) == 2

            rd = await mission_flow.read(s, 1)
            assert [x["reason"] for x in rd["rollbacks"]] == [
                "第一次退回：合规缺佐证", "第二次退回：摘要漏列问题"
            ]
            assert [x["from_step"] for x in rd["rollbacks"]] == [3, 5]

            all_flows = await mission_flow.read_all(s, 1)
            assert all_flows["total"] == 1
            assert [x["from_step"] for x in all_flows["flows"][0]["rollbacks"]] == [3, 5]
    finally:
        await engine.dispose()
        os.unlink(path)


# ── 第一梯队 #1：确定性验收机检（纯函数）──────────────────────────────
def test_acceptance_checks_all_pass():
    """合法 PASS + 无问题 + 无失败 → 三条断言全过。"""
    r = mission_flow.FinalReport(status="PASS", summary="ok", issues=[])
    out = mission_flow.acceptance_checks(r, {"total": 3, "done": 3, "failed": 0, "blocked": 0})
    assert out["ok"] is True
    assert [c["id"] for c in out["checks"]] == ["status_enum", "issues_guard", "dispatch_guard"]
    assert all(c["ok"] for c in out["checks"])


def test_acceptance_checks_rejects_invariants():
    """三条不变量各自被违反时对应断言失败，且不误伤无关断言。"""
    # status 非法
    bad_status = mission_flow.acceptance_checks(
        mission_flow.FinalReport(status="PENDING", issues=[]), {"failed": 0, "blocked": 0}
    )
    assert bad_status["ok"] is False
    assert next(c for c in bad_status["checks"] if c["id"] == "status_enum")["ok"] is False
    # issues 非空却判 PASS
    bad_issues = mission_flow.acceptance_checks(
        mission_flow.FinalReport(status="PASS", issues=["未解决"]), {"failed": 0, "blocked": 0}
    )
    assert next(c for c in bad_issues["checks"] if c["id"] == "issues_guard")["ok"] is False
    # 有失败/阻塞却判 PASS
    bad_dispatch = mission_flow.acceptance_checks(
        mission_flow.FinalReport(status="PASS", issues=[]), {"failed": 1, "blocked": 0}
    )
    assert next(c for c in bad_dispatch["checks"] if c["id"] == "dispatch_guard")["ok"] is False
    # REJECTED 是合法终态，即使有问题也过 status_enum（issues_guard 只在 PASS 时触发）
    rejected = mission_flow.acceptance_checks(
        mission_flow.FinalReport(status="REJECTED", issues=["有问题"]), {"failed": 0, "blocked": 0}
    )
    assert rejected["ok"] is True


def test_acceptance_checks_dry_run_allows_pending():
    """独立评审 P1-2：dry_run 演练的 PENDING 是合法终态，机检不得恒判失败。"""
    out = mission_flow.acceptance_checks(
        mission_flow.FinalReport(status="PENDING", summary="演练完成", issues=[]),
        {"failed": 0, "blocked": 0}, dry_run=True,
    )
    assert out["ok"] is True
    assert next(c for c in out["checks"] if c["id"] == "status_enum")["ok"] is True
    # live 下同一 PENDING 仍非法
    live = mission_flow.acceptance_checks(
        mission_flow.FinalReport(status="PENDING", issues=[]),
        {"failed": 0, "blocked": 0}, dry_run=False,
    )
    assert live["ok"] is False


@pytest.mark.asyncio
async def test_feedback_blocks_verified_when_acceptance_fails():
    """独立评审 P1-3：核心因果链——PASS + 机检未过 → warn 事件、verified 不置 1。"""
    engine, path = _mk_db()
    try:
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
        S = sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
        async with S() as s:
            await _seed(s)
            clean = {"total": 2, "done": 2, "failed": 0, "blocked": 0}
            failed_check = {"ok": False, "checks": [
                {"id": "issues_guard", "ok": False, "detail": "issues=1 status=PASS"}
            ]}
            await mission_flow._feedback_to_business(
                s, 1, mission_flow.FinalReport(status="PASS", summary="达标", issues=["未解决"]),
                clean, flow_id="flow-acc-fail", actor_ref="joe", request_id="r-acc",
                acceptance=failed_check,
            )
            evs = (await s.execute(
                select(EventLog).where(EventLog.mission_id == 1)
            )).scalars().all()
            assert len(evs) == 1 and evs[0].kind == "warn"
            assert "机检未通过" in evs[0].tx
            m = (await s.execute(select(Mission).where(Mission.id == 1))).scalars().first()
            assert m.verified == 0
            verdict = (await s.execute(
                select(AuditLog).where(AuditLog.action == "mission_flow_verdict")
            )).scalars().first()
            vp = json.loads(verdict.after_json)
            assert vp["verified"] is False
            assert vp["acceptance"]["ok"] is False
    finally:
        await engine.dispose()
        os.unlink(path)


@pytest.mark.asyncio
async def test_read_drops_stale_verdict_when_step5_truncated():
    """独立评审 P1-1：Step 5 被 truncate 作废后，旧 verdict/机检证据不得冒充本轮。"""
    engine, path = _mk_db()
    try:
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
        S = sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
        async with S() as s:
            await _seed(s)
            full = await mission_flow.run(s, 1, approval_ref="t", mode="dry_run")
            fid = full["flow_id"]
            # 完整轮次：verdict 与机检证据都在
            rd = await mission_flow.read(s, 1)
            assert rd["verdict"] is not None
            assert "acceptance" in rd["verdict"]

            # 追加一条 from_step=5 的 truncate：作废 Step 5（append-only，不改历史行）
            s.add(AuditLog(
                mission_id=1, action="mission_flow_truncated", target_type="mission_flow",
                target_id=fid, occurred_at=_TS, before_json=None,
                after_json=json.dumps({"flow_id": fid, "from_step": 5, "kind": "rerun"}),
                actor_ref="joe", request_id="r-trunc",
            ))
            await s.commit()
            # Step 5 失效 → verdict 必须清空，前端不得显示旧「机检全过」
            rd2 = await mission_flow.read(s, 1)
            assert rd2["verdict"] is None
            assert all(int(x["step_no"]) < 5 for x in rd2["steps"])
    finally:
        await engine.dispose()
        os.unlink(path)
