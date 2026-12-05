"""共享种子脚本（独立幂等，不建表）。

保留 mission / topic_template / registry_item 三类共享基线；
5 步编排专属的议事/计划/执行演示种子已随编排下线移除。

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


def _common_template_rows():
    """市面常用议题模板库（D1 只读，非空库幂等）。

    与 `_topic_template_rows()` 的事实基线分离：那条是 prd §2 唯一真实议题，
    逐字不动；这里是可复用的常见议题范式，仅供表单填充、不触发执行、不承担
    事实基线。id 从 2 起、code 以 tpl_ 前缀，避免与 default 冲突。
    字段契约与 default 一致：budget/deadline 文本、forbid 可空、roles_json 为
    合法 role_code 数组（至少 2 位，满足 canStart）。
    """
    common = [
        ("market_research", "竞品与市场调研",
         "对目标赛道做竞品与市场调研：梳理主要玩家、功能矩阵、定价与用户口碑，输出结构化调研报告与机会点建议。",
         "¥12,000", "10 天", "不做未授权的商业数据抓取", ["pm", "data", "review"]),
        ("feature_prd", "新功能需求评审",
         "评审一个新功能需求：明确用户场景与价值、拆解功能范围与优先级、定义验收标准与埋点，产出可执行的 PRD。",
         "¥8,000", "7 天", "不纳入超出本期范围的需求", ["pm", "eng", "design"]),
        ("tech_selection", "技术方案选型",
         "为一项技术能力做方案选型：对比候选方案的架构、成本、风险与团队匹配度，给出推荐方案与迁移路径。",
         "¥15,000", "12 天", "不做实际采购或签约", ["eng", "review", "data"]),
        ("compliance_review", "合规与隐私审查",
         "对一项业务方案做合规与隐私审查：识别数据合规、隐私与监管风险，给出整改建议与可否上线的结论。",
         "¥10,000", "7 天", "不出具正式法律意见书", ["legal", "review", "pm"]),
        ("mvp_prototype", "MVP 原型设计",
         "设计一个 MVP 原型：梳理核心用户旅程、产出关键页面线框与交互、定义可验证的最小功能集与测试假设。",
         "¥9,000", "10 天", "不做完整生产级视觉设计", ["pm", "design", "eng"]),
        ("data_diagnosis", "数据指标诊断",
         "诊断业务指标异常：定位核心指标波动、拆解影响因素、提出验证假设与改进建议，输出可复现的分析过程。",
         "¥8,000", "7 天", "不改动生产数据与线上配置", ["data", "pm", "review"]),
        ("incident_review", "线上事故复盘",
         "对一次线上事故做复盘：还原时间线、定位根因、梳理影响面，产出改进项、责任人与防复发措施。",
         "¥6,000", "5 天", "不做公开披露或对外沟通", ["eng", "review", "pm"]),
        ("process_optimization", "流程优化提案",
         "优化一条协作流程：梳理现状痛点与瓶颈、设计改进方案与 SLA、评估收益与落地成本，产出可执行提案。",
         "¥7,000", "8 天", "不调整组织架构与人员编制", ["pm", "review", "data"]),
        ("vendor_selection", "供应商选型",
         "为一项采购需求做供应商选型：建立评估维度、对比候选供应商的方案与报价、给出推荐与谈判要点。",
         "¥11,000", "10 天", "不擅自签约或承诺商务条款", ["pm", "legal", "data"]),
        ("quarterly_planning", "季度目标规划",
         "制定季度目标规划：回顾上期达成、拆解本期目标与关键结果、编排重点项目与资源、识别风险与依赖。",
         "¥10,000", "9 天", "不承诺未经确认的资源与人力", ["pm", "eng", "design", "data"]),
    ]
    return [
        TopicTemplate(
            id=_TEMPLATE_ID + 1 + i,
            version=1,
            code=f"tpl_{code}",
            title=title,
            topic=topic,
            budget=budget,
            deadline=deadline,
            forbid=forbid,
            roles_json=roles,
            is_enabled=1,
            updated_at=SEED_TS,
        )
        for i, (code, title, topic, budget, deadline, forbid, roles) in enumerate(common)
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


async def seed():
    from sqlalchemy import select

    # (表名, 种子行, 自然键提取)：自然键与各表 UNIQUE 约束一一对应。
    # merge() 对「无主键对象」会走 INSERT 并撞 UNIQUE，导致非空库无法重跑；
    # 故改为「先查已存在集合，只 add 缺失行」，对空库 / 非空库均幂等，
    # 且绝不覆盖运行时数据（如已存在的 mission #2 及其事件）。
    groups = [
        ("mission", _mission_rows(), lambda r: (r.id,)),
        # 事实基线那条(default) + 常用模板库，按 code 自然键幂等合并。
        ("topic_template", _topic_template_rows() + _common_template_rows(),
         lambda r: (r.code,)),
        ("registry_item", _registry_rows(), lambda r: (r.kind, r.code)),
    ]
    existing_stmts = {
        "mission": select(Mission.id),
        "topic_template": select(TopicTemplate.code),
        "registry_item": select(RegistryItem.kind, RegistryItem.code),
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
        "topic_template": len(_topic_template_rows()) + len(_common_template_rows()),
        "registry_item": len(_registry_rows()),
    }
    print("[seed] 幂等完成（已存在项跳过，仅插入缺失行）：")
    for k, v in counts.items():
        print(f"  - {k}: 基线 {v} 条 / 本次新插入 {inserted[k]}")
    print(f"  - 合计新插入: {sum(inserted.values())}")


if __name__ == "__main__":
    asyncio.run(seed())
