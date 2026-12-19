// Only a selected session. Never emit prompt, tool input, paths or parser errors.
import { createReadStream, lstatSync, readdirSync, realpathSync } from 'node:fs'
import { createInterface } from 'node:readline'
import { join, resolve } from 'node:path'
import { homedir } from 'node:os'
import { parseArgs } from 'node:util'
import { spawnSync } from 'node:child_process'

const check = value => { if (!value) throw Error('Invalid usage input') }
const number = n => { check(Number.isSafeInteger(n) && n >= 0); return n }
const fields = ['input_uncached', 'cache_write', 'cache_read', 'output']
const empty = () => Object.fromEntries(fields.map(k => [k, 0]))
const sum = values => number(fields.reduce((a, k) => a + values[k], 0))
const uuid = /^[\da-f]{8}(?:-[\da-f]{4}){3}-[\da-f]{12}$/i

function regular(path, file) {
  const st = lstatSync(path)
  check(!st.isSymbolicLink() && realpathSync.native(path) === path &&
    (file ? st.isFile() && st.nlink === 1 : st.isDirectory()))
  return path
}

function locate(host, id) {
  const codex = host === 'codex'
  const home = codex ? process.env.CODEX_HOME || join(homedir(), '.codex')
    : process.env.CLAUDE_CONFIG_DIR || join(homedir(), '.claude')
  const root = regular(join(resolve(home), codex ? 'sessions' : 'projects'))
  const hits = []
  function visit(path, depth) {
    for (const entry of readdirSync(path, { withFileTypes: true })) {
      if (entry.isSymbolicLink()) continue
      const target = join(path, entry.name)
      if (depth && entry.isDirectory() && (!codex || (depth === 3 ? /^\d{4}$/ : /^\d{2}$/).test(entry.name))) {
        visit(regular(target), depth - 1)
      } else if (!depth && (codex ? entry.name.startsWith('rollout-') &&
          entry.name.endsWith('-' + id + '.jsonl') : entry.name === id + '.jsonl')) {
        hits.push(regular(target, true))
      }
    }
  }
  visit(root, codex ? 3 : 1)
  check(hits.length === 1)
  return hits[0]
}

async function aggregate(path, host, id, titleRequested) {
  const total = empty(), models = new Map(), calls = new Set()
  let requests = 0, search = 0, fetch = 0, model, first, last, custom, auto
  const input = createReadStream(path, { encoding: 'utf8' })
  const lines = createInterface({ input, crlfDelay: Infinity })
  try {
    for await (const line of lines) {
      if (!line.trim()) continue
      const row = JSON.parse(line)
      let counts
      if (host === 'codex') {
        const p = row.payload
        if (row.type === 'session_meta' && p?.id) check(p.id === id)
        if (row.type === 'turn_context') model = p?.model
        if (row.type === 'response_item' && p?.type === 'web_search_call' &&
            (!p.id || !calls.has(p.id))) {
          if (p.id) calls.add(p.id)
          if (p.action?.type === 'open_page') fetch++
          else search++
        }
        if (row.type !== 'event_msg' || p?.type !== 'token_count' || !p.info) continue
        // Codex input includes cached tokens. Reasoning is included in output.
        // Token_count may repeat the same cumulative snapshot on rate-limit changes.
        const t = p.info.total_token_usage
        const cache = number(t.cached_input_tokens ?? 0)
        const cumulative = { input_uncached: number(number(t.input_tokens) - cache),
          cache_write: 0, cache_read: cache, output: number(t.output_tokens) }
        counts = Object.fromEntries(fields.map(k => [k, number(cumulative[k] - total[k])]))
        if (!sum(counts)) continue
      } else {
        if (row.sessionId) check(row.sessionId === id)
        if (titleRequested && row.type === 'custom-title') custom = row.customTitle
        if (titleRequested && row.type === 'ai-title') auto = row.aiTitle
        if (row.type !== 'assistant' || !row.message?.usage) continue
        const { usage: u } = row.message
        model = row.message.model
        counts = { input_uncached: number(u.input_tokens), cache_write: number(u.cache_creation_input_tokens ?? 0),
          cache_read: number(u.cache_read_input_tokens ?? 0), output: number(u.output_tokens) }
        search = number(search + number(u.server_tool_use?.web_search_requests ?? 0))
        fetch = number(fetch + number(u.server_tool_use?.web_fetch_requests ?? 0))
      }
      const key = typeof model === 'string' && /^[a-zA-Z0-9._:/-]{1,100}$/.test(model) ? model : 'unknown'
      const part = models.get(key) ?? empty()
      for (const k of fields) {
        total[k] = number(total[k] + counts[k])
        part[k] += counts[k]
      }
      models.set(key, part)
      const time = new Date(row.timestamp).toISOString()
      first ??= time
      last = time
      requests++
    }
  } finally { input.destroy() }
  check(requests)
  const result = { host, id, first, last, requests, ...total, total: sum(total), search, fetch,
    models: Object.fromEntries(models) }
  if (titleRequested && typeof (custom || auto) === 'string') {
    result.title = (custom || auto).replace(/[\p{C}\p{Zl}\p{Zp}]/gu, ' ').slice(0, 100)
  }
  return result
}

function report(r) {
  return [
    '── ' + r.host + ' Session Usage ──', r.title, r.id, r.first + ' – ' + r.last,
    (r.host === 'codex' ? 'Usage deltas' : 'Assistant records') + '  ' + r.requests,
    ...fields.map(k => k.padEnd(16) + (r[k] / 1000).toFixed(1) + 'k  (' +
      (r[k] * 100 / (r.total || 1)).toFixed(1) + '%)'),
    'Total  ' + r.total, ...Object.entries(r.models).map(([key, value]) => key + '  ' + sum(value)),
    r.search ? 'Web search  ' + r.search : '', r.fetch ? 'Web fetch  ' + r.fetch : ''
  ].filter(Boolean).join('\n')
}

function copy(text) {
  const args = process.platform === 'win32' ? [['clip.exe']] : process.platform === 'darwin'
    ? [['pbcopy']] : [['wl-copy'], ['xclip', '-selection', 'clipboard'], ['xsel', '-b', '-i']]
  for (const [cmd, ...options] of args) {
    const r = spawnSync(cmd, options, { timeout: 5000, stdio: ['pipe', 'ignore', 'ignore'],
      input: Buffer.from(text, process.platform === 'win32' ? 'utf16le' : 'utf8') })
    if (r.status === 0) return
    if (r.error?.code !== 'ENOENT') break
  }
  throw Error('Clipboard unavailable')
}

try {
  const { values: a, tokens } = parseArgs({ tokens: true, options: {
    host: { type: 'string' }, 'session-id': { type: 'string' }, 'show-title': { type: 'boolean' },
    csv: { type: 'boolean' }, json: { type: 'boolean' }, copy: { type: 'boolean' }
  } })
  const options = tokens.filter(t => t.kind === 'option').map(t => t.name)
  check(new Set(options).size === options.length)
  check(['codex', 'claude'].includes(a.host) && [a.csv, a.json, a.copy].filter(Boolean).length <= 1)
  const id = a['session-id'] ?? (a.host === 'codex' ? process.env.CODEX_THREAD_ID : process.env.CLAUDE_CODE_SESSION_ID)
  check(uuid.test(id))
  const result = await aggregate(locate(a.host, id), a.host, id, a['show-title'])
  if (a.copy) { copy(report(result)); console.log('Copied') }
  else if (a.csv) console.log(fields.join(',') + '\n' + fields.map(k => result[k]).join(','))
  else console.log(a.json ? JSON.stringify(result) : report(result))
} catch {
  console.error('Cannot report. Check session ID, selected host, log format or clipboard.')
  process.exitCode = 1
}
