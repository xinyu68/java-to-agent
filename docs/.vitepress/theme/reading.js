import { reactive } from 'vue'
import { chapters } from '../catalog.mjs'

export const reading = reactive({ last: '', saved: [], done: [], temporary: false })
const storageKey = 'java-to-agent.reading.v1'

export function restore() {
  try {
    const values = JSON.parse(localStorage.getItem(storageKey) || '{}')
    const valid = link => chapters.some(chapter => chapter.link === link)
    reading.last = valid(values.last) ? values.last : ''
    for (const name of ['saved', 'done']) {
      reading[name] = Array.isArray(values[name]) ? values[name].filter(valid) : []
    }
  } catch {
    reading.temporary = true
  }
}

function persist() {
  try {
    localStorage.setItem(storageKey, JSON.stringify(reading))
  } catch {
    reading.temporary = true
  }
}

export function remember(link) {
  if (!link) return
  reading.last = link
  persist()
}

export function toggle(kind, link) {
  const items = reading[kind]
  const index = items.indexOf(link)
  if (index < 0) items.push(link)
  else items.splice(index, 1)
  persist()
}
