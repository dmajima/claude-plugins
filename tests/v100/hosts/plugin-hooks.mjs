// V100-03・07　作り直したプラグインの、発見一覧と通知の到達。配布物を実機に導入し、移行前の基準（tests/baseline/<名前>/）と比べる。
//   node tests/v100/hosts/plugin-hooks.mjs --name <プラグイン> --host claude|codex [--out <結果の JSON>]
// 隔離した設定と、模擬のモデルを使う。V100_CLAUDE・V100_CODEX に、試す CLI の絶対パスを渡す。
// 期待は、移行前の基準と、利用者の決定（今の動作のまま引き継ぐ。届いていなかった通知は、届く形に直す）から決めた。
import { execFileSync } from 'node:child_process'
import { existsSync, mkdirSync, readdirSync, readFileSync, rmSync, writeFileSync } from 'node:fs'
import { release } from 'node:os'
import { dirname, join } from 'node:path'
import { fileURLToPath, pathToFileURL } from 'node:url'
import { parseArgs } from 'node:util'
import { pathWithoutNode, windows } from './isolate.mjs'
import { openHost } from './session.mjs'

const repo = join(dirname(fileURLToPath(import.meta.url)), '../../..')
const { values: args } = parseArgs({ options: { name: { type: 'string' }, host: { type: 'string' }, out: { type: 'string' } } })
const target = args.host === 'claude' ? 'claude-code' : 'codex'
const folder = join(repo, 'tests/baseline', args.name)
const before = JSON.parse(readFileSync(join(folder, `host-${args.host}-${windows ? 'windows' : 'linux'}.json`), 'utf8'))
const { repositories = {}, sessions = [] } = existsSync(join(folder, 'scenarios.mjs')) ? await import(pathToFileURL(join(folder, 'scenarios.mjs'))) : {}
// 移行前と変わると、決まりか利用者の決定で分かっているもの。
const changed = {
  // 移行前は届いていなかった。届く形に直す（利用者の決定）。
  'credentials-manager codex-tool': () => true,
  // 旧構成は、Codex の Windows で `python3` を先に選ぶ。この端末では、それが pyenv か Store の入口に当たり、環境を作れなかった。新構成は、
  // 起こせることを確かめて選ぶ（同じ記録の「軽量環境を作る Python」）。
  'skill-router codex-prompt': () => true,
  // 評価例は配布しないので、評価例にだけある言い方では、推薦に足りる点が付かない（skill-router の移行の記録の「動作の差」）。
  'skill-router claude-example': () => false, 'skill-router codex-example': () => false
}

function build(root, make) {
  for (const entry of readdirSync(root)) rmSync(join(root, entry), { recursive: true, force: true })
  const env = { ...process.env, GIT_CONFIG_NOSYSTEM: '1', GIT_CONFIG_GLOBAL: join(root, '..', 'gitconfig') }
  const git = (...line) => execFileSync('git', ['-c', 'user.name=Example', '-c', 'user.email=example@example.invalid', '-c', 'core.autocrlf=false', ...line], { cwd: root, env, encoding: 'utf8' }).trim()
  make({ git, root, put: (path, text) => { mkdirSync(dirname(join(root, path)), { recursive: true }); writeFileSync(join(root, path), text) } })
}

const distribution = join(repo, 'distributions', target, args.name)
const host = await openHost(args.host, distribution, { name: args.name })
const checks = []
const check = (id, passed, detail) => { checks.push({ id, passed, ...(detail !== undefined && { detail }) }); console.log(`${passed ? '合格' : '不合格'} ${id}${passed || detail === undefined ? '' : ` ${JSON.stringify(detail)}`}`) }
try {
  const now = await host.discover()
  for (const kind of ['skills', 'commands', 'agents']) {
    if (before.discovered[kind]) check(`発見一覧 ${kind}`, JSON.stringify(now[kind]) === JSON.stringify(before.discovered[kind]), { before: before.discovered[kind], now: now[kind] })
  }
  if (now.hooks) {
    const shape = list => JSON.stringify(list.map(({ event, matcher, timeout }) => [event, matcher, timeout]).sort())
    check('登録されたフック', shape(now.hooks) === shape(before.discovered.hooks), { before: before.discovered.hooks, now: now.hooks })
    check('読み込みの警告が無い', !now.warnings.length && !now.hookErrors.length && !now.errors.length, { warnings: now.warnings, errors: [...now.hookErrors, ...now.errors] })
  }
  for (const { id, repository, steps, look, prompt } of sessions.filter(item => item.host === args.host)) {
    build(host.cwd, repositories[repository])
    const { code, sent } = await host.run(steps(host.cwd), { prompt })
    const { model } = before.results.find(item => item.id === id)
    for (const text of look) {
      const expected = changed[`${args.name} ${id}`]?.(text) ?? model[text]
      check(`${id}: 「${text.slice(0, 30)}」が${expected ? '届く' : '届かない'}`, sent.includes(JSON.stringify(text).slice(1, -1)) === expected)
    }
    check(`${id}: 終了コード 0`, code === 0, code)
  }
} finally { host.close() }
// Node.js の無い端末。セッションの始まりに、動いていないことを利用者の画面に出し、モデルには渡さない（利用者の決定。2026-12-28）。目印のある機能は、
// 守る記録が無ければ、Node.js が無くても動かないのが正しいので、ここでは見ない。
const registered = join(distribution, args.host === 'claude' ? 'hooks' : 'com.openai/hooks')
const start = existsSync(join(registered, 'hooks.json')) && /run\.mjs\\" ([a-z0-9-]+) SessionStart/.exec(readFileSync(join(registered, 'hooks.json'), 'utf8'))?.[1]
if (start && !readFileSync(join(registered, 'launch.txt'), 'utf8').includes(`marker ${start} SessionStart `)) {
  const poor = await openHost(args.host, distribution, { name: args.name, env: { PATH: pathWithoutNode() } }), label = `[${args.name}:${start}]`
  try {
    const { code, sent } = await poor.run([{ text: 'done' }])
    check('Node.js が無い: 会話は止まらず、モデルには何も渡さない', code === 0 && !sent.includes(label) && !sent.includes('NODE_MISSING'), code)
    const screen = await poor.screen([{ text: 'done' }], label, { seconds: 60 })
    if (screen === null) console.log('未実施 Node.js が無い: 画面を読む道具が無い')
    else check('Node.js が無い: 動いていないことと直し方が、始まりに、利用者の画面に出る', screen.replace(/\s/g, '').includes(`${label}フックが動いていません（NODE_MISSING）。Node.js24以上が見つかりません。`), screen.slice(-2000))
  } finally { poor.close() }
}
const failed = checks.filter(item => !item.passed).length
if (args.out) writeFileSync(args.out, JSON.stringify({ name: args.name, target, host: host.version, os: windows ? `Windows ${release()}` : readFileSync('/etc/os-release', 'utf8').match(/^PRETTY_NAME="(.+)"/m)[1], node: process.versions.node, checks }, null, 1) + '\n')
console.log(`${checks.length} 件、不合格 ${failed} 件`)
process.exitCode = failed ? 1 : 0
