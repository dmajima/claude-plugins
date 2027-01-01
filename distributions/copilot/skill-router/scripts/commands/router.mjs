// 自動推薦の操作の入口。スキルの手順が、ここだけを通す。対象のホストは推測せず、1 つ目の引数で受け取る。
//   node router.mjs <claude|codex> router-status [--clean [--apply <照合値>]]
//   node router.mjs <claude|codex> router-rebuild
//   node router.mjs <claude|codex> router-toggle [status|on|off]
//   node router.mjs <claude|codex> router-embedding-cache [--show <プラグイン名:スキル名> | --clear [--apply <照合値>]]
// 終了コードは、0 が成功、1 が失敗、2 が引数の誤り。
import { closeSync, lstatSync, mkdirSync, openSync, rmSync, statSync } from 'node:fs'
import { HookFailure } from '../_shared/launch/entry.mjs'
import { checkStorage, flagOf, installedData, isDisabled, isFull } from '../lib/places.mjs'
import { embeddingPython, openRouter, pluginRoot, refused, runPython, runtimePython } from '../lib/python.mjs'

const usage = '使い方: node router.mjs <claude|codex> <router-status|router-rebuild|router-toggle|router-embedding-cache> [引数]'
const failed = 'skill-router: toggle failed. Check permissions, links and tracked storage.'
class Refused extends Error {}

// 動けない理由と、利用者にできること。detail は、理由に添えた値（見つかった Python の版）。
const hidden = '（開いたフォルダの中にあるものは使わない）' // 利用者のホームそのものを開いたときは、ホームに入れたものを使う
const reasons = {
  PYTHON_MISSING: () => `Python 3.11 以上が PATH に無い${hidden}。入れるか、リポジトリのフォルダを開いて、やり直す`,
  PYTHON_OLD: detail => `Python 3.11 以上が要る。PATH で見つかったのは ${detail}${hidden}。新しい版を入れるか、リポジトリのフォルダを開いて、やり直す`,
  RUNTIME_FAILED: () => 'Python の環境を作れない。空き容量と、書き込みの権限を確かめる',
  PLACE_UNKNOWN: () => '保存先を決められない。設定フォルダとデータ領域が絶対パスで、途中にリンクが無いことを確かめる',
  PLACE_REFUSED: () => '保存先を使わない。理由は router-status の reason に出る',
  PROJECT_UNKNOWN: () => 'CLAUDE_PROJECT_DIR には、開いているフォルダの絶対パスを入れる',
  INDEX_FAILED: () => '作り直せない索引がある。前の索引は残っている。router-status の base にある error.log の末尾を見る',
  HOME_UNKNOWN: () => 'OS のアカウント情報から、ホームを求められない'
}
const explain = (code, detail) => `skill-router: 操作できない（${code}）${reasons[code] ? '。' + reasons[code](detail) : ''}`

// ホストは、操作には、データ領域も、開いているプロジェクトの場所も渡さない。データ領域は自分の導入先から求める。変数に値があっても、
// 別のプラグインのフックの中から起こしたセッションや、開いた案件の設定が残したものなので、導入先から求められないときだけ使う。
// プロジェクトは作業ディレクトリとみなし、索引の持ち主を、そこから上へ Python の側で探す（--find-project）。Claude Code では、開いている
// フォルダを CLAUDE_PROJECT_DIR に入れて起こせる（host.md）。手で入れる値なので、別のフォルダの索引を作らないように確かめる。
function openHere(host) {
  const known = host === 'claude' && process.env.CLAUDE_PROJECT_DIR
  if (known && !(isFull(known) && statSync(known, { throwIfNoEntry: false })?.isDirectory())) throw new HookFailure('PROJECT_UNKNOWN')
  const project = known || process.cwd()
  const config = host === 'codex' ? process.env.CODEX_HOME : process.env.CLAUDE_CONFIG_DIR
  const given = { host, config, project, ...(host === 'claude' && { data: installedData(pluginRoot, config) ?? process.env.CLAUDE_PLUGIN_DATA }) }
  return { ...openRouter(given, [process.cwd(), project]), find: known ? [] : ['--find-project'] }
}

function python(router, script, args) {
  if (!router.base || !router.venvBase) throw new HookFailure('PLACE_UNKNOWN')
  const file = (script === 'routing/build_index.py' && embeddingPython(router)) || runtimePython(router, { create: true })
  if (!file) throw new HookFailure('RUNTIME_FAILED')
  const { status } = runPython(router, file, script, args, { stdio: ['ignore', 'inherit', 'inherit'] })
  if (status === refused) throw new HookFailure('PLACE_REFUSED')
  if (status !== 0 && script === 'routing/build_index.py') throw new HookFailure('INDEX_FAILED')
  return status ?? 1
}

// 除外の設定に入っていないだけなら止めない。足すかどうかを尋ねるのは、呼び出した手順の側。
const unignored = ({ ignored, line }) => ignored === false ? `\nignored: false（置き場が Git の除外の設定に入っていない。.gitignore に ${line} を足すかを、利用者に確かめる）` : ''

function turnOff(router) {
  const state = router.base && checkStorage(router.base, router.home)
  if (!state?.usable) throw new Refused(failed)
  const flag = flagOf(router.base)
  if (!lstatSync(flag, { throwIfNoEntry: false })) {
    mkdirSync(router.base, { recursive: true, mode: 0o700 })
    closeSync(openSync(flag, 'wx', 0o600))
  }
  return `skill-router toggled OFF (flag: ${flag})${unignored(state)}`
}

function turnOn(router) {
  // 途中のリンクなどで使えない場所は、印を見る側（isDisabled）も見ないので、数えない。残りのどれか 1 つの印でも消してよい場所に
  // 無ければ、どれも消さない。追跡されている印を残して、ほかだけを消すと、止まったままになる。
  if (!router.base) throw new Refused(failed)
  const flags = [...new Set(router.flags.filter(base => base && lstatSync(flagOf(base), { throwIfNoEntry: false })))]
  if (flags.some(base => !checkStorage(base, router.home).usable)) throw new Refused(failed)
  for (const base of flags) rmSync(flagOf(base))
  if (isDisabled(router)) throw new Refused(failed)
  return `skill-router toggled ON (cleared ${flags.length} flag(s))`
}

function toggle(router, action) {
  try { return { status: () => `skill-router: ${isDisabled(router) ? 'OFF' : 'ON'}`, off: () => turnOff(router), on: () => turnOn(router) }[action]() } catch (error) {
    throw error instanceof Refused ? error : new Refused(failed)
  }
}

function main([host, action = 'router-status', ...args]) {
  const wrong = !['claude', 'codex'].includes(host) || !['router-status', 'router-rebuild', 'router-toggle', 'router-embedding-cache'].includes(action) ||
    (action === 'router-rebuild' && args.length) || (action === 'router-toggle' && (args.length > 1 || !['status', 'on', 'off'].includes(args[0] ?? 'status')))
  if (wrong) {
    console.error(usage)
    return 2
  }
  const router = openHere(host)
  if (action === 'router-toggle') {
    console.log(toggle(router, args[0] ?? 'status'))
    return 0
  }
  if (action === 'router-rebuild') return python(router, 'routing/build_index.py', router.find)
  return python(router, 'commands/router_ops.py', [action, isDisabled(router) ? 'off' : 'on', ...router.find, ...args])
}

try { process.exitCode = main(process.argv.slice(2)) } catch (error) {
  console.error(error instanceof Refused ? error.message : error instanceof HookFailure ? explain(error.code, error.message.slice(error.code.length + 1)) : explain('FAILED'))
  process.exitCode = 1
}
