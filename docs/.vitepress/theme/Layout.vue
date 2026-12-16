<script setup>
import { computed, onMounted, onUnmounted, watch } from 'vue'
import { useData, withBase } from 'vitepress'
import DefaultTheme from 'vitepress/theme'
import { Bookmark, Check, Circle, Download, Layers, BookOpen } from '@lucide/vue'
import { chapters } from '../catalog.mjs'
import { reading, remember, restore, toggle } from './reading'

const { page } = useData()
const article = computed(() => chapters.find(item => item.link + '.md' === '/' + page.value.relativePath))
const completed = computed(() => reading.done.includes(article.value?.link))
const saved = computed(() => reading.saved.includes(article.value?.link))
let stop
function sync(event) {
  if (event.key === 'java-to-agent.reading.v1') restore()
}

onMounted(() => {
  restore()
  window.addEventListener('storage', sync)
  stop = watch(article, current => remember(current?.link), { immediate: true })
})
onUnmounted(() => {
  stop?.()
  window.removeEventListener('storage', sync)
})
</script>

<template>
  <DefaultTheme.Layout>
    <template #nav-bar-title-before>
      <span class="brand-icon"><Layers :size="22" :stroke-width="2.2" /></span>
    </template>
    <template #doc-before>
      <div class="chapter-bar" v-if="article">
        <span><BookOpen :size="16"/> {{ article.section }} <i>/</i> 第 {{ article.index }} 章</span>
        <button @click="toggle('saved', article.link)" :aria-pressed="saved">
          <Bookmark :size="16" :fill="saved ? 'currentColor' : 'none'"/> {{ saved ? '已收藏' : '收藏' }}
        </button>
      </div>
    </template>
    <template #doc-footer-before>
      <div v-if="article" class="complete-bar">
        <button class="primary" @click="toggle('done', article.link)" :aria-pressed="completed">
          <Check v-if="completed" :size="17"/><Circle v-else :size="16"/>
          {{ completed ? '已学完 · 点击撤销' : '标记为已学完' }}
        </button>
        <a :href="withBase('/library.html')">已完成 {{ reading.done.length }} / {{ chapters.length }} 章</a>
      </div>
      <p v-if="reading.temporary" class="storage-error">浏览器存储不可用，本次记录仅保留到刷新前。</p>
    </template>
    <template #aside-outline-after>
      <div v-if="article" class="example-aside">
        <a :href="withBase('/workshop.zip')" download><Download :size="15"/>下载配套工程</a>
        <a :href="withBase('/basics/pycharm.html')">在 PyCharm 中打开 ↗</a>
      </div>
    </template>
  </DefaultTheme.Layout>
</template>
