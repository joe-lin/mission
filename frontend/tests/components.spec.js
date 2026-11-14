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
    const design = read(path.join(ROOT, 'docs/design.md'))
    const rows = design.split('\n').filter((l) => /^\|\s*`(?:App\.vue|components\/)/.test(l))
    const expected = rows.map((l) => l.split('|')[1].trim().replace(/^`|`$/g, '').trim())
    const actual = walk(SRC)
    expect(expected).toHaveLength(21)
    expect(actual.filter((f) => !expected.includes(f))).toEqual([])
    expect(expected.filter((f) => !actual.includes(f))).toEqual([])
  })

  it('C01–C15 在 3.0.1 第 3 列各恰有 1 个宿主', () => {
    const design = read(path.join(ROOT, 'docs/design.md'))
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
    const design = read(path.join(ROOT, 'docs/design.md'))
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
