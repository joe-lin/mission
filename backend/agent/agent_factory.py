import warnings
# 必须放在所有 import 之前：LeafSpec 的 FutureWarning 在 import praisonaiagents
# （→ litellm/pytree）阶段就触发，过滤器装晚了就拦不住。
# module="typing_extensions" 不可靠（stacklevel 把警告归因到调用方模块），
# 改按消息内容匹配。
warnings.filterwarnings("ignore", category=FutureWarning, message=".*LeafSpec.*")

from praisonaiagents import Agent, Task, AgentTeam
from praisonaiagents.escalation.loop_guard import LoopGuard, LoopGuardConfig
from praisonaiagents.tools import tavily_search as web_search
from types import GeneratorType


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
from utils.prompt_loader import load_product_expert_prompt,load_data_analyst_prompt,load_senior_counsel_prompt \
    ,load_senior_engineer_prompt,load_senior_reviewer_prompt,load_ui_designer_prompt,load_researcher_prompt

from utils.trace import RunResult, begin, end

# 旁支 RAG/发布工具依赖较重（sklearn/numpy），且仅旧评测/讨论脚本使用。
# 生产主链路已由 agent.production_factory 统一驱动，不应被这些旁支依赖拖垮；
# 这里做保护性 import，缺失/版本冲突时用 no-op 占位，保证模块可被安全 import。
try:
    from tools.agent_tools import rag_summarize
except Exception:  # noqa: BLE001
    def rag_summarize(query: str) -> str:
        return "RAG 工具不可用（依赖缺失）"
try:
    from tools.wechat_publisher import publish_wechat_oa
except Exception:  # noqa: BLE001
    def publish_wechat_oa(*args, **kwargs):
        return "公众号发布工具不可用（依赖缺失）"
try:
    from tools.grill_me import grill_me_round, load_grill_me_skill
except Exception:  # noqa: BLE001
    def grill_me_round(*args, **kwargs):
        return "{}"
    def load_grill_me_skill() -> str:
        return ""

# 说明：tavily_search 原先 import 了却没挂进 tools，属于"看起来能联网、实际不能"的
# 假能力，会诱发 Agent 编造库外信息。要用时显式挂进 build_agent 的 tools 列表。


class LoopGuardedAgent(Agent):
    """带 loop guard 的 Agent 子类：在构造期注入 max_time_per_turn，
    替代原先在 build_agent 里事后赋值私有属性 _loop_guard 的做法。

    Agent.__init__ 没有 loop_guard 参数（未知 kwarg 会触发 TypeError），且源码
    在构造时把 _loop_guard 置为 None、首次工具执行才懒创建默认配置
    （agent.py:2028 / 459-464）。这里在 super().__init__ 之后显式设非 None 的
    _loop_guard，懒创建逻辑检测到已存在便跳过，自定义配置得以保留。
    """

    def __init__(self, *args, max_time_per_turn: int = 1000, **kwargs):
        # 必须先弹出，否则会落入 Agent 的 **legacy_kwargs 触发 unexpected keyword 错误
        kwargs.pop("max_time_per_turn", None)
        super().__init__(*args, **kwargs)
        self._loop_guard = LoopGuard(
            LoopGuardConfig(enabled=True, max_time_per_turn=max_time_per_turn)
        )


class AgentFactory:
    """构造并运行 Agent 的工厂：build_agent 负责构造，run 负责带 trace 执行评测。"""

    def __init__(self, max_time_per_turn: int = 1000):
        self.max_time_per_turn = max_time_per_turn

    def build_agent(self, name: str, instructions: str, tools: list) -> LoopGuardedAgent:
        """构造被测 Agent。评测与生产共用同一份构造逻辑，避免评测跑的是另一个 Agent。"""
        return LoopGuardedAgent(
            name=name,
            instructions=instructions,
            tools=tools,
            llm=llm,
            max_time_per_turn=self.max_time_per_turn,
        )

    @staticmethod
    def _collect_answer(raw) -> str:
        """把 PraisonAI 可能的 str / Generator / Outcome 统一收敛成纯文本。"""
        if raw is None:
            return ""
        if isinstance(raw, str):
            return raw
        if isinstance(raw, GeneratorType) or (
            hasattr(raw, "__iter__") and not isinstance(raw, (dict, list, tuple))
        ):
            return "".join(str(chunk) for chunk in raw)
        return str(getattr(raw, "raw", None) or getattr(raw, "content", None) or raw)

    def run(self, question: str, agent: Agent) -> RunResult:
        """评测入口：一问一 trace，同步返回答案与完整调用链。

        用 agent.run() 而不是 .start()：库源码 execution_mixin.py 明确写了
        .start() 在 TTY 下默认流式、返回 Generator 且带 verbose 富文本；
        .run() 恒为 silent 且返回 str，才是脚本/评测该用的入口。
        """
        trace = begin(question)
        try:
            if hasattr(agent, "run"):
                raw = agent.run(question)
            else:
                raw = agent.start(question, stream=False)
            trace.answer = self._collect_answer(raw)
        except Exception as exc:
            trace.error = f"{type(exc).__name__}: {exc}"
            raise
        finally:
            end(trace)
        return RunResult(answer=trace.answer, trace=trace)


# 单例：模块级 Agent 实例通过它构造，保持对 agent_discussion 等文件的兼容。
factory = AgentFactory()

productor = factory.build_agent(name="产品专家", instructions=load_product_expert_prompt()
                                , tools=[rag_summarize, web_search, publish_wechat_oa])
data_analyst = factory.build_agent(name="数据分析师", instructions=load_data_analyst_prompt()
                                   , tools=[rag_summarize, web_search, publish_wechat_oa])
counsel = factory.build_agent(name="法务", instructions=load_senior_counsel_prompt()
                              , tools=[rag_summarize, web_search, publish_wechat_oa])
engineer = factory.build_agent(name="工程师", instructions=load_senior_engineer_prompt()
                               , tools=[rag_summarize, web_search, publish_wechat_oa])
reviewer = factory.build_agent(name="评审员", instructions=load_senior_reviewer_prompt()
                               , tools=[rag_summarize, web_search, publish_wechat_oa])
ui_designer = factory.build_agent(name="UI设计师", instructions=load_ui_designer_prompt()
                                  , tools=[rag_summarize, web_search, publish_wechat_oa])
researcher = factory.build_agent(name="行业研究员", instructions=load_researcher_prompt()
                                 , tools=[rag_summarize, web_search, publish_wechat_oa])


# 必须用 factory.build_agent（带上 llm=llm，即阿里云百炼千问），不能裸用 Agent(...)。
# 否则 Agent 回落到库默认模型 gpt-4o-mini（OpenAI 免费层），其免费额度已耗尽，
# 会导致 agent_prd_design.py 报 "Free quota exhausted"（千问额度本身正常）。
pm = factory.build_agent(
    name="PM"
    ,instructions="""你是产品经理，维护《PRD》这份文档。根据讨论记录决定动作：
        - 第 1 轮（记录里还没有你的 PRD）：输出完整 PRD（背景/目标/用户故事/功能清单/验收标准/边界），保持精炼，单轮不超过 600 字。
        - 第 2 轮起：只输出「PRD 变更清单」（3-5 条具体改动，必须引用对方原文），严禁重复输出完整 PRD。
        - 双方意见都已闭环时，最后单独一行输出 BOTH_AGREED。"""
    ,tools=[web_search]
)

ui = factory.build_agent(
    name="UI"
    ,instructions="""你是 UI 设计师，维护《设计稿说明》这份文档。根据讨论记录决定动作：
        - 第 1 轮（你还没出稿）：输出完整设计稿说明（信息架构/关键页面/组件/交互状态/视觉规范），保持精炼，单轮不超过 600 字，并针对已有 PRD 提 3 条具体意见。
        - 第 2 轮起：先逐条回应 PM 对设计稿的意见，再给 PRD 提 3 条意见，只输出「设计稿变更清单」（3-5 条改动），严禁重复输出完整说明。
        - 双方都已无异议时，最后单独一行输出 BOTH_AGREED。"""
    ,tools=[web_search]
)
finalizer = factory.build_agent(
    name="DocOwner"
    ,instructions="""把下面的讨论定稿为两份可交付文档，不要遗漏任何已达成的修改：
        {{discussion_transcript}}

        重建方法：最终版 = 第 1 轮「完整 PRD / 设计稿说明」叠加后续各轮「变更清单」逐条应用后的结果。

        输出格式：
        # PRD（最终版）
        # 设计稿说明（最终版）
        # 变更与共识摘要

        注意：保持精炼，聚焦已达成共识的结论与变更点，不要逐字复述讨论原文。"""
    # finalizer 只做定稿汇总，不需要联网搜索；去掉 tools 避免 tool-calling 多轮循环，
    # 改成单次直出生成，显著降低长文档生成触发超时（APITimeoutError）的概率。
    ,tools=[]
)

# Mission：议题对话入口。grill-me 协议作为指令注入，每轮状态由 tool 按需提供。
# 工具不经子进程、不额外发起 LLM：问题由Mission 自己生成，保持授权/审计边界不变。
main_agent = factory.build_agent(
    name="MissionAgent"
    ,instructions=(
        "你是Mission，负责与用户多轮聊透议题、组织专家圆桌、推进计划落地。\n"
        "需求澄清阶段必须严格执行以下 grill-me 技能协议：\n\n"
        + load_grill_me_skill()
        + "\n\n当用户给出新回答时，先调用 grill_me_round 整理本轮访谈状态，"
          "再按协议输出下一轮问题。frontier 为空时输出需求简报并请用户确认；"
          "用户未确认前不得规划、分派或执行。"
    )
    # rag_summarize / web_search 供技能「事实自己查，不把事实问题丢给用户」使用。
    ,tools=[grill_me_round, web_search]
)

def chat_loop(agent: Agent):
    """交互式多轮对话。

    复用同一个 productor 实例：Agent 内部用 self.chat_history 累积每一轮
    的用户/助手消息（见 chat_mixin.chat → _append_to_chat_history），连续提问
    自动带上历史上下文，无需手动拼接消息。

    交互命令：
      exit / quit / q / 退出   结束对话
      clear / 重置 / reset      清空上下文（productor.chat_history = []）
    """
    print("=" * 54)
    print(f"{agent.name} · 多轮对话（exit/quit 退出，clear 清空上下文）")
    print("=" * 54)
    while True:
        try:
            user_input = input("\n你: ").strip()
        except (EOFError, KeyboardInterrupt):
            print("\n再见。")
            break
        if not user_input:
            continue
        low = user_input.lower()
        if low in ("exit", "quit", "q", "退出"):
            print("再见。")
            break
        if low in ("clear", "重置", "reset"):
            agent.chat_history = []
            print("（上下文已清空）")
            continue
        try:
            # run() 内部 _load_history_context() + chat()，自动累积 chat_history
            answer = agent.run(user_input, stream=False)
            print(f"\n{agent.name}:", factory._collect_answer(answer))
        except Exception as exc:
            print(f"\n[出错] {type(exc).__name__}: {exc}")



if __name__ == '__main__':
   # 单次评测入口（保持兼容，供 eval/runner.py 的 load_agent_entry 调用）
   # result = run("基于 OceanBase 的知识库方案、解决方案和场景描述")
   # print(result.answer)

   # 交互式多轮对话
    #chat_loop(data_analyst)
    #print(data_analyst.name)
    from settings import praison_chat_model
    tasks = [
        Task(
            description="围绕'AI 购物助手小程序'提出 3 个可行方案。",
            expected_output="3 个方案，每个包含目标用户、核心流程、优缺点。",
            agent=productor,
        ),
        Task(
            description="评估这些方案的技术实现路径和风险。",
            expected_output="每个方案的技术评估。",
            agent=engineer,
        ),
        Task(
            description="评估这些方案的技术实现路径和风险。",
            expected_output="每个方案的技术评估。",
            agent=counsel,
        ),
        Task(
            description="汇总讨论结果，给出最终推荐方案。",
            expected_output="最终推荐方案及理由。",
            agent=reviewer,
        ),
    ]


    team = AgentTeam(
        agents=[productor, engineer, counsel, reviewer],
        tasks=tasks,
        process="hierarchical",
        llm=llm,
        # hierarchical 的协调者(Manager)不读上面 agents 的 llm=，而读这个
        # 参数（或 env OPENAI_MODEL_NAME），不设定的话库内部会回退 gpt-4o-mini。
        # ⚠ 必须是模型名字符串，不能是 LLM 实例（否则 _create_llm_instance 包
        #   一层 LLM(model=<实例>) 时报 'LLM' object has no attribute 'lower'）。
        manager_llm=praison_chat_model,
    )

    team.start()