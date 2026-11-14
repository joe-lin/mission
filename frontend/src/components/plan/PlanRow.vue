<template>
  <!-- C08 · PlanRow（内含 C04 PlanCheck；design.md §3.1 / arch.md 7.2 / FR-04）
       行容器不进 tab 序列、自身无五态；on=false → opacity .48 + --paper 底。
       内部交互控件委托 C01 AppButton 与 C04 PlanCheck，各按自身五态。 -->
  <article class="plan-row" :class="{ 'is-off': !item.on }" :aria-label="`计划项 ${item.id}`">
    <!-- C04 PlanCheck：role=checkbox + aria-checked + tabindex=0，Space/Enter 触发 -->
    <button
      class="plan-check"
      role="checkbox"
      :aria-checked="item.on"
      :aria-label="`${item.on ? '取消保留' : '保留'} ${item.id} ${item.title}`"
      @click="emit('toggle-plan', item.id)"
      @keydown.space.prevent="emit('toggle-plan', item.id)"
      @keydown.enter.prevent="emit('toggle-plan', item.id)"
    >
      <svg v-if="item.on" class="tick"><use href="#i-check" /></svg>
    </button>

    <div class="row-body">
      <div class="row-top">
        <span class="pid mono">{{ item.id }}</span>
        <h3 class="p-title">{{ item.title }}</h3>
        <StatusBadge :kind="level.kind" :label="level.label" />
      </div>

      <div class="chips">
        <Tag :label="typeName(item.type)" />
        <Tag :label="`派发 · ${agentName(item.agent)}`" :color="agentColor(item.agent)" />
        <Tag :label="item.parallel ? '可并行' : '串行'" />
        <Tag v-if="item.deps.length" :label="`依赖 ${item.deps.join(' / ')}`" />
        <Tag :label="`失败 · ${item.fail}`" />
      </div>

      <p class="dod"><span class="dod-k">DoD</span>{{ item.dod }}</p>
      <p v-if="level.shield" class="level-hint">
        <svg class="mini"><use href="#i-shield" /></svg>{{ level.hint }}
      </p>
    </div>

    <div class="row-ops">
      <AppButton variant="ghost" size="sm" @click="emit('cycle-agent', item.id)">改派</AppButton>
      <AppButton variant="ghost" size="sm" aria-label="移除计划项" @click="emit('remove-plan', item.id)">
        <svg class="mini"><use href="#i-trash" /></svg>
      </AppButton>
    </div>
  </article>
</template>

<script setup>
import { computed } from 'vue'
import AppButton from '@/components/common/AppButton.vue'
import StatusBadge from '@/components/common/StatusBadge.vue'
import Tag from '@/components/common/Tag.vue'
import { typeName, agentName, agentColor } from '@/domain/registry.js'
import { LEVEL_META } from '@/domain/engine.js'

const props = defineProps({
  item: { type: Object, required: true }
})
const emit = defineEmits(['toggle-plan', 'cycle-agent', 'remove-plan'])
const level = computed(() => LEVEL_META[props.item.level] || LEVEL_META.read)
</script>

<style scoped>
.plan-row {
  display: flex;
  align-items: flex-start;
  gap: var(--s3);
  background: var(--surface);
  border: 1px solid var(--line);
  border-radius: var(--r-md);
  padding: var(--s3);
  transition: opacity var(--t-fast) var(--ease), background var(--t-fast) var(--ease);
}
.plan-row.is-off { opacity: 0.48; background: var(--paper); }
.plan-check {
  flex: 0 0 auto;
  width: 17px;
  height: 17px;
  margin-top: 2px;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  background: var(--ink);
  border: 1px solid var(--ink);
  border-radius: 4px;
  cursor: pointer;
  padding: 0;
}
.plan-row.is-off .plan-check {
  background: var(--surface);
  border-color: var(--line-strong);
}
.plan-check:hover:not(:disabled) { border-color: var(--accent); }
.tick { width: 12px; height: 12px; color: var(--paper); }
.row-body { flex: 1 1 auto; min-width: 0; }
.row-top { display: flex; align-items: center; gap: var(--s2); flex-wrap: wrap; }
.pid { font-size: var(--fs-12); font-weight: var(--fw-700); color: var(--accent-strong); }
.p-title {
  font-size: var(--fs-13);
  font-weight: var(--fw-700);
  color: var(--ink);
  flex: 1 1 auto;
  min-width: 140px;
}
.chips { display: flex; flex-wrap: wrap; gap: var(--s1); margin-top: var(--s2); }
.dod {
  font-size: var(--fs-12);
  color: var(--ink-soft);
  line-height: 1.65;
  margin-top: var(--s2);
}
.dod-k {
  display: inline-block;
  font-family: var(--mono);
  font-size: var(--fs-10);
  color: var(--muted);
  background: var(--paper-2);
  border-radius: 3px;
  padding: 0 4px;
  margin-right: var(--s2);
}
.level-hint {
  display: flex;
  align-items: center;
  gap: var(--s1);
  font-size: var(--fs-11);
  color: var(--bad);
  margin-top: var(--s1);
}
.mini { width: 13px; height: 13px; }
.row-ops { flex: 0 0 auto; display: flex; gap: var(--s1); }
@media (max-width: 640px) {
  .plan-row { flex-wrap: wrap; }
  .row-body { flex-basis: calc(100% - 30px); }
  .row-ops { width: 100%; justify-content: flex-end; }
}
</style>
