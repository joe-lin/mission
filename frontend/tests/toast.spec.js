import { describe, it, expect, beforeEach, vi } from 'vitest'
import { mount, flushPromises } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import { useMissionStore } from '../src/stores/mission'
import ToastHost from '../src/components/common/ToastHost.vue'

describe('ToastHost', () => {
  beforeEach(() => {
    setActivePinia(createPinia())
    document.body.innerHTML = ''
  })

  it('展示 store.showToast 写入的消息并按 kind 选择图标', async () => {
    const store = useMissionStore()
    const w = mount(ToastHost)
    store.showToast('工作流已保存', 'success')
    await flushPromises()

    const el = document.body.querySelector('.toast')
    expect(el?.textContent).toContain('工作流已保存')
    expect(el?.querySelector('use')?.getAttribute('href')).toBe('#i-check')
    w.unmount()
  })

  it('提示会在 2.6 秒后自动消失', async () => {
    vi.useFakeTimers()
    const store = useMissionStore()
    const w = mount(ToastHost)
    store.showToast('稍后消失')
    await flushPromises()
    expect(document.body.querySelector('.toast')).not.toBeNull()

    vi.advanceTimersByTime(2600)
    await flushPromises()
    expect(document.body.querySelector('.toast')).toBeNull()
    vi.useRealTimers()
    w.unmount()
  })
})
