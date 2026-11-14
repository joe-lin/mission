// ============================================================================
// fixtures.js —— prd.md 第 2 节事实基线，逐字保留（arch.md §6）。
// 不得复制同一份常量到 repository.js / 组件，唯一代码事实源在此。
// ============================================================================

// §2.1 议题与约束（Stage 01 默认值）
export const TOPIC_DEFAULT =
  '为「AI 选品助手」做上线前准备：完成竞品调研、合规核验、MVP 原型、埋点方案与落地页，产出可验收的交付物。'
export const BUDGET_DEFAULT = '¥20,000'
export const DEADLINE_DEFAULT = '14 天'
export const FORBID_DEFAULT = '不做爬虫比价'
export const ROLES_DEFAULT = ['pm', 'eng', 'review', 'legal'] // 默认召集 4 位
export const CLOCK_DEFAULT = 9 * 60 + 2 // 542 → 09:02，每次 pushLog +1 分钟

// §2.3 圆桌议事真实内容（Stage 02）
export const DISCUSSION = [
  {
    tm: '09:02',
    role: 'pm',
    stance: 'support',
    tx: '目标拆成五块并行推进：竞品、合规、原型、埋点、落地页。先定义每块的「完成」长什么样，再谈排期。'
  },
  {
    tm: '09:05',
    role: 'legal',
    stance: 'cond',
    tx: '落地页发布属于外部副作用，必须在计划里单列权限级别，执行前由用户授权，不能由 Agent 自行触发。'
  },
  {
    tm: '09:09',
    role: 'eng',
    stance: 'against',
    tx: '原型与埋点都依赖竞品结论，不能纯并行。计划里要显式声明依赖，否则主 Agent 派发顺序会错。'
  },
  {
    tm: '09:12',
    role: 'review',
    stance: 'close',
    tx: '收敛：五条计划项，声明依赖与验收标准；发布动作设为人工审批；失败项按重试 / 改派 / 转人工三级处置。'
  }
]

export const CONSENSUS = {
  tx: '以「智能需求解析与选品助手」为主架构，上线前并行完成竞品调研、合规红线、MVP 原型、埋点方案与落地页文案；带依赖的任务串行，外部发布动作须人工授权。',
  meta: { roles: 4, degree: '86%', rounds: 5 }
}

// §2.4 Plan List 契约种子（Stage 03，PLAN_SEED）
export const PLAN_SEED = [
  {
    id: 'P1', title: '竞品调研与能力对比矩阵', type: 'research', deps: [],
    dod: '覆盖 3 家同类产品，字段齐全并标注来源等级', level: 'read', agent: 'research',
    parallel: true, fail: '重试'
  },
  {
    id: 'P2', title: '上线合规红线清单', type: 'compliance', deps: [],
    dod: '列出 6 项红线，逐项给出法规出处与缓解措施', level: 'read', agent: 'legal',
    parallel: true, fail: '转人工'
  },
  {
    id: 'P3', title: 'MVP 原型构建与冒烟验证', type: 'build', deps: ['P1'],
    dod: '单文件可运行，主交互冒烟全部通过', level: 'sandbox', agent: 'eng',
    parallel: false, fail: '重试'
  },
  {
    id: 'P4', title: '转化与留存埋点方案', type: 'analytics', deps: ['P1'],
    dod: '事件字典 + 成功指标定义一页纸', level: 'sandbox', agent: 'data',
    parallel: false, fail: '重试'
  },
  {
    id: 'P5', title: '落地页文案与发布', type: 'content', deps: ['P3'],
    dod: '文案过审且发布链接可访问', level: 'external', agent: 'content',
    parallel: false, fail: '转人工'
  }
]

// §2.5 执行脚本（Stage 04，EXEC_STEPS，共 8 步）
// writes: 该步回写的任务状态/进度；gate: 触发闸门（无则 null）
export const EXEC_STEPS = [
  {
    step: 1, kind: 'info', gate: null,
    writes: { P1: ['running', 25], P2: ['running', 22], P3: ['queued', 0], P4: ['queued', 0], P5: ['queued', 0] },
    tx: '主 Agent 已按能力注册表路由 5 项任务，3 项并行启动'
  },
  { step: 2, kind: 'ok', gate: null, writes: { P1: ['done', 100] }, tx: '研究子 Agent 返回竞品对比矩阵（3 家 · 来源已分级）' },
  { step: 3, kind: 'warn', gate: null, writes: { P3: ['blocked', 18] }, tx: '工程子 Agent 报告：缺少商品库凭证，P3 阻塞' },
  { step: 4, kind: 'info', gate: null, writes: { P3: ['running', 45], P4: ['running', 30] }, tx: '主 Agent 按失败策略自动重试 P3；P1 依赖满足，P4 启动' },
  { step: 5, kind: 'ok', gate: null, writes: { P2: ['done', 100], P3: ['done', 100] }, tx: '合规子 Agent 输出红线清单 6 项；P3 冒烟通过' },
  { step: 6, kind: 'gate', gate: 'Gate 2', writes: { P5: ['review', 80] }, tx: '内容子 Agent 请求执行「发布落地页」— 需人工授权' },
  { step: 7, kind: 'ok', gate: null, writes: { P4: ['done', 100], P5: ['done', 100] }, tx: 'P4 事件字典就绪；P5 发布完成' },
  { step: 8, kind: 'info', gate: null, writes: {}, tx: '主 Agent 汇总执行结果，生成目标达成度对照' }
]
