"""B12-#7 · 跨议题待我处理收件箱（GET /api/v1/gates/pending）契约测试。

事实源：mission.gate_open==1；gate_approval 只记历史，无 pending 态。
测试只插入自己的行并按 id 过滤断言，不清空共享测试库（避免 ID 复用冲突）。
"""
from __future__ import annotations

import pytest
from sqlalchemy.ext.asyncio import async_sessionmaker

from models.mission import Mission
from app.repositories import audit_repo

_TS = "2026-11-18 10:00:00"


async def _make_mission(s, *, topic: str, gate_open: int, updated_at: str = _TS) -> int:
    m = Mission(
        topic=topic, budget="B", deadline="D", forbid=None, roles_json="[]",
        stage=4, max_stage=5, clock=542, exec_step=6, seq=0,
        gate_open=gate_open, gate_done=0, gate_manual=0, verified=0,
        auto=0, auto_running=0, auto_paused_by_gate=0, auto_steps=0,
        created_at=_TS, updated_at=updated_at,
    )
    s.add(m)
    await s.commit()
    return m.id


@pytest.mark.asyncio
async def test_pending_gates_only_open_and_excludes_archived(app_client, migrated_engine):
    SM = async_sessionmaker(migrated_engine, expire_on_commit=False)
    async with SM() as s:
        open_id = await _make_mission(
            s, topic="待审批议题", gate_open=1, updated_at="2026-11-18 11:00:00"
        )
        closed_id = await _make_mission(s, topic="无 Gate 议题", gate_open=0)
        archived_id = await _make_mission(
            s, topic="已归档待审批", gate_open=1, updated_at="2026-11-18 12:00:00"
        )
        await audit_repo.set_mission_archived(s, archived_id, archived=True)
        await s.commit()

    mine = {open_id, closed_id, archived_id}
    r = await app_client.get("/api/v1/gates/pending")
    assert r.status_code == 200, r.text
    rows = [x for x in r.json()["data"]["items"] if x["mission_id"] in mine]
    assert [x["mission_id"] for x in rows] == [open_id]
    assert rows[0]["topic"] == "待审批议题"
    assert rows[0]["gate_label"] == "Gate 2"
    assert rows[0]["opened_at"] == "2026-11-18 11:00:00"
    assert rows[0]["stage"] == 4 and rows[0]["exec_step"] == 6

    # include_archived=true 能看到归档项，按开门时间倒序（12:00 在前）
    r2 = await app_client.get("/api/v1/gates/pending", params={"include_archived": True})
    assert r2.status_code == 200, r2.text
    rows2 = [x for x in r2.json()["data"]["items"] if x["mission_id"] in mine]
    assert [x["mission_id"] for x in rows2] == [archived_id, open_id]


@pytest.mark.asyncio
async def test_pending_gates_excludes_closed(app_client, migrated_engine):
    SM = async_sessionmaker(migrated_engine, expire_on_commit=False)
    async with SM() as s:
        closed_id = await _make_mission(s, topic="全关议题", gate_open=0)

    r = await app_client.get("/api/v1/gates/pending")
    assert r.status_code == 200, r.text
    assert all(x["mission_id"] != closed_id for x in r.json()["data"]["items"])
