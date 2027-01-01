import { describe, it, expect, beforeEach, vi } from 'vitest'
import { mount, flushPromises } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import ChatWorkspace from '../src/components/chat/ChatWorkspace.vue'
import MissionRepository from '../src/services/repository'
import { useMissionStore } from '../src/stores/mission'

describe('聊天窗口 session 绑定钉钉会话', () => {
  beforeEach(() => setActivePinia(createPinia()))

  it('store 绑定/解绑更新当前会话状态并调用对应 API', async () => {
    const store = useMissionStore()
    const session = await store.newChatSession()
    const binding = {
      session_id: session.id, conversation_id: 'cidA', channel: 'dingtalk:cidA',
      bot_id: 'monitor-bot', mode: 'relay', status: 'active', owner_ref: 'user-a',
    }
    const bind = vi.spyOn(MissionRepository, 'bindDingtalkChatSession').mockResolvedValue({ binding })
    const unbind = vi.spyOn(MissionRepository, 'unbindDingtalkChatSession').mockResolvedValue({ unbound: true })
    vi.spyOn(store, 'showToast').mockImplementation(() => {})

    const out = await store.bindDingtalkChatSession({
      sessionId: session.id, conversationId: 'cidA', botId: 'monitor-bot', mode: 'relay',
    })
    expect(out).toEqual(binding)
    expect(bind).toHaveBeenCalledWith({
      session_id: session.id, conversation_id: 'cidA', bot_id: 'monitor-bot', mode: 'relay',
    })
    expect(store.dingtalkBinding).toEqual(binding)
    expect(session.dingtalkBinding).toEqual(binding)

    await store.unbindDingtalkChatSession(session.id)
    expect(unbind).toHaveBeenCalledWith(session.id)
    expect(store.dingtalkBinding).toBeNull()
    expect(session.dingtalkBinding).toBeNull()
  })

  it('出站未送达时给出可见提示且不影响聊天回复', async () => {
    const store = useMissionStore()
    await store.newChatSession()
    vi.spyOn(MissionRepository, 'agentChat').mockResolvedValue({
      reply: '已回复',
      dingtalk_delivery: {
        conversation_id: 'cidA', mode: 'relay', delivered: false, error: 'no_session_webhook',
      },
    })
    const toast = vi.spyOn(store, 'showToast').mockImplementation(() => {})

    const out = await store.sendChat('你好')
    expect(out.reply).toBe('已回复')
    expect(store.chatMessages[1].dingtalk_delivery.delivered).toBe(false)
    expect(toast).toHaveBeenCalledWith(expect.stringContaining('钉钉未送达'), 'info')
  })

  it('历史读回保留钉钉入站来源标记', async () => {
    const store = useMissionStore()
    await store.newChatSession()
    vi.spyOn(MissionRepository, 'getAgentChatHistory').mockResolvedValue({
      messages: [{
        role: 'user', text: '告警：CPU 95%', at: '2026-12-31 16:00:00',
        source: 'dingtalk', source_conversation_id: 'cidA', source_user_name: '监控机器人',
      }],
    })
    const rows = await store.loadChatHistory('ungrouped', store.currentChatSessionId)
    expect(rows[0].source).toBe('dingtalk')
    expect(rows[0].source_user_name).toBe('监控机器人')
    expect(store.chatMessages[0].source_conversation_id).toBe('cidA')
  })

  it('ChatWorkspace 展示绑定徽标并通过弹窗提交绑定', async () => {
    const store = useMissionStore()
    const session = await store.newChatSession()
    vi.spyOn(store, 'loadAuthUser').mockResolvedValue()
    vi.spyOn(store, 'loadChatHistory').mockResolvedValue()
    vi.spyOn(MissionRepository, 'getDingtalkChatBinding').mockResolvedValue({ binding: null })
    vi.spyOn(MissionRepository, 'listDingtalkRecentChannels').mockResolvedValue({
      channels: [{
        conversation_id: 'cidA', channel: 'dingtalk:cidA', bound: false,
        title: '产品讨论群', chat_type: '2', last_sender: '乔', last_text: '帮我总结一下',
      }],
    })
    const bind = vi.spyOn(store, 'bindDingtalkChatSession').mockResolvedValue({
      session_id: session.id, conversation_id: 'cidA', channel: 'dingtalk:cidA', mode: 'relay',
    })

    const w = mount(ChatWorkspace)
    await flushPromises()
    expect(w.find('.dt-bind-btn').text()).toContain('绑定钉钉会话')

    await w.find('.dt-bind-btn').trigger('click')
    await flushPromises()
    expect(w.find('.dt-bind-box').exists()).toBe(true)

    // 联想列表：聚焦输入框即弹最近会话，显示群名与最后消息（openworker ChannelPicker 式）
    await w.find('#dt-cid').trigger('focus')
    await flushPromises()
    const suggestions = w.findAll('.dt-suggest-item')
    expect(suggestions.length).toBe(1)
    expect(suggestions[0].text()).toContain('产品讨论群')
    expect(suggestions[0].text()).toContain('帮我总结一下')

    // 点选联想项回填 cid，绑定提交携带所选会话
    await suggestions[0].trigger('mousedown', { preventDefault: () => {} })
    await flushPromises()
    expect(w.find('#dt-cid').element.value).toBe('产品讨论群') // 失焦态显示群名而非裸 cid
    await w.find('.dt-bind-box .rename-ok').trigger('click')
    await flushPromises()
    expect(bind).toHaveBeenCalledWith(expect.objectContaining({
      sessionId: session.id, conversationId: 'cidA', mode: 'relay',
    }))
    w.unmount()
  })
})
