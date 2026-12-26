// 同梱の Python（routing/ と commands/）を起こす。索引と採点は、Python の側が受け持つ。
//
// 動かすのは、利用者の領域に作った 2 つの環境の python だけ。PATH の Python は、1 つ目の環境を作るときにだけ使う。
//   <venvBase>/runtime/workspace/.venv   標準ライブラリだけの環境。このモジュールが作る。外部とは通信しない
//   <venvBase>/.venv                     任意の埋め込みの環境。routing/venv_lifecycle.py が作り、作り直し、消す
import { spawnSync } from 'node:child_process'
import { accessSync, constants, lstatSync, mkdirSync, readFileSync, statSync, writeFileSync } from 'node:fs'
import { delimiter, dirname, join } from 'node:path'
import { fileURLToPath } from 'node:url'
import { accountHome, HookFailure, narrowPath } from '../_shared/launch/entry.mjs'
import { findPlaces, hasLink, isFull, isLocal } from './places.mjs'

const windows = process.platform === 'win32'
const here = dirname(fileURLToPath(import.meta.url))
export const pluginRoot = join(here, '../..')
// 開いたリポジトリの .py と、PYTHON で始まる変数を読ませない（-I）。配布物の中に __pycache__ を書かせない（-B）。
const isolated = ['-I', '-B', '-X', 'utf8']
const outputLimit = 8 * 1024 * 1024
const reserve = 1000 // 締め切りの前に、子を止めて後始末をするための余り（ミリ秒）
const askLimit = 10_000 // PATH の候補 1 つに、答えを待つ上限（ミリ秒）。固まったものは飛ばして、次を試す
const minimum = [3, 11] // Codex の設定を読む tomllib が、3.11 から標準で入る。両ホストで同じにする
const enough = ([major, minor]) => major > minimum[0] || (major === minimum[0] && minor >= minimum[1])

const mark = 'skill-router-runtime-2'
const earlierMark = 'skill-router-runtime-1' // 所有の印を持たない、前の形の環境

// 開いたプロジェクトの設定で変えられる変数のうち、別の Python・別の設定・別の置き場を指せるものを渡さない。ランチャーが入口に渡した変数も外す。
// 操作からの起動でもフックと同じになるように、ランチャーが外す LD_ と SSL_CERT_ などの変数も、ここで外す。
// pip の変数は、取得先・プロキシ・証明書・待ち時間の指定だけを残す。依存の一覧が内容の SHA-256 を固定しているので、
// 取得先が変わっても、一覧と違うものは入らない。モデルの内容は固定していないので、その取得先（HF_ENDPOINT）は渡さない。
// 取得先を変えたい利用者は、<venvBase>/config.json に書く（routing/embedding_client.py）。
const dropped = /^(?:GIT_.*|LAUNCH_.*|SKILL_ROUTER_.*|PYTHON.*|PYENV.*|PIP_.*|LD_.*|DYLD_.*|SSL_CERT_.*|VIRTUAL_ENV|XDG_CONFIG_(?:HOME|DIRS)|HF_ENDPOINT|HUGGINGFACE_CO_STAGING|HOME|USERPROFILE|CLAUDE_(?:PLUGIN_DATA|CONFIG_DIR|PROJECT_DIR)|CODEX_HOME)$/i
const kept = /^PIP_(?:(?:EXTRA_)?INDEX_URL|NO_INDEX|FIND_LINKS|TRUSTED_HOST|PROXY|(?:CLIENT_)?CERT|(?:NO_)?CACHE_DIR|(?:DEFAULT_)?TIMEOUT|RETRIES)$/i

// 保存先は、places.mjs が決めたものを渡す。Python の側では決め直さない。
function environment({ host, config, project }, { home, base, venvBase }) {
  const rest = Object.entries(process.env).filter(([name]) => kept.test(name) || !dropped.test(name))
  // ホームの分からないアカウントでは、pip などがキャッシュを置く先として、自分の置き場を渡す。
  const at = home ?? venvBase
  return {
    ...Object.fromEntries(rest), ...(at && { HOME: at, USERPROFILE: at }), SKILL_ROUTER_HOST: host, CLAUDE_PROJECT_DIR: project,
    ...(base && { SKILL_ROUTER_BASE: base }), ...(venvBase && { SKILL_ROUTER_VENV_BASE: venvBase }),
    ...(config && { [host === 'codex' ? 'CODEX_HOME' : 'CLAUDE_CONFIG_DIR']: config }),
    PYTHONUTF8: '1', PYTHONIOENCODING: 'utf-8', PYTHONDONTWRITEBYTECODE: '1'
  }
}

// OS に記録の無いアカウント（コンテナの任意の uid など）では、ホームが分からない。環境変数のホームは信用しないので、
// 使う場所が全て渡されているときだけ、ホームなしで続ける。
function homeFor({ host, data, config }) {
  try { return accountHome() } catch (error) {
    if (isFull(config) && (host === 'codex' || isFull(data))) return null
    throw error
  }
}

// 1 回の実行で使うもの。given は places.mjs の findPlaces と同じ形。folders は、開いたリポジトリとみなす場所で、
// その中にある実行ファイルを使わない。until は Date.now() と同じ数え方の締め切り（省くと無し）。
export function openRouter(given, folders, until = Infinity) {
  const router = { ...findPlaces(given, homeFor(given)), host: given.host, until }
  narrowPath(folders)
  return { ...router, env: environment(given, router) }
}

// limit は、この 1 回だけの上限。それで切れたときは、締め切りを過ぎたとみなさず、起こせなかったものとして返す。
function start({ env, until }, file, args, { limit = Infinity, ...options } = {}) {
  const left = until - Date.now() - reserve
  if (left <= 0) throw new HookFailure('TIME_LIMIT')
  const wait = Math.min(left, limit)
  const result = spawnSync(file, args, { cwd: here, env, encoding: 'utf8', killSignal: 'SIGKILL', maxBuffer: outputLimit, windowsHide: true, ...(Number.isFinite(wait) && { timeout: wait }), ...options })
  if (result.error?.code === 'ETIMEDOUT' && wait === left) throw new HookFailure('TIME_LIMIT')
  return result
}

// 同梱のスクリプトが、置き場を使わないと決めたときの終了コード（routing/config_io.py の EXIT_STORAGE_REFUSED）。
export const refused = 3
// script は scripts/ からの相対。{ status, stdout, stderr } を返す。
export const runPython = (router, python, script, args = [], options = {}) => start(router, python, [...isolated, join(here, '..', script), ...args], options)

const isFolder = path => statSync(path, { throwIfNoEntry: false })?.isDirectory() ?? false
const exists = path => lstatSync(path, { throwIfNoEntry: false }) !== undefined
// 印のファイルの中身。通常のファイルでなければ null。
function readMark(path) {
  try { return lstatSync(path).isFile() ? readFileSync(path, 'utf8').replace(/\n+$/, '') : null } catch { return null }
}
function runnable(path) {
  try { accessSync(path, constants.X_OK); return statSync(path).isFile() } catch { return false }
}

// 環境のもとになった Python が残っていて、版が足りるか。消えていると、環境の中の python は動かない。pyvenv.cfg が無ければ false。
function current(venv) {
  const text = readMark(join(venv, 'pyvenv.cfg')) ?? ''
  const value = key => new RegExp(`^${key}\\s*=\\s*(.+?)\\s*$`, 'm').exec(text)?.[1] ?? ''
  const home = value('home')
  // 見る権限が無いだけなら、残っているとみなす。
  const there = path => { try { return exists(path) } catch { return true } }
  return isFull(home) && there(windows ? join(home, 'python.exe') : home) && enough(value('version').split('.').map(Number))
}

// できあがっていて、いまも使える環境の python。pyvenv.cfg と、最後に書かれる印がそろっていなければ null。
// 作りかけや、python だけを置いたフォルダを動かさないため。Linux の bin/python はリンクなので、指す先が動けばよい。
function readyPython(folder) {
  const venv = join(folder, '.venv')
  if (hasLink(venv) || readMark(join(folder, '.venv-ready')) === null || !current(venv)) return null
  const places = windows ? [['Scripts', 'python.exe'], ['bin', 'python.exe']] : [['bin', 'python']]
  for (const [inner, name] of places) {
    if (runnable(join(venv, inner, name)) && !lstatSync(join(venv, inner)).isSymbolicLink()) return join(venv, inner, name)
  }
  return null
}
// 依存の一覧が変わったかは、Python の側（venv_lifecycle.py）が、次の開始のときに見る。
export const embeddingPython = ({ venvBase }) => venvBase && readyPython(venvBase)
// 作り終えた印はあるのに、もとの Python が消えたか、版が古い埋め込みの環境。Python の側に、作り直させる。
export const embeddingOutdated = ({ venvBase }) => {
  const venv = venvBase && join(venvBase, '.venv')
  return Boolean(venv) && !hasLink(venv) && readMark(join(venvBase, '.venv-ready')) !== null && readMark(join(venv, 'pyvenv.cfg')) !== null && !current(venv)
}

// 作り終えた環境なら { python }。python が null なのは、もう使えない環境。作りかけと、誰が作ったか分からないものでは null。
function runtimeAt(workspace, first) {
  const found = readMark(join(workspace, '.venv-ready'))
  const sound = found === mark ? readMark(join(workspace, '.venv', '.skill-router-runtime')) === mark : first && found === earlierMark
  return sound ? { python: readyPython(workspace) } : null
}

const question = "import sys,venv;sys.stdout.reconfigure(encoding='utf-8');print('.'.join(map(str,sys.version_info[:2])),sys.executable)"
// 候補を 1 度起こして、版と、実体の場所を答えさせる。Windows の Store の入口（中身の無い python.exe）は、ここで落ちる。
// pyenv の入口（python.bat）はそのままでは起こせないので、cmd から起こす。渡すのは、この固定の文だけにする
// （cmd と .bat が読み替える % を含めない）。
function ask(router, path) {
  const shim = path.endsWith('.bat')
  if (shim && path.includes('%')) return null
  const { status, stdout } = shim
    ? start(router, 'C:\\Windows\\System32\\cmd.exe', ['/d', '/s', '/v:off', '/c', `""${path}" ${isolated.join(' ')} -c "${question}""`], { windowsVerbatimArguments: true, limit: askLimit })
    : start(router, path, [...isolated, '-c', question], { limit: askLimit })
  const [, major, minor, real] = /^(\d+)\.(\d+) (.+)$/.exec(status === 0 ? stdout.trim() : '') ?? []
  return isLocal(real) && exists(real) ? { path: real, version: [Number(major), Number(minor)] } : null
}

// 1 つ目の環境を作るときにだけ使う Python。Windows では、python3 が Store の入口だけのことがあるので、python を先に見る。
// 無ければ、理由を投げる。PYTHON_OLD は、動くものはあったが、版が足りなかったとき（見つかった版を添える）。
export function findPython(router) {
  const names = windows || process.env.VIRTUAL_ENV ? ['python', 'python3'] : ['python3', 'python']
  const folders = [...new Set((process.env.PATH ?? '').split(delimiter).filter(isLocal))]
  let old = null
  for (const name of names) for (const folder of folders) {
    for (const file of windows ? [`${name}.exe`, `${name}.bat`] : [name]) {
      const path = join(folder, file)
      if (!(windows ? exists(path) : runnable(path))) continue
      const found = ask(router, path)
      if (found && enough(found.version)) return found.path
      old ??= found && found.version.join('.')
    }
  }
  throw old ? new HookFailure('PYTHON_OLD', old) : new HookFailure('PYTHON_MISSING')
}

function claim(workspace) {
  try {
    mkdirSync(workspace, { recursive: true, mode: 0o700 })
    mkdirSync(join(workspace, '.venv'), { mode: 0o700 })
    return true
  } catch (error) {
    if (error.code === 'EEXIST' && isFolder(join(workspace, '.venv'))) return false // ほかの開始が、先に確保した
    throw new HookFailure('RUNTIME_FAILED')
  }
}

// 標準ライブラリだけの環境の python。無ければ null。create のときだけ作り、作れなければ理由を投げる。
// .venv を新しく作れた 1 つの処理だけが、そこに環境を作る。途中で止まったもの、誰が作ったか分からないもの、もとの Python が
// 消えたか古くて使えないものは、続きを作らず、動かさず、消さずに、次の番号の場所で作り直す。
export function runtimePython(router, { create = false } = {}) {
  const root = router.venvBase && join(router.venvBase, 'runtime')
  if (!root) return null
  const place = turn => turn ? join(root, `recovery-${turn}`, 'workspace') : join(root, 'workspace')
  for (let turn = 0; ; turn++) {
    const workspace = place(turn), next = place(turn + 1)
    if (hasLink(join(workspace, '.venv'))) throw new HookFailure('PLACE_UNKNOWN')
    const found = runtimeAt(workspace, turn === 0)
    if (found?.python) return found.python
    if (isFolder(next)) continue
    if (!create) return null
    if (!exists(join(workspace, '.venv')) && !exists(join(workspace, '.venv-ready'))) {
      const python = findPython(router)
      if (claim(workspace)) {
        const venv = join(workspace, '.venv')
        writeFileSync(join(venv, '.skill-router-runtime'), mark + '\n', { flag: 'wx', mode: 0o600 })
        if (start(router, python, [...isolated, '-m', 'venv', '--without-pip', venv]).status !== 0) throw new HookFailure('RUNTIME_FAILED')
        writeFileSync(join(workspace, '.venv-ready'), mark + '\n', { flag: 'wx', mode: 0o600 })
        return runtimeAt(workspace, turn === 0)?.python ?? null
      }
    }
    if (found) continue // 作り終えたが、もう使えない環境。ほかの処理を待つ意味は無い
    // 同時に始まったほかの処理が作り終えるのを、少しだけ待つ。
    for (let wait = 0; wait < 20; wait++) {
      const done = runtimeAt(workspace, turn === 0)
      if (done?.python) return done.python
      if (isFolder(next)) break
      if (router.until - Date.now() <= reserve) throw new HookFailure('TIME_LIMIT')
      Atomics.wait(new Int32Array(new SharedArrayBuffer(4)), 0, 0, 100)
    }
    process.stderr.write('skill-router: preserving incomplete runtime. Using a separate recovery workspace.\n')
  }
}

// venv_lifecycle.py が選んだ python。答えをそのまま実行せず、埋め込みの環境の python と同じときだけ使う。
export function preparedPython(router, answer, fallback) {
  const found = embeddingPython(router)
  const spell = path => windows ? join(path, '.').toLowerCase() : join(path, '.')
  return found && answer.trim() && spell(answer.trim()) === spell(found) ? found : fallback
}
