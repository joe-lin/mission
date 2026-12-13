import { fileURLToPath, URL } from 'node:url'
import { defineConfig } from 'vite'
import vue from '@vitejs/plugin-vue'
import AutoImport from 'unplugin-auto-import/vite'
import Components from 'unplugin-vue-components/vite'
import { ElementPlusResolver } from 'unplugin-vue-components/resolvers'

// arch.md §8：base 构建期固定为 '/'，禁止运行时 window.location 硬跳。
// 样式四份职责中 tokens-vars.scss 的 additionalData 注入在本增量暂未启用：
// 组件统一消费 tokens.scss :root 的 CSS 自定义属性（var(--*)），不依赖 $* 编译期变量，
// 以避免 dart-sass @use 相对路径在 each-SFC 注入时的解析坑；tokens-vars.scss 仍按四份口径保留。
export default defineConfig({
  base: '/',
  css: {
    // Dart Sass legacy JS API 已弃用（Sass 2.0 移除）。项目 sass 1.108 支持
    // modern compileString，显式切换以消除 build 期 2 条 legacy-js-api 警告。
    preprocessorOptions: {
      scss: { api: 'modern' }
    }
  },
  resolve: {
    alias: {
      '@': fileURLToPath(new URL('./src', import.meta.url))
    }
  },
  plugins: [
    vue(),
    AutoImport({
      imports: ['vue', 'pinia'],
      resolvers: [ElementPlusResolver()]
    }),
    Components({
      resolvers: [ElementPlusResolver()]
    })
  ],
  server: {
    port: 5173,
    // v2 后端（FastAPI）挂 /api/v1；dev 期把 /api 反代到后端 8000，不加 rewrite（保留 /api 前缀）。
    proxy: {
      '/api': {
        // Node 18+ 可能把 localhost 先解析为 ::1，而后端只监听 0.0.0.0(IPv4)，
        // 导致 ECONNREFUSED；显式走 IPv4 回环地址。
        target: 'http://127.0.0.1:8003',
        // target: 'https://www.datastory.chat/mission',
        changeOrigin: true
      }
    }
  }
})
