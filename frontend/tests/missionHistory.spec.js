// 历史提案列表 / 编排轮次视图模型（domain 纯函数层）契约。
// 判据：状态文案与语义色由结论决定；结论缺失时按 verified / flow_status 兜底；
//   轮次结论优先 verdict、回落 final_report；任何脏数据都不抛错。
import { describe, it, expect } from 'vitest'
import {
  flowRoundsView,
  missionHistoryView,
  shortTime,
  verdictKind,
  verdictLabel
} from '@/domain/missionHistory.js'

describe('历史提案 · 列表视图模型', () => {
  it('PASS / PENDING / REJECTED 映射为中文文案与语义色', () => {
    expect(verdictLabel('PASS')).toBe('验收通过')
    expect(verdictKind('PASS')).toBe('ok')
    expect(verdictLabel('PENDING')).toBe('演练结论')
    expect(verdictKind('PENDING')).toBe('info')
    expect(verdictLabel('REJECTED')).toBe('验收驳回')
    expect(verdictKind('REJECTED')).toBe('bad')
    expect(verdictLabel('FAILED')).toBe('运行失败')
    expect(verdictKind('FAILED')).toBe('bad')
  })

  it('列表行归一：时间缩略、结论徽章、摘要、步数', () => {
    const model = missionHistoryView({
      total: 2, limit: 50, offset: 0,
      items: [{
        id: 21, topic: '小ai导购上线前准备', stage: 5, max_stage: 5,
        verified: 1, created_at: '2026-11-16 02:25:34', updated_at: '',
        flow_id: 'flow-21', flow_status: 'completed',
        verdict_status: 'PASS', verdict_summary: '竞品调研已完成', steps_done: 5,
        delete_mode: 'hard'
      }]
    })
    expect(model.total).toBe(2)
    const row = model.items[0]
    expect(row.statusLabel).toBe('验收通过')
    expect(row.statusKind).toBe('ok')
    expect(row.createdAt).toBe('11-16 02:25')
    expect(row.summary).toBe('竞品调研已完成')
    expect(row.flowId).toBe('flow-21')
    expect(row.stepsDone).toBe(5)
    expect(row.deleteMode).toBe('hard')
  })

  it('无结论但 verified=1 → 已验收；都无 → 按 flow_status 兜底', () => {
    const [old, running, none] = missionHistoryView({
      items: [
        { id: 15, verified: 1, flow_status: '' },
        { id: 16, verified: 0, flow_status: 'in_progress' },
        { id: 17, verified: 0, flow_status: '' }
      ]
    }).items
    expect(old.statusLabel).toBe('已验收')
    expect(old.statusKind).toBe('ok')
    expect(running.statusLabel).toBe('编排中')
    expect(none.statusLabel).toBe('未编排')
    expect(none.statusKind).toBe('default')
  })

  it('脏数据不抛错：null / 非数组 / 缺字段一律归零', () => {
    expect(missionHistoryView(null).items).toEqual([])
    expect(missionHistoryView({ items: 'no' }).total).toBe(0)
    const row = missionHistoryView({ items: [null, {}] }).items[1]
    expect(row.id).toBe(0)
    expect(row.statusLabel).toBe('未编排')
    expect(row.createdAt).toBe('')
    expect(row.deleteMode).toBe('soft') // 未知一律走安全的软删除
  })
})

describe('历史提案 · 编排轮次视图模型', () => {
  const payload = {
    source: 'audit', mission_id: 21, total: 2,
    flows: [
      {
        flow_id: 'flow-new', mode: 'live', status: 'completed',
        started_at: '2026-11-16 02:25:34', completed_at: '2026-11-16 02:40:10',
        steps_done: 5, reason: '',
        verdict: {
          status: 'PASS', summary: '本轮全部达标',
          issues: ['缺少合规复核佐证', '外部审批不可控']
        },
        final_report: { status: 'PASS', summary: '报告摘要', issues: [] }
      },
      {
        flow_id: 'flow-old', mode: 'dry_run', status: 'failed',
        started_at: '2026-11-15 18:00:00', completed_at: '2026-11-15 18:02:00',
        steps_done: 3, reason: '执行票据已过期',
        verdict: null,
        final_report: { status: 'PENDING', summary: '演练未出域', issues: [] }
      }
    ]
  }

  it('多轮最近在前，结论取 verdict，issues 逐条保留', () => {
    const model = flowRoundsView(payload)
    expect(model.missionId).toBe(21)
    expect(model.total).toBe(2)
    expect(model.rounds.map((r) => r.flowId)).toEqual(['flow-new', 'flow-old'])
    // 最近在前展示，但编号按时间正序：新一轮是第 2 轮并标注「最近」。
    expect(model.rounds.map((r) => r.roundNo)).toEqual([2, 1])
    expect(model.rounds[0].isLatest).toBe(true)
    expect(model.rounds[1].isLatest).toBe(false)
    const first = model.rounds[0]
    expect(first.verdictLabel).toBe('验收通过')
    expect(first.summary).toBe('本轮全部达标')
    expect(first.issues).toEqual(['缺少合规复核佐证', '外部审批不可控'])
    expect(first.mode).toBe('真实接口')
    expect(first.startedAt).toBe('11-16 02:25')
    expect(first.completedAt).toBe('11-16 02:40')
  })

  it('verdict 缺失时回落 final_report；失败轮次保留 reason', () => {
    const old = flowRoundsView(payload).rounds[1]
    expect(old.verdictLabel).toBe('演练结论')
    expect(old.summary).toBe('演练未出域')
    expect(old.status).toBe('failed')
    expect(old.reason).toBe('执行票据已过期')
    expect(old.mode).toBe('本地演练')
  })

  it('空响应不抛错', () => {
    const model = flowRoundsView({ flows: null })
    expect(model.total).toBe(0)
    expect(model.rounds).toEqual([])
    expect(flowRoundsView(null).rounds).toEqual([])
  })

  it('shortTime 对非 DB 格式原样透出', () => {
    expect(shortTime('')).toBe('')
    expect(shortTime('刚刚')).toBe('刚刚')
  })
})

describe('历史提案 · 退回记录视图模型（T2）', () => {
  it('rollbacks 归一：时间缩略、步骤标签、退回/重跑语义', () => {
    const model = flowRoundsView({
      flows: [{
        flow_id: 'f1', status: 'completed',
        rollbacks: [
          { from_step: 3, reason: '合规缺佐证', actor_ref: 'joe', at: '2026-11-17 02:15:33', kind: 'rollback' },
          { from_step: 5, reason: '摘要漏列问题', actor_ref: 'joe', at: '2026-11-17 02:32:10', kind: 'rollback' }
        ]
      }]
    })
    const r = model.rounds[0].rollbacks
    expect(r).toHaveLength(2)
    expect(r[0]).toEqual({
      fromStep: 3, stepLabel: 'Step 3', reason: '合规缺佐证',
      actorRef: 'joe', at: '11-17 02:15', kind: 'rollback', label: '退回'
    })
    expect(r[1].fromStep).toBe(5)
  })

  it('旧数据无 kind / 缺字段 → 回落 rerun 且不抛错', () => {
    const model = flowRoundsView({
      flows: [{ rollbacks: [{ from_step: 4, reason: '老数据' }] }]
    })
    const item = model.rounds[0].rollbacks[0]
    expect(item.kind).toBe('rerun')
    expect(item.label).toBe('重跑')
    expect(item.actorRef).toBe('')
    expect(flowRoundsView({ flows: [{}] }).rounds[0].rollbacks).toEqual([])
  })
})
