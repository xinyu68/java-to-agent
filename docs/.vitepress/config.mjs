import { defineConfig } from 'vitepress'
import { sections } from './catalog.mjs'

const base = process.env.VITEPRESS_BASE || '/'
const languageNames = { py: 'Python', python: 'Python', java: 'Java', markdown: 'Markdown', dotenv: '.env' }

const sidebar = sections.map(section => ({
  text: section.title,
  collapsed: true,
  items: section.chapters.map(([slug, text]) => ({
    text, link: '/' + section.slug + '/' + slug
  }))
}))

// 中文按相邻双字索引，保留报错名、状态码及变量名，使部分短语也能命中。
function tokenize(input) {
  const units = input.toLowerCase().match(/[a-z0-9_]+|[\u3400-\u9fff]+/g) || []
  const tokens = []
  for (const word of units) {
    if (/^[a-z0-9_]/.test(word) || word.length < 2) {
      tokens.push(word)
    } else {
      for (let i = 0; i < word.length - 1; i++) tokens.push(word.slice(i, i + 2))
    }
  }
  return tokens
}

export default defineConfig({
  base,
  lang: 'zh-CN',
  title: 'Java to Agent',
  description: '从 Java 后端到 Agent 应用 · Python、FastAPI、大模型、RAG、MCP、多智能体、生产工程、Java 混合架构、AI Coding 与企业项目实战手册',
  head: [
    ['meta', { name: 'theme-color', content: '#5748cb' }],
    ['link', { rel: 'icon', type: 'image/svg+xml', href: base + 'guide.svg' }]
  ],
  markdown: {
    theme: 'catppuccin-mocha',
    codeTransformers: [{
      preprocess(_, options) {
        // 提亮 Mocha 的注释色，方便阅读示例中的中文说明。
        options.colorReplacements = { '#6c7086': '#9098b5' }
      }
    }],
    lineNumbers: false,
    codeCopyButtonTitle: '复制代码',
    config(md) {
      // 展示引入的文件在示例工程内的位置，避免把本机路径写入网页。
      const fence = md.renderer.rules.fence
      md.renderer.rules.fence = (...args) => {
        const token = args[0][args[1]]
        const path = token.src?.[0]?.replaceAll('\\', '/').match(/\/examples\/(.+)$/)?.[1]
        // 先读取文本块的可选标题。VitePress 渲染时会移除方括号里的内容。
        const title = token.info.match(/^text\s+\[([^\]]+)\]/)?.[1]
        const html = fence(...args).replace(/<span class="lang">([^<]*)<\/span>/, (_, lang) => {
          const label = lang === 'text' ? title || '运行结果' : languageNames[lang] || lang.toUpperCase()
          return '<span class="lang">' + md.utils.escapeHtml(label) + '</span>'
        })
        if (!path) return html
        const caption = '<span class="source-file">' + md.utils.escapeHtml(path) + '</span>'
        // VitePress 从复制按钮后的第二个元素读取代码，文件名应放在按钮前。
        return html.replace('<button ', () => caption + '<button ')
      }
    }
  },
  vite: { server: { fs: { allow: ['..', '.'] } } },
  themeConfig: {
    siteTitle: 'Java to Agent',
    nav: [
      { text: '首页', link: '/', activeMatch: '^/$' },
      { text: '教程目录', link: '/catalog', activeMatch: '^/(catalog|basics/|engineering/|fastapi/|llm/|rag/|agent/|mcp/|multi/|production/|hybrid/|coding/|capstone/)' },
      { text: '问题速查', link: '/reference' },
      { text: '我的学习', link: '/library' },
    ],
    sidebar,
    outline: { label: '本页目录', level: [2, 3] },
    sidebarMenuLabel: '章节目录',
    docFooter: { prev: '上一篇', next: '下一篇' },
    returnToTopLabel: '回到顶部',
    darkModeSwitchLabel: '外观',
    lightModeSwitchTitle: '浅色阅读',
    darkModeSwitchTitle: '深色阅读',
    skipToContentLabel: '跳到正文',
    notFound: {
      title: '没找到这个章节',
      quote: '请通过教程目录或站内搜索定位文章。',
      linkText: '回到首页'
    },
    search: {
      provider: 'local',
      options: {
        disableQueryPersistence: true,
        miniSearch: {
          options: { tokenize },
          searchOptions: { combineWith: 'AND', prefix: true, fuzzy: false }
        },
        translations: {
          button: { buttonText: '搜索教程与问题', buttonAriaLabel: '搜索教程与问题' },
          modal: {
            displayDetails: '切换详情', resetButtonTitle: '清空', backButtonTitle: '返回',
            noResultsText: '没有匹配的结果',
            footer: { selectText: '打开', navigateText: '切换', closeText: '关闭' }
          }
        }
      }
    }
  }
})
