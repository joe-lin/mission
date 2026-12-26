import { describe, it, expect, vi, afterEach } from 'vitest'
import { MissionRepository, setUnauthorizedHandler } from '../src/services/repository.js'

describe('API 请求超时兜底', () => {
  afterEach(() => {
    setUnauthorizedHandler(null)
    vi.unstubAllGlobals()
    vi.useRealTimers()
  })

  it('服务端不返回时按超时抛错，不永久挂起', async () => {
    vi.useFakeTimers()
    // 模拟真实 fetch：监听 AbortSignal，abort 时以 AbortError reject。
    vi.stubGlobal('fetch', vi.fn((_url, options) => new Promise((_resolve, reject) => {
      options.signal.addEventListener('abort', () => {
        const err = new Error('aborted')
        err.name = 'AbortError'
        reject(err)
      })
    })))

    const p = MissionRepository.saveAdapter({ name: 'x' })
    // 写操作默认 15s 超时
    vi.advanceTimersByTime(15000)
    await expect(p).rejects.toThrow(/请求超时/)
  })

  it('聊天请求用长超时，不被写请求默认 15s 掐断', async () => {
    vi.useFakeTimers()
    vi.stubGlobal('fetch', vi.fn((_url, options) => new Promise((_resolve, reject) => {
      options.signal.addEventListener('abort', () => {
        const err = new Error('aborted')
        err.name = 'AbortError'
        reject(err)
      })
    })))

    const p = MissionRepository.agentChat({ message: 'hi', mode: 'live' })
    // 15s 时仍不应超时（CLI 可能执行很久）
    vi.advanceTimersByTime(15000)
    let aborted = false
    p.catch(() => { aborted = true })
    await Promise.resolve()
    expect(aborted).toBe(false)
    // 600s 才超时
    vi.advanceTimersByTime(585000)
    await expect(p).rejects.toThrow(/请求超时/)
  })

  it('正常响应不受影响', async () => {
    vi.stubGlobal('fetch', vi.fn(async () => ({
      ok: true, status: 200,
      json: async () => ({ code: 0, data: { name: 'x' } }),
    })))
    const out = await MissionRepository.saveAdapter({ name: 'x' })
    expect(out).toEqual({ name: 'x' })
  })

  it('401 时调用续期钩子并重试一次，避免会话到期直接报错', async () => {
    const handler = vi.fn(async () => true)
    setUnauthorizedHandler(handler)
    const fetchMock = vi.fn()
      .mockResolvedValueOnce({
        ok: false, status: 401,
        json: async () => ({ code: 40100, message: '未登录或会话已过期' }),
      })
      .mockResolvedValueOnce({
        ok: true, status: 200,
        json: async () => ({ code: 0, data: { ok: true } }),
      })
    vi.stubGlobal('fetch', fetchMock)

    const out = await MissionRepository.listTimers()
    expect(handler).toHaveBeenCalledTimes(1)
    expect(fetchMock).toHaveBeenCalledTimes(2)
    expect(out).toEqual({ ok: true })
  })

  it('续期失败则抛出 401，不无限重试', async () => {
    setUnauthorizedHandler(async () => false)
    const fetchMock = vi.fn(async () => ({
      ok: false, status: 401,
      json: async () => ({ code: 40100, message: '未登录或会话已过期' }),
    }))
    vi.stubGlobal('fetch', fetchMock)
    await expect(MissionRepository.listTimers()).rejects.toThrow('未登录或会话已过期')
    expect(fetchMock).toHaveBeenCalledTimes(1)
  })
})
