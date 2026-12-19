<script setup>
import { computed, onUnmounted, ref } from 'vue'
import {
  ArrowLeftRight, Cable, Check, ChevronLeft, ChevronRight, CircleAlert, CircleCheck,
  Copy, Globe, Monitor, Pause, Play, RotateCcw, Server, SquareTerminal,
} from '@lucide/vue'
import wire from './mcp-wire.json'

const props = defineProps({ mode: { type: String, required: true } })
const titles = {
  architecture: '一笔订单，谁负责哪一步？',
  protocol: '跟踪一轮 JSON-RPC 通信',
  schema: '检查工具参数',
  transport: '同一查询，两种传输',
  fault: '查询失败后如何决策？',
}
const roles = [
  { name: 'Host', icon: Monitor, action: '决定允许的动作',
    input: '用户想查 A17 是否到账',
    job: '宿主应用管理用户授权和可用工具，决定是否允许这次只读查询。一个宿主可为不同服务创建各自的客户端。',
    output: '允许查询发放，禁止直接建单' },
  { name: 'Client', icon: Cable, action: '组织协议消息',
    input: '已获准查询 A17 的发放记录',
    job: '客户端先从工具列表确认参数，再发送 tools/call。收到响应后，用请求编号匹配调用，把工具结果交回宿主。',
    output: 'query_delivery · order_id = A17' },
  { name: 'Server', icon: Server, action: '验证并查询',
    input: '收到 query_delivery 的请求',
    job: '服务端校验参数，并用可信身份检查订单归属。这里查询成功，但发放记录为空。业务系统仍需结合支付时间与规则判断下一步。',
    output: 'empty · 成功查空，返回客户端' },
]
const hints = {
  'server/discover': ['客户端可选用这一步了解服务支持的版本与能力。', '检查服务信息和支持的版本。发现能力还没有读取订单。'],
  'tools/list': ['列出可用工具，先不传订单号。', '找到 query_delivery 的 inputSchema，核对参数名和格式。'],
  'tools/call': ['在 params 中指定工具名，在 arguments 中传入订单号。', '核对响应编号和返回内容。empty 表示查询成功但没有发放记录。'],
}
const position = ref(0)
const inbound = computed(() => position.value % 2 === 1)
const pair = computed(() => wire[Math.floor(position.value / 2)])
const deliveryTool = wire.find(item => item.method === 'tools/list').response.result.tools
  .find(tool => tool.name === 'query_delivery')
const orderPattern = new RegExp(deliveryTool.inputSchema.properties.order_id.pattern)
const isolateTool = ref(false)
const message = computed(() => inbound.value ? pair.value.response : pair.value.request)
const json = computed(() => JSON.stringify(isolateTool.value ? deliveryTool : message.value, null, 2))
const lastFrame = wire.length * 2 - 1
const playing = ref(false)
const copyLabel = ref('复制')
let timer
function pause() {
  clearInterval(timer)
  playing.value = false
}
function setFrame(step) {
  position.value = step
  isolateTool.value = false
  copyLabel.value = '复制'
}
function go(step) {
  pause()
  setFrame(step)
}
function toggleTool() {
  pause()
  isolateTool.value = !isolateTool.value
  copyLabel.value = '复制'
}
function autoplay() {
  if (playing.value) return pause()
  if (position.value === lastFrame) go(0)
  playing.value = true
  timer = setInterval(() => {
    setFrame(position.value + 1)
    if (position.value === lastFrame) pause()
  }, 3500)
}
async function copyFrame() {
  pause()
  const frame = position.value
  try {
    await navigator.clipboard.writeText(json.value)
    if (position.value === frame) copyLabel.value = '已复制'
  } catch {
    if (position.value === frame) copyLabel.value = '请手动复制'
  }
}
onUnmounted(pause)

const samples = [
  ['合规', '{ "order_id": "A17" }'],
  ['缺字段', '{}'],
  ['类型错误', '{ "order_id": 17 }'],
  ['格式错误', '{ "order_id": "a17" }'],
  ['额外字段', '{ "order_id": "A17", "owner": "bob" }'],
]
const raw = ref(samples[0][1])
const issue = computed(() => {
  let args
  try {
    args = JSON.parse(raw.value)
  } catch {
    return 'JSON 语法错误，请检查双引号、逗号和括号。'
  }
  if (!args || typeof args !== 'object' || Array.isArray(args)) return 'arguments 必须是 JSON 对象。'
  if (!Object.hasOwn(args, 'order_id')) return '缺少必填字段 order_id。'
  if (typeof args.order_id !== 'string') return 'order_id 必须是字符串。'
  if (!orderPattern.test(args.order_id)) return '请使用一位大写英文字母和两位数字，如 A17。'
  if (Object.keys(args).length > 1) return '拒绝额外字段。只保留 order_id，身份由服务端核实。'
  return ''
})

const phases = [
  { title: '启动', stdio: ['子进程', '客户端启动服务进程，建立标准输入和输出管道。'],
    http: ['独立服务', '服务独立监听端口，客户端连接已知的 MCP 地址。'] },
  { title: '请求', stdio: ['stdin', '客户端将一条 JSON-RPC 请求写成一行，末尾换行。'],
    http: ['POST /mcp', '本次工具调用的请求头包含 Mcp-Method（tools/call）和 Mcp-Name（query_delivery）。'] },
  { title: '响应', stdio: ['stdout', '服务端按行输出协议消息，普通日志写入 stderr，避免干扰解析。'],
    http: ['JSON 或 SSE', '服务端可返回单个 JSON 对象或 SSE 响应流。客户端要能读取两者。'] },
  { title: '中断', stdio: ['notifications/cancelled', '若通道仍可用，客户端可发送取消通知并带上原请求编号。'],
    http: ['关闭响应流', '关闭本次 SSE 响应流即表示取消。只读查询需要重发时使用新的请求编号。'] },
]
const channels = [
  { id: 'stdio', label: 'stdio', icon: SquareTerminal },
  { id: 'http', label: 'Streamable HTTP', icon: Globe },
]

const late = ref(false)
const cases = [
  { name: '空记录', id: 'A17', layer: '发放系统', value: 'empty', detail: '查询成功，暂无发放记录。' },
  { name: '已发放', id: 'D20', layer: '发放系统', value: 'sent', detail: '已查到发放记录。', next: '返回发放事实，结束排查。' },
  { name: '业务超时', id: 'T30', layer: '发放系统', value: 'timeout', detail: '工具已返回下游超时，发放状态未知。', next: '保留业务请求编号，按预算稍后重查。' },
  { name: '传输中断', id: 'A17', layer: '通信链路', value: '未收到完整响应', detail: '客户端没拿到结果，服务端执行进度未知。', next: '确认服务可用，再用新请求编号重试只读查询。' },
  { name: '权限拒绝', id: 'A17', layer: '业务授权', value: '不可访问', detail: '当前身份无权读取，不能推断订单存在与否。', next: '停止查询，核验身份与权限。' },
  { name: '参数错误', id: 'a17', layer: '输入校验', value: '格式错误', detail: '订单号首字母小写，查询未开始。', next: '请用户核对订单号，修正参数后再查询。' },
]
const current = computed(() => cases[position.value])
const nextAction = computed(() => current.value.next || (late.value
  ? '已超过 A1 规定的 15 分钟宽限期，提交人工复核。'
  : '仍在 A1 规定的宽限期内，建议 10:15 后复查。'))
function reset() {
  go(0)
  raw.value = samples[0][1]
  late.value = false
}
</script>

<template>
  <section class="mcp-lab" :data-mode="mode" :aria-label="titles[mode]">
    <div class="row heading">
      <strong>{{ titles[mode] }}</strong>
      <button @click="reset"><RotateCcw :size="14" />重置</button>
    </div>

    <template v-if="mode==='architecture'">
      <div class="map">
        <template v-for="(role,i) in roles" :key="role.name">
          <ArrowLeftRight v-if="i" :size="16" aria-hidden="true" />
          <button :aria-pressed="position===i" @click="go(i)">
            <component :is="role.icon" :size="22" />{{role.name}}
          </button>
        </template>
      </div>
      <div class="result" aria-live="polite">
        <small>{{ roles[position].input }}</small>
        <strong>{{ roles[position].name }} · {{ roles[position].action }}</strong>
        <div>{{ roles[position].job }}</div>
        <div class="outcome">{{ roles[position].output }}</div>
      </div>
      <small>选择角色查看它收到的信息与输出。Client 是 Host 管理的组件。</small>
    </template>

    <template v-else-if="mode==='protocol'">
      <div class="switches">
        <button v-for="(item,i) in wire" :key="item.method" :aria-pressed="item===pair" @click="go(i*2)">
          {{ ['发现能力','列出工具','查询发放'][i] }}
        </button>
      </div>
      <div class="row controls">
        <button :disabled="position===0" @click="go(position-1)"><ChevronLeft :size="15"/>上一步</button>
        <button class="play" @click="autoplay">
          <component :is="playing ? Pause : Play" :size="14" />{{ playing ? '暂停' : '自动播放' }}
        </button>
        <button :disabled="position===lastFrame" @click="go(position+1)">下一步<ChevronRight :size="15"/></button>
      </div>
      <div class="result" aria-live="polite">
        <small>{{ position+1 }} / {{ lastFrame+1 }} · {{ inbound ? '响应　Server → Client' : '请求　Client → Server' }}</small>
        <strong>{{ pair.method }}　#{{ message.id }}</strong>
        {{ hints[pair.method][inbound ? 1 : 0] }}
        <button v-if="inbound && pair.method==='tools/list'" class="isolate" :aria-pressed="isolateTool" @click="toggleTool">
          {{isolateTool ? '显示完整响应' : '只看 query_delivery'}}
        </button>
      </div>
      <div class="wire">
        <div class="row bar">
          <span>{{isolateTool ? '工具片段' : 'JSON-RPC 2.0'}}</span>
          <button @click="copyFrame"><component :is="copyLabel==='已复制' ? Check : Copy" :size="15" />{{copyLabel}}</button>
        </div>
        <pre :key="isolateTool ? 'tool' : position" tabindex="0" aria-label="当前 JSON 内容" @focus="pause">{{ json }}</pre>
      </div>
      <small>真实通信记录脱敏回放，已缩进排版。查看长消息时可以暂停。</small>
    </template>

    <template v-else-if="mode==='schema'">
      <div>编辑 query_delivery 的 arguments。只允许一个必填字符串 order_id，格式为一位大写英文字母加两位数字。</div>
      <div class="switches">
        <button v-for="[name,value] in samples" :key="name" :aria-pressed="raw===value" @click="raw=value">{{ name }}</button>
      </div>
      <textarea v-model="raw" aria-label="工具参数 JSON" :aria-invalid="!!issue" maxlength="512" rows="3" spellcheck="false" autocomplete="off" autocapitalize="off"></textarea>
      <div class="result" :class="{warning:issue}" aria-live="polite">
        <strong><component :is="issue ? CircleAlert : CircleCheck" :size="17" />{{ issue ? '参数未通过' : '校验通过' }}</strong>
        {{ issue || '参数符合格式。订单是否可见、是否已发放，仍要由服务端查询。' }}
      </div>
      <small>浏览器只模拟这组 Schema 约束。请使用虚构订单，输入不会发送给服务器。</small>
    </template>

    <template v-else-if="mode==='transport'">
      <div class="switches">
        <button v-for="(stage,i) in phases" :key="stage.title" :aria-pressed="position===i" @click="go(i)">{{stage.title}}</button>
      </div>
      <div class="lanes" aria-live="polite">
        <div v-for="channel in channels" :key="channel.id" class="result">
          <small><component :is="channel.icon" :size="15"/>{{channel.label}}</small>
          <strong>{{phases[position][channel.id][0]}}</strong>
          <div>{{phases[position][channel.id][1]}}</div>
        </div>
      </div>
      <small>按 2026-07-28 规范模拟 A17 查询。切换阶段查看同一动作在两个通道中的差异。</small>
    </template>

    <template v-else-if="mode==='fault'">
      <div class="row">
        <span>用户称普通订单于 10:00 扣款</span>
        <div class="switches">
          <button :aria-pressed="!late" @click="late=false">10:05</button>
          <button :aria-pressed="late" @click="late=true">10:20</button>
        </div>
      </div>
      <div class="switches outcomes">
        <button v-for="(item,i) in cases" :key="item.name" :aria-pressed="position===i" @click="go(i)">{{item.name}}</button>
      </div>
      <div class="result" :class="{warning:position>1}" aria-live="polite">
        <small>订单 {{current.id}} · {{late ? '10:20' : '10:05'}} · {{current.layer}}</small>
        <strong>{{current.value}}</strong>
        <div>{{current.detail}}</div>
        <div class="outcome">{{nextAction}}</div>
      </div>
      <small>合成场景模拟。只有成功查空才比较宽限期，所有分支均不会自动建单。</small>
    </template>
  </section>
</template>

<style scoped>
.mcp-lab {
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
}
.row, .switches, .mcp-lab button, .result small, .result strong {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 7px;
}
.row { justify-content: space-between; }
.heading { flex-wrap: nowrap; }
.heading strong { font-size: 16px; }
.heading button { flex: none; color: var(--vp-c-text-2); }
.mcp-lab button {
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
.mcp-lab button:disabled { cursor: default; opacity: .5; }
.mcp-lab button[aria-pressed=true] {
  background: var(--vp-c-brand-soft);
  color: var(--ink);
  border-color: var(--ink);
}
.mcp-lab button:not(:disabled):hover { border-color: var(--ink); }
.mcp-lab :is(button,textarea,pre):focus-visible { outline: 2px solid var(--ink); outline-offset: 2px; }
.mcp-lab small { color: var(--vp-c-text-2); font-size: 13px; }
.switches button { flex: 1 0 auto; }
.map { display: grid; grid-template-columns: 1fr auto 1fr auto 1fr; gap: 9px; align-items: center; }
.map button { flex-direction: column; padding: 13px 2px; }
.map > svg { color: var(--vp-c-text-2); }
.result {
  border-radius: 12px;
  border: 1px solid var(--line);
  background: var(--vp-c-bg);
  padding: 14px;
}
.result strong { color: var(--ink); margin-bottom: 4px; font-size: 15px; }
.result small { margin-bottom: 4px; }
.result .isolate { margin-top: 10px; font-size: 13px; }
.outcome { border-top: 1px solid var(--line); padding-top: 9px; margin-top: 9px; font-weight: 550; }
.mcp-lab .play { background: var(--vp-c-brand-3); color: white; min-width: 107px; border-color: transparent; }
.wire, .mcp-lab textarea {
  background: #1e1e2e;
  color: #cdd6f4;
  border-radius: 12px;
  font: 13px/1.7 var(--vp-font-family-mono);
}
.bar {
  background: #2b2c40;
  border-radius: 12px 12px 0 0;
  padding: 5px 7px 5px 16px;
}
.bar::before {
  content: '';
  width: 10px;
  height: 10px;
  margin-right: 34px;
  border-radius: 50%;
  background: #ff5f57;
  box-shadow: 17px 0 #febc2e, 34px 0 #28c840;
}
.bar button { background: transparent; color: inherit; border-color: transparent; padding: 3px 5px; min-height: 34px; }
.wire pre {
  margin: 0;
  padding: 14px 16px;
  font: inherit;
  color: inherit;
  max-height: 285px;
  overflow: auto;
  white-space: pre;
}
.wire :is(pre,button):focus-visible { outline-color: #b1a6ff; outline-offset: -2px; }
.mcp-lab textarea { resize: vertical; min-height: 74px; padding: 13px; width: 100%; }
.lanes { display: grid; grid-template-columns: repeat(2,minmax(0,1fr)); gap: 10px; }
.lanes small { font-weight: 650; }
.outcomes { display: grid; grid-template-columns: repeat(3,minmax(0,1fr)); }
.warning strong { color: var(--vp-c-warning-1); }
@media(max-width: 550px) {
  .mcp-lab { padding: 12px; font-size: 13px; gap: 12px; }
  .mcp-lab button { padding: 6px; gap: 3px; }
  .mcp-lab .play { min-width: 92px; }
  .map { gap: 4px; }
  .map button { padding: 10px 2px; }
  .switches, .controls { gap: 5px; }
  .result { padding: 11px; }
  .lanes { grid-template-columns: minmax(0, 1fr); }
  .wire pre { max-height: 215px; padding: 11px; }
}
</style>
