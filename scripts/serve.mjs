import { createReadStream, existsSync, statSync } from 'node:fs'
import { createServer } from 'node:http'
import { extname, resolve, sep } from 'node:path'
import { fileURLToPath } from 'node:url'
import { spawn } from 'node:child_process'

const root = resolve(fileURLToPath(new URL('../docs/.vitepress/dist/', import.meta.url)))
const port = 4177
const address = 'http://127.0.0.1:' + port + '/'
const types = {
  '.css': 'text/css', '.js': 'text/javascript', '.html': 'text/html',
  '.woff2': 'font/woff2', '.json': 'application/json', '.svg': 'image/svg+xml',
  '.png': 'image/png', '.zip': 'application/zip', '.ico': 'image/x-icon'
}
if (!existsSync(resolve(root, 'index.html'))) throw new Error('请先构建本地教程')

function ready() {
  console.log(address)
  if (process.argv.includes('--open')) {
    spawn('rundll32.exe', ['url.dll,FileProtocolHandler', address],
      { detached: true, stdio: 'ignore', windowsHide: true }).unref()
  }
}

const server = createServer((req, res) => {
  res.setHeader('X-Local-Guide', 'java-to-agent')
  res.setHeader('Cache-Control', 'no-cache')
  try {
    if (req.method !== 'GET' && req.method !== 'HEAD') return res.writeHead(405).end()
    const url = new URL(req.url, address)
    const path = decodeURIComponent(url.pathname)
    let file = resolve(root, '.' + path)
    if (file !== root && !file.startsWith(root + sep)) return res.writeHead(403).end()
    if (path.endsWith('/')) file = resolve(file, 'index.html')
    else if (!extname(file)) file += '.html'
    let status = 200
    if (!statSync(file, { throwIfNoEntry: false })?.isFile()) {
      file = resolve(root, '404.html')
      status = 404
    }
    res.writeHead(status, { 'Content-Type': types[extname(file)] || 'application/octet-stream' })
    if (req.method === 'HEAD') return res.end()
    createReadStream(file).on('error', () => res.destroy()).pipe(res)
  } catch {
    res.writeHead(400).end()
  }
})
server.on('error', async error => {
  if (error.code === 'EADDRINUSE') {
    const response = await fetch(address, { method: 'HEAD', signal: AbortSignal.timeout(2000) })
    if (response.headers.get('X-Local-Guide') === 'java-to-agent') return ready()
  }
  throw error
})
server.listen(port, '127.0.0.1', ready)
