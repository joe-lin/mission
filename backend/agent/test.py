import asyncio
import json
import os
from typing import List
from praisonaiagents import Agent, Task, AgentTeam

# ====== 外层：BaseFlow 提供工程可靠性 ======
class BaseFlow:
    def __init__(self, checkpoint_file: str = ".checkpoint.json"):
        self.checkpoint_file = checkpoint_file
        self.state = {}
        self.pipeline: List[str] = []
        self._load_checkpoint()

    def _load_checkpoint(self):
        if os.path.exists(self.checkpoint_file):
            with open(self.checkpoint_file) as f:
                data = json.load(f)
                self.state = data.get("state", {})
                self._completed = set(data.get("completed_steps", []))

    def _save_checkpoint(self):
        with open(self.checkpoint_file, 'w') as f:
            json.dump({"state": self.state, "completed_steps": list(self._completed)}, f)

    def _clear_checkpoint(self):
        if os.path.exists(self.checkpoint_file):
            os.remove(self.checkpoint_file)

    async def _run_with_retry(self, step_name: str, step_func, retries=3):
        for attempt in range(1, retries + 1):
            try:
                await step_func()
                self._completed.add(step_name)
                self._save_checkpoint()
                return
            except Exception as e:
                if attempt == retries:
                    raise
                await asyncio.sleep(2 ** attempt)

    async def run(self):
        for step_name in self.pipeline:
            if step_name in self._completed:
                print(f"  ⏭️  跳过 {step_name}")
                continue
            step_func = getattr(self, step_name, None)
            await self._run_with_retry(step_name, step_func)
        self._clear_checkpoint()

# ====== 内层：你的 Mission Control 工作流 ======
class MissionControlFlow(BaseFlow):
    def __init__(self, user_input: str):
        super().__init__(".mission.json")
        self.state["user_input"] = user_input
        self.pipeline = ["step1_submit", "step2_discuss", "step3_plan", "step4_execute", "step5_deliver"]

    # --- 步骤1：单 Agent，用 PraisonAI 原生 API ---
    async def step1_submit(self):
        analyst = Agent(name="议题分析师", instructions="提取目标与约束", llm="gpt-4o", output_json=True)
        result = await analyst.astart(self.state["user_input"])
        self.state["constraints"] = json.loads(result)

    # --- 步骤2：多 Agent 并行，用 PraisonAI AgentTeam ---
    async def step2_discuss(self):
        researcher = Agent(name="竞品专家", instructions="分析竞品", llm="gpt-4o")
        compliance = Agent(name="合规专家", instructions="检查合规风险", llm="gpt-4o")
        tech = Agent(name="技术专家", instructions="评估可行性", llm="gpt-4o")

        # ✅ PraisonAI 原生并行：两个任务 async_execution=True 同时跑
        tasks = [
            Task(name="research", description="输出竞品报告", agent=researcher, async_execution=True),
            Task(name="compliance", description="输出合规报告", agent=compliance, async_execution=True),
        ]
        team = AgentTeam(agents=[researcher, compliance], tasks=tasks, process="sequential")
        result = await team.astart(f"目标：{self.state['constraints']}")
        self.state["step2_output"] = result

        # 技术评估依赖前两者 → 串行
        tech_result = await tech.astart(f"基于以下讨论评估技术可行性：{result}")
        self.state["step2_tech"] = tech_result

    # --- 步骤3~5：同理，用 PraisonAI Task/Agent 组合 ---
    async def step3_plan(self):
        planner = Agent(name="规划师", instructions="生成执行计划", llm="gpt-4o", output_json=True)
        result = await planner.astart(f"综合专家意见：{self.state['step2_output']}")
        self.state["plan"] = json.loads(result)

    async def step4_execute(self):
        executor = Agent(name="执行主管", instructions="派发并追踪任务", llm="gpt-4o")
        result = await executor.astart(f"执行计划：{self.state['plan']}")
        self.state["execution_result"] = result

    async def step5_deliver(self):
        auditor = Agent(name="验收官", instructions="判断是否通过验收", llm="gpt-4o", output_json=True)
        result = await auditor.astart(f"原始约束：{self.state['constraints']}\n执行结果：{self.state['execution_result']}")
        self.state["final_report"] = json.loads(result)
        print(f"\n📦 最终报告：{self.state['final_report']}")

# 运行
async def main():
    flow = MissionControlFlow("为『AI 选品助手』做上线前准备")
    await flow.run()

asyncio.run(main())