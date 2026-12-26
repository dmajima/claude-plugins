// Read-only. Only direct task directories and their progress files are inspected.
import { execFileSync } from 'node:child_process'
import { lstatSync, readFileSync, readdirSync, realpathSync } from 'node:fs'
import { join, resolve } from 'node:path'
import { parseArgs } from 'node:util'

function count(value) {
  if (!/^(0|[1-9]\d{0,7})$/.test(value)) throw Error('Expected a nonnegative integer up to 8 digits')
  return Number(value)
}

function validName(name) {
  const match = /^(\d{4})(\d\d)(\d\d)_(?!00)\d\d_[\p{L}\p{N}][\p{L}\p{N}_.-]*$/u.exec(name)
  if (!match || name.endsWith('.')) return false
  const date = match.slice(1).join('-')
  const time = Date.parse(date)
  return Number.isFinite(time) && new Date(time).toISOString().startsWith(date)
}

function plain(path, stat) {
  return !stat.isSymbolicLink() && realpathSync.native(path) === path
}

function workRoot(input) {
  const root = input ?? execFileSync('git', ['rev-parse', '--show-toplevel'], { encoding: 'utf8' }).trim()
  if (!root) throw Error('Specify --root')
  let path = resolve(root)
  for (const part of ['', '.agent', '.local', 'work']) {
    path = join(path, part)
    const stat = lstatSync(path, { throwIfNoEntry: false })
    if (!stat && part) return null
    if (!stat?.isDirectory() || !plain(path, stat)) throw Error('Missing root or unexpected work path')
  }
  return path
}

function lastStatus(text) {
  let status, fence
  for (const line of text.split(/\r?\n/)) {
    if (fence) {
      if (line.trim().startsWith(fence) && !line.trim().slice(fence.length).trim()) fence = null
      continue
    }
    fence = /^ {0,3}(`{3,}|~{3,})/.exec(line)?.[1]
    if (/^- 状態/.test(line)) status = /^- 状態[\t 　]+(.+)$/.exec(line)?.[1].trim()
  }
  return fence ? undefined : status
}

function inspect(task, cutoff) {
  const stat = lstatSync(task)
  if (!stat.isDirectory() || !plain(task, stat)) return { reason: 'unsafe-path' }
  const entries = readdirSync(task, { withFileTypes: true })
  if (entries.some(e => e.isSymbolicLink())) return { reason: 'unsafe-path' }
  if (entries.some(e => /(?:^|[._-])(?:lock|draft|conflict)(?:$|[._-])/i.test(e.name))) {
    return { reason: 'lock-or-draft' }
  }
  const progress = join(task, 'progress.md')
  const s = lstatSync(progress, { throwIfNoEntry: false })
  if (!s) return { reason: 'missing-progress' }
  if (!s.isFile() || s.nlink !== 1 || s.size > 1024 * 1024 || !plain(progress, s)) return { reason: 'unsafe-progress' }
  const text = new TextDecoder('utf-8', { fatal: true }).decode(readFileSync(progress))
  const status = lastStatus(text)
  if (status !== '完了') {
    const reason = new Map([['進行中', 'active'], ['保留', 'paused'], ['引き継ぎ待ち', 'handoff']]).get(status)
    return { reason: reason ?? 'unknown-status' }
  }
  return s.mtimeMs < cutoff ? { mtime: s.mtimeMs } : { reason: 'recent' }
}

function preview() {
  const { values } = parseArgs({ options: {
    root: { type: 'string' }, days: { type: 'string', default: '30' },
    'keep-recent': { type: 'string', default: '0' }, 'dry-run': { type: 'boolean' },
    'active-session-minutes': { type: 'string', default: '5' }
  } })
  const days = count(values.days)
  const keep = count(values['keep-recent'])
  const minutes = count(values['active-session-minutes'])
  if (minutes < 5) throw Error('Minimum protection is 5 minutes')
  const cutoff = Date.now() - Math.max(minutes * 60_000, days * 86_400_000)
  const work = workRoot(values.root)
  const result = { dryRun: true, candidates: [], protected: [] }
  if (!work) return result
  const eligible = []
  for (const name of readdirSync(work).sort()) {
    if (!validName(name)) continue
    let item
    try { item = inspect(join(work, name), cutoff) }
    catch { item = { reason: 'unreadable' } }
    if (item.reason) result.protected.push({ name, reason: item.reason })
    else eligible.push({ name, mtime: item.mtime })
  }
  eligible.sort((a, b) => b.mtime - a.mtime)
  for (const [index, { name }] of eligible.entries()) {
    if (index < keep) result.protected.push({ name, reason: 'keep-recent' })
    else result.candidates.push(name)
  }
  return result
}

try { console.log(JSON.stringify(preview(), null, 2)) }
catch (e) {
  console.error(e.message)
  process.exitCode = 1
}
