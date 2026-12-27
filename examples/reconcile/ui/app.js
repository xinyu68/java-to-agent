/* Uses the local Vue distribution. Only same-origin API calls leave the browser. */
const { createApp, ref, computed, watch, onMounted } = Vue

const pages = [
  ['home', '数据概览', 'M3 3h7v7H3z M14 3h7v7h-7z M3 14h7v7H3z M14 14h7v7h-7z'],
  ['ledger', '流水管理', 'M4 4h16v16H4z M4 9h16M9 9v11M4 14h16'],
  ['orders', '异常订单', 'M12 3 2 20h20z M12 9v5 M12 17v.1'],
  ['agent', '智能排查', 'M16 9a7 7 0 1 1-14 0 7 7 0 0 1 14 0z M14 14l7 7M9 5v8M5 9h8'],
  ['rules', '规则知识库', 'M12 6Q8 2 2 4v15q6-2 10 2 4-4 10-2V4q-6-2-10 2v15'],
  ['review', '人工复核', 'M8 5H4v16h16V5h-4 M8 3h8v4H8z M8 14l3 3 5-6'],
  ['eval', '评测中心', 'M3 3v18h18 M8 17v-5 M13 17V5 M18 17V9'],
  ['monitor', '系统监控', 'M2 12h5l3-9 4 18 3-9h5'],
]
const strokes = {
  ...Object.fromEntries(pages.map(([id, , path]) => [id, path])),
  refresh: 'M20 11a8 8 0 1 0-2 6 M20 4v7h-7',
  menu: 'M4 6h16M4 12h16M4 18h16',
  clock: 'M21 12a9 9 0 1 1-18 0 9 9 0 0 1 18 0z M12 7v5l3 2',
  arrow: 'M4 12h16 M14 6l6 6-6 6',
  download: 'M12 3v12M7 10l5 5 5-5 M4 16v5h16v-5',
  upload: 'M12 16V3M7 8l5-5 5 5 M4 16v5h16v-5',
  run: 'M6 4l13 8-13 8z',
  check: 'M4 12l5 5L20 6',
  stack: 'M12 3 2 8l10 5 10-5z M2 12l10 5 10-5 M2 16l10 5 10-5',
  plus: 'M4 12h16 M12 4v16',
  close: 'M5 5l14 14 M19 5 5 19',
}
const statusLabels = {
  amount: '金额不符', duplicate: '疑似重复', missing: '业务缺失', business_only: '仅业务侧',
  unknown: '结果未知', wait: '等待复查', matched: '已对齐', not_found: '未找到',
}
const colors = {
  amount: '#e99249', duplicate: '#816ade', missing: '#d96180', business_only: '#5798e9',
  unknown: '#7f899c', wait: '#d0a645', matched: '#1aae91', not_found: '#959bb3',
}
const modes = { agent: 'Agent 调查', workflow: '固定工作流', rules: '纯规则' }
const states = { WAITING_REVIEW: '待复核', DONE: '已完成', REVIEWED: '已复核' }
const models = { live: '在线模型', offline: '离线', fallback: '降级' }
const labels = {
  ...states, account: '读取账户流水', business: '读取业务流水', rules: '检索有效条款',
  visibility: '补查可见时间规则',
  business_unknown: '业务侧状态未知', missing_rule: '未命中适用规则',
}
function describe(step) {
  const [key, value] = step.split(':')
  if (key === 'compare') return '核对结果 · ' + statusLabels[value]
  if (key === 'report') return '生成报告 · ' + models[value]
  return labels[step] || step
}
const fmt = value => value == null ? '—' : value.toLocaleString('zh-CN')
const timeText = n => n == null ? '—' : Number(n).toFixed(1) + ' ms'
const signed = n => (n > 0 ? '+' : '') + fmt(n)
const pathFor = t => '/api/tasks/' + encodeURIComponent(t.task_id)
const query = (path, params) => '/api/' + path + '?' + new URLSearchParams(params)
const post = body => ({
  method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body),
})

async function checked(url, opts) {
  const response = await fetch(url, opts)
  if (!response.ok) {
    const error = await response.json().catch(() => ({}))
    const message = Array.isArray(error.detail)
      ? error.detail.map(d => d.loc.join('.') + ' · ' + d.msg).join('，')
      : error.detail
    throw new Error(message || '接口返回 HTTP ' + response.status)
  }
  return response
}
async function request(url, opts) { return (await checked(url, opts)).json() }

// #region ndjson
async function readReport(input, onStep) {
  const response = await checked('/api/stream', post(input))
  const reader = response.body.getReader()
  const decoder = new TextDecoder('utf-8', { fatal: true })
  let pending = '', report = null, task = '', lastStep = ''
  while (true) {
    const { done, value } = await reader.read()
    pending += decoder.decode(value, { stream: !done })
    const lines = pending.split('\n')
    pending = done ? '' : lines.pop()
    for (const line of lines) {
      if (!line.trim()) continue
      const event = JSON.parse(line)
      if (event.error) throw new Error(event.error)
      if (report) throw new Error('报告之后出现了多余事件')
      if (event.step && !event.result) {
        if (!event.task_id || (task && task !== event.task_id)) throw new Error('进度任务号错配')
        task = event.task_id
        lastStep = event.step
        onStep(lastStep, task)
      } else if (!event.step && event.result && task && event.result.task_id === task &&
                 ['DONE', 'WAITING_REVIEW'].includes(lastStep) && event.result.state === lastStep &&
                 event.result.status && Array.isArray(event.result.evidence)) {
        report = event.result
      } else {
        throw new Error('进度和报告不一致')
      }
    }
    if (done) break
  }
  if (!report) throw new Error('排查流已中断。请先在系统监控核对任务，避免重复发起。')
  return report
}
// #endregion ndjson

function downloadCsv() {
  const csv = 'order_id,side,tx_id,cents,occurred,visible\n'
        + 'REC-101,account,TX-101,2400,10:00,10:00\n'
        + 'REC-101,business,BZ-101,2400,10:01,10:19\n'
        + 'REC-102,account,TX-102,5000,10:03,10:03\n'
        + 'REC-102,business,BZ-102,4500,10:04,10:04\n'
  const link = document.createElement('a')
  link.href = URL.createObjectURL(new Blob([csv], { type: 'text/csv' }))
  link.download = 'sample.csv'
  link.click()
  setTimeout(() => URL.revokeObjectURL(link.href), 1000)
}

const app = createApp({
  setup() {
    const currentHash = () => pages.find(([id]) => id === location.hash.slice(1))?.[0] || 'home'
    const page = ref(currentHash()), navOpen = ref(false)
    const title = computed(() => pages.find(([id]) => id === page.value)[1])
    const busy = ref(''), error = ref(''), success = ref(''), ready = ref(false)
    const at = ref('10:20'), asOf = ref('10:20'), batch = ref([]), rows = ref([]), tasks = ref([])
    const health = ref({})
    const search = ref(''), filter = ref('review'), side = ref(''), n = ref(1), size = 12
    const file = ref(null)
    const incidents = computed(() => batch.value.filter(row => row.review))
    const waiting = computed(() => tasks.value.filter(t => t.state === 'WAITING_REVIEW'))
    const counts = computed(() => batch.value.reduce((counts, row) => {
      counts[row.status] = (counts[row.status] || 0) + 1
      return counts
    }, {}))
    const stats = computed(() => [
      ['ledger', '可见流水', rows.value.length, 'ledger'],
      ['check', '已对齐订单', counts.value.matched || 0, 'orders', 'matched'],
      ['orders', '异常订单', incidents.value.length, 'orders', 'review'],
      ['review', '待复核任务', waiting.value.length, 'review'],
    ])
    const breakdown = computed(() => Object.keys(statusLabels).filter(k => counts.value[k]))
    const donut = computed(() => {
      let end = 0
      const sectors = breakdown.value.map(k => {
        const start = end
        end += 100 * counts.value[k] / batch.value.length
        return colors[k] + ' ' + start + '% ' + end + '%'
      })
      return sectors.length ? 'conic-gradient(' + sectors.join(',') + ')' : '#e9ecf6'
    })
    const bars = computed(() => batch.value.slice(0, 7))
    const maxCents = computed(() => Math.max(1, ...bars.value.flatMap(row =>
      [row.account_cents, row.business_cents])))
    const find = v => v.toUpperCase().includes(search.value.trim().toUpperCase())
    const filtered = computed(() => {
      if (page.value === 'ledger') return rows.value.filter(r =>
        (!side.value || r.side === side.value) && (find(r.order_id) || find(r.tx_id)))
      if (page.value === 'monitor') return tasks.value.filter(t => find(t.task_id) || find(t.order))
      return batch.value.filter(r => find(r.order_id) && (!filter.value ||
        (filter.value === 'review' ? r.review : r.status === filter.value)))
    })
    const pageCount = computed(() => Math.max(1, Math.ceil(filtered.value.length / size)))
    const items = computed(() => filtered.value.slice((n.value - 1) * size, n.value * size))
    watch([search, filter, side, page], () => { n.value = 1 })
    watch(pageCount, count => { n.value = Math.min(n.value, count) })

    const ask = ref({ order: 'REC-017', at: '10:05', mode: 'agent', question: '已经扣减，为什么还没有到账？', fault: '' })
    const steps = ref([]), result = ref(null), selected = ref(null)
    const runningTask = ref('')
    const reviewNote = ref(''), ticketId = ref('')
    const ticket = computed(() => waiting.value.find(t => t.task_id === ticketId.value) || waiting.value[0])
    watch(() => ticket.value?.task_id, () => { reviewNote.value = '' })
    const options = ref({ q: '', day: '2026-03-01', mode: 'rerank' })
    const clauses = ref([]), editing = ref(false)
    const blankRule = () => ({ id: '', title: '', start: '2026-03-01', end: '', text: '' })
    const draft = ref(blankRule())
    const split = ref('dev'), scores = ref([]), chosen = ref(0)
    const analysis = computed(() => scores.value[chosen.value])
    const trace = computed(() => tasks.value.find(t => t.task_id === selected.value) || items.value[0])
    const slowest = computed(() => Math.max(0, ...tasks.value.map(t => t.elapsed_ms)))
    const tokenCount = computed(() => tasks.value.reduce((n, t) => n + (t.known_tokens ?? t.tokens ?? 0), 0))
    const incomplete = computed(() => tasks.value.filter(t => t.tokens == null).length)

    async function perform(label, job) {
      if (busy.value) return
      error.value = success.value = ''
      busy.value = label
      try { await job() }
      catch (e) { error.value = e.message }
      finally { busy.value = '' }
    }
    async function snapshot() {
      const target = at.value
      if (!target) throw new Error('请先选择排查时刻。')
      const [orders, list, history, service] = await Promise.all([
        request(query('batch', { at: target })), request(query('rows', { at: target })), request('/api/tasks'),
        request('/api/health'),
      ])
      const count = new Set(list.map(r => r.order_id)).size
      while (orders.length < count) {
        const extra = await request(query('batch', { at: target, offset: orders.length }))
        if (!extra.length) break
        orders.push(...extra)
      }
      health.value = service
      asOf.value = target
      batch.value = orders
      rows.value = list
      tasks.value = history
      const saved = history.find(t => t.task_id === result.value?.task_id)
      if (saved) result.value = { ...result.value, ...saved }
      ready.value = true
    }
    async function searchRules() {
      clauses.value = await request(query('rules', options.value))
    }
    function refresh() {
      return perform('读取中', async () => {
        await snapshot()
        if (page.value === 'rules') await searchRules()
      })
    }
    function changePage() {
      page.value = currentHash()
      document.title = title.value + ' · ReconcileAI'
      navOpen.value = false
      search.value = success.value = error.value = ''
      selected.value = null
      if (page.value === 'rules') perform('检索中', searchRules)
      window.scrollTo(0, 0)
    }
    function go(id, preset) {
      if (busy.value) return
      if (id === 'orders') filter.value = preset ?? 'review'
      if (id === 'ledger') side.value = ''
      history.pushState(null, '', '#' + id)
      changePage()
    }
    onMounted(() => {
      window.addEventListener('hashchange', changePage)
      document.title = title.value + ' · ReconcileAI'
      refresh()
    })

    function prepare(order, time = asOf.value) {
      if (busy.value) return
      go('agent')
      ask.value = { order, at: time, mode: 'agent', question: '请核对两侧流水并解释差异。', fault: '' }
      steps.value = []
      runningTask.value = ''
      result.value = null
    }
    function inspect(id) {
      search.value = ''
      go('monitor')
      selected.value = id
    }
    // #region investigate
    function investigate() {
      return perform('排查中', async () => {
        steps.value = []
        runningTask.value = ''
        result.value = null
        result.value = await readReport(ask.value, (step, id) => {
          runningTask.value = id
          steps.value.push(step)
        })
        tasks.value = await request('/api/tasks')
      })
    }
    // #endregion investigate
    function review(id) {
      if (!waiting.value.some(t => t.task_id === id)) {
        error.value = '该任务已不在待复核列表，请刷新后查看系统监控。'
        return
      }
      ticketId.value = id
      go('review')
    }
    function resume() {
      return perform('提交中', async () => {
        const updated = await request(pathFor(ticket.value) + '/resume', post({ note: reviewNote.value.trim() }))
        if (result.value?.task_id === updated.task_id) result.value = { ...result.value, ...updated }
        tasks.value = await request('/api/tasks')
        success.value = updated.order + ' 复核已提交。完整记录可在系统监控查看。'
      })
    }
    function importCsv() {
      return perform('导入中', async () => {
        const data = new FormData()
        data.append('file', file.value.files[0])
        const { inserted, duplicates } = await request('/api/import', { method: 'POST', body: data })
        file.value.value = ''
        search.value = side.value = ''
        await snapshot()
        success.value = '新增 ' + inserted + ' 条，跳过重复 ' + duplicates + ' 条。列表仅显示截至 ' + asOf.value + ' 可见的流水。'
      })
    }
    function addRule() {
      return perform('新增中', async () => {
        const rule = { ...draft.value }
        if (!rule.end) delete rule.end
        await request('/api/rules', post(rule))
        draft.value = blankRule()
        editing.value = false
        options.value.q = ''
        options.value.day = rule.start
        await searchRules()
        success.value = rule.id + ' 已保存，当前显示起始日的有效规则。'
      })
    }
    function evaluate() {
      return perform('评测中', async () => {
        chosen.value = 0
        scores.value = []
        scores.value = await request(query('evaluate', { split: split.value }), { method: 'POST' })
      })
    }

    return {
      pages, page, navOpen, title, health, describe, statusLabels, colors, modes, states, models, busy, error, success, ready,
      at, asOf, batch, tasks, stats, counts, waiting, incidents, breakdown, donut, bars, maxCents,
      search, filter, side, file, filtered, n, pageCount, items, ask, steps, result, runningTask,
      reviewNote, ticket, ticketId, options, clauses, editing, draft,
      split, scores, chosen, analysis, selected, trace, slowest, tokenCount, incomplete, pathFor, fmt, timeText, signed,
      perform, go, prepare, inspect, refresh, importCsv, downloadCsv, investigate, review, resume,
      searchRules, addRule, evaluate,
    }
  },
})

app.component('icon', {
  props: ['name'],
  setup() { return { strokes } },
  template: '<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path :d="strokes[name]"/></svg>',
})
app.mount('#app')
