<script setup>
import { computed, reactive } from 'vue'
import { ArrowLeftRight, Clock, BookOpen, ListChecks, Workflow, RotateCcw, Save, Bug, ChartColumn } from '@lucide/vue'

defineProps({ kind: { type: String, required: true } })
const titles = {
  match: ['双流水核对', ArrowLeftRight], time: ['回放 REC-017', Clock],
  rules: ['筛选当时有效的规则', BookOpen], verify: ['检查报告里的证据', ListChecks],
  graph: ['逐步执行一次调查', Workflow], resume: ['重启与重复恢复', Save],
  fault: ['故障注入与降级', Bug], eval: ['比较三种排查方案', ChartColumn],
}
const defaults = () => ({
  amount: 10000, copies: 0, biz: 10000,
  minute: 5, lookup: 0, tenant: 'demo-a', day: 0,
  citation: 'TX-10086', status: 'wait', rule: 'R02-v1',
  branch: 0, step: 0, running: true, note: '', receipt: '', tip: '检查点已保存，等待复核。',
  failure: 0, retry: false, direct: 8, ambiguous: 2,
})
const s = reactive(defaults())
function reset() { Object.assign(s, defaults()) }

const account = computed(() => s.amount * (s.copies === 2 ? 2 : 1))
const clock = n => '10:' + String(n).padStart(2, '0')
const timeResult = computed(() => {
  if (s.lookup === 2) return ['未知', '超时不能证明业务侧无记录，停止判断缺单。']
  if (s.lookup === 0 && s.minute >= 12) return ['已对齐', '现在看得到业务流水。把时钟调回 10:11，验证历史查询不会提前读到它。']
  return s.minute < 15 ? ['等待', '本次查询成功且结果为空。按 R02-v1，还需等待 ' + (15 - s.minute) + ' 分钟。']
    : ['疑似缺单', '到达复查时间后查询仍为空。保留证据并申请复核。']
})
const versions = [
  ['demo-a', 'R02-v1', 0, 1, 15],
  ['demo-a', 'R02-v2', 1, 2, 10],
  ['demo-b', 'R02-v1', 0, 2, 30],
]
const candidates = computed(() => versions.map(([tenant, id, start, end, grace]) => ({
  tenant, id, grace,
  reason: tenant !== s.tenant ? '租户不同' : s.day < start ? '尚未生效' : s.day >= end ? '已过期' : '',
})))
const active = computed(() => candidates.value.find(r => !r.reason))
const issues = computed(() => [
  s.status !== 'wait' && '状态与核对结果不符',
  s.citation.trim() !== 'TX-10086' && '找不到本单对应的账户流水',
  s.rule !== 'R02-v1' && '未引用本次有效的规则',
].filter(Boolean))
const route = computed(() => [
  ['确定范围', '从服务端身份获取 demo-a。限制查询目标为 REC-017。'],
  ['查询扣减', '读取到账户流水 TX-10086，10:00 扣减 10000 分。'],
  ['查询业务', ['10:05 成功返回空列表。', '10:05 查询超时，业务结果未知。', '10:20 查到同金额业务流水。'][s.branch]],
  ['确定性核对', ['wait · 查空时仍在宽限期内。', 'unknown · 没有可靠的业务响应，无法计算差额。', 'matched · 对齐两侧的订单、流水和金额。'][s.branch]],
  ...s.branch === 0 ? [
    ['检索规则', '当前租户的 R02-v1 要求给业务侧预留 15 分钟。'],
    ['验证报告', '10:00 加 15 分钟，建议在 10:15 复查。本次排查完成，任务为 DONE。'],
  ] : s.branch === 1 ? [
    ['检索规则', 'R05-v1 适用于业务查询超时，不能按 R02-v1 判断缺单。'],
    ['转人工复核', '只报告已知账户证据。保存检查点，任务为 WAITING_REVIEW。'],
  ] : [
    ['检索规则', 'R01-v1 要求两边各有一条流水且金额相等。'],
    ['验证报告', '同时引用 TX-10086 和 BZ-017。无需安排补查，任务为 DONE。'],
  ],
])
function resume() {
  if (!s.running) return
  if (s.receipt) {
    s.tip = s.note.trim() === s.receipt ? '重复提交，读取已有记录。' : '复核意见已锁定，不能覆盖原记录。'
  } else if (s.note.trim()) {
    s.receipt = s.note.trim()
    s.tip = '首次写入复核结果。再点击恢复，观察记录数。'
  } else s.tip = '请先输入复核意见。'
}
const faults = [
  ['Java 超时', '业务读取', '状态未知', '检查跨服务调用时间。禁止把超时改成空列表。'],
  ['模型限流', '报告生成', '模板降级', '保留已核实的事实，标注本次未得到模型报告。'],
  ['存储失败', '保存检查点', '任务未确认', '核对事务结果，按原任务编号恢复。不能先通知复核成功。'],
]
// 假设成本仅供计算，所有样本都执行相同策略。三元组为通过数、累计用时和用量。
const compare = computed(() => {
  const a = s.direct, b = s.ambiguous
  return [
    ['规则', a, 12 * (a + b), 0],
    ['固定检索', a, 140 * (a + b), 300 * (a + b)],
    ['Agent', a + b, 180 * a + 330 * b, 350 * a + 650 * b],
  ]
})
</script>

<template>
  <section class="re-lab" :aria-label="titles[kind][0]" :data-kind="kind">
    <div class="head">
      <strong><component :is="titles[kind][1]" :size="19" aria-hidden="true" />{{ titles[kind][0] }}</strong>
      <button type="button" @click="reset"><RotateCcw :size="14" aria-hidden="true" />重置</button>
    </div>

    <template v-if="kind === 'match'">
      <div class="cols">
        <label class="box">账户扣减 · TX-10086
          <input type="range" v-model.number="s.amount" min="5000" max="15000" step="100" />
          <b>{{ s.amount }} 分</b>
        </label>
        <label class="box">业务入账 · B-17
          <input type="range" v-model.number="s.biz" min="5000" max="25000" step="100" />
          <b>{{ s.biz }} 分</b>
        </label>
      </div>
      <div class="row">
        <button v-for="(label, i) in ['只扣一次', '重放同一笔', '增加 TX-10087']" :key="i"
                :aria-pressed="s.copies === i" @click="s.copies = i">{{ label }}</button>
      </div>
      <div class="box" aria-live="polite">
        <b>{{ s.copies === 2 ? '疑似重复扣减' : account === s.biz ? '已对齐' : '金额不符' }}</b>
        {{ account }} − {{ s.biz }} = {{ account - s.biz }} 分
        <small>{{ ['同一笔原样重放，差额保持不变。', '同一编号和相同内容只统计一次。', '不同编号的两笔都要保留。即使业务侧金额等于两笔之和，差额归零仍需调查。'][s.copies] }}</small>
      </div>
    </template>

    <template v-else-if="kind === 'time'">
      <div class="row">
        <button v-for="(label, i) in ['10:12 到达', '一直没到', '查询超时']" :key="i"
                :aria-pressed="s.lookup === i" @click="s.lookup = i">{{ label }}</button>
      </div>
      <label class="box">
        排查时刻 <b>{{ clock(s.minute) }}</b>
        <input v-model.number="s.minute" type="range" min="0" max="20" />
        <span class="axis"><span>10:00 扣减</span><span>10:15 复查</span><span>10:20</span></span>
      </label>
      <div class="box" aria-live="polite"><b>{{ timeResult[0] }}</b> · {{ timeResult[1] }}</div>
    </template>

    <template v-else-if="kind === 'rules'">
      <small>假设今天是 2026-03-01。demo-a 明天换版本，demo-b 沿用旧编号。身份由服务端提供。</small>
      <div class="row">
        <button v-for="tenant in ['demo-a', 'demo-b']" :key="tenant"
                :aria-pressed="s.tenant === tenant" @click="s.tenant = tenant">{{ tenant }}</button>
        <button v-for="(day, i) in ['今天', '明天']" :key="i" :aria-pressed="s.day === i" @click="s.day = i">{{ day }}</button>
      </div>
      <div class="box">
        <div v-for="r in candidates" :key="r.tenant + r.id" class="axis">
          <span>{{ r.tenant }} · {{ r.id }}</span>
          <small v-if="r.reason">{{ r.reason }}</small><b v-else>入选</b>
        </div>
      </div>
      <div aria-live="polite">只有 <b>{{ active.tenant }} / {{ active.id }}</b> 进入上下文。10:00 扣减，复查时间为 {{ clock(active.grace) }}。</div>
    </template>

    <template v-else-if="kind === 'verify'">
      <small>已知 REC-017 于 10:00 扣减，编号 TX-10086。10:05 查询业务侧成功但为空。R02-v1 规定等待 15 分钟。试着改坏下列三个字段。</small>
      <div class="box">
        <label class="field">状态<select v-model="s.status"><option>wait</option><option>missing</option><option>matched</option></select></label>
        <label class="field">账户证据<input v-model="s.citation" maxlength="50" /></label>
        <label class="field">规则<select v-model="s.rule"><option>R02-v1</option><option>R02-v2</option><option>R98</option></select></label>
      </div>
      <div aria-live="polite">
        <b :class="{ warn: issues.length }">{{ issues.length ? '拒收报告' : '三个字段均通过' }}</b>
        {{ issues.join('，') || '还需验证自由文本是否与证据相符。' }}
      </div>
    </template>

    <template v-else-if="kind === 'graph'">
      <div class="row">
        <button v-for="(label, i) in ['查空', '超时', '已入账']" :key="i"
                :aria-pressed="s.branch === i" @click="s.branch = i; s.step = 0">{{ label }}</button>
      </div>
      <div class="box" aria-live="polite">
        <b>第 {{ s.step + 1 }} / {{ route.length }} 步 · {{ route[s.step][0] }}</b>
        <div class="track"><i :style="{ width: (s.step + 1) / route.length * 100 + '%' }" /></div>
        {{ route[s.step][1] }}
      </div>
      <div class="row">
        <button :disabled="s.step === 0" @click="s.step--">上一步</button>
        <button :disabled="s.step === route.length - 1" @click="s.step++">下一步</button>
      </div>
    </template>

    <template v-else-if="kind === 'resume'">
      <div class="box">
        <div class="axis"><span>任务 T17</span><b>{{ s.receipt ? '已复核' : '待复核' }}</b></div>
        <div class="axis"><span>已保存记录</span><span>{{ s.receipt ? 1 : 0 }} 条</span></div>
        <small v-if="s.receipt">{{ s.receipt }}</small>
      </div>
      <label class="field">复核意见<input v-model="s.note" maxlength="80" placeholder="例如，已核实重复扣减" /></label>
      <div class="row">
        <button @click="s.running = !s.running; s.tip = s.running ? '重新读取 T17 的检查点。' : '进程已停止，磁盘记录保留。'">{{ s.running ? '模拟停机' : '重新启动' }}</button>
        <button :disabled="!s.running" @click="resume">恢复 T17</button>
      </div>
      <div aria-live="polite">{{ s.tip }}</div>
      <small>本实验只在当前页面模拟磁盘状态。刷新页面会清空数据。</small>
    </template>

    <template v-else-if="kind === 'fault'">
      <small>模拟三个故障点。先停在首次失败处检查降级策略，再假设依赖恢复，执行一次正常请求。</small>
      <div class="row">
        <button v-for="([label], i) in faults" :key="i" :aria-pressed="s.failure === i"
                @click="s.failure = i; s.retry = false">{{ label }}</button>
      </div>
      <div class="box" aria-live="polite">
        <div v-for="([, name, state], i) in faults" :key="i" class="axis">
          <span>{{ i + 1 }} · {{ name }}</span>
          <small v-if="i < s.failure || s.retry">成功</small>
          <b v-else-if="s.failure === i" class="warn">{{ state }}</b>
          <small v-else>尚未执行</small>
        </div>
      </div>
      <div>{{ s.retry ? '依赖恢复后重新执行，三步均成功。历史失败仍要保留。' : faults[s.failure][3] }}</div>
      <button @click="s.retry = !s.retry">{{ s.retry ? '再次注入故障' : '修复依赖并重跑' }}</button>
    </template>

    <template v-else-if="kind === 'eval'">
      <small>假设三种策略都能答对直接题，只有 Agent 会为追问题追加一次查询并答对。拖动题量，观察收益和成本如何变化。</small>
      <div class="cols">
        <label>直接题 · {{ s.direct }} 道<input v-model.number="s.direct" type="range" min="1" max="20" /></label>
        <label>追问题 · {{ s.ambiguous }} 道<input v-model.number="s.ambiguous" type="range" min="0" max="10" /></label>
      </div>
      <div class="box" aria-live="polite">
        <div v-for="([label, passed, elapsed, tokens]) in compare" :key="label" class="metric">
          <div class="axis"><b>{{ label }}</b><span>通过 {{ passed }} / {{ s.direct + s.ambiguous }}</span></div>
          <div class="track"><i :style="{ width: passed / (s.direct + s.ambiguous) * 100 + '%' }" /></div>
          <small>单题平均 {{ Math.round(elapsed / (s.direct + s.ambiguous)) }} ms · 共 {{ tokens }} tokens</small>
        </div>
      </div>
      <small>演算输入均为假设值。把追问题调到 0 再选方案。实际项目需按同批输入重测，不能照抄这里的数字。</small>
    </template>
    <small>静态教学模拟 · 合成数据 · 无网络调用</small>
  </section>
</template>

<style scoped>
.re-lab {
  --line: var(--vp-c-divider);
  --brand: var(--vp-c-brand-1);
  display: grid;
  grid-template-columns: minmax(0, 1fr);
  gap: 14px;
  margin: 22px 0;
  padding: 18px;
  background: var(--vp-c-bg-soft);
  border: 1px solid var(--line);
  border-radius: 16px;
  font-size: 14px;
  line-height: 1.7;
  font-variant-numeric: tabular-nums;
  overflow-wrap: anywhere;
}
.head, .head strong, .re-lab button, .axis, .row, .field {
  display: flex;
  gap: 8px;
  align-items: center;
}
.head, .axis { justify-content: space-between; }
.head strong { font-size: 16px; }
.head svg, .re-lab b { color: var(--brand); }
.head svg, .head button { flex: none; }
.axis, .field { min-height: 32px; flex-wrap: wrap; }
.field + .field { margin-top: 8px; }
.field :is(input, select) {
  flex: 1 0 50%;
  min-width: 0;
  max-width: 100%;
  font-family: var(--vp-font-family-mono);
  appearance: auto;
  color: inherit;
}
.re-lab input[type=range] {
  width: 100%;
  display: block;
  height: 32px;
  appearance: auto;
  accent-color: var(--brand);
  cursor: pointer;
  margin: 0;
}
.row { flex-wrap: wrap; }
.row button { flex-grow: 1; }
.re-lab button, .field :is(input, select) {
  border-radius: 9px;
  background: var(--vp-c-bg);
  border: 1px solid var(--line);
  min-height: 38px;
  padding: 5px 11px;
  line-height: 1.5;
}
.re-lab button { justify-content: center; font-weight: 550; cursor: pointer; }
.re-lab button[aria-pressed=true] {
  background: var(--vp-c-brand-soft);
  border-color: var(--brand);
  color: var(--brand);
}
.re-lab button:not(:disabled):hover { border-color: var(--brand); }
.re-lab button:disabled { opacity: .5; cursor: default; }
.re-lab :is(button, input, select):focus-visible { outline: 2px solid var(--brand); outline-offset: 2px; }
.re-lab small { color: var(--vp-c-text-2); display: block; font-size: 13px; }
.re-lab .warn { color: var(--vp-c-warning-1); }
.cols { display: grid; grid-template-columns: repeat(2,minmax(0,1fr)); gap: 12px; }
.box {
  border: 1px solid var(--line);
  background: var(--vp-c-bg);
  border-radius: 12px;
  padding: 13px;
}
.metric + .metric { margin-top: 12px; }
.track, .track i { height: 8px; border-radius: 4px; }
.track { background: var(--line); margin: 6px 0; }
.track i { display: block; background: var(--vp-c-brand-3); }
@media (max-width: 550px) {
  .re-lab { gap: 10px; padding: 12px; font-size: 13px; }
  .head strong { font-size: 15px; }
  .cols { grid-template-columns: minmax(0,1fr); gap: 6px; }
  .box { padding: 10px; }
  .re-lab button { padding: 6px; }
  .field :is(input, select) { font-size: 16px; }
}
</style>
