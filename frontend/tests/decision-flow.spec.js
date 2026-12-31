import { describe, it, expect, beforeEach, vi } from 'vitest'
import { mount, flushPromises } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import AgentChat from '../src/components/chat/AgentChat.vue'
import { MissionRepository } from '../src/services/repository.js'
import { useMissionStore } from '../src/stores/mission.js'

describe('C 端一句话决策小卡', () => {
  beforeEach(() => setActivePinia(createPinia()))

  it('展示要我定什么与选项，点击后提交确认并原地显示结果', async () => {
    const store = useMissionStore()
    vi.spyOn(store, 'loadAuthUser').mockResolvedValue()
    vi.spyOn(store, 'loadChatHistory').mockResolvedValue()
    store.chatMessages = [{
      role: 'assistant', text: '删除旧报表文件？', at: '2026-12-27 12:00:00',
      decision_card: {
        decision_id: 'd-1', status: 'waiting',
        question: '删除旧报表文件？', context: '工作目录下有 3 个过期报表',
        suggestion: '先备份再删除（推荐）',
        options: [
          { id: 'A', label: '先备份再删除（推荐）', recommended: true },
          { id: 'B', label: '直接删除' },
        ],
        confirm_token: 'd-1.signature',
      },
    }]
    const respond = vi.spyOn(MissionRepository, 'respondDecision').mockResolvedValue({
      status: 'decided', decision: { option: 'A', option_label: '先备份再删除（推荐）' },
    })

    const w = mount(AgentChat)
    await flushPromises()
    const card = w.find('.decision-card')
    expect(card.text()).toContain('要我定什么')
    expect(card.text()).toContain('怎么了：工作目录下有 3 个过期报表')
    expect(card.text()).toContain('建议：先备份再删除（推荐）')
    expect(card.findAll('.wf-card-btn')).toHaveLength(2)

    await card.findAll('.wf-card-btn')[0].trigger('click')
    await flushPromises()

    expect(respond).toHaveBeenCalledWith('d-1', { option: 'A', token: 'd-1.signature' })
    expect(store.chatMessages[0].decision_card.status).toBe('decided')
    expect(card.text()).toContain('已选：先备份再删除（推荐）')
    w.unmount()
  })

  it('历史重载时决策小卡按 decision_id 原地更新，不重复追加', async () => {
    const store = useMissionStore()
    vi.spyOn(MissionRepository, 'getAgentChatHistory').mockResolvedValue({
      messages: [
        { role: 'assistant', text: '支付 128 元订单？', at: '2026-12-27 12:00:00',
          decision_card: { decision_id: 'd-2', status: 'waiting', question: '支付 128 元订单？' } },
        { role: 'assistant', text: '已记录你的决定', at: '2026-12-27 12:01:00',
          decision_card: { decision_id: 'd-2', status: 'decided', question: '支付 128 元订单？',
            option: 'A', option_label: '确认支付' } },
      ],
    })
    store.chatMessages = [{
      role: 'assistant', text: '支付 128 元订单？', at: '2026-12-27 12:00:00',
      decision_card: { decision_id: 'd-2', status: 'waiting', question: '支付 128 元订单？' },
    }]
    await store.pullWorkflowCardsFromHistory('ungrouped', '')
    expect(store.chatMessages).toHaveLength(1)
    expect(store.chatMessages[0].decision_card.status).toBe('decided')
    expect(store.chatMessages[0].decision_card.option_label).toBe('确认支付')
  })
})
