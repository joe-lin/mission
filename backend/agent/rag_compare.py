# 三路入库方案对比（同检索管线，单变量）：同一套项目检索/重排/回答管线，查三个集合。
#
# 三个集合（都在 data/chroma_db，hnsw:space=cosine）：
#   A = praisonai_knowledge（1315 块）：token 级 chonkie 切块、bge-m3【未归一化】。
#   B = mission（400 块）          ：字符级 RecursiveCharacterTextSplitter(200/20+中文分隔符)、【归一化】。
#   C = praisonai_knowledge_c（399 块）：与 B 完全相同的【字符切块】、但经 praisonaiagents 以【未归一化】入库。
#
# 设计：cosine 下归一化是恒等变换，故：
#   - A vs C ：同未归一化，只差切块（token vs 字符）→ 隔离“切块”变量；
#   - C vs B ：同字符切块，只差归一化（未归一 vs 归一）→ 隔离“归一化”变量（应几乎一致）。
#
# 实现：复用项目 rag_service 的检索（HyDE+向量+词法+bge 重排）与 kimi 回答，
# 仅在构造 VectorStoreService 前临时切换 rag.vector_store.collection_name 来分别打开三个集合。
#
# 运行：python agent/rag_compare.py            # 跑下方 TEST_QUERIES
#       python agent/rag_compare.py "问题1" "问题2"   # 自定义问题
import sys
from pathlib import Path

_AGENT_DIR = str(Path(__file__).resolve().parent)
_PROJ_ROOT = str(Path(__file__).resolve().parent.parent)
for _p in (_AGENT_DIR, _PROJ_ROOT):
    if _p not in sys.path:
        sys.path.insert(0, _p)

# rag_service.py 里 `from model.factory import ...` 是失效旧路径（本仓库只有 agent/llm/factory.py）。
# 不修改项目文件，这里把 model.factory 映射到真实的 agent.llm.factory，使 rag_service 可正常导入。
import types as _types
import agent.llm.factory as _alf
_model_factory = _types.ModuleType("model.factory")
_model_factory.chat_model = _alf.chat_model
_model_factory.hyde_chat_model = _alf.hyde_chat_model
sys.modules.setdefault("model.factory", _model_factory)

import rag.vector_store as vs_mod
from rag.rag_service import RagSummarizeService
from settings import collection_name as _DEFAULT_COLLECTION  # 仅用于恢复

SCHEMES = [
    ("A", "praisonai_knowledge",    "token切块 / 未归一化"),
    ("B", "mission",               "字符切块 / 归一化"),
    ("C", "praisonai_knowledge_c", "字符切块 / 未归一化(同B切块)"),
]

# 评测问题集：覆盖 概念/对比、具体术语、事实查找、用例、总结 等不同类型。
TEST_QUERIES = [
    "OceanBase 一体化架构相比传统多套数据库架构有什么优势？",
    "湖库一体方案是什么？请说明其核心思路。",
    "OceanBase 在 AI 和 RAG 场景下有哪些落地应用案例？",
    "OceanBase 的向量能力支持哪些数据类型和搜索方式？",
    "OceanBase 能承载多大的瞬时写入流量（TPS）？如何应对脉冲流量？",
    "请总结 OceanBase 向量能力与 AI 应用案例集的核心内容。",
]


def main() -> None:
    queries = sys.argv[1:] or TEST_QUERIES

    # 复用项目检索/回答管线，分别打开三个集合（构造时读取 collection_name）。
    svcs = {}
    for tag, coll, desc in SCHEMES:
        vs_mod.collection_name = coll
        svcs[tag] = (desc, RagSummarizeService())
    vs_mod.collection_name = _DEFAULT_COLLECTION

    for q in queries:
        print("\n" + "=" * 72)
        print("QUERY:", q)
        for tag, coll, desc in SCHEMES:
            desc, svc = svcs[tag]
            try:
                ans = svc.rag_summarize(q)
            except Exception as e:
                ans = f"[{tag} 查询失败] {type(e).__name__}: {e}"
            print(f"\n--- [{tag}] {desc} ---\n{ans}")
        print("\n(比对：A vs C 看切块差异；C vs B 看归一化差异)")


if __name__ == "__main__":
    main()
