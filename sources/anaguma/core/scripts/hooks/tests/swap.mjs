// フックの試験の部品。本番の部品を読み込むときに包んで、一部だけを替える。本番のファイルには、替える手段が無い。
//   home     OS のアカウントのホームの代わりに使う、試験の一時の場所
//   limit    入口が自分で終える上限（ミリ秒）
//   shift    共通処理に渡す締め切りをずらす秒数。入口が動き出した後に、端末の時計が変わった形（正は、時計が戻った形）
//   system   場所の綴りの規則（windows・darwin・posix）。どの OS でも、全部の規則を試す
//   files    共通処理のファイルの読み書きに割り込む（下の weave）
import { registerHooks } from 'node:module'

const hooks = new URL('../', import.meta.url)
const wrappers = new Map(), sources = new Map()
const wrap = (url, changes) => wrappers.set(`swap:${url}`, `export * from ${JSON.stringify(url)}\n${changes}`)

export function swap({ home, limit, shift, system, files }) {
  if (home !== undefined) {
    const entry = new URL('../_shared/launch/entry.mjs', hooks).href
    wrap(entry, `import { realpathSync } from 'node:fs'
import { HookFailure, serve as serveReal } from ${JSON.stringify(entry)}
export function accountHome() {
  try { return realpathSync.native(${JSON.stringify(home)}) } catch { throw new HookFailure('HOME_UNKNOWN') }
}
export const serve = options => serveReal({
  ...options, limitMs: ${Number(limit) || 'options.limitMs'}, handler: (given, until) => options.handler(given, until + ${(Number(shift) || 0) * 1000})
})`)
  }
  // 場所の規則は places.mjs の中の関数も使うので、包まずに、OS を見る式を置き換える。
  if (system) sources.set(new URL('places.mjs', hooks).href, text => [['win32', 'windows'], ['darwin', 'darwin']].reduce((left, [platform, name]) => {
    const parts = left.split(`process.platform === '${platform}'`)
    if (parts.length !== 2) throw Error(`places.mjs の、OS を見る式が 1 つでない: ${platform}`)
    return parts.join(String(system === name))
  }, text))
  if (files) {
    const reads = ['accessSync', 'lstatSync', 'openSync', 'readdirSync', 'readFileSync', 'statSync'], writes = ['appendFileSync', 'mkdirSync', 'mkdtempSync', 'renameSync', 'rmdirSync', 'unlinkSync', 'writeFileSync']
    wrap('node:fs', `import * as real from 'node:fs'
import { weave } from ${JSON.stringify(import.meta.url)}
export const { realpathSync, ${[...reads, ...writes].join(', ')} } = weave(real, ${JSON.stringify({ reads, writes, files })})`)
  }
}

// ファイルの読み書きを包む。files は次の項目を持つ。
//   log      読み書きの順の記録を書く場所（1 行に、関数の名前・成否・場所）
//   stop     この回数だけ書いたところで、プロセスを終える（ホストが途中で打ち切ったときの再現）
//   fail     この綴りを含む場所への書き込みを失敗させる
//   locked   この綴り（区切りは /）で終わるフォルダを、権限の無い形にする。有無と種類は見えるが、一覧と、中のものの読み書きは失敗する
//   meddle   { at, when, path, text } の配列。at 回目の書き込みの前（before）か後（after）に、ほかのプロセスが path へ text を書いた形にする
export function weave(real, { reads, writes, files: { log, stop = Infinity, fail, locked, meddle = [] } }) {
  let count = 0
  const note = (name, done, path) => { if (log) real.appendFileSync(log, `${name} ${done ? 'ok' : 'failed'} ${String(path).replaceAll('\\', '/')}\n`) }
  const meet = when => { for (const { path, text } of meddle.filter(item => item.at === count && item.when === when)) real.writeFileSync(path, text) }
  const watched = (name, before, after) => (...values) => {
    before(values)
    let done = false
    try {
      const result = real[name](...values)
      done = true
      return result
    } finally { note(name, done, name === 'renameSync' ? values[1] : values[0]); if (done) after() }
  }
  const refuse = when => { if (when) throw Object.assign(Error('試験の失敗'), { code: 'EACCES' }) }
  const inside = (name, values) => locked && values.filter(value => typeof value === 'string').map(value => value.replaceAll('\\', '/'))
    .some(path => path.includes(`${locked}/`) || (path.endsWith(locked) && ['accessSync', 'openSync', 'readdirSync'].includes(name)))
  const reading = name => watched(name, values => refuse(inside(name, values)), () => {})
  const writing = name => watched(name, values => {
    if (count >= stop) process.exit(0)
    refuse(inside(name, values) || (fail && values.some(value => typeof value === 'string' && value.includes(fail))))
    count++
    meet('before')
  }, () => meet('after'))
  const realpathSync = Object.assign(reading('realpathSync'), { native: path => { note('realpathSync', true, path); return real.realpathSync.native(path) } })
  return { realpathSync, ...Object.fromEntries([...reads.map(name => [name, reading(name)]), ...writes.map(name => [name, writing(name)])]) }
}

registerHooks({
  resolve(specifier, context, next) {
    const place = next(specifier, context)
    // 替えるのは、本番の入口と共通処理が読み込むものだけ（包みの中からの読み込みは、元の部品へ通す）
    if (!wrappers.has(`swap:${place.url}`) || !/^file:.*\/(?:scripts\/(?:hooks|entry)\/[a-z_]+|hooks\/run)\.mjs$/.test(context.parentURL ?? '')) return place
    return { url: `swap:${place.url}`, format: 'module', shortCircuit: true }
  },
  load(url, context, next) {
    if (wrappers.has(url)) return { format: 'module', source: wrappers.get(url), shortCircuit: true }
    const loaded = next(url, context)
    return sources.has(url) ? { ...loaded, source: sources.get(url)(loaded.source.toString()) } : loaded
  }
})
