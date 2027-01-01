// 配布物に登録されたフックを、ホストと同じシェルから起こす。ここには期待値を置かない。
import { execFileSync, spawn } from 'node:child_process'
import { mkdirSync, readFileSync, writeFileSync } from 'node:fs'
import { dirname, join } from 'node:path'
import { packaged } from './packaged.mjs'
import { temporary, windows } from './repo.mjs'

const places = { claude: ['claude-code', 'hooks/hooks.json', 'CLAUDE_PLUGIN_ROOT'], codex: ['codex', 'com.openai/hooks/hooks.json', 'PLUGIN_ROOT'] }
export const hosts = Object.keys(places)
export const distributionOf = (name, host) => packaged(name, places[host][0])

// 登録の全件。1 件ずつ { event, matcher, ...登録 } にする。
export function registrations(name, host, root = distributionOf(name, host)) {
  const { hooks } = JSON.parse(readFileSync(join(root, places[host][1]), 'utf8'))
  return Object.entries(hooks).flatMap(([event, groups]) => groups.flatMap(({ matcher = null, hooks: items }) => items.map(item => ({ event, matcher, ...item }))))
}

// matcher が見る値は、イベントで違う。
const subject = event => event.tool_name ?? (event.hook_event_name === 'SessionStart' ? event.source : event.hook_event_name === 'SessionEnd' ? event.reason : undefined)
const hit = event => ({ event: name, matcher }) => name === event.hook_event_name && (!matcher || matcher === '*' || new RegExp(`^(?:${matcher})$`).test(subject(event)))

// 起こした側のホストの変数を持ち込まない。ホームは、呼び出す側が渡す場所か、空の一時の場所にする（利用者の本物のホームを渡さない）。
// NoDefaultCurrentDirectoryInExePath は、Claude Code の中から動かすと付いている。残すと、作業ディレクトリに置いた偽の命令のわなが
// 働かない。
const inherited = () => Object.fromEntries(Object.entries(process.env).filter(([name]) => !/^(?:(?:CLAUDE|CODEX|COPILOT|PLUGIN|GIT)_|NoDefaultCurrentDirectoryInExePath$)/i.test(name)))
let empty
const nobody = () => (empty ??= temporary(null, 'v100-home-'))
const powershell = 'C:\\Windows\\System32\\WindowsPowerShell\\v1.0\\powershell.exe'
// 差し替えたホームには AppData\Local が無い。そこで動く PowerShell は、起動から約 10 秒たつと、自分のキャッシュを作業ディレクトリ（検体の案件）に書く。
// 混んだ端末でだけ起き、「案件を変えない」の確かめが落ちるので、書かせない。
const quiet = windows ? { PSModuleAnalysisCachePath: 'nul' } : {}

function lineOf(host, item, root) {
  const given = host === 'claude' && windows ? root.replaceAll('\\', '/') : root
  const text = (host === 'codex' && windows ? item.commandWindows : item.command).replaceAll('${' + places[host][2] + '}', () => given)
  if (!windows) return ['/bin/sh', ['-c', text]]
  return host === 'claude' ? ['C:\\Program Files\\Git\\bin\\bash.exe', ['-c', text]] : [powershell, ['-NoProfile', '-Command', text]]
}

// イベントに当たる登録を、登録の順に 1 件ずつ起こす。当たるものが無ければ、空の列を返す。
export async function fire(name, host, event, { root = distributionOf(name, host), home = nobody(), cwd = event.cwd, env = {}, timeout = 60000 } = {}) {
  const results = []
  for (const item of registrations(name, host, root).filter(hit(event))) {
    const [file, args] = lineOf(host, item, root)
    const started = Date.now()
    results.push(await new Promise((done, fail) => {
      const child = spawn(file, args, { cwd, windowsHide: true, timeout, stdio: ['pipe', 'pipe', 'pipe'], env: { ...inherited(), ...quiet, HOME: home, USERPROFILE: home, ...(host === 'claude' && { CLAUDE_PROJECT_DIR: cwd }), [places[host][2]]: root, ...env } })
      const parts = { stdout: [], stderr: [] }
      for (const key of ['stdout', 'stderr']) child[key].on('data', data => parts[key].push(data))
      child.stdin.on('error', () => {}) // 入力を読まずに終わる場合がある
      child.on('error', fail)
      child.on('close', status => {
        const [stdout, stderr] = ['stdout', 'stderr'].map(key => Buffer.concat(parts[key]).toString('utf8'))
        const json = stdout.trim() ? JSON.parse(stdout) : null
        done({ item, status, stdout, stderr, json, said: json?.hookSpecificOutput?.additionalContext ?? json?.systemMessage ?? null, milliseconds: Date.now() - started })
      })
      child.stdin.end(typeof event === 'string' ? event : JSON.stringify(event))
    }))
  }
  return results
}

// 移行前の基準（tests/baseline/<名前>/scenarios.mjs）の検体から、リポジトリを 1 つ作る。
export function sample(t, build, label = 'v100-sample-') {
  const root = join(temporary(t, label), '対象 repo')
  mkdirSync(root)
  const env = { ...inherited(), GIT_CONFIG_NOSYSTEM: '1', GIT_CONFIG_GLOBAL: windows ? 'NUL' : '/dev/null' }
  const git = (...line) => execFileSync('git', ['-c', 'user.name=Example', '-c', 'user.email=example@example.invalid', '-c', 'core.autocrlf=false', ...line], { cwd: root, env, encoding: 'utf8', windowsHide: true, stdio: ['ignore', 'pipe', 'pipe'] }).trim()
  const put = (path, text) => { mkdirSync(dirname(join(root, path)), { recursive: true }); writeFileSync(join(root, path), text) }
  build({ git, put, root })
  return { root, git, put }
}
