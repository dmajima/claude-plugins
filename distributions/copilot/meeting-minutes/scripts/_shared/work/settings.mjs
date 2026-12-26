// プラグインごとの設定と状態の保存。項目の意味は各プラグインが決め、書式の Schema で渡す。ここは、書式版・Schema・保存しては
// いけない値の検査と、置き換えの安全を受け持つ。
import { existsSync, readFileSync, realpathSync, statSync } from 'node:fs'
import { userInfo } from 'node:os'
import { dirname, isAbsolute, resolve } from 'node:path'
import { conform, parse, refuseCarried, refuseSecrets } from './format.mjs'
import { Refusal, check, toJson } from './report.mjs'
import { area, openProject, refuseNested } from './repository.mjs'
import { readSchema } from './schema.mjs'
import { digest, isDeviceName, openStore, sizeLimit } from './storage.mjs'

// 名前は、標準の plugin.json の name の規則（1〜64 文字の英小文字・数字・ハイフン・ピリオド）に合うものだけ。
const pluginName = /^(?!.*(?:--|\.\.))[a-z0-9](?:[a-z0-9.-]{0,62}[a-z0-9])?$/
const fileName = /^[A-Za-z0-9][A-Za-z0-9._-]{0,94}\.json$/
// 未除外の扱いの答えを、このスクリプトが残すファイル。プラグインの設定の名前には使わせない。
const answerFile = 'workspace.json'

// ホームは OS のアカウント情報から求める。HOME と USERPROFILE は、開いたリポジトリの設定で上書きできるので使わない
// （os.homedir() は、それらに従う）。
function accountHome() {
  let home = ''
  try { home = userInfo().homedir } catch { /* アカウント情報に無い利用者。下で止める */ }
  check(home && isAbsolute(home) && existsSync(home) && dirname(home) !== home, 'HOME_UNKNOWN')
  return realpathSync.native(home)
}

export function settingsPlace({ root, plugin, file, scope = 'project' }) {
  check(plugin !== undefined && pluginName.test(plugin) && !isDeviceName(plugin), 'USAGE',
    '--plugin は、plugin.json の name（1〜64 文字の英小文字・数字・ハイフン・ピリオド）')
  check(file !== undefined && fileName.test(file) && !isDeviceName(file) && file.toLowerCase() !== answerFile, 'USAGE',
    `--file は、.json で終わる 100 文字までの単一の名前（英数字・_・-・.）。${answerFile} は、このスクリプトが使う`)
  const folder = `${area}/plugins/${plugin}`
  const place = scope === 'user' ? { files: openStore(accountHome()) } : openProject(root, 'plugins')
  if (scope !== 'user') refuseNested(place.files, folder)
  return { ...place, scope, folder, path: `${folder}/${file}`, lock: `${folder}/${file}.lock` }
}

// --- 渡されたファイル ---------------------------------------------------------------------------------------

function readGiven(given, name, reason) {
  const path = resolve(given)
  const info = statSync(path, { throwIfNoEntry: false })
  check(info?.isFile(), reason, `${name} のファイルが無い: ${path}`)
  check(info.size <= sizeLimit, 'FILE_TOO_LARGE', `${name}（上限は ${sizeLimit} バイト）`)
  return readFileSync(path)
}

// 標準入力は、シェルによって文字コードが変わる（Windows PowerShell 5.1 では、日本語が ? に化ける）。--input を先に使う。
async function readInput(given) {
  if (given !== undefined) return readGiven(given, '--input', 'INPUT_INVALID')
  check(!process.stdin.isTTY, 'USAGE', '保存する JSON を、--input か標準入力で渡す')
  const parts = []
  let size = 0
  for await (const part of process.stdin) {
    size += part.length
    check(size <= sizeLimit, 'FILE_TOO_LARGE', `標準入力（上限は ${sizeLimit} バイト）`)
    parts.push(part)
  }
  return Buffer.concat(parts)
}

function schemaFrom(given) {
  if (given === undefined) return undefined
  const data = readGiven(given, '--schema', 'SCHEMA_INVALID')
  return readSchema(data)
}

// --- 未除外の扱いの答え -------------------------------------------------------------------------------------

// 記録が無いか、読めなければ null。読めない記録は、答えとして扱わない。
function answerFrom(data) {
  let answer = null
  try { answer = data && parse(data, 'SETTINGS_INVALID') } catch (error) { if (!(error instanceof Refusal)) throw error }
  return answer?.formatVersion === 1 && ['add', 'skip'].includes(answer.gitignore) ? answer.gitignore : null
}

const answerOf = ({ files, folder }) => answerFrom(files.read(`${folder}/${answerFile}`))

// 同じ答えの記録があれば、そのまま残す。中身は誰が書いても同じ意味なので、ロックは取らず、変わっていたら読み直す。
function recordAnswer({ files, folder }, gitignore, now) {
  const path = `${folder}/${answerFile}`
  const data = toJson({ formatVersion: 1, gitignore, answeredAt: now.toISOString() }, 2) + '\n'
  for (let tries = 1; tries <= 5; tries++) {
    const old = files.read(path)
    if (answerFrom(old) === gitignore) return
    check(!old || answerFrom(old), 'SETTINGS_INVALID', `${path} を上書きしない。中身を確かめて、直すか消す`)
    if (files.replace(path, digest(old), data)) return
  }
  throw new Refusal('SETTINGS_CONFLICT', path)
}

// --- 読み書き -----------------------------------------------------------------------------------------------

// 未除外についての項目は、案件の側に置くときだけ返す。
const exclusion = (place, answer) => (place.ignored ? { ignored: place.ignored(place.folder + '/', place.path), gitignoreAnswer: answer ?? answerOf(place) } : {})

export function getSettings(options) {
  const schema = schemaFrom(options.schema)
  const place = settingsPlace(options)
  const data = place.files.read(place.path)
  const value = data && parse(data, 'SETTINGS_INVALID')
  if (value) {
    refuseSecrets(value)
    conform(schema, value, '既にある設定ファイル')
  }
  return { scope: place.scope, path: place.path, sha: digest(data), value, schemaChecked: Boolean(schema), ...exclusion(place) }
}

export async function putSettings(options, clock) {
  const { sha: expected = 'none', owner, gitignore, apply } = options
  check(gitignore === undefined || options.scope !== 'user', 'USAGE', '--gitignore は、--scope user では使えない')
  const schema = schemaFrom(options.schema)
  const value = parse(await readInput(options.input), 'INPUT_INVALID')
  refuseSecrets(value)
  refuseCarried(value, schema)
  conform(schema, value, '保存する内容')
  const data = toJson(value, 2) + '\n'

  const place = settingsPlace(options)
  const { files, scope, folder, path, lock } = place
  const current = files.read(path)
  if (current) {
    const { formatVersion } = parse(current, 'SETTINGS_INVALID')
    const versions = `今は ${formatVersion}、保存しようとしたのは ${value.formatVersion}`
    check(formatVersion <= value.formatVersion, 'SETTINGS_NEWER', versions)
    // 書式を変えて同じファイルに書くと、更新の遅いホストにある前の版が、読むことも書くこともできなくなる。
    check(formatVersion === value.formatVersion, 'SETTINGS_FORMAT_CHANGED', `${versions}。新しい書式は、新しい名前のファイルに書く`)
  }
  const report = () => ({ schemaChecked: Boolean(schema), ...exclusion(place, gitignore) })
  if (!apply) {
    return { preview: true, scope, path, sha: digest(current), conflict: digest(current) !== expected, ...report(),
      ...(place.ignored && { gitignoreAppend: gitignore === 'add' ? place.addIgnoreLine(false) : null }) }
  }

  const conflict = () => {
    throw new Refusal('SETTINGS_CONFLICT', 'settings get で読み直し、変更を合わせてから、やり直す', { sha: digest(files.read(path)) })
  }
  // 書式版を確かめた内容も、置き換える直前の内容も、呼び出し元が読んだものと同じであること。
  if (digest(current) !== expected) conflict()
  files.folder(folder)
  return files.exclusive(lock, { owner, target: `${options.plugin}/${options.file}`, clock }, () => {
    if (digest(files.read(path)) !== expected) conflict()
    const added = place.ignored && { gitignoreAppend: gitignore === 'add' ? place.addIgnoreLine(true) : null }
    if (gitignore) recordAnswer(place, gitignore, clock())
    if (!files.replace(path, expected, data)) conflict()
    return { scope, path, sha: digest(data), ...report(), ...added }
  }, () => {
    const { facts, text } = files.blocker(lock, clock())
    throw new Refusal('SETTINGS_LOCKED', text, { lock: facts })
  })
}
