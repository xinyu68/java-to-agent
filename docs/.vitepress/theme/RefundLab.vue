<script setup>
import { computed, ref } from 'vue'

const month = ref(2)
const countRows = ref(false)
// 只取 A 的八笔支付。dates 保存成功退款记录，待处理另做文字标注。
const orders = [
  ['01', '东', 1, [1]], ['02', '东', 1, []], ['03', '东', 1, []], ['04', '西', 1, [2]],
  ['05', '东', 2, [2, 2]], ['06', '东', 2, []], ['07', '西', 2, [2]], ['08', '西', 2, [3]],
]
const rows = computed(() => orders.filter(([, , paid]) => paid === month.value)
  .map(([id, area, paid, dates]) => {
    const n = dates.filter(m => m === paid).length
    const why = id === '06' ? '还在处理' : !dates.length ? '没有退款'
      : n === 0 ? '下月才完成' : n === 2 ? '同一单完成两次' : '当月完成一次'
    return { id, area, why, count: countRows.value ? n : Math.min(n, 1) }
  }))
const total = computed(() => rows.value.reduce((sum, row) => sum + row.count, 0))
const ratio = computed(() => rows.value.length ? (100 * total.value / rows.value.length) : null)
</script>

<template>
  <section class="refund-lab" aria-label="退款口径对照">
    <div class="legend">
      <strong>按支付月看结果</strong>
      <div class="tabs">
        <button v-for="m in [1, 2, 3]" :key="m" :aria-pressed="month === m"
                @click="month = m">{{ m }} 月</button>
      </div>
    </div>
    <label><input type="checkbox" v-model="countRows"> 改按完成记录数计分子，观察重复计算</label>
    <div class="counts" aria-live="polite">
      <strong>{{ ratio === null ? '—' : ratio + '%' }}</strong>
      <span v-if="ratio === null">没有支付，分母为 0</span>
      <span v-else>{{ total }} {{ countRows ? '条退款记录' : '笔退款订单' }} ÷ {{ rows.length }} 笔支付</span>
    </div>
    <div v-if="ratio !== null" class="bar"><span :style="{ width: ratio + '%' }"/></div>
    <div v-for="row in rows" :key="row.id" class="entry">
      <span>{{ row.id }} · {{ row.area }}区</span><span>{{ row.why }}</span>
      <b>+{{ row.count }}</b>
    </div>
    <p>{{ ratio === null ? '缺少样本，不能填 0% 或计算环比。'
         : countRows ? '现在量的是每百笔支付对应的成功退款记录数，不能再叫退款订单占比。'
         : '每笔支付最多给分子贡献 1，跨月完成和待处理都不计入。' }}</p>
  </section>
</template>

<style scoped>
.refund-lab { margin: 22px 0; padding: 18px; background: var(--vp-c-bg-soft); border: 1px solid var(--vp-c-divider); border-radius: 14px; }
.legend, .tabs, .counts, label, .entry { display: flex; align-items: center; gap: 10px; flex-wrap: wrap; }
.legend, .entry { justify-content: space-between; }
.tabs { gap: 4px; }
.tabs button { padding: 4px 12px; color: var(--vp-c-text-1); background: var(--vp-c-bg); border: 1px solid var(--vp-c-divider); border-radius: 7px; font-size: 14px; }
.tabs button[aria-pressed=true] { background: var(--vp-c-brand-3); color: var(--vp-c-white); }
button:focus-visible, input:focus-visible { outline: 2px solid var(--vp-c-brand-1); outline-offset: 2px; }
label { display: block; margin: 14px 0; font-size: 14px; line-height: 1.6; cursor: pointer; }
input { appearance: auto; vertical-align: middle; accent-color: var(--vp-c-brand-3); }
.counts { font-size: 14px; }
.counts strong { font-size: 30px; line-height: 1.4; color: var(--vp-c-brand-1); }
.bar { height: 8px; border-radius: 6px; background: var(--vp-c-divider); margin: 10px 0; }
.bar span { display: block; height: 100%; border-radius: inherit; background: var(--vp-c-brand-2); }
.entry { border-bottom: 1px solid var(--vp-c-divider); padding: 7px 0; font-size: 14px; }
.entry b { color: var(--vp-c-brand-1); }
.refund-lab p { margin: 12px 0 0; color: var(--vp-c-text-2); font-size: 14px; line-height: 1.7; }
@media (max-width: 480px) { .refund-lab { padding: 12px; } .tabs button { padding: 5px 14px; } }
</style>
