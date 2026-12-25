"""§7.1 P2 ④⑤ 回归门禁：脚本 rlimit、凭据隔离、审计分区 TTL 归档与告警。"""
from __future__ import annotations

import json
import subprocess
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest
from sqlalchemy import text
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from agent.runtime import landlock_guard, workflow_engine
from app.core import audit_archive, audit_retention, policy
from app.core.audit_hash import install_worm_triggers
from app.repositories import audit_repo, heartbeat_repo
from models import Base


@pytest.fixture
async def isolated_session():
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
        await conn.run_sync(lambda c: install_worm_triggers(c))
    Session = async_sessionmaker(engine, expire_on_commit=False)
    async with Session() as s:
        yield s
    await engine.dispose()


def test_apply_rlimits_in_subprocess_and_env_allowlist_blocks_secrets(monkeypatch):
    backend = Path(__file__).resolve().parents[1]
    code = (
        "import resource; from agent.runtime import landlock_guard; "
        "landlock_guard.apply_rlimits(as_mb=256, nproc=32, nofile=128, cpu_s=10); "
        "print(resource.getrlimit(resource.RLIMIT_AS)[0], "
        "resource.getrlimit(resource.RLIMIT_NPROC)[0], "
        "resource.getrlimit(resource.RLIMIT_NOFILE)[0], "
        "resource.getrlimit(resource.RLIMIT_CPU)[0])"
    )
    proc = subprocess.run([sys.executable, "-c", code], cwd=backend, capture_output=True, text=True, check=True)
    as_limit, nproc, nofile, cpu = (int(x) for x in proc.stdout.strip().split())
    # macOS 不支持收紧 RLIMIT_AS（setrlimit 报 EINVAL，apply_rlimits 优雅跳过）；
    # Linux 生产环境应生效为 256MB。
    assert as_limit in (256 * 1024 * 1024, 9223372036854775807)
    assert nproc == 32
    assert nofile == 128
    assert cpu == 10

    monkeypatch.setenv("OPENAI_API_KEY", "sk-should-not-leak")
    monkeypatch.setenv("PUBLIC_REGION", "cn-east")
    env = workflow_engine._script_env({
        "env_allowlist": ["OPENAI_API_KEY", "MY_TOKEN", "DB_PASSWORD", "PUBLIC_REGION"],
    })
    assert "PUBLIC_REGION" in env
    assert "OPENAI_API_KEY" not in env
    assert "MY_TOKEN" not in env
    assert "DB_PASSWORD" not in env
    assert "sk-should-not-leak" not in json.dumps(env)


@pytest.mark.asyncio
async def test_audit_retention_archives_expired_partitions_only(isolated_session, tmp_path):
    now = datetime.now(timezone.utc)
    old_at = (now - timedelta(days=120)).strftime("%Y-%m-%d %H:%M:%S.%f")[:-3]
    new_at = now.strftime("%Y-%m-%d %H:%M:%S.%f")[:-3]
    for i, occurred in enumerate((old_at, old_at, new_at)):
        await audit_repo.insert_audit(isolated_session, {
            "event_id": f"ret-{i}", "action": "chain_probe", "target_type": "chain_trace",
            "target_id": f"ret:{i}", "occurred_at": occurred,
            "before_json": "{}", "after_json": f'{{"seq": {i}}}',
            "actor_ref": "user:u1", "request_id": "req-ret",
        })
    await isolated_session.commit()

    plan = await audit_retention.run_retention(isolated_session, archive_dir=str(tmp_path))
    assert plan["expired_rows"] == 2
    assert plan["applied"] is False
    assert plan["partitions"] == [old_at[:10].replace("-", "")]

    result = await audit_retention.run_retention(isolated_session, archive_dir=str(tmp_path), apply=True)
    assert result["applied"] is True
    manifest = result["manifest"]
    assert manifest["rows"] == 2 and manifest["chain_valid"] is True
    assert manifest["last_version"] == 2  # 仅过期分区，不含最新行
    assert all(old_at[:10] in line for line in Path(result["files"][0]).read_text(encoding="utf-8").splitlines())


@pytest.mark.asyncio
async def test_prune_expired_heartbeats(isolated_session):
    await heartbeat_repo.upsert_heartbeat(isolated_session, "old", {
        "action": "status", "published_at": (datetime.now(timezone.utc) - timedelta(days=30)).timestamp(),
    })
    await heartbeat_repo.upsert_heartbeat(isolated_session, "fresh", {
        "action": "status", "published_at": datetime.now(timezone.utc).timestamp(),
    })
    await isolated_session.commit()
    pruned = await audit_retention.prune_expired_heartbeats(isolated_session)
    assert pruned == 1
    assert await heartbeat_repo.latest_heartbeat(isolated_session, "old") is None
    assert await heartbeat_repo.latest_heartbeat(isolated_session, "fresh") is not None


def test_retention_and_alert_rules_registered_in_policy():
    perms = policy.load_permissions()
    assert policy.validate_scope_schema(perms) is None
    ret = perms["audit_retention"]
    assert ret["partition_by"] == "occurred_at" and ret["archive_after_days"] > 0
    assert audit_archive.ALERT_RULES_FILE.is_file()
    assert policy.BACKEND_ROOT.joinpath(ret["alert_rules_file"]).is_file()
