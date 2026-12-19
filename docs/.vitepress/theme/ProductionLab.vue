<script setup>
import { computed, reactive, ref } from 'vue'
import {
  Activity, ArrowRight, Calculator, ChevronDown, ChevronRight,
  Gauge, GitBranch, ListChecks, RotateCcw, Route,
} from '@lucide/vue'

const props = defineProps({ mode: { type: String, required: true } })
const labs = {
  task: ['跟踪一个调查任务', ListChecks],
  gateway: ['模型网关如何选路？', Route],
  cost: ['从预留到实际结算', Calculator],
  queue: ['并发、配额与队列积压', Gauge],
  trace: ['找出影响总耗时的分支', Activity],
  rollout: ['灰度放量与回滚', GitBranch],
}
const fmt = n => Number(n.toFixed(3))
const pc = (x, total) => (100 * x / total) + '%'

// 按状态筛选可执行操作。审批恢复后同一任务不再重复申请。
const transitions = {
  NEW: [['提交任务', 'QUEUED']],
  QUEUED: [['领取任务', 'RUNNING'], ['取消任务', 'CANCELLED']],
  RUNNING: [['申请审批', 'WAITING_APPROVAL'], ['完成调查', 'SUCCEEDED'],
            ['模拟失败', 'FAILED'], ['取消任务', 'CANCELLED']],
  WAITING_APPROVAL: [['审批通过', 'RUNNING'], ['取消任务', 'CANCELLED']],
}
const meanings = {
  NEW: 'Alice 请求核实 A17。提交后会得到一个任务编号。',
  QUEUED: '任务已入队。此时只确认受理，还没有业务结论。',
  RUNNING: '执行器正在调查。可以直接完成只读报告，或模拟一项需要人工许可的扩展操作。',
  WAITING_APPROVAL: '等待人工决定。执行器先释放资源，审批结果通过任务编号关联。',
  SUCCEEDED: '任务完成，结果可查询。再次提交相同幂等键和请求体，应返回原任务。',
  FAILED: '本次执行已失败。记录失败原因，先检查重试条件和已经发生的操作。',
  CANCELLED: '停止后续步骤。任务取消不会撤销外部系统已经完成的写入。',
}
const history = ref([])
const stale = ref(false)
const current = computed(() => history.value.at(-1)?.[1] || 'NEW')
const approved = computed(() => history.value.some(([name]) => name === '审批通过'))
const choices = computed(() => (transitions[current.value] || [])
  .filter(([name]) => !approved.value || name !== '申请审批'))
function advance(item) {
  if (choices.value.includes(item)) {
    stale.value = false
    history.value.push(item)
  }
}

const cases = ['正常', '429 限流', '503 不可用', '401 鉴权失败', '首段后断流']
const issue = ref(0)
const backup = ref(true)
const remaining = ref(1500)
const route = computed(() => {
  if (issue.value === 0) return ['主模型', '主模型完成', '请求成功，无需调用备用模型。']
  if (issue.value === 3) return ['主模型', '检查身份配置', '凭据或访问范围有误，停止自动重试并告警。']
  if (issue.value === 4) return ['主模型', '保留中断标记', '已有内容送达用户。结束当前流，不能直接拼接另一份续写。']
  if (!backup.value) return ['主模型', '拒绝切换', '备用模型无法按约定调用工具。保留原错误，返回可识别的失败结果。']
  if (remaining.value < 800) return ['主模型', '剩余时间不足', '备用模型需要至少 800 ms 的调用预算，停止本次请求。']
  return ['主模型 → 备用模型', '切换成功', issue.value === 1
    ? '主模型配额受限，备用模型有独立配额。仅切换一次，避免两层重复重试。'
    : '主模型在输出前不可用，备用模型满足本次工具契约并成功返回。', true]
})

const prices = { input: 800, cap: 400, output: 200, inputPrice: 1, outputPrice: 4, count: 1 }
const cost = reactive({ ...prices })
const moneyFields = computed(() => [
  ['input', '输入 Token', 100, 4000, 100],
  ['cap', '输出上限', 100, 2000, 50],
  ['output', '实际输出', 0, cost.cap, 50],
  ['count', '请求总数', 1, 1000, 1],
  ['inputPrice', '输入单价', 1, 10, 1],
  ['outputPrice', '输出单价', 1, 30, 1],
])
function setCost(key, value) {
  cost[key] = Number(value)
  cost.output = Math.min(cost.output, cost.cap)
}
const bill = computed(() => {
  const input = cost.input * cost.inputPrice
  const used = cost.output * cost.outputPrice
  const returned = (cost.cap - cost.output) * cost.outputPrice
  const points = n => fmt(n * cost.count / 1000)
  return {
    total: points(input + used + returned), paid: points(input + used), back: points(returned),
    inPart: pc(input, input + used + returned), outPart: pc(used, input + used + returned),
  }
})

const capacity = { rate: 20, duration: 10, calls: 4, slots: 200, quota: 30 }
const load = reactive({ ...capacity })
const loadFields = [
  ['rate', '每秒到达', 1, 50, 1], ['duration', '任务耗时（秒）', 1, 30, 1],
  ['calls', '每任务调用次数', 1, 10, 1], ['slots', '并发槽位', 10, 500, 10],
  ['quota', '模型调用上限 / 秒', 5, 250, 5],
]
const presets = [
  ['模型受限', capacity], ['加倍槽位', { ...capacity, slots: 400 }],
  ['并发受限', { ...capacity, slots: 100, quota: 80 }],
  ['容量匹配', { ...capacity, quota: 80 }],
]
const traffic = computed(() => {
  const workers = load.slots / load.duration
  const models = load.quota / load.calls
  const throughput = Math.min(load.rate, workers, models)
  const excess = load.rate - throughput
  const limit = !excess ? '当前条件下无持续积压' : workers === models ? '两项都受限'
    : workers < models ? '并发槽位不足' : '模型配额不足'
  return { workers, models, throughput, excess, limit }
})

// 同一批次从第 0 毫秒开始。所有时间条固定在 130 毫秒刻度内。
const optimization = ref(0)
const expanded = reactive({ A17: true, T30: true })
const paths = computed(() => {
  const rule = optimization.value === 1 ? 10 : 30
  const query = optimization.value === 2 ? 60 : 100
  return [
    { id:'A17', start:5, length:60 + rule, tool:'规则检索', result:'A1', offset:65, duration:rule },
    { id:'T30', start:5, length:20 + query, tool:'发放查询', result:'超时', offset:25, duration:query },
  ]
})
const slow = computed(() => paths.value.reduce((a,b) => a.length > b.length ? a : b))

// 每 10 个样本恰有一个 T30。阻断放量后保留上一次评测的记录。
const share = ref(10)
const bug = ref(false)
const last = ref(null)
const alarm = computed(() => share.value > 0 && bug.value)
function rollback() {
  if (!share.value) return
  last.value = { share: share.value, errors: bug.value ? share.value / 10 : 0 }
  share.value = 0
}
function reset() {
  history.value = []
  stale.value = false
  issue.value = 0
  backup.value = true
  remaining.value = 1500
  Object.assign(cost, prices)
  Object.assign(load, capacity)
  optimization.value = 0
  expanded.A17 = expanded.T30 = true
  share.value = 10
  bug.value = false
  last.value = null
}
</script>

<template>
  <section class="production-lab" :data-mode="mode" :aria-label="labs[mode][0]">
    <div class="row header">
      <strong><component :is="labs[mode][1]" :size="19" aria-hidden="true"/>{{ labs[mode][0] }}</strong>
      <button @click="reset"><RotateCcw :size="14" aria-hidden="true"/>重置</button>
    </div>

    <template v-if="mode === 'task'">
      <div class="panel" aria-live="polite">
        <div class="row">
          <small>{{ history.length ? 'J1 · A17 · v' + (history.length - 1) : '尚未创建任务' }}</small>
          <strong class="tag">{{ current === 'NEW' ? '待提交' : current }}</strong>
        </div>
        <div class="note">{{ approved && current === 'RUNNING' ? '已获本次许可，回到原任务继续执行。此时还没有完成报告。' : meanings[current] }}</div>
        <div v-if="history.length" class="history">
          <div v-for="([label, state], i) in history" :key="i" :class="{active:i===history.length-1}">
            <span>v{{ i }}</span>{{ label }}<ArrowRight :size="14" aria-hidden="true"/><b>{{ state }}</b>
          </div>
        </div>
        <div v-if="stale" class="note">拒绝旧请求。v1 和当前 v3 都是 RUNNING，版本不同。旧执行器无权再把任务改为 SUCCEEDED。</div>
      </div>
      <div v-if="choices.length" class="buttons">
        <button v-for="(item,i) in choices" :key="item[0]" :class="{primary:i===0}" @click="advance(item)">
          {{ item[0] }}
        </button>
        <button v-if="approved && current==='RUNNING'" @click="stale=true">重放旧请求</button>
      </div>
      <small>{{ choices.length ? '离线演示。每步只显示当前状态允许的操作，试试看等待审批时还能做什么。' : '已进入终态。重置实验后，可以尝试其他分支。' }}</small>
    </template>

    <template v-else-if="mode === 'gateway'">
      <div class="buttons">
        <button v-for="(label, i) in cases" :key="i" :aria-pressed="issue===i" @click="issue=i">{{ label }}</button>
      </div>
      <div class="buttons">
        <button :aria-pressed="backup" @click="backup=true">备用兼容</button>
        <button :aria-pressed="!backup" @click="backup=false">备用不兼容</button>
      </div>
      <label class="timing">
        <span class="row">剩余调用时间<b>{{ remaining }} ms</b></span>
        <input type="range" min="0" max="2000" step="100" :value="remaining" aria-label="剩余调用时间"
               @input="remaining=Number($event.target.value)">
      </label>
      <div class="panel" aria-live="polite">
        <div class="row"><strong>{{ route[1] }}</strong><small>{{ route[0] }}</small></div>
        <div class="steps">
          <span>请求</span><ArrowRight :size="14" aria-hidden="true"/>
          <span :class="{interrupted: issue>0}">{{ cases[issue] }}</span><ArrowRight :size="14" aria-hidden="true"/>
          <span>{{ issue===0 ? '主模型返回' : route[3] ? '备用返回' : '停止' }}</span>
        </div>
        <div class="note">{{ route[2] }}</div>
      </div>
      <small>离线模拟主模型响应后的处理。假设请求为只读，备用服务已获授权，最低调用预算 800 ms。试试让同一条 429 走两种配置。</small>
    </template>

    <template v-else-if="mode === 'cost'">
      <small>假设每千 Token 的输入、输出单价分别为 {{ cost.inputPrice }} 点和 {{ cost.outputPrice }} 点。每个请求用量相同，不计缓存和额外费用。</small>
      <div class="controls">
        <label v-for="([key,title,min,max,step]) in moneyFields" :key="key">
          <span class="row">{{ title }}<b>{{ cost[key] }}</b></span>
          <input type="range" :min="min" :max="max" :step="step" :value="cost[key]" :aria-label="title"
                 @input="setCost(key,$event.target.value)">
        </label>
      </div>
      <div class="buttons">
        <button v-for="n in [1,100,1000]" :key="n" :aria-pressed="cost.count===n" @click="cost.count=n">{{ n }} 次</button>
      </div>
      <div class="panel" aria-live="polite">
        <div class="row"><strong>实际结算 {{ bill.paid }} 点</strong><small>预留 {{ bill.total }} 点</small></div>
        <div class="meter" aria-hidden="true">
          <i class="ink" :style="{width:bill.inPart}"/><i class="teal" :style="{width:bill.outPart}"/>
        </div>
        <div class="legend">
          <span><i class="ink"/>输入 {{ fmt(cost.input * cost.inputPrice * cost.count / 1000) }} 点</span>
          <span><i class="teal"/>输出 {{ fmt(cost.output * cost.outputPrice * cost.count / 1000) }} 点</span>
          <span><i/>释放 {{ bill.back }} 点</span>
        </div>
        <div class="note formula">({{ cost.input }} × {{ cost.inputPrice }} + {{ cost.output }} × {{ cost.outputPrice }}) × {{ cost.count }} ÷ 1000 = {{ bill.paid }} 点</div>
      </div>
      <small>教学点数不代表实际价格。上调输出上限，观察预留和实际结算的变化。降低上限时，实际输出也会被限制在新上限以内。</small>
    </template>

    <template v-else-if="mode === 'queue'">
      <div class="buttons">
        <button v-for="[label, preset] in presets" :key="label"
                :aria-pressed="Object.keys(preset).every(k=>load[k]===preset[k])"
                @click="Object.assign(load,preset)">{{ label }}</button>
      </div>
      <div class="controls">
        <label v-for="([key,title,min,max,step]) in loadFields" :key="key">
          <span class="row">{{ title }}<b>{{ load[key] }}</b></span>
          <input type="range" :min="min" :max="max" :step="step" :value="load[key]" :aria-label="title"
                 @input="load[key]=Number($event.target.value)">
        </label>
      </div>
      <div class="panel" aria-live="polite">
        <div class="row">
          <strong>{{ traffic.limit }}</strong><small>平均处理 {{ fmt(traffic.throughput) }} 个/秒</small>
        </div>
        <div class="meter" aria-hidden="true">
          <i class="teal" :style="{width:pc(traffic.throughput,load.rate)}"/>
          <i class="amber" :style="{width:pc(traffic.excess,load.rate)}"/>
        </div>
        <div class="legend">
          <span><i class="teal"/>每秒处理 {{ fmt(traffic.throughput) }}</span>
          <span><i class="amber"/>每秒积压 {{ fmt(traffic.excess) }}</span>
        </div>
        <div class="note">
          <div>接住全部请求平均需要 {{ load.rate * load.duration }} 个并发槽位、每秒 {{ load.rate * load.calls }} 次模型调用。</div>
          <div>槽位允许 {{ load.slots }} ÷ {{ load.duration }} = {{ fmt(traffic.workers) }} 个任务/秒，模型允许 {{ load.quota }} ÷ {{ load.calls }} = {{ fmt(traffic.models) }} 个任务/秒。</div>
          <b>维持 60 秒，队列预计增加约 {{ Math.round(traffic.excess * 60) }} 个任务。</b>
        </div>
      </div>
      <small>平均速率估算。假定持续饱和时没有拒绝、超时或重试，忽略启动阶段和流量波动。容量刚好匹配时也应为突发请求留出余量。</small>
    </template>

    <template v-else-if="mode === 'trace'">
      <div class="buttons">
        <button v-for="(label,i) in ['原始耗时','A17 快 20 ms','T30 快 40 ms']" :key="i"
                :aria-pressed="optimization===i" @click="optimization=i">{{ label }}</button>
      </div>
      <div class="panel">
        <div class="row" aria-live="polite">
          <strong>整批 {{ slow.length + 10 }} ms</strong><small>最长分支 {{ slow.id }}</small>
        </div>
        <div class="axis"><span>0</span><span>65</span><span>130 ms</span></div>
        <div class="lane" aria-hidden="true"><i class="ink" :style="{width:pc(slow.length + 10,130)}"/></div>
        <div v-for="branch in paths" :key="branch.id">
          <button class="branch" :aria-expanded="expanded[branch.id]" @click="expanded[branch.id]=!expanded[branch.id]">
            <component :is="expanded[branch.id] ? ChevronDown : ChevronRight" :size="16" aria-hidden="true"/>
            {{ branch.id }}<b>{{ branch.length }} ms</b>
          </button>
          <div class="lane" aria-hidden="true">
            <i :class="branch.id===slow.id ? 'amber' : 'teal'" :style="{marginLeft:pc(branch.start,130),width:pc(branch.length,130)}"/>
          </div>
          <template v-if="expanded[branch.id]">
            <small class="child">↳ {{ branch.tool }} · {{ branch.result }} · {{ branch.duration }} ms</small>
            <div class="lane" aria-hidden="true">
              <i class="sub" :style="{marginLeft:pc(branch.offset,130),width:pc(branch.duration,130)}"/>
            </div>
          </template>
        </div>
        <div class="note" aria-live="polite">
          5 + max({{ paths[0].length }}, {{ paths[1].length }}) + 5 = {{ slow.length + 10 }} ms。
          {{ ['批次首尾各用 5 ms，两单同时开始。', 'A17 更早完成，但汇总仍需等待 T30。', '现在要等 A17，整批只缩短了 30 ms。'][optimization] }}
        </div>
      </div>
      <small>合成时间线。点击订单展开或收起子调用，橙色条表示最长分支。子调用耗时已计入父节点。</small>
    </template>

    <template v-else-if="mode === 'rollout'">
      <div>下一批 100 个合成请求中，发给新版策略的比例</div>
      <div class="buttons">
        <button v-for="n in [10,20,50,100]" :key="n" :disabled="alarm || (!share && bug)" :aria-pressed="share===n"
                @click="share=n; last=null">{{ n }}%</button>
      </div>
      <div class="panel" aria-live="polite">
        <div class="row">
          <strong :class="{danger:alarm}">{{ alarm ? '发现误判，暂停放量' : share ? '本轮检查通过' : '已回滚到 v1' }}</strong>
          <small>正确 {{ 100 - (alarm ? share / 10 : 0) }} / 100</small>
        </div>
        <div class="meter" aria-hidden="true">
          <i class="teal" :style="{width:100-share+'%'}"/><i class="ink" :style="{width:share+'%'}"/>
        </div>
        <div class="legend">
          <span><i class="teal"/>v1 · {{ 100-share }} 个</span>
          <span><i class="ink"/>v2 · {{ share }} 个</span>
        </div>
        <div v-if="alarm" class="note">新版把 {{ share/10 }} 笔 T30 超时误判为待复核。应保留 unknown，禁止继续放量。</div>
        <div v-else-if="last" class="note">
          回滚前 v2 接到 {{ last.share }} 个请求，误判 {{ last.errors }} 个。新请求全部回到旧版，已启动的任务保留原策略版本，需单独核查。
          {{ bug ? '清除故障后可重新验证。' : '' }}
        </div>
        <div v-else class="note">两个版本都把 T30 标记为状态未知。注入回归后，观察整体正确率能否反映新版的风险。</div>
      </div>
      <div class="buttons">
        <button :disabled="!share && !bug" :aria-pressed="bug" @click="bug=!bug">{{ bug ? '清除故障' : '注入 T30 回归' }}</button>
        <button class="primary" :disabled="!share" @click="rollback">回滚到 v1</button>
      </div>
      <small>离线灰度实验。每组 10 个样本固定含一笔 T30，任意一笔误判就触发告警。每次调节比例都重新计算一批请求。</small>
    </template>
  </section>
</template>

<style scoped>
.production-lab {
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
  overflow-wrap: anywhere;
  font-variant-numeric: tabular-nums;
}
.row, .header strong, .buttons, .production-lab button, .history div, .steps,
.steps span, .legend, .legend span, .axis {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 7px;
}
.row, .axis { justify-content: space-between; }
.header { flex-wrap: nowrap; }
.header strong { font-size: 16px; flex-wrap: nowrap; }
.header svg { color: var(--ink); flex: none; }
.production-lab button {
  justify-content: center;
  min-height: 38px;
  padding: 5px 11px;
  cursor: pointer;
  background: var(--vp-c-bg);
  color: var(--vp-c-text-1);
  border: 1px solid var(--line);
  border-radius: 9px;
  font: inherit;
  font-weight: 550;
  line-height: 1.5;
}
.production-lab .header button { flex: none; color: var(--vp-c-text-2); }
.buttons button { flex: 1 0 auto; }
.production-lab button[aria-pressed=true] {
  color: var(--ink);
  border-color: var(--ink);
  background: var(--vp-c-brand-soft);
}
.production-lab .primary { background: var(--vp-c-brand-3); border-color: transparent; color: white; }
.production-lab button:disabled { opacity: .55; cursor: default; }
.production-lab button[aria-pressed=true]:disabled { opacity: 1; }
.production-lab button:not(:disabled):hover { border-color: var(--ink); }
.production-lab :is(button,input):focus-visible { outline: 2px solid var(--ink); outline-offset: 2px; }
.production-lab small, .axis { display: block; font-size: 13px; color: var(--vp-c-text-2); }
.panel {
  background: var(--vp-c-bg);
  border: 1px solid var(--line);
  border-radius: 12px;
  padding: 14px;
}
.panel strong, .controls b, .timing b, .history .active { color: var(--ink); }
.panel strong { font-size: 15px; }
.note { margin-top: 12px; border-top: 1px solid var(--line); padding-top: 10px; }
.panel .tag {
  background: var(--vp-c-brand-soft);
  border-radius: 6px;
  padding: 3px 8px;
  font-size: 13px;
}
.history { margin-top: 8px; color: var(--vp-c-text-2); }
.history div { min-height: 30px; }
.history span {
  border-radius: 50%;
  width: 23px;
  text-align: center;
  font-size: 12px;
  line-height: 23px;
  background: var(--vp-c-bg-soft);
}
.history .active span { color: white; background: var(--vp-c-brand-3); }
.history b { font-size: 12px; font-family: var(--vp-font-family-mono); }
.steps { margin-top: 13px; color: var(--vp-c-text-2); }
.steps span {
  padding: 4px 9px;
  border-radius: 6px;
  background: var(--vp-c-brand-soft);
  color: var(--ink);
}
.steps .interrupted { background: var(--vp-c-warning-soft); }
.steps .interrupted, .panel .danger { color: var(--vp-c-warning-1); }
.controls { display: grid; grid-template-columns: repeat(2,minmax(0,1fr)); gap: 8px 26px; }
.timing input, .controls input {
  display: block;
  width: 100%;
  min-width: 0;
  height: 26px;
  margin: 0;
  accent-color: var(--ink);
  cursor: pointer;
}
.meter, .lane {
  display: flex;
  height: 13px;
  border-radius: 5px;
  overflow: hidden;
  margin: 10px 0;
  background: var(--line);
}
.meter > i { height: 100%; }
.legend { column-gap: 18px; }
.legend i { width: 10px; height: 10px; border-radius: 3px; background: var(--line); }
i.ink { background: var(--vp-c-brand-3); }
i.teal { background: #0c9e93; }
i.amber { background: #d78b31; }
i.sub { background: #8590ae; }
.formula { font-family: var(--vp-font-family-mono); font-size: 13px; }
.axis { display: grid; grid-template-columns: 1fr auto 1fr; margin-top: 10px; font-size: 12px; }
.axis span:last-child { text-align: right; }
.panel .branch {
  justify-content: flex-start;
  width: 100%;
  padding: 3px;
  margin-top: 4px;
  border-color: transparent;
}
.branch b { margin-left: auto; }
.lane { height: 10px; margin: 1px 0 5px; }
.lane i { border-radius: 4px; }
.child { padding: 4px 0; }
@media (max-width: 550px) {
  .production-lab { padding: 12px; gap: 12px; font-size: 13px; }
  .header strong { font-size: 15px; }
  .production-lab button { padding: 6px; gap: 4px; }
  .buttons, .steps { gap: 5px; }
  .panel { padding: 11px; }
  .panel strong { font-size: 14px; }
  .steps span { padding: 3px 5px; }
  .controls { grid-template-columns: minmax(0,1fr); gap: 4px; }
  .history div { gap: 5px; }
  .history b { font-size: 11px; }
  .legend { column-gap: 12px; }
}
</style>
