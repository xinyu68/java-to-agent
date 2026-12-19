<script setup>
import { computed, reactive } from 'vue'
import { ArrowRight, BookOpen, Bug, FileDiff, GitBranch, Layers, ListChecks, RotateCcw, Search, Workflow } from '@lucide/vue'

defineProps({ mode: { type: String, required: true } })
const labs = {
  loop: ['从需求到回归测试', Workflow],
  context: ['给本次修改挑选上下文', Layers],
  rules: ['从工作目录推断项目指令', BookOpen],
  requirements: ['把“我的记录”问清楚', ListChecks],
  diff: ['审查一份分页补丁', FileDiff],
  tests: ['找出测试覆盖的盲区', Bug],
  incident: ['调查 J1 的两张工单', Search],
  parallel: ['分配任务与估算并行开销', GitBranch],
}
const defaults = () => ({
  mixed: true, step: 0,
  budget: 1200, sources: [0, 1],
  directory: 'api', global: true, override: false,
  questions: [], marked: [], checked: false,
  cases: [0], opened: 1, diagnosis: -1,
  concurrent: true, assignments: [0, 1, 1, 2],
})
const s = reactive(defaults())
function reset() {
  Object.assign(s, defaults())
}

// 记录按教学输入顺序存放。正确查询在排序时用 id 打破同一时刻的平局。
const rows = [
  { id: '04', owner: 'B', created: 300 },
  { id: '02', owner: 'A', created: 200 },
  { id: '03', owner: 'A', created: 200 },
  { id: '01', owner: 'A', created: 100 },
]
const cases = [
  ['单用户、不同时刻', ['03', '01'], null, '03 01'],
  ['混合身份，Bob 的记录最新', ['04', '03', '01'], null, '03 01'],
  ['时间相同，先插入 02', ['02', '03', '01'], null, '03 02'],
  ['上一页末条为 02，再取下一页', ['03', '02', '01'], '02', '01'],
]
const bugs = ['遗漏身份条件', '先取两条再过滤', '遗漏排序次键', '重复包含游标行']
function query(ids, cursor, bug) {
  const visible = r => r.owner === 'A'
  let selected = ids.map(id => rows.find(r => r.id === id))
  if (bug !== 0 && bug !== 1) selected = selected.filter(visible)
  selected.sort((a, b) => b.created - a.created || (bug === 2 ? 0 : Number(b.id) - Number(a.id)))
  if (cursor) selected = selected.slice(selected.findIndex(r => r.id === cursor) + (bug === 3 ? 0 : 1))
  const page = selected.slice(0, 2)
  return (bug === 1 ? page.filter(visible) : page).map(r => r.id).join(' ') || '空页'
}
const failures = computed(() => bugs.map((label, i) => {
  for (const n of s.cases) {
    const [, ids, cursor, target] = cases[n]
    const actual = query(ids, cursor, i)
    if (actual !== target) return { label, detail: '样本 ' + (n + 1) + ' 期望 ' + target + '，实得 ' + actual }
  }
  return { label, detail: '' }
}))

const cycle = computed(() => {
  const ids = s.mixed ? ['04', '03', '02', '01'] : ['03', '02', '01']
  const wrong = query(ids, null, 1)
  const ok = query(ids, null, -1)
  return [
    ['读取任务', '为当前用户增加调查记录列表，每页 2 条。', '先约定 Alice 的第一页应该得到 03、02。'],
    ['搜索仓库', 'GET /tasks/{uid} → store.get(user, uid)', '已有单条查询按用户限定。新增列表也要在数据库查询中限定用户。'],
    ['生成候选补丁', 'page = newest(rows)[:2]\nreturn visible_to_alice(page)', '这里的 newest 已按创建时间、编号倒序。检查切片与过滤的顺序。'],
    ['执行用例', '期望 03 02  ·  实得 ' + wrong, s.mixed
      ? '失败。Bob 的 04 抢占了名额，02 被挤到下一页。'
      : '通过。这批数据只有 Alice 的记录，没有验证用户隔离。'],
    ...s.mixed ? [
      ['收窄修复范围', 'return newest(visible_to_alice(rows))[:2]', '在数据库中先约束 owner，再排序取页。不要通过改预期来消除测试失败。'],
      ['重跑并交接', '期望 03 02  ·  实得 ' + ok, '混合身份样本已通过。提交前还要检查同时间排序、下一页游标和字段白名单。'],
    ] : [
      ['请求人工复核', '当前样本无法区分补丁与正确实现', '保留原来的业务预期，切到混合身份重跑。一次绿灯不代表这个改动可以合并。'],
    ],
  ]
})

const sources = [
  ['任务路由与认证', 280, '谁能查'],
  ['任务表与原有查询', 340, '查哪些行'],
  ['响应 DTO 与前端约定', 210, '返回哪些字段'],
  ['边界测试与样本', 320, '怎样判断结果'],
  ['全量历史日志', 1150, '无关'],
  ['模型提示词与定价表', 490, '无关'],
]
const tokens = computed(() => s.sources.reduce((n, i) => n + sources[i][1], 0))
const gaps = computed(() => sources.slice(0, 4).filter((_, i) => !s.sources.includes(i)).map(x => x[2]))

const directories = [['.', '仓库根'], ['api', 'api/'], ['business', 'business/']]
const layers = computed(() => {
  const active = []
  if (s.global) active.push(['全局 AGENTS.md', '答复使用中文。'])
  active.push(['仓库 AGENTS.md', '提交前检查变更。验证范围为全部模块。'])
  if (s.directory !== '.') {
    const target = s.directory === 'api' ? 'Python 接口' : 'Java 业务'
    active.push(s.override
      ? [s.directory + '/AGENTS.override.md', '仅运行' + target + '契约测试。']
      : [s.directory + '/AGENTS.md', '验证范围收窄到' + target + '模块。'])
  }
  return active
})

const questions = [
  ['身份由谁确定？', '以请求的课堂身份为准。Alice 不能通过参数指定 Bob。'],
  ['同一秒创建的两条记录怎么排？', '按 created、id 双降序，03 在 02 之前。'],
  ['要不要顺便改造模型路由？', '范围外。这里查询已有记录，不调用模型。'],
  ['翻到第二页前新增记录怎么办？', '按上一页末条记录继续向后取。新插入的更近记录不挤占下一页。'],
  ['每页上限与无效游标怎么处理？', '默认 2 条，范围 1 到 50。不可用游标返回 422。'],
  ['列表是否带回全部证据？', '每条只展示 task_id、created 和 status，另有下一页游标。'],
]
const questionsMissing = computed(() => questions.filter((_, i) => i !== 2 && !s.questions.includes(i)))

const hunk = [
  ['−', 'return query_for(owner, limit)'],
  ['+', 'ordered = sort_desc(rows, "created")'],
  ['+', 'page = ordered[:limit]'],
  ['+', 'mine = [r for r in page if r.owner == owner]'],
  ['+', 'return [summary(r) for r in mine]'],
]
const sortFound = computed(() => s.marked.includes(1))
const ownerFound = computed(() => s.marked.includes(2) || s.marked.includes(3))

const clues = [
  ['10:20:00', '客服报告', 'J1 的 A17 在页面上显示 T-1002。A18 显示 T-1001。'],
  ['10:20:01', 'Java 工单表', 'A17 → T-1001，A18 → T-1002。每单只有一行。'],
  ['10:20:02', '旧接口回包', 'receipts = [T-1002, T-1001]，只剩票号，没有订单号。'],
  ['10:20:03', '展示层关联', 'orders = [A17, A18]，逐项 zip(orders, receipts)，第一对就是 A17 与 T-1002。'],
]
const diagnoses = [
  ['数据库重复建单', '工单表每单只有一行。重试次数与票号归属是两种问题。'],
  ['把两组列表按位置配对', '旧回包已经丢失归属。改为返回 order_id、ticket_id 对，并与可信工单记录核对。只把两组列表各自排序仍然无法证明归属。'],
  ['少返回了一张票', '回包数量确实为 2。即使数量和唯一性都正确，仍然可能关联错单。'],
]
const agents = ['甲', '乙', '丙']
const jobs = [
  ['增加列表路由', 'api.py', 5, 900],
  ['调整参数校验', 'api.py', 3, 500],
  ['实现分页查询', 'store.py', 4, 800],
  ['写独立契约测试', 'test_api.py', 4, 650],
]
const loads = computed(() => agents.map((_, n) => jobs.reduce((t, job, i) => t + (s.assignments[i] === n ? job[2] : 0), 0)))
const overlap = computed(() => s.concurrent && s.assignments[0] !== s.assignments[1])
const minutes = computed(() => s.concurrent ? Math.max(...loads.value) : loads.value.reduce((a, b) => a + b, 0))
const cost = computed(() => jobs.reduce((n, job) => n + job[3], 0) + loads.value.filter(n => n > 0).length * 300)
</script>

<template>
  <section class="coding-lab" :data-mode="mode" :aria-label="labs[mode][0]">
    <div class="bar">
      <strong><component :is="labs[mode][1]" :size="19" aria-hidden="true" />{{ labs[mode][0] }}</strong>
      <button type="button" @click="reset"><RotateCcw :size="14" aria-hidden="true" />重置</button>
    </div>

    <template v-if="mode === 'loop'">
      <div class="row">
        <button v-for="mixed in [true, false]" :key="String(mixed)" :aria-pressed="s.mixed === mixed"
                @click="s.mixed = mixed; s.step = 0">{{ mixed ? '混合身份' : '单一身份' }}</button>
      </div>
      <small>按时间和编号倒序，{{ s.mixed ? 'Bob 的 04 在最前，其后是' : '仅有' }} Alice 的 03、02、01。</small>
      <div class="panel" aria-live="polite">
        <b>第 {{ s.step + 1 }} / {{ cycle.length }} 步 · {{ cycle[s.step][0] }}</b>
        <div class="meter"><i :style="{ width: 100 * (s.step + 1) / cycle.length + '%' }" /></div>
        <div class="mono">{{ cycle[s.step][1] }}</div>
        {{ cycle[s.step][2] }}
      </div>
      <div class="row">
        <button :disabled="s.step === 0" @click="s.step--">上一步</button>
        <button :disabled="s.step === cycle.length - 1" @click="s.step++">下一步<ArrowRight :size="15" aria-hidden="true" /></button>
      </div>
      <small>教学回放。结果在浏览器中用固定样本计算，不会读写你的项目。</small>
    </template>

    <template v-else-if="mode === 'context'">
      <span>为“我的调查记录”选择材料。总预算是扣除固定指令和生成预留后的剩余空间。</span>
      <label class="scale">可用预算 · {{ s.budget }} Token
        <input v-model.number="s.budget" type="range" min="600" max="3000" step="100"/>
      </label>
      <div class="choices">
        <label v-for="([name, size], i) in sources" :key="name">
          <input v-model="s.sources" type="checkbox" :value="i" />{{ name }}<small>{{ size }}</small>
        </label>
      </div>
      <div class="panel" aria-live="polite">
        <b :class="{ warn: tokens > s.budget }">已选 {{ tokens }} / {{ s.budget }} Token · {{ tokens > s.budget ? '超出 ' + (tokens - s.budget) : '剩余 ' + (s.budget - tokens) }}</b>
        <div class="meter"><i :class="{ high: tokens > s.budget }" :style="{ width: Math.min(100, 100 * tokens / s.budget) + '%' }" /></div>
        {{ gaps.length ? '还缺少证据来回答“' + gaps.join('”“') + '”。' : '四个问题都有对应证据。' }}
        {{ tokens > s.budget ? '先去掉无关材料，或摘取关键函数和反例。' : s.sources.some(i => i > 3) ? '预算放得下，也要复查日志和定价信息是否必要。' : '' }}
      </div>
      <small>Token 数为模拟值。实际用量受分词方式和材料内容影响。</small>
    </template>

    <template v-else-if="mode === 'rules'">
      <span>在同一仓库里，从哪个工作目录开始任务？</span>
      <div class="row">
        <button v-for="[dir, label] in directories" :key="dir" :aria-pressed="s.directory === dir"
                @click="s.directory = dir">{{ label }}</button>
      </div>
      <div>
        <label><input v-model="s.global" type="checkbox" />存在全局 AGENTS.md</label>
        <label><input v-model="s.override" type="checkbox" />子目录也有 AGENTS.override.md</label>
      </div>
      <div class="stack" aria-live="polite">
        <div v-for="([file, note], i) in layers" :key="file" class="card"><b>{{ i + 1 }} · {{ file }}</b>{{ note }}</div>
        <div class="panel">
          <b>合并后的示例要求</b>
          {{ s.global ? '中文答复。' : '' }}提交前检查变更。{{ s.directory === '.' ? '验证全部模块。' : layers.at(-1)[1] }}
          <small v-if="s.override">{{ s.directory === '.' ? '当前在仓库根，不向下扫描子目录。' : '这一层只读 override 文件，根目录仍然参与。' }}</small>
        </div>
      </div>
      <small>按 Codex 默认文件名演示，假设项目可信、规则非空且没有超出读取上限。这里仅有范围相互覆盖的项目约定。</small>
    </template>

    <template v-else-if="mode === 'requirements'">
      <div class="panel"><b>产品原话</b>“我想看到自己之前提交的调查记录，可以往下翻页。”</div>
      <span>准备和产品、后端确认什么？勾选需要在本次明确的问题。</span>
      <div>
        <label v-for="([question], i) in questions" :key="question">
          <input v-model="s.questions" type="checkbox" :value="i" @change="s.checked = false" />{{ question }}
        </label>
      </div>
      <button @click="s.checked = true">核对需求</button>
      <div v-if="s.checked" class="stack" aria-live="polite">
        <b>覆盖 {{ 5 - questionsMissing.length }} / 5 个必要问题 · {{ s.questions.includes(2) ? '多选了一项无关工作' : '范围内' }}</b>
        <div v-for="([question, answer], i) in questions" :key="question" class="card">
          <b :class="{ warn: s.questions.includes(i) === (i === 2) }">{{ i === 2 ? '排除' : s.questions.includes(i) ? '已想到' : '待补充' }} · {{ question }}</b>
          {{ answer }}
        </div>
        <small>这是本次练习的约定，业务方也可以确认其他规则。不能仅从一句原话推断具体上限。</small>
      </div>
    </template>

    <template v-else-if="mode === 'diff'">
      <span>读 Python 风格的差异片段，点击需要审查的行。summary 只投影允许返回的字段。</span>
      <div class="hunk">
        <button v-for="([sign, line], i) in hunk" :key="line" :aria-pressed="s.marked.includes(i)"
                :class="i === 0 ? 'removed' : 'added'"
                @click="s.marked = s.marked.includes(i) ? s.marked.filter(n => n !== i) : [...s.marked, i]; s.checked = false">
          <span>{{ s.marked.includes(i) ? '✓' : i + 1 }}</span><span>{{ sign }}</span><span>{{ line }}</span>
        </button>
      </div>
      <div class="row">
        <small>已标记 {{ s.marked.length }} 行</small>
        <button @click="s.checked = true">核对审查</button>
      </div>
      <div v-if="s.checked" class="stack" aria-live="polite">
        <div class="card"><b :class="{ warn: !sortFound }">{{ sortFound ? '已标出' : '再看第 2 行' }} · 排序</b>只按 created 排序，02、03 同时创建，返回顺序未被唯一确定。加 id 倒序。</div>
        <div class="card"><b :class="{ warn: !ownerFound }">{{ ownerFound ? '已标出' : '再看第 3、4 行' }} · 分页</b>先取全体用户的 04、03，再过滤只得到 03。应在数据库先按身份筛选，再排序取页。</div>
        <small>第 1 行只展示被替换的调用，第 5 行仅做字段映射。{{ s.marked.includes(0) || s.marked.includes(4) ? '标记这些行仍需要补充可复现的错误证据。' : '审查意见应附触发样本和预期行为。' }}</small>
      </div>
    </template>

    <template v-else-if="mode === 'tests'">
      <span>以 Alice 的身份，每页取 2 条。勾选样本，让同一组断言在四个有缺陷的实现上运行。</span>
      <small>04 属于 Bob，时间 300。02、03 属于 Alice，时间 200。01 属于 Alice，时间 100。</small>
      <div>
        <label v-for="([name, ids, , expected], i) in cases" :key="name">
          <input v-model="s.cases" type="checkbox" :value="i" />
          <span>{{ i + 1 }} · {{ name }}<small>输入 {{ ids.join(' ') }} → 期望 {{ expected }}</small></span>
        </label>
      </div>
      <div class="panel" aria-live="polite">
        <b>暴露 {{ failures.filter(r => r.detail).length }} / {{ bugs.length }} 种错误</b>
        <div v-for="item in failures" :key="item.label" class="result">
          <strong :class="{ warn: !item.detail }">{{ item.detail ? '已发现' : '未暴露' }}</strong>
          <span>{{ item.label }}<small>{{ item.detail || (s.cases.length ? '已选样本都没有触发差异。' : '请选择样本。') }}</small></span>
        </div>
      </div>
      <small>每个变异只引入一种错误。遗漏次键时保留输入顺序，示范数据库可能出现的一种结果。</small>
    </template>

    <template v-else-if="mode === 'incident'">
      <small>模拟排障，按观察顺序回放。故意加入第二笔复核订单 A18。</small>
      <div class="stack">
        <div v-for="([time, source, detail], i) in clues.slice(0, s.opened)" :key="source" class="card">
          <b>{{ i + 1 }} · {{ time }} {{ source }}</b><span>{{ detail }}</span>
        </div>
      </div>
      <button :disabled="s.opened === clues.length" @click="s.opened++">
        {{ s.opened === clues.length ? '证据已读完' : '查看下一条记录' }} · {{ s.opened }}/{{ clues.length }}
      </button>
      <span>你会优先排查哪个假设？</span>
      <div class="stack">
        <button v-for="([label], i) in diagnoses" :key="label" :aria-pressed="s.diagnosis === i"
                @click="s.diagnosis = i">{{ label }}</button>
      </div>
      <div v-if="s.diagnosis >= 0" class="panel" aria-live="polite">
        <b>{{ s.opened < clues.length ? '暂存假设，继续核实' : s.diagnosis === 1 ? '证据支持这个判断' : '这个判断与记录不符' }}</b>
        {{ s.opened < clues.length ? '先读完整的写入结果、回包与展示过程，再区分是哪一步改变了归属。' : diagnoses[s.diagnosis][1] }}
      </div>
    </template>

    <template v-else-if="mode === 'parallel'">
      <span>契约已经约定。给每项工作安排一位 Agent，查看同时修改同一个文件的风险。</span>
      <label><input v-model="s.concurrent" type="checkbox" />允许不同 Agent 并行</label>
      <div class="stack">
        <div v-for="([task, file, time], i) in jobs" :key="task" class="assignment">
          <span>{{ task }}<small>{{ file }} · {{ time }} 分钟</small></span>
          <div class="row">
            <button v-for="(agent, n) in agents" :key="agent" :aria-label="task + '分配给' + agent"
                    :aria-pressed="s.assignments[i] === n" @click="s.assignments[i] = n">{{ agent }}</button>
          </div>
        </div>
      </div>
      <div class="panel" aria-live="polite">
        <b>理想耗时 {{ minutes }} 分钟 · 约 {{ cost }} Token</b>
        <div v-for="(time, i) in loads" :key="i" class="load">
          {{ agents[i] }}<div class="meter"><i :style="{ width: time / 16 * 100 + '%' }" /></div>{{ time }} 分
        </div>
        <strong :class="{ warn: overlap }">{{ overlap ? 'api.py 有并发修改风险' : '没有同一文件并发写入' }}</strong>
        <small>{{ overlap ? '把同文件交给一人，或约好分支和合并顺序。' : '仍需集成检查接口、存储和测试之间的约定。' }}</small>
      </div>
      <small>每位 Agent 内部串行。并行取最慢一组，串行求和。基础工作量 2850 Token，每位参与者额外 300。未计评审与合并。均为假设值。</small>
    </template>
  </section>
</template>

<style scoped>
.coding-lab {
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
.bar, .bar strong, .coding-lab button, .coding-lab label, .row, .assignment {
  display: flex;
  align-items: center;
  gap: 8px;
}
.bar, .assignment { justify-content: space-between; }
.bar strong { font-size: 16px; }
.bar svg { color: var(--ink); flex: none; }
.bar button { flex: none; }
.coding-lab button {
  justify-content: center;
  min-height: 40px;
  padding: 5px 11px;
  border: 1px solid var(--line);
  border-radius: 9px;
  font: inherit;
  font-weight: 550;
  line-height: 1.5;
  background: var(--vp-c-bg);
  cursor: pointer;
}
.coding-lab button[aria-pressed=true] {
  background: var(--vp-c-brand-soft);
  color: var(--ink);
  border-color: var(--ink);
}
.coding-lab button:not(:disabled):hover { border-color: var(--ink); }
.coding-lab button:disabled { opacity: .55; cursor: default; }
.coding-lab :is(button, input):focus-visible { outline: 2px solid var(--ink); outline-offset: 2px; }
.coding-lab input { accent-color: var(--ink); cursor: pointer; flex: none; margin: 0; }
.coding-lab input[type=checkbox] { width: 17px; height: 17px; }
.coding-lab label { cursor: pointer; min-height: 40px; padding: 4px 0; }
.coding-lab small { display: block; color: var(--vp-c-text-2); font-size: 13px; }
.coding-lab .warn { color: var(--vp-c-warning-1); }
.row, .assignment { flex-wrap: wrap; }
.row button { flex-grow: 1; }
.assignment .row { flex: 0 1 144px; }
.stack, .choices, .coding-lab .scale { display: grid; grid-template-columns: minmax(0,1fr); gap: 8px; }
.choices { grid-template-columns: repeat(2, minmax(0,1fr)); gap: 4px 12px; }
.choices small { margin-left: auto; }
.scale input { width: 100%; min-width: 0; }
.panel, .card {
  background: var(--vp-c-bg);
  border: 1px solid var(--line);
  border-radius: 12px;
  padding: 12px;
}
.panel b, .card b { display: block; margin-bottom: 3px; color: var(--ink); }
.mono, .hunk { font: 13px/1.65 var(--vp-font-family-mono); }
.mono { white-space: pre-wrap; padding: 10px; margin: 10px 0; background: var(--vp-c-bg-soft); border-radius: 8px; }
.hunk { display: grid; gap: 4px; grid-template-columns: minmax(0,1fr); }
.hunk button { display: grid; grid-template-columns: 16px 12px minmax(0,1fr); text-align: left; gap: 4px; }
.hunk .removed { background: var(--vp-c-danger-soft); }
.hunk .added { background: var(--vp-c-success-soft); }
.hunk button span:first-child { font-weight: 700; }
.result, .load {
  display: grid;
  grid-template-columns: max-content minmax(0, 1fr);
  gap: 12px;
  margin-top: 9px;
}
.load { grid-template-columns: 1.4em minmax(0, 1fr) 3.4em; align-items: center; }
.meter { height: 8px; background: var(--line); border-radius: 5px; margin: 10px 0; }
.meter i { display: block; height: 100%; background: var(--vp-c-brand-3); border-radius: 5px; }
.meter i.high { background: var(--vp-c-warning-1); }
@media (max-width: 600px) {
  .coding-lab { padding: 12px; gap: 12px; font-size: 13px; }
  .bar strong { font-size: 15px; }
  .coding-lab button { padding: 6px; gap: 4px; }
  .hunk button { font-size: 12px; }
  .choices { grid-template-columns: minmax(0,1fr); }
  .panel, .card { padding: 10px; }
  .assignment .row { flex-grow: 1; }
}
</style>
