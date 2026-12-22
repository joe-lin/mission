"""PraisonAI AgentFlow 执行适配层（Mission 控制面保留）。

设计边界：
- AgentFlow 只负责确定性 pipeline 编排（steps / variables / previous_result / history）；
- 每个 step 是普通函数，内部仍走 Mission 的生产 Agent 工厂（tools=[]、只读指令），
  保证门禁、技能注入、审计和 dry_run 语义不被 AgentFlow 原生 LLM 调用绕过；
- script 落盘、人工 gate、聊天闭环、run 状态机仍由 workflow_engine 负责。
- dry_run 只做模板替换，不 import AgentFlow（无 LLM/无第三方依赖），保证离线可验证。
"""
from __future__ import annotations

import json
import re
from typing import Any

_READONLY_INSTRUCTIONS = (
    "你是只读任务型 Agent。只依据给定输入完成本步骤，不联网、不发布、不写外部系统；"
    "不输出任何密钥或个人信息；只输出本步骤要求的产物正文。"
)
_VAR_RE = re.compile(r"\{\{([A-Za-z0-9_-]+)\}\}")


def _substitute(template: str, variables: dict) -> str:
    return _VAR_RE.sub(
        lambda m: str(variables.get(m.group(1), "")),
        str(template or ""),
    )


def _build_variables(inputs: dict) -> dict:
    variables = {k: v for k, v in inputs.items() if isinstance(k, str)}
    structured = inputs.get("intent")
    if isinstance(structured, dict) and structured:
        # {{intent}} 占位符渲染为稳定 JSON，避免 dict 的 Python repr 进入 prompt。
        variables["intent"] = json.dumps({
            key: structured.get(key) for key in (
                "intent_name", "domain", "action", "target_workflow",
                "confidence", "slots", "missing_slots",
            ) if key in structured
        }, ensure_ascii=False)
    return variables


def _dry_run_pipeline(
    *, steps: list[dict], variables: dict, original_input: str,
) -> tuple[str, dict]:
    """纯模板顺序替换：等价于 AgentFlow dry_run，但不依赖 LLM 框架。"""
    outputs: dict[str, str] = {}
    previous = ""
    for spec in (steps or []):
        step_id = str(spec.get("id") or spec.get("name") or "step")
        template = str(spec.get("template") or spec.get("prompt") or "")
        scope = dict(variables)
        scope.update(outputs)
        scope.update({"input": original_input, "previous_result": previous})
        previous = _substitute(template, scope)
        outputs[step_id] = previous
    return previous, outputs


def run_pipeline(
    *, steps: list[dict], inputs: dict | None = None,
    mode: str = "dry_run", request_id: str = "", run_id: str = "",
) -> dict:
    """同步执行 pipeline，返回最终输出与各 step 输出。"""
    inputs = dict(inputs or {})
    variables = _build_variables(inputs)
    original_input = str(inputs.get("input") or inputs.get("request") or "")

    if mode == "dry_run":
        output, outputs = _dry_run_pipeline(
            steps=steps, variables=variables, original_input=original_input,
        )
        result: dict = {"output": output, "results": []}
        history: list = []
    else:
        from praisonaiagents import AgentFlow
        from praisonaiagents.workflows import StepResult

        outputs: dict[str, str] = {}

        def make_step(spec: dict):
            step_id = str(spec.get("id") or spec.get("name") or "step")
            prompt = str(spec.get("prompt") or "")
            template = str(spec.get("template") or "")
            role = str(spec.get("role") or "")

            def _step(context) -> StepResult:
                previous = str(getattr(context, "previous_result", "") or "")
                request = str(getattr(context, "input", "") or original_input)
                scope = dict(variables)
                scope.update(outputs)
                scope.update({"input": request, "previous_result": previous})

                from agent.agent_factory import factory as agent_factory
                from agent.runtime.tool_registry import prompt_only_skill_prompt

                raw_skills = list(inputs.get("skills") or []) + list(spec.get("skills") or [])
                skill_names = [str(s).strip() for s in raw_skills if str(s or "").strip()]
                skill_block = prompt_only_skill_prompt(skill_names)
                attachment_block = str(variables.get("attachment_prompt") or "")
                existing_block = str(variables.get("existing_file_prompt") or "")
                raw_intent = str(variables.get("intent") or "")
                intent_block = (
                    "【结构化意图（上游已识别，不得推翻；只补全执行细节）】\n" + raw_intent
                ) if raw_intent else ""
                instructions = "\n\n".join(
                    part for part in (
                        _READONLY_INSTRUCTIONS,
                        prompt,
                        intent_block,
                        existing_block,
                        attachment_block,
                        skill_block,
                    ) if part
                )
                action = (
                    f"【原始需求】\n{request}\n\n"
                    f"【上一步结果】\n{previous or '（无）'}\n\n"
                    f"【本步骤】{step_id}"
                )
                if role:
                    # 内置角色 step：用真实 PraisonAI 角色 Agent 身份驱动
                    # （与 agent_team_service / _real_agent_handler 同源），仍 tools=[] 只读。
                    from agent.roles.registry import resolve_role_id
                    role_id = resolve_role_id(role) or role
                    agent = agent_factory.build_role_agent(
                        role_id, persona=instructions, tools=[],
                    )
                else:
                    agent = agent_factory.build_agent(
                        name=step_id, instructions=instructions, tools=[],
                    )
                result = agent_factory.run(action, agent)
                out = result.answer or ""

                outputs[step_id] = str(out)
                return StepResult(output=str(out), variables={step_id: str(out)})

            _step.__name__ = step_id
            _step.__doc__ = f"AgentFlow step: {step_id}"
            return _step

        flow = AgentFlow(
            name="mission-default-task-flow",
            steps=[make_step(spec) for spec in (steps or [])],
            variables=variables,
            history=True,
        )
        result = flow.start(original_input)
        history = flow.get_history() if hasattr(flow, "get_history") else []

    return {
        "output": str((result or {}).get("output") or "") if isinstance(result, dict) else str(result or ""),
        "outputs": outputs,
        "steps": [
            {"step": str(x.get("step") or ""), "status": str(x.get("status") or "")}
            for x in ((result or {}).get("results") or []) if isinstance(x, dict)
        ] if isinstance(result, dict) else [],
        "history": history,
        "request_id": request_id,
        "run_id": run_id,
    }
