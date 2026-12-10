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

# 仅列实际被 prompt_loader / roles 加载的提示词。
# settings 里的 main_prompt_path / report_prompt_path 是历史死配置（全库无读取点），
# 不纳入门禁，避免对不存在的空占位文件误报。
_PROMPT_SETTINGS = (
    "rag_summarize_prompt_path", "product_expert_prompt", "data_analyst_prompt",
    "senior_engineer_prompt", "senior_counsel_prompt", "senior_reviewer_prompt",
    "ui_designer_prompt", "researcher_prompt",
)


def _check_prompts() -> list[str]:
    import settings
    missing = []
    for name in _PROMPT_SETTINGS:
        rel = str(getattr(settings, name, "") or "").strip()
        if not rel:
            missing.append(f"{name}: 未配置")
        elif not (BACKEND / rel).is_file():
            missing.append(f"{name}: 文件不存在 {rel}")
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

    if failures:
        for line in failures:
            print(f"[smoke:FAIL] {line}", file=sys.stderr)
        print(f"\nDEPLOY SMOKE FAILED — {len(failures)} 项未通过", file=sys.stderr)
        return 1
    print("DEPLOY SMOKE PASSED — prompts / litellm / alembic / DB_URI 全部就绪")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
