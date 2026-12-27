// 制御面の記録（診断区間の印・封印・pending・/clear の持ち越し）の場所と、読み書き・片づけ。guard.mjs と seal.mjs が使う。
// 版の違うスクリプトも同じ記録を使うので、場所・名前・書式を変えるときは ../records-compat.md に従う。
// 記録は 1 行の JSON で、JSON としてでなく綴りで読む。中身の文字列は、バイトを 1 文字ずつに当てた形（latin1）で扱う。
import { closeSync, lstatSync, mkdirSync, openSync, readdirSync, readSync, renameSync, unlinkSync, writeFileSync } from 'node:fs'
import { randomInt } from 'node:crypto'
import { accountHome } from '../_shared/launch/entry.mjs'
import { unescaped } from './lexical.mjs'

export const PLUGIN = 'anaguma'
// 制御面の置き場所（ホームからの綴り）。
export const area = `.claude/.local/plugins/${PLUGIN}`

// ホームは OS のアカウントから求める。bb.sh は環境変数から求める。違う場所だと、bb.sh の置いた記録が見えず、守りも封印も働かないので、
// 診断の開始の前に、2 つが同じ場所かを bb.sh が確かめて止める（../entry/node_version.mjs）。
export const homeOf = () => accountHome().replaceAll('\\', '/')
export const baseOf = home => `${home}/${area}`

export const now = () => Math.floor(Date.now() / 1000)

// --- 有無と読み書き。リンクの先はたどらない --------------------------------------------------------------------------

// 無いなら other を返す。確かめられない（権限が無いなど）なら、投げる。守りは止める側に、/clear の持ち越しは封印する側に倒れる。
function unless(work, other) {
  try { return work() } catch (error) {
    if (['ENOENT', 'ENOTDIR'].includes(error.code)) return other
    throw error
  }
}
export const look = path => unless(() => lstatSync(path))
const glance = path => { try { return lstatSync(path) } catch { return undefined } }
export const exists = path => glance(path) !== undefined
export const isFolder = path => glance(path)?.isDirectory() === true
export const isFile = path => glance(path)?.isFile() === true
export const isLink = path => glance(path)?.isSymbolicLink() === true

const contentLimit = 65536
// リンクでない通常のファイルの先頭。NUL があれば、その前まで。読めなければ空。
export function read(path) {
  if (!isFile(path)) return ''
  let file
  try {
    file = openSync(path)
    const data = Buffer.alloc(contentLimit)
    let size = 0
    for (let got = 1; got && size < contentLimit; size += got) got = readSync(file, data, size, contentLimit - size, null)
    return data.toString('latin1', 0, size).split('\0', 1)[0]
  } catch { return '' } finally { if (file !== undefined) closeSync(file) }
}

export const names = folder => unless(() => readdirSync(folder).sort(), [])
// 片づけと知らせでは、一覧できない場所を、何も無いとみなす（記録は残る）。
export const listed = work => { try { return work() } catch { return [] } }
// 名前が . で始まるものは、一時の名前なので見ない。
export const records = folder => names(folder).filter(name => name.endsWith('.json') && !name.startsWith('.'))
export const sessions = base => names(`${base}/control`).filter(name => !name.startsWith('.'))

export function makeFolder(path) {
  if (!exists(path)) try { mkdirSync(path) } catch { /* 下で確かめる */ }
  return isFolder(path)
}
// リンクは、リンクだけを消す。フォルダは消さない。
export function remove(path) {
  try { unlinkSync(path) } catch { /* 下で確かめる */ }
  return !exists(path)
}
export function rename(from, to) {
  try { renameSync(from, to) } catch { return false }
  return true
}
// リンクでない通常のファイルを、何も無い場所へ移す。
export const move = (from, to) => isFile(from) && !exists(to) && rename(from, to) && !exists(from) && isFile(to)
// 同じフォルダの一時の名前に書いてから、置き換える。
export function write(path, text) {
  const draft = `${path}.tmp.${process.pid}`
  if ((exists(path) && !isFile(path)) || exists(draft)) return false
  try { writeFileSync(draft, text + '\n', { encoding: 'latin1', flag: 'wx' }) } catch { remove(draft); return false }
  if (rename(draft, path)) return isFile(path)
  remove(draft)
  return false
}

// --- 欄 --------------------------------------------------------------------------------------------------------------

const field = (name, value, after = '') => { const pattern = new RegExp(`"${name}":${value}${after}`); return text => pattern.exec(text)?.[1] }
const count = '(0|[1-9][0-9]{0,11})'
export const fields = {
  run: field('run_id', '"(r[0-9]{8}T[0-9]{6}Z-[0-9a-f]{8})"'), anyRun: field('run_id', '"([^"\\\\]*)"'),
  python: field('python', '"([^"\\\\]+)"'), config: field('pyvenv_cfg', '"([^"\\\\]+)"'), digest: field('pyvenv_cfg_sha256', '"([0-9a-f]{64})"'),
  created: field('created_epoch', count, '[,}]'), expires: field('expires_epoch', count, '[,}]'), epoch: field('epoch', count, '[,}]'),
  folder: field('cwd_key', '"([^"\\\\]+)"'), project: field('project_key', '"([^"\\\\]+)"'),
  session: field('session_id', '"([A-Za-z0-9._-]{1,128})"'), carried: field('carried_from', '"([A-Za-z0-9._-]{1,128})"')
}
const targetField = field('target_realpath', '"([^"\\\\]*(?:\\\\[^][^"\\\\]*)*)"')
// 診断の対象の実体の場所。欄が無いか空なら ''、綴りを読めなければ undefined。
export function targetOf(text) {
  const value = targetField(text)
  return value === undefined ? '' : unescaped(value)
}

const windowLimit = 28800
// 診断区間の印の期限（書かれた期限と、作成 + 28,800 秒の早いほう）
export const deadlineOf = text => Math.min(Number(fields.expires(text)), Number(fields.created(text)) + windowLimit)
// 今の版の印で、期限の欄を読めて、期限を過ぎている。版の違う印と読めない印は、期限切れとみなさない。
const windowExpired = (text, time) => text.includes('"schema":"bb.window/1"') && time > deadlineOf(text)

const pendingField = /"expires_at":"([0-9]{4})-([0-9]{2})-([0-9]{2})T([0-9]{2}):([0-9]{2}):([0-9]{2})(?:\.[0-9]{1,6})?Z"/
function pendingExpired(text, time) {
  if (!text.includes('"schema":"bb.pending/1"') || text.split('"expires_at"', 3).length !== 2) return false
  const [year, month, day, hour, minute, second] = (pendingField.exec(text) ?? []).slice(1).map(Number)
  if (!(year >= 1970 && month >= 1 && month <= 12 && day >= 1 && day <= 31 && hour <= 23 && minute <= 59 && second <= 60)) return false
  return time > Date.UTC(year, month - 1, day, hour, minute, second) / 1000 // 秒より下は切り捨てる
}

// --- 片づけ ----------------------------------------------------------------------------------------------------------

// 印を一時の名前へ移してから読み直し、期限切れのままなら消す。読む間に書き直された印は、元の場所が空いていれば戻す。
function dropWindow(folder, time) {
  const path = `${folder}/window.json`
  const aside = `${folder}/.window.json.tidy.${process.pid}.${randomInt(32768)}`
  if (exists(aside) || !rename(path, aside)) return
  if (windowExpired(read(aside), time) || exists(path)) remove(aside)
  else rename(aside, path)
}

// 残っていても判定を変えない記録（期限切れの診断区間の印とその一時の名前・期限切れの pending）を消す。消すと、ランチャーがフックを
// 起こさなくなる。封印・sealed-ended・再開した印・読めない記録・版の違う記録は消さない。印の対象の場所の一覧を返す。
export function tidy(base, time) {
  const targets = []
  if (isFolder(`${base}/control`)) for (const name of listed(() => sessions(base))) {
    const folder = `${base}/control/${name}`
    if (!isFolder(folder)) continue
    const text = read(`${folder}/window.json`)
    targets.push(targetOf(text))
    if (windowExpired(text, time)) dropWindow(folder, time)
    for (const item of listed(() => names(folder))) if (item.startsWith('.window.json.tidy.') && windowExpired(read(`${folder}/${item}`), time)) remove(`${folder}/${item}`)
  }
  const pending = `${base}/pending`
  if (isFolder(pending)) for (const name of listed(() => records(pending))) if (pendingExpired(read(`${pending}/${name}`), time)) remove(`${pending}/${name}`)
  return targets.filter(Boolean)
}

// --- /clear の持ち越しの記録（clear-handoff の下）--------------------------------------------------------------------

const windowOf = 60
const keepFor = windowOf * 2
// 記録と今の時刻の差で決める。時計が戻って先の時刻になった記録も、同じ差で扱う。
export const isRecent = (epoch, time) => Math.abs(time - epoch) <= windowOf
export const isStale = (epoch, time) => Math.abs(time - epoch) > keepFor
export const staleBefore = time => time - keepFor

// 持ち越しの記録。リンク・通常のファイルでない・読めない・時刻の無い記録は broken。欄が無ければ、どれとも結ぶ ? にする。
export function handoff(path) {
  const text = read(path)
  const epoch = fields.epoch(text)
  return { broken: epoch === undefined, epoch: Number(epoch), folder: fields.folder(text) ?? '?', project: fields.project(text) ?? '?', run: fields.run(text) ?? '', session: fields.session(text) ?? '' }
}
