# 方案 C：用【B 方案的切块】预切块 data/，再喂给 praisonaiagents 以【未归一化】方式入库。
#
# 目的：与 A / B 形成干净的三路对比——
#   A = token 切块 + 未归一化   (praisonai_knowledge)
#   B = 字符切块 + 归一化       (mission)
#   C = 字符切块 + 未归一化     (praisonai_knowledge_c)   <- 本脚本产出
# 于是：A vs C 隔离「切块」变量；C vs B 隔离「归一化」变量（cosine 下应几乎一致）。
#
# 切块严格复刻 vector_store.py 的 VectorStoreService：
#   RecursiveCharacterTextSplitter(separators, chunk_size=200, chunk_overlap=20, length_function=len)
#   抽取与项目一致：PDF 用 PyPDFLoader（按页）、TXT 用 TextLoader。
# 预切块后每块写成一个 .txt，交给 praisonaiagents；chunk_size 撑到 1_000_000，
# chonkie 不会再二次切分，从而保证每文件 = 1 块，边界与 B 完全一致。
#
# 运行：python agent/build_scheme_c.py
import sys
from pathlib import Path

_AGENT_DIR = str(Path(__file__).resolve().parent)
_PROJ_ROOT = str(Path(__file__).resolve().parent.parent)
for _p in (_AGENT_DIR, _PROJ_ROOT):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from langchain_text_splitters import RecursiveCharacterTextSplitter
from utils.file_handler import pdf_loader, txt_loader, listdir_with_allowed_type
from settings import (
    separators, chunk_size, chunk_overlap, data_path, allow_knowledge_file_type,
    embedding_model, embedding_api_key, embedding_base_url,
)
from praisonaiagents import Agent, KnowledgeConfig
from agent.llm.factory import praison_llm as llm

PRECHUNK_DIR = Path(_PROJ_ROOT) / "data" / "_prechunked_c"
COLLECTION = "praisonai_knowledge_c"
CHROMA_DIR = str(Path(_PROJ_ROOT) / "data" / "chroma_db")

# 未归一化的 bge-m3（与方案 A 的 praisonai_rag.py 同源），litellm 需 openai/ 前缀。
EMBEDDER_CONFIG = {
    "provider": "openai",
    "config": {
        "model": f"openai/{embedding_model}",
        "api_key": embedding_api_key,
        "base_url": embedding_base_url,
    },
}


def _extract(path: str) -> list:
    if path.lower().endswith(".txt"):
        return txt_loader(path) or []
    if path.lower().endswith(".pdf"):
        return pdf_loader(path) or []
    return []


def prepare() -> int:
    # 清空旧预切块，避免遗留孤儿 .txt 导致集合里混入过期块
    if PRECHUNK_DIR.exists():
        for f in PRECHUNK_DIR.glob("*.txt"):
            f.unlink()
    PRECHUNK_DIR.mkdir(parents=True, exist_ok=True)

    splitter = RecursiveCharacterTextSplitter(
        separators=separators,
        chunk_size=chunk_size,
        chunk_overlap=chunk_overlap,
        length_function=len,
    )
    files = listdir_with_allowed_type(
        str(Path(_PROJ_ROOT) / data_path), tuple(allow_knowledge_file_type)
    )
    total = 0
    for p in files:
        docs = _extract(p)
        if not docs:
            continue
        chunks = splitter.split_documents(docs)
        for i, d in enumerate(chunks):
            text = d.page_content
            if not text.strip():
                continue
            (PRECHUNK_DIR / f"{Path(p).stem}__{i}.txt").write_text(text, encoding="utf-8")
            total += 1
    print(f"[预切块] 按 B 方案(字符级 200/20) 共生成 {total} 个块 -> {PRECHUNK_DIR}")
    return total


def build() -> None:
    n = prepare()
    if n == 0:
        print("[跳过] 未生成任何块")
        return
    # 复用 Agent 路径：它会把 KnowledgeConfig 正确转换为底层 dict（直接传 KnowledgeConfig
    # 对象给 Knowledge() 会因 `"version" in self._config` 失败）。chunk_size 撑到 1_000_000，
    # chonkie 不会再二次切分，保证每个预切块文件 = 1 块，边界与 B 完全一致。
    agent = Agent(
        name="SchemeC Agent",
        instructions="基于知识库内容作答。",
        llm=llm,
        knowledge=KnowledgeConfig(
            sources=[str(PRECHUNK_DIR)],
            embedder="openai",
            embedder_config=EMBEDDER_CONFIG,
            chunking_strategy="recursive",
            chunk_size=1_000_000,
            chunk_overlap=0,
            vector_store={
                "provider": "chroma",
                "config": {"collection_name": COLLECTION, "path": CHROMA_DIR},
            },
        ),
    )
    print(f"[建库] 触发索引（未归一化 bge-m3 -> {COLLECTION}）...")
    # 占位 query：触发索引（含 embedding + 入库）；答案本身无意义，忽略即可。
    agent.query("触发建库占位语句，无需回答。")
    print("[建库] 完成。")


if __name__ == "__main__":
    # build()
    print(_AGENT_DIR)
