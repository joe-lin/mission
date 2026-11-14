# from praisonaiagents import Agent, AgentFlow, Discussion
from praisonaiagents.workflows import AgentFlow, Discussion

import sys
import time
from pathlib import Path

_AGENT_DIR = str(Path(__file__).resolve().parent / "agent")
if _AGENT_DIR not in sys.path:
    sys.path.insert(0, _AGENT_DIR)

from agent_factory import pm, ui, finalizer

# pm = Agent(
#     name="PM",
#     instructions="""你是产品经理，维护《PRD》这一份文档。根据讨论记录决定动作：
# - 若记录中还没有你的 PRD：输出完整 PRD（背景/目标/用户故事/功能清单/验收标准/边界）。
# - 否则：先针对 UI 的设计稿提 3 条具体意见（必须引用对方原文），再输出 PRD 修订版或变更清单。
# - 双方意见都已闭环时，最后单独一行输出 BOTH_AGREED。""",
# )

# ui = Agent(
#     name="UI",
#     instructions="""你是 UI 设计师，维护《设计稿说明》。根据讨论记录决定动作：
# - 若你还没出稿：输出完整设计稿说明（信息架构/关键页面/组件/交互状态/视觉规范），
#   并针对已有 PRD 提 3 条具体意见。
# - 否则：先逐条回应 PM 对设计稿的意见，再给 PRD 提 3 条意见，输出设计稿修订版或变更清单。
# - 双方都已无异议时，最后单独一行输出 BOTH_AGREED。""",
# )

# finalizer = Agent(
#     name="DocOwner",
#     instructions="""把下面的讨论定稿为两份可交付文档，不要遗漏任何已达成的修改：
# {{discussion_transcript}}

# 输出格式：
# # PRD（最终版）
# # 设计稿说明（最终版）
# # 变更与共识摘要""",
# )

flow = AgentFlow(
    steps=[
        Discussion(
            [pm, ui],
            rounds=2,                                     # 降到 2：缩短喂给 DocOwner 的 transcript，压低其首 token 延迟（TTFT）
            select=lambda turn, ctx: pm if turn % 2 == 0 else ui,
            until=lambda ctx: "BOTH_AGREED" in (ctx.previous_result or ""),
        ),
        finalizer,                                        # 接 {{discussion_transcript}} 出定稿
    ],
)

# ---------- 增量落盘：每个角色产出即追加，后续每轮继续 append ----------
def make_sink(path: Path):
    """返回一个 sink(role, text)，每调用一次就向文档追加一段「角色发言」。"""
    def sink(role: str, text: str):
        with open(path, "a", encoding="utf-8") as f:
            f.write(f"\n## {role} · {time.strftime('%H:%M:%S')}\n\n{text}\n")
    return sink


def attach_logger(agent, sink):
    """包装 agent.chat：该角色每一轮发言结束后立即追加到文档。

    Discussion 每轮都经由 agent.chat(action, stream=stream) 执行
    （workflows.py 的 _execute_single_step_uncached / 各 agent 执行分支）。
    流式（stream=True）时 chat 返回逐 token 生成器，我们边 yield 边收集，
    等本轮 token 收完再落盘——既保证终端仍逐字流式打印，又让文档在每轮结束后即时留痕。
    返回内容与原生成器逐字节一致，不影响框架内部拼装 discussion_transcript。
    """
    base_chat = agent.chat
    role = getattr(agent, "name", type(agent).__name__)

    def chat(action, stream=False, **kwargs):
        out = base_chat(action, stream=stream, **kwargs)
        if stream:
            def _gen():
                buf = []
                for chunk in out:
                    buf.append(chunk)
                    yield chunk
                sink(role, "".join(str(c) for c in buf))
            return _gen()
        # 非流式：直接落盘
        if isinstance(out, str):
            text = out
        elif hasattr(out, "__iter__") and not isinstance(out, (dict, list, tuple)):
            text = "".join(str(c) for c in out)
        else:
            text = str(out)
        sink(role, text)
        return out

    agent.chat = chat
    return agent


# 落盘文件：项目根 /docs/prd_design_<时间戳>.md，先写表头，再逐轮追加
out_dir = Path(__file__).resolve().parent.parent / "docs"
out_dir.mkdir(parents=True, exist_ok=True)
doc_path = out_dir / f"prd_ui_{time.strftime('%Y%m%d_%H%M%S')}.md"
doc_path.write_text(
    f"# PRD 设计工作流产出\n\n- 生成时间：{time.strftime('%Y-%m-%d %H:%M:%S')}\n",
    encoding="utf-8",
)
sink = make_sink(doc_path)
for _ag in (pm, ui, finalizer):
    attach_logger(_ag, sink)


# 需求可作为命令行参数传入：python agent_prd_design.py "你的需求..."
requirement = sys.argv[1] if len(sys.argv) > 1 else "需求：小程序okr"

# verbose=True：框架把每一步（含 Discussion 的每一轮发言）实时打印到终端；
# 不加则所有中间内容只在跑完后经 result 拿到。stream=True 为默认（逐 token 流式）。
result = flow.start(requirement, verbose=True)
final_output = result.get("output")
transcript = result["variables"].get("discussion_transcript", "")
print(final_output)                                   # 最终两份文档
print(transcript)                                     # 全过程留痕

# 全程已在每轮产出时增量落盘，这里只报告路径
print(f"\n📄 全程已增量落盘到：{doc_path}")