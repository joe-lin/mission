import { describe, it, expect } from 'vitest'
import { toUtcStamp, formatEmbeddedTimestamps } from '../src/domain/format.js'

describe('时间格式工具', () => {
  it('toUtcStamp 把本地 datetime-local 输入转为标准 UTC 时间戳', () => {
    // 用带时区的 ISO 输入保证测试不依赖运行机器的时区
    const stamp = toUtcStamp('2026-12-19T22:32:00+08:00')
    expect(stamp).toBe('2026-12-19 14:32:00')
    expect(stamp).not.toMatch(/T|\.000Z|Z/)
  })

  it('toUtcStamp 对非法输入返回空串', () => {
    expect(toUtcStamp('')).toBe('')
    expect(toUtcStamp('not-a-date')).toBe('')
  })

  it('formatEmbeddedTimestamps 把文本内嵌 ISO 串转本地格式，且不带时区串', () => {
    const out = formatEmbeddedTimestamps('触发 2026-12-19T14:32:00.000Z 完成')
    expect(out).not.toContain('T14:32:00.000Z')
    expect(out).toMatch(/\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}/)
  })

  it('formatEmbeddedTimestamps 不误伤不带时区的普通日期', () => {
    const plain = '计划 2026-12-19 14:32:00 执行'
    expect(formatEmbeddedTimestamps(plain)).toBe(plain)
  })
})
