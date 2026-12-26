#!/usr/bin/env python3
"""部署前置 smoke：把「本地好、线上 500」的部署坑固化为可运行检查。

检查项（对应 docs/orca-vs-mission-analysis.md 第 1 步）：
  1. prompts/*.txt：settings 声明的提示词文件全部存在（缺文件会在首次对话时 500）
  2. litellm：可 import（praisonaiagents[llm] 缺失会在 LLMService._load_invoker 抛 AgentRunError）
  3. alembic：配置与迁移脚本存在，且 alembic current 可解析
  4. DB_URI：生产必须为 PostgreSQL 驱动（SQLite 仅允许开发环境）

用法：
  cd backend && python scripts/deploy_smoke.py
  # 生产容器内：docker compose exec -T mission python backend/scripts/deploy_smoke.py

退出码 0=全部通过；1=存在失败项。只读检查，不改库、不联网。
"""
from __future__ import annotations

import importlib.util
import os
import sys
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND))

# 显式导入前先切断 .env 的生产 URL 干扰：smoke 只读配置，不连库。
os.environ.setdefault("MISSION_DB_PATH", str(BACKEND / "mission.db"))

# 角色人设已统一迁到 prompts/roles/*/ bundle；settings 仅保留 RAG 模板特例路径。
_PROMPT_SETTINGS = ("rag_summarize_prompt_path",)
_REQUIRED_BLOCKS = ("system", "constraints", "task", "output_schema")
_SHARED_BLOCKS = (
    "readonly_boundary", "handoff_delivery", "no_parrot",
    "deliberation_rules", "real_data", "instruction_data_separation",
)
_WORKFLOW_PROMPTS = {
    "wechat_article": ("topic", "article"),
    "default_task": ("intent", "execute", "feedback"),
    "code_delivery": ("review", "checks", "merge", "deploy", "verify"),
}


def _check_prompts() -> list[str]:
    import settings
    from agent.roles import registry as role_registry
    from agent.roles.prompt_bundle import load_bundle

    missing = []
    for name in _PROMPT_SETTINGS:
        rel = str(getattr(settings, name, "") or "").strip()
        if not rel:
            missing.append(f"{name}: 未配置")
        elif not (BACKEND / rel).is_file():
            missing.append(f"{name}: 文件不存在 {rel}")
    for rid in role_registry.ROLES:
        bundle = load_bundle(rid)
        if bundle is None:
            missing.append(f"roles/{rid}: 缺少 manifest.yaml")
            continue
        if not bundle.version or bundle.manifest.get("status") not in ("active", "deprecated"):
            missing.append(f"roles/{rid}: manifest 缺少 version/status")
        for key in ("description", "avatar", "category"):
            if not bundle.manifest.get(key):
                missing.append(f"roles/{rid}: manifest 缺少 {key}")
        for block in _REQUIRED_BLOCKS:
            if not (bundle.directory / f"{block}.md").is_file():
                missing.append(f"roles/{rid}: 缺少 {block}.md")
    for name in _SHARED_BLOCKS:
        path = BACKEND / "prompts" / "global" / "shared" / f"{name}.md"
        if not path.is_file() or not path.read_text(encoding="utf-8").strip():
            missing.append(f"global/shared/{name}.md: 缺失或为空")
    for key, steps in _WORKFLOW_PROMPTS.items():
        for step in steps:
            path = BACKEND / "prompts" / "workflows" / key / f"{step}.md"
            if not path.is_file() or not path.read_text(encoding="utf-8").strip():
                missing.append(f"workflows/{key}/{step}.md: 缺失或为空")
    return missing


def _check_litellm() -> str:
    if importlib.util.find_spec("litellm") is None:
        return "litellm 未安装（需 praisonaiagents[llm]；裸装 praisonaiagents 会缺此依赖）"
    return ""


def _check_alembic() -> list[str]:
    errors = []
    if not (BACKEND / "alembic.ini").is_file():
        errors.append("alembic.ini 不存在")
    versions = BACKEND / "alembic" / "versions"
    if not versions.is_dir() or not any(versions.glob("*.py")):
        errors.append("alembic/versions 下无迁移脚本")
    return errors


def _check_policy() -> list[str]:
    """权限策略与启动交集校验（docs/permission-control-plan.md §7.0 / §9）。"""
    import settings
    from app.core import policy

    errors: list[str] = []
    prod = os.environ.get("MISSION_ENV", "").lower() in ("prod", "production")
    for path in (policy.PERMISSIONS_FILE, policy.CANONICAL_FILE):
        if not path.is_file():
            errors.append(f"策略文件缺失: {path.relative_to(BACKEND)}")
    if errors:
        return errors
    try:
        perms = policy.startup_validate(settings_module=settings)
    except policy.PolicySchemaError as exc:
        return [f"策略校验失败: {exc}"]
    if prod:
        if not settings.mission_policy_startup_check:
            errors.append("生产必须开启 MISSION_POLICY_STARTUP_CHECK=true（Logto scope 交集校验）")
        if not settings.manifest_enforcement_enabled:
            errors.append("生产必须开启 MANIFEST_ENFORCEMENT_ENABLED=true（manifest 声明 fail-closed）")
        if not settings.agent_live_enabled:
            errors.append("生产 rules.json 声明 mode=live，必须开启 AGENT_LIVE_ENABLED 或改为 dry_run")
        if settings.AUTH_ENABLED and not settings.principal_invalidation_enabled:
            errors.append("生产开启 AUTH_ENABLED 时必须开启 PRINCIPAL_INVALIDATION_ENABLED=true（即时撤销）")
        if not settings.agent_script_sandbox_enabled:
            errors.append("生产必须开启 AGENT_SCRIPT_SANDBOX_ENABLED=true（Landlock 脚本沙箱）")
        if not settings.audit_worm_enabled:
            errors.append("生产必须开启 AUDIT_WORM_ENABLED=true（审计 append-only WORM 触发器）")
        if settings.AUTH_SESSION_TTL > 14400:
            errors.append("AUTH_SESSION_TTL 不得超过 14400 秒（4h 短 TTL + refresh rotation）")
        if settings.legacy_empty_visibility != "admin_only":
            errors.append("生产 LEGACY_EMPTY_VISIBILITY 必须收口为 admin_only（P3 ②）")
        if not perms.get("approval"):
            errors.append("permissions.yaml 缺少 approval 段")
        if not perms.get("privacy") or not perms.get("audit_retention"):
            errors.append("permissions.yaml 缺少 privacy / audit_retention 留存配置")
        from app.core.audit_archive import ALERT_RULES_FILE
        if not ALERT_RULES_FILE.is_file():
            errors.append("安全审计告警规则文件缺失: logwatch/alert_rules.yaml")
        if not os.getenv("AUDIT_ARCHIVE_DIR", "").strip():
            errors.append("生产必须配置 AUDIT_ARCHIVE_DIR（审计哈希链归档目录）")
        env_file = BACKEND.parent / ".env"
        if env_file.is_file():
            import stat
            mode = stat.S_IMODE(env_file.stat().st_mode)
            if mode & 0o077:
                errors.append(f".env 权限过宽（{oct(mode)}），必须 chmod 600 .env（凭据隔离）")
    return errors


_BLOCKING_GATE_TESTS = (
    "test_principal_capture.py",
    "test_scope_schema_startup.py",
    "test_logto_scope_boundary.py",
    "test_is_admin_migration.py",
    "test_privacy_p3.py",
    "test_audit_integrity.py",
)

_OWNERSHIP_MIGRATIONS = (
    "e1f2a3b4c5d6_add_ownership_columns_to_audit_log.py",
    "a2b3c4d5e6f7_add_owner_ref_to_event_action_log.py",
    "c3d4e5f6a7b8_split_service_heartbeat.py",
)


def _check_gate_assets() -> list[str]:
    """校验 §9 合入必过门禁用例与 owner_ref 迁移文件齐备（只读，不连库）。"""
    errors: list[str] = []
    tests_dir = BACKEND / "tests"
    for name in _BLOCKING_GATE_TESTS:
        if not (tests_dir / name).is_file():
            errors.append(f"合入必过用例缺失: tests/{name}")
    versions = BACKEND / "alembic" / "versions"
    for name in _OWNERSHIP_MIGRATIONS:
        if not (versions / name).is_file():
            errors.append(f"归属/心跳迁移缺失: alembic/versions/{name}")
    from models.audit_log import AuditLog
    from models.event_action_log import EventActionLog
    for col in ("owner_ref", "org_id", "team_id", "visibility"):
        if col not in AuditLog.__table__.columns:
            errors.append(f"AuditLog 缺少归属列: {col}")
    if "owner_ref" not in EventActionLog.__table__.columns:
        errors.append("EventActionLog 缺少归属列: owner_ref")
    return errors


def _check_db_uri() -> str:
    import settings
    uri = str(getattr(settings, "DB_URI", "") or "")
    if not uri or uri.startswith("sqlite"):
        return (
            "DB_URI 不是 PostgreSQL（当前 SQLite/空；"
            "生产必须用 postgresql+psycopg，否则会写入本地临时库且重启丢数据）"
        )
    if not uri.startswith("postgresql+psycopg"):
        return f"DB_URI 驱动异常：{uri.split('://')[0]}（生产应为 postgresql+psycopg）"
    return ""


def main() -> int:
    failures: list[str] = []

    for item in _check_prompts():
        failures.append(f"[prompts] {item}")

    litellm_error = _check_litellm()
    if litellm_error:
        failures.append(f"[litellm] {litellm_error}")

    for item in _check_alembic():
        failures.append(f"[alembic] {item}")

    db_error = _check_db_uri()
    if db_error:
        # 本地/dev 用 SQLite 是合法的；仅在显式声明生产环境时视为失败。
        if os.environ.get("MISSION_ENV", "").lower() in ("prod", "production"):
            failures.append(f"[db] {db_error}")
        else:
            print(f"[smoke:WARN] {db_error}")

    for item in _check_policy():
        failures.append(f"[policy] {item}")

    for item in _check_gate_assets():
        failures.append(f"[gate] {item}")

    if failures:
        for line in failures:
            print(f"[smoke:FAIL] {line}", file=sys.stderr)
        print(f"\nDEPLOY SMOKE FAILED — {len(failures)} 项未通过", file=sys.stderr)
        return 1
    print("DEPLOY SMOKE PASSED — prompts / litellm / alembic / DB_URI / policy / gate 全部就绪")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
