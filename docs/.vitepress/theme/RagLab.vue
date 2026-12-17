<script setup>
import { computed, ref, watch } from 'vue'
import run from './retrieval.json'

const props = defineProps({ mode: String, sample: { type: Number, default: 2 } })
const degrees = ref(45)
const cos = computed(() => Math.cos(degrees.value * Math.PI / 180))
const size = ref(20)
const overlap = ref(5)
const source = ref('普通商品到账可延迟十五分钟。预售商品例外，按约定发货日核对。超过期限再登记异常。')
watch(size, n => { overlap.value = Math.min(overlap.value, n - 1) })
const slices = computed(() => {
  const chars = Array.from(source.value)
  const list = []
  for (let i = 0; i < chars.length; i += Math.max(1, size.value - overlap.value)) {
    const end = Math.min(chars.length, i + size.value)
    const mid = i ? Math.min(i + overlap.value, end) : i
    list.push({ start:i, end, same:chars.slice(i, mid).join(''), rest:chars.slice(mid, end).join('') })
    if (end === chars.length) break
  }
  return list
})
const lanes = { bm25:'BM25', vector:'向量', hybrid:'RRF 融合', rerank:'重排' }
const sample = ref(props.sample)
const row = computed(() => run.rows[sample.value])
const chosen = ref('')
const count = ref(3)
const answers = ['查询超时，状态未知，保留编号后重查。[A6]', '允许延迟 15 分钟。[A1]', '先确认商品类型及扣款时间。普通商品有 15 分钟宽限期。[A1]', '保留两次交易编号并联系人工客服。[A3]', '预售不适用普通商品的 15 分钟宽限期，要按约定发货日核对。[A1][A2]', '审核通过后三个工作日内原路退回。[A4]', '默认 10 条。[A10]']
const first = computed(() => Object.keys(row.value.trace.rerank)[0])
const current = computed(() => chosen.value || first.value)
const context = computed(() => Object.keys(row.value.trace.rerank).slice(0, count.value))
const hits = computed(() => row.value.gold.filter(k => context.value.includes(k)).length)
watch(sample, () => { chosen.value = '' })
</script>

<template>
  <section class="lab">
    <template v-if="mode === 'angle'">
      <div class="kicker">向量夹角实验</div>
      <svg viewBox="0 0 330 154" role="img" :aria-label="'两个单位向量夹角为' + degrees + '度'">
        <path d="M25 132H305 M165 14V148 M57 132a108 108 0 0 1 216 0" stroke="currentColor" fill="none" opacity=".18"/>
        <line x1="165" y1="132" x2="273" y2="132" stroke="#239a86" stroke-width="4" />
        <line :x1="165+108*cos" y1="132" :x2="165+108*cos" :y2="132-108*Math.sin(degrees*Math.PI/180)" stroke="currentColor" stroke-dasharray="4 4" opacity=".5"/>
        <g :transform="'rotate(' + (-degrees) + ' 165 132)'" fill="var(--vp-c-brand-1)">
          <rect x="165" y="130" width="106" height="4" rx="2"/><circle cx="273" cy="132" r="5"/>
        </g>
        <circle cx="165" cy="132" r="4" fill="currentColor"/>
        <text x="281" y="147" font-size="11" fill="currentColor">查询</text>
      </svg>
      <label>夹角 {{ degrees }}° <input v-model.number="degrees" type="range" min="0" max="180" step="1"></label>
      <div class="readout" aria-live="polite"><b>余弦 {{ cos.toFixed(3) }}</b><span>欧氏距离 {{ Math.sqrt(2 - 2*cos).toFixed(3) }}</span></div>
    </template>
    <template v-else-if="mode === 'split'">
      <div class="kicker">切块实验 · 仅在当前页面计算</div>
      <textarea v-model="source" aria-label="要切块的示例文本" maxlength="240" rows="3"></textarea>
      <label>窗口 {{ size }} 字符<input v-model.number="size" type="range" min="8" max="60"></label>
      <label>重叠 {{ overlap }} 字符<input v-model.number="overlap" type="range" min="0" :max="Math.min(16,size-1)"></label>
      <div class="hint">共 {{ slices.length }} 块 · 高亮表示与上一块重叠的文字</div>
      <div class="pieces">
        <div v-for="part in slices" :key="part.start" class="piece"><b>[{{ part.start }}, {{ part.end }})</b><span><mark>{{ part.same }}</mark>{{ part.rest }}</span></div>
      </div>
    </template>
    <template v-else>
      <div class="kicker">{{ mode === 'trace' ? '问答过程回放' : '四路检索对照' }} · 本地实测快照</div>
      <label class="pick">切换测试问题
        <select v-model="sample"><option v-for="(r,i) in run.rows" :key="i" :value="i">{{ i+1 }} · {{ r.q }}</option></select>
      </label>
      <strong>{{ row.q }}</strong>
      <div class="hint">标注依据 {{ row.gold.join(' + ') || '无充分依据' }} · 点编号查看原文</div>
      <div class="lanes">
        <div v-for="(name, route) in lanes" :key="route" class="lane">
          <b>{{ name }}</b>
          <div class="choices">
            <button v-for="([key,score],i) in Object.entries(row.trace[route]).slice(0,3)" :key="key"
              :aria-pressed="key===current" @click="chosen=key" :title="run.docs[key]">
              <span>{{ i+1 }} · {{ key }}{{ row.gold.includes(key) ? ' ✓' : '' }}</span>
              <small>{{ score.toFixed(route==='hybrid'?5:3) }}</small>
            </button>
            <small v-if="!Object.keys(row.trace[route]).length">没有匹配词</small>
          </div>
        </div>
      </div>
      <div class="evidence" aria-live="polite"><b>{{ current }} · {{ run.docs[current].split('\n')[0] }}</b><br>{{ run.docs[current].split('\n')[1] }}</div>
      <template v-if="mode === 'trace'">
        <label>取前 {{ count }} 段<input v-model.number="count" type="range" min="1" max="3"></label>
        <b>送入上下文的材料</b>
        <div v-for="key in context" :key="key" class="piece"><b>{{ key }}</b><span>{{ run.docs[key].split('\n')[1] }}</span></div>
        <div class="evidence">{{ !row.gold.length ? '资料不足。候选没有说明能否寄往国外。' : hits !== row.gold.length ? '依据不全。还缺 ' + row.gold.filter(x=>!context.includes(x)).join('、') : '依据齐全。' + answers[sample] }}</div>
        <div class="hint">结论为人工参考答案，利用标准标注检查材料覆盖。这里没有调用生成模型。</div>
      </template>
      <div class="hint">✓ 命中标注。各路分数含义不同，只比较同一路内的顺序。切换题目无需联网。</div>
    </template>
  </section>
</template>

<style scoped>
.lab { margin:20px 0; padding:20px; background:var(--vp-c-bg-alt); border:1px solid var(--vp-c-divider); border-radius:15px; font-size:14px; line-height:1.7; }
.kicker { color:var(--vp-c-brand-1); font-weight:650; margin-bottom:14px; }
.lab svg { display:block; margin:0 auto; width:min(100%,440px); }
.lab label, .readout { display:flex; gap:12px; align-items:center; justify-content:space-between; margin:12px 0; flex-wrap:wrap; }
.lab input { flex:1; min-width:90px; accent-color:var(--vp-c-brand-1); cursor:pointer; }
.lab .pick { align-items:stretch; flex-direction:column; gap:4px; }
.lab select, .lab textarea { display:block; width:100%; background:var(--vp-c-bg); color:var(--vp-c-text-1); padding:9px; border:1px solid var(--vp-c-divider); border-radius:8px; font:inherit; }
.lab select { appearance:auto; cursor:pointer; }
.lab textarea { resize:vertical; }
.lab :is(select,textarea,input,button):focus-visible { outline:2px solid var(--vp-c-brand-1); outline-offset:2px; }
.hint { font-size:13px; color:var(--vp-c-text-2); margin-top:8px; }
.pieces { overflow:auto; max-height:330px; }
.piece { display:flex; gap:12px; padding:8px 0; border-bottom:1px solid var(--vp-c-divider); overflow-wrap:anywhere; }
.piece b { color:var(--vp-c-brand-1); white-space:nowrap; }
.piece span { white-space:pre-wrap; }
.piece mark { color:var(--vp-c-brand-1); background:var(--vp-c-brand-soft); }
.lanes { display:grid; gap:12px; grid-template-columns:repeat(2,minmax(0,1fr)); margin:16px 0; }
.choices { display:flex; align-items:center; gap:5px; min-height:52px; margin-top:4px; }
.choices button { flex:1; display:grid; gap:2px; border-radius:7px; border:1px solid var(--vp-c-divider); background:var(--vp-c-bg); font-size:12px; padding:6px 1px; white-space:nowrap; }
.choices button[aria-pressed=true] { background:var(--vp-c-brand-soft); color:var(--vp-c-brand-1); border-color:currentColor; }
.choices small { font-size:11px; color:var(--vp-c-text-2); font-variant-numeric:tabular-nums; }
.evidence { padding:12px; border-left:3px solid var(--vp-c-brand-1); background:var(--vp-c-bg); border-radius:4px; margin:12px 0; }
@media(max-width:680px) { .lanes { grid-template-columns:1fr; gap:6px; } .lab { padding:14px; } }
</style>
