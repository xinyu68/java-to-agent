<script setup>
import { computed, onUnmounted, ref } from 'vue'
import { ArrowRight, Check, ChevronLeft, ChevronRight, Pause, Play, RotateCcw } from '@lucide/vue'
import rows from './agent-runs.json'

const props = defineProps({ mode: { type: String, required: true } })
const titles = { loop:'单步跟踪工具循环', graph:'观察条件路由', state:'比较状态更新', recovery:'从复核点恢复', compare:'同一任务，三条路径' }
const names = { query_order:'查订单', query_payment:'查支付', query_delivery:'查发放', search_rules:'查规则' }
const labels = { paid:'扣款成功', unpaid:'未支付', timeout:'超时', sent:'已发放', empty:'成功但为空', not_found:'不可见' }
const desc = value => value?.id ? value.id + ' · ' + value.text : labels[value] || value
const idx = ref(props.mode === 'recovery' ? 1 : props.mode === 'graph' ? 3 : 0)
const row = computed(() => rows[idx.value])
const pos = ref(0)
const running = ref(false)
const events = computed(() => row.value.trace)
const current = computed(() => events.value[pos.value])
const action = e => e.kind === 'plan' ? '选择 · ' + names[e.name] : e.kind === 'tool' ? '返回 · ' + names[e.name] : '判定 · ' + e.status
const payload = e => e.kind === 'plan' ? e.name : e.kind === 'tool' ? desc(row.value.facts[e.name]) : row.value.answer
const steps = computed(() => row.value.paths[2])
const collected = computed(() => events.value.slice(0,pos.value+1).filter(e=>e.kind==='tool'))
const last = computed(() => pos.value === events.value.length-1)
const shouldRead = computed(() => steps.value.includes('search_rules'))
const phase = ref(0)
const changes = ['创建','扣款成功','发放为空']
const merge = ref(true)
const stages = ['等待审批','进程已退出','已读回检查点','已建单','重复请求被拒绝']
const moves = ['模拟退出','重新启动','同意建单','再次提交']
const versions = ['固定流程','脚本选路','LangGraph']
const totals = versions.map((_,i)=>rows.reduce((n,r)=>n+r.paths[i].length,0))
let timer
function stop() {
  clearInterval(timer)
  running.value = false
}
function reset() {
  stop()
  pos.value = phase.value = 0
}
function play() {
  if (running.value) return stop()
  if (last.value) pos.value=0
  running.value=true
  timer=setInterval(()=>{
    if (!last.value) pos.value++
    if (last.value) stop()
  },1500)
}
onUnmounted(stop)
</script>

<template>
  <section class="agent-lab" :aria-label="titles[mode]">
    <div class="al-top">
      <strong>{{ titles[mode] }}</strong>
      <button aria-label="重置实验" @click="reset"><RotateCcw :size="15"/>重置</button>
    </div>
    <label v-if="!['state','recovery'].includes(mode)" class="al-case">
      <span>切换样本</span>
      <select v-model="idx" @change="reset">
        <option v-for="(item,i) in rows" :value="i" :key="i">{{ item.order }} · 10:{{ String(item.minute).padStart(2,'0') }} · {{ item.user }} · {{ ['宽限期','超期','已发放','超时','预售','未付','不存在','跨用户'][i] }}</option>
      </select>
    </label>
    <div v-if="mode==='loop'" class="al-frame">
      <div class="al-track">
        <button v-for="(e,i) in events" :key="i" :aria-label="action(e)" :aria-pressed="i===pos" @click="stop();pos=i">{{ i+1 }}</button>
      </div>
      <div class="al-card" aria-live="polite">
        <small>步骤 {{pos+1}} / {{events.length}}</small>
        <strong>{{ action(current) }}</strong>
        <div>{{ payload(current) }}</div>
      </div>
      <div class="al-flow"><span>已收集</span>
        <span v-if="!collected.length">尚无工具结果</span>
        <b v-for="e in collected" :key="e.name">{{names[e.name]}}</b>
      </div>
      <div class="al-row">
        <button :disabled="pos===0" @click="stop(); pos--"><ChevronLeft :size="15"/>上一步</button>
        <button class="al-hot" @click="play"><component :is="running ? Pause : Play" :size="14"/>{{ running?'暂停':'自动运行' }}</button>
        <button :disabled="last" @click="stop(); pos++">下一步<ChevronRight :size="15"/></button>
      </div>
    </div>
    <div v-else-if="mode==='graph'" class="al-frame">
      <div class="al-flow"><b>开始</b><template v-for="name in steps" :key="name"><ArrowRight :size="14"/><b>{{names[name]}}</b></template></div>
      <div class="al-branches">
        <div v-for="(label,i) in ['需要条款','无需查规则']" :key="label" :class="{selected:shouldRead===(i===0)}">
          <small>{{label}}</small>
          <strong>{{i===0?'检索 → 判定':'直接判定'}} <Check v-if="shouldRead===(i===0)" :size="15"/></strong>
        </div>
      </div>
      <div class="al-card" aria-live="polite">
        <small>末次观察 · {{desc(row.facts[steps[steps.length-1]])}}</small>
        <strong>{{row.status}} · {{row.status==='review'?'进入复核节点':'结束本轮'}}</strong>{{row.answer}}
      </div>
    </div>
    <div v-else-if="mode==='state'" class="al-frame">
      <div class="al-row">
        <button v-for="(name,i) in ['按字段覆盖','用 add 追加']" :key="name" :aria-pressed="merge===!!i" @click="merge=!!i">{{name}}</button>
      </div>
      <div v-for="(name,i) in changes" :key="name" class="al-flow">
        <span>{{['初值','支付','发放'][i]}}</span>
        <b v-for="s in changes.slice(merge?0:i,i+1)" :key="s">{{s}}</b>
      </div>
      <div class="al-card" aria-live="polite">最终 status = empty，log 保留 {{merge?3:1}} 条。{{merge?'各节点只返回本次新增的记录。':'后一次写入覆盖之前的列表。'}}</div>
    </div>
    <div v-else-if="mode==='recovery'" class="al-frame">
      <div class="al-flow"><b>A17 · 10:20</b><span>同一个 thread_id</span></div>
      <div class="al-card" aria-live="polite">
        <small>阶段 {{phase+1}} / 5</small><strong>{{stages[phase]}}</strong>
        <div>{{['已保存 A1 和待审批动作。','进程内变量已释放，磁盘检查点保留。','从复核节点开头重新执行，等待决定。'][phase] || row.approvals[phase-3].join(' · ')}}</div>
      </div>
      <div class="al-row">
        <strong>工单数 {{phase>=3?1:0}}</strong>
        <button class="al-hot" :disabled="phase===4" @click="phase++">{{moves[phase]||'已完成'}}<ChevronRight :size="15"/></button>
      </div>
    </div>
    <div v-else class="al-frame">
      <div v-for="(path,i) in row.paths" :key="i">
        <div class="al-row"><strong>{{versions[i]}}</strong><span>{{ path.length }} 次读取</span></div>
        <div class="al-meter"><i :style="{width: (25*path.length)+'%'}"></i></div>
        <small>{{path.map(x=>names[x]).join(' → ')}}</small>
      </div>
      <div class="al-card" aria-live="polite">{{row.answer}}<br/>全部 {{rows.length}} 题的读取总数依次为 {{totals.join('、')}}。</div>
    </div>
    <small class="al-note">{{mode==='state'?'本地模拟两种合并规则':mode==='recovery'?'教学模拟 · 审批结果取自本机接口测试':'本地回放 · 八道合成题，脚本代替模型选路'}}，页面不会发起业务请求。</small>
  </section>
</template>

<style scoped>
.agent-lab{--ink:var(--vp-c-brand-1);--line:var(--vp-c-divider);--tint:var(--vp-c-brand-soft);background:var(--vp-c-bg-soft);border:1px solid var(--line);border-radius:16px;padding:18px;margin:20px 0;display:grid;gap:15px;font-size:14px;line-height:1.65;overflow-wrap:anywhere}
.al-frame{display:grid;gap:14px;min-width:0}
.al-top,.al-row,.al-case,.al-track,.al-flow,.agent-lab button{display:flex;gap:7px;align-items:center;flex-wrap:wrap}
.al-top,.al-row{justify-content:space-between}
.al-top strong{font-size:16px}
.agent-lab :is(button,select){font:inherit;font-weight:550;background:var(--vp-c-bg);color:var(--vp-c-text-1);border:1px solid var(--line);border-radius:9px;padding:6px 11px;cursor:pointer;max-width:100%;min-height:36px}
.agent-lab select{min-width:0;appearance:auto;flex:1 1 210px}
.agent-lab button:is(:hover,:focus-visible):enabled,.agent-lab select:focus-visible{outline:2px solid var(--ink);outline-offset:1px}
.agent-lab button:disabled{opacity:.5;cursor:default}
.al-track button{padding:3px;justify-content:center;flex:1 1 28px}
.agent-lab button[aria-pressed=true],.agent-lab .al-hot,.al-meter i{background:var(--vp-c-brand-3);color:white;border-color:transparent}
.al-card,.al-branches>div{background:var(--vp-c-bg);padding:14px;border:1px solid var(--line);border-radius:12px}
.al-card strong,.al-branches strong{display:block;margin:4px 0;color:var(--ink)}
.agent-lab small,.agent-lab span{color:var(--vp-c-text-2);font-size:13px}
.al-flow b,.al-branches .selected{background:var(--tint);color:var(--ink);border-color:var(--ink)}
.al-flow b{padding:4px 9px;font-size:13px;border-radius:7px}
.al-branches{display:grid;grid-template-columns:1fr 1fr;gap:10px}
.al-branches svg{display:inline;vertical-align:middle}
.al-meter{height:6px;background:var(--line);margin:6px 0;border-radius:4px}
.al-meter i{display:block;height:100%;border-radius:4px}
@media(max-width:540px){
  .agent-lab{padding:12px;gap:12px;font-size:13px}
  .agent-lab button{padding:6px;gap:3px}
  .al-track button{flex-basis:21px;padding:0}
  .al-row{gap:4px}
  .al-branches>div{padding:9px}
}
</style>
