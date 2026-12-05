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

import json
import time
from dataclasses import dataclass, field
from typing import Any, Callable

import settings as app_settings
from agent.runtime.contracts import AgentRunError, RunMode
from app.core.logging import get_logger

# 复用项目统一的结构化日志器（mission.api）：它已配好 stdout handler + INFO 级别。
# 上一轮误用 logging.getLogger(__name__)（agent.llm.service 无 handler、继承 root
# 的 WARNING），导致 info 摘要被过滤、控制台看不到——这里改正（独立评审后修复）。
logger = get_logger()

Invoker = Callable[[str], Any]


@dataclass
class LLMCallResult:
    """一次真实调用的正文 + 用量（#6 成本采集；注入的假后端可只返回 str）。"""
    text: str
    usage: dict = field(default_factory=dict)


class LLMService:
    """单例见模块尾 `llm_service`；`invoker` 仅供测试 / 评测注入假后端。"""

    def __init__(
        self,
        *,
        backend: str | None = None,
        timeout: int | None = None,
        max_retries: int | None = None,
        invoker: Invoker | None = None,
        tools_invoker=None,
        verbose: bool | None = None,
    ) -> None:
        self.backend = backend or app_settings.agent_llm_backend
        self.timeout = app_settings.agent_llm_timeout if timeout is None else timeout
        self.max_retries = (
            app_settings.agent_llm_max_retries if max_retries is None else max_retries
        )
        # verbose=None 走 settings；默认 False = 关掉 PraisonAI 的两遍 Rich 打印，
        # 改由 invoke() 用标准 logging 打一条摘要（单次、脱敏）。
        self.verbose = app_settings.agent_llm_verbose if verbose is None else verbose
        self._invoker = invoker
        self._tools_invoker = tools_invoker  # 工具循环的可注入调用体（测试 / 特殊后端）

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
                "D4/D8 只读链路：指令前缀 + 空工具集，不加载发布 / 联网工具；"
                "P1 Mission 对话经 invoke_with_tools 单独挂载 web_search（联网检索），"
                "由模型自主判断调用；发布工具始终不加载"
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
    def _normalize_usage(raw: Any) -> dict:
        """把 praison TokenUsage / langchain usage_metadata 统一为三个规范字段。

        只取计数，不取价格：模型单价随供应商变动，金额换算留给交付视图标注口径。
        底层未返回用量时返回空 dict（不伪造 0，避免把「未采集」误读成「零消耗」）。
        """
        if not raw:
            return {}
        if isinstance(raw, (tuple, list)) and len(raw) == 2 and isinstance(raw[1], dict):
            raw = raw[1]
        to_dict = getattr(raw, "to_dict", None)
        if callable(to_dict):
            raw = to_dict()
        if isinstance(raw, dict):
            prompt = raw.get("prompt_tokens", raw.get("input_tokens"))
            completion = raw.get("completion_tokens", raw.get("output_tokens"))
            total = raw.get("total_tokens")
        else:
            prompt = getattr(raw, "prompt_tokens", None) or getattr(raw, "input_tokens", None)
            completion = getattr(raw, "completion_tokens", None) or getattr(raw, "output_tokens", None)
            total = getattr(raw, "total_tokens", None)
        if prompt is None and completion is None and total is None:
            return {}
        prompt = int(prompt or 0)
        completion = int(completion or 0)
        return {
            "prompt_tokens": prompt,
            "completion_tokens": completion,
            "total_tokens": int(total) if total is not None else prompt + completion,
        }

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
            # verbose=False：关掉库内「Generating 面板 + Response 面板」两遍打印，
            # 避免同一份回答打印两次；耗时摘要由 invoke() 统一打一次。
            # return_token_usage=True：库所有出口统一返回 (text, TokenUsage)。
            # 假后端 / 旧版本仍可能返回纯 str，normalize 对两者都安全。
            def _praison(prompt: str) -> LLMCallResult:
                # stream=False 是 token 采集的必要条件：praison 默认 stream=True，
                # 流式路径会把 final_response 重构成只含 choices 的裸 dict（丢弃顶层
                # usage），且 _final_llm_response 未赋值 → return_token_usage 返回全 0。
                # 实测同 prompt：stream=False 得 17/45/62，stream=True 得 0/0/0。
                # 正文不受影响（非流式返回完整文本，只是一遍性输出，无 Rich 双打印）。
                res = llm.get_response(
                    prompt, verbose=self.verbose, return_token_usage=True,
                    stream=False,
                )
                if isinstance(res, tuple) and len(res) == 2:
                    text, usage = res
                    normalized = self._normalize_usage(usage)
                    # 全 0 也视为未采到（praison stream=True 的已知缺陷）；_normalize_usage
                    # 对全 0 TokenUsage 返回 truthy 的 0 字典，故须显式判空。
                    if not normalized or not any(normalized.values()):
                        # 兜底：库内部 _track_token_usage 把用量存进 last_token_metrics。
                        # 注意该字段是实例级、并发下可能被后一次调用覆盖；stream=False
                        # 为正常路径，此处仅兜底老版本 / 非常规出口，不作为主数据源。
                        fallback = self._normalize_usage(
                            getattr(llm, "last_token_metrics", None)
                        )
                        if fallback and any(fallback.values()):
                            normalized = fallback
                    return LLMCallResult(self._coerce(text), normalized)
                return LLMCallResult(self._coerce(res), self._normalize_usage(
                    getattr(llm, "last_token_metrics", None)
                ))

            return _praison
        chat = factory.chat_model

        def _langchain(prompt: str) -> LLMCallResult:
            raw = chat.invoke(prompt)
            usage = getattr(raw, "usage_metadata", None) or (
                (getattr(raw, "response_metadata", None) or {}).get("token_usage")
            )
            return LLMCallResult(self._coerce(raw), self._normalize_usage(usage))

        return _langchain

    def invoke_with_usage(
        self, prompt: str, mode: RunMode = RunMode.DRY_RUN
    ) -> tuple[str, dict]:
        """dry_run 恒不联网；live 按登记的重试策略调用，返回 (正文, token 用量)。

        #6 成本采集：用量取自底层响应（praison TokenUsage / langchain usage_metadata），
        写入 agent_run_* 审计行的 after_json 供交付视图聚合；底层未返回时为空 dict。
        单次摘要日志（含 token_usage，无正文），替代库内双打印。
        """
        if mode is RunMode.DRY_RUN:
            return f"[dry_run] 未发起真实 LLM 调用（prompt {len(prompt)} 字）", {}
        call = self._load_invoker()
        last: Exception | None = None
        started = time.monotonic()
        for attempt in range(self.max_retries + 1):
            try:
                res = call(prompt)
                if isinstance(res, LLMCallResult):
                    text, usage = res.text, res.usage
                else:
                    # 注入的假后端 / 旧调用方仍返回纯 str：正文照收，用量不伪造。
                    text, usage = self._coerce(res), {}
                elapsed = time.monotonic() - started
                logger.info(json.dumps({
                    "level": "info",
                    "event": "llm_call_done",
                    "backend": self.backend,
                    "attempt": attempt + 1,
                    "elapsed_s": round(elapsed, 1),
                    "prompt_chars": len(prompt),
                    "answer_chars": len(text or ""),
                    "token_usage": usage,
                }, ensure_ascii=False))
                return text, usage
            except Exception as exc:  # noqa: BLE001 - 重试后统一收敛为业务错误
                last = exc
        detail = f"{type(last).__name__}: {last}" if last else "未知错误"
        raise AgentRunError(
            f"LLM 调用失败（已重试 {self.max_retries} 次）: {self._scrub(detail)}"
        )

    def invoke(self, prompt: str, mode: RunMode = RunMode.DRY_RUN) -> str:
        """只要正文的调用方沿用此入口（行为不变）；用量见 invoke_with_usage。"""
        return self.invoke_with_usage(prompt, mode)[0]

    def invoke_adapter_sync(
        self, prompt: str, *, adapter_id: str,
        config: dict | None = None, session_id: str = "",
        mode: RunMode = RunMode.LIVE,
    ) -> tuple[str, dict, dict]:
        """CLI Agent 后端入口（SDK 后端不走这里）。

        同步方法：由 chat_agent / AgentRunner 放进线程池，避免阻塞事件循环。
        不 import 具体 CLI 程序，命令拼装与进程执行都在 agent.adapters 内。
        """
        from app.services import agent_adapter_service

        return agent_adapter_service.invoke_sync(
            adapter_id, prompt, mode=mode, session_id=session_id, config=config,
        )

    def invoke_with_tools(
        self,
        prompt: str,
        mode: RunMode,
        tools: list,
        tool_dispatcher,
        *,
        max_tool_calls_per_turn: int = 3,
    ) -> tuple[str, dict, list]:
        """带工具的多轮调用（function calling）。返回 (正文, token 用量, 工具调用记录)。

        与 invoke_with_usage 的区别：把 tools + execute_tool_fn 传给底层，
        让模型自主决定何时调用工具（如联网搜索），底层执行后把结果回灌模型再出正文。
        - praison：llm.get_response(prompt, tools=..., execute_tool_fn=..., stream=False)
        - langchain：当前不支持工具循环，回退到无工具调用（避免静默失败）。
        dry_run 恒不联网，也不触发任何工具。
        """
        if mode is RunMode.DRY_RUN:
            return f"[dry_run] 未发起真实 LLM 调用（prompt {len(prompt)} 字，工具 {len(tools)} 个）", {}, []

        tool_calls_log: list = []

        def _dispatch(name, arguments, tool_call_id=None, **kwargs):
            record = {"name": name, "arguments": arguments}
            tool_calls_log.append(record)
            try:
                result = tool_dispatcher(name, arguments, **kwargs)
                record["ok"] = True
                return result
            except Exception as exc:  # noqa: BLE001 - 把工具错误回灌给模型
                record["ok"] = False
                record["error"] = f"{type(exc).__name__}: {exc}"
                return f"工具执行失败：{type(exc).__name__}: {exc}"

        if self.backend != "praison" and self._tools_invoker is None:
            # langchain 分支暂不提供工具循环：宁可退化为纯文本，也不谎称有工具。
            text, usage = self.invoke_with_usage(prompt, mode)
            return text, usage, tool_calls_log

        def _default_tools_call(p: str) -> tuple[str, dict]:
            try:
                from agent.llm import factory
            except ImportError as exc:
                raise AgentRunError(
                    "LLM 后端依赖未安装：请在 backend/ 执行 pip install '.[rag]'"
                ) from exc
            res = factory.praison_llm.get_response(
                p,
                tools=tools,
                execute_tool_fn=_dispatch,
                verbose=self.verbose,
                return_token_usage=True,
                stream=False,
                max_tool_calls_per_turn=max_tool_calls_per_turn,
            )
            if isinstance(res, tuple) and len(res) == 2:
                return self._coerce(res[0]), self._normalize_usage(res[1])
            return self._coerce(res), {}

        tools_call = self._tools_invoker or _default_tools_call

        last: Exception | None = None
        started = time.monotonic()
        for attempt in range(self.max_retries + 1):
            tool_calls_log.clear()
            try:
                text, usage = tools_call(
                    prompt, tools, _dispatch, max_tool_calls_per_turn
                ) if self._tools_invoker else tools_call(prompt)
                elapsed = time.monotonic() - started
                logger.info(json.dumps({
                    "level": "info",
                    "event": "llm_tool_call_done",
                    "backend": self.backend,
                    "attempt": attempt + 1,
                    "elapsed_s": round(elapsed, 1),
                    "prompt_chars": len(prompt),
                    "answer_chars": len(text or ""),
                    "tool_calls": tool_calls_log,
                    "token_usage": usage,
                }, ensure_ascii=False))
                return text, usage, list(tool_calls_log)
            except Exception as exc:  # noqa: BLE001 - 重试后统一收敛
                last = exc
        detail = f"{type(last).__name__}: {last}" if last else "未知错误"
        raise AgentRunError(
            f"带工具的 LLM 调用失败（已重试 {self.max_retries} 次）: {self._scrub(detail)}"
        )


llm_service = LLMService()
