<script setup>
import { computed, ref } from 'vue'
import runs from './platform-sample.json'
const mode = ref('shared')
const tick = ref(2)
const current = computed(() => runs[mode.value])
const events = computed(() => current.value.trace[tick.value] || [tick.value, [], []])
const outcomes = { done: '完成', timeout: '超时', quota: '超额', cancelled: '取消' }
const keys = ['B1', 'B2', 'B3', 'B4', 'O1', 'O2', 'O3']
function status(id) {
  const row = current.value.jobs[id]
  if (row.end <= tick.value) return outcomes[row.status]
  if (events.value[1].includes(id)) return '执行中'
  if (events.value[2].includes(id)) return '排队中'
  return '未到达'
}
</script>

<template>
  <section class="slots" aria-label="两类请求排队回放">
    <div class="ctrl">
      <strong>执行位 · 两个</strong>
      <div class="options">
        <button v-for="[key, text] in [['shared', '共享'], ['separate', '各留一个']]" :key="key"
          :aria-pressed="mode === key" @click="mode = key">{{ text }}</button>
      </div>
    </div>
    <div class="lane" aria-live="polite">
      <strong v-for="n in [0, 1]" :key="n" :class="events[1][n]?.startsWith('O') ? 'online' : ''">
        {{ events[1][n] || '空闲' }}
      </strong>
    </div>
    <div class="slider">
      <button :disabled="tick === 0" @click="tick--" aria-label="前一拍">−</button>
      <input type="range" aria-label="观察时刻" min="0" max="18" step="1" v-model.number="tick">
      <button :disabled="tick === 18" @click="tick++" aria-label="后一拍">＋</button>
    </div>
    <div class="ctrl"><b>第 {{ tick }} 拍</b><span>等待 {{ events[2].join('、') || '为空' }}</span></div>
    <div class="tokens">
      <span v-for="key in keys" :key="key">
        <b>{{ key }}</b> {{ status(key) }}
      </span>
    </div>
    <small>B 为批量评测，O 为在线助手。时钟取自脚本回放。上方两格仅列当前任务，先后位置不表示固定工作线程。</small>
  </section>
</template>

<style scoped>
.slots { display:grid; gap:14px; margin:22px 0; padding:18px; border:1px solid var(--vp-c-divider); background:var(--vp-c-bg-soft); border-radius:14px; font-size:14px; }
.ctrl, .lane, .options, .slider, .tokens { display:flex; align-items:center; gap:8px; flex-wrap:wrap; }
.ctrl { justify-content:space-between; }
button { padding:4px 12px; border:1px solid var(--vp-c-divider); border-radius:7px; background:var(--vp-c-bg); }
button:disabled { opacity:.45; }
button[aria-pressed=true] { background:var(--vp-c-brand-3); color:var(--vp-c-white); }
button:focus-visible, input:focus-visible { outline:2px solid var(--vp-c-brand-1); outline-offset:2px; }
.lane strong { flex:1; padding:14px; border-radius:9px; text-align:center; font-size:18px; background:var(--vp-c-brand-soft); color:var(--vp-c-brand-1); }
.lane .online { color:var(--vp-c-green-1); background:var(--vp-c-green-soft); }
.slider input { flex:1; min-width:0; width:100%; appearance:auto; accent-color:var(--vp-c-brand-3); }
.tokens span { padding:3px 9px; background:var(--vp-c-bg); border-radius:5px; }
small { font-size:13px; line-height:1.6; color:var(--vp-c-text-2); }
@media (max-width:480px) { .slots { padding:12px; } .tokens { gap:5px; } .tokens span { font-size:13px; } }
</style>
