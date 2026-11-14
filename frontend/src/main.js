import { createApp } from 'vue'
import { createPinia } from 'pinia'
import App from './App.vue'

// arch.md §8 main.js：只 import 两个样式文件；global.scss 内含 tokens.scss 的 :root，
// 不单独 import tokens.scss / tokens-vars.scss；不 app.use(ElementPlus)，不循环注册图标。
import './styles/global.scss'
import './styles/element-overrides.scss'

createApp(App).use(createPinia()).mount('#app')
