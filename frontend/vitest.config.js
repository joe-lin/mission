// ============================================================================
// vitest.config.js —— 验收门禁配置（arch.md §12 / A-PLAN §4 V1）
//
// 口径来源：
//  · coverage.provider='v8'、include=['src/domain/**']、四项阈值 100
//    —— arch.md:363 逐字照抄；若 100% 分支无法达成，须由 Joe 签字降级
//       阈值并在 ADR 记录，不得默认忽略失败，也不得在此处擅自改数值。
//  · alias '@' → ./src 与 vite.config.js 保持一致；此处只排除 vite 的
//    AutoImport / Components 两个自动导入类插件（组件冒烟用例显式 import
//    组件与 Vue API，避免自动导入在测试环境下产生副作用）。
//    @vitejs/plugin-vue 是编译 .vue SFC 的必需插件，不属于自动导入类，
//    必须保留：否则 vite:import-analysis 会把 <template> 当普通 JS 解析。
// ============================================================================
import { defineConfig } from 'vitest/config'
import vue from '@vitejs/plugin-vue'
import { fileURLToPath, URL } from 'node:url'

export default defineConfig({
  plugins: [vue()],
  resolve: {
    alias: {
      '@': fileURLToPath(new URL('./src', import.meta.url))
    }
  },
  test: {
    environment: 'jsdom',
    include: ['tests/**/*.spec.js'],
    coverage: {
      provider: 'v8',
      include: ['src/domain/**'],
      thresholds: {
        branches: 100,
        functions: 100,
        lines: 100,
        statements: 100
      },
      reporter: ['text', 'json-summary']
    }
  }
})
