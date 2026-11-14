// ============================================================================
// .eslintrc.cjs —— npm run lint 的最小可用配置（A-PLAN §5 健康项）
// 只做语法与 Vue 3 推荐规则，不改代码风格、不引入 Prettier。
// ============================================================================
module.exports = {
  root: true,
  env: { browser: true, es2022: true, node: true },
  parserOptions: { ecmaVersion: 'latest', sourceType: 'module' },
  extends: ['eslint:recommended', 'plugin:vue/vue3-recommended'],
  globals: {
    defineProps: 'readonly',
    defineEmits: 'readonly',
    defineExpose: 'readonly',
    withDefaults: 'readonly',
    describe: 'readonly',
    it: 'readonly',
    expect: 'readonly',
    vi: 'readonly',
    beforeEach: 'readonly',
    afterEach: 'readonly'
  },
  rules: {
    'vue/multi-word-component-names': 'off',
    // 基线不引入 Prettier（A-PLAN §0.3），本文件既定口径是「不改代码风格」。
    // vue3-recommended 自带的 5 条纯排版规则会产出 423 条与正确性无关的告警，
    // 与上述口径冲突，故单独关闭；essential / strongly-recommended 的语义
    // 规则全部保持启用，lint 只用来判定正确性问题，不做格式裁决。
    'vue/max-attributes-per-line': 'off',
    'vue/singleline-html-element-content-newline': 'off',
    'vue/multiline-html-element-content-newline': 'off',
    'vue/html-self-closing': 'off',
    'vue/attributes-order': 'off',
    'no-unused-vars': ['warn', { argsIgnorePattern: '^_' }]
  },
  ignorePatterns: ['dist/', 'node_modules/', '*.min.js']
}
