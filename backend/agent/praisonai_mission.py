"""Mission Control 5 步异步工作流（PraisonAI 独立实验脚本，非主流程入口）。

依赖 praisonaiagents==1.7.14：结构化输出是「调用时参数」而非构造函数参数，
且 achat/astart 直接返回已校验的 Pydantic 实例（不是带 .pydantic 的 TaskOutput）。
"""
import asyncio
from pydantic import BaseModel
from typing import List, Type, TypeVar
from praisonaiagents import Agent


import sys
from pathlib import Path
# agent_factory.py 位于 agent/ 下。本模块内的绝对导入分属两个目录：
#   - tools 包在 agent/tools/          → 需要 agent/ 在 sys.path
#   - llm 包在 agent/llm/、settings/utils 在 backend/ → 需要 agent/ 与 backend/ 在 sys.path
# 仓库根是 mission/；下面的 _PROJ_ROOT 指 backend/ 运行根，不是仓库根。
# 直接 `import agent_factory` 与 `from agent.agent_factory import ...` 两种导入方式都要
# 能解析，故两个目录都加入（insert(0) 让本地包优先于同名 site-packages 包）。
_AGENT_DIR = str(Path(__file__).parent)
_PROJ_ROOT = str(Path(__file__).parent.parent)
for _p in (_AGENT_DIR, _PROJ_ROOT):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from llm.factory import praison_llm as llm

# ====== 数据契约（用于步骤间结构化传递）======
class MissionConstraints(BaseModel):
    topic: str
    goals: List[str]
    constraints: List[str]

class ResearchResult(BaseModel):
    competitors: List[str]
    market_gap: str
    recommendations: List[str]

class ComplianceResult(BaseModel):
    risk_items: List[str]
    passed: bool
    fix_suggestions: List[str]

class ExecutionPlan(BaseModel):
    tasks: List[dict]
    deadline: str
    owner: str

class FinalReport(BaseModel):
    status: str          # "PASS" / "REJECTED"
    summary: str
    issues: List[str]

_T = TypeVar("_T", bound=BaseModel)


def as_model(result, model_cls: Type[_T]) -> _T:
    """把 astart 的返回归一化为 model_cls 实例。

    1.7.14 的 achat(..., output_pydantic=X) 正常返回已校验实例；但模型返回
    非法 JSON 时库会「原样返回字符串」以保持向后兼容，此处兜底再解析一次，
    仍失败则抛明确错误，避免后续 .goals / .model_dump_json() 抛出含糊的
    AttributeError。
    """
    if isinstance(result, model_cls):
        return result
    if isinstance(result, str):
        try:
            return model_cls.model_validate_json(result)
        except Exception as exc:
            raise ValueError(
                f"{model_cls.__name__} 结构化输出解析失败，模型返回：{result[:200]!r}"
            ) from exc
    raise TypeError(f"{model_cls.__name__} 期望 astart 返回实例或字符串，实际 {type(result).__name__}")


# ====== 初始化所有 Agent ======

# 步骤1：议题分析师
step1_analyst = Agent(
    name="议题分析师",
    instructions="你是一个需求分析师。请从用户输入中提取项目目标、核心任务和约束条件，输出为严格的 JSON 格式。",
    llm=llm,
)

# 步骤2：三个专家 Agent（其中调研+合规并行，技术评估依赖前两者结论）
step2_researcher = Agent(
    name="竞品调研专家",
    instructions="你是一个市场研究专家。分析给定领域的竞品、市场空白，并给出产品差异化建议。",
    llm=llm,
)

step2_compliance = Agent(
    name="合规审核专家",
    instructions="你是一个法律合规专家。检查产品需求是否存在数据隐私、知识产权、行业监管等风险。",
    llm=llm,
)

step2_tech = Agent(
    name="技术可行性专家",
    instructions="你是一个资深架构师。根据竞品调研和合规报告，评估技术实现路径和难点。",
    llm=llm,
)

# 步骤3：项目规划师
step3_planner = Agent(
    name="项目规划师",
    instructions="你是一个资深项目经理。综合专家意见，生成可执行的计划契约，包含任务拆解、里程碑和负责人。",
    llm=llm,
)

# 步骤4：执行主管（会并发派发子任务）
step4_executor = Agent(
    name="执行主管",
    instructions="你是一个高效的工程主管。根据执行计划，将任务分配给不同的执行者，并追踪完成状态。最后返回执行总结。",
    llm=llm,
)

# 步骤5：质量验收官
step5_auditor = Agent(
    name="质量验收官",
    instructions="你是一个严格的质量把控者。对比原始约束和最终交付物，判断是否通过验收。",
    llm=llm,
)

# ====== 异步 Flow 引擎 ======

class MissionControlFlow:
    """Mission Control 5步异步工作流引擎"""

    def __init__(self, user_input: str):
        self.user_input = user_input
        self.state = {}  # 全局状态存储（各步骤产出）

    async def step1_submit(self) -> MissionConstraints:
        """步骤1：提交议题，定义目标与约束"""
        print("▶ [Step 1] 提交议题，解析约束...")
        result = await step1_analyst.astart(
            self.user_input, output_pydantic=MissionConstraints, stream=False
        )
        constraints = as_model(result, MissionConstraints)
        self.state["constraints"] = constraints
        print(f"  ✅ 已提取 {len(constraints.goals)} 个目标，{len(constraints.constraints)} 条约束\n")
        return constraints

    async def step2_discuss(self) -> dict:
        """步骤2：专家议事（竞品调研 + 合规审查 并行执行）"""
        print("▶ [Step 2] 专家议事，多角色并行讨论...")
        constraints = self.state["constraints"]
        context = f"项目：{constraints.topic}\n目标：{constraints.goals}\n约束：{constraints.constraints}"

        # 任务A（竞品调研）和任务B（合规审查）互不依赖 → 并发执行
        task_research = asyncio.create_task(
            step2_researcher.astart(
                f"{context}\n\n请输出竞品调研报告。",
                output_pydantic=ResearchResult, stream=False,
            )
        )
        task_compliance = asyncio.create_task(
            step2_compliance.astart(
                f"{context}\n\n请输出合规审核报告。",
                output_pydantic=ComplianceResult, stream=False,
            )
        )

        # 等待两个并行任务完成
        research_res, compliance_res = await asyncio.gather(task_research, task_compliance)

        research = as_model(research_res, ResearchResult)
        compliance = as_model(compliance_res, ComplianceResult)

        self.state["research"] = research
        self.state["compliance"] = compliance

        print(f"  ✅ 竞品调研完成：发现 {len(research.competitors)} 个竞品")
        print(f"  ✅ 合规审核完成：{'通过' if compliance.passed else '发现风险'}")

        # 技术评估依赖前两者结论 → 串行执行
        tech_context = f"竞品结论：{research.model_dump_json()}\n合规结论：{compliance.model_dump_json()}"
        tech_res = await step2_tech.astart(
            f"{tech_context}\n请评估技术可行性。", stream=False
        )
        self.state["tech"] = tech_res

        print(f"  ✅ 技术评估完成\n")
        return {"research": research, "compliance": compliance, "tech": tech_res}

    async def step3_plan(self) -> ExecutionPlan:
        """步骤3：计划确认，结论编译为契约"""
        print("▶ [Step 3] 编译执行计划契约...")
        research = self.state["research"]
        compliance = self.state["compliance"]
        tech = self.state["tech"]

        context = f"""
        竞品调研：{research.model_dump_json()}
        合规审核：{compliance.model_dump_json()}
        技术评估：{tech}
        原始约束：{self.state["constraints"].model_dump_json()}
        """
        result = await step3_planner.astart(
            context, output_pydantic=ExecutionPlan, stream=False
        )
        plan = as_model(result, ExecutionPlan)
        self.state["plan"] = plan
        print(f"  ✅ 计划已确认：共 {len(plan.tasks)} 个子任务，截止 {plan.deadline}\n")
        return plan

    async def step4_execute(self) -> str:
        """步骤4：编排执行，主 Agent 派发追踪（支持并发子任务）"""
        print("▶ [Step 4] 主 Agent 派发并追踪执行...")
        plan = self.state["plan"]

        # 把完整计划交给执行主管，由其内部决定并发/串行策略
        result = await step4_executor.astart(
            f"请执行以下计划书（JSON格式）：\n{plan.model_dump_json()}\n"
            f"你可以将无依赖的子任务并行派发，最后汇总执行结果。",
            stream=False,
        )
        self.state["execution_result"] = result
        print(f"  ✅ 执行完成\n")
        return result

    async def step5_deliver(self) -> FinalReport:
        """步骤5：结果交付，汇总与验收"""
        print("▶ [Step 5] 汇总与验收...")
        context = f"""
        原始约束：{self.state["constraints"].model_dump_json()}
        执行结果：{self.state["execution_result"]}
        """
        result = await step5_auditor.astart(
            context, output_pydantic=FinalReport, stream=False
        )
        report = as_model(result, FinalReport)
        self.state["final_report"] = report

        status_icon = "✅" if report.status == "PASS" else "❌"
        print(f"  {status_icon} 验收结果：{report.status}")
        if report.issues:
            print(f"  ⚠️  存在问题：")
            for issue in report.issues:
                print(f"     - {issue}")
        print()
        return report

    async def run(self):
        """完整运行 5 步工作流"""
        print("=" * 60)
        print(f"🎯 Mission Control 启动")
        print(f"   议题：{self.user_input}")
        print("=" * 60 + "\n")

        # 5 步串行推进（内部步骤2/4有并发）
        await self.step1_submit()
        await self.step2_discuss()
        await self.step3_plan()
        await self.step4_execute()
        await self.step5_deliver()

        # 输出最终报告
        print("=" * 60)
        print("📦 最终交付报告")
        print("=" * 60)
        report = self.state["final_report"]
        print(f"状态：{report.status}")
        print(f"摘要：{report.summary}")
        print("=" * 60)


# ====== 入口 ======

async def main():
    user_request = """
    为「AI 选品助手」做上线前准备。
    产品功能：多平台商品数据抓取、AI 智能推荐、合规风险过滤。
    目标：下周三前完成所有上线前准备工作，包括竞品调研、合规核验、技术方案评审。
    约束：不得侵犯第三方知识产权，用户数据必须脱敏存储。
    """

    flow = MissionControlFlow(user_request)
    await flow.run()

if __name__ == "__main__":
    asyncio.run(main())