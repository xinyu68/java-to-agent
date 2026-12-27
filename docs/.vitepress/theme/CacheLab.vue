<script setup>
import { computed, ref } from 'vue'
const tokens = ref(27)
const active = ref(1)
const item = ref(4)
const memory = computed(() => 2 * 30 * 3 * 64 * item.value * tokens.value * active.value)
const number = value => value.toLocaleString('en-US')
</script>

<template>
  <section class="kv-lab" aria-label="缓存空间估算">
    <div class="caption">KV Cache · 理论值</div>
    <div class="amount" aria-live="polite">
      <b>{{ (memory / 1048576).toFixed(2) }} MiB</b>
      <span>{{ number(memory) }} 字节</span>
    </div>
    <div class="lane"><i v-for="n in active" :key="n"
      :style="{height: (5 + 39 * Math.sqrt(tokens / 4096) * item / 4) + 'px'}"></i></div>
    <div class="field">
      <span>每条序列的位置数</span>
      <div class="options"><button v-for="n in [27, 34, 512, 4096]" :key="n"
        :aria-pressed="tokens === n" @click="tokens = n">{{ n }}</button></div>
    </div>
    <div class="field">
      <span>并发序列</span>
      <div class="options"><button v-for="n in [1, 2, 4, 8]" :key="n"
        :aria-pressed="active === n" @click="active = n">{{ n }}</button></div>
    </div>
    <div class="field">
      <span>缓存精度</span>
      <div class="options"><button v-for="n in [4, 2]" :key="n"
        :aria-pressed="item === n" @click="item = n">FP{{ n * 8 }}</button></div>
    </div>
    <small>每个色块代表一条序列。只估算连续保存的键和值。{{ item === 4
      ? '示例模型实际返回 FP32 缓存。' : 'FP16 用于假设对比，当前实验没有切换缓存精度。' }}</small>
  </section>
</template>

<style scoped>
.kv-lab { margin:22px 0; padding:20px; border:1px solid var(--vp-c-divider); border-radius:14px; background:var(--vp-c-bg-soft); font-size:14px; }
.caption, small { color:var(--vp-c-text-2); font-size:13px; }
.amount, .options, .field, .lane { display:flex; gap:8px; align-items:center; flex-wrap:wrap; }
.amount { margin:6px 0; gap:12px; }
.amount b { line-height:1.4; color:var(--vp-c-brand-1); font-size:26px; font-variant-numeric:tabular-nums; }
.lane { height:48px; align-items:flex-end; gap:5px; margin:0 0 14px; }
.lane i { width:calc(12.5% - 5px); background:var(--vp-c-brand-2); border-radius:4px; }
.field { padding:10px 0; justify-content:space-between; border-top:1px solid var(--vp-c-divider); }
button { min-width:41px; padding:5px 11px; line-height:21px; background:var(--vp-c-bg); border:1px solid var(--vp-c-divider); border-radius:7px; }
button[aria-pressed=true] { background:var(--vp-c-brand-3); color:var(--vp-c-white); }
button:focus-visible { outline:2px solid var(--vp-c-brand-1); outline-offset:2px; }
small { display:block; line-height:1.6; margin-top:8px; }
@media (max-width:480px) { .kv-lab { padding:13px; } .field { gap:5px; } }
</style>
