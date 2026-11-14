import warnings
warnings.filterwarnings("ignore", category=FutureWarning, message=".*LeafSpec.*")


import sys
from pathlib import Path
sys.path.append(str(Path(__file__).parent.parent))
from agent.agent_factory import productor, data_analyst, counsel, engineer, reviewer, ui_designer

# from praisonaiagents import Agent
from praisonaiagents.workflows import AgentFlow, Discussion


flow = AgentFlow(
    steps=[
        Discussion(
            [productor, engineer],
            rounds=3,                                      # 完整轮数，必须 >= 1
            until=lambda ctx: "AGREED" in (ctx.previous_result or ""),  # 每轮后检查早停
            # select=lambda turn, ctx: critic if turn % 2 == 0 else author,  # 自定义下一发言人
        ),
        reviewer,
    ],
)


if __name__ == '__main__':
    #单次评测入口（保持兼容，供 eval/runner.py 的 load_agent_entry 调用）
    #result = flow.start("Draft: 对话式导购如何推进？")
    #print(result["variables"]["discussion_transcript"])

    result = flow.start("Draft: 对话式导购如何推进？")
    print("=== 讨论记录 ===")
    print(result["variables"]["discussion_transcript"])
    print("=== reviewer 的最终意见（flow 输出）===")
    print(result["output"])          # reviewer 这一步的回复
    print("=== 全部变量键 ===", list(result["variables"].keys()))
