// セッションの終わり（session-end）と始まり（session-start）での、封印の移し・掛け直し・/clear の持ち越し。
//
//   終わり   自分の封印を sealed-ended へ移す。/clear で終わるときは封印を残し、次のセッションが結ぶ記録を書く
//   始まり   自分の封印を戻す。/clear の前のセッションに診断区間か封印があれば、このセッションも封印する。その後に、古い記録を片づけ、
//            残った封印を利用者に知らせる
// 終わりのフックは、ホストが 1.5 秒ほどで打ち切る。途中で止まっても封印が失われないよう、要の動きを最初にする。
// 決められないときは封印する側に倒す。規則は ../records-compat.md。残った封印を外すのは、利用者が端末で打つ seal.sh release だけ。
import { accessSync, constants, statSync } from 'node:fs'
import { randomInt } from 'node:crypto'
import { basename } from 'node:path'
import { fileURLToPath } from 'node:url'
import { HookFailure } from '../_shared/launch/entry.mjs'
import { folderKey, headOf, looseSessionOf, projectKey, sameKey, wordOf } from './lexical.mjs'
import { fold, foldsCase, windows } from './places.mjs'
import { baseOf, exists, fields, handoff, homeOf, isFile, isFolder, isLink, isRecent, isStale, listed, makeFolder, move, names, now, PLUGIN, read, records, remove, rename, sessions, staleBefore, tidy, write } from './records.mjs'
import { answer } from './result.mjs'

export { message } from './result.mjs'

// 利用者への知らせ。封印の外し方は、残った封印の知らせのほかには書かない。
const texts = {
  failed: '診断の後のセッションの封印を戻せませんでした（このセッションでは、フックが道具の呼び出しを止めません）。診断の後の作業は新しいセッションで行ってください',
  unmarked: '診断の後のセッションの封印が、ほかのセッションの終わりに外れることがあります（再開したセッションの印を置けませんでした）。診断の後の作業は新しいセッションで行ってください',
  carried: '直前の /clear の前のセッションで診断区間か封印があったため、このセッションも封印しました。新しいセッション（新しい会話）で作業してください'
}
// 持ち越す元の実行が分からないときの、どの実行にも当たらない ID
const unknownRun = 'r00000000T000000Z-00000000'
const isSession = name => /^[A-Za-z0-9._-]{1,128}$/.test(name) && !name.startsWith('.')
const instant = time => new Date(time * 1000).toISOString()

function stateOf(host) {
  const head = headOf(host.raw)
  const found = looseSessionOf(head)
  const session = isSession(found) ? found : ''
  const home = homeOf(), base = baseOf(home)
  const notes = []
  return {
    head, home, base, session, folder: `${base}/control/${session}`, time: now(), config: host.config ?? '',
    keys: { folder: folderKey(head), project: projectKey(head) }, notes, note: text => { notes.push(`${PLUGIN}: ${text}`) }
  }
}
const holds = (text, session) => text.includes(`"session_id":"${session}"`)
// 診断区間か封印のあるセッションがあるか。一覧できなければ、あるとみなす。
const isLive = base => {
  try { return sessions(base).some(name => ['seal', 'window'].some(kind => exists(`${base}/control/${name}/${kind}.json`))) } catch { return true }
}

// --- /clear の持ち越し。終わりも始まりも、自分の記録を先に書いてから相手の記録を見るので、同時でも片方が必ず結ぶ ------

const samePlace = (keys, record) => sameKey(keys.folder, record.folder) || sameKey(keys.project, record.project)
const makePlaces = base => isFolder(base) && ['', '/ended', '/started'].every(name => makeFolder(`${base}/clear-handoff${name}`))

// セッションに封印を作る。前のセッション（from）は、後継の終わりに、その封印を移すのに使う。
function carry(base, session, run, from) {
  const folder = `${base}/control/${session}`
  if (!isSession(session) || !isFolder(base) || !makeFolder(`${base}/control`) || !makeFolder(folder)) return false
  if (exists(`${folder}/seal.json`)) return true
  const carried = from && isSession(from) && from !== session ? `"carried_from":"${from}",` : ''
  return write(`${folder}/seal.json`, `{${carried}"created_at":"${instant(now())}","run_id":"${run || unknownRun}","schema":"bb.seal/1","session_id":"${session}"}`)
}

// 壊れた記録を、中身に触れずに脇へ移す。残すと、サブエージェントの呼び出しを止め続ける。
function setAside({ base, time, note }, kind, paths, mark = '') {
  const folder = `${base}/clear-handoff/broken`
  if (!paths.length) return
  const ready = makeFolder(folder)
  for (const [index, path] of paths.entries()) {
    const to = `${folder}/${kind}.${basename(path)}.${time}.${process.pid}.${mark}${index + 1}`
    if (!ready || exists(to) || !rename(path, to)) note('/clear の持ち越しの壊れた記録を脇へ移せません')
    if (!ready) return
  }
}

// /clear で終わる、診断区間か封印のあったセッション。先に始まった新しいセッションがあれば、封印を持ち越す。
function endClear(state, run) {
  const { base, session, keys, time, note } = state
  if (!makePlaces(base)) {
    note('/clear の持ち越しの記録の置き場所を確かめられません（新しいセッションに封印が掛からないことがあります）')
    return
  }
  // セッションを決められない終わりは、「分からない」の記録にする。+ で始まる名前は、セッションの名前とぶつからない。
  const name = session || `+unknown.${time}.${process.pid}.${randomInt(32768)}`
  const line = `{"cwd_key":"${keys.folder}","epoch":${time},"project_key":"${keys.project}","run_id":"${run || unknownRun}","schema":"bb.clear-ended/1","session_id":${session ? `"${session}"` : 'null'}}`
  if (!write(`${base}/clear-handoff/ended/${name}.json`, line)) note('/clear の持ち越しの記録を書けません（新しいセッションに封印が掛からないことがあります）')
  const used = [], broken = []
  let started = []
  try { started = records(`${base}/clear-handoff/started`) } catch { note('/clear の持ち越しの記録を読めません（新しいセッションに封印が掛からないことがあります）') }
  for (const item of started) {
    const path = `${base}/clear-handoff/started/${item}`, next = item.slice(0, -'.json'.length)
    if (next === session) continue
    const record = handoff(path)
    if (record.broken ? !exists(path) : !isStale(record.epoch, time) && !(samePlace(keys, record) && isRecent(record.epoch, time))) continue
    const tied = record.broken || !isStale(record.epoch, time)
    const done = !tied || carry(base, next, run, session)
    if (!done) note('新しいセッションに封印を持ち越せませんでした')
    if (record.broken) broken.push(path)
    else if (done) used.push(path)
  }
  used.forEach(remove)
  setAside(state, 'started', broken)
}

// /clear で始まったセッション。結ぶ記録があれば hit。封印を作った後に、finish で記録を片づける。
function startClear(state) {
  const { base, session, keys, time, note } = state
  const live = isLive(base)
  if (!makePlaces(base)) {
    if (live) note('/clear の持ち越しの記録の置き場所を確かめられないので、このセッションを封印します')
    return { hit: live, finish() {} }
  }
  const own = `${base}/clear-handoff/started/${session}.json`
  const line = `{"cwd_key":"${keys.folder}","epoch":${time},"project_key":"${keys.project}","schema":"bb.clear-started/1","session_id":"${session}"}`
  const written = live && write(own, line)
  if (live && !written) note('/clear の持ち越しの記録を書けません')
  const used = [], broken = []
  let hit = false, best, ended
  try { ended = records(`${base}/clear-handoff/ended`) } catch {
    if (live) note('/clear の持ち越しの記録を読めないので、このセッションを封印します')
    return { hit: live, finish() {} }
  }
  for (const item of ended) {
    const path = `${base}/clear-handoff/ended/${item}`, before = item.slice(0, -'.json'.length)
    if (before === session) continue
    const record = handoff(path)
    if (record.broken) {
      if (exists(path)) { hit = true; broken.push(path) }
    } else if (isStale(record.epoch, time)) used.push(path)
    else if (samePlace(keys, record) && isRecent(record.epoch, time)) {
      hit = true
      // 封印が control に残るセッション、ほかのセッション、分からないセッションの順に選び、同じなら時刻の近いもの
      const rank = record.session !== before ? 2 : exists(`${base}/control/${before}/seal.json`) ? 0 : 1
      const order = rank * 1e12 + Math.abs(time - record.epoch)
      if (!best || order < best.order) best = { order, run: record.run === unknownRun ? '' : record.run, from: rank < 2 ? before : '' }
    }
  }
  if (hit && written) used.push(own)
  return { hit, ...best, finish() { used.forEach(remove); setAside(state, 'ended', broken) } }
}

// --- 終わり ----------------------------------------------------------------------------------------------------------

function end(state, cleared) {
  const { base, session, folder, note } = state
  if (!session) {
    if (cleared && isLive(base)) endClear(state, '')
    return
  }
  const files = [`${folder}/seal.json`, `${folder}/window.json`]
  const carries = cleared && files.some(exists)
  if (carries) endClear(state, files.map(read).filter(text => holds(text, session)).map(fields.run).find(Boolean) ?? '')
  // 前のセッションは、自分の封印を移す前に読む。
  const text = read(files[0])
  const before = holds(text, session) ? fields.carried(text) : undefined
  if (!carries && exists(files[0])) {
    if (![base, `${base}/control`, folder].every(isFolder) || !makeFolder(`${base}/sealed-ended`)) note('封印の置き場所を確かめられないので、封印を移しません（このセッションは封印のままです）')
    else if (!move(files[0], `${base}/sealed-ended/${session}.json`)) note('封印を移せませんでした（このセッションは封印のままです）')
  }
  if (before && isSession(before) && before !== session) endBefore(state, before)
  const mark = `${folder}/resumed`
  if (exists(mark) && (![base, `${base}/control`, folder].every(isFolder) || !remove(mark))) note('再開したセッションの印を外せませんでした')
}

// /clear の前のセッションの封印を、後継の終わりに移す。前のセッションが再開して動いていれば（再開した印がある）、移さない。
function endBefore({ base, note }, before) {
  const folder = `${base}/control/${before}`
  const [seal, mark, ended] = [`${folder}/seal.json`, `${folder}/resumed`, `${base}/sealed-ended/${before}.json`]
  if (!exists(seal) || exists(mark)) return
  if (![base, `${base}/control`, folder].every(isFolder) || !makeFolder(`${base}/sealed-ended`)) note('/clear の前のセッションの封印の置き場所を確かめられないので、その封印を移しません（封印のままです）')
  else if (!holds(read(seal), before) || !move(seal, ended)) note('/clear の前のセッションの封印を移せませんでした（封印のままです）')
  // 移す間に再開していたら戻す。再開の側は、印を置いてから封印を戻すので、どちらの順でも封印は残る。
  else if (exists(mark) && !exists(seal) && !move(ended, seal)) note('再開した /clear の前のセッションの封印を戻せませんでした')
}

// --- 始まり ----------------------------------------------------------------------------------------------------------

// 自分の封印があれば、再開した印を置く。印のあるセッションの封印は、後継の終わりに移されない。
function markResumed({ base, session, folder, time, note }) {
  if (!exists(`${folder}/seal.json`) && !exists(`${base}/sealed-ended/${session}.json`)) return true
  if (exists(`${folder}/resumed`)) return true
  if (isFolder(base) && makeFolder(`${base}/control`) && makeFolder(folder) && write(`${folder}/resumed`, `{"epoch":${time},"schema":"bb.seal-resumed/1","session_id":"${session}"}`)) return true
  note('再開したセッションの印を置けません（/clear の後のセッションの終わりに、このセッションの封印が外れることがあります）')
  return false
}

function restore({ base, session, folder, note }) {
  const ended = `${base}/sealed-ended/${session}.json`
  if (!exists(ended)) return true
  if (![base, `${base}/sealed-ended`].every(isFolder) || !makeFolder(`${base}/control`) || !makeFolder(folder)) {
    note('封印の置き場所を確かめられないので、封印を戻せません')
    return false
  }
  if (exists(`${folder}/seal.json`) || move(ended, `${folder}/seal.json`)) return true
  note('封印を戻せませんでした')
  return false
}

// 利用者への知らせを 1 つ返す。source が分からないときは、戻してから、/clear と同じく持ち越しも確かめる。
function start(state, source) {
  const { base, session, folder, note } = state
  if (!session) return ''
  let unmarked = !markResumed(state)
  const failed = !restore(state)
  unmarked &&= exists(`${folder}/seal.json`)
  const own = () => failed ? texts.failed : unmarked ? texts.unmarked : ''
  if (['startup', 'resume', 'compact'].includes(source)) {
    tidyAll(state)
    return own() || (source === 'startup' ? leftover(state) : '')
  }
  const { hit, run, from, finish } = startClear(state)
  const carried = hit && carry(base, session, run, from)
  if (carried && source !== 'clear') unmarked = !markResumed(state)
  finish()
  tidyAll(state)
  if (!hit) return own()
  if (!carried) note('/clear の前のセッションの封印を持ち越せませんでした')
  return !carried ? texts.failed : unmarked ? texts.unmarked : texts.carried
}

const modified = path => { try { return statSync(path).mtimeMs } catch { return -Infinity } }

// 残っていても判定を変えない記録を片づける。壊れた持ち越しの記録は、直後のセッションが一度は結べるよう、時間が過ぎてから脇へ移す。
function tidyAll(state) {
  const { base, time } = state
  if (!isFolder(base)) return
  tidy(base, time)
  // seal.sh release が、時刻を比べるために置く一時のファイルの残り
  for (const name of listed(() => names(base))) {
    const at = /^\.seal-ref\.(0|[1-9][0-9]{0,11})(?:\.|$)/.exec(name)?.[1]
    if (at && time - Number(at) > 60 && isFile(`${base}/${name}`)) remove(`${base}/${name}`)
  }
  if (!isFolder(`${base}/clear-handoff`)) return
  for (const kind of ['ended', 'started']) {
    const folder = `${base}/clear-handoff/${kind}`
    if (!isFolder(folder)) continue
    const broken = []
    for (const path of listed(() => records(folder)).map(name => `${folder}/${name}`)) {
      const record = handoff(path)
      if (!record.broken) { if (isStale(record.epoch, time)) remove(path) } else if (exists(path) && modified(path) <= staleBefore(time) * 1000) broken.push(path)
    }
    setAside(state, kind, broken, 't')
  }
}

// --- 残った封印の知らせ。開いたままかもしれないセッションの封印は数えない --------------------------------------------

const recent = 28800

// 会話の記録を探す場所。確かめられなければ undefined。
function talkFolders({ home, config }) {
  const roots = [`${home}/.claude`, config && configRoot(config, home)]
  if (config && !roots[1]) return undefined
  const folders = []
  for (const folder of roots.filter(Boolean).map(root => `${root}/projects`)) {
    if (!exists(folder)) continue
    if (!isFolder(folder)) return undefined
    let projects
    try { accessSync(folder, constants.R_OK | constants.X_OK); projects = names(folder) } catch { return undefined }
    projects = projects.filter(name => !name.startsWith('.')).map(name => `${folder}/${name}`)
    if (projects.some(isLink)) return undefined
    folders.push(...projects)
  }
  return folders
}

// CLAUDE_CONFIG_DIR の場所。ホームの下にあって、途中にリンクが無いときだけ使う。ほかの場所には、綴りを見るだけで触れない。
function configRoot(value, home) {
  const path = windows ? value.replaceAll('\\', '/') : value
  if (/^[\\/](?:\?\?)?[\\/]/.test(value) || (windows ? !/^[A-Za-z]:\//.test(path) : !path.startsWith('/') || automounted(path))) return undefined
  const [parts, own] = [path, home].map(text => text.split('/').filter(Boolean))
  const same = (a, b) => a !== undefined && (foldsCase ? fold(a) === fold(b) : a === b)
  const rest = parts.slice(own.length)
  if (!own.every((part, index) => same(parts[index], part)) || rest.some(part => part === '.' || part === '..')) return undefined
  let place = home
  for (const part of rest) {
    place += `/${part}`
    if (isLink(place)) return undefined
    if (!isFolder(place)) break
  }
  return [home, ...rest].join('/')
}
// . と .. を解く途中も含めて、自動マウントの場所（/net）に入るか
function automounted(path) {
  const steps = []
  return path.split('/').some(part => {
    if (part === '..') steps.pop()
    else if (part && part !== '.') steps.push(part)
    return /^net$/i.test(steps[0] ?? '')
  })
}

function leftover(state) {
  const { base, session, time } = state
  const limit = (time - recent) * 1000
  const paths = name => ({ folder: `${base}/control/${name}`, seal: `${base}/control/${name}/seal.json` })
  const all = listed(() => sessions(base)).filter(name => exists(paths(name).seal))
  // /clear の続きのセッションの封印が残っていれば、前のセッションの封印は数えない。
  const followed = new Set(all.filter(name => isSession(name) && isFolder(paths(name).folder)).flatMap(name => {
    const text = read(paths(name).seal), before = holds(text, name) ? fields.carried(text) : undefined
    return before && before !== name ? [before] : []
  }))
  const folders = talkFolders(state)
  const count = all.filter(name => {
    const { folder, seal } = paths(name)
    if (name === session || followed.has(name) || isLink(folder) || isLink(seal) || exists(`${folder}/window.json`) || modified(seal) > limit) return false
    if (!/^[A-Za-z0-9._-]{1,128}$/.test(name)) return true
    const talks = folders?.map(place => `${place}/${name}.jsonl`).filter(exists)
    return talks !== undefined && talks.every(path => isFile(path) && modified(path) <= limit)
  }).length
  if (!count) return ''
  const script = fileURLToPath(new URL('seal.sh', import.meta.url))
  const command = windows ? script.replaceAll('\\', '/') : script
  const how = /["'\\\0-\x1f\x7f]/.test(command) ? 'プラグインの references/ops/incident.md の 4 章の手順で、確かめてから外してください'
    : `bash -p '${command}' release を実行し、確かめてから外してください（手順はプラグインの references/ops/incident.md の 4 章）`
  return `ほかのセッションの封印が ${count} 件残っています（端末を閉じたなどで、セッションの終わりの処理が届かなかったときに残ります。封印を置いてからも会話の記録の最後の更新からも 8 時間を過ぎたものだけを数えています）。` +
    `診断中か、診断の後に開いたままのセッションがほかに無ければ、Claude Code の外の端末（Windows は Git Bash の端末）で ${how}`
}

// 入力は { feature, reason } か { feature, source }。host は、契約の入力に入らないもの。raw（入力のバイト列）・config（ホストの設定の場所）。
// 理由と始まり方は、綴りで読んだ値と入力の値が同じときだけ使う。違えば、/clear とみなすか、分からないものとして扱う。
export function run({ feature, reason, source }, host) {
  process.umask(0o077)
  let state
  try {
    state = stateOf(host)
    if (state.head.includes('\0')) return answer(feature, 'skipped', 'INPUT_INVALID')
    const word = wordOf(state.head, reason === undefined ? 'source' : 'reason')
    const text = reason !== undefined ? end(state, word !== reason || word === 'clear') : start(state, word === source ? word : '')
    return answer(feature, 'ok', undefined, text ? `${PLUGIN}: ${text}` : '', state.notes)
  } catch (error) {
    return answer(feature, 'error', error instanceof HookFailure ? error.code : 'CHECK_FAILED', '', state?.notes)
  }
}
