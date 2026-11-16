<template>
  <!-- L06 · Stage01Intake（提交议题；内嵌 C03 RoleChip / C05 TextInput / C06 Textarea，见 design.md 3.0.1） -->
  <section class="stage" aria-labelledby="s1-title">
    <header class="stage-head">
      <h1 id="s1-title" class="stage-title serif">提交议题</h1>
      <p class="stage-sub">定义目标与约束，召集角色后创建议题（B07 落库）。</p>
    </header>

    <!-- 议题模板（B06 GET /templates） -->
    <div class="card">
      <div class="card-title">议题模板</div>
      <div class="tmpl-row">
        <select class="tmpl-select" :disabled="store.templates.length === 0" @change="onTmpl">
          <option value="">— 选择模板套用 —</option>
          <option v-for="t in store.templates" :key="t.code" :value="t.code">{{ t.title }}</option>
        </select>
        <span v-if="store.loading" class="tmpl-hint">加载模板中…</span>
        <span v-else-if="store.templates.length === 0" class="tmpl-hint">
          模板接口暂未提供数据，已载入默认事实基线。
        </span>
      </div>
    </div>

    <!-- 议题与约束表单（内嵌 C05 TextInput / C06 Textarea 五态） -->
    <div class="card">
      <div class="card-title">议题与约束</div>
      <div class="form-grid">
        <div class="col-12">
          <label class="field">
            <span class="field-label">议题描述</span>
            <input
              class="text-input"
              type="text"
              v-model="store.topic"
              placeholder="描述本次要达成的目标"
            />
          </label>
        </div>
        <div class="col-6">
          <label class="field">
            <span class="field-label">预算上限</span>
            <input
              class="text-input"
              type="text"
              v-model="store.budget"
              placeholder="如 ¥20,000"
            />
          </label>
        </div>
        <div class="col-6">
          <label class="field">
            <span class="field-label">交付周期</span>
            <input
              class="text-input"
              type="text"
              v-model="store.deadline"
              placeholder="如 14 天"
            />
          </label>
        </div>
        <div class="col-12">
          <label class="field">
            <span class="field-label">禁止事项</span>
            <textarea
              class="text-area"
              rows="3"
              v-model="store.forbid"
              placeholder="明确不可为的边界"
            ></textarea>
          </label>
        </div>
      </div>
    </div>

    <!-- 召集角色（内嵌 C03 RoleChip） -->
    <div class="card">
      <div class="card-title">
        召集角色
        <span class="count">{{ store.roleCount }} / 6 · 至少 2 位</span>
      </div>
      <div class="role-list">
        <button
          v-for="r in roles"
          :key="r.id"
          class="role-chip"
          :class="{ 'is-active': store.roles.includes(r.id) }"
          :aria-pressed="store.roles.includes(r.id)"
          @click="onToggleRole(r.id)"
        >
          <span class="dot" :style="{ background: r.color }">{{ r.name.charAt(0) }}</span>
          <span class="name">{{ r.name }}</span>
        </button>
      </div>
    </div>

    <!-- 操作区：v2 落库（可选）+ v1 状态机链路（召集议事）并行 -->
    <div class="action-row">
      <AppButton
        variant="accent"
        :disabled="!store.canStart || store.verified"
        :loading="store.deliberationStatus === 'loading'"
        @click="onStart"
      >
        召集专家议事
      </AppButton>
      <AppButton
        variant="ghost"
        :disabled="!store.canStart || store.loading"
        :loading="store.loading"
        @click="store.createMission()"
      >
        创建议题（B07 落库）
      </AppButton>
      <span v-if="!store.canStart" class="hint">角色不足 2 位或必填项缺失，按钮不可用。</span>
    </div>
    <p class="dual-note">
      「召集专家议事」推进状态机并调用后端真实服务生成逐角色议事（显式授权一次、逐角色独立留痕）；断网、未开闸或生成失败时自动回落离线事实基线。「创建议题」把当前约束写入 v2 后端 mission 表，也可单独使用。
    </p>

    <p v-if="store.deliberationSource === 'dynamic'" class="dual-note">
      本次议事由服务端真实接口生成，共 {{ store.discussion.length }} 条发言。
    </p>
    <p v-if="store.deliberationError" class="dual-note">
      动态议事已回落离线基线：{{ store.deliberationError }}
    </p>

    <p v-if="store.error" class="error-line">
      <svg class="mini"><use href="#i-alert" /></svg>{{ store.error }}
    </p>

    <!-- 创建结果 -->
    <div v-if="store.missionId" class="card result">
      <div class="card-title">已落库</div>
      <div class="result-grid">
        <div class="row"><span class="k">议题编号</span><span class="v mono">#{{ store.missionId }}</span></div>
        <div class="row"><span class="k">版本</span><span class="v mono">v{{ store.missionVersion }}</span></div>
        <div class="row"><span class="k">角色数</span><span class="v">{{ store.roleCount }} 位</span></div>
        <div class="row"><span class="k">后端对账</span><span class="v mono">/api/v1/missions/{{ store.missionId }}</span></div>
      </div>
      <p class="result-note">议题已写入后端 Mission 表，事件流也已通过 B07 append-only 接口持久化，可在右栏「事件流」查看。</p>
    </div>
  </section>
</template>

<script setup>
import AppButton from '@/components/common/AppButton.vue'
import { ROLES } from '@/domain/registry.js'
import { useMissionStore } from '@/stores/mission.js'

const store = useMissionStore()
const roles = ROLES

function onTmpl(e) {
  store.applyTemplate(e.target.value)
}
function onToggleRole(id) {
  store.dispatch('toggle-role', { id })
}
function onStart() {
  // D4：授权 → 逐角色真实生成 → 回落 fixtures；状态机推进仍在 store 内完成。
  store.startDeliberation()
}
</script>

<style scoped>
.stage {
  max-width: 760px;
}
.stage-head {
  margin-bottom: var(--s4);
}
.stage-title {
  font-size: var(--fs-25);
  font-weight: var(--fw-800);
  color: var(--ink);
}
.stage-sub {
  margin-top: var(--s2);
  font-size: var(--fs-13);
  color: var(--muted);
}
.card {
  background: var(--surface);
  border: 1px solid var(--line);
  border-radius: var(--r-md);
  box-shadow: var(--sh-sm);
  padding: var(--s4);
  margin-bottom: var(--s4);
}
.card-title {
  font-size: var(--fs-13);
  font-weight: var(--fw-700);
  color: var(--ink);
  margin-bottom: var(--s3);
  display: flex;
  align-items: baseline;
  justify-content: space-between;
}
.count {
  font-size: var(--fs-11);
  font-weight: var(--fw-400);
  color: var(--muted);
}
.form-grid {
  display: grid;
  grid-template-columns: repeat(12, 1fr);
  gap: var(--s3);
}
.col-12 {
  grid-column: span 12;
}
.col-6 {
  grid-column: span 6;
}
.tmpl-row {
  display: flex;
  align-items: center;
  gap: var(--s3);
  flex-wrap: wrap;
}
.tmpl-select {
  height: 34px;
  padding: 0 var(--s3);
  background: var(--surface);
  border: 1px solid var(--line-strong);
  border-radius: var(--r-sm);
  font-size: var(--fs-13);
  color: var(--ink);
  font-family: var(--sans);
  min-width: 240px;
}
.tmpl-select:disabled {
  background: var(--paper);
  color: var(--muted);
  cursor: default;
}
.tmpl-hint {
  font-size: var(--fs-11);
  color: var(--muted);
}
.role-list {
  display: flex;
  flex-wrap: wrap;
  gap: var(--s2);
}
.action-row {
  display: flex;
  align-items: center;
  gap: var(--s3);
  margin-bottom: var(--s3);
}
.hint {
  font-size: var(--fs-11);
  color: var(--muted);
}
.dual-note {
  font-size: var(--fs-11);
  color: var(--muted);
  line-height: 1.6;
  margin: 0 0 var(--s3);
}
.error-line {
  display: flex;
  align-items: center;
  gap: var(--s2);
  color: var(--bad);
  font-size: var(--fs-12);
  margin: 0 0 var(--s3);
}
.mini {
  width: 14px;
  height: 14px;
}
.result .result-grid {
  display: grid;
  grid-template-columns: repeat(2, 1fr);
  gap: var(--s2) var(--s4);
}
.result .row {
  display: flex;
  justify-content: space-between;
  font-size: var(--fs-12);
}
.result .k {
  color: var(--muted);
}
.result .v {
  color: var(--ink);
  font-weight: var(--fw-600);
}
.result-note {
  margin-top: var(--s3);
  font-size: var(--fs-11);
  color: var(--muted);
  line-height: 1.6;
}

/* —— 内嵌 C03 · RoleChip（design.md §3.1 五态）—— */
.role-chip {
  display: inline-flex;
  align-items: center;
  gap: var(--s2);
  height: 30px;
  padding: 0 var(--s3) 0 var(--s2);
  background: var(--surface);
  border: 1px solid var(--line-strong);
  border-radius: var(--r-full);
  color: var(--muted);
  font-size: var(--fs-12);
  font-family: var(--sans);
  cursor: pointer;
  transition: background var(--t-fast) var(--ease), color var(--t-fast) var(--ease),
    border-color var(--t-fast) var(--ease);
}
.role-chip:hover:not(.is-disabled) {
  border-color: var(--ink);
  color: var(--ink);
}
.role-chip.is-active {
  background: var(--ink);
  border-color: var(--ink);
  color: var(--paper);
}
.role-chip.is-disabled {
  opacity: 0.62;
  cursor: not-allowed;
}
.dot {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  width: 18px;
  height: 18px;
  border-radius: var(--r-full);
  color: var(--surface);
  font-size: var(--fs-10);
  font-weight: var(--fw-700);
  flex: 0 0 auto;
}

/* —— 内嵌 C05 · TextInput / C06 · Textarea（design.md §3.1 五态）—— */
.field {
  display: block;
}
.field-label {
  display: block;
  font-size: var(--fs-12);
  color: var(--muted);
  margin-bottom: var(--s2);
}
.text-input,
.text-area {
  width: 100%;
  padding: 0 var(--s3);
  background: var(--surface);
  border: 1px solid var(--line-strong);
  border-radius: var(--r-sm);
  font-size: var(--fs-13);
  color: var(--ink);
  font-family: var(--sans);
  transition: border-color var(--t-fast) var(--ease), box-shadow var(--t-fast) var(--ease);
}
.text-input {
  height: 34px;
}
.text-area {
  min-height: 76px;
  padding: var(--s3);
  line-height: var(--lh-base);
  resize: vertical;
}
/* FR-12 登记例外：不叠加全局 outline，以光环 + 边框表达焦点 */
.text-input:focus,
.text-area:focus {
  outline: none;
  border-color: var(--accent);
  box-shadow: 0 0 0 3px var(--focus-ring-wash);
}
.text-input.is-readonly,
.text-area.is-readonly {
  background: var(--paper);
  color: var(--muted);
  border-color: var(--line);
  cursor: default;
}

@media (max-width: 640px) {
  .col-6 {
    grid-column: span 12;
  }
  .result .result-grid {
    grid-template-columns: 1fr;
  }
}
</style>
