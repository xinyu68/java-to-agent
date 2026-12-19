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
      if (dir === root && item.name === 'data') continue
      collect(path)
    } else if (item.isFile()) {
      const key = relative(root, path).split(sep).join('/')
      if (!include.test(item.name) && !['compose.yaml', 'production/Dockerfile.dockerignore'].includes(key)) continue
      files['document-workshop/' + key] = new Uint8Array(readFileSync(path))
    }
  }
}

collect(root)
mkdirSync(target, { recursive: true })
writeFileSync(join(target, 'workshop.zip'), zipSync(files))
console.log('打包教学工程，共', Object.keys(files).length, '个文件')
