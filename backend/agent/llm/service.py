"""B10 · LLM 服务：由同目录 `factory.py` 衍生，不重写模型构造。

衍生边界：factory.py 继续只负责产出 `praison_llm` / `chat_model` /
`embed_model` 这些实例；本模块补上「服务」该有的三件事：

1. **外部 API 调用登记**（10.2 / 9.2 B10 前置）：endpoint、模型、出域范围、
   超时与重试策略集中暴露在 `describe()`，授权前可逐项核对。
2. **dry_run 总闸 + 延迟加载**：默认不联网，也不 import factory.py。
   factory.py 依赖 langchain_openai / praisonaiagents（rag 依赖组），
   只装 `.[v2]` 的部署若不延迟加载，app.main 会直接启动失败。
3. **调用摘要脱敏**：`invoke()` 只回文本；异常文案与审计摘要都不含 API key。

真实调用入口只有 `invoke(prompt, mode=LIVE)`；同步阻塞，由 runner 放线程池。
"""
from __future__ import annotations

from typing import Callable

import settings as app_settings
from agent.runtime.contracts import AgentRunError, RunMode

Invoker = Callable[[str], str]


class LLMService:
    """单例见模块尾 `llm_service`；`invoker` 仅供测试 / 评测注入假后端。"""

    def __init__(
        self,
        *,
        backend: str | None = None,
        timeout: int | None = None,
        max_retries: int | None = None,
        invoker: Invoker | None = None,
    ) -> None:
        self.backend = backend or app_settings.agent_llm_backend
        self.timeout = app_settings.agent_llm_timeout if timeout is None else timeout
        self.max_retries = (
            app_settings.agent_llm_max_retries if max_retries is None else max_retries
        )
        self._invoker = invoker

    def describe(self) -> dict:
        """授权前登记信息：出域范围 / endpoint / 超时 / 重试。绝不返回密钥。"""
        if self.backend == "praison":
            model = app_settings.praison_chat_model
            base_url = app_settings.praison_base_url
        elif self.backend == "langchain":
            model = app_settings.chat_model
            base_url = app_settings.chat_base_url
        else:
            model, base_url = "", ""
        call_target = (
            "praison_llm.get_response" if self.backend == "praison"
            else "chat_model.invoke" if self.backend == "langchain"
            else "(未登记)"
        )
        return {
            "backend": self.backend,
            "model": model,
            "base_url": base_url,
            "timeout_s": self.timeout,
            "max_retries": self.max_retries,
            "max_calls_per_run": self.max_retries + 1,
            # 如实登记实际调用链：runner 的 live 路径只经 invoke(LIVE)，
            # 不 import agent.agent_factory（避免其模块级发布/联网工具副作用）。
            "call_chain": f"LLMService.invoke(LIVE) → agent.llm.factory.{call_target}",
            "readonly": (
                "只读 Agent：指令前缀 + 空工具集；不加载发布 / 联网工具；"
                "D4 逐角色 RunSpec 复用 prompts/*.txt 文本，同样只读"
            ),
            "deliberation": (
                "D4 动态议事逐角色 RunSpec(agent_name=...) 亦只经 LLMService.invoke(LIVE)；"
                "角色指令来自 backend/prompts/*.txt 纯文本，不 import agent.agent_factory；"
                "不新增表，生成结果写已有 discussion_item / mission_consensus"
            ),
            "egress": "仅 prompt 文本出域至登记的 LLM endpoint；不带数据库行、不带密钥",
            "key_configured": bool(
                app_settings.praison_api_key or app_settings.chat_api_key
            ),
            # ④ C：启动期 key 存在性校验（只布尔，不回值）+ 轻量轮换台账登记。
            "key_presence": self._key_presence(),
            "rotation_ledger": self._ledger_info(),
        }

    @staticmethod
    def _key_presence() -> dict:
        """④ C：只读 key 存在性（布尔），绝不返回密钥值。"""
        from agent.llm import key_ledger

        return key_ledger.check_key_presence()

    @staticmethod
    def _ledger_info() -> dict:
        """④ C：轮换台账登记信息（条目数 / 落点状态 / 约束）。"""
        from agent.llm import key_ledger

        return key_ledger.ledger_info()

    @staticmethod
    def _coerce(raw) -> str:
        """PraisonAI / LangChain 的 str / generator / message 统一收敛为纯文本。"""
        if raw is None:
            return ""
        if isinstance(raw, str):
            return raw
        content = getattr(raw, "content", None)
        if content is not None:
            return str(content)
        if hasattr(raw, "__iter__") and not isinstance(raw, (dict, list, tuple, bytes)):
            return "".join(str(chunk) for chunk in raw)
        return str(getattr(raw, "raw", None) or raw)

    @staticmethod
    def _scrub(text: str) -> str:
        """异常可能回显请求头；落日志前抹掉任何密钥字面量。"""
        for secret in (app_settings.praison_api_key, app_settings.chat_api_key):
            if secret:
                text = text.replace(secret, "***")
        return text

    def _load_invoker(self) -> Invoker:
        if self._invoker is not None:
            return self._invoker
        if self.backend not in ("praison", "langchain"):
            raise AgentRunError(f"未知 LLM backend: {self.backend}")
        try:
            from agent.llm import factory
        except ImportError as exc:
            raise AgentRunError(
                "LLM 后端依赖未安装：请在 backend/ 执行 pip install '.[rag]'"
            ) from exc

        if self.backend == "praison":
            llm = factory.praison_llm
            return lambda prompt: self._coerce(llm.get_response(prompt))
        chat = factory.chat_model
        return lambda prompt: self._coerce(chat.invoke(prompt))

    def invoke(self, prompt: str, mode: RunMode = RunMode.DRY_RUN) -> str:
        """dry_run 恒不联网；live 按登记的重试策略调用 factory.py 产出的模型。"""
        if mode is RunMode.DRY_RUN:
            return f"[dry_run] 未发起真实 LLM 调用（prompt {len(prompt)} 字）"
        call = self._load_invoker()
        last: Exception | None = None
        for _ in range(self.max_retries + 1):
            try:
                return call(prompt)
            except Exception as exc:  # noqa: BLE001 - 重试后统一收敛为业务错误
                last = exc
        detail = f"{type(last).__name__}: {last}" if last else "未知错误"
        raise AgentRunError(
            f"LLM 调用失败（已重试 {self.max_retries} 次）: {self._scrub(detail)}"
        )


llm_service = LLMService()
