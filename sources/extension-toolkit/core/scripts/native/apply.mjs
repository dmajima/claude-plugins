// 変更をまとめて適用する。元の内容を確かめてから書き、途中で失敗したら自分の変更だけを戻す。
// 強制終了に備えて、書く前の内容と変更の一覧を .agent/.local/plugins/extension-toolkit/apply/ に残す。
import { randomUUID, createHash } from 'node:crypto'
import { closeSync, existsSync, fsyncSync, mkdirSync, openSync, readdirSync, readFileSync, renameSync, rmdirSync, rmSync, unlinkSync, writeFileSync } from 'node:fs'
import { hostname } from 'node:os'
import { dirname, join } from 'node:path'
import { inside, json, readBytes, sha256, tryGit } from './files.mjs'

export const workArea = '.agent/.local/plugins/extension-toolkit/apply'
const machine = () => createHash('sha256').update(hostname()).digest('hex').slice(0, 12)
const pause = ms => Atomics.wait(new Int32Array(new SharedArrayBuffer(4)), 0, 0, ms)
const digestOf = data => data === null ? null : sha256(data)

// Windows では、ウイルス検査などがファイルを掴んで、少しの間だけ失敗することがある。
function patiently(work) {
  for (let tries = 1; ; tries++) {
    try { return work() } catch (error) {
      if (!['EPERM', 'EACCES', 'EBUSY'].includes(error.code) || tries >= 8) throw error
      pause(40 * tries)
    }
  }
}

// 書きかけは作業域に置く。名前を変える直前に止まっても、対象のディレクトリに残らず、recover が片付ける。
function writeAtomic(root, path, data) {
  const full = inside(root, path)
  mkdirSync(dirname(full), { recursive: true })
  const drafts = inside(root, `${workArea}/drafts`)
  mkdirSync(drafts, { recursive: true })
  const draft = join(drafts, randomUUID())
  try {
    const descriptor = openSync(draft, 'wx', 0o644)
    try {
      writeFileSync(descriptor, data)
      fsyncSync(descriptor)
    } finally { closeSync(descriptor) }
    patiently(() => renameSync(draft, full))
  } catch (error) {
    try { unlinkSync(draft) } catch { /* 作る前の失敗 */ }
    throw error
  }
}

function put(root, path, data) {
  if (data !== null) return writeAtomic(root, path, data)
  patiently(() => unlinkSync(inside(root, path)))
  // 空になったディレクトリを、上へたどって消す。直下の 1 段目は残す。
  for (let folder = path.split('/').slice(0, -1); folder.length > 1; folder = folder.slice(0, -1)) {
    const full = inside(root, folder.join('/'))
    if (!existsSync(full) || readdirSync(full).length) break
    patiently(() => rmdirSync(full))
  }
}

const running = pid => { try { process.kill(pid, 0); return true } catch (error) { return error.code === 'EPERM' } }

function readOwner(root) {
  try { return JSON.parse(readFileSync(join(inside(root, workArea), 'lock', 'owner.json'), 'utf8')) } catch { return null }
}

function lock(root, operation) {
  const area = inside(root, workArea)
  mkdirSync(area, { recursive: true })
  const folder = join(area, 'lock')
  try { mkdirSync(folder) } catch (error) {
    if (error.code !== 'EEXIST') throw error
    const owner = readOwner(root)
    throw Object.assign(Error(`ほかの操作が動いているか、前の操作が途中で終わっている: ${owner ? `${owner.operation}（プロセス ${owner.pid}、${owner.startedAt}）` : '所有者の記録なし'}。動いていなければ recover を使う`), { code: 'LOCKED' })
  }
  writeFileSync(join(folder, 'owner.json'), json({ operation, pid: process.pid, machine: machine(), startedAt: new Date().toISOString() }))
  return () => rmSync(folder, { recursive: true, force: true })
}

function clear(root) {
  const area = inside(root, workArea)
  rmSync(join(area, 'journal.json'), { force: true })
  rmSync(join(area, 'before'), { recursive: true, force: true })
  rmSync(join(area, 'drafts'), { recursive: true, force: true })
}

function restore(root, changes) {
  const conflicts = []
  for (const { path, before, after } of [...changes].reverse()) {
    try {
      const now = digestOf(readBytes(root, path))
      if (now === digestOf(before)) continue
      if (now !== after) conflicts.push(path)
      else put(root, path, before)
    } catch { conflicts.push(path) }
  }
  return conflicts
}

// changes は [{ path, before, after }]（内容は Buffer か null）。before は計画したときの内容。
// onStep は試験が途中の失敗を起こすための差し込み口で、コマンドからは渡せない。
export function applyChanges(root, operation, changes, { onStep = () => {} } = {}) {
  const wanted = changes.filter(({ before, after }) => !(before === null && after === null) && !(before && after && before.equals(after)))
  if (!wanted.length) return { written: [], ignored: true }
  const release = lock(root, operation)
  let finished = false
  try {
    const area = inside(root, workArea)
    if (existsSync(join(area, 'journal.json'))) throw Object.assign(Error('前の操作の変更一覧が残っている。recover で戻してから、やり直す'), { code: 'JOURNAL_PENDING' })
    const conflict = path => Object.assign(Error(`計画の後に変わっている: ${path}`), { code: 'PLAN_CONFLICT' })
    for (const { path, before } of wanted) if (digestOf(readBytes(root, path)) !== digestOf(before)) throw conflict(path)
    mkdirSync(join(area, 'before'), { recursive: true })
    const journal = wanted.map(({ path, before, after }, i) => {
      const backup = before === null ? null : `before/${String(i + 1).padStart(6, '0')}`
      if (backup) writeFileSync(join(area, backup), before, { flag: 'wx' })
      return { path, before: digestOf(before), after: digestOf(after), backup }
    })
    writeAtomic(root, `${workArea}/journal.json`, Buffer.from(json({ formatVersion: 1, operation, startedAt: new Date().toISOString(), changes: journal })))
    const done = []
    try {
      for (const [i, { path, before, after }] of wanted.entries()) {
        onStep(i, path)
        if (digestOf(readBytes(root, path)) !== digestOf(before)) throw conflict(path)
        done.push({ path, before, after: digestOf(after) })
        put(root, path, after)
      }
    } catch (error) {
      const conflicts = restore(root, done)
      if (!conflicts.length) clear(root)
      else error.message += `。戻せなかったファイル（前の内容は ${workArea}/before に残した）: ${conflicts.join('、')}`
      throw error
    }
    clear(root)
    finished = true
    const ignored = tryGit(root, 'check-ignore', '-q', '--no-index', '--', '.agent/.local/') !== null
    return { written: wanted.map(({ path, after }) => ({ path, action: after === null ? 'delete' : 'write' })), ignored }
  } finally {
    release()
    // 自分が使い終わった空のディレクトリを残さない。ほかの内容があれば、そこで止まる。
    if (finished) for (let folder = workArea; folder; folder = folder.split('/').slice(0, -1).join('/')) { try { rmdirSync(inside(root, folder)) } catch { break } }
  }
}

// 強制終了で残った変更を戻す。人が後から直したファイルには触れず、残りとして知らせる。
// acceptCurrent は、そのファイルを今の内容のまま認めて、残りを戻して片付ける。
export function recover(root, { apply = false, confirmed = false, acceptCurrent = false } = {}) {
  const area = inside(root, workArea)
  const owner = readOwner(root)
  const alive = owner && owner.machine === machine() && running(owner.pid)
  const unknown = existsSync(join(area, 'lock')) && (!owner || owner.machine !== machine())
  if (alive) throw Object.assign(Error(`操作がまだ動いている: ${owner.operation}（プロセス ${owner.pid}）`), { code: 'LOCKED' })
  if (unknown && !confirmed) throw Object.assign(Error('ロックの所有者を確かめられない。動いている操作が無いことを利用者が確かめたら、--confirmed を付ける'), { code: 'LOCKED' })
  const text = existsSync(join(area, 'journal.json')) ? readFileSync(join(area, 'journal.json'), 'utf8') : null
  const journal = text ? JSON.parse(text) : { operation: owner?.operation ?? null, changes: [] }
  const plan = journal.changes.map(change => {
    const now = digestOf(readBytes(root, change.path))
    return { ...change, state: now === change.before ? 'unchanged' : now === change.after ? 'restore' : 'conflict' }
  })
  if (!apply) return { operation: journal.operation, plan, applied: false }
  const conflicts = restore(root, plan.filter(({ state }) => !(acceptCurrent && state === 'conflict')).map(({ path, after, backup }) => ({ path, after, before: backup ? readFileSync(join(area, backup)) : null })))
  if (!conflicts.length) clear(root)
  rmSync(join(area, 'lock'), { recursive: true, force: true })
  return { operation: journal.operation, plan, applied: true, conflicts }
}
