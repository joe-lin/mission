"""PraisonAI AgentFlow 执行适配层（Mission 控制面保留）。

设计边界：
- AgentFlow 只负责确定性 pipeline 编排（steps / variables / previous_result / history）；
- 每个 step 是普通函数，内部仍走 Mission 的生产 Agent 工厂（tools=[]、只读边界），
  保证门禁、技能注入、审计和 dry_run 语义不被 AgentFlow 原生 LLM 调用绕过；
- script 落盘、人工 gate、聊天闭环、run 状态机仍由 workflow_engine 负责。
- dry_run 只做模板替换，不 import AgentFlow（无 LLM/无第三方依赖），保证离线可验证。
"""
from __future__ import annotations

import json
import re
from typing import Any

# 只读边界：不含身份声明，避免覆盖 role step 的真实角色人设。
# 单一事实源：prompts/global/shared/readonly_boundary.md
from agent.roles.prompt_bundle import shared as _shared_constraint

_READONLY_BOUNDARY = _shared_constraint("readonly_boundary")
# 无角色 step 的身份说明（普通只读任务型 Agent）。
_READONLY_INSTRUCTIONS = "你是只读任务型 Agent。" + _READONLY_BOUNDARY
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


def _step_label(spec: dict) -> str:
    return str(spec.get("name") or spec.get("id") or spec.get("name") or "step")


def build_role_persona(role: str, prompt: str) -> tuple[str, str]:
    """返回 (role_id, persona)：角色原始人设为身份主体，叠加只读边界与本步任务。

    绝不用只读指令覆盖 role_prompt，否则交易员等角色会退化为免责声明。
    """
    from agent.roles.registry import resolve_role_id, role_prompt
    role_id = resolve_role_id(role) or role
    base = str(role_prompt(role_id) or "").strip()
    persona = "\n\n".join(
        part for part in (base, _READONLY_BOUNDARY, str(prompt or "").strip()) if part
    )
    return role_id, persona


def _compose_output(outputs: dict[str, str], steps: list[dict]) -> str:
    """把各 step 正文按角色标题拼成一份汇总，确保中间步骤（如交易员提案）不被吞掉。"""
    parts: list[str] = []
    for spec in (steps or []):
        sid = str(spec.get("id") or spec.get("name") or "step")
        text = str(outputs.get(sid) or "").strip()
        if text:
            parts.append(f"## {_step_label(spec)}\n\n{text}")
    return "\n\n---\n\n".join(parts) if parts else ""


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
    compose_output: bool = False,
) -> dict:
    """同步执行 pipeline，返回最终输出与各 step 输出。

    compose_output=True 时，最终输出为所有 step 正文的汇总（保留中间角色产出）。
    """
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
                context_block = "\n\n".join(
                    part for part in (
                        intent_block, existing_block, attachment_block, skill_block,
                    ) if part
                )
                action = (
                    f"【原始需求】\n{request}\n\n"
                    f"【上一步结果】\n{previous or '（无）'}\n\n"
                    + (f"【附加上下文】\n{context_block}\n\n" if context_block else "")
                    + f"【本步骤】{step_id}"
                )
                if role:
                    # 内置角色 step：角色原始人设为身份主体，叠加只读边界与本步任务
                    # （build_role_persona 保证不被只读指令覆盖 role_prompt）。
                    role_id, persona = build_role_persona(role, prompt)
                    agent = agent_factory.build_role_agent(
                        role_id, persona=persona, tools=[],
                    )
                else:
                    instructions = "\n\n".join(
                        part for part in (_READONLY_INSTRUCTIONS, prompt, context_block) if part
                    )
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

    final_output = _compose_output(outputs, steps) if compose_output else str(
        (result or {}).get("output") or ""
    ) if isinstance(result, dict) else str(result or "")
    return {
        "output": final_output,
        "outputs": outputs,
        "steps": [
            {"step": str(x.get("step") or ""), "status": str(x.get("status") or "")}
            for x in ((result or {}).get("results") or []) if isinstance(x, dict)
        ] if isinstance(result, dict) else [],
        "history": history,
        "request_id": request_id,
        "run_id": run_id,
    }
