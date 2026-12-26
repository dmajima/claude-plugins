// 変更をまとめて適用する。元の内容を確かめてから書き、途中で失敗したら自分の変更だけを戻す。
// 強制終了に備えて、書く前の内容と変更の一覧を .agent/.local/plugins/extension-toolkit/apply/ に残す。
import { execFileSync } from 'node:child_process'
import { randomUUID } from 'node:crypto'
import { closeSync, existsSync, fsyncSync, mkdirSync, openSync, readdirSync, readFileSync, readlinkSync, renameSync, rmdirSync, rmSync, unlinkSync, writeFileSync } from 'node:fs'
import { hostname } from 'node:os'
import { dirname, join } from 'node:path'
import { catalogs, inside, json, read, readBytes, sha256, trackedInWorkArea, tryGit } from './files.mjs'

export const workArea = '.agent/.local/plugins/extension-toolkit/apply'
// プロセスの番号が通じる範囲。WSL のホスト名は、既定で Windows と同じなので、OS の種類を混ぜる。Linux では、コンテナごとに番号の空間が分かれる。
const numbering = () => { try { return readlinkSync('/proc/self/ns/pid') } catch { return '' } }
export const machine = () => sha256([process.platform, hostname(), numbering()].join('\n')).slice(0, 12)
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
  prune(root, path)
}

// 空になったディレクトリを、上へたどって消す。直下の 1 段目は残す。
function prune(root, path) {
  for (let folder = path.split('/').slice(0, -1); folder.length > 1; folder = folder.slice(0, -1)) {
    const full = inside(root, folder.join('/'))
    if (!existsSync(full)) continue
    if (readdirSync(full).length) break
    patiently(() => rmdirSync(full))
  }
}

const running = pid => { try { process.kill(pid, 0); return true } catch (error) { return error.code === 'EPERM' } }

// その番号のプロセスの始まり。番号は、終わったプロセスの後に、別のプログラムが使うことがあるので、番号だけでは見分けられない。
// Linux では、OS の起動からの数え（10 ミリ秒の単位）で、同じプロセスならいつも同じ。Windows では、1970 年からのミリ秒。分からなければ null。
export function startOf(pid) {
  try {
    if (process.platform === 'linux') return Number(readFileSync(`/proc/${pid}/stat`, 'utf8').split(') ').at(-1).split(' ')[19])
    if (process.platform !== 'win32') return null
    const command = `([DateTimeOffset][Diagnostics.Process]::GetProcessById(${pid}).StartTime).ToUnixTimeMilliseconds()`
    const powershell = 'C:\\Windows\\System32\\WindowsPowerShell\\v1.0\\powershell.exe'
    return Number(execFileSync(powershell, ['-NoProfile', '-NonInteractive', '-Command', command], { windowsHide: true, timeout: 30000, stdio: ['ignore', 'pipe', 'ignore'] }).toString()) || null
  } catch { return null }
}
// 自分の始まり。Windows では調べるのに時間がかかるので、Node.js が動き始めた時刻で代える。プロセスの始まりより、少しだけ後になる。
const ownStart = () => process.platform === 'linux' ? startOf(process.pid) : Math.round(performance.timeOrigin)
function working({ pid, begun }) {
  // 終わった番号を、短い間だけ別のプログラムが使い、始まりを調べている間に終わることがある。読めなければ、動いているかから見直す。
  for (let tries = 0; begun !== null && tries < 3 && running(pid); tries++) {
    const start = startOf(pid)
    if (start !== null) return process.platform === 'linux' ? start === begun : start <= begun + 100
  }
  return running(pid) // 始まりが分からなければ、見分けられない。動いていれば、持ち主とみなす
}

// 画面に出すので、書式に合うものだけを使う。
function readOwner(root, file = 'owner.json') {
  try {
    const { operation, pid, machine, startedAt, begun } = JSON.parse(read(root, `${workArea}/lock/${file}`))
    if (/^[a-z-]{1,40}$/.test(operation) && Number.isInteger(pid) && pid > 0 && /^[0-9a-f]{12}$/.test(machine) && /^[\d:.TZ-]{10,30}$/.test(startedAt) && (begun === null || Number.isInteger(begun))) return { operation, pid, machine, startedAt, begun }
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

const ownerRecord = operation => json({ operation, pid: process.pid, machine: machine(), startedAt: new Date().toISOString(), begun: ownStart() })
const locked = message => Object.assign(Error(message), { code: 'LOCKED' })

function lock(root, operation) {
  const area = inside(root, workArea)
  mkdirSync(area, { recursive: true })
  const folder = join(area, 'lock')
  try { mkdirSync(folder) } catch (error) {
    if (error.code !== 'EEXIST') throw error
    throw locked(busy(root))
  }
  writeFileSync(join(folder, 'owner.json'), ownerRecord(operation))
  return () => remove(folder)
}

// 記録にある操作が、もう終わっていること。番号の通じない所の記録と、読めない記録は、利用者が確かめたとき（confirmed）だけ進める。
function requireEnded(owner, confirmed) {
  const here = owner?.machine === machine()
  if (!here) {
    if (confirmed) return
    throw locked('ロックの所有者を確かめられない。動いている操作が無いことを利用者が確かめたら、--confirmed を付ける')
  }
  if (!working(owner)) return
  // 始まった時刻が分からなければ、同じ番号の別のプログラムかどうかを見分けられない。1 回の操作は 10 分も掛からないので、それより古ければ、利用者が確かめたうえで進める。
  const old = Date.now() - Date.parse(owner.startedAt) > 10 * 60 * 1000
  if (old && confirmed) return
  throw locked(`操作がまだ動いている: ${owner.operation}（プロセス ${owner.pid}、${owner.startedAt}）${old ? '。10 分より前に始まっているので、その番号を別のプログラムが使っている可能性がある。動いている操作が無いことを利用者が確かめたら、--confirmed を付ける' : ''}`)
}

// 戻す権利を 1 つだけ取る。終わった操作のロックは置いたままにして（新しい操作は始まらない）、その中に、番号の続く印を作る。
// 同じ番号の印は 1 つしか作れない。確かめている間に、ほかの recover が片付けて、次の操作が始まっていることもあるので、作った後に所有者を見直す。
function claim(root, confirmed, onStep) {
  const folder = inside(root, `${workArea}/lock`)
  if (!existsSync(folder)) return lock(root, 'recover') // 変更一覧だけが残っている
  const before = read(root, `${workArea}/lock/owner.json`)
  requireEnded(readOwner(root), confirmed)
  const last = Math.max(0, ...readdirSync(folder).map(name => Number(/^recover-(\d{1,9})\.json$/.exec(name)?.[1] ?? 0)))
  if (last) requireEnded(readOwner(root, `recover-${last}.json`), confirmed)
  onStep('checked')
  const mark = join(folder, `recover-${last + 1}.json`)
  const moved = () => locked('確かめている間に、ほかの操作か recover が進んだ。何も戻していない。もう一度、状態を確かめる')
  try { writeFileSync(mark, ownerRecord('recover'), { flag: 'wx' }) } catch (error) {
    throw ['EEXIST', 'ENOENT'].includes(error.code) ? moved() : error
  }
  if (read(root, `${workArea}/lock/owner.json`) !== before) {
    remove(mark)
    throw moved()
  }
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
      if (now === digestOf(before)) {
        // ディレクトリだけを作って終わっていることもある。
        if (before === null) prune(root, path)
        continue
      }
      if (now !== after) conflicts.push(path)
      else put(root, path, before)
    } catch { conflicts.push(path) }
  }
  return conflicts
}

// 書く操作は、計画を始める前にも、これを確かめる。途中で終わった操作か復元が動いている間に読んだものは、すぐに古くなる。
export function requireIdle(root) {
  checkArea(root)
  if (existsSync(inside(root, `${workArea}/lock`))) throw locked(busy(root))
  if (existsSync(inside(root, `${workArea}/journal.json`)) && !finished(root)) throw unfinished()
}
const busy = root => { const owner = readOwner(root); return `ほかの操作が動いているか、前の操作が途中で終わっている: ${owner ? `${owner.operation}（プロセス ${owner.pid}、${owner.startedAt}）` : '所有者の記録なし'}。動いていなければ recover を使う` }
const unfinished = () => Object.assign(Error('前の操作の変更一覧が残っている。recover で戻してから、やり直す'), { code: 'JOURNAL_PENDING' })

// changes は [{ path, before, after }]（内容は Buffer か null）。before は計画したときの内容。same は、変えなくてよいとみなしたパスと要約値。
// 計画はロックの前に作るので、その間にほかの操作か復元が進んでいれば、どちらも古くなっている。書く前に、全て確かめ直す。
// onStep は試験が途中の失敗を起こすための差し込み口で、コマンドからは渡せない。
export function applyChanges(root, operation, changes, { same = new Map(), onStep = () => {} } = {}) {
  const wanted = changes.filter(({ before, after }) => !(before === null && after === null) && !(before && after && before.equals(after)))
  const conflict = path => Object.assign(Error(`計画の後に変わっている: ${path}`), { code: 'PLAN_CONFLICT' })
  const checkSame = () => { for (const [path, digest] of same) if (digestOf(readBytes(root, path)) !== digest) throw conflict(path) }
  if (!wanted.length) {
    // 書くものが無ければ、何も作らない。ただし、ほかの操作の途中なら、「変わらない」とは言えない。
    requireIdle(root)
    checkSame()
    return { written: [], ignored: true }
  }
  const outside = wanted.find(({ path }) => !writable(path))
  if (outside) throw Error(`この道具が書く場所ではない: ${outside.path}`)
  checkArea(root)
  const ignored = tryGit(root, 'check-ignore', '-q', '--no-index', '--', '.agent/.local/') !== null
  const release = lock(root, operation)
  let done = false
  const left = [] // 片付けられなかったもの。変更は済んでいるので、失敗にはしない
  try {
    if (pending(root)) throw unfinished()
    for (const { path, before } of wanted) if (digestOf(readBytes(root, path)) !== digestOf(before)) throw conflict(path)
    checkSame()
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
    if (done) tidy(root)
  }
}

// 使い終わった空のディレクトリを残さない。ほかの内容があれば、そこで止まる。
function tidy(root) {
  for (let folder = workArea; folder; folder = folder.split('/').slice(0, -1).join('/')) { try { rmdirSync(inside(root, folder)) } catch { break } }
}

// 強制終了で残った変更を戻す。人が後から直したファイルには触れず、残りとして知らせる。
// acceptCurrent は、そのファイルを今の内容のまま認めて、残りを戻して片付ける。
// onStep は試験のための差し込み口（checked は所有者を確かめた後、claimed は権利を取った後）で、コマンドからは渡せない。
export function recover(root, { apply = false, confirmed = false, acceptCurrent = false, onStep = () => {} } = {}) {
  checkArea(root)
  if (!apply) {
    if (existsSync(inside(root, `${workArea}/lock`))) requireEnded(readOwner(root), confirmed)
    return { ...remaining(root), applied: false }
  }
  if (!existsSync(inside(root, workArea))) return { ...remaining(root), applied: true, conflicts: [] }
  const release = claim(root, confirmed, onStep)
  let conflicts
  try {
    onStep('claimed')
    // 権利を取ってから読む。その前に読んだものは、ほかの recover と操作が変えているかもしれない。
    const found = remaining(root)
    const wanted = found.plan.filter(({ state }) => !(acceptCurrent && state === 'conflict')).map(({ path, before, after, backup }) => {
      const data = backup ? readBytes(root, `${workArea}/${backup}`) : null
      if (digestOf(data) !== before) throw Object.assign(Error(`控えの内容が、変更一覧の要約値と違うので、何も戻していない: ${workArea}/${backup}`), { code: 'JOURNAL_INVALID' })
      return { path, after, before: data }
    })
    conflicts = restore(root, wanted)
    if (!conflicts.length) clear(root)
    return { ...found, applied: true, conflicts }
  } finally {
    release()
    if (conflicts?.length === 0) tidy(root)
  }
}

// 前の操作が残したもの。全て書き終えていた操作（completed）は、戻さずに片付けるだけ。
function remaining(root) {
  const completed = existsSync(inside(root, `${workArea}/journal.json`)) && finished(root)
  const owner = readOwner(root)?.operation
  const journal = (completed ? null : readJournal(root)) ?? { operation: owner === 'recover' ? null : owner ?? null, changes: [] }
  const plan = journal.changes.map(({ path, before, after, backup }) => {
    const now = digestOf(readBytes(root, path))
    return { path, before, after, backup, state: now === before ? 'unchanged' : now === after ? 'restore' : 'conflict' }
  })
  return { operation: journal.operation, plan, completed }
}
