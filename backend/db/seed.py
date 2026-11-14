"""v2 事实基线种子脚本（B05，独立幂等，不建表）。

唯一事实源：frontend/docs/prd.md 第 2 节（¥20,000 / 14 天 / 不做爬虫比价 /
roles 4 位 / 4 条发言 / 共识 / P1–P5 / 8 条 EXEC_STEPS / 9 类枚举），逐字一致。

- 不写任何 CREATE TABLE / op.create_table：schema 由 Alembic 迁移独占。
- 幂等策略：按各表自然键查已存在集合，仅插入缺失行（空库 / 非空库均可重跑）；
  不覆盖运行时数据。不用 merge —— 无主键对象会走 INSERT 撞 UNIQUE。
- JSON 字段（roles_json / deps_json 等）传 Python 对象，由 models/types.JSONText 序列化。
- 运行：在 backend/ 下 `python db/seed.py`（脚本自动把 backend/ 注入 sys.path）。
"""
import asyncio
import os
import sys

# 让 `from models import ...` 在任意 cwd 下都能解析（backend/ 为根）。
_BACKEND = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _BACKEND not in sys.path:
    sys.path.insert(0, _BACKEND)

from models import AsyncSessionFactory  # noqa: E402
from models.mission import Mission  # noqa: E402
from models.registry_item import RegistryItem  # noqa: E402
from models.discussion_item import DiscussionItem  # noqa: E402
from models.mission_consensus import MissionConsensus  # noqa: E402
from models.plan_item import PlanItem  # noqa: E402
from models.exec_step import ExecStep  # noqa: E402
from models.topic_template import TopicTemplate  # noqa: E402

# 基线种子使用固定的叙事起始时间戳，保证可重跑且 B11 逐字比对稳定。
SEED_TS = "2026-11-12T09:02:00+08:00"

# 单议题主表固定 id，子表统一挂在 mission_id=1 之下。
_MISSION_ID = 1

# D1 只读议题模板固定 id：code 有 UNIQUE 约束，显式指定 id 才能让 merge 幂等
# （不给 id 会每次重跑 INSERT 新行并撞 UNIQUE）。
_TEMPLATE_ID = 1


def _topic_template_rows():
    """B06/D1 只读议题模板。

    事实源 prd.md 第 2.1 节唯一真实议题，四字段 + 默认角色逐字一致；
    code / title 仅为工程标识与下拉展示名，不承担业务事实、不臆造新议题。
    B06 只 GET，本表无写入端点；F06 拉取后仅填充表单，不触发执行。
    """
    return [
        TopicTemplate(
            id=_TEMPLATE_ID,
            version=1,
            code="default",
            title="AI 选品助手 · 上线前准备",
            topic="为「AI 选品助手」做上线前准备：完成竞品调研、合规核验、MVP 原型、埋点方案与落地页，产出可验收的交付物。",
            budget="¥20,000",
            deadline="14 天",
            forbid="不做爬虫比价",
            roles_json=["pm", "eng", "review", "legal"],
            is_enabled=1,
            updated_at=SEED_TS,
        )
    ]


def _mission_rows():
    return [
        Mission(
            id=_MISSION_ID,
            topic="为「AI 选品助手」做上线前准备：完成竞品调研、合规核验、MVP 原型、埋点方案与落地页，产出可验收的交付物。",
            budget="¥20,000",
            deadline="14 天",
            forbid="不做爬虫比价",
            roles_json=["pm", "eng", "review", "legal"],
            stage=1,
            max_stage=1,
            clock=542,
            exec_step=0,
            seq=1,
            gate_open=0,
            gate_done=0,
            gate_manual=0,
            verified=0,
            auto=0,
            auto_running=0,
            auto_paused_by_gate=0,
            auto_steps=0,
            created_at=SEED_TS,
            updated_at=SEED_TS,
        )
    ]


# 9 类枚举字典（prd.md 2.2）。(kind, code, name, sort_order)
_REGISTRY = [
    ("role", "pm", "产品经理", 1),
    ("role", "eng", "工程师", 2),
    ("role", "review", "评审员", 3),
    ("role", "legal", "法务", 4),
    ("role", "design", "设计师", 5),
    ("role", "data", "数据分析师", 6),
    ("agent", "research", "研究", 1),
    ("agent", "eng", "工程", 2),
    ("agent", "legal", "合规", 3),
    ("agent", "content", "内容", 4),
    ("agent", "data", "数据", 5),
    ("type", "research", "调研检索", 1),
    ("type", "compliance", "合规审查", 2),
    ("type", "build", "工程构建", 3),
    ("type", "content", "内容生产", 4),
    ("type", "analytics", "数据埋点", 5),
    ("level", "read", "只读", 1),
    ("level", "sandbox", "沙箱可写", 2),
    ("level", "external", "外部副作用", 3),
    ("status", "queued", "待派发", 1),
    ("status", "assigned", "已派发", 2),
    ("status", "running", "执行中", 3),
    ("status", "review", "待授权", 4),
    ("status", "blocked", "阻塞", 5),
    ("status", "done", "完成", 6),
    ("status", "escalated", "转人工", 7),
    ("stance", "support", "支持", 1),
    ("stance", "against", "反对", 2),
    ("stance", "cond", "条件", 3),
    ("stance", "close", "收敛", 4),
    ("event_level", "info", "信息", 1),
    ("event_level", "ok", "成功", 2),
    ("event_level", "warn", "警告", 3),
    ("event_level", "gate", "闸门", 4),
    ("stage", "1", "提交议题", 1),
    ("stage", "2", "专家议事", 2),
    ("stage", "3", "计划确认", 3),
    ("stage", "4", "编排执行", 4),
    ("stage", "5", "结果交付", 5),
    ("gate", "1", "计划确认", 1),
    ("gate", "2", "副作用审批", 2),
    ("gate", "3", "验收", 3),
]


def _registry_rows():
    return [
        RegistryItem(kind=k, code=c, name=n, sort_order=o) for (k, c, n, o) in _REGISTRY
    ]


# 圆桌议事 4 条真实发言（prd.md 2.3）。(tm, role_code, stance, text, sort_order)
_DISCUSSION = [
    (
        "09:02",
        "pm",
        "support",
        "目标拆成五块并行推进：竞品、合规、原型、埋点、落地页。先定义每块的「完成」长什么样，再谈排期。",
        1,
    ),
    (
        "09:05",
        "legal",
        "cond",
        "落地页发布属于外部副作用，必须在计划里单列权限级别，执行前由用户授权，不能由 Agent 自行触发。",
        2,
    ),
    (
        "09:09",
        "eng",
        "against",
        "原型与埋点都依赖竞品结论，不能纯并行。计划里要显式声明依赖，否则主 Agent 派发顺序会错。",
        3,
    ),
    (
        "09:12",
        "review",
        "close",
        "收敛：五条计划项，声明依赖与验收标准；发布动作设为人工审批；失败项按重试 / 改派 / 转人工三级处置。",
        4,
    ),
]


def _discussion_rows():
    return [
        DiscussionItem(
            mission_id=_MISSION_ID,
            tm=tm,
            role_code=rc,
            stance=st,
            text=tx,
            sort_order=so,
        )
        for (tm, rc, st, tx, so) in _DISCUSSION
    ]


def _consensus_rows():
    return [
        MissionConsensus(
            mission_id=_MISSION_ID,
            text="以「智能需求解析与选品助手」为主架构，上线前并行完成竞品调研、合规红线、MVP 原型、埋点方案与落地页文案；带依赖的任务串行，外部发布动作须人工授权。",
            role_count=4,
            agreement_pct=86,
            rounds=5,
        )
    ]


# P1–P5 契约种子（prd.md 2.4）。(seq, code, title, type, deps, dod, level, agent, parallel, fail)
_PLAN = [
    (
        1,
        "P1",
        "竞品调研与能力对比矩阵",
        "research",
        [],
        "覆盖 3 家同类产品，字段齐全并标注来源等级",
        "read",
        "research",
        True,
        "重试",
    ),
    (
        2,
        "P2",
        "上线合规红线清单",
        "compliance",
        [],
        "列出 6 项红线，逐项给出法规出处与缓解措施",
        "read",
        "legal",
        True,
        "转人工",
    ),
    (
        3,
        "P3",
        "MVP 原型构建与冒烟验证",
        "build",
        ["P1"],
        "单文件可运行，主交互冒烟全部通过",
        "sandbox",
        "eng",
        False,
        "重试",
    ),
    (
        4,
        "P4",
        "转化与留存埋点方案",
        "analytics",
        ["P1"],
        "事件字典 + 成功指标定义一页纸",
        "sandbox",
        "data",
        False,
        "重试",
    ),
    (
        5,
        "P5",
        "落地页文案与发布",
        "content",
        ["P3"],
        "文案过审且发布链接可访问",
        "external",
        "content",
        False,
        "转人工",
    ),
]


def _plan_rows():
    return [
        PlanItem(
            mission_id=_MISSION_ID,
            seq=s,
            code=c,
            title=t,
            type=ty,
            deps_json=deps,
            dod=dod,
            level=lv,
            agent=ag,
            is_parallel=1 if par else 0,
            is_on=1,
            fail_strategy=fail,
        )
        for (s, c, t, ty, deps, dod, lv, ag, par, fail) in _PLAN
    ]


# 8 步执行脚本（prd.md 2.5）。STEP 7 含 FR-13 白名单例外 alt_log_text。
# (step_no, kind, log_text, gate, alt_kind, alt_log_text)
_EXEC = [
    (
        1,
        "info",
        "主 Agent 已按能力注册表路由 5 项任务，3 项并行启动",
        None,
        None,
        None,
    ),
    (
        2,
        "ok",
        "研究子 Agent 返回竞品对比矩阵（3 家 · 来源已分级）",
        None,
        None,
        None,
    ),
    (
        3,
        "warn",
        "工程子 Agent 报告：缺少商品库凭证，P3 阻塞",
        None,
        None,
        None,
    ),
    (
        4,
        "info",
        "主 Agent 按失败策略自动重试 P3；P1 依赖满足，P4 启动",
        None,
        None,
        None,
    ),
    (
        5,
        "ok",
        "合规子 Agent 输出红线清单 6 项；P3 冒烟通过",
        None,
        None,
        None,
    ),
    (
        6,
        "gate",
        "内容子 Agent 请求执行「发布落地页」— 需人工授权",
        "Gate 2",
        None,
        None,
    ),
    (
        7,
        "ok",
        "P4 事件字典就绪；P5 发布完成",
        None,
        "ok",
        "P4 事件字典就绪；P5 未获授权，跳过发布",
    ),
    (
        8,
        "info",
        "主 Agent 汇总执行结果，生成目标达成度对照",
        None,
        None,
        None,
    ),
]


def _exec_rows():
    return [
        ExecStep(
            mission_id=_MISSION_ID,
            step_no=no,
            kind=k,
            log_text=lt,
            gate=g,
            upd_json=None,
            alt_kind=ak,
            alt_log_text=alt,
        )
        for (no, k, lt, g, ak, alt) in _EXEC
    ]


async def seed():
    from sqlalchemy import select

    # (表名, 种子行, 自然键提取)：自然键与各表 UNIQUE 约束一一对应。
    # merge() 对「无主键对象」会走 INSERT 并撞 UNIQUE，导致非空库无法重跑；
    # 故改为「先查已存在集合，只 add 缺失行」，对空库 / 非空库均幂等，
    # 且绝不覆盖运行时数据（如已存在的 mission #2 及其事件）。
    groups = [
        ("mission", _mission_rows(), lambda r: (r.id,)),
        ("topic_template", _topic_template_rows(), lambda r: (r.code,)),
        ("registry_item", _registry_rows(), lambda r: (r.kind, r.code)),
        ("discussion_item", _discussion_rows(), lambda r: (r.mission_id, r.sort_order)),
        ("mission_consensus", _consensus_rows(), lambda r: (r.mission_id,)),
        ("plan_item", _plan_rows(), lambda r: (r.mission_id, r.code)),
        ("exec_step", _exec_rows(), lambda r: (r.mission_id, r.step_no)),
    ]
    existing_stmts = {
        "mission": select(Mission.id),
        "topic_template": select(TopicTemplate.code),
        "registry_item": select(RegistryItem.kind, RegistryItem.code),
        "discussion_item": select(DiscussionItem.mission_id, DiscussionItem.sort_order),
        "mission_consensus": select(MissionConsensus.mission_id),
        "plan_item": select(PlanItem.mission_id, PlanItem.code),
        "exec_step": select(ExecStep.mission_id, ExecStep.step_no),
    }

    inserted = {}
    async with AsyncSessionFactory() as session:
        for name, rows, key_of in groups:
            exists = {
                tuple(r) for r in (await session.execute(existing_stmts[name])).all()
            }
            n = 0
            for row in rows:
                if key_of(row) not in exists:
                    session.add(row)
                    n += 1
            inserted[name] = n
        await session.commit()

    # 汇总：基线总数（便于 B11 逐字比对）+ 本次实际新插入数。
    counts = {
        "mission": len(_mission_rows()),
        "topic_template": len(_topic_template_rows()),
        "registry_item": len(_registry_rows()),
        "discussion_item": len(_discussion_rows()),
        "mission_consensus": len(_consensus_rows()),
        "plan_item": len(_plan_rows()),
        "exec_step": len(_exec_rows()),
    }
    print("[seed] 幂等完成（已存在项跳过，仅插入缺失行）：")
    for k, v in counts.items():
        print(f"  - {k}: 基线 {v} 条 / 本次新插入 {inserted[k]}")
    print(f"  - 合计新插入: {sum(inserted.values())}")


if __name__ == "__main__":
    asyncio.run(seed())
