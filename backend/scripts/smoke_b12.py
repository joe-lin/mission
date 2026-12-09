#!/usr/bin/env python3
"""B12 联调 · 后端 HTTP 自检（进程内，不依赖 uvicorn 进程）。

验证前端实际消费的端点契约对齐：
  POST /api/v1/missions            (createMission / F03 落库)
  POST /api/v1/missions/{id}/events (appendEvent / F05 事件真实写入)
  GET  /api/v1/missions/{id}        (getMission / reconcile 对账)
  GET  /api/v1/missions/{id}/gates  (F04 gateAudit 读授权审计)
  POST /api/v1/missions/{id}/gates  (F04 revokeGate 撤销写库，2026-11-15 接线)
  PUT  /api/v1/missions/{id}        (F03 状态回写 / 乐观锁 version，2026-11-15 接线)

用 MISSION_DB_PATH 指向临时库，不污染 mission.db。
注：advance 是 B08 服务端独立能力，前端状态机不调用，由 B11 行为测试覆盖。
    gates POST 自 2026-11-15 起被前端 revokeGate 调用
    （见 usability-test-f04-gate2.md §13），已纳入本脚本第 5 / 6 步。
    状态回写 PUT 与 409 乐观锁纳入第 7 / 8 步（见 A-PLAN.md 文末 F03 收口登记）。

Joe 本机：  cd backend && python scripts/smoke_b12.py
"""
import os
import sys
import asyncio
import tempfile

# 必须在 import settings / app 之前设定：load_dotenv 默认不覆盖已有 env。
_TMP_DB = tempfile.mkstemp(suffix=".db")[1]
os.environ["MISSION_DB_PATH"] = _TMP_DB
# 本脚本是 SQLite 临时库契约自检，强制覆盖，避免误连 .env 里的生产 PostgreSQL。
os.environ["MISSION_DB_URL"] = ""
os.environ["DB_URL"] = ""
os.environ["DB_DRIVER"] = "sqlite"
os.environ.setdefault("CORS_ORIGINS", "http://localhost:5173,http://localhost:4173")

# 兼容直接 `python scripts/smoke_b12.py` 运行（backend/ 入 sys.path）。
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from db import seed  # noqa: E402
from sqlalchemy import create_engine, event as sa_event  # noqa: E402
from models import Base  # noqa: E402
from settings import SYNC_DB_URI  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from app.main import app  # noqa: E402


def _create_tables():
    """自检用：生产 schema 由 Alembic 独占，脚本仅在临时库建表以验证 HTTP 契约。"""
    sync = create_engine(SYNC_DB_URI)

    @sa_event.listens_for(sync, "connect")
    def _pragmas(conn, _rec):
        cur = conn.cursor()
        cur.execute("PRAGMA foreign_keys=ON")
        cur.execute("PRAGMA journal_mode=WAL")
        cur.close()

    Base.metadata.create_all(sync)
    sync.dispose()


def _envelope(resp, label):
    assert resp.status_code == 200, f"{label} HTTP {resp.status_code}: {resp.text}"
    body = resp.json()
    assert "code" in body and "data" in body and "message" in body, (
        f"{label} 信封缺字段: {body}"
    )
    assert body["code"] == 0, f"{label} 业务错误: {body}"
    return body


def main():
    print(f"[smoke] temp db: {_TMP_DB}")
    _create_tables()  # 仅在临时库建表（生产走 Alembic）
    asyncio.run(seed.seed())  # 幂等种子
    client = TestClient(app)

    # 1) createMission —— F03 落库
    payload = {
        "topic": "B12 联调冒烟",
        "budget": "≤30k",
        "deadline": "2026-12-01",
        "forbid": "禁止未授权外部发布",
        "roles": [{"role": "PM", "name": "joe"}],
    }
    b = _envelope(client.post("/api/v1/missions", json=payload), "[1] createMission")
    mid = b["data"]["id"]
    print(f"[1] createMission -> id={mid}")

    # 2) appendEvent —— F05 事件真实写入（返回权威 seq）
    ev = client.post(
        f"/api/v1/missions/{mid}/events",
        json={"tm": "09:02", "kind": "ok", "tx": "B12 联调事件"},
    )
    eb = _envelope(ev, "[2] appendEvent")
    assert eb["data"]["seq"] == 1, f"seq 期望 1，实得 {eb['data']['seq']}"
    print(f"[2] appendEvent -> seq={eb['data']['seq']}, kind={eb['data']['kind']}")

    # 3) getMission —— F03 reconcile 对账
    #    结构：{mission, plan_items, task_runtimes, event_logs, reconciled_at}
    gm = _envelope(client.get(f"/api/v1/missions/{mid}"), "[3] getMission")
    assert gm["data"]["mission"]["id"] == mid
    evs = gm["data"]["event_logs"]
    print(f"[3] getMission -> topic={gm['data']['mission']['topic']!r}, event_logs={len(evs)} 条（reconcile 可回拉）")

    # 4) GET /gates —— F04 gateAudit 读授权审计（新建 mission 应为空数组）
    gl = _envelope(client.get(f"/api/v1/missions/{mid}/gates"), "[4] GET /gates")
    assert isinstance(gl["data"], list), f"gates 应为数组，实得 {type(gl['data'])}"
    print(f"[4] GET /gates -> {len(gl['data'])} 行（新建 mission 预期为空）")

    # 5) POST /gates —— F04 撤销写库（2026-11-15 接线，见 §13）。
    #    前端 revokeGate 消费 data.mission / data.gate_approval，逐项断言信封结构。
    gd = _envelope(
        client.post(
            f"/api/v1/missions/{mid}/gates",
            json={
                "decision": "revoked",
                "reason": "B12 联调冒烟",
            },
        ),
        "[5] POST /gates",
    )
    assert gd["data"]["decision"] == "revoked"
    assert gd["data"]["mission"]["gate_done"] == 0
    assert gd["data"]["mission"]["gate_open"] == 1
    assert gd["data"]["gate_approval"]["decision"] == "revoked"
    print(
        f"[5] POST /gates -> decision=revoked, gate_done=0, "
        f"gate_approval=#{gd['data']['gate_approval']['id']}"
    )

    # 6) GET /gates 复查：撤销决策行 append-only，刷新后轨迹可见。
    gl2 = _envelope(
        client.get(f"/api/v1/missions/{mid}/gates"), "[6] GET /gates (after revoke)"
    )
    assert any(r["decision"] == "revoked" for r in gl2["data"]), (
        f"撤销决策行未落库: {gl2['data']}"
    )
    print(f"[6] GET /gates -> {len(gl2['data'])} 行（含 revoked，刷新可见）")

    # 7) PUT /missions/{id} —— F03 状态回写（乐观锁），前端 _statePayload 的字段集。
    mv = gm["data"]["mission"]["version"]
    pu = _envelope(
        client.put(
            f"/api/v1/missions/{mid}",
            json={
                "version": mv,
                "stage": 2,
                "max_stage": 2,
                "clock": 543,
                "exec_step": 1,
                "gate_open": 0,
                "gate_done": 0,
                "gate_manual": 0,
                "verified": 0,
                "auto": 1,
                "auto_running": 0,
                "auto_paused_by_gate": 0,
                "auto_steps": 1,
            },
        ),
        "[7] PUT /missions",
    )
    assert pu["data"]["version"] == mv + 1, "PUT 应递增 mission.version"
    assert pu["data"]["stage"] == 2 and pu["data"]["auto_steps"] == 1
    print(
        f"[7] PUT /missions -> version {mv} → {pu['data']['version']}, "
        f"stage={pu['data']['stage']}, auto_steps={pu['data']['auto_steps']}"
    )

    # 8) 旧 version 再 PUT → 409 乐观锁冲突；GET 复查服务端保留的是新状态。
    conflict = client.put(
        f"/api/v1/missions/{mid}", json={"version": mv, "stage": 3}
    )
    assert conflict.status_code == 409, (
        f"旧 version 应返回 409，实得 {conflict.status_code}"
    )
    gm2 = _envelope(
        client.get(f"/api/v1/missions/{mid}"), "[8] GET /missions (after PUT)"
    )
    assert gm2["data"]["mission"]["stage"] == 2
    assert gm2["data"]["mission"]["version"] == mv + 1
    print("[8] 旧 version -> 409；GET 复查 stage=2 / version 递增，服务端为事实源")

    print("\nSMOKE B12 PASSED — 端点 HTTP 契约对齐，信封 {code,data,message} 一致")
    try:
        os.remove(_TMP_DB)
    except OSError:
        pass


if __name__ == "__main__":
    main()
