<script setup>
import { computed, ref } from 'vue'
import { withBase } from 'vitepress'
import {
  ArrowRight, ArrowUpRight, Bookmark, BookOpen, Check, CheckCircle2, ChevronRight,
  Circle, CodeXml, Database, Download, Files, Layers, Search, Sparkles, Terminal, Workflow, Zap, Cable, Network, Server, Blocks, GitPullRequest, ClipboardCheck, MessagesSquare, ChartNoAxesCombined, Cpu,
} from '@lucide/vue'
import { sections, chapters } from '../catalog.mjs'
import { reading } from './reading'

defineProps({ view: { type: String, required: true } })
const icons = [CodeXml, Layers, Zap, Sparkles, Database, Workflow, Cable, Network, Server, Blocks, GitPullRequest, ClipboardCheck, MessagesSquare, ChartNoAxesCombined, Cpu]
const resume = computed(() => {
  const last = chapters.findIndex(item => item.link === reading.last)
  if (last < 0) return chapters[0]
  if (!reading.done.includes(reading.last)) return chapters[last]
  return chapters.slice(last + 1).find(item => !reading.done.includes(item.link))
    || chapters.find(item => !reading.done.includes(item.link)) || chapters[last]
})
function linkTo(path) {
  const [page, anchor] = path.split('#')
  return withBase(page + '.html') + (anchor ? '#' + anchor : '')
}
const unfinished = section => section.chapters.find(([slug]) =>
  !reading.done.includes('/' + section.slug + '/' + slug)) || section.chapters[0]
const tab = ref('saved')
const list = computed(() => [...reading[tab.value]].reverse().map(link =>
  chapters.find(item => item.link === link)).filter(Boolean))
const shortcuts = [
  ['环境配置', '在 PyCharm 里选择解释器', '/basics/pycharm'],
  ['请求校验', '怎么定位 422 参数错误？', '/fastapi/constraints'],
  ['并发调用', '多个请求怎样同时等待？', '/engineering/asyncio'],
  ['检索实验', '比较四种检索结果', '/rag/hybrid'],
  ['业务排查', '支付未知，可以开工单吗？', '/reference#payment-unknown'],
  ['项目答辩', '为什么不用固定流程？', '/delivery/choices']
]
</script>

<template>
  <div class="desk">
    <template v-if="view === 'home'">
      <section class="welcome">
        <div class="intro">
          <div class="meta"><BookOpen :size="17"/> Python 3.12 <i/> PyCharm <i/> FastAPI</div>
          <h1>从 Java 后端到 <em>Agent 应用</em></h1>
          <p>从第一行 Python 读起，逐步看懂 FastAPI、RAG、Agent 和 MCP，最后用 Java 与 Python 搭建智能对账工作台。示例配有输入、输出和解释，想运行时再打开 PyCharm。</p>
          <div class="actions">
            <a class="primary" :href="linkTo(resume.link)">{{ reading.last ? '继续学习' : '开始学习' }}<ArrowRight :size="18" /></a>
            <a class="secondary" :href="withBase('/workshop.zip')" download><Download :size="17"/>下载示例工程</a>
          </div>
          <a v-if="reading.last" class="resume-link" :href="linkTo(resume.link)">{{ resume.section }} · {{ resume.title }} <ChevronRight :size="14"/></a>
        </div>
        <div class="art" aria-hidden="true">
          <div class="orbit"></div>
          <div class="paper">
            <Files :size="21"/> <b></b><b></b><b></b>
          </div>
          <div class="editor">
            <div class="window"><i/><i/><i/><span>main.py</span><Terminal :size="14" /></div>
            <div class="sample">
              <div><b>1</b><mark>print</mark>(<s>"你好"</s>)</div>
              <div><b>2</b></div>
              <div><b>3</b><mark>print</mark>(<u>2</u> <strong>+</strong> <u>3</u>)</div>
              <div><b>4</b><mark>print</mark>(<s>"2 + 3"</s>)</div>
              <div><b>5</b></div>
              <div><b>6</b><mark>print</mark>(<s>"还剩"</s>, <u>3</u>, <s>"页"</s>)</div>
            </div>
          </div>
          <div class="response"><CheckCircle2 :size="19" />最后一行输出<span>还剩 3 页</span></div>
        </div>
      </section>

      <div class="section-title">
        <h2>学习路径</h2>
        <a :href="linkTo('/catalog')">全部 {{ chapters.length }} 章 <ArrowRight :size="16" /></a>
      </div>
      <div class="paths">
        <section v-for="(section, i) in sections" :key="section.slug" :class="['track', section.slug]">
          <div class="track-head">
            <div class="track-icon"><component :is="icons[i]" :size="24" :stroke-width="2.1"/></div>
            <h3><a :href="linkTo('/' + section.slug + '/' + unfinished(section)[0])">{{ section.title }}</a></h3>
            <span>{{ section.chapters.length }} 章</span>
          </div>
          <p>{{ section.note }}</p>
          <div class="mini-list">
            <a v-for="[slug, title] in section.chapters.slice(0, 3)" :key="slug" :href="linkTo('/' + section.slug + '/' + slug)">
              <Check v-if="reading.done.includes('/' + section.slug + '/' + slug)" :size="14"/><i v-else/>
              <span>{{ title }}</span><ChevronRight :size="15"/>
            </a>
          </div>
          <a class="open-track" :href="linkTo('/catalog') + '#' + section.slug">查看本篇目录 <ArrowRight :size="15"/></a>
        </section>
      </div>
      <div class="section-title"><h2>常用速查</h2><a :href="linkTo('/reference')">更多问题 <ArrowRight :size="16"/></a></div>
      <section class="shortcuts">
        <a v-for="[category, title, path] in shortcuts" :key="path" :href="linkTo(path)">
          <span>{{ category }}</span>{{ title }}<ArrowUpRight :size="16"/>
        </a>
      </section>
    </template>

    <template v-else-if="view === 'catalog'">
      <div class="page-intro">
        <div><h1>教程目录</h1><p>共 {{ chapters.length }} 章，按顺序学习或直接进入要查的主题。</p></div>
        <a class="secondary" :href="withBase('/workshop.zip')" download><Download :size="17"/>下载示例工程</a>
      </div>
      <div class="catalog">
        <section v-for="(section, i) in sections" :id="section.slug" :key="section.slug" :class="['track',section.slug]">
          <div class="track-head">
            <div class="track-icon"><component :is="icons[i]" :size="23"/></div>
            <h2>{{ section.title }}</h2>
            <span>{{ section.chapters.length }} 章</span>
          </div>
          <div class="lesson-list">
            <template v-for="([slug, title], n) in section.chapters" :key="slug">
              <h3 v-if="section.modules?.[n + 1]">{{ section.modules[n + 1] }}</h3>
              <a :href="linkTo('/' + section.slug + '/' + slug)">
                <b>{{ String(n + 1).padStart(2, '0') }}</b><span>{{ title }}</span>
                <CheckCircle2 v-if="reading.done.includes('/' + section.slug + '/' + slug)" :size="16"/>
                <Bookmark v-else-if="reading.saved.includes('/' + section.slug + '/' + slug)" :size="15"/>
                <ChevronRight v-else :size="15"/>
              </a>
            </template>
          </div>
        </section>
      </div>
    </template>

    <template v-else>
      <div class="page-intro"><div><h1>我的学习</h1><p>{{ reading.temporary ? '浏览器存储不可用，刷新后记录会丢失。' : '进度和收藏保存在当前浏览器中。' }}</p></div></div>
      <div class="library-box">
        <div>
          <p>{{ reading.last ? '接着读' : '第一篇' }} · {{ resume.section }}</p>
          <h2>{{ resume.title }}</h2>
          <div class="meter"><progress :max="chapters.length" :value="reading.done.length" />{{ reading.done.length }} / {{ chapters.length }} 章</div>
        </div>
        <a :href="linkTo(resume.link)" class="primary">{{ reading.last ? '继续学习' : '开始学习' }}<ArrowRight :size="17"/></a>
      </div>
      <div class="library-tabs">
        <button v-for="[key, label] in [['saved', '我的收藏'], ['done', '已学完']]" :key="key" @click="tab = key" :aria-pressed="tab === key">{{ label }} · {{ reading[key].length }}</button>
      </div>
      <div class="library-list">
        <a v-for="item in list" :key="item.link" :href="linkTo(item.link)">
          <Bookmark v-if="tab === 'saved'" :size="17"/><CheckCircle2 v-else :size="17"/>
          <span>{{ item.title }}</span><small>{{ item.section }}</small><ChevronRight :size="17"/>
        </a>
        <div v-if="!list.length" class="empty">
          <Bookmark v-if="tab === 'saved'" :size="26"/><Circle v-else :size="24"/>
          <p>{{ tab === 'saved' ? '在文章顶部点击「收藏」，就能在这里找到它。' : '读完一章，可以在文末标记「已学完」。' }}</p>
          <a :href="linkTo('/catalog')">浏览教程目录 <ArrowRight :size="15"/></a>
        </div>
      </div>
    </template>
    <footer class="desk-footer">
      <span>Java to Agent · Python 3.12 / FastAPI 0.139.2</span>
      <a :href="linkTo('/reference')"><Search :size="14"/> 问题速查</a>
    </footer>
  </div>
</template>
