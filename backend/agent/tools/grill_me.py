"""WorkBuddy grill-me 技能的 PraisonAI 工具适配器。

grill-me 在 workbuddy 里只是入口别名（SKILL.md 仅有 “Call the Skill tool with grilling”），
真正的访谈引擎是同级的 grilling 技能。两者都是纯提示词，没有可执行脚本。

PraisonAI Agent 没有 Skill 工具，无法执行 SKILL.md 里的那行调用；因此这里把 alias
解析为项目内 vendored 的 grilling 引擎，并暴露两个 callable 供Mission 使用：

- ``load_grill_me_skill()``：返回完整访谈协议，可直接作为Mission 的 instructions 前缀；
- ``grill_me_round(...)``：返回本轮访谈状态包，Mission 据此按协议输出下一轮问题。

本模块**不发起任何 LLM 调用**：问题由Mission 自己生成；是否真实出域由调用方决定
（生产链路默认 live，统一经 LLMService），工具本身不额外开调用路径、不跑子进程
（与 wechat_publisher.py 把 CLI 流水线包成 callable 的范式一致，但这里被包装的是
提示词协议而非子进程）。

技能路径（默认取项目内 vendored 副本，可用环境变量覆盖）：
  GRILL_ME_SKILL_ROOT   grill-me 入口目录
  GRILLING_SKILL_ROOT   grilling 引擎目录
"""

import os
from pathlib import Path

_AGENT_DIR = Path(__file__).resolve().parents[1]
_SKILLS_DIR = _AGENT_DIR / "skills"

SKILL_ROOT = Path(os.environ.get(
    "GRILL_ME_SKILL_ROOT",
    str(_SKILLS_DIR / "grill-me"),
)).expanduser()
GRILLING_ROOT = Path(os.environ.get(
    "GRILLING_SKILL_ROOT",
    str(_SKILLS_DIR / "grilling"),
)).expanduser()


class GrillMeSkillError(RuntimeError):
    pass


def _read_skill(path: Path, name: str) -> str:
    """读取 SKILL.md 并剥掉 YAML frontmatter；缺文件时给出可定位的错误。"""
    if not path.is_file():
        raise GrillMeSkillError(
            f"未找到 {name} 技能文件：{path}\n"
            f"请确认 grill-me / grilling 已安装到 backend/agent/skills/，"
            f"或通过 GRILL_ME_SKILL_ROOT / GRILLING_SKILL_ROOT 指定路径。"
        )
    text = path.read_text(encoding="utf-8")
    if text.startswith("---"):
        parts = text.split("---", 2)
        if len(parts) >= 3:
            text = parts[2]
    text = text.strip()
    if not text:
        raise GrillMeSkillError(f"{name} 技能文件为空：{path}")
    return text


def load_grill_me_skill() -> str:
    """返回 grill-me 的完整访谈协议（已解析为内置 grilling 引擎）。

    Mission 的 instructions 可直接拼接本函数结果。grill-me 入口文件里的
    “Call the Skill tool with grilling” 在 PraisonAI 下没有对应工具，故不原样透出。
    """
    try:
        engine = _read_skill(GRILLING_ROOT / "SKILL.md", "grilling")
    except GrillMeSkillError as exc:
        return f"[grill-me 技能未加载] {exc}"
    return (
        "# grill-me 访谈协议（workbuddy 技能，已解析为内置 grilling 引擎）\n\n"
        "触发：用户要求 grill / 追问 / 把需求聊透 / stress-test 一个方案时启用。\n\n"
        + engine
    )


def grill_me_round(
    topic: str,
    settled: str = "",
    last_answers: str = "",
    round_index: int = 1,
) -> str:
    """生成 grill-me 本轮访谈状态包，供Mission 产出下一轮问题。

    当用户想「追问我 / 把需求聊透 / 用 grill-me 过一遍」时调用。
    工具不替用户做决策，也不发起模型调用：它只把当前 design tree 的已知状态
    与协议要点交给Mission，由Mission 输出本轮 frontier 问题。

    参数:
      topic:        当前议题或待压测的方案（必填）
      settled:      已确定决策，每行一条（可选；首轮可留空）
      last_answers: 上一轮用户回答（可选；首轮可留空）
      round_index:  当前轮次，从 1 开始

    返回: 本轮状态包（含协议要点与「确认前不执行」约束）。
    """
    topic_text = str(topic or "").strip()
    if not topic_text:
        return "[参数错误] topic 不能为空"
    try:
        idx = int(round_index)
    except (TypeError, ValueError):
        return "[参数错误] round_index 必须是正整数"
    if idx < 1:
        return "[参数错误] round_index 必须是正整数"

    parts = [
        "【grill-me · 本轮访谈状态】",
        f"议题：{topic_text}",
        f"轮次：第 {idx} 轮",
        f"已确定决策：{str(settled or '').strip() or '（暂无，先问基础决策）'}",
        f"上一轮用户回答：{str(last_answers or '').strip() or '（首轮，无）'}",
        "",
        "协议要点（完整版见 load_grill_me_skill / 已注入Mission 指令）：",
        "1. 把议题建成 design tree，按 rounds 推进；frontier = 前提已定、现在可问的决策。",
        "2. 一轮问完整个 frontier：逐题编号，每题给推荐答案，措辞做到“yes 即采纳推荐”。",
        "3. 用户回答后重算 frontier；依赖本轮未决问题的问题放到下一轮。",
        "4. 能自己查到的事实自己查，不把事实问题丢给用户；只把决策交给用户。",
        "5. frontier 为空时输出需求简报并请用户确认；确认前不执行任何落地动作。",
        "",
        "请按上述协议输出下一轮问题；本轮不要开始规划或执行。",
    ]
    return "\n".join(parts)


if __name__ == "__main__":
    print(load_grill_me_skill()[:400])
    print("---")
    print(grill_me_round("AI 导购上线准备", "预算 ¥2000", "只做公开渠道", 2))
