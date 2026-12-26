// 自動推薦の操作の入口。スキルの手順が、ここだけを通す。対象のホストは推測せず、1 つ目の引数で受け取る。
//   node router.mjs <claude|codex> router-status [--clean [--apply <照合値>]]
//   node router.mjs <claude|codex> router-rebuild
//   node router.mjs <claude|codex> router-toggle [status|on|off]
//   node router.mjs <claude|codex> router-embedding-cache [--show <プラグイン名:スキル名> | --clear [--apply <照合値>]]
// 終了コードは、0 が成功、1 が失敗、2 が引数の誤り。
import { closeSync, lstatSync, mkdirSync, openSync, rmSync } from 'node:fs'
import { HookFailure } from '../_shared/launch/entry.mjs'
import { checkStorage, flagOf, isDisabled } from '../lib/places.mjs'
import { embeddingPython, openRouter, runPython, runtimePython } from '../lib/python.mjs'

const usage = '使い方: node router.mjs <claude|codex> <router-status|router-rebuild|router-toggle|router-embedding-cache> [引数]'
const failed = 'skill-router: toggle failed. Check permissions, links and tracked storage.'
class Refused extends Error {}

// 開いているプロジェクトの場所。ホストが渡さなければ、作業ディレクトリ。
function openHere(host) {
  const project = process.env.CLAUDE_PROJECT_DIR || process.cwd()
  const given = host === 'codex' ? { host, config: process.env.CODEX_HOME, project }
    : { host, data: process.env.CLAUDE_PLUGIN_DATA, config: process.env.CLAUDE_CONFIG_DIR, project }
  return openRouter(given, [process.cwd(), project])
}

function python(router, script, args) {
  const file = (script === 'routing/build_index.py' && embeddingPython(router)) || runtimePython(router, { create: true })
  if (!file) throw new HookFailure(router.venvBase ? 'PYTHON_MISSING' : 'PLACE_UNKNOWN')
  return runPython(router, file, script, args, { stdio: ['ignore', 'inherit', 'inherit'] }).status ?? 1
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
  // どれか 1 つの場所でも使えなければ、どの印も消さない。追跡されている印を残して、ほかだけを消すと、止まったままになる。
  if (router.flags.at(-1) === null) throw new Refused(failed)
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
  if (action === 'router-rebuild') return python(router, 'routing/build_index.py', [])
  return python(router, 'commands/router_ops.py', [action, isDisabled(router) ? 'off' : 'on', ...args])
}

try { process.exitCode = main(process.argv.slice(2)) } catch (error) {
  console.error(error instanceof Refused ? error.message : `skill-router: 操作できない（${error instanceof HookFailure ? error.code : 'FAILED'}）`)
  process.exitCode = 1
}
