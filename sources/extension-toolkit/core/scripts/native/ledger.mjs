// 公開判定の台帳（docs/releases/<名前>.json）。追記だけのイベントの列から、今の状態を求める。
import { gitBlobs, gitText, gitTree, json, ledgerOf, listDigest, parse, read } from './files.mjs'
import { schemas } from './rules.mjs'
import { validateSchema } from './schema.mjs'

export function readLedger(root, name, report) {
  const where = ledgerOf(name)
  const text = read(root, where)
  if (text === null) return null
  let value
  try { value = parse(text, where) } catch (error) {
    report?.add('LEDGER_SCHEMA', where, error.message)
    return null
  }
  const problems = validateSchema(schemas.ledger, value)
  for (const problem of problems) report?.add('LEDGER_SCHEMA', where, `${problem.path} ${problem.message}`)
  if (problems.length) return null
  if (value.plugin !== name) report?.add('LEDGER_SCHEMA', where, `plugin が ${value.plugin}`)
  if (value.events.some((event, i) => event.seq !== i + 1)) report?.add('LEDGER_SCHEMA', where, '番号が 1 から続いていない')
  return value
}

// 先頭から畳む。state は old（台帳なし）・created・imported・switched。
export function foldLedger(ledger) {
  // published は、一度でも掲載した版。urgent は、実測を後に回した緊急の差し替えと例外の版（設計書 11.4 節）。
  const state = { state: ledger ? 'created' : 'old', frozen: null, source: null, listings: {}, pending: [], releases: [], results: [], published: new Set(), urgent: new Set() }
  for (const event of ledger?.events ?? []) {
    if (event.type === 'imported') Object.assign(state, { state: 'imported', frozen: event.frozen, source: event.source })
    if (event.type === 'switched') {
      Object.assign(state, { state: 'switched', frozen: null })
      for (const { catalog, source } of event.catalogs) state.listings[catalog] = { status: 'listed', source, version: event.version }
      state.published.add(event.version)
    }
    if (event.type === 'withdrawn') for (const catalog of event.catalogs) state.listings[catalog] = event.mode === 'removed' ? { status: 'withdrawn' } : { ...state.listings[catalog], status: 'listed', version: event.version }
    if (event.type === 'withdrawn' && event.mode === 'replaced') {
      state.published.add(event.version)
      state.urgent.add(event.version)
    }
    if (event.type === 'listed') {
      state.listings[event.catalog] = { ...state.listings[event.catalog], status: 'listed', version: event.version }
      state.published.add(event.version)
    }
    if (event.type === 'exception' && event.frozen) state.frozen = event.frozen
    if (event.type === 'exception' && event.version) state.urgent.add(event.version)
    if (event.type === 'release') state.releases.push(event)
    if (event.type === 'pending') state.pending.push({ ...event, approved: false })
    if (event.type === 'approved') for (const item of state.pending) if (event.approves.includes(item.seq)) item.approved = true
    if (event.type === 'test') state.results.push(...event.results.map(result => ({ ...result, seq: event.seq, trees: event.trees ?? {}, version: event.version })))
  }
  return state
}

// 比べる基準のコミットにあった記録が、今の列の先頭と同じであること。
export function checkAppendOnly(root, base, name, ledger, report) {
  const where = ledgerOf(name)
  const text = gitText(root, base, where)
  if (text === null) return 0
  const before = JSON.parse(text).events ?? []
  if (!ledger || before.length > ledger.events.length || before.some((event, i) => JSON.stringify(event) !== JSON.stringify(ledger.events[i]))) report.add('LEDGER_REWRITTEN', where)
  return before.length
}

export function appendEvent(ledger, name, event) {
  const events = ledger?.events ?? []
  const next = { formatVersion: 1, plugin: name, events: [...events, { seq: events.length + 1, ...event }] }
  const problems = validateSchema(schemas.ledger, next)
  if (problems.length) throw Error(`台帳に書けない: ${problems.slice(0, 3).map(problem => `${problem.path} ${problem.message}`).join(' / ')}`)
  return next
}
export const ledgerText = ledger => json(ledger)

// 凍結した旧構成の要約値。Git の blob の内容から求めるので、作業ツリーの改行の設定に左右されない。
export function frozenDigest(root, commit, name) {
  const tree = gitTree(root, commit, `plugins/${name}`)
  if (!tree.length) return null
  const blobs = gitBlobs(root, tree.map(entry => entry.oid))
  return { digest: listDigest(new Map(tree.map(entry => [entry.path, blobs.get(entry.oid)]))), files: tree.length }
}
