// 保存先の決め方と、自動推薦を止める印。フックと操作のスクリプトの両方が使う。
// 決めるのは、ここだけ。Python の側（routing/config_io.py）は、決まった 2 つの場所を環境変数で受け取る（渡すのは lib/python.mjs）。
//
//   base      索引・設定・記録・ログ。Claude Code では、開いたリポジトリの中になることがある
//   venvBase  推薦が動かす Python と、依存の導入を有効にする設定。リポジトリの中は見ない。受け取ったリポジトリに
//             同梱された Python を動かさないための境界なので、base と同じにしない
import { spawnSync } from 'node:child_process'
import { accessSync, constants, existsSync, lstatSync, mkdirSync, realpathSync, statSync } from 'node:fs'
import { basename, dirname, join, relative, sep } from 'node:path'
import { fileURLToPath } from 'node:url'
import { accountHome } from '../_shared/launch/entry.mjs'

const windows = process.platform === 'win32'
const here = dirname(fileURLToPath(import.meta.url))
const own = ['.local', 'plugins', 'skill-router']

// 手元のドライブ（Windows）か / から始まる綴り。相対の場所は、開いたリポジトリの中を指し得るので使わない。
export const isLocal = path => typeof path === 'string' && !path.includes('\0') && (windows ? /^[A-Za-z]:[\\/]/ : /^\//).test(path)
// 保存先には、Windows のネットワークの場所（\\サーバー\共有\…）も使える。名前の読み替えを止める \\?\ と、装置を指す \\.\ は使わない。
export const isFull = path => isLocal(path) || (windows && typeof path === 'string' && !path.includes('\0') && /^[\\/]{2}[^\\/?.][^\\/]*[\\/][^\\/]+/.test(path))

// 途中のどこかにリンクがあるか。リンクがあると、書く場所を、リポジトリを作った側が選べる。
export function hasLink(path) {
  for (let at = path; ; at = dirname(at)) {
    try { if (lstatSync(at, { throwIfNoEntry: false })?.isSymbolicLink()) return true } catch { return true }
    if (dirname(at) === at) return false
  }
}

// 親へたどって、最初に .git のある場所。ホームが分かれば、それより上は見ない。無ければ null。
export function repositoryRoot(from, home) {
  if (!isFull(from)) return null
  const spell = path => windows ? path.toLowerCase() : path
  for (let at = join(from, '.'); ; at = dirname(at)) {
    const top = dirname(at) === at
    if (top && !windows) return null // / そのものは、プロジェクトとみなさない
    if (existsSync(join(at, '.git'))) return at
    if (top || (home && spell(at) === spell(join(home, '.')))) return null
  }
}

// 専用のデータ領域。無ければ作る。相対の値、作れない場所、書けない場所は使わない。
function dataFolder(value, home) {
  const text = (value ?? '').trim()
  const path = home && (text === '~' || text.startsWith('~/')) ? home + text.slice(1) : text
  if (!isFull(path)) return null
  try {
    mkdirSync(path, { recursive: true })
    accessSync(path, constants.W_OK)
    return join(path, '.')
  } catch { return null }
}

// Claude Code は、専用のデータ領域の場所（CLAUDE_PLUGIN_DATA）をフックにだけ渡し、道具から起こした操作には渡さない。
// 操作は、自分の導入先（root）から、フックと同じ領域を求める。
//   <設定フォルダ>/plugins/cache/<市場>/<名前>/<版>/ に対して、<設定フォルダ>/plugins/data/<名前>-<市場>/
// 記号のある名前がどう綴られるかは確かめていないので、推測しない。導入先の形が違うとき（--plugin-dir など）と、
// 領域がまだ無いときも、答えない。
// root は実体の場所なので、設定フォルダ（config）がリンクだと、フックが受け取る綴りと違う。同じ場所なら設定フォルダの側の
// 綴りで答え、途中のリンクの扱い（findPlaces）をフックとそろえる。
export function installedData(root, config) {
  const plugin = dirname(root), market = dirname(plugin), cache = dirname(market)
  const names = [basename(plugin), basename(market)]
  if (basename(cache) !== 'cache' || basename(dirname(cache)) !== 'plugins' || !names.every(name => /^[A-Za-z0-9_-]+$/.test(name))) return undefined
  const data = join(dirname(cache), 'data', names.join('-'))
  if (!statSync(data, { throwIfNoEntry: false })?.isDirectory()) return undefined
  try {
    const spelled = join(config || join(accountHome(), '.claude'), 'plugins', 'data', names.join('-'))
    if (realpathSync.native(spelled) === realpathSync.native(data)) return spelled
  } catch { /* 設定フォルダを決められない、別の設定フォルダに導入してある */ }
  return data
}

function profileFolder(host, config, home) {
  const folder = config || (home && join(home, host === 'codex' ? '.codex' : '.claude'))
  if (!isFull(folder)) return null
  const path = join(folder, ...own)
  return hasLink(path) ? null : path
}

// host は claude か codex。data は専用のデータ領域、config は設定フォルダ、project は開いたプロジェクトの場所。
// どれも、呼び出す側がホストの環境変数と入力から取って渡す。Codex は、専用のデータ領域とリポジトリの中を使わない。
// home は、OS に記録の無いアカウントでは null（lib/python.mjs の openRouter）。
// flags は、止める印を探す場所の全部。使えない場所は null。
export function findPlaces({ host, data, config, project }, home = accountHome()) {
  const profile = profileFolder(host, config, home)
  if (host === 'codex') return { home, base: profile, venvBase: profile, flags: [profile] }
  const given = dataFolder(data, home)
  const root = repositoryRoot(project, home)
  const inside = root && join(root, '.claude', ...own)
  const shared = inside && !hasLink(inside) ? inside : null
  const flags = [given, shared, profile]
  // 割り当てられた領域の途中がリンクなら、そこには書かず、ほかの場所にも移らない。
  if (given && hasLink(given)) return { home, base: null, venvBase: null, flags }
  return { home, base: given ?? shared ?? profile, venvBase: given ?? profile, flags }
}

export const flagOf = base => join(base, 'disabled')
// 印は、どれか 1 つの場所にあれば効く。
export const isDisabled = ({ flags }) => flags.some(base => base && statSync(flagOf(base), { throwIfNoEntry: false })?.isFile())

// Git に尋ねる。対象は -C で渡し、開いたリポジトリの設定にある命令を起こさず、GIT_ で始まる変数にも従わない。
// 部分的な複製に足りないものを、その設定が決める取得先（命令のこともある）へ取りに行かせない。
function git(root, home, args) {
  const env = Object.fromEntries(Object.entries(process.env).filter(([name]) => !/^(?:GIT_.*|XDG_CONFIG_HOME|HOME|USERPROFILE)$/i.test(name)))
  const { status, stdout, stderr } = spawnSync('git', ['-C', root, '--no-optional-locks', '-c', 'core.fsmonitor=false', ...args],
    { cwd: here, env: { ...env, ...(home && { HOME: home, USERPROFILE: home }), LC_ALL: 'C', GIT_TERMINAL_PROMPT: '0', GIT_ALLOW_PROTOCOL: 'none', GIT_NO_LAZY_FETCH: '1' }, encoding: 'utf8', timeout: 10000, windowsHide: true, stdio: ['ignore', 'pipe', 'pipe'] })
  // 索引や木を読み切れないと、誤りを書き、足りない一覧を返したまま 0 で終わることがある。答えとして扱わない。
  return { status: /^(?:error|fatal|BUG): /m.test(stderr ?? '') ? null : status, stdout }
}

// 印を書いてよい場所か。リンクを通る場所、Git のルートそのもの、追跡されている場所では false。
// 除外の設定に入っていないことは、止める理由にせず、状態として返す（ignored。Git の外なら null）。
export function checkStorage(base, home) {
  const refused = { usable: false, ignored: null, line: null }
  const flag = flagOf(base)
  if (/[\r\n]/.test(base) || hasLink(flag)) return refused
  const found = lstatSync(flag, { throwIfNoEntry: false })
  if (found && !found.isFile()) return refused
  let root = base
  while (!lstatSync(join(root, '.git'), { throwIfNoEntry: false })) {
    if (dirname(root) === root) return { usable: true, ignored: null, line: null }
    root = dirname(root)
  }
  if (root === base) return refused
  const scope = relative(root, base).split(sep).join('/')
  const tracked = git(root, home, ['--literal-pathspecs', 'ls-files', '-z', '--', scope + '/'])
  if (tracked.status !== 0 || tracked.stdout) return refused
  const { status } = git(root, home, ['check-ignore', '--no-index', '-q', '--', scope + '/disabled'])
  if (status !== 0 && status !== 1) return refused
  const local = scope.indexOf('.local/')
  return { usable: true, ignored: status === 0, line: '/' + (local < 0 ? scope + '/' : scope.slice(0, local + 7)) }
}
