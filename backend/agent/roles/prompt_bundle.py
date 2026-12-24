"""Prompt bundle 加载与场景化渲染器（角色 prompt 资产的单一事实源）。

规范见 backend/prompts/_schema.md；迁移路线见 backend/prompts/PROMPT_ASSETS_PLAN.md。
纯标准库实现，无 DB / 网络 / 重依赖；无 bundle 时返回空串，由调用方回退旧文本。
"""
from __future__ import annotations

import hashlib
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

import settings as app_settings

_BUNDLES_ROOT = app_settings.backend_dir / "prompts"
_SHARED_ROOT = _BUNDLES_ROOT / "global" / "shared"
_WORKFLOWS_ROOT = _BUNDLES_ROOT / "workflows"
_BLOCK_ORDER = ("system", "constraints", "task", "output_schema", "examples")

# 进程内已加载的 prompt 资产版本登记表：ref -> ref@version。
# 角色 bundle 用 manifest.yaml 的 semver，公共约束/工作流节点用内容 sha256 前 8 位；
# 配合 RunTrace / audit_log 做「任意回答回溯到具体 prompt 版本」。
_LOADED_REFS: dict[str, str] = {}


def _record_ref(ref: str, version: str) -> str:
    value = f"{ref}@{version}"
    _LOADED_REFS[ref] = value
    return value


def _content_version(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()[:8]


def loaded_prompt_refs() -> list[str]:
    """返回本进程已加载的全部 prompt 资产 ref@version（稳定排序，供审计留痕）。"""
    return sorted(_LOADED_REFS.values())


@dataclass(frozen=True)
class PromptBundle:
    ref: str
    version: str
    manifest: dict[str, str]
    directory: Path


def _parse_manifest(path: Path) -> dict[str, str]:
    """解析扁平 key: value 的 manifest.yaml（避免为加载 prompt 引入 PyYAML）。"""
    out: dict[str, str] = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or ":" not in line:
            continue
        key, value = line.split(":", 1)
        out[key.strip()] = value.strip()
    return out


def load_bundle(role_id: str) -> PromptBundle | None:
    """加载角色 bundle；不存在时返回 None。"""
    directory = _BUNDLES_ROOT / "roles" / str(role_id or "").strip()
    manifest_path = directory / "manifest.yaml"
    if not manifest_path.is_file():
        return None
    manifest = _parse_manifest(manifest_path)
    return PromptBundle(
        ref=f"roles/{role_id}",
        version=manifest.get("version", "0.0.0"),
        manifest=manifest,
        directory=directory,
    )


def _read_block(directory: Path, block: str, scenario: str) -> str:
    """场景变体 <block>.<scenario>.md 优先，回退 <block>.md。"""
    for name in (f"{block}.{scenario}.md", f"{block}.md"):
        path = directory / name
        if path.is_file():
            return path.read_text(encoding="utf-8").strip()
    return ""


@lru_cache(maxsize=128)
def render(
    role_id: str,
    *,
    scenario: str = "deliberation",
    include_examples: bool = False,
    version: str | None = None,
) -> tuple[str, str]:
    """按固定块顺序渲染角色 prompt，返回 (prompt_text, prompt_ref@version)。

    examples 默认不注入以控 token；相同参数渲染结果字节一致，便于缓存与审计。
    """
    bundle = load_bundle(role_id)
    if bundle is None or (version is not None and bundle.version != version):
        return "", ""
    parts: list[str] = []
    for block in _BLOCK_ORDER:
        if block == "examples" and not include_examples:
            continue
        text = _read_block(bundle.directory, block, scenario)
        if text:
            parts.append(text)
    ref = _record_ref(bundle.ref, bundle.version)
    return "\n\n".join(parts), ref


@lru_cache(maxsize=128)
def chat_persona(role_id: str) -> str:
    """群聊/专家转交用自然人设（chat.md）；未配置时返回空串，由调用方回退完整渲染。"""
    bundle = load_bundle(role_id)
    if bundle is None:
        return ""
    path = bundle.directory / "chat.md"
    if not path.is_file():
        return ""
    _record_ref(f"roles/{role_id}/chat.md", _content_version(path))
    return path.read_text(encoding="utf-8").strip()


@lru_cache(maxsize=64)
def shared(name: str) -> str:
    """加载 global/shared/<name>.md 公共约束（单一事实源）。"""
    key = str(name or "").strip()
    path = _SHARED_ROOT / f"{key}.md"
    if not path.is_file():
        return ""
    _record_ref(f"global/shared/{key}", _content_version(path))
    return path.read_text(encoding="utf-8").strip()


@lru_cache(maxsize=128)
def workflow_prompt(workflow_key: str, step: str, *, shared_blocks: tuple[str, ...] = ()) -> str:
    """加载 workflows/<workflow_key>/<step>.md，按需追加 global/shared 约束。"""
    key = str(workflow_key or "").strip()
    sid = str(step or "").strip()
    path = _WORKFLOWS_ROOT / key / f"{sid}.md"
    parts: list[str] = []
    if path.is_file():
        _record_ref(f"workflows/{key}/{sid}", _content_version(path))
        parts.append(path.read_text(encoding="utf-8").strip())
    for name in shared_blocks:
        text = shared(name)
        if text:
            parts.append(text)
    return "\n\n".join(parts)


def clear_cache() -> None:
    """测试或运行时热更新后清空渲染缓存与版本登记表。"""
    render.cache_clear()
    chat_persona.cache_clear()
    shared.cache_clear()
    workflow_prompt.cache_clear()
    _LOADED_REFS.clear()
