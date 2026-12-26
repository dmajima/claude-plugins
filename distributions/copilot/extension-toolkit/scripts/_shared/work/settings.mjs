// プラグインごとの設定と状態の保存。項目の意味は各プラグインが決め、ここは、書式版と、置き換えの安全だけを受け持つ。
import { existsSync, realpathSync } from 'node:fs'
import { userInfo } from 'node:os'
import { dirname, isAbsolute } from 'node:path'
import { Refusal, check, toJson } from './report.mjs'
import { area, openProject } from './repository.mjs'
import { digest, isDeviceName, openStore, sizeLimit } from './storage.mjs'

// 名前は、標準の plugin.json の name の規則（1〜64 文字の英小文字・数字・ハイフン・ピリオド）に合うものだけ。
const pluginName = /^(?!.*(?:--|\.\.))[a-z0-9](?:[a-z0-9.-]{0,62}[a-z0-9])?$/
const fileName = /^[A-Za-z0-9][A-Za-z0-9._-]{0,94}\.json$/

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
  check(file !== undefined && fileName.test(file) && !isDeviceName(file), 'USAGE',
    '--file は、.json で終わる 100 文字までの単一の名前（英数字・_・-・.）')
  const place = scope === 'user' ? { files: openStore(accountHome()) } : openProject(root, 'plugins')
  const folder = `${area}/plugins/${plugin}`
  return { ...place, scope, folder, path: `${folder}/${file}`, lock: `${folder}/${file}.lock` }
}

// 最上位がオブジェクトで、正の整数の formatVersion を持つこと。読み書きの往復で値が変わる数（2^53 を超える整数など）は、
// 黙って丸めないよう、ここで拒む。
function parse(data, reason) {
  let value
  try {
    value = JSON.parse(new TextDecoder('utf-8', { fatal: true }).decode(data), (key, item, { source }) => {
      const kept = typeof item !== 'number' || (Number.isFinite(item) && (Number.isSafeInteger(item) || !/^-?\d+$/.test(source)))
      check(kept, reason, '正確に表せない数がある。文字列にする')
      return item
    })
  } catch (error) {
    throw error instanceof Refusal ? error : new Refusal(reason, 'JSON として読めない')
  }
  // 配列や文字列は formatVersion を持てないので、最上位がオブジェクトであることも、これで決まる。
  check(Number.isSafeInteger(value?.formatVersion) && value.formatVersion > 0, reason,
    '最上位をオブジェクトにし、formatVersion に正の整数の書式版を付ける')
  return value
}

async function readInput() {
  check(!process.stdin.isTTY, 'USAGE', '保存する JSON を、標準入力から渡す')
  const parts = []
  let size = 0
  for await (const part of process.stdin) {
    size += part.length
    check(size <= sizeLimit, 'FILE_TOO_LARGE', `標準入力（上限は ${sizeLimit} バイト）`)
    parts.push(part)
  }
  return Buffer.concat(parts)
}

// 除外の状態は、案件の側に置くときだけの項目。
const exclusion = place => (place.ignored ? { ignored: place.ignored() } : {})

export function getSettings(options) {
  const place = settingsPlace(options)
  const data = place.files.read(place.path)
  return { scope: place.scope, path: place.path, sha: digest(data), value: data && parse(data, 'SETTINGS_INVALID'), ...exclusion(place) }
}

export async function putSettings(options, clock) {
  const { sha: expected = 'none', owner, gitignore, apply } = options
  check(gitignore === undefined || options.scope !== 'user', 'USAGE', '--gitignore は、--scope user では使えない')
  const value = parse(await readInput(), 'INPUT_INVALID')
  const data = toJson(value, 2) + '\n'
  const { files, scope, folder, path, lock, ...project } = settingsPlace(options)
  const current = files.read(path)
  if (current) {
    const { formatVersion } = parse(current, 'SETTINGS_INVALID')
    check(formatVersion <= value.formatVersion, 'SETTINGS_NEWER', `今は ${formatVersion}、保存しようとしたのは ${value.formatVersion}`)
  }
  const report = () => ({ ...exclusion(project), ...(project.ignored && { gitignoreAnswer: gitignore ?? null }) })
  if (!apply) {
    return { preview: true, scope, path, sha: digest(current), conflict: digest(current) !== expected, ...report(),
      ...(project.ignored && { gitignoreAppend: gitignore === 'add' ? project.addIgnoreLine(false) : null }) }
  }

  const conflict = () => {
    throw new Refusal('SETTINGS_CONFLICT', 'settings get で読み直し、変更を合わせてから、やり直す', { sha: digest(files.read(path)) })
  }
  // 書式版を確かめた内容も、置き換える直前の内容も、呼び出し元が読んだものと同じであること。
  if (digest(current) !== expected) conflict()
  files.folder(folder)
  return files.exclusive(lock, { owner, target: `${options.plugin}/${options.file}`, clock }, () => {
    if (digest(files.read(path)) !== expected) conflict()
    const added = project.ignored && { gitignoreAppend: gitignore === 'add' ? project.addIgnoreLine(true) : null }
    if (!files.replace(path, expected, data)) conflict()
    return { scope, path, sha: digest(data), ...report(), ...added }
  }, () => {
    const { facts, text } = files.blocker(lock, clock())
    throw new Refusal('SETTINGS_LOCKED', text, { lock: facts })
  })
}
