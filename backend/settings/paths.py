# -*- coding: utf-8 -*-
"""统一路径解析入口（P0/P1）。

设计原则（对齐 praisonaiagents 官方 storage-paths 文档）：
- 官方已定义语义的数据（memory / cache / runs / learn / sessions / knowledge 等）
  直接复用 ``praisonaiagents.paths``，不自建重名 helper，避免两套语义冲突；
- 官方未覆盖的 mission 专属数据（主库、日志、产物、附件、记忆、指纹）
  集中在本模块的「单一数据根」下定义，可用独立 env 覆盖；
- 全局路径遵循官方 ``PRAISONAI_HOME`` / XDG 约定。

数据根与向后兼容（P1 迁移的关键）：
- 数据根由 ``MISSION_DATA_DIR`` 指定，默认 ``backend/data``；
- 迁移前：新位置不存在、旧位置存在 → helper 自动返回旧位置（零行为变化）；
- 迁移后：``scripts/migrate_to_data_root.py`` 把数据搬到新位置，并将旧路径
  替换为指向新位置的符号链接；helper 检测到 symlink 即返回新位置；
- 因此「搬数据 + 建软链」对应用完全透明，无需改代码或 .env 即可切换。
- 任一路径可用 ``MISSION_<X>_DIR`` 独立覆盖，优先级高于数据根。

约定：其它模块只读本模块，不要再各自拼路径。
"""
from __future__ import annotations

import os
from pathlib import Path


def _official():
    """延迟导入官方 paths：settings 被全项目 import，不能顶层强依赖第三方库。"""
    from praisonaiagents import paths
    return paths


def _backend_dir() -> Path:
    # 延迟 import 避免与 settings/__init__ 形成循环依赖。
    from settings import backend_dir
    return Path(backend_dir)


def _env(name: str, default: str = "") -> str:
    return os.getenv(name, default).strip()


def _has_content(path: Path) -> bool:
    """判断路径是否「有数据」。目录看是否有条目，文件看是否存在。"""
    try:
        if path.is_dir():
            return any(path.iterdir())
        return path.exists()
    except OSError:
        return False


def _pick(new: Path, old: Path) -> Path:
    """在新旧位置间选择：已迁移（旧为软链）或新位置有数据 → 用新；否则用旧。

    这样迁移脚本只要「搬数据 + 建软链」，应用无需任何改动即可切换，
    迁移前也保持原行为，从而做到零错误。
    """
    if old.is_symlink():
        return new
    if _has_content(new):
        return new
    return old


def _env_dir(env_name: str, new: Path, old: Path) -> Path:
    override = _env(env_name)
    if override:
        p = Path(override).expanduser()
        return p if p.is_absolute() else _backend_dir() / p
    # 显式设置了数据根 = 运维明确要切到新位置，无条件用 new（不 fallback）。
    if _env("MISSION_DATA_DIR"):
        return new
    return _pick(new, old)


# ── 复用官方 helper（全局路径，语义完全匹配）────────────────────────────
# 用薄包装而非直接赋值，保证只有真正调用时才 import praisonaiagents。
def get_data_dir() -> Path:
    return _official().get_data_dir()


def get_config_dir() -> Path:
    return _official().get_config_dir()


def get_state_dir() -> Path:
    return _official().get_state_dir()


def get_sessions_dir() -> Path:
    return _official().get_sessions_dir()


def get_cache_dir() -> Path:
    return _official().get_cache_dir()


def get_memory_dir() -> Path:
    return _official().get_memory_dir()


def get_learn_dir() -> Path:
    return _official().get_learn_dir()


def get_runs_dir() -> Path:
    return _official().get_runs_dir()


def get_snapshots_dir() -> Path:
    return _official().get_snapshots_dir()


def get_workflows_dir() -> Path:
    return _official().get_workflows_dir()


def get_summaries_dir() -> Path:
    return _official().get_summaries_dir()


def get_storage_dir() -> Path:
    return _official().get_storage_dir()


def get_checkpoints_dir() -> Path:
    return _official().get_checkpoints_dir()


def get_plugins_dir() -> Path:
    return _official().get_plugins_dir()


def get_skills_dir() -> Path:
    return _official().get_skills_dir()


# ── 项目本地 helper：显式锚定 backend_dir，不用官方默认的 cwd ────────────
# 官方 get_project_*_dir 的实现就是 base/.praisonai/<子目录>，无额外逻辑。
# 这里用 backend_dir 直接拼出相同结果，避免无第三方库环境（测试/CI）下无法调用；
# 语义与 praisonaiagents.paths.get_project_*_dir(backend_dir) 完全一致。
def get_project_data_dir() -> Path:
    return _env_dir(
        "MISSION_PRAISONAI_DIR",
        mission_data_dir() / "praisonai",
        _backend_dir() / ".praisonai",
    )


def get_project_knowledge_dir() -> Path:
    return get_project_data_dir() / "knowledge"


def get_project_sessions_dir() -> Path:
    return get_project_data_dir() / "sessions"


# ── mission 专属路径（官方规范未覆盖，集中在此定义）────────────────────
def mission_data_dir() -> Path:
    """统一数据根：向量库、备份、账本、日志、产物、附件、记忆、指纹。"""
    override = _env("MISSION_DATA_DIR")
    if override:
        p = Path(override).expanduser()
        return p if p.is_absolute() else _backend_dir() / p
    return _backend_dir() / "data"


def mission_db_path() -> Path:
    """业务主库（SQLite）；生产走 MISSION_DB_URL，此值仅 SQLite 场景使用。"""
    from settings import db_path
    return Path(db_path)


def logs_dir() -> Path:
    return _env_dir("MISSION_LOGS_DIR", mission_data_dir() / "logs", _backend_dir() / "logs")


def output_dir() -> Path:
    """绘本等业务产物输出根。"""
    return _env_dir("MISSION_OUTPUT_DIR", mission_data_dir() / "output", _backend_dir() / "output")


def picture_book_output_dir() -> Path:
    """绘本 storycraft 会话/图片产物根（历史上在 picture_book/output）。"""
    legacy = _backend_dir() / "app/workflows/picture_book/output"
    return _env_dir("MISSION_PICTURE_OUTPUT_DIR", output_dir() / "picture_book", legacy)


def attachments_dir() -> Path:
    """CLI Agent 附件临时落盘目录。

    官方 knowledge/ 是向量库，语义不同；这里单独定义。
    注意：CLI Agent 只能访问 cwd 及其子目录，若改到 cwd 之外需同步评估。
    """
    return _env_dir(
        "MISSION_ATTACHMENTS_DIR",
        mission_data_dir() / "attachments",
        Path.cwd() / ".mission-attachments",
    )


def memory_dir() -> Path:
    """mission 自有按用户隔离的长期/短期记忆根（原 .mission/memory）。"""
    return _env_dir(
        "MISSION_MEMORY_DIR",
        mission_data_dir() / "memory",
        _backend_dir() / ".mission/memory",
    )


def rag_state_dir() -> Path:
    """RAG 运行状态（指纹文件等），原散落在 rag/ 下。"""
    return _env_dir("MISSION_RAG_STATE_DIR", mission_data_dir() / "rag_state", _backend_dir() / "rag")


def prompt_dir() -> Path:
    return _backend_dir() / "prompts"


def prompts_path(name: str) -> Path:
    return prompt_dir() / name


def md5_store_path() -> Path:
    """RAG 已处理文件指纹；新位置 data/rag_state/md5.txt，旧位置 rag/md5.txt。"""
    from settings import md5_hex_store
    legacy = Path(md5_hex_store)
    legacy = legacy if legacy.is_absolute() else _backend_dir() / legacy
    return _pick(rag_state_dir() / "md5.txt", legacy)


def resolve(value: str | os.PathLike) -> Path:
    """把配置里的相对路径锚定到 backend_dir；绝对路径原样返回。

    注意：这是通用相对路径解析（用于 prompts 等静态资源），不走数据根；
    数据类路径请使用上面各专用 helper。
    """
    p = Path(value).expanduser()
    return p if p.is_absolute() else _backend_dir() / p
