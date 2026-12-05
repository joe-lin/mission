// ============================================================================
// registry.js —— 所有枚举 ID、能力注册表映射、校验函数（arch.md §6）。
// 身份色（role:/agent: 11 条）实际值来自本文件，被 design.md 附录 A.1 机检比对。
// 不得含展示文案以外的业务判断。
// ============================================================================

// 角色（6 位）身份色 —— 附录 A.1 编号 1–6
export const ROLES = [
  { id: 'pm', name: '产品经理', color: '#C2410C' },
  { id: 'eng', name: '工程师', color: '#0F766E' },
  { id: 'review', name: '评审员', color: '#B45309' },
  { id: 'legal', name: '法务', color: '#9D174D' },
  { id: 'design', name: '设计师', color: '#5B4B8A' },
  { id: 'data', name: '数据分析师', color: '#1E6091' }
]

// 子 Agent（5 类）身份色 —— 附录 A.1 编号 7–11
export const AGENTS = [
  { id: 'research', name: '研究', color: '#1E6091', cap: '检索·事实核验' },
  { id: 'eng', name: '工程', color: '#0F766E', cap: '代码·构建·测试' },
  { id: 'legal', name: '合规', color: '#9D174D', cap: '法规·资质·红线' },
  { id: 'content', name: '内容', color: '#B45309', cap: '文案·发布' },
  { id: 'data', name: '数据', color: '#5B4B8A', cap: '埋点·指标' }
]

// 任务类型 → 子 Agent 能力注册表映射
export const TYPES = [
  { id: 'research', name: '调研检索', agent: 'research' },
  { id: 'compliance', name: '合规审查', agent: 'legal' },
  { id: 'build', name: '工程构建', agent: 'eng' },
  { id: 'content', name: '内容生产', agent: 'content' },
  { id: 'analytics', name: '数据埋点', agent: 'data' }
]

// 权限级别
export const LEVELS = [
  { id: 'read', name: '只读' },
  { id: 'sandbox', name: '沙箱可写' },
  { id: 'external', name: '外部副作用' }
]

// 立场
export const STANCES = [
  { id: 'support', name: '支持' },
  { id: 'against', name: '反对' },
  { id: 'cond', name: '条件' },
  { id: 'close', name: '收敛' }
]

// 五阶段
export const STAGES = [
  { id: 1, name: '提交议题', sub: '定义目标与约束' },
  { id: 2, name: '专家议事', sub: '多角色讨论收敛' },
  { id: 3, name: '计划确认', sub: '结论编译为契约' },
  { id: 4, name: '编排执行', sub: 'Mission 派发追踪' },
  { id: 5, name: '结果交付', sub: '汇总与验收' }
]

// 三道闸门
export const GATES = ['Gate 1', 'Gate 2', 'Gate 3']

// —— 校验 / 查询辅助 ——
export const ROLE_IDS = ROLES.map((r) => r.id)
export const isValidRole = (id) => ROLE_IDS.includes(id)

const byId = (list, id) => list.find((x) => x.id === id) || null

export const roleById = (id) => byId(ROLES, id)
export const roleName = (id) => (roleById(id) || {}).name || id
export const roleColor = (id) => (roleById(id) || {}).color || 'var(--muted)'

export const agentById = (id) => byId(AGENTS, id)
export const agentName = (id) => (agentById(id) || {}).name || id
export const agentColor = (id) => (agentById(id) || {}).color || 'var(--muted)'

export const typeById = (id) => byId(TYPES, id)
export const typeName = (id) => (typeById(id) || {}).name || id
export const agentForType = (typeId) => (typeById(typeId) || {}).agent || null

export const levelById = (id) => byId(LEVELS, id)
export const levelName = (id) => (levelById(id) || {}).name || id

export const stanceById = (id) => byId(STANCES, id)
export const stanceName = (id) => (stanceById(id) || {}).name || id

export const stageById = (id) => byId(STAGES, id)
export const stageName = (id) => (stageById(id) || {}).name || id
