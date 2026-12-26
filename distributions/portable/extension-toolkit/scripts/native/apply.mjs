// 変更をまとめて適用する。元の内容を確かめてから書き、途中で失敗したら自分の変更だけを戻す。
// 強制終了に備えて、書く前の内容と変更の一覧を .agent/.local/plugins/extension-toolkit/apply/ に残す。
import { execFileSync } from 'node:child_process'
import { randomUUID, createHash } from 'node:crypto'
import { closeSync, existsSync, fsyncSync, mkdirSync, openSync, readdirSync, readFileSync, renameSync, rmdirSync, rmSync, unlinkSync, writeFileSync } from 'node:fs'
import { hostname } from 'node:os'
import { dirname, join } from 'node:path'
import { catalogs, inside, json, read, readBytes, sha256, trackedInWorkArea, tryGit } from './files.mjs'

export const workArea = '.agent/.local/plugins/extension-toolkit/apply'
const machine = () => createHash('sha256').update(hostname()).digest('hex').slice(0, 12)
const pause = ms => Atomics.wait(new Int32Array(new SharedArrayBuffer(4)), 0, 0, ms)
const digestOf = data => data === null ? null : sha256(data)

// この道具が書く場所。変更一覧に別の場所が書かれていても、書きも戻しもしない。
const places = ['sources/', 'client-adapters/', 'distributions/', 'plugins/', 'docs/releases/', 'docs/maps/', 'docs/imports/']
const writable = path => places.some(place => path.startsWith(place)) || path === 'README.md' || Object.values(catalogs).includes(path)

// 作業域を読む前と書く前の確認（設計書 7.1・7.3 節）。追跡済みのファイルは、受け取ったリポジトリに第三者が入れたものかもしれない。
function checkArea(root) {
  inside(root, workArea) // リンクを通る場所なら、ここで断る
  let tracked
  // Git の外なら 0 件。git が失敗したら、確かめられないので止まる。
  try { tracked = trackedInWorkArea(root) } catch { throw Object.assign(Error('Git が失敗して、作業域（.agent/.local/）に追跡済みのファイルが無いことを確かめられないので、止めた'), { code: 'GIT_FAILED' }) }
  if (tracked.length) throw Object.assign(Error('作業域（.agent/.local/）に追跡済みのファイルがある。この道具が書いたものとは限らないので、読まずに止めた'), { code: 'WORK_TRACKED' })
}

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

// その番号のプロセスが始まった時刻（1970 年からのミリ秒）。分からなければ null。
function startOf(pid) {
  try {
    if (process.platform !== 'win32') {
      const ticks = Number(readFileSync(`/proc/${pid}/stat`, 'utf8').split(') ').at(-1).split(' ')[19]) // 起動からの時間（1/100 秒）
      return Number(/^btime (\d+)$/m.exec(readFileSync('/proc/stat', 'utf8'))[1]) * 1000 + ticks * 10
    }
    const command = `([DateTimeOffset][Diagnostics.Process]::GetProcessById(${pid}).StartTime).ToUnixTimeMilliseconds()`
    const powershell = 'C:\\Windows\\System32\\WindowsPowerShell\\v1.0\\powershell.exe'
    return Number(execFileSync(powershell, ['-NoProfile', '-NonInteractive', '-Command', command], { windowsHide: true, timeout: 30000, stdio: ['ignore', 'pipe', 'ignore'] }).toString()) || null
  } catch { return null }
}
// 番号は、終わったプロセスの後に、別のプログラムが使うことがある。ロックを取った後に始まったものは、別のプログラムである。
const working = owner => {
  if (!running(owner.pid)) return false
  const start = startOf(owner.pid)
  return start === null || start <= Date.parse(owner.startedAt) + 1000
}

// 画面に出すので、書式に合うものだけを使う。
function readOwner(root) {
  try {
    const { operation, pid, machine, startedAt } = JSON.parse(read(root, `${workArea}/lock/owner.json`))
    if (/^[a-z-]{1,40}$/.test(operation) && Number.isInteger(pid) && pid > 0 && /^[0-9a-f]{12}$/.test(machine) && /^[\d:.TZ-]{10,30}$/.test(startedAt)) return { operation, pid, machine, startedAt }
  } catch { /* 無いか、読めない */ }
  return null
}

const digestForm = value => value === null || /^[0-9a-f]{64}$/.test(value)
function readJournal(root) {
  const text = read(root, `${workArea}/journal.json`)
  if (text === null) return null
  const wrong = () => Object.assign(Error(`変更一覧の内容が正しくないので、何も戻していない（${workArea}/journal.json）`), { code: 'JOURNAL_INVALID' })
  let journal
  try { journal = JSON.parse(text) } catch { throw wrong() }
  if (journal?.formatVersion !== 1 || !/^[a-z-]{1,40}$/.test(journal.operation) || !Array.isArray(journal.changes)) throw wrong()
  for (const change of journal.changes) {
    if (typeof change?.path !== 'string' || !writable(change.path) || !digestForm(change.before) || !digestForm(change.after)) throw wrong()
    if (change.before === null ? change.backup !== null : !/^before\/\d{6}$/.test(change.backup)) throw wrong()
  }
  return journal
}

// 途中で終わった操作が残した変更一覧。全て書き終えていたもの（印がある）は、片付けだけが残っているので、ここで片付ける。
function pending(root) {
  if (!existsSync(inside(root, `${workArea}/journal.json`))) return false
  if (!finished(root)) return true
  clear(root)
  return false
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
  return () => remove(folder)
}

const remove = path => patiently(() => rmSync(path, { recursive: true, force: true }))
function clear(root) {
  const area = inside(root, workArea)
  for (const name of ['journal.json', 'finished', 'before', 'drafts']) remove(join(area, name))
}

// 全て書き終えた印。変更一覧の要約値を書く。片付けに失敗して変更一覧が残っても、済んだ変更を戻さないために使う。
const finishedMark = `${workArea}/finished`
const digestOfJournal = root => digestOf(readBytes(root, `${workArea}/journal.json`))
function finished(root) {
  const mark = read(root, finishedMark)
  return mark !== null && mark.trim() === digestOfJournal(root)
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
  const outside = wanted.find(({ path }) => !writable(path))
  if (outside) throw Error(`この道具が書く場所ではない: ${outside.path}`)
  checkArea(root)
  const ignored = tryGit(root, 'check-ignore', '-q', '--no-index', '--', '.agent/.local/') !== null
  const release = lock(root, operation)
  let done = false
  const left = [] // 片付けられなかったもの。変更は済んでいるので、失敗にはしない
  try {
    if (pending(root)) throw Object.assign(Error('前の操作の変更一覧が残っている。recover で戻してから、やり直す'), { code: 'JOURNAL_PENDING' })
    const conflict = path => Object.assign(Error(`計画の後に変わっている: ${path}`), { code: 'PLAN_CONFLICT' })
    for (const { path, before } of wanted) if (digestOf(readBytes(root, path)) !== digestOf(before)) throw conflict(path)
    // 変更一覧が無いのに残っている控えは、片付けの途中か、書き始める前に終わった操作のもの。
    remove(inside(root, `${workArea}/before`))
    // 控えの置き場も、経路のリンクを拒んでから使う。
    mkdirSync(inside(root, `${workArea}/before`), { recursive: true })
    const journal = wanted.map(({ path, before, after }, i) => {
      const backup = before === null ? null : `before/${String(i + 1).padStart(6, '0')}`
      if (backup) writeFileSync(inside(root, `${workArea}/${backup}`), before, { flag: 'wx' })
      return { path, before: digestOf(before), after: digestOf(after), backup }
    })
    writeAtomic(root, `${workArea}/journal.json`, Buffer.from(json({ formatVersion: 1, operation, startedAt: new Date().toISOString(), changes: journal })))
    const written = []
    try {
      for (const [i, { path, before, after }] of wanted.entries()) {
        onStep(i, path)
        if (digestOf(readBytes(root, path)) !== digestOf(before)) throw conflict(path)
        written.push({ path, before, after: digestOf(after) })
        put(root, path, after)
      }
      writeFileSync(inside(root, finishedMark), digestOfJournal(root) + '\n')
    } catch (error) {
      const conflicts = restore(root, written)
      if (!conflicts.length) try { clear(root) } catch { error.message += `。変更は戻したが、作業域（${workArea}）を片付けられなかった` }
      else error.message += `。戻せなかったファイル（前の内容は ${workArea}/before に残した）: ${conflicts.join('、')}`
      throw error
    }
    done = true
    try { clear(root) } catch (error) { left.push(`${workArea}/（${error.code}）`) }
    return { written: wanted.map(({ path, after }) => ({ path, action: after === null ? 'delete' : 'write' })), ignored, left }
  } finally {
    try { release() } catch (error) {
      if (!done) throw error
      left.push(`${workArea}/lock（${error.code}）`)
    }
    // 自分が使い終わった空のディレクトリを残さない。ほかの内容があれば、そこで止まる。
    if (done) for (let folder = workArea; folder; folder = folder.split('/').slice(0, -1).join('/')) { try { rmdirSync(inside(root, folder)) } catch { break } }
  }
}

// 強制終了で残った変更を戻す。人が後から直したファイルには触れず、残りとして知らせる。
// acceptCurrent は、そのファイルを今の内容のまま認めて、残りを戻して片付ける。
export function recover(root, { apply = false, confirmed = false, acceptCurrent = false } = {}) {
  checkArea(root)
  const owner = readOwner(root)
  const alive = owner && owner.machine === machine() && working(owner)
  const unknown = existsSync(inside(root, `${workArea}/lock`)) && (!owner || owner.machine !== machine())
  // 始まった時刻が分からなければ、同じ番号の別のプログラムかどうかを見分けられない。1 回の操作は 10 分も掛からないので、それより古ければ、利用者が確かめたうえで進める。
  const old = alive && Date.now() - Date.parse(owner.startedAt) > 10 * 60 * 1000
  if (alive && !(old && confirmed)) throw Object.assign(Error(`操作がまだ動いている: ${owner.operation}（プロセス ${owner.pid}、${owner.startedAt}）${old ? '。10 分より前に始まっているので、その番号を別のプログラムが使っている可能性がある。動いている操作が無いことを利用者が確かめたら、--confirmed を付ける' : ''}`), { code: 'LOCKED' })
  if (unknown && !confirmed) throw Object.assign(Error('ロックの所有者を確かめられない。動いている操作が無いことを利用者が確かめたら、--confirmed を付ける'), { code: 'LOCKED' })
  // 全て書き終えていた操作は、戻さずに片付ける。
  const completed = existsSync(inside(root, `${workArea}/journal.json`)) && finished(root)
  const journal = (completed ? null : readJournal(root)) ?? { operation: owner?.operation ?? null, changes: [] }
  const plan = journal.changes.map(({ path, before, after, backup }) => {
    const now = digestOf(readBytes(root, path))
    return { path, before, after, backup, state: now === before ? 'unchanged' : now === after ? 'restore' : 'conflict' }
  })
  if (!apply) return { operation: journal.operation, plan, completed, applied: false }
  const wanted = plan.filter(({ state }) => !(acceptCurrent && state === 'conflict')).map(({ path, before, after, backup }) => {
    const data = backup ? readBytes(root, `${workArea}/${backup}`) : null
    if (digestOf(data) !== before) throw Object.assign(Error(`控えの内容が、変更一覧の要約値と違うので、何も戻していない: ${workArea}/${backup}`), { code: 'JOURNAL_INVALID' })
    return { path, after, before: data }
  })
  const conflicts = restore(root, wanted)
  if (!conflicts.length) clear(root)
  remove(inside(root, `${workArea}/lock`))
  return { operation: journal.operation, plan, completed, applied: true, conflicts }
}
