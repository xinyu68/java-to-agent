<script setup>
import { computed, ref } from 'vue'
import { ArrowRight, Check, ChevronLeft, ChevronRight, RotateCcw } from '@lucide/vue'

const props = defineProps({ mode: { type: String, required: true } })
const titles = {
  context: '上下文里还装得下什么？',
  skills: '按需加载技能',
  plan: '跟踪一次计划调整',
  modes: '谁来决定下一步？',
  fault: '故障发生后怎么办？',
}
const selected = ref(0)
const step = ref(0)
function choose(index) {
  selected.value = index
  step.value = 0
}

// 每组都能独立解释。本轮工具调用和回复同时保留，或一起替换为结构化摘要。
const budget = ref(1400)
const windowPlan = computed(() => {
  const fixed = 300
  const output = 320
  const choices = [[700, 500], [700, 120], [700, 0], [130, 0]]
  const fit = choices.find(([tools, history]) => fixed + tools + history + output <= budget.value)
  const [tools, history] = fit ?? choices.at(-1)
  const used = fixed + tools + history + output
  return {
    used, left: budget.value - used,
    parts: [
      ['规则与问题', fixed],
      [tools === 700 ? '工具原文' : '工具摘要', tools],
      [history === 500 ? '历史原文' : history ? '历史摘要' : '移除历史', history],
      ['预留回复', output],
    ],
    note: !fit ? '保留关键证据仍会超限。请缩短请求或增加预算。'
      : tools === 130 ? '摘要保留了 T30、发放查询、超时和请求编号。不能把超时概括为“未发放”。'
        : '本轮工具调用与回复完整保留，可以继续核对 T30 的超时记录。',
  }
})

const skills = [
  { key:'订单', name:'order-query', sample:'订单 A17 属于普通商品吗？', text:'只返回订单类型，不能据此判断支付状态。' },
  { key:'支付', aliases:['扣款'], name:'payment-check', sample:'查一下 A17 的支付状态', text:'核对支付状态，保留订单号，到账情况另查。' },
  { key:'退款', name:'refund-analysis', sample:'请帮我查退款进度', blocked:true },
  { key:'报告', name:'report-generator', sample:'把这批异常汇总成报告', text:'按订单分组，标出缺失证据，等待复核。' },
]
const prompts = [...skills, { key:'未匹配', sample:'怎么修改头像？' }]
const request = ref(skills[0].sample)
const loaded = ref(false)
const matches = computed(() => skills.filter(skill =>
  [skill.key, ...(skill.aliases ?? [])].some(word => request.value.includes(word))
))
const candidate = computed(() => matches.value.length === 1 ? matches.value[0] : null)
function changeRequest(text) {
  request.value = text
  loaded.value = false
}

const orders = ['A17', 'T30', 'P40']
const schedule = computed(() => {
  const order = orders[selected.value]
  const steps = [
    ['核验订单', '方案一', order + ' 归 Alice 所有，类型为' + (order === 'P40' ? '预售' : '普通') + '。下一步先核实扣款。'],
    ['读取支付', '方案一', '10:00 扣款成功。计划查发放，只有查空才需要查规则。'],
  ]
  if (order === 'T30') {
    steps.push(
      ['查询超时', '需要重规划', '发放查询没有结论。暂停规则检索，允许稍后再查一次发放记录。'],
      ['补查发放', '方案二', '只重试发放查询，保留已核实的订单和付款证据。补查依然超时。'],
      ['保留未知', '暂停调查', '重试次数已用尽。保存两次请求编号，等待后续核实，不申请建单。'],
    )
  } else {
    steps.push(
      ['发放查空', '方案一', '已收到明确的空记录。现在可以按订单类型检索有效规则。'],
      order === 'P40'
        ? ['预售条款', '命中 A2', '预售商品按约定发货日判断，不能套用普通商品的宽限期。']
        : ['普通条款', '命中 A1', '普通商品的宽限期是 15 分钟。10:20 已超过期限。'],
      order === 'P40'
        ? ['核实日期', '等待补充信息', '请补充商品页约定发货日，再判断是否逾期。']
        : ['等待复核', '暂停调查', '保留扣款、发放查空和 A1 条款，等待人工决定是否建单。'],
    )
  }
  return steps
})

const routes = [
  {
    name: 'Router', rule: '路由器按意图分发一次，由选中的流程完成调查。',
    steps: [
      ['用户', '路由器', '收到 P40 未到账问题，识别为到账调查。'],
      ['路由器', '交易专员', '转入预设的交易排查流程。路由器的工作到此结束。'],
      ['交易专员', '规则检索工具', 'P40 为预售，已付款，暂未查到发放记录。请求有效的预售条款。'],
      ['规则检索工具', '交易专员', '返回 A2。工具只提供证据，交易专员负责判断。'],
      ['交易专员', '用户', '请核对 P40 的约定发货日。'],
    ],
  },
  {
    name: 'Supervisor', rule: '主智能体决定委派顺序，收回结果后统一答复。',
    steps: [
      ['用户', '主智能体', '需要核实 P40 为什么还没到账。'],
      ['主智能体', '交易专员', '请查 P40 的订单类型、扣款与发放记录。'],
      ['交易专员', '主智能体', '仅交回核验结果。预售，已付款，发放查空。'],
      ['主智能体', '规则专员', '请核对预售商品适用的条款，无需查看支付流水。'],
      ['规则专员', '主智能体', '返回 A2 条款及适用条件。'],
      ['主智能体', '用户', '依据 A2，请核对 P40 的约定发货日。'],
    ],
  },
  {
    name: 'Handoff', rule: '转交会话职责后，新角色继续面向用户收集信息。',
    steps: [
      ['用户', '交易专员', '收到 P40 未到账咨询，确认是预售、已付款、发放查空。'],
      ['交易专员', '预售专员', '交接 P40 的核验结果和待查项。更新当前负责人，后续由预售专员接待。'],
      ['预售专员', '用户', '按 A2 核实约定发货日。你能提供商品页上的发货日期吗？'],
      ['用户', '预售专员', '补充商品页信息，继续本次会话。原交易专员无需再接手。'],
    ],
  },
]
const route = computed(() => routes[selected.value])
const frames = computed(() => props.mode === 'plan' ? schedule.value : route.value.steps)
const frame = computed(() => frames.value[step.value])

const failures = [
  {
    name:'查询超时', task:'T30 · 发放调查', move:'只补查发放',
    before:'支付已确认。发放查询超时，剩余 1 次补查机会。',
    after:'补查仍然超时。发放状态保持未知，已成功的步骤无需重跑。',
    result:'保留两次请求编号，停止自动重试。',
  },
  {
    name:'证据冲突', task:'A17 · 注入矛盾证据', move:'核对证据',
    before:'同一快照中，交易专员报告查空，另一份摘要却说已发放。',
    after:'两份材料相互矛盾，缺少可核实的发放凭证。隔离争议记录，暂停汇总。',
    result:'请人工核实原始记录，禁止按多数意见自动建单。',
  },
  {
    name:'重复审批', task:'A17 · 已复核通过', move:'再次提交审批',
    before:'首次审批通过，模拟工单已写入。客户端没有收到确认，准备重发。',
    after:'同一个审批请求再次到达。按同一业务键查到已有工单，拒绝重复写入。',
    result:'工单数仍为 1，保留原工单编号。',
  },
  {
    name:'预算耗尽', task:'A17 · 最多 3 次工具调用', move:'尝试检索规则',
    before:'订单、支付和发放用完了 3 次调用。已经确认查空，还缺有效条款。',
    after:'调用前检查预算，第 4 次请求未发出。没有条款依据，不能判定已超期。',
    result:'保存已有证据，等待补充预算或人工核实。',
  },
]
const failure = computed(() => failures[selected.value])
function reset() {
  choose(0)
  budget.value = 1400
  changeRequest(skills[0].sample)
}
</script>

<template>
  <section class="multi-lab" :data-mode="mode" :aria-label="titles[mode]">
    <div class="row heading">
      <strong>{{ titles[mode] }}</strong>
      <button @click="reset"><RotateCcw :size="14" aria-hidden="true"/>重置</button>
    </div>

    <template v-if="mode==='context'">
      <label>
        <span class="row"><span>总预算（含回复）</span><b>{{ budget }} token</b></span>
        <input type="range" min="400" max="2000" step="10" v-model.number="budget"
               aria-label="总预算" :aria-valuetext="budget + ' token'">
      </label>
      <div class="options">
        <button v-for="size in [700,800,1400,1500,1900]" :key="size" :aria-pressed="budget===size" @click="budget=size">{{ size }}</button>
      </div>
      <div class="panel" aria-live="polite" :class="{warning:windowPlan.left<0}">
        <div class="row">
          <strong>{{ windowPlan.left < 0 ? '停止发送' : '可以发送' }}</strong>
          <span>{{ windowPlan.left < 0 ? '超出' : '余量' }} {{ Math.abs(windowPlan.left) }} token</span>
        </div>
        <div class="allocation" aria-hidden="true">
          <span v-for="([label,value],i) in windowPlan.parts" :key="i" :class="'part'+i"
                :style="{width: 100 * value / Math.max(windowPlan.used, budget) + '%'}"></span>
        </div>
        <div class="legend">
          <div v-for="([label,value],i) in windowPlan.parts" :key="i">
            <i :class="'part'+i" aria-hidden="true"/>{{ label }} <b>{{ value }}</b>
          </div>
        </div>
        <div class="outcome">合计 {{ windowPlan.used }} token。{{ windowPlan.note }}</div>
      </div>
      <small>长度为离线估算。预算从 1900 降到 700 时，优先保留当前证据，余下空间才留给历史记录。</small>
    </template>

    <template v-else-if="mode==='skills'">
      <div class="options">
        <button v-for="item in prompts" :key="item.key" :aria-pressed="request===item.sample"
                @click="changeRequest(item.sample)">{{ item.key }}</button>
      </div>
      <label>需求描述，例如“查询支付并生成报告”
        <input type="text" :value="request" @input="changeRequest($event.target.value)"
               maxlength="64" autocomplete="off" placeholder="输入虚构需求" aria-label="技能匹配需求">
      </label>
      <div class="panel">
        <div class="row">
          <strong>读取技能目录</strong>
          <small>命中 {{ matches.length }} / {{ skills.length }}</small>
        </div>
        <div class="skill-tags">
          <span v-for="skill in skills" :key="skill.name" :class="{active:matches.includes(skill)}">
            <Check v-if="matches.includes(skill)" :size="14" aria-hidden="true"/>{{ skill.name }}
          </span>
        </div>
        <button class="advance" :disabled="!candidate || candidate.blocked || loaded" @click="loaded=true">加载正文</button>
        <div aria-live="polite">
          <div v-if="!matches.length" class="outcome">未匹配，暂不加载。请补充希望查询的业务类型。</div>
          <div v-else-if="!candidate" class="outcome">匹配到多项技能，请明确一个任务。暂不加载正文。</div>
          <div v-else-if="candidate.blocked" class="outcome warning">
            <b>工具无权访问。</b>当前身份缺少退款查询权限，停止加载正文。
          </div>
          <div v-else-if="loaded" class="outcome">
            <strong>{{ candidate.name }} · SKILL.md</strong>
            {{ candidate.text }}
          </div>
          <div v-else class="outcome">只读取名称和描述。权限检查通过，当前加载正文 0 份。</div>
        </div>
      </div>
      <small>只在浏览器本地按关键词匹配。权限检查使用课堂允许列表，加载正文不会发起实际调用。</small>
    </template>

    <template v-else-if="mode==='plan' || mode==='modes'">
      <div class="options">
        <button v-for="(name,i) in mode==='plan' ? orders : routes.map(r=>r.name)" :key="name"
                :aria-pressed="selected===i" @click="choose(i)">{{ name }}</button>
      </div>
      <div v-if="mode==='plan'">Alice 在 10:20 查询 {{ orders[selected] }}。先查订单与扣款，再根据发放结果决定是否读取规则。</div>
      <div v-else>同一笔预售订单 P40。{{ route.rule }}</div>
      <div class="panel">
        <div class="phase-line">
          <button v-for="(item,i) in frames" :key="i" :aria-pressed="step===i" :class="{past:i<step}"
                  :aria-label="'第 '+(i+1)+' 步，'+item[0]" @click="step=i">{{ i+1 }}</button>
        </div>
        <div class="outcome" aria-live="polite">
          <small>步骤 {{ step+1 }} / {{ frames.length }}</small>
          <strong v-if="mode==='plan'">{{ frame[0] }} · {{ frame[1] }}</strong>
          <strong v-else class="path">{{ frame[0] }}<ArrowRight :size="16" aria-label="发送给"/>{{ frame[1] }}</strong>
          <div>{{ frame[2] }}</div>
        </div>
      </div>
      <div class="row">
        <button :disabled="step===0" @click="step--"><ChevronLeft :size="15" aria-hidden="true"/>上一步</button>
        <button class="advance" :disabled="step===frames.length-1" @click="step++">下一步<ChevronRight :size="15" aria-hidden="true"/></button>
      </div>
      <small v-if="mode==='plan'">离线模拟。对照 A17 和 T30 的第 3 步，观察哪个分支需要修改计划。</small>
      <small v-else>离线模拟。切换协作模式，比较谁获得了支付细节，谁在与用户对话。</small>
    </template>

    <template v-else-if="mode==='fault'">
      <div class="options faults">
        <button v-for="(item,i) in failures" :key="item.name" :aria-pressed="selected===i" @click="choose(i)">
          {{ item.name }}
        </button>
      </div>
      <div class="panel">
        <strong>{{ failure.task }}</strong>
        <div>{{ failure.before }}</div>
        <button class="advance" @click="step++">{{ failure.move }}</button>
        <div aria-live="polite">
          <div v-if="step" class="outcome">
            <strong>第 {{ step }} 次尝试 · {{ selected===2 ? '工单数 1' : '工单数 0' }}</strong>
            <div>{{ step > 1 && selected !== 2 ? '任务已经暂停，重复点击不会再次调用工具。' : failure.after }}</div>
            <div>{{ failure.result }}</div>
          </div>
        </div>
      </div>
      <small>离线故障注入。可以重复点击验证停止条件和幂等性，所有状态仅保留在当前实验中。</small>
    </template>
  </section>
</template>

<style scoped>
.multi-lab {
  --lab-ink: var(--vp-c-brand-1);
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
.row, .multi-lab button, .options, .skill-tags, .skill-tags span, .path, .legend div, .phase-line {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 7px;
}
.row { justify-content: space-between; }
.heading { flex-wrap: nowrap; }
.heading strong { font-size: 16px; }
.multi-lab button {
  justify-content: center;
  min-height: 38px;
  background: var(--vp-c-bg);
  color: var(--vp-c-text-1);
  border: 1px solid var(--line);
  border-radius: 9px;
  font: inherit;
  font-weight: 550;
  padding: 5px 11px;
  cursor: pointer;
}
.multi-lab .heading button { flex: none; color: var(--vp-c-text-2); }
.multi-lab button:disabled { cursor: default; opacity: .55; }
.options button { flex: 1 0 auto; }
.multi-lab button[aria-pressed=true], .skill-tags .active {
  background: var(--vp-c-brand-soft);
  color: var(--lab-ink);
  border-color: var(--lab-ink);
}
.multi-lab .advance { background: var(--vp-c-brand-3); color: white; border-color: transparent; }
.panel .advance { margin-top: 12px; }
.multi-lab button:not(:disabled):hover { border-color: var(--lab-ink); }
.multi-lab :is(button,input):focus-visible { outline: 2px solid var(--lab-ink); outline-offset: 2px; }
.multi-lab small { display: block; color: var(--vp-c-text-2); font-size: 13px; }
.panel {
  border-radius: 12px;
  border: 1px solid var(--line);
  background: var(--vp-c-bg);
  padding: 14px;
}
.panel strong { display: block; color: var(--lab-ink); font-size: 15px; margin-bottom: 4px; }
.outcome { border-top: 1px solid var(--line); padding-top: 10px; margin-top: 12px; }
.warning :is(strong, b) { color: var(--vp-c-warning-1); }
.multi-lab input { display: block; min-width: 0; width: 100%; margin-top: 6px; color: inherit; }
.multi-lab input[type=range] { accent-color: var(--lab-ink); cursor: pointer; height: 26px; }
.multi-lab input[type=text] {
  font-size: 16px;
  padding: 7px 10px;
  border-radius: 9px;
  border: 1px solid var(--line);
  background: var(--vp-c-bg);
}
.allocation {
  display: flex;
  height: 13px;
  border-radius: 5px;
  overflow: hidden;
  margin: 10px 0 14px;
  background: var(--line);
}
.part0 { background: var(--vp-c-brand-3); }
.part1 { background: #0c9e93; }
.part2 { background: #d78b31; }
.part3 { background: #8590ae; }
.legend { display: grid; grid-template-columns: repeat(2, minmax(0,1fr)); gap: 5px 24px; }
.legend i { width: 10px; height: 10px; border-radius: 3px; }
.legend b { margin-left: auto; }
.skill-tags { margin-top: 8px; }
.skill-tags span {
  font-family: var(--vp-font-family-mono);
  font-size: 13px;
  padding: 4px 8px;
  border: 1px solid var(--line);
  border-radius: 6px;
  color: var(--vp-c-text-2);
}
.panel .path { display: flex; margin-top: 4px; }
.phase-line {
  flex-wrap: nowrap;
  justify-content: space-between;
  position: relative;
  isolation: isolate;
}
.phase-line::before {
  position: absolute;
  inset: calc(50% - 1px) 8px auto;
  z-index: -1;
  content: '';
  height: 2px;
  background: var(--line);
}
.phase-line button { border-radius: 50%; width: 38px; padding: 0; }
.phase-line .past { background: var(--vp-c-brand-soft); }
.phase-line button[aria-pressed=true] { background: var(--vp-c-brand-3); color: white; }
@media (max-width: 550px) {
  .multi-lab { gap: 12px; padding: 12px; font-size: 13px; }
  .multi-lab button { padding: 6px; gap: 4px; }
  .panel { padding: 11px; }
  .options, .phase-line { gap: 5px; }
  .faults { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); }
  .legend { grid-template-columns: minmax(0, 1fr); gap: 2px; }
  .phase-line button { width: 32px; min-height: 32px; padding: 0; }
}
</style>
