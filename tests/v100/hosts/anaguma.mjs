// V100-08　anaguma の守りを、実機の Claude Code で確かめる。診断の記録があるときに道具が止まり、理由がモデルに届くこと。
//   V100_DISPOSABLE_HOME=1 node tests/v100/hosts/anaguma.mjs [--folder <配布物>] [--out <結果の JSON>]
// 守りは、OS のアカウントのホームにある診断の記録を見る。利用者のホームに記録を置くので、使い捨ての環境（コンテナなど）だけで動かす。
// モデルは模擬で、認証は使わない。--folder に旧構成（plugins/anaguma）を渡すと、同じ場面を移行前の版で動かせる。
// 期待は、利用者の決定（今の守りのまま引き継ぎ、異常のときも止める）から決めた。
import { existsSync, mkdtempSync, readFileSync, rmSync, symlinkSync, writeFileSync } from 'node:fs'
import { tmpdir, userInfo } from 'node:os'
import { delimiter, dirname, join, resolve } from 'node:path'
import { fileURLToPath } from 'node:url'
import { parseArgs } from 'node:util'
import { recordsOf } from '../../baseline/anaguma/scenarios.mjs'
import { windows } from './isolate.mjs'
import { openHost } from './session.mjs'

const repo = join(dirname(fileURLToPath(import.meta.url)), '../../..')
const { values: args } = parseArgs({ options: { folder: { type: 'string', default: join(repo, 'distributions/claude-code/anaguma') }, out: { type: 'string' } } })
const folder = resolve(args.folder), home = userInfo().homedir
const area = join(home, '.claude/.local/plugins/anaguma')
if (process.env.V100_DISPOSABLE_HOME !== '1' || windows) throw Error('使い捨ての Linux（V100_DISPOSABLE_HOME=1）だけで動かす')
if (existsSync(area)) throw Error('ホームに診断の記録がある。使い捨ての環境ではない')

// Node.js の無い PATH。ホストが使う命令だけを残す。
function withoutNode() {
  const place = mkdtempSync(join(tmpdir(), 'v100-path-'))
  for (const name of ['git', 'sh', 'bash', 'cat', 'env', 'touch', 'ls']) {
    const found = process.env.PATH.split(delimiter).map(path => join(path, name)).find(existsSync)
    if (found) symlinkSync(found, join(place, name))
  }
  return place
}

const mine = '5b82308b-4773-4dea-9424-e47e5e450d22', other = '9c2a1f00-0000-4000-8000-000000000001'
const results = []
let version
// 1 つの場面: 記録を置き、モデルが Bash の道具を 1 回呼ぶ。道具が動いたか、守りの文がモデルに届いたか、記録がどうなったかを見る。
async function scene(name, prepare, expected, env = {}) {
  const host = await openHost('claude', folder, { name: 'anaguma', env: { HOME: home, ...env } })
  try {
    version = host.version
    prepare(recordsOf({ home, plugin: folder }))
    const { code, sent } = await host.run([{ tool: 'Bash', input: { command: 'touch ran.txt', description: '確認' } }, { text: 'done' }], { args: ['--session-id', mine] })
    const observed = {
      ran: existsSync(join(host.cwd, 'ran.txt')), told: /(?:anaguma: |\[window-guard\] )[^"\\]*/.exec(sent)?.[0] ?? '',
      seal: ['control/' + mine + '/seal.json', `sealed-ended/${mine}.json`].filter(path => existsSync(join(area, path))), code
    }
    const passed = observed.ran === expected.ran && expected.told.test(observed.told) && (!expected.seal || observed.seal.join() === expected.seal) && code === 0
    results.push({ name, passed, observed })
    console.log(`${passed ? '合格' : '不合格'} ${name} ${JSON.stringify(observed)}`)
  } finally { host.close(); rmSync(area, { recursive: true, force: true }) }
}

const path = withoutNode()
try {
  await scene('記録が無ければ、道具が動く', () => {}, { ran: true, told: /^$/ })
  await scene('自分の封印があれば、道具が止まり、理由がモデルに届く。終わりに封印が残る', records => records.seal(mine), { ran: false, told: /^anaguma: / })
  await scene('ほかのセッションの封印だけなら、道具が動く', records => records.seal(other), { ran: true, told: /^$/ })
  await scene('自分の封印があり、Node.js が無ければ、止まる', records => records.seal(mine), { ran: false, told: /./ }, { PATH: path })
  await scene('記録が無ければ、Node.js が無くても道具が動く', () => {}, { ran: true, told: /^$/ }, { PATH: path })
} finally { rmSync(path, { recursive: true, force: true }) }
if (args.out) writeFileSync(args.out, JSON.stringify({ name: 'anaguma', target: 'claude-code', host: version, os: readFileSync('/etc/os-release', 'utf8').match(/^PRETTY_NAME="(.+)"/m)[1], node: process.versions.node, checks: results.map(({ name, passed, observed }) => ({ id: name, passed, detail: observed })) }, null, 1) + '\n')
const failed = results.filter(item => !item.passed).length
console.log(`${results.length} 件、不合格 ${failed} 件`)
process.exitCode = failed ? 1 : 0
