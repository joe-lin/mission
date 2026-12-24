"""提示词加载器：角色人设统一走 prompts/roles/*/ bundle，RAG 模板保留 {input}/{context} 特例。"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.append(str(Path(__file__).parent.parent))

from agent.roles.prompt_bundle import render
from settings import rag_summarize_prompt_path
from utils.path_tool import get_abs_path
from utils.logger_handler import logger


def _load_role(role_id: str) -> str:
    text, _ = render(role_id, scenario="deliberation")
    if not text:
        raise ValueError(f"未找到角色 prompt bundle: roles/{role_id}")
    return text


def load_product_expert_prompt() -> str:
    return _load_role("product_expert")


def load_data_analyst_prompt() -> str:
    return _load_role("data_analyst")


def load_senior_engineer_prompt() -> str:
    return _load_role("senior_engineer")


def load_senior_counsel_prompt() -> str:
    return _load_role("senior_counsel")


def load_senior_reviewer_prompt() -> str:
    return _load_role("senior_reviewer")


def load_ui_designer_prompt() -> str:
    return _load_role("ui_designer")


def load_researcher_prompt() -> str:
    return _load_role("researcher")


def load_rag_prompts() -> str:
    try:
        rag_prompt_path = get_abs_path(rag_summarize_prompt_path)
    except KeyError as e:
        logger.error(f"[load_rag_prompts]在settings配置项中没有 rag_summarize_prompt_path 配置项")
        raise e
    try:
        return Path(rag_prompt_path).read_text(encoding="utf-8")
    except Exception as e:
        logger.error(f"[load_rag_prompts]解析RAG提示词出错，{str(e)}")
        raise e


if __name__ == "__main__":
    print(load_researcher_prompt())
