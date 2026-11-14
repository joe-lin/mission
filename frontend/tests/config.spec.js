// ============================================================================
// tests/config.spec.js —— F02 · vite /api 代理存在性（dev 期已落地，生产部分待 B12）
//
// 判据：vite.config.js 已配置开发期 /api 代理（B06 模板 / B07 落库联调用），
//   生产 Nginx 反代与 history fallback 属 B12 范围，此处仅对 dev 代理做声明守门。
//   不读取运行期配置对象（避免引入 vite 配置加载副作用），直接静态断言源码关键字。
// ============================================================================
import { describe, it, expect } from 'vitest'
import fs from 'node:fs'
import path from 'node:path'
import { fileURLToPath } from 'node:url'

const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..')
const vite = fs.readFileSync(path.join(ROOT, 'vite.config.js'), 'utf8')

describe('F02 · vite.config.js 含 /api 开发代理', () => {
  it('配置了 proxy / /api / target 三项关键字', () => {
    expect(vite).toMatch(/proxy/)
    expect(vite).toMatch(/\/api/)
    expect(vite).toMatch(/target/)
  })
})
