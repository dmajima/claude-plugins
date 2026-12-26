// 公開判定の台帳（docs/releases/<名前>.json）。追記だけのイベントの列から、今の状態を求める。
import { gitBlobs, gitText, gitTree, json, ledgerOf, listDigest, parse, read } from './files.mjs'
import { schemas } from './rules.mjs'
import { validateSchema } from './schema.mjs'

// 暦にある日付か。Schema は、桁と範囲しか見ない（2 月 30 日も通る）。
const isDay = text => { const day = text.slice(0, 10); const time = new Date(`${day}T00:00:00Z`); return !Number.isNaN(time.getTime()) && time.toISOString().startsWith(day) }

// Schema に合わない所。記録は、種類ごとの形で調べ直して、足りない項目まで示す。
function problemsOf(value) {
  const days = (Array.isArray(value.events) ? value.events : []).flatMap((event, i) => ['at', 'due'].filter(key => typeof event?.[key] === 'string' && !isDay(event[key])).map(key => ({ path: `/events/${i}/${key}`, message: '暦に無い日付' })))
  return [...days, ...validateSchema(schemas.ledger, value).flatMap(problem => {
    const index = /^\/events\/(\d+)$/.exec(problem.path)?.[1]
    const event = value.events?.[index]
    if (problem.keyword !== 'oneOf' || !Object.hasOwn(schemas.ledger.$defs, event?.type)) return [problem]
    const found = validateSchema({ $ref: `#/$defs/${event.type}`, $defs: schemas.ledger.$defs }, event)
    return found.length ? found.map(item => ({ ...item, path: `/events/${index}${item.path === '/' ? '' : item.path}` })) : [problem]
  })]
}

// 無ければ null。読めなければ、report に書いて null を返す。report が無ければ止まる（無いものとして扱うと、次の記録で履歴が消える）。
export function readLedger(root, name, report) {
  const where = ledgerOf(name)
  const text = read(root, where)
  if (text === null) return null
  const problems = []
  let value = null
  try { value = parse(text, where) } catch (error) { problems.push(error.message) }
  if (value) {
    problems.push(...problemsOf(value).map(problem => `${problem.path} ${problem.message}`))
    if (!problems.length) {
      if (value.plugin !== name) problems.push(`plugin が ${value.plugin}`)
      if (value.events.some((event, i) => event.seq !== i + 1)) problems.push('番号が 1 から続いていない')
    }
  }
  if (!problems.length) return value
  if (!report) throw Object.assign(Error(`台帳を読めないので、止めた: ${where}（${problems.slice(0, 3).join(' / ')}）`), { code: 'LEDGER_SCHEMA' })
  for (const problem of problems) report.add('LEDGER_SCHEMA', where, problem)
  return null
}

// 訂正できる記録。取り込み・切替・掲載停止は、ファイルを変えた操作の記録なので、訂正では無かったことにできない。
export const correctable = ['release', 'test', 'pending', 'approved', 'listed', 'exception']

// 記録の順の決まり（設計書 11.1 節）。切替済みを旧構成へ戻さない。取り込みと新規の作成は、混ぜない。
const orders = {
  created: state => state === null,
  imported: state => state === null || state === 'imported',
  switched: state => state === 'imported'
}

// 先頭から畳む。state は old（台帳なし）・created・imported・switched。
export function foldLedger(ledger) {
  // published は、一度でも掲載した版と、その内容（分からなければ null）。urgent は、実測を後に回した緊急の差し替えと例外（設計書 11.4 節）。
  // 差し替えの basis は、戻し先の内容。problems は、順の決まりに合わない記録。訂正（correction）された記録は、無かったものとして数える。
  const state = { state: ledger ? 'created' : 'old', frozen: null, source: null, listings: {}, pending: [], results: [], published: new Map(), urgent: [], problems: [] }
  const releases = new Map() // まだ掲載していない版の記録は、後のもので置き換わる
  const events = ledger?.events ?? []
  const withdrawn = new Set(events.filter(event => event.type === 'correction').map(event => event.corrects))
  let known = null
  for (const event of events) {
    if (withdrawn.has(event.seq) && correctable.includes(event.type)) continue
    if (orders[event.type]) {
      if (!orders[event.type](known)) state.problems.push(`${event.seq} 番の ${event.type} が、${known} の後にある`)
      known = event.type
    }
    if (event.type === 'imported') Object.assign(state, { state: 'imported', frozen: event.frozen, source: event.source })
    if (event.type === 'switched') {
      Object.assign(state, { state: 'switched', frozen: null })
      for (const { catalog, source } of event.catalogs) state.listings[catalog] = { status: 'listed', source, version: event.version }
      state.published.set(event.version, event.trees)
    }
    if (event.type === 'withdrawn') for (const catalog of event.catalogs) state.listings[catalog] = event.mode === 'removed' ? { status: 'withdrawn', tree: event.trees?.[catalog] } : { ...state.listings[catalog], status: 'listed', version: event.version }
    if (event.type === 'withdrawn' && event.mode === 'replaced') {
      state.published.set(event.version, event.trees)
      state.urgent.push({ version: event.version, trees: event.trees, due: event.due, basis: event.basis ?? {} })
    }
    if (event.type === 'listed') {
      state.listings[event.catalog] = { ...state.listings[event.catalog], status: 'listed', version: event.version }
      if (!state.published.has(event.version)) state.published.set(event.version, releases.get(event.version) ?? null)
    }
    if (event.type === 'exception' && event.frozen) state.frozen = event.frozen
    // 例外で実測を後に回せるのは、そのとき掲載していた配布先だけ（設計書 11.4 節）。一度も掲載していないものは、実測が先。
    if (event.type === 'exception' && event.version) state.urgent.push({ version: event.version, trees: Object.fromEntries(Object.entries(event.trees).filter(([target]) => state.listings[target]?.status === 'listed')), due: event.due })
    if (event.type === 'release') releases.set(event.version, Object.fromEntries(Object.entries(event.outputs).map(([target, output]) => [target, output.tree])))
    if (event.type === 'pending') state.pending.push(event)
    if (event.type === 'test') state.results.push(...event.results.map(result => ({ ...result, seq: event.seq, trees: event.trees ?? {}, version: event.version })))
  }
  return state
}

// 比べる基準のコミットにあった記録が、今の列の先頭と同じであること。
export function checkAppendOnly(root, base, name, ledger, report) {
  const where = ledgerOf(name)
  const text = gitText(root, base, where)
  if (text === null) return 0
  let before
  try { before = JSON.parse(text).events ?? [] } catch { throw Object.assign(Error('基準の台帳が、JSON として読めない'), { code: 'GIT_UNREADABLE' }) }
  if (!ledger || before.length > ledger.events.length || before.some((event, i) => JSON.stringify(event) !== JSON.stringify(ledger.events[i]))) report.add('LEDGER_REWRITTEN', where)
  return before.length
}

export function appendEvent(ledger, name, event) {
  const events = ledger?.events ?? []
  const next = { formatVersion: 1, plugin: name, events: [...events, { seq: events.length + 1, ...event }] }
  const problems = problemsOf(next)
  if (problems.length) throw Error(`台帳に書けない: ${problems.slice(0, 3).map(problem => `${problem.path} ${problem.message}`).join(' / ')}`)
  return next
}
export const ledgerText = ledger => json(ledger)
export const treesOf = outputs => Object.fromEntries(outputs.map(({ target, tree }) => [target, tree]))

// 凍結した旧構成の要約値。Git の blob の内容から求めるので、作業ツリーの改行の設定に左右されない。
export function frozenDigest(root, commit, name) {
  const tree = gitTree(root, commit, `plugins/${name}`)
  if (!tree.length) return null
  const blobs = gitBlobs(root, tree.map(entry => entry.oid))
  return { digest: listDigest(new Map(tree.map(entry => [entry.path, blobs.get(entry.oid)]))), files: tree.length }
}
