// ============================================================================
// tests/components.spec.js —— V3 组件冒烟（arch.md §12:357 / A-PLAN §4 / design §9）
//
// 判据：C01–C15 五态渲染（含显式 N/A）+ L01–L10 容器 N/A 与文件↔实体映射、
//   props/emits 触发、键盘 Space/Enter/Escape、审批取消恢复控件可达。
//   B（自动链）与 C/D（闸门合规）由 engine.spec.js 领域层覆盖，此处只测视图。
//
// 说明：Teleport 用 global.stubs.teleport=true 保留 slot 内容在 wrapper 内，
//   避免 jsdom 下 document.body 查询与卸载顺序耦合；SvgSymbols 的 <use href>
//   在 jsdom 中不解析资源，不影响断言。
// ============================================================================
import { describe, it, expect, beforeEach, vi } from 'vitest'
import { mount } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import { nextTick } from 'vue'
import fs from 'node:fs'
import path from 'node:path'
import { fileURLToPath } from 'node:url'

import AppButton from '@/components/common/AppButton.vue'
import StatusBadge from '@/components/common/StatusBadge.vue'
import Tag from '@/components/common/Tag.vue'
import ProgressBar from '@/components/common/ProgressBar.vue'
import GateModal from '@/components/common/GateModal.vue'
import ToastHost from '@/components/common/ToastHost.vue'
import PlanRow from '@/components/plan/PlanRow.vue'
import TaskRow from '@/components/exec/TaskRow.vue'
import Stage01Intake from '@/components/stages/Stage01Intake.vue'
import { useMissionStore } from '@/stores/mission.js'
import { PLAN_SEED } from '@/domain/fixtures.js'

const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..')
const SRC = path.join(ROOT, 'src')
// PRD/设计/架构/评审基线已由 frontend/docs/ 迁至仓库根 docs/（2026-11-16）。
const DOCS = path.join(ROOT, '..', 'docs')
const read = (p) => fs.readFileSync(p, 'utf8')
const teleportStub = { global: { stubs: { teleport: true } } }

beforeEach(() => setActivePinia(createPinia()))

// Vue 3 SFC 把「<template> 首行根级注释 + 单个业务根元素」编译为 Fragment 多根，
// @vue/test-utils 的 mount() 对 Fragment 返回的 wrapper 指向包裹容器 DIV，
// 于是 w.classes() / w.attributes() / w.element 拿到的都是容器而非业务根节点。
// 这些注释是 C01–C15 设计映射锚点，不能为了测试删产品代码；此处统一显式定位
// 业务根节点后再断言，判据强度不变（find 不到时 classes() 返回 []，断言仍会失败）。
const btn = (w) => w.find('button.app-btn')
const badge = (w) => w.find('span.badge')
const progress = (w) => w.find('.progress')
const toastHost = (w) => w.find('.toast-host')

describe('V3① · 21 个 .vue 文件集合与 3.0.1 映射（无孤儿）', () => {
  function walk(dir, out = []) {
    for (const e of fs.readdirSync(dir, { withFileTypes: true })) {
      const p = path.join(dir, e.name)
      if (e.isDirectory()) walk(p, out)
      else if (e.name.endsWith('.vue')) out.push(path.relative(SRC, p))
    }
    return out
  }

  it('实际 .vue 数恰为 21', () => {
    expect(walk(SRC)).toHaveLength(21)
  })

  it('与 design.md 3.0.1 映射表集合相等、无孤儿、无缺失', () => {
    const design = read(path.join(DOCS, 'design.md'))
    const rows = design.split('\n').filter((l) => /^\|\s*`(?:App\.vue|components\/)/.test(l))
    const expected = rows.map((l) => l.split('|')[1].trim().replace(/^`|`$/g, '').trim())
    const actual = walk(SRC)
    expect(expected).toHaveLength(21)
    expect(actual.filter((f) => !expected.includes(f))).toEqual([])
    expect(expected.filter((f) => !actual.includes(f))).toEqual([])
  })

  it('C01–C15 在 3.0.1 第 3 列各恰有 1 个宿主', () => {
    const design = read(path.join(DOCS, 'design.md'))
    const rows = design.split('\n').filter((l) => /^\|\s*`(?:App\.vue|components\/)/.test(l))
    const count = {}
    for (const l of rows) {
      const col = (l.split('|')[3] || '').replace(/（[^）]*）/g, '').replace(/\([^)]*\)/g, '')
      for (const m of col.matchAll(/C\d{2}/g)) count[m[0]] = (count[m[0]] || 0) + 1
    }
    for (let i = 1; i <= 15; i++) {
      const id = `C${String(i).padStart(2, '0')}`
      expect(count[id], `${id} 宿主数`).toBe(1)
    }
  })

  it('3.0.1 五态列 21 行均以「容器 N/A + 原因」开头（v0.6 统一格式）', () => {
    const design = read(path.join(DOCS, 'design.md'))
    const rows = design.split('\n').filter((l) => /^\|\s*`(?:App\.vue|components\/)/.test(l))
    expect(rows).toHaveLength(21)
    rows.forEach((l) => expect(l.split('|')[4]).toContain('容器 `N/A + 原因`'))
  })

  it('C03/C05/C06 内嵌 L06：三个独立 .vue 已不存在，实现落在 Stage01Intake', () => {
    expect(fs.existsSync(path.join(SRC, 'components/common/RoleChip.vue'))).toBe(false)
    expect(fs.existsSync(path.join(SRC, 'components/common/TextInput.vue'))).toBe(false)
    expect(fs.existsSync(path.join(SRC, 'components/common/Textarea.vue'))).toBe(false)
    const s1 = read(path.join(SRC, 'components/stages/Stage01Intake.vue'))
    expect(s1).toContain('role-chip')
    expect(s1).toContain('text-input')
    expect(s1).toContain('text-area')
    expect(s1).not.toMatch(/#[0-9a-fA-F]{3,8}\b/)
  })
})

describe('C01 · AppButton 五态', () => {
  const variants = ['primary', 'accent', 'ghost']

  variants.forEach((v) => {
    it(`${v} 变体渲染正确的 class 与默认文案`, () => {
      const w = mount(AppButton, { props: { variant: v }, slots: { default: '确认' } })
      expect(btn(w).classes()).toContain(`app-btn--${v}`)
      expect(w.text()).toContain('确认')
    })
  })

  it('default：未传 variant 时为 primary，槽位缺省为「按钮」', () => {
    const w = mount(AppButton)
    expect(btn(w).classes()).toContain('app-btn--primary')
    expect(w.text()).toContain('按钮')
  })

  it('sm 尺寸、loading 态（禁用 + spinner）、disabled 态', () => {
    const sm = mount(AppButton, { props: { size: 'sm' } })
    expect(btn(sm).classes()).toContain('app-btn--sm')
    const loading = mount(AppButton, { props: { loading: true } })
    expect(btn(loading).classes()).toContain('is-loading')
    expect(btn(loading).attributes('disabled')).toBeDefined()
    expect(loading.find('.spinner').exists()).toBe(true)
    const disabled = mount(AppButton, { props: { disabled: true } })
    expect(btn(disabled).classes()).toContain('is-disabled')
    expect(btn(disabled).attributes('disabled')).toBeDefined()
  })

  it('active：点击 emit(click)；disabled / loading 不响应点击', async () => {
    const w = mount(AppButton)
    await btn(w).trigger('click')
    expect(w.emitted('click')).toHaveLength(1)
    const d = mount(AppButton, { props: { disabled: true } })
    await btn(d).trigger('click')
    expect(d.emitted('click')).toBeUndefined()
    const l = mount(AppButton, { props: { loading: true } })
    await btn(l).trigger('click')
    expect(l.emitted('click')).toBeUndefined()
  })

  it('focus：按钮为原生可聚焦元素，不设 tabindex=-1', () => {
    const w = mount(AppButton)
    expect(btn(w).element.tagName).toBe('BUTTON')
    expect(btn(w).attributes('tabindex')).toBeUndefined()
  })
})

describe('C11 / C10 · StatusBadge 与 Tag 非交互徽章（颜色 + 文字双信号）', () => {
  const kinds = ['ok', 'warn', 'bad', 'info', 'default']
  kinds.forEach((kind) => {
    it(`StatusBadge ${kind} 渲染语义 class 与文字标签`, () => {
      const w = mount(StatusBadge, { props: { kind, label: '执行中' } })
      expect(badge(w).classes()).toContain(`badge--${kind}`)
      expect(w.text()).toContain('执行中')
    })
  })

  it('StatusBadge 支持 slot 覆盖 label', () => {
    const w = mount(StatusBadge, { props: { kind: 'ok', label: '完成' }, slots: { default: '已完成' } })
    expect(w.text()).toContain('已完成')
  })

  it('Tag 渲染 label 与身份色（color 来自 registry，非组件内硬编码）', () => {
    const w = mount(Tag, { props: { label: '派发 · 研究', color: '#1E6091' } })
    expect(w.text()).toContain('派发 · 研究')
  })
})

describe('C12 · ProgressBar 三态与读屏语义', () => {
  it('role=progressbar + aria-valuenow/min/max/-label 齐备', () => {
    const w = mount(ProgressBar, { props: { value: 42, label: 'P1 进度' } })
    expect(progress(w).attributes('role')).toBe('progressbar')
    expect(progress(w).attributes('aria-valuenow')).toBe('42')
    expect(progress(w).attributes('aria-valuemin')).toBe('0')
    expect(progress(w).attributes('aria-valuemax')).toBe('100')
    expect(progress(w).attributes('aria-label')).toBe('P1 进度')
  })

  it('越界值 clamp 到 0..100；NaN 归零', () => {
    expect(progress(mount(ProgressBar, { props: { value: 180 } })).attributes('aria-valuenow')).toBe('100')
    expect(progress(mount(ProgressBar, { props: { value: -20 } })).attributes('aria-valuenow')).toBe('0')
    expect(progress(mount(ProgressBar, { props: { value: NaN } })).attributes('aria-valuenow')).toBe('0')
  })

  it('done / blocked / default 三态填充 class', () => {
    expect(mount(ProgressBar, { props: { state: 'done' } }).find('.fill').classes()).toContain('fill--done')
    expect(mount(ProgressBar, { props: { state: 'blocked' } }).find('.fill').classes()).toContain('fill--blocked')
    expect(mount(ProgressBar, { props: { state: 'default' } }).find('.fill').classes()).toContain('fill--default')
  })
})

describe('C13 · GateModal 审批弹层（FR-06 / FR-12 / FR-13 / R6 / R7 / R10）', () => {
  const impact = {
    task: 'P5 落地页文案与发布',
    level: '外部副作用',
    levelHint: '发布 / 通知 / 写库，须人工授权',
    scope: '对外发布页面，可被公开访问',
    dod: '文案过审且发布链接可访问',
    depsText: 'P3 MVP · done'
  }

  it('open=false 不渲染；open=true 渲染 dialog 语义', () => {
    expect(mount(GateModal, { props: { open: false }, ...teleportStub }).find('[role="dialog"]').exists()).toBe(false)
    const w = mount(GateModal, { props: { open: true, impact }, ...teleportStub, attachTo: document.body })
    const dialog = w.find('[role="dialog"]')
    expect(dialog.exists()).toBe(true)
    expect(dialog.attributes('aria-modal')).toBe('true')
    expect(dialog.attributes('aria-labelledby')).toBe('gate-title')
    w.unmount()
  })

  it('5 行影响信息齐备且逐字展示（R10 不折叠）', () => {
    const w = mount(GateModal, { props: { open: true, impact }, ...teleportStub })
    const text = w.text()
    ;['任务', '权限级别', '影响范围', '验收标准', '依赖状态', '审计编号'].forEach((k) => expect(text).toContain(k))
    expect(text).toContain(impact.task)
    expect(text).toContain(impact.scope)
    expect(text).toContain(impact.dod)
    expect(text).toContain(impact.depsText)
    expect(w.findAll('.impact-row')).toHaveLength(6)
  })

  it('impact=null 时 6 行仍渲染并降级为占位符，不崩溃', () => {
    const w = mount(GateModal, { props: { open: true, impact: null }, ...teleportStub })
    expect(w.findAll('.impact-row')).toHaveLength(6)
    expect(w.text()).toContain('—')
  })

  it('F04 · 审计编号回显：audit=null 显示「—」空态，audit 有值显示编号', () => {
    const none = mount(GateModal, { props: { open: true, impact, audit: null }, ...teleportStub })
    expect(none.text()).toContain('审计编号')
    expect(none.text()).toContain('—')
    const have = mount(GateModal, { props: { open: true, impact, audit: { id: 'AUD-7F3A' } }, ...teleportStub })
    expect(have.text()).toContain('AUD-7F3A')
  })

  it('F04 · Tier B：有 history 时按序渲染决策轨迹与中文决策词，且 6 行 impact-row 不变', () => {
    const w = mount(GateModal, {
      props: {
        open: true,
        impact,
        audit: {
          id: 'AUD-9', status: 'revoked', canRevoke: false,
          history: [
            { id: 8, decision: 'approved', decidedAt: '09:00', actor: 'joe', reason: '文案过审' },
            { id: 9, decision: 'revoked', decidedAt: '09:05', actor: 'joe', reason: '' }
          ]
        }
      },
      ...teleportStub
    })
    expect(w.find('.gate-audit').exists()).toBe(true)
    expect(w.findAll('.audit-item')).toHaveLength(2)
    const text = w.text()
    expect(text).toContain('决策轨迹 · 2 条（只追加）')
    expect(text).toContain('已授权')
    expect(text).toContain('已撤销')
    expect(text).toContain('09:00')
    expect(text).toContain('文案过审')
    expect(w.findAll('.impact-row')).toHaveLength(6)
  })

  it('F04 · Tier B：无 history（旧单对象 / null）不渲染轨迹，保持原空态', () => {
    const have = mount(GateModal, { props: { open: true, impact, audit: { id: 'AUD-7F3A' } }, ...teleportStub })
    expect(have.find('.gate-audit').exists()).toBe(false)
    expect(have.text()).toContain('AUD-7F3A')
    const none = mount(GateModal, { props: { open: true, impact, audit: null }, ...teleportStub })
    expect(none.find('.gate-audit').exists()).toBe(false)
    expect(none.text()).toContain('—')
  })

  it('F04 · 已授权（gateDone）底部显示「撤销授权 / 关闭」并 emit revoke', async () => {
    const w = mount(GateModal, { props: { open: true, impact, gateDone: true }, ...teleportStub })
    expect(w.text()).toContain('撤销授权')
    expect(w.text()).toContain('关闭')
    expect(w.text()).not.toContain('授权执行')
    const revoke = w.findAll('button').find((b) => b.text().includes('撤销授权'))
    await revoke.trigger('click')
    expect(w.emitted('revoke')).toHaveLength(1)
  })

  it('F04 · 未授权（gateDone=false）底部仍是「授权执行 / 拒绝并转人工」', () => {
    const w = mount(GateModal, { props: { open: true, impact }, ...teleportStub })
    expect(w.text()).toContain('授权执行')
    expect(w.text()).toContain('拒绝并转人工')
    expect(w.text()).not.toContain('撤销授权')
  })

  it('按钮文案明确：授权执行 / 拒绝并转人工（R6 不诱导、不默认聚焦）', () => {
    const w = mount(GateModal, { props: { open: true, impact, focusSeq: 1 }, ...teleportStub })
    expect(w.text()).toContain('授权执行')
    expect(w.text()).toContain('拒绝并转人工')
    expect(w.find('[role="dialog"]').attributes('tabindex')).toBe('-1')
  })

  it('Escape 只触发一次 cancel（无重复日志风险）', async () => {
    const w = mount(GateModal, { props: { open: true, impact }, ...teleportStub })
    await w.find('[role="dialog"]').trigger('keydown', { key: 'Escape' })
    expect(w.emitted('cancel')).toHaveLength(1)
  })

  it('授权 / 拒绝 / 关闭 X 分别 emit 对应事件', async () => {
    const w = mount(GateModal, { props: { open: true, impact }, ...teleportStub })
    const btns = w.findAll('button')
    const approve = btns.find((b) => b.text().includes('授权执行'))
    const reject = btns.find((b) => b.text().includes('拒绝并转人工'))
    await approve.trigger('click')
    await reject.trigger('click')
    await w.find('.close-x').trigger('click')
    expect(w.emitted('approve')).toHaveLength(1)
    expect(w.emitted('reject')).toHaveLength(1)
    expect(w.emitted('cancel')).toHaveLength(1)
  })

  it('焦点环：关闭时恢复 body overflow、卸载时清理', () => {
    const w = mount(GateModal, { props: { open: true, impact }, ...teleportStub, attachTo: document.body })
    w.unmount()
    expect(document.body.style.overflow).toBe('')
  })
})

describe('C14 · ToastHost 宿主（aria-live / 不抢焦点）', () => {
  it('role=status + aria-live=polite，初始无 toast', () => {
    vi.useFakeTimers()
    const w = mount(ToastHost, { ...teleportStub })
    expect(toastHost(w).attributes('role')).toBe('status')
    expect(toastHost(w).attributes('aria-live')).toBe('polite')
    expect(w.find('.toast').exists()).toBe(false)
    w.unmount()
    vi.useRealTimers()
  })

  it('store.showToast 后渲染文本，clearToast 后消失', async () => {
    vi.useFakeTimers()
    const store = useMissionStore()
    const w = mount(ToastHost, { ...teleportStub })
    store.showToast('至少召集 2 位角色')
    await nextTick()
    expect(w.text()).toContain('至少召集 2 位角色')
    store.clearToast()
    await nextTick()
    expect(w.find('.toast').exists()).toBe(false)
    w.unmount()
    vi.useRealTimers()
  })
})

describe('C08 / C04 · PlanRow 与 PlanCheck 键盘可达', () => {
  const item = { ...PLAN_SEED[0], on: true }

  it('role=checkbox + aria-checked + Space/Enter 触发 toggle-plan', async () => {
    const w = mount(PlanRow, { props: { item } })
    const check = w.find('.plan-check')
    expect(check.attributes('role')).toBe('checkbox')
    expect(check.attributes('aria-checked')).toBe('true')
    await check.trigger('keydown', { key: ' ' })
    await check.trigger('keydown', { key: 'Enter' })
    expect(w.emitted('toggle-plan')).toHaveLength(2)
  })

  it('点击勾选 / 改派 / 移除分别 emit 对应动作', async () => {
    const w = mount(PlanRow, { props: { item } })
    await w.find('.plan-check').trigger('click')
    const btns = w.findAll('.row-ops button')
    await btns[0].trigger('click')
    await btns[1].trigger('click')
    expect(w.emitted('toggle-plan')).toHaveLength(1)
    expect(w.emitted('cycle-agent')).toHaveLength(1)
    expect(w.emitted('remove-plan')).toHaveLength(1)
  })

  it('on=false 时 is-off 半透明态；DoD 与依赖 chip 渲染', () => {
    const off = mount(PlanRow, { props: { item: { ...item, on: false } } })
    expect(off.find('article.plan-row').classes()).toContain('is-off')
    const p5 = mount(PlanRow, { props: { item: { ...PLAN_SEED[4], on: true } } })
    expect(p5.text()).toContain('DoD')
    expect(p5.text()).toContain('依赖 P3')
  })
})

describe('C09 · TaskRow 恢复态与三级处置（V9 / FR-07 / R12）', () => {
  const external = PLAN_SEED[4]

  it('awaiting-reauth：显示「审批已取消 · 待重新授权」与「重新提请授权」，无完成徽章', () => {
    const w = mount(TaskRow, {
      props: { item: external, task: { status: 'review', progress: 80, note: '审批被取消' }, gateOpen: false, gateDone: false }
    })
    expect(w.text()).toContain('审批已取消 · 待重新授权')
    expect(w.text()).toContain('重新提请授权')
    expect(w.text()).not.toContain('100%')
    expect(w.find('.reauth').exists()).toBe(true)
    expect(w.find('.ops').exists()).toBe(false)
  })

  it('恢复控件 emit(reopen-gate) 且键盘可达（button 原生可聚焦）', async () => {
    const w = mount(TaskRow, {
      props: { item: external, task: { status: 'review', progress: 80, note: '' }, gateOpen: false, gateDone: false }
    })
    const btn = w.find('[data-act="reopen-gate"]')
    expect(btn.exists()).toBe(true)
    expect(btn.element.tagName).toBe('BUTTON')
    await btn.trigger('click')
    expect(w.emitted('reopen-gate')).toEqual([[external.id]])
  })

  it('gateOpen=true 时不误判恢复态（显示正常待授权徽章）', () => {
    const w = mount(TaskRow, {
      props: { item: external, task: { status: 'review', progress: 80, note: '' }, gateOpen: true, gateDone: false }
    })
    expect(w.find('.reauth').exists()).toBe(false)
    expect(w.text()).toContain('待授权')
  })

  it('blocked / escalated 显示三个处置按钮并 emit retry/reassign/escalate', async () => {
    for (const status of ['blocked', 'escalated']) {
      const w = mount(TaskRow, {
        props: { item: PLAN_SEED[2], task: { status, progress: 18, note: '' }, gateOpen: false, gateDone: false }
      })
      expect(w.findAll('.ops button')).toHaveLength(3)
      const btns = w.findAll('.ops button')
      await btns[0].trigger('click')
      await btns[1].trigger('click')
      await btns[2].trigger('click')
      expect(w.emitted('retry')).toHaveLength(1)
      expect(w.emitted('reassign')).toHaveLength(1)
      expect(w.emitted('escalate')).toHaveLength(1)
    }
  })

  it('done 态不显示处置区，进度条为 done 态', () => {
    const w = mount(TaskRow, {
      props: { item: PLAN_SEED[0], task: { status: 'done', progress: 100, note: '已完成' }, gateOpen: false, gateDone: true }
    })
    expect(w.find('.ops').exists()).toBe(false)
    expect(w.find('.fill').classes()).toContain('fill--done')
  })
})

describe('L06 · Stage01Intake 内嵌 C03/C05/C06 渲染与 FR-12 例外', () => {
  it('6 位角色 chip、3 个 text-input、1 个 text-area，aria-pressed 随 store.roles', () => {
    const w = mount(Stage01Intake, { ...teleportStub })
    expect(w.findAll('.role-chip')).toHaveLength(6)
    expect(w.findAll('.text-input')).toHaveLength(3)
    expect(w.findAll('.text-area')).toHaveLength(1)
    const pressed = w.findAll('.role-chip').filter((c) => c.attributes('aria-pressed') === 'true')
    expect(pressed).toHaveLength(4)
  })

  it('点击角色 chip 走 store.dispatch(toggle-role)，v-model 直写 store 字段', async () => {
    const store = useMissionStore()
    const w = mount(Stage01Intake, { ...teleportStub })
    await w.findAll('.role-chip')[4].trigger('click')
    expect(store.roles).toContain('design')
    const input = w.findAll('.text-input')[0]
    await input.setValue('新议题')
    expect(store.topic).toBe('新议题')
  })

  it('FR-12 例外：输入框 focus 用边框 + 光环，不叠加全局 outline', () => {
    const s1 = read(path.join(SRC, 'components/stages/Stage01Intake.vue'))
    expect(s1).toMatch(/\.text-input:focus[\s\S]*?outline:\s*none/)
    expect(s1).toContain('box-shadow: 0 0 0 3px var(--focus-ring-wash)')
    expect(s1).toContain("border-color: var(--accent)")
  })

  it('组件内零硬编码 hex / rgba（V2③ 越界断言）', () => {
    const s1 = read(path.join(SRC, 'components/stages/Stage01Intake.vue'))
    expect(s1).not.toMatch(/#[0-9a-fA-F]{3,8}\b/)
    expect(s1).not.toMatch(/rgba\s*\(/)
  })

  it('F06 · 模板下拉：store.templates 有值渲染选项，空值显示回退提示', () => {
    const store = useMissionStore()
    const empty = mount(Stage01Intake, { ...teleportStub })
    expect(empty.text()).toContain('模板接口暂未提供数据，已载入默认事实基线')
    store.templates = [{ code: 'tpl-a', title: '小程序增长复盘' }]
    const filled = mount(Stage01Intake, { ...teleportStub })
    const opts = filled.findAll('option').map((o) => o.text())
    expect(opts).toContain('小程序增长复盘')
  })

  it('F06 · 套用模板走 store.applyTemplate 填充四字段（不触发 Agent 执行）', async () => {
    const store = useMissionStore()
    store.templates = [{
      code: 'tpl-a', title: 'T', topic: 'T 主题', budget: '¥10',
      deadline: '7 天', forbid: '无', roles: ['pm', 'eng']
    }]
    const w = mount(Stage01Intake, { ...teleportStub })
    await w.find('select.tmpl-select').setValue('tpl-a')
    expect(store.topic).toBe('T 主题')
    expect(store.budget).toBe('¥10')
    expect(store.roles).toEqual(['pm', 'eng'])
  })
})


// ============================================================================
// D4 议事 loading 标识 + 响应性回归（Stage02Deliberation）
//
// 判据：
//   · loading 态渲染醒目状态块（.loading-box + spinner 文案），无需刷新页面；
//   · store 切 dynamic/ready 后组件自动更新——回归护栏：getter 取值曾被
//     `const discussion = store.discussion` 固化，导致完成后只能手动刷新才显示。
// ============================================================================
import { nextTick as _nextTick } from 'vue'

describe('D4 · Stage02 议事 loading 与响应性', () => {
  const mountStage02 = async () => {
    const { default: Stage02Deliberation } = await import('@/components/stages/Stage02Deliberation.vue')
    return mount(Stage02Deliberation)
  }

  it('loading 态渲染醒目 loading 块（spinner + 进度文案）', async () => {
    const s = useMissionStore()
    s.deliberationStatus = 'loading'
    const w = await mountStage02()
    const box = w.find('.loading-box')
    expect(box.exists()).toBe(true)
    expect(box.find('.spinner').exists()).toBe(true)
    expect(box.text()).toContain('正在逐角色调用真实接口生成议事')
    expect(box.attributes('role')).toBe('status') // aria-live：屏幕阅读器可感知
  })

  it('loading 完成切 dynamic 后自动更新，无需刷新页面（响应性回归）', async () => {
    const s = useMissionStore()
    s.deliberationStatus = 'loading'
    const w = await mountStage02()
    expect(w.find('.loading-box').exists()).toBe(true)
    // 挂载瞬间记录 fixture 基线首条发言，随后切 dynamic
    const baselineTx = w.find('.speech .tx').text()
    s.dynamicDiscussion = [
      { tm: '10:00', at: '2026-11-15T06:00:00Z', role: 'pm', stance: 'support', tx: '动态议事发言·响应性验证' },
      { tm: '10:03', role: 'eng', stance: 'cond', tx: '第二条动态发言' }
    ]
    s.dynamicConsensus = { tx: '动态共识文本·响应性验证', meta: { roles: 2, degree: '86%', rounds: 1 } }
    s.deliberationSource = 'dynamic'
    s.deliberationStatus = 'ready'
    await _nextTick()
    expect(w.find('.loading-box').exists()).toBe(false)
    expect(w.text()).toContain('动态议事发言·响应性验证')
    expect(w.text()).toContain('动态共识文本·响应性验证')
    // 基线文本被动态内容替换（不再渲染旧的 fixture 逐字内容）
    expect(w.text()).not.toContain(baselineTx)
  })

  it('非 loading 态不渲染 loading 块（fixture 基线默认态）', async () => {
    const s = useMissionStore()
    s.deliberationStatus = 'idle'
    const w = await mountStage02()
    expect(w.find('.loading-box').exists()).toBe(false)
    expect(w.find('.speech').exists()).toBe(true) // 基线发言正常渲染
  })
})

// 服务端驱动推进：/advance 在途时「推进执行」按钮显示 loading 并禁用。
describe('D4 · OrchestratorHeader 推进按钮 loading', () => {
  it('advanceLoading=true → 按钮 is-loading / 禁用 / spinner；false 时可点击', async () => {
    const { default: OrchestratorHeader } = await import('@/components/exec/OrchestratorHeader.vue')
    const busy = mount(OrchestratorHeader, {
      props: { execStep: 1, advanceLoading: true }
    })
    const b = btn(busy)
    expect(b.classes()).toContain('is-loading')
    expect(b.attributes('disabled')).toBeDefined()
    expect(busy.find('.spinner').exists()).toBe(true)

    const idle = mount(OrchestratorHeader, {
      props: { execStep: 1, advanceLoading: false }
    })
    await btn(idle).trigger('click')
    expect(idle.emitted('advance')).toHaveLength(1)
  })
})

// 专家议事生成中：后续步骤执行按钮置灰（UI 层）
describe('D4 · 议事生成中后续步骤置灰', () => {
  it('StageRail：阶段 3–5 置灰且 locked，当前阶段与 1–2 保持可达', async () => {
    const { default: StageRail } = await import('@/components/layout/StageRail.vue')
    const s = useMissionStore()
    s.stage = 2
    s.maxStage = 5 // 已全部解锁（刷新复原场景）
    s.deliberationStatus = 'loading'
    const w = mount(StageRail)
    const tabs = w.findAll('button.stage-tab')
    expect(tabs).toHaveLength(5)
    expect(tabs[0].attributes('disabled')).toBeUndefined()
    expect(tabs[1].attributes('disabled')).toBeUndefined()
    expect(tabs[2].attributes('disabled')).toBeDefined()
    expect(tabs[3].attributes('disabled')).toBeDefined()
    expect(tabs[4].attributes('disabled')).toBeDefined()
    expect(tabs[2].classes()).toContain('is-locked')
    // 完成后恢复
    s.deliberationStatus = 'ready'
    await nextTick()
    expect(w.findAll('button.stage-tab')[2].attributes('disabled')).toBeUndefined()
  })

  it('ModeBar：议事生成中一键运行禁用且提示「议事生成中」', async () => {
    const { default: ModeBar } = await import('@/components/layout/ModeBar.vue')
    const s = useMissionStore()
    s.auto = true
    s.deliberationStatus = 'loading'
    const w = mount(ModeBar)
    expect(btn(w).attributes('disabled')).toBeDefined()
    expect(w.text()).toContain('议事生成中')
    s.deliberationStatus = 'ready'
    await nextTick()
    expect(btn(w).attributes('disabled')).toBeUndefined()
  })

  it('Stage02：议事生成中「编译为执行计划」禁用', async () => {
    const { default: Stage02 } = await import('@/components/stages/Stage02Deliberation.vue')
    const s = useMissionStore()
    s.deliberationStatus = 'loading'
    const w = mount(Stage02)
    expect(btn(w).attributes('disabled')).toBeDefined()
    s.deliberationStatus = 'ready'
    await nextTick()
    expect(btn(w).attributes('disabled')).toBeUndefined()
  })

  it('OrchestratorHeader：议事生成中推进执行/进入结果交付均禁用', async () => {
    const { default: Header } = await import('@/components/exec/OrchestratorHeader.vue')
    const w = mount(Header, {
      props: { execStep: 1, allSettled: true, deliberationPending: true }
    })
    const bs = w.findAll('button.app-btn')
    expect(bs[0].attributes('disabled')).toBeDefined()
    expect(bs[1].attributes('disabled')).toBeDefined()
    expect(w.text()).toContain('等待专家议事')
  })
})

// 5 步编排面板（内联于 App.vue，不新增 .vue 文件）
describe('5 步编排 · 面板渲染', () => {
  it('flowPanelOpen 时展示 5 步、模式切换与最终报告', async () => {
    const { default: App } = await import('@/App.vue')
    const s = useMissionStore()
    s.missionId = 10
    s.flowPanelOpen = true
    s.flowStatus = 'ready'
    s.flowSteps = [1, 2, 3, 4, 5].map((n) => ({
      step_no: n, name: `S${n}`, artifact: { step: n }, run_ids: []
    }))
    s.flowFinalReport = { status: 'PASS', summary: '全部达标', issues: [] }
    const w = mount(App, teleportStub)
    expect(w.find('.flow-panel').exists()).toBe(true)
    expect(w.findAll('.flow-step')).toHaveLength(5)
    expect(w.findAll('.flow-step.is-done')).toHaveLength(5)
    expect(w.text()).toContain('最终交付报告')
    expect(w.text()).toContain('全部达标')
    expect(w.text()).toContain('收起编排') // 展开态入口按钮文案
    w.unmount()
  })

  it('产物按语义渲染而非 JSON 直陈（目标/竞品/任务表/状态）', async () => {
    const { default: App } = await import('@/App.vue')
    const s = useMissionStore()
    s.missionId = 10
    s.flowPanelOpen = true
    s.flowStatus = 'ready'
    s.flowSteps = [
      {
        step_no: 1, name: 'S1', run_ids: [],
        artifact: { topic: '「小ai导购」上线前准备', goals: ['完成竞品调研'], constraints: ['需在上线前完成'] }
      },
      {
        step_no: 2, name: 'S2', run_ids: [],
        artifact: {
          research: { competitors: ['淘宝问问', '京东言犀'], market_gap: '缺中立比价', recommendations: ['聚焦 3C'] },
          compliance: { risk_items: ['爬取评论有合规风险'], passed: false, fix_suggestions: ['只用公开渠道'] },
          tech: '## 总体结论\n整体可行\n\n| 模块 | 可行性 |\n|---|---|\n| 对话引擎 | 高 |'
        }
      },
      {
        step_no: 3, name: 'S3', run_ids: [],
        artifact: {
          tasks: [{ code: 'T01', title: '定位品类', deps: [] }, { code: 'T03', title: '数据源接入', deps: ['T01'] }],
          deadline: '上线前', owner: '项目组'
        }
      },
      {
        step_no: 4, name: 'S4', run_ids: [],
        artifact: {
          execution_result: '共 2 项任务',
          tasks: [{ code: 'T01', title: '定位品类', status: 'done', answer: '已定 3C' }],
          summary: { total: 2, done: 1, failed: 0, blocked: 1 }
        }
      },
      {
        step_no: 5, name: 'S5', run_ids: [],
        artifact: { status: 'PASS', summary: '全部达标', issues: [] }
      }
    ]
    const w = mount(App, teleportStub)
    // ① 约束：目标/约束渲染为标签，不是 JSON 字符串
    expect(w.find('.flow-view-topic').text()).toContain('小ai导购')
    expect(w.findAll('.flow-view-tags .tag').length).toBeGreaterThanOrEqual(2)
    // ② 议事：竞品逐条列出 + 合规未通过徽章 + 表格渲染为 table
    const html = w.html()
    expect(html).toContain('竞品调研')
    expect(html).toContain('淘宝问问')
    expect(html).toContain('市场空白')
    expect(html).toContain('未通过')
    expect(w.findAll('.flow-view-table').length).toBeGreaterThanOrEqual(1)
    // ③ 计划：任务表含代号与依赖
    expect(html).toContain('T03')
    expect(html).toContain('数据源接入')
    expect(html).toContain('负责人')
    // ④ 派发：统计徽章 + 任务状态
    expect(html).toContain('完成 1')
    expect(html).toContain('阻塞 1')
    expect(html).toContain('已定 3C')
    // ⑤ 验收：PASS 徽章
    expect(html).toContain('PASS')
    // 全局：不再出现 JSON 直陈的痕迹
    expect(html).not.toContain('&quot;competitors&quot;')
    expect(html).not.toContain('&quot;market_gap&quot;')
    w.unmount()
  })

  it('子任务交付：默认折叠 + 展开为结构化 markdown（加粗/标题/列表）', async () => {
    const { default: App } = await import('@/App.vue')
    const s = useMissionStore()
    s.missionId = 10
    s.flowPanelOpen = true
    s.flowStatus = 'ready'
    const answer = [
      '# T1 交付: 竞品数据源白名单（公开渠道/授权API）',
      '',
      '--- ## 一、交付物',
      '',
      '1. 竞品调研合规覆盖 ✅ **状态**：基础包已就位',
      '',
      '## 二、验收口径',
      '',
      '**结论**：本 Agent 为只读分析。'
    ].join('\n')
    s.flowSteps = [{
      step_no: 4, name: 'S4', run_ids: [],
      artifact: {
        execution_result: '共 1 项任务',
        tasks: [{ code: 'T1', title: '数据源授权申请', status: 'done', answer, wave: 1 }],
        summary: { total: 1, done: 1, failed: 0, blocked: 0 }
      }
    }]
    const w = mount(App, teleportStub)
    // 默认折叠：details 存在且未 open
    const box = w.find('.flow-view-task-box')
    expect(box.exists()).toBe(true)
    expect(box.attributes('open')).toBeUndefined()
    // 折叠态只显示摘要：固定前缀已剥离、不出现 markdown 原文标记
    const head = w.find('.flow-view-task-head')
    expect(head.text()).toContain('竞品数据源白名单（公开渠道/授权API）')
    expect(head.text()).not.toContain('交付')
    expect(head.text()).not.toContain('**')
    // 展开态正文不再重复摘要那一行
    expect(w.find('.flow-view-md').text()).not.toContain('T1 交付')
    // 展开态内容已渲染为结构化 DOM（不是一坨纯文本）
    const md = w.find('.flow-view-md')
    expect(md.exists()).toBe(true)
    expect(md.findAll('.flow-view-md-h').length).toBeGreaterThanOrEqual(2)
    expect(md.findAll('.flow-view-md-list').length).toBeGreaterThanOrEqual(1)
    expect(md.findAll('.is-bold').length).toBeGreaterThanOrEqual(1)
    expect(md.find('.flow-view-md-hr').exists()).toBe(true)
    w.unmount()
  })

  it('失败子任务：显示人话原因 + 提供任务级重跑入口', async () => {
    const { default: App } = await import('@/App.vue')
    const s = useMissionStore()
    s.missionId = 10
    s.flowPanelOpen = true
    s.flowStatus = 'ready'
    s.flowSteps = [{
      step_no: 4, name: 'S4', run_ids: [],
      artifact: {
        execution_result: '共 2 项任务',
        tasks: [
          {
            code: 'T07', title: 'MVP 开发', status: 'done', answer: '已交付',
            agent: '子任务执行官-T07', model: 'hy', at: '2026-11-18 10:00:00', elapsed_ms: 2300
          },
          { code: 'T08', title: '第三方价格数据接入', status: 'failed', reason: 'execution_not_expired' }
        ],
        summary: { total: 2, done: 1, failed: 1, blocked: 0 }
      }
    }]
    const w = mount(App, teleportStub)
    // 失败原因是人话，不再是裸校验名
    expect(w.find('.flow-view-hint').text()).toContain('票据已过期')
    expect(w.text()).not.toContain('execution_not_expired')
    // 第一梯队 #4：任务详情展示调用轨迹（agent/model/耗时/时刻）
    const trace = w.find('.flow-view-trace')
    expect(trace.exists()).toBe(true)
    expect(trace.text()).toContain('子任务执行官-T07')
    expect(trace.text()).toContain('耗时 2.3s')
    // 失败任务有重跑按钮，已完成任务没有
    const retryBtns = w.findAll('.flow-view-task-retry')
    expect(retryBtns).toHaveLength(1)
    w.unmount()
  })

  it('未落库时运行按钮禁用并提示', async () => {
    const { default: App } = await import('@/App.vue')
    const s = useMissionStore()
    s.missionId = null
    s.flowPanelOpen = true
    const w = mount(App, teleportStub)
    const runBtn = w.findAll('.flow-panel button.app-btn')[0]
    expect(runBtn.attributes('disabled')).toBeDefined()
    expect(w.text()).toContain('议题尚未落库')
    w.unmount()
  })

  it('已落库但无编排产物：显示空态提示，不展示旧议题内容', async () => {
    const { default: App } = await import('@/App.vue')
    const s = useMissionStore()
    s.missionId = 7
    s.flowPanelOpen = true
    s.flowStatus = 'idle'
    s.flowSteps = []
    s.flowFinalReport = null
    const w = mount(App, teleportStub)
    expect(w.find('.flow-empty').exists()).toBe(true)
    expect(w.text()).toContain('尚无 5 步编排产物')
    w.unmount()
  })
})

// 顶栏独立 Tab · 历史提案（内联于 App.vue，不新增 .vue 文件）
describe('顶栏历史提案 Tab · 渲染', () => {
  it('两个 Tab 互斥切换：历史态隐藏五阶段轨道与工作台', async () => {
    const { default: App } = await import('@/App.vue')
    const s = useMissionStore()
    s.historyItems = [{
      id: 21, topic: '小ai导购上线前准备', stage: 5, max_stage: 5,
      verified: 1, created_at: '2026-11-16 02:25:34',
      flow_id: 'f21', flow_status: 'completed',
      verdict_status: 'PASS', verdict_summary: '竞品调研已完成，11 项任务全部交付',
      steps_done: 5
    }]
    s.historyTotal = 1
    const w = mount(App, teleportStub)
    const tabs = w.findAll('.view-tab')
    expect(tabs).toHaveLength(3)
    expect(tabs[0].text()).toBe('当前议题')
    expect(tabs[1].text()).toBe('历史提案')
    expect(tabs[2].text()).toContain('待我处理')
    expect(w.find('.history-view').exists()).toBe(false)

    await tabs[1].trigger('click')
    await nextTick()
    expect(w.find('.history-view').exists()).toBe(true)
    expect(w.find('.rail-row').exists()).toBe(false)
    expect(w.find('.workbench').exists()).toBe(false)
    expect(w.text()).toContain('小ai导购上线前准备')
    expect(w.text()).toContain('验收通过')
    expect(w.text()).toContain('竞品调研已完成')
    expect(w.text()).toContain('#21')
    // 每行必须有可点的详情入口（长摘要不得把操作区挤出视口）
    const actions = w.find('.history-actions')
    expect(actions.exists()).toBe(true)
    expect(actions.text()).toContain('查看结论')
    expect(actions.text()).toContain('打开议题')
    expect(actions.find('.history-delete').text()).toBe('删除')

    await tabs[0].trigger('click')
    await nextTick()
    expect(w.find('.history-view').exists()).toBe(false)
    expect(w.find('.rail-row').exists()).toBe(true)
    w.unmount()
  })

  it('待我处理 Tab：收件箱列表与去审批入口，切换回议题恢复工作台', async () => {
    const { default: App } = await import('@/App.vue')
    const s = useMissionStore()
    s.pendingGates = [{
      mission_id: 42, topic: '发布落地页授权', gate_label: 'Gate 2',
      opened_at: '2026-11-18 11:00:00', budget: 'B', deadline: 'D',
      stage: 4, exec_step: 6
    }]
    s.pendingGatesTotal = 1
    const pendingItem = s.pendingGates[0]
    const openSpy = vi.spyOn(s, 'openPendingGate').mockResolvedValue(undefined)
    const w = mount(App, teleportStub)
    const tabs = w.findAll('.view-tab')

    await tabs[2].trigger('click')
    await nextTick()
    expect(w.find('.review-view').exists()).toBe(true)
    expect(w.find('.rail-row').exists()).toBe(false)
    expect(w.find('.workbench').exists()).toBe(false)
    expect(w.text()).toContain('发布落地页授权')
    expect(w.text()).toContain('#42')
    expect(w.text()).toContain('Gate 2')
    const approveBtn = w.find('.review-actions button')
    expect(approveBtn.text()).toContain('去审批')
    await approveBtn.trigger('click')
    expect(openSpy).toHaveBeenCalledWith(pendingItem)

    await tabs[0].trigger('click')
    await nextTick()
    expect(w.find('.review-view').exists()).toBe(false)
    expect(w.find('.workbench').exists()).toBe(true)
    w.unmount()
  })

  it('展开历史轮次可看到每轮当时结论与 issues，而非 JSON 直陈', async () => {
    const { default: App } = await import('@/App.vue')
    const s = useMissionStore()
    s.topView = 'history'
    s.historyItems = [{
      id: 21, topic: '历史提案', verdict_status: 'PASS', verdict_summary: '本轮全部达标'
    }]
    s.historyRounds[21] = {
      source: 'audit', mission_id: 21, total: 2,
      flows: [
        {
          flow_id: 'f2', mode: 'live', status: 'completed',
          started_at: '2026-11-16 02:25:34', completed_at: '2026-11-16 02:40:10',
          steps_done: 5,
          verdict: { status: 'PASS', summary: '第二轮达标', issues: ['缺少合规复核佐证'] },
          final_report: { status: 'PASS', summary: '第二轮达标', issues: [] }
        },
        {
          flow_id: 'f1', mode: 'dry_run', status: 'completed',
          started_at: '2026-11-15 18:00:00', completed_at: '', steps_done: 5,
          verdict: { status: 'PENDING', summary: '第一轮演练', issues: [] },
          final_report: { status: 'PENDING', summary: '第一轮演练', issues: [] }
        }
      ]
    }
    const w = mount(App, teleportStub)
    expect(w.findAll('.history-round')).toHaveLength(0)
    const actionBtns = w.findAll('.history-actions button.app-btn')
    expect(actionBtns).toHaveLength(2)
    await actionBtns[0].trigger('click')
    await nextTick()
    const rounds = w.findAll('.history-round')
    expect(rounds).toHaveLength(2)
    expect(rounds[0].find('.history-round-no').text()).toContain('第 2 轮')
    expect(rounds[0].find('.history-round-latest').exists()).toBe(true)
    expect(rounds[0].text()).toContain('验收通过')
    expect(rounds[0].text()).toContain('第二轮达标')
    expect(rounds[0].find('.history-round-issues-title').text()).toContain('遗留问题 1 项')
    expect(rounds[0].text()).toContain('缺少合规复核佐证')
    // flow_id 不再占据头部主视觉：默认折叠在「技术标识」里
    const meta = rounds[0].find('.history-round-meta')
    expect(meta.exists()).toBe(true)
    expect(meta.attributes('open')).toBeUndefined()
    expect(meta.text()).toContain('f2')
    expect(rounds[1].text()).toContain('演练结论')
    expect(rounds[1].text()).toContain('第一轮演练')
    expect(w.html()).not.toContain('&quot;status&quot;')
    w.unmount()
  })
})

// 退回复跑 UI（T4）：退回按钮、成本确认、沿用标、历史追溯
describe('退回复跑 · 渲染与交互', () => {
  it('Step 2–5 有退回按钮；最后一次退回前的步骤标「沿用待复核」', async () => {
    const { default: App } = await import('@/App.vue')
    const s = useMissionStore()
    s.missionId = 21
    s.flowPanelOpen = true
    s.flowStatus = 'ready'
    s.flowSteps = [1, 2, 3, 4, 5].map((n) => ({ step_no: n, artifact: {}, run_ids: [`r${n}`] }))
    s.flowRollbacks = [{ from_step: 3, reason: '合规缺佐证', at: '2026-11-17 02:15:33' }]
    const w = mount(App, teleportStub)
    expect(w.findAll('.flow-step-rollback')).toHaveLength(4)
    expect(w.findAll('.flow-step-reused')).toHaveLength(2)
    expect(w.findAll('.flow-step-reused')[0].text()).toContain('沿用待复核')
    w.unmount()
  })

  it('点击退回：先填原因再确认成本，reason 传入 store', async () => {
    const { default: App } = await import('@/App.vue')
    const s = useMissionStore()
    s.missionId = 21
    s.flowPanelOpen = true
    s.flowStatus = 'ready'
    s.flowMode = 'live'
    s.flowSteps = [1, 2, 3, 4, 5].map((n) => ({ step_no: n, artifact: {}, run_ids: [`r${n}`] }))
    const spy = vi.spyOn(s, 'rollbackFlowStep').mockResolvedValue(undefined)
    const promptSpy = vi.spyOn(window, 'prompt').mockReturnValue('  合规缺佐证  ')
    const confirmSpy = vi.spyOn(window, 'confirm').mockReturnValue(true)
    const w = mount(App, teleportStub)
    await w.findAll('.flow-step-rollback')[1].trigger('click') // Step 3
    expect(promptSpy).toHaveBeenCalled()
    expect(confirmSpy.mock.calls[0][0]).toContain('预计重新调用 LLM 3 次')
    expect(spy).toHaveBeenCalledWith(3, '合规缺佐证', 'live')
    promptSpy.mockRestore(); confirmSpy.mockRestore()
    w.unmount()
  })

  it('历史轮次卡片展示退回链（时间、目标步、原因）', async () => {
    const { default: App } = await import('@/App.vue')
    const s = useMissionStore()
    s.topView = 'history'
    s.historyItems = [{ id: 21, topic: '历史提案', verdict_status: 'PASS' }]
    s.historyRounds[21] = {
      source: 'audit', mission_id: 21, total: 1,
      flows: [{
        flow_id: 'f1', status: 'completed', steps_done: 5,
        verdict: { status: 'PASS', summary: '达标', issues: [] },
        rollbacks: [
          { from_step: 3, reason: '合规缺佐证', actor_ref: 'joe', at: '2026-11-17 02:15:33', kind: 'rollback' },
          { from_step: 5, reason: '摘要漏列问题', actor_ref: 'joe', at: '2026-11-17 02:32:10', kind: 'rollback' }
        ]
      }]
    }
    const w = mount(App, teleportStub)
    await w.find('.history-actions button').trigger('click')
    await nextTick()
    const title = w.find('.history-round-rollbacks-title')
    expect(title.exists()).toBe(true)
    expect(title.text()).toContain('退回记录 2 次')
    const items = w.findAll('.history-round-rollbacks li')
    expect(items).toHaveLength(2)
    expect(items[0].text()).toContain('11-17 02:15')
    expect(items[0].text()).toContain('退回到 Step 3')
    expect(items[0].text()).toContain('合规缺佐证')
    w.unmount()
  })
})

// 第一梯队 #1：Step 5 确定性机检证据条
describe('确定性机检证据展示', () => {
  it('机检全过 → 展示「全部通过」与三条断言', async () => {
    const { default: App } = await import('@/App.vue')
    const s = useMissionStore()
    s.missionId = 21
    s.flowPanelOpen = true
    s.flowStatus = 'ready'
    s.flowSteps = [1, 2, 3, 4, 5].map((n) => ({ step_no: n, artifact: {}, run_ids: [] }))
    s.flowFinalReport = { status: 'PASS', summary: '达标', issues: [] }
    s.flowAcceptance = {
      ok: true,
      checks: [
        { id: 'status_enum', ok: true, detail: 'status=PASS' },
        { id: 'issues_guard', ok: true, detail: 'issues=0' },
        { id: 'dispatch_guard', ok: true, detail: 'failed=0' }
      ]
    }
    const w = mount(App, teleportStub)
    const bar = w.find('.flow-acceptance')
    expect(bar.exists()).toBe(true)
    expect(bar.text()).toContain('确定性机检')
    expect(bar.text()).toContain('全部通过')
    expect(w.findAll('.flow-acceptance-list li')).toHaveLength(3)
    w.unmount()
  })

  it('机检未通过 → 展示「未通过」且失败断言标红', async () => {
    const { default: App } = await import('@/App.vue')
    const s = useMissionStore()
    s.missionId = 21
    s.flowPanelOpen = true
    s.flowStatus = 'ready'
    s.flowSteps = [1, 2, 3, 4, 5].map((n) => ({ step_no: n, artifact: {}, run_ids: [] }))
    s.flowFinalReport = { status: 'PASS', summary: '达标', issues: ['未解决'] }
    s.flowAcceptance = {
      ok: false,
      checks: [{ id: 'issues_guard', ok: false, detail: 'issues=1 status=PASS' }]
    }
    const w = mount(App, teleportStub)
    expect(w.find('.flow-acceptance').text()).toContain('未通过')
    expect(w.find('.flow-acceptance-list .is-bad').exists()).toBe(true)
    w.unmount()
  })

  it('无机检证据（旧数据）→ 不展示机检条', async () => {
    const { default: App } = await import('@/App.vue')
    const s = useMissionStore()
    s.missionId = 21
    s.flowPanelOpen = true
    s.flowStatus = 'ready'
    s.flowSteps = [1, 2, 3, 4, 5].map((n) => ({ step_no: n, artifact: {}, run_ids: [] }))
    s.flowFinalReport = { status: 'PASS', summary: '达标', issues: [] }
    s.flowAcceptance = null
    const w = mount(App, teleportStub)
    expect(w.find('.flow-acceptance').exists()).toBe(false)
    w.unmount()
  })
})

// 5 步模式单选默认真实接口（用户要求 2026-11-18；回归：原先本地 ref 导致刷新回演练）
describe('编排模式单选绑定 store.flowMode', () => {
  it('默认选中「真实接口」，radio 直接反映 store.flowMode', async () => {
    const { default: App } = await import('@/App.vue')
    const s = useMissionStore()
    s.flowPanelOpen = true
    s.flowMode = 'live'
    const w = mount(App, teleportStub)
    const radios = w.findAll('input[type="radio"]')
    const live = radios.find((r) => r.attributes('value') === 'live')
    const dry = radios.find((r) => r.attributes('value') === 'dry_run')
    expect(live.element.checked).toBe(true)
    expect(dry.element.checked).toBe(false)
    w.unmount()
  })

  it('切换 radio 写回 store.flowMode（单一事实源，非本地 ref）', async () => {
    const { default: App } = await import('@/App.vue')
    const s = useMissionStore()
    s.flowPanelOpen = true
    s.flowMode = 'live'
    const w = mount(App, teleportStub)
    const dry = w.findAll('input[type="radio"]').find((r) => r.attributes('value') === 'dry_run')
    await dry.setValue()
    expect(s.flowMode).toBe('dry_run')
    w.unmount()
  })
})

// 结果交付页编排口径：走完 5 步后同屏口径一致（验收 PASS + 达成度 100%）
describe('结果交付页 · 编排口径统一', () => {
  it('Step4 全 done 时达成度 100% 且无「未完成项」，不被本地引擎 0% 干扰', async () => {
    const { default: Stage05Delivery } = await import('@/components/stages/Stage05Delivery.vue')
    const s = useMissionStore()
    // 本地引擎态：P1-P5 仍是 queued（达成度 0% 的来源）
    s.plan = ['P1', 'P2', 'P3'].map((id) => ({
      id, title: id, on: true, type: 'dev', deps: [], dod: '', level: 'internal',
      agent: '', parallel: false, fail: 'retry'
    }))
    s.tasks = {}
    // 编排态：Step4 三个子任务全 done（与验收 PASS 同源）
    s.flowSteps = [{ step_no: 4, artifact: {
      tasks: [
        { code: 'T01', title: '任务1', status: 'done' },
        { code: 'T02', title: '任务2', status: 'done' },
        { code: 'T03', title: '任务3', status: 'done' }
      ],
      summary: { total: 3, done: 3, failed: 0, blocked: 0 }
    } }]
    const w = mount(Stage05Delivery, teleportStub)
    expect(w.find('.ach-num').text()).toContain('100')
    expect(w.find('.ach-sub').text()).toContain('3 / 3')
    expect(w.text()).not.toContain('未完成项')
    w.unmount()
  })

  it('无 Step4 artifact → 回退本地引擎态（原行为不变）', async () => {
    const { default: Stage05Delivery } = await import('@/components/stages/Stage05Delivery.vue')
    const s = useMissionStore()
    s.plan = []
    s.tasks = {}
    s.flowSteps = []
    const w = mount(Stage05Delivery, teleportStub)
    expect(w.find('.ach-num').text()).toContain('0')
    w.unmount()
  })

  it('交付记录展示 requirement_id 别名与已采集 token 用量', async () => {
    const { default: Stage05Delivery } = await import('@/components/stages/Stage05Delivery.vue')
    const s = useMissionStore()
    s.deliveryRecord = {
      requirement_id: 7, mission_id: 7, verdict_status: 'PASS',
      token_usage: { prompt_tokens: 120, completion_tokens: 50, total_tokens: 170, calls: 2, collected: true },
      cost_note: 'token 用量按供应商当期单价换算'
    }
    const w = mount(Stage05Delivery, teleportStub)
    expect(w.text()).toContain('REQ-7')
    expect(w.text()).toContain('170')
    expect(w.text()).toContain('token 用量按供应商当期单价换算')
    w.unmount()
  })

  it('成本未采集时明示而非展示 0 消耗', async () => {
    const { default: Stage05Delivery } = await import('@/components/stages/Stage05Delivery.vue')
    const s = useMissionStore()
    s.deliveryRecord = {
      requirement_id: 8, mission_id: 8, verdict_status: '',
      token_usage: { collected: false, total_tokens: 0 }, cost_note: ''
    }
    const w = mount(Stage05Delivery, teleportStub)
    expect(w.text()).toContain('成本未采集')
    expect(w.text()).not.toContain('REQ-8 0')
    w.unmount()
  })
})
