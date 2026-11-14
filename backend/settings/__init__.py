# -*- coding: utf-8 -*-
"""运行时配置：环境变量 / .env 的**唯一**读取入口。
load_dotenv() 在本包首次导入时执行一次，路径显式锚定 backend/.env，不依赖进程 cwd：
    - 本地开发：读 backend/.env
    - 部署环境（CloudBase Run）：读进程环境变量，无 .env 也不报错（不覆盖已有环境变量）

约定：任何模块都不得再裸调 os.getenv()，新增配置项一律加到这里。
"""
from __future__ import annotations
import os
import logging
from pathlib import Path
from dotenv import load_dotenv
logger = logging.getLogger("mission.settings")

# 三层根口径（A-PLAN.md 9.5 ⑤，全文唯一事实源）：
#   mission/ = 整个项目根、frontend/ = 前端根、backend/ = 后端根。
# 本模块所在的 backend/ 即后端根，也是 alembic.ini 的 prepend_sys_path=. 的 cwd。
# .env 与 mission.db 都落在后端根下；显式传路径，避免依赖进程 cwd。
backend_dir = Path(__file__).resolve().parent.parent  # settings/ 的上一级才是后端根 backend/
repo_root = backend_dir.parent                        # 项目根 mission/
load_dotenv(str(backend_dir / ".env"))

# 兼容旧变量名：root_dir 的语义是后端根 backend/，不是项目根 mission/。
root_dir = backend_dir
_db_path_raw = os.getenv("MISSION_DB_PATH")
if _db_path_raw and not Path(_db_path_raw).is_absolute():
    # 相对路径一律相对 backend/ 解析，而不是随启动目录漂移。
    _db_path_raw = str((backend_dir / _db_path_raw).resolve())
db_path = _db_path_raw or str(backend_dir / "mission.db")

DB_URI = "sqlite+aiosqlite:///" + db_path
SYNC_DB_URI = "sqlite:///" + db_path


def _get(name: str, default: str = "") -> str:
    return os.getenv(name, default)


def _bool(name: str, default: bool = False) -> bool:
    v = os.getenv(name)
    if v is None:
        return default
    return v.strip().lower() in ("1", "true", "yes", "y", "on")


def _int(name: str, default: int = 0) -> int:
    raw = os.getenv(name)
    if raw is None or raw.strip() == "":
        return default
    return int(raw)


# ==================== 日志 ====================
LOG_LEVEL = _get("LOG_LEVEL", "INFO").upper()



chat_model = _get("CHAT_MODEL", "")
chat_api_key = _get("CHAT_API_KEY", "")
chat_base_url = _get("CHAT_BASE_URL", "")


praison_chat_model = _get("PRAISON_CHAT_MODEL", "")
praison_api_key = _get("PRAISON_API_KEY", "")
praison_base_url = _get("PRAISON_BASE_URL", "")

embedding_model = _get("EMBEDDING_MODEL", "")
embedding_api_key = _get("EMBEDDING_API_KEY", "")
embedding_base_url = _get("EMBEDDING_BASE_URL", "")

# 向量库
collection_name = "mission"
persist_directory = "data/chroma_db"
k = 6
# 检索后重排：向量召回 candidate_k 条候选，再用交叉编码器 rerank 取前 k 条。
# 基础 bi-encoder 对“问句 vs 密集事实清单”类查询排序偏弱，reranker 可显著纠正。
rerank_model = _get("RERANK_MODEL", "BAAI/bge-reranker-v2-m3")
candidate_k = _int("CANDIDATE_K", 20)
# HyDE：检索前先用 LLM 生成“假设性答案”作为检索嵌入，弥补 bi-encoder
# 对“抽象问句 vs 密集事实清单”匹配弱的短板。可设 HYDE_ENABLED=false 关闭。
hyde_enabled = _bool("HYDE_ENABLED", True)
data_path = "data"
md5_hex_store = "rag/md5.txt"
allow_knowledge_file_type = ["txt","pdf"]

chunk_size = 200
chunk_overlap = 20
separators = ["\n\n", "\n", "。", ".","?","？","!", "；"," ",""]

#prompts
main_prompt_path = "prompts/main_prompt.txt"
rag_summarize_prompt_path = "prompts/rag_summarize.txt"
report_prompt_path = "prompts/report_prompt.txt"
product_expert_prompt = "prompts/product_expert.txt"
data_analyst_prompt = "prompts/data_analyst.txt"
senior_engineer_prompt = "prompts/senior_engineer.txt"
senior_counsel_prompt = "prompts/senior_counsel.txt"
senior_reviewer_prompt = "prompts/senior_reviewer.txt"
ui_designer_prompt = "prompts/ui_designer.txt"
researcher_prompt = "prompts/researcher.txt"