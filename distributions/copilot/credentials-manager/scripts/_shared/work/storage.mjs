// 保存の部品。リンクを通らない経路、排他、原子的な置換。予約・進捗・設定のどれも、ここを通して読み書きする。
import { createHash, randomUUID } from 'node:crypto'
import { chmodSync, lstatSync, mkdirSync, readFileSync, readdirSync, realpathSync, renameSync, rmdirSync, unlinkSync,
  writeFileSync } from 'node:fs'
import { join } from 'node:path'
import { Refusal, check, toJson } from './report.mjs'

const windows = process.platform === 'win32'
export const sizeLimit = 1024 * 1024
const recordLimit = 4096
// これより長く残ったロックだけを、利用者の確認のうえで解く。
const lockLimit = 10 * 60 * 1000

// 読んだ内容の要約値。ファイルが無かったことは none で表す。
export const digest = data => (data === null ? 'none' : createHash('sha256').update(data).digest('hex'))

// Windows では、ほかのプロセス（ウイルス対策など）がファイルを掴んでいる間と、消えかけの名前を使う間、操作が一時的に
// 失敗する。短い間隔で数回だけ繰り返し、それでも失敗したら、その誤りのまま止まる。
const passing = ['EPERM', 'EACCES', 'EBUSY']
const pause = () => Atomics.wait(new Int32Array(new SharedArrayBuffer(4)), 0, 0, 50)
function patiently(action, ...also) {
  for (let tries = 1; ; tries++) {
    try { return action() } catch (error) {
      if (tries === 10 || !error.code || ![...passing, ...also].includes(error.code)) throw error
    }
    pause()
  }
}

function discard(path) {
  try { patiently(() => unlinkSync(path)) } catch (error) { if (error.code !== 'ENOENT') throw error }
}

// ロックのディレクトリに置いた所有者の記録。無い・読めない・形が違うものは null（前の版の work.mjs は、記録を置かない）。
function recordIn(lock) {
  const path = join(lock, 'owner.json')
  try {
    const info = lstatSync(path)
    if (!info.isFile() || info.size > recordLimit) return null
    const { owner, pid, acquiredAt, target, token } = JSON.parse(patiently(() => readFileSync(path, 'utf8')))
    const acquired = Date.parse(acquiredAt)
    const typed = [owner, acquiredAt, target, token].every(value => typeof value === 'string') && Number.isInteger(pid)
    return typed && Number.isFinite(acquired) ? { owner, pid, acquiredAt, target, token, acquired } : null
  } catch { return null }
}

// Windows が装置として扱う名前。拡張子を付けても同じ。
export const isDeviceName = name => /^(?:con|prn|aux|nul|com[\d¹²³]|lpt[\d¹²³])(?:\.|$)/i.test(name)
// 上の階層、絶対パス、Windows で別の場所や装置を指す名前を含まない、/ 区切りの相対パスか。
export const isInnerPath = path => path.split('/').every(name =>
  name && !/[\\:\x00-\x1f<>|"*?]|[. ]$/.test(name) && !isDeviceName(name))

// base は、リンクの無い実際のパス。relative は、/ で区切った base からの相対パス。
export function openStore(base) {
  const at = relative => join(base, ...relative.split('/'))

  // リンクでも別名でもない項目。無ければ undefined。別名は、大文字と小文字だけの違い、短い名前（8.3 形式）、
  // ハードリンクを含む。置き換えの途中のファイルは、一瞬だけリンク数が 0 に見えるなどするので、少し待って見直す。
  function plain(relative) {
    const path = at(relative)
    for (let tries = 1; ; tries++) {
      const info = lstatSync(path, { throwIfNoEntry: false })
      if (!info) return undefined
      check(!info.isSymbolicLink(), 'LINKED_PATH', relative)
      check(info.isDirectory() || info.nlink < 2, 'LINKED_PATH', `${relative}（ハードリンク）`)
      let real
      try { real = realpathSync.native(path) } catch (error) {
        if (![...passing, 'ENOENT'].includes(error.code)) throw error
      }
      if (real === path && (info.isDirectory() || info.nlink)) return info
      check(tries < 10, 'LINKED_PATH', `${relative}（実際の名前と違う）`)
      pause()
    }
  }

  // base から 1 段ずつ確かめる。リンクの先は見ない。
  function stat(relative) {
    const names = relative.split('/')
    for (let depth = 1; ; depth++) {
      const part = names.slice(0, depth).join('/')
      const info = plain(part)
      if (!info || depth === names.length) return info
      check(info.isDirectory(), 'PATH_BLOCKED', part)
    }
  }

  // 書き込む場所。親までの経路を、書く直前に確かめる。
  function within(relative) {
    const parent = relative.slice(0, Math.max(0, relative.lastIndexOf('/')))
    if (parent) check(stat(parent)?.isDirectory(), 'PATH_BLOCKED', parent)
    return at(relative)
  }

  // ディレクトリを 1 段ずつ作る。ほかのプロセスが先に作っていてもよい。
  function folder(relative) {
    const names = relative.split('/')
    for (let depth = 1; depth <= names.length; depth++) {
      const part = names.slice(0, depth).join('/')
      if (!plain(part)) try { mkdirSync(at(part)) } catch (error) { if (error.code !== 'EEXIST') throw error }
      check(plain(part)?.isDirectory(), 'PATH_BLOCKED', part)
    }
  }

  const list = relative => (stat(relative) ? readdirSync(at(relative)) : [])

  const read = relative => patiently(() => {
    const info = stat(relative)
    if (!info) return null
    check(info.isFile(), 'PATH_BLOCKED', relative)
    check(info.size <= sizeLimit, 'FILE_TOO_LARGE', `${relative}（上限は ${sizeLimit} バイト）`)
    return readFileSync(at(relative))
  }, 'ENOENT')

  // 新しいファイル。同じ名前が既にあれば失敗する。
  const create = (relative, data) => writeFileSync(within(relative), data, { flag: 'wx', flush: true })

  // 中身の要約値が expected のままなら、同じディレクトリの一時ファイルから原子的に置き換える。変わっていたら何もせず
  // false を返す。
  function replace(relative, expected, data) {
    check(Buffer.byteLength(data) <= sizeLimit, 'FILE_TOO_LARGE', `${relative}（上限は ${sizeLimit} バイト）`)
    const path = within(relative)
    const draft = `${path}.${randomUUID()}.draft`
    const mode = windows ? undefined : stat(relative)?.mode
    try {
      writeFileSync(draft, data, { flag: 'wx', flush: true, ...(mode !== undefined && { mode: mode & 0o777 }) })
      if (mode !== undefined) chmodSync(draft, mode & 0o777) // 作るときの指定は、umask で狭まる
      if (digest(read(relative)) !== expected) return false
      patiently(() => renameSync(draft, path))
      return true
    } finally {
      try { discard(draft) } catch { /* 置き換えの成否のほうを伝える */ }
    }
  }

  // 競合して書けなかった内容を、別のファイルに残す。
  function keepDraft(relative, data) {
    const draft = `${relative}.${randomUUID()}.draft`
    create(draft, data)
    return draft
  }

  // 残っているロック。ロックそのものは、いつ消えてもおかしくないので、親までの経路を stat で確かめ、自身は種類だけを見る。
  // mark は、同じロックかどうかを見分ける値。記録が無ければ、ディレクトリそのもので見分ける。occupied は、記録のほかに
  // 何か入っていること。
  function lockAt(relative) {
    const parent = stat(relative.slice(0, relative.lastIndexOf('/')))
    const info = parent?.isDirectory() && lstatSync(at(relative), { throwIfNoEntry: false })
    if (!info) return null
    check(!info.isSymbolicLink(), 'LINKED_PATH', relative)
    check(info.isDirectory(), 'PATH_BLOCKED', relative)
    const record = recordIn(at(relative))
    let names = []
    try { names = readdirSync(at(relative)) } catch (error) { if (error.code !== 'ENOENT') throw error }
    return { path: relative, record, changed: info.mtimeMs, mark: record?.token ?? `${info.ino} ${info.mtimeMs}`,
      occupied: names.some(name => name !== 'owner.json') }
  }

  // mark のロックだけを解く。ほかのプロセスのロックに変わっているか、記録のほかに何か入っていれば、触らずに false を返す。
  function release(relative, mark) {
    const lock = lockAt(relative)
    if (lock?.mark !== mark || lock.occupied) return false
    discard(join(at(relative), 'owner.json'))
    try { patiently(() => rmdirSync(at(relative)), 'ENOTEMPTY') } catch (error) { if (error.code !== 'ENOENT') throw error }
    return true
  }

  // relative のディレクトリを排他的に作れたら、action を動かして結果を返し、自分のロックだけを解く。作れなければ、
  // busy の結果を返す。ディレクトリの名前は、前の版の work.mjs と同じにして、互いの予約とロックを認める。
  function exclusive(relative, { owner, target, clock }, action, busy) {
    const path = within(relative)
    try { patiently(() => mkdirSync(path)) } catch (error) {
      if (error.code === 'EEXIST') return busy()
      throw error
    }
    const token = randomUUID()
    const record = { owner, pid: process.pid, acquiredAt: clock().toISOString(), target, token }
    try { writeFileSync(join(path, 'owner.json'), toJson(record) + '\n', { flag: 'wx' }) } catch (error) {
      discard(join(path, 'owner.json'))
      rmdirSync(path)
      throw error
    }
    const free = () => { try { return release(relative, token) || !lockAt(relative) } catch { return false } }
    let result
    try { result = action() } catch (error) {
      free()
      throw error
    }
    // 仕事は済んでいるので、ロックが残ったことは、失敗ではなく結果の項目で伝える。
    return free() || !result ? result : { ...result, lockLeft: relative }
  }

  // 取れなかったロックの説明。
  function blocker(relative, now) {
    const found = lockAt(relative)
    if (!found) return { facts: null, text: '今は解けているので、読み直してやり直す' }
    const { facts, text, expired } = describeLock(found, now)
    // 前の版のスクリプトは、所有者の記録の代わりに、別のファイルを置く。unlock は、中身の分からないロックを解かない。
    const advice = found.occupied ? '。所有者の記録のほかのものが入っているので、unlock では解けない。中身を確かめて、もう動いていなければ、このディレクトリを手で消す'
      : expired ? '。10 分を超えて残っているので、利用者が確かめれば unlock で解ける' : ''
    return { facts, text: text + advice }
  }

  return { stat, folder, list, read, create, replace, keepDraft, lockAt, release, exclusive, blocker }
}

// 所有者・取得時刻・対象。確かめる人には text を、JSON には facts を渡す。
export function describeLock({ path, record, changed }, now) {
  // 記録の時刻が今より先なら、当てにならないので、記録が無いときと同じく、ディレクトリの更新時刻で判断する。
  const recorded = record && record.acquired <= now.getTime()
  const age = now.getTime() - (recorded ? record.acquired : changed)
  const facts = { path, target: record?.target ?? null, owner: record?.owner ?? null, pid: record?.pid ?? null,
    acquiredAt: recorded ? record.acquiredAt : new Date(changed).toISOString(), ageSeconds: Math.floor(age / 1000) }
  const holder = record ? `所有者は ${record.owner}（プロセス ${record.pid}）` : '所有者の記録は無い'
  return { expired: age > lockLimit, facts, text: `${path}。${holder}、取得時刻は ${facts.acquiredAt}、対象は ${facts.target ?? '不明'}` }
}
