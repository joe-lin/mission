# 改造：把项目实际在用的 chat / embedding / rerank 模型与知识路径接入 praisonaiagents 的 RAG。
import sys
from pathlib import Path

# 让本脚本能 import 同项目的 agent.llm.factory / settings 等模块（factory 内部也会读 settings/.env）。
# agent/ 与后端根都加入，保证 `import agent.llm.factory` / `import settings` 都能解析。
_AGENT_DIR = str(Path(__file__).resolve().parent)
_PROJ_ROOT = str(Path(__file__).resolve().parent.parent)
for _p in (_AGENT_DIR, _PROJ_ROOT):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from praisonaiagents import Agent, KnowledgeConfig

# chat 模型：复用项目统一配置的 praison_llm（阿里云百炼千问，含 timeout=600 与正确 key/base_url）。
# 不传 model= 会让 Agent 回落到库默认 gpt-4o-mini（OpenAI 免费层，额度已耗尽）→ 报 Free quota exhausted。
from agent.llm.factory import praison_llm as llm

# 项目在用的 embedding / rerank 模型与知识路径（全部来自 settings，最终读自 .env）。
from settings import (
    embedding_model, embedding_api_key, embedding_base_url,
    rerank_model, k
)
from settings.paths import mission_data_dir

# embedding 走项目在用的 SiliconFlow bge-m3（OpenAI 兼容接口）。
# 关键：litellm 无法从 "BAAI/bge-m3" 推断 provider，必须加 "openai/" 前缀，
# 否则报 "LLM Provider NOT provided"（已实证：加前缀后 litellm 能正常解析）。
# adapter 会把 base_url 当作 api_base 透传给 litellm，api_key 也会带上。
EMBEDDER_CONFIG = {
    "provider": "openai",
    "config": {
        "model": f"openai/{embedding_model}",   # "openai/BAAI/bge-m3"
        "api_key": embedding_api_key,
        "base_url": embedding_base_url,
    },
}

# 知识文件目录：统一锚定到 settings.backend_dir/data，避免随启动 cwd 漂移。
KNOWLEDGE_DIR = str(mission_data_dir())

# Advanced RAG - full retrieval pipeline
agent = Agent(
    name="Research Agent",
    instructions="Answer with citations from research papers",
    model=llm,                                            # chat 模型（项目千问）
    knowledge=KnowledgeConfig(
        sources=[KNOWLEDGE_DIR],                           # 知识文件路径（项目 data/）
        embedder="openai",                                 # 与下方 embedder_config.provider 一致
        embedder_config=EMBEDDER_CONFIG,                   # 项目在用的 embedding 模型
        retrieval_k=k,                                     # 与 settings.k 一致
        rerank=True,                                       # 开启重排
        rerank_model=rerank_model,                         # 项目在用的 bge-reranker-v2-m3
        # 注意：praisonaiagents 内置 reranker 仅注册了关键词型 "simple"，
        # named reranker 缺失时 _rerank 会静默回退原顺序（不崩溃）；真正调用
        # SiliconFlow /rerank 的 bge 重排在 rag/rag_service.py 中实现。
        chunking_strategy="recursive",
        chunk_size=200,
        chunk_overlap=20,
        # 向量库持久化：显式锚定到后端 data/chroma_db（与项目主 RAG 同目录便于查找），
        # 但 collection 名用独立的 "praisonai_knowledge"，避免污染主 RAG 的 "mission" 集合。
        # 不显式配时，库默认落到「运行时 cwd 下的 .praisonai/knowledge/chroma」，
        # 会随启动目录漂移且难找，故这里写死。
        vector_store={
            "provider": "chroma",
            "config": {
                "collection_name": "praisonai_knowledge",
                "path": str(mission_data_dir() / "chroma_db"),
            },
        },
    ),
)

# Get structured result with citations
result = agent.query("湖库一体方案?")
print(result)
