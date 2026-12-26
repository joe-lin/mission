import { describe, it, expect } from 'vitest'
import { toUtcStamp, fromUtcStamp, formatEmbeddedTimestamps, formatLogTime, utcStampToDate, toUtcIso } from '../src/domain/format.js'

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

  it('fromUtcStamp 把标准 UTC 时间戳与 ISO 串转成 datetime-local 本地串', () => {
    // 该测试不依赖机器时区：往返 toUtcStamp 后能再解回同一个本地输入。
    const local = '2026-12-21T09:00'
    expect(fromUtcStamp(toUtcStamp(local))).toBe(local)
    // ISO（带 Z）解析出的本地串再转回 UTC，应还原同一 UTC 时刻（精确到分）。
    const stamp = fromUtcStamp('2026-12-21T01:00:00.000Z')
    expect(stamp).toMatch(/^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}$/)
    expect(toUtcStamp(stamp).slice(0, 16)).toBe('2026-12-21 01:00')
  })

  it('fromUtcStamp 对非法输入返回空串', () => {
    expect(fromUtcStamp('')).toBe('')
    expect(fromUtcStamp('not-a-date')).toBe('')
  })

  it('utcStampToDate 把无时区 UTC 时间戳按 UTC 解析，而非浏览器本地时间', () => {
    const d = utcStampToDate('2026-12-21 09:00:00')
    expect(d).not.toBeNull()
    expect(d.getUTCHours()).toBe(9)
    expect(d.getUTCMinutes()).toBe(0)
    expect(utcStampToDate('2026-12-19T15:29:00.000Z').toISOString()).toBe('2026-12-19T15:29:00.000Z')
    expect(utcStampToDate('bad')).toBeNull()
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

  it('formatLogTime 统一渲染标准 UTC 秒级 / 历史毫秒 / ISO 串为同一本机格式', () => {
    const expected = formatLogTime('2026-12-26 01:01:51')
    expect(expected).toMatch(/^\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}$/)
    expect(formatLogTime('2026-12-26 01:01:51.217')).toBe(expected)
    expect(formatLogTime('2026-12-26T01:01:51+00:00')).toBe(expected)
    expect(formatLogTime('2026-12-26T01:01:51.217Z')).toBe(expected)
    expect(formatLogTime('not-a-date')).toBe('not-a-date')
    expect(toUtcIso('2026-12-26 01:01:51.217')).toBe('2026-12-26T01:01:51Z')
  })
})
