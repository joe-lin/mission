"""B05 事实基线（P1–P5 计划契约 / 8 步执行脚本）唯一数据源。

被两处消费：
- db/seed.py：给固定演示议题 mission_id=1 建基线行；
- app/repositories/mission_repo.py：新建议题时按 mission_id 复制同一基线，
  使前端 confirm / advance 在真实库里有 plan_item / exec_step 可读写。

事实源：docs/prd.md §2.4 / §2.5；与 frontend/src/domain/fixtures.js
逐字一致，由 backend/tests/test_fixtures_seed_contract.py 守护。
本模块只放纯数据，不 import models / settings，避免 app 层引入脚本副作用。
"""

# (seq, code, title, type, deps, dod, level, agent, parallel, fail)
PLAN = [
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

# (step_no, kind, log_text, gate, alt_kind, alt_log_text)
# STEP 7 含 FR-13 白名单例外 alt_log_text。
EXEC = [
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
