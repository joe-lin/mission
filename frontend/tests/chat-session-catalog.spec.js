import { describe, it, expect, beforeEach, vi } from 'vitest'
import { flushPromises } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import MissionRepository from '../src/services/repository'
import { useMissionStore } from '../src/stores/mission'

describe('聊天窗口会话目录持久化', () => {
  beforeEach(() => setActivePinia(createPinia()))

  it('newChatSession 与 startAgentChat 落盘会话元数据', async () => {
    const store = useMissionStore()
    const create = vi.spyOn(MissionRepository, 'createChatSession').mockResolvedValue({})
    const session = await store.newChatSession()
    await flushPromises()
    expect(create).toHaveBeenCalledWith(expect.objectContaining({
      session_id: session.id, name: '新会话', pinned: false,
    }))

    await store.startAgentChat({ id: 'analyst', name: '股票分析师' })
    await flushPromises()
    expect(create).toHaveBeenLastCalledWith(expect.objectContaining({
      session_id: store.currentChatSessionId, name: '与 股票分析师 对话',
      agent_id: 'analyst', agent_name: '股票分析师',
    }))
  })

  it('loadChatSessions 刷新后恢复会话目录、当前会话历史与钉钉绑定', async () => {
    const store = useMissionStore()
    vi.spyOn(MissionRepository, 'listChatSessions').mockResolvedValue([
      {
        session_id: 'chat-new', name: 'NVDA 分析', agent_id: 'analyst',
        agent_name: '股票分析师', pinned: true, preview: '已回复',
        created_at: 1000, updated_at: 3000,
      },
      {
        session_id: 'chat-old', name: '旧会话', pinned: false,
        created_at: 900, updated_at: 2000,
      },
    ])
    const loadHistory = vi.spyOn(store, 'loadChatHistory').mockResolvedValue([])
    const loadBinding = vi.spyOn(store, 'loadDingtalkChatBinding').mockResolvedValue(null)

    const rows = await store.loadChatSessions()
    expect(rows).toHaveLength(2)
    expect(store.chatSessions.map(s => s.id)).toEqual(['chat-new', 'chat-old'])
    expect(store.aiSessions[0].name).toBe('NVDA 分析')
    expect(store.aiSessions[0].agentName).toBe('股票分析师')
    expect(store.currentChatSessionId).toBe('chat-new')
    expect(loadHistory).toHaveBeenCalledWith('ungrouped', 'chat-new')
    expect(loadBinding).toHaveBeenCalledWith('chat-new')
  })

  it('重命名、置顶、删除联动后端目录与钉钉解绑', async () => {
    const store = useMissionStore()
    const session = await store.newChatSession()
    store.dingtalkBinding = {
      session_id: session.id, conversation_id: 'cidA', channel: 'dingtalk:cidA', mode: 'relay',
    }
    session.dingtalkBinding = store.dingtalkBinding
    const update = vi.spyOn(MissionRepository, 'updateChatSession').mockResolvedValue({})
    const remove = vi.spyOn(MissionRepository, 'deleteChatSession').mockResolvedValue({})
    const unbind = vi.spyOn(MissionRepository, 'unbindDingtalkChatSession').mockResolvedValue({ unbound: true })

    await store.renameChatSession(session.id, '新标题')
    expect(update).toHaveBeenCalledWith(session.id, expect.objectContaining({ name: '新标题' }))
    expect(store.aiSessions.find(s => s.id === session.id).name).toBe('新标题')

    await store.togglePinChatSession(session.id)
    expect(update).toHaveBeenCalledWith(session.id, expect.objectContaining({ pinned: true }))

    await store.deleteChatSession(session.id)
    await flushPromises()
    expect(remove).toHaveBeenCalledWith(session.id)
    expect(unbind).toHaveBeenCalledWith(session.id)
    expect(store.aiSessions.find(s => s.id === session.id)).toBeUndefined()
  })

  it('回复在途时删除会话，完成后的预览持久化不会复活它', async () => {
    const store = useMissionStore()
    const session = await store.newChatSession()
    await flushPromises()
    const create = vi.spyOn(MissionRepository, 'createChatSession').mockResolvedValue({})
    vi.spyOn(MissionRepository, 'deleteChatSession').mockResolvedValue({})
    let resolveChat
    vi.spyOn(MissionRepository, 'agentChat').mockReturnValue(new Promise((r) => { resolveChat = r }))

    const sending = store.sendChat('查下杭州天气')
    await flushPromises()
    expect(create).toHaveBeenCalled()               // 发送时持久化预览

    await store.deleteChatSession(session.id)       // LLM 仍在途时用户删除
    create.mockClear()
    resolveChat({ reply: '杭州今天晴' })
    await sending
    await flushPromises()
    expect(create).not.toHaveBeenCalled()           // 回复完成后不再 upsert 墓碑
  })
})
