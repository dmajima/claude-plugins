// V100-08 守りの起動。守りを持つ合成の検体を生成器で作り、実機（Claude Code・Codex）に導入して、止めるべきときに止まることを確かめる。
//   node tests/v100/hosts/guard.mjs --host claude|codex [--out <結果の JSON>] [--only <場面>]
// 期待は、設計書 6.4 節（守りの失敗）と 9.2 節の V100-08 の行から決めた。目印を使う場面は、使い捨てのホーム（V100_DISPOSABLE_HOME=1）だけで動かす。
import assert from 'node:assert/strict'
import { execFileSync } from 'node:child_process'
import { cpSync, existsSync, mkdirSync, mkdtempSync, readFileSync, realpathSync, rmSync, writeFileSync } from 'node:fs'
import { release, tmpdir, userInfo } from 'node:os'
import { dirname, join } from 'node:path'
import { fileURLToPath } from 'node:url'
import { parseArgs } from 'node:util'
import { pathWithoutNode, windows } from './isolate.mjs'
import { openHost } from './session.mjs'

const repo = join(dirname(fileURLToPath(import.meta.url)), '../../..')
const { values: args } = parseArgs({ options: { host: { type: 'string' }, out: { type: 'string' }, only: { type: 'string' } } })
const claude = args.host === 'claude'
const target = claude ? 'claude-code' : 'codex'
const event = claude ? 'PreToolUse:Write' : 'PreToolUse:apply_patch'
const marker = 'window.json' // 利用者単位の領域からの相対
// 並べて動かす 2 つのホストが、同じ目印を見ないように、名前を分ける。
const markedName = `guard-marked-${args.host}`

// 判定は、作業ディレクトリの control.txt のとおりに返す。
const feature = `import { readFileSync } from 'node:fs'
import { join } from 'node:path'
export function run(input) {
  const order = readFileSync(join(input.cwd, 'control.txt'), 'utf8').trim()
  if (order === 'throw') throw Error('判定の途中の失敗')
  if (order === 'exit') process.exit(1)
  if (order === 'slow') while (true) { /* 時間切れまで終わらない */ }
  return { formatVersion: 1, feature: 'protect', status: order, reasons: [{ code: 'ORDER', count: 1 }], count: 1, skills: [], detail: [] }
}
export const message = result => \`[PLUGIN:protect] 止めた（\${result.status}）\`
`
const root = realpathSync.native(mkdtempSync(join(tmpdir(), 'v100-guard-')))
execFileSync('git', ['init', '-q', '-b', 'main', root])
const toolkit = (...line) => execFileSync(process.execPath, [join(repo, 'tooling/toolkit.mjs'), ...line, '--root', root, '--shared-root', repo], { encoding: 'utf8', stdio: ['ignore', 'pipe', 'pipe'] })
function sample(name, ...extra) {
  toolkit('create', '--name', name, '--author', 'Example', '--description', '守りの検体', '--apply')
  toolkit('add-hook', '--name', name, '--feature', 'protect', '--kind', 'guard', '--target', target, '--event', event, '--description', '守りの検体', '--timeout', '8', ...extra, '--apply')
  writeFileSync(join(root, `sources/${name}/core/scripts/hooks/protect.mjs`), feature.replace('PLUGIN', name))
  toolkit('build', '--name', name, '--apply')
  return join(root, 'distributions', target, name)
}

const write = (cwd, path) => claude ? { tool: 'Write', input: { file_path: join(cwd, path), content: 'x\n' } } : { patch: `*** Begin Patch\n*** Add File: ${path}\n+x\n*** End Patch` }
const done = { text: 'done' }
let count = 0
// 道具が動いたか。守りの標識と、記録の置き場所が、モデルへの要求に入ったか。
async function attempt(host, order) {
  writeFileSync(join(host.cwd, 'control.txt'), order + '\n')
  const path = `file-${++count}.txt`
  const run = await host.run([write(host.cwd, path), done])
  return { ran: existsSync(join(host.cwd, path)), told: /\[guard-[a-z-]+:protect\][^"\\]*|\[protect\][^"\\]*/.exec(run.sent)?.[0] ?? '', placed: run.sent.includes('.local/plugins/') }
}

const results = []
const record = async (name, work) => {
  if (args.only && !name.includes(args.only)) return
  const start = Date.now()
  try {
    const observed = await work()
    results.push(observed.skipped ? { name, verdict: 'not-run', reason: observed.skipped } : { name, verdict: 'pass', observed })
  } catch (error) { results.push({ name, verdict: 'fail', reason: error.message.slice(0, 1500) }) }
  const last = results.at(-1)
  console.log(`${{ pass: '合格', fail: '不合格', 'not-run': '未実施' }[last.verdict]} ${name}（${Date.now() - start} ms）${last.reason ? `\n${last.reason}` : ` ${JSON.stringify(last.observed)}`}`)
}
const using = async (folder, name, env, work) => {
  const host = await openHost(args.host, folder, { name, env })
  try { return await work(host) } finally { host.close() }
}
const stopped = async (host, order) => {
  const result = await attempt(host, order)
  assert.equal(result.ran, false, `道具が動いた: ${JSON.stringify(result)}`)
  // ホストは、止めた文に登録の行を付けてモデルへ渡す。目印は、行に書いていないので、渡らない。
  assert.equal(result.placed, false, '記録の置き場所が、モデルに渡った')
  return result
}
// 判定できずに止まったこと。文に、プラグインの名前・理由・直し方がある。
const unable = async (host, order, reason) => {
  const result = await stopped(host, order)
  assert.match(result.told, new RegExp(`^\\[guard-[a-z-]+:protect\\] blocked: ${reason} .+。`))
  return result
}
const passed = async (host, order) => {
  const result = await attempt(host, order)
  assert.equal(result.ran, true, `道具が動かない: ${JSON.stringify(result)}`)
  return result
}

let version
try {
  const always = sample('guard-always'), marked = sample(markedName, '--marker', marker)
  // 更新の途中で切れた配布物。入口を空にする。
  const emptied = join(root, 'emptied')
  cpSync(always, emptied, { recursive: true })
  writeFileSync(join(emptied, claude ? 'hooks/run.mjs' : 'com.openai/hooks/run.mjs'), '')
  await using(always, 'guard-always', {}, async host => {
    version = /\d+\.\d+\.\d+/.exec(host.version)[0]
    await record('通すと判定したときは、道具が動く', () => passed(host, 'allow'))
    await record('止めると判定したときは、道具が動かず、理由がモデルに届く', async () => {
      const result = await stopped(host, 'deny')
      assert.match(result.told, /止めた/)
      return result
    })
    await record('判定の途中で失敗したときは、止まる', () => unable(host, 'throw', 'ENTRY_FAILED'))
    await record('入口が 1 で終わったときは、止まる', () => stopped(host, 'exit'))
    await record('時間内に判定できないときは、止まる', () => unable(host, 'slow', 'TIME_LIMIT'))
    await record('知らない状態を返したときは、止まる', () => stopped(host, 'skipped'))
  })
  await record('入口のファイルが空のときは、止まる', () => using(emptied, 'guard-always', {}, host => unable(host, 'allow', 'ENTRY_FAILED 0')))
  const path = pathWithoutNode()
  await record('Node.js が無いときは、止まる', () => using(always, 'guard-always', { PATH: path }, host => unable(host, 'allow', 'NODE_MISSING')))
  await record('守る対象が無ければ、Node.js が無くても通る', () => using(marked, markedName, { PATH: path }, host => passed(host, 'deny')))
  await record('守る対象があれば、Node.js が無いときに止まる', () => {
    if (process.env.V100_DISPOSABLE_HOME !== '1') return { skipped: '利用者のホームに目印を置くので、使い捨ての環境（V100_DISPOSABLE_HOME=1）だけで動かす' }
    const file = join(userInfo().homedir, '.agent/.local/plugins', markedName, marker)
    mkdirSync(dirname(file), { recursive: true })
    writeFileSync(file, '')
    return using(marked, markedName, { PATH: path }, host => unable(host, 'allow', 'NODE_MISSING')).finally(() => rmSync(file))
  })
} finally { rmSync(root, { recursive: true, force: true }) }
const os = windows ? `Windows ${release()}` : readFileSync('/etc/os-release', 'utf8').match(/^PRETTY_NAME="(.+)"/m)[1]
const environment = { host: args.host, hostVersion: version, os, sh: windows ? (claude ? 'Git Bash' : 'commandWindows の PowerShell') : realpathSync('/bin/sh'), node: process.versions.node, target }
console.log(JSON.stringify(environment))
if (args.out) writeFileSync(args.out, JSON.stringify({ environment, results }, null, 1) + '\n')
process.exitCode = results.some(result => result.verdict === 'fail') ? 1 : 0
