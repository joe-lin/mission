import { describe, it, expect, beforeEach, vi } from 'vitest'
import { mount, flushPromises } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import AgentChat from '../src/components/chat/AgentChat.vue'
import MissionRepository from '../src/services/repository'
import { useMissionStore } from '../src/stores/mission'

describe('聊天在途发送队列', () => {
  beforeEach(() => setActivePinia(createPinia()))

  it('store 按序补发排队消息，并沿用入队时的 sessionId', async () => {
    const store = useMissionStore()
    const chat = vi.spyOn(MissionRepository, 'agentChat')
      .mockResolvedValueOnce({ reply: '回复1' })
      .mockResolvedValueOnce({ reply: '回复2' })
    store.currentChatSessionId = 'chat-1'
    store.chatLoading = true
    store.enqueueChatSend({ message: '排队1', sessionId: 'chat-1' })
    store.enqueueChatSend({ message: '排队2', sessionId: 'chat-1' })
    expect(store.pendingChatSends).toHaveLength(2)

    await store.flushPendingChatSends()
    expect(chat).toHaveBeenCalledTimes(0) // chatLoading 未结束，不提前发
    store.chatLoading = false
    await store.flushPendingChatSends()
    expect(chat.mock.calls.map(c => c[0].message)).toEqual(['排队1', '排队2'])
    expect(chat.mock.calls.map(c => c[0].session_id)).toEqual(['chat-1', 'chat-1'])
    expect(store.pendingChatSends).toHaveLength(0)
    expect(store.chatMessages.map(m => m.text)).toEqual([
      '排队1', '回复1', '排队2', '回复2',
    ])
  })

  it('当前回复完成后自动消费队列（sendChat finally 触发）', async () => {
    const store = useMissionStore()
    let resolveFirst
    vi.spyOn(MissionRepository, 'agentChat')
      .mockImplementationOnce(() => new Promise(r => { resolveFirst = r }))
      .mockResolvedValueOnce({ reply: '第二句回复' })
    store.currentChatSessionId = 'chat-1'
    const first = store.sendChat('第一句')
    expect(store.chatLoading).toBe(true)
    store.enqueueChatSend({ message: '第二句', sessionId: 'chat-1' })
    resolveFirst({ reply: '第一句回复' })
    await first
    await flushPromises()
    expect(store.chatMessages.map(m => m.text)).toEqual([
      '第一句', '第一句回复', '第二句', '第二句回复',
    ])
    expect(store.pendingChatSends).toHaveLength(0)
  })

  it('回复在途时点击发送进入队列并给出可见提示，而非静默丢弃', async () => {
    const store = useMissionStore()
    vi.spyOn(store, 'loadAuthUser').mockResolvedValue()
    vi.spyOn(store, 'loadChatHistory').mockResolvedValue()
    const chat = vi.spyOn(MissionRepository, 'agentChat')
      .mockResolvedValueOnce({ reply: '当前回复' })
      .mockResolvedValueOnce({ reply: '排队回复' })
    const toast = vi.spyOn(store, 'showToast').mockImplementation(() => {})
    store.currentChatSessionId = 'chat-1'
    store.chatLoading = true

    const w = mount(AgentChat)
    await flushPromises()
    w.find('.chat-input').element.textContent = '用户补充消息'
    await w.find('.chat-input').trigger('input')
    await w.find('.send-btn').trigger('click')
    await flushPromises()

    expect(chat).toHaveBeenCalledTimes(0)
    expect(store.pendingChatSends).toHaveLength(1)
    expect(store.pendingChatSends[0].message).toBe('用户补充消息')
    expect(store.pendingChatSends[0].sessionId).toBe('chat-1')
    expect(w.find('.pending-send-count').text()).toContain('待发送 1')
    expect(toast).toHaveBeenCalledWith(expect.stringContaining('发送队列'), 'info')

    store.chatLoading = false
    await store.flushPendingChatSends()
    await flushPromises()
    expect(chat.mock.calls.map(c => c[0].message)).toEqual(['用户补充消息'])
    expect(w.find('.pending-send-count').exists()).toBe(false)
    w.unmount()
  })
})
