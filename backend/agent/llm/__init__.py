"""B10 · LLM 子包：由本目录 factory.py 衍生出的服务层。

刻意不在顶层 re-export factory 的符号：factory.py 会 import langchain_openai /
praisonaiagents（属 rag 依赖组），v2-only 环境不装这些包，顶层 import 会让
app.main 启动失败。需要时显式 `from agent.llm.service import llm_service`。
"""
