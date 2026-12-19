<script setup>
import { computed, reactive, ref } from 'vue'
import { Activity, ArrowRight, GitBranch, ListChecks, Route, RotateCcw, Timer, Waves } from '@lucide/vue'

const props = defineProps({ mode: { type: String, required: true } })
const labs = {
  choice: ['为一项需求选择部署方式', GitBranch],
  chain: ['沿着 ChatClient 走一遍', Route],
  contract: ['检查一份跨语言请求体', ListChecks],
  stream: ['断开的连接与继续的任务', Waves],
  retry: ['一次查询会被放大多少倍？', Timer],
  trace: ['沿 Trace ID 找回 Worker', Activity],
}

const factors = ['已有 Java 业务服务', '需要复用 Python 工作流', '团队能同时维护两套运行环境']
const picked = ref([true, true, true])
const plans = [
  ['Java 服务内实现', '保留现有业务边界。规则能直接判定的就用规则。若需对话，在兼容的 Java 环境中接入模型。'],
  ['单个 Python 应用', '从 FastAPI 与本地工具起步。给任务和证据设计稳定接口，暂时省去一次跨服务调用。'],
  ['Java + Python', 'Java 持有订单和工单，Python 管理调查任务。上线前还要验证权限传递、超时和重试。'],
  ['先验证关键依赖', '让已有 Java 服务保持独立，单独用离线样本验证 Python 工作流的收益。没有运维负责人时，不急于部署第二套服务。'],
]
const plan = computed(() => {
  const [java, workflow, support] = picked.value
  return !java ? plans[1] : !workflow ? plans[0] : support ? plans[2] : plans[3]
})

const denied = ref(false)
const step = ref(0)
const chain = computed(() => [
  ['ChatClient', '构造请求', '为 A17 生成一句状态说明。'],
  ['Advisor A', '进入', '记录开始时间，调用下一层。'],
  ['Advisor B', '进入', denied.value ? '证据不可见，直接返回拒绝答复，不再调用模型。' : '允许使用 A17 的已授权证据，补入“发放查空”。'],
  ...(denied.value ? [] : [
    ['ChatModel', '生成', '教学模型根据证据返回“暂未查到发放记录”。'],
    ['Advisor B', '返回', '核对回答是否超出给定证据。'],
  ]),
  ['Advisor A', '返回', '记录结束时间与处理结果，不写原始用户内容。'],
  ['ChatClient', '取结果', denied.value ? '无可见记录。' : '暂未查到发放记录。'],
])

const samples = [
  ['有效批次', '{"orders":["A17","T30"],"minute":20}'],
  ['字符串分钟', '{"orders":["A17"],"minute":"20"}'],
  ['额外身份', '{"orders":["A17"],"minute":20,"owner":"bob"}'],
  ['空订单', '{"orders":[],"minute":20}'],
]
const payload = ref(samples[0][1])
const errors = computed(() => {
  let body
  try { body = JSON.parse(payload.value) }
  catch { return ['无法解析 JSON。检查双引号、逗号和括号。'] }
  if (!body || Array.isArray(body) || typeof body !== 'object') return ['顶层应为对象。']
  const issues = []
  if (!Array.isArray(body.orders) || !body.orders.length || body.orders.length > 8) {
    issues.push('orders 应为 1 到 8 项的数组。')
  } else {
    body.orders.forEach((key, i) => {
      if (typeof key !== 'string' || !/^[A-Z][0-9]{2}$/.test(key)) {
        issues.push('orders[' + i + '] 应为大写字母加两位数字。')
      }
    })
  }
  if (!Number.isInteger(body.minute) || body.minute < 0 || body.minute > 59) {
    issues.push('minute 应为 0 到 59 的整数，去掉数字外的引号。')
  }
  for (const key of Object.keys(body)) {
    if (!['orders', 'minute'].includes(key)) issues.push('未声明的字段「' + key + '」。')
  }
  return issues
})

const states = ['QUEUED', 'RUNNING', 'WAITING_APPROVAL']
const tick = ref(0)
const connected = ref(true)
const observed = ref(0)
const source = ref('SSE')
function advance() {
  if (tick.value >= states.length - 1) return
  tick.value++
  if (connected.value) {
    observed.value = tick.value
    source.value = 'SSE'
    if (tick.value === states.length - 1) connected.value = false
  }
}

const limits = [
  ['worker', 'Worker 重新执行', 0, 3, 1], ['tool', '工具额外重试', 0, 3, 1],
  ['http', 'HTTP 额外重试', 0, 3, 1], ['timeout', '每次尝试上限（ms）', 50, 500, 50],
  ['budget', '时间预算（ms）', 100, 3000, 100],
]
const defaults = { worker: 1, tool: 1, http: 1, timeout: 200, budget: 700 }
const params = reactive({ ...defaults })
const tiers = computed(() => [params.worker + 1, params.tool + 1, params.http + 1])
const calls = computed(() => tiers.value.reduce((a, b) => a * b))
const allowed = computed(() => Math.min(calls.value, Math.floor((params.budget + 50) / (params.timeout + 50))))
const elapsed = computed(() => allowed.value * params.timeout + 50 * Math.max(0, allowed.value - 1))

const gap = ref(false)
const focus = ref(2)
const spans = [
  ['Java 入口', 0, 18, '受理一个任务。第 18 ms 就能向用户返回 202。'],
  ['Python API', 4, 12, '把任务与链路上下文写进同一份持久记录。'],
  ['Python Worker', 60, 120, '从记录提取上下文。等待队列的时间没有算进这段执行耗时。'],
  ['Java 物流', 80, 65, '收到工具的查询请求。该耗时已包含在 Worker 执行时间中。'],
]
const group = i => gap.value && i >= 2 ? 'B' : 'A'

function reset() {
  picked.value = [true, true, true]
  denied.value = false
  step.value = 0
  payload.value = samples[0][1]
  tick.value = observed.value = 0
  connected.value = true
  source.value = 'SSE'
  Object.assign(params, defaults)
  gap.value = false
  focus.value = 2
}
</script>

<template>
  <section class="hybrid-lab" :data-mode="mode" :aria-label="labs[mode][0]">
    <div class="bar">
      <strong><component :is="labs[mode][1]" :size="19" aria-hidden="true" />{{ labs[mode][0] }}</strong>
      <button @click="reset"><RotateCcw :size="14" aria-hidden="true" />重置</button>
    </div>

    <template v-if="mode === 'choice'">
      <div class="fields">
        <label v-for="(factor, i) in factors" :key="factor">
          <input v-model="picked[i]" type="checkbox" />{{ factor }}
        </label>
      </div>
      <div class="panel" aria-live="polite"><b>{{ plan[0] }}</b>{{ plan[1] }}</div>
      <small>假定新项目团队熟悉 Python。勾选已有业务、工作流和运维条件，查看优先验证的方案。这里不评估合规、预算和真实负载。</small>
    </template>

    <template v-else-if="mode === 'chain'">
      <label><input v-model="denied" type="checkbox" @change="step = 0" />证据不可见，在第二个 Advisor 拦截</label>
      <div class="route">
        <button v-for="([name, action], i) in chain" :key="i" :aria-pressed="step === i"
                @click="step = i">{{ i + 1 }} · {{ name }} {{ action }}</button>
      </div>
      <div class="panel" aria-live="polite">
        <b>第 {{ step + 1 }} 步 / 共 {{ chain.length }} 步</b>
        {{ chain[step][2] }}
      </div>
      <div class="actions">
        <button :disabled="step === 0" @click="step--">上一步</button>
        <button :disabled="step === chain.length - 1" @click="step++">下一步<ArrowRight :size="14" aria-hidden="true" /></button>
      </div>
      <small>离线演示两层自定义 Advisor。可以点选任一步，比较正常请求与短路返回时的调用顺序。</small>
    </template>

    <template v-else-if="mode === 'contract'">
      <div class="actions">
        <button v-for="[name, value] in samples" :key="name" :aria-pressed="payload === value"
                @click="payload = value">{{ name }}</button>
      </div>
      <textarea v-model="payload" rows="3" aria-label="任务 JSON" maxlength="640" spellcheck="false" />
      <div class="panel" aria-live="polite">
        <b :class="{ warn: errors.length }">{{ errors.length ? '需要修正请求体' : '通过浏览器初检' }}</b>
        <div v-for="message in errors" :key="message">{{ message }}</div>
        <span v-if="!errors.length">还需要服务端验证请求头、调用身份与幂等键。</span>
      </div>
      <small>输入仅在本页处理。可修改任一示例，最多 640 个字符。浏览器会把 20.0 与 20 解析为同一个数，精确结果以 Python 严格校验为准。</small>
    </template>

    <template v-else-if="mode === 'stream'">
      <div class="pair" aria-live="polite">
        <div class="panel"><small>服务端任务 J1</small><b>{{ states[tick] }}</b></div>
        <div class="panel"><small>页面最后一次读取 · {{ source }}</small><b>{{ states[observed] }}</b></div>
      </div>
      <div class="packet">
        <div v-if="source === 'SSE'">event: status</div>
        <div>{{ source === 'SSE' ? 'data: ' : 'GET /tasks/J1 → ' }}{{ JSON.stringify({ task_id: 'J1', status: states[observed] }) }}</div>
      </div>
      <div class="actions">
        <button :disabled="tick === states.length - 1" @click="advance">推进任务一帧</button>
        <button :disabled="!connected" @click="connected = false">断开连接</button>
        <button :disabled="connected" @click="observed = tick; source = 'GET'">重新查询</button>
      </div>
      <small aria-live="polite">
        {{ connected ? '订阅中。尝试断开，再推进任务。' : observed < tick ? '连接已断开，页面状态已落后。用 GET 取回最新快照。' : '连接已关闭，最后一次读取与当前状态一致。' }}
        只展示快照中的两个字段。模拟客户端主动关闭订阅，不自动重连，待审批时结束推送。
      </small>
    </template>

    <template v-else-if="mode === 'retry'">
      <div class="pair">
        <label v-for="[key, name, min, max, increment] in limits" :key="key" class="slider">
          <span>{{ name }} <b>{{ params[key] }}</b></span>
          <input v-model.number="params[key]" type="range" :min="min" :max="max" :step="increment" />
        </label>
      </div>
      <div class="panel" aria-live="polite">
        <b>{{ tiers.join(' × ') }} = {{ calls }} 次理论上限</b>
        <div class="meter"><i :style="{ width: (allowed / calls * 100) + '%' }" /></div>
        完整预算能容纳 {{ allowed }} 次尝试，共 {{ elapsed }} ms，余 {{ params.budget - elapsed }} ms。
      </div>
      <div class="actions"><button @click="params.worker = 0; params.tool = 0; params.http = 1">只在 HTTP 层重试一次</button></div>
      <small>模拟串行且每次耗尽上限，相邻两次请求间隔 50 ms，预算不足以再跑完整一次就停。实际 Worker 另有租期、排队和处理耗时。</small>
    </template>

    <template v-else-if="mode === 'trace'">
      <label><input v-model="gap" type="checkbox" />丢失入队时的 traceparent</label>
      <div>
        <div class="axis"><small>0 ms</small><small>90 ms</small><small>180 ms</small></div>
        <button v-for="([label, start, time], i) in spans" :key="label" class="span-row"
                :aria-pressed="focus === i" @click="focus = i">
          <span>{{ label }} · {{ group(i) }}</span><span>{{ time }} ms</span>
          <span class="meter">
            <i :class="{ split: group(i) === 'B' }"
               :style="{ marginLeft: start / 1.8 + '%', width: time / 1.8 + '%' }" />
          </span>
        </button>
      </div>
      <div class="panel" aria-live="polite">
        <b>{{ spans[focus][0] }} · Trace {{ group(focus) }} · {{ spans[focus][1] }}–{{ spans[focus][1] + spans[focus][2] }} ms</b>
        {{ gap && focus === 2 ? '任务内容还在，但记录中缺少可提取的父上下文。' : spans[focus][3] }}
        {{ gap ? '这里假设 Worker 另起 Trace B。只搜 A 会漏掉后两段。' : '四段都可用同一个 Trace ID 检索。' }}
      </div>
      <small>点击条目查看时序。A、B 代替完整 ID。合成计时省略了网络客户端和存储等细分 span。</small>
    </template>
  </section>
</template>

<style scoped>
.hybrid-lab {
  --ink: var(--vp-c-brand-1);
  --line: var(--vp-c-divider);
  display: grid;
  grid-template-columns: minmax(0, 1fr);
  gap: 14px;
  margin: 20px 0;
  padding: 18px;
  background: var(--vp-c-bg-soft);
  border: 1px solid var(--line);
  border-radius: 16px;
  font-size: 14px;
  line-height: 1.7;
  font-variant-numeric: tabular-nums;
  overflow-wrap: anywhere;
}
.bar, .bar strong, .hybrid-lab button, .hybrid-lab label, .route, .actions, .axis, .slider span {
  display: flex;
  align-items: center;
  gap: 7px;
}
.bar, .axis, .slider span { justify-content: space-between; }
.bar strong { font-size: 16px; }
.bar svg { color: var(--ink); flex: none; }
.bar button { flex: none; }
.hybrid-lab button {
  justify-content: center;
  min-height: 38px;
  padding: 5px 11px;
  border: 1px solid var(--line);
  border-radius: 9px;
  font: inherit;
  font-weight: 550;
  line-height: 1.5;
  background: var(--vp-c-bg);
  cursor: pointer;
}
.hybrid-lab button[aria-pressed=true] {
  background: var(--vp-c-brand-soft);
  color: var(--ink);
  border-color: var(--ink);
}
.hybrid-lab button:not(:disabled):hover { border-color: var(--ink); }
.hybrid-lab button:disabled { opacity: .5; cursor: default; }
.hybrid-lab :is(button, input, textarea):focus-visible { outline: 2px solid var(--ink); outline-offset: 2px; }
.hybrid-lab input { accent-color: var(--ink); cursor: pointer; flex: none; margin: 0; }
.hybrid-lab input[type=checkbox] { width: 16px; height: 16px; }
.hybrid-lab label { cursor: pointer; min-height: 36px; }
.hybrid-lab small { display: block; color: var(--vp-c-text-2); font-size: 13px; }
.hybrid-lab b { color: var(--ink); }
.hybrid-lab .warn { color: var(--vp-c-warning-1); }
.pair, .route { display: grid; grid-template-columns: repeat(2,minmax(0,1fr)); gap: 8px 12px; }
.route button { justify-content: flex-start; text-align: left; }
.actions { flex-wrap: wrap; }
.actions button { flex-grow: 1; }
.panel, .packet, .hybrid-lab textarea {
  background: var(--vp-c-bg);
  border: 1px solid var(--line);
  border-radius: 12px;
  padding: 13px;
}
.panel b { display: block; font-size: 15px; }
.packet, .hybrid-lab textarea { font-family: var(--vp-font-family-mono); font-size: 13px; }
.hybrid-lab textarea { width: 100%; min-width: 0; resize: vertical; color: inherit; }
.hybrid-lab .slider { display: grid; grid-template-columns: minmax(0,1fr); gap: 0; }
.slider input { width: 100%; min-width: 0; height: 26px; }
.meter { display: block; width: 100%; height: 10px; background: var(--line); border-radius: 4px; margin: 8px 0; }
.meter i { display: block; height: 100%; background: var(--vp-c-brand-3); border-radius: 4px; }
.meter i.split { background: #d78b31; }
.hybrid-lab .span-row { flex-wrap: wrap; justify-content: space-between; width: 100%; gap: 4px; margin-top: 5px; }
.span-row .meter { margin: 0 0 3px; }
@media (max-width: 550px) {
  .hybrid-lab { font-size: 13px; padding: 12px; gap: 12px; }
  .bar strong { font-size: 15px; }
  .hybrid-lab button { padding: 6px; gap: 4px; }
  .pair, .route { grid-template-columns: minmax(0,1fr); gap: 5px; }
  .panel { padding: 10px; }
  .panel b { font-size: 14px; }
  .hybrid-lab textarea { font-size: 16px; }
}
</style>
