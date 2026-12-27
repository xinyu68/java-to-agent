import { mkdirSync, readFileSync, readdirSync, writeFileSync } from 'node:fs'
import { join, relative, sep } from 'node:path'
import { fileURLToPath } from 'node:url'
import { zipSync } from 'fflate'

const root = fileURLToPath(new URL('../examples/', import.meta.url))
const target = fileURLToPath(new URL('../docs/public/', import.meta.url))
const files = {}
const include = /(?:\.(?:py|md|toml|lock)|^requirements\.txt|^Dockerfile|^\.dockerignore)$/

function collect(dir) {
  for (const item of readdirSync(dir, { withFileTypes: true })) {
    const path = join(dir, item.name)
    if (item.isDirectory() && !item.name.startsWith('.') && item.name !== '__pycache__') {
      if (item.name === 'data' || item.name === 'target') continue
      collect(path)
    } else if (item.isFile()) {
      const key = relative(root, path).split(sep).join('/')
      const java = /^(?:hybrid\/(?:business|ai)|coding\/(?:history|receipts)\/java)\/(?:pom\.xml|src\/(?:main|test)\/(?:java\/.+\.java|resources\/application\.properties))$/
      const capstone = /^reconcile\/(?:java\/(?:pom\.xml|src\/main\/java\/lab\/LedgerService\.java)|ui\/(?:index\.html|app\.js|desk\.css)|compose\.yaml|sample\.csv|Dockerfile\.dockerignore)$/
      const extra = ['compose.yaml', 'production/Dockerfile.dockerignore', 'hybrid/compose.yaml', 'hybrid/Dockerfile.dockerignore',
        'extension/compose.yaml', 'extension/Dockerfile.dockerignore',
        'hybrid/ai/src/test/resources/rules-512.json', 'coding/receipts/java/src/test/resources/j1.json']
      if (!include.test(item.name) && !java.test(key) && !extra.includes(key) && !capstone.test(key)) continue
      files['document-workshop/' + key] = new Uint8Array(readFileSync(path))
    }
  }
}

collect(root)
// 只放行仓库中的两份教学输入。其他 data 目录可能含读者的本地练习。
for (const name of ['guide.md', 'index.md']) {
  files['document-workshop/basics/data/' + name] = new Uint8Array(readFileSync(join(root, 'basics/data', name)))
}
// 打包固定版本的本地 Vue 运行时，读者无需安装 Node 或联网拉取脚本。
for (const [source, name] of [['dist/vue.global.prod.js', 'vue.global.prod.js'], ['LICENSE', 'vue.LICENSE']]) {
  const contents = readFileSync(new URL('../node_modules/vue/' + source, import.meta.url))
  files['document-workshop/reconcile/ui/' + name] = new Uint8Array(contents)
  writeFileSync(join(root, 'reconcile/ui', name), contents)
}
mkdirSync(target, { recursive: true })
writeFileSync(join(target, 'workshop.zip'), zipSync(files))
console.log('打包教学工程，共', Object.keys(files).length, '个文件')
