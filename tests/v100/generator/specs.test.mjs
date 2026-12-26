// V100-01(a) 読込器と同じ検体（tests/fixtures/specs/）を、作る側の検査に当てる。
// 期待は cases.json の author にあり、規格の本文と設計書 9.1 節の表の「作者側」から決めてある。ここでは変えない。
// 検体は配布物の形なので、標準版だけを作る正本に組み替える。見るのは manifest・skills/・mcp.json だけにする。
import assert from 'node:assert/strict'
import { cpSync, existsSync, lstatSync, readdirSync, readFileSync } from 'node:fs'
import { join } from 'node:path'
import { describe, test } from 'node:test'
import { adapter, core, targetsFile } from '../support/example.mjs'
import { at, categoriesOf, cli, explain, repository, temporary, write } from '../support/repo.mjs'

const specs = join(repository, 'tests/fixtures/specs')
const { cases } = JSON.parse(readFileSync(join(specs, 'cases.json'), 'utf8'))
const license = readFileSync(join(repository, 'tests/fixtures/example/sources/example/core/LICENSE'), 'utf8')
const parsed = path => { try { return JSON.parse(readFileSync(path, 'utf8')) } catch { return null } }
const isDirectory = path => lstatSync(path, { throwIfNoEntry: false })?.isDirectory() ?? false

function sourceOf(t, id) {
  const from = join(specs, id)
  const root = temporary(t)
  // 正本のディレクトリの名前は、manifest の名前に合わせる。ディレクトリに使えない名前の検体では specimen にする。
  const given = parsed(join(from, 'plugin.json'))?.name
  const name = typeof given === 'string' && given.length <= 64 && /^[a-z][a-z0-9]*(?:-[a-z0-9]+)*$/.test(given) ? given : 'specimen'
  write(root, `${core(name)}/README.md`, `# ${name}\n\n## 導入手順\n\n<!-- generated:host -->\n\n## 動作要件\n\n<!-- generated:requirements -->\n`)
  write(root, `${core(name)}/LICENSE`, license)
  for (const item of ['plugin.json', 'skills', 'mcp.json', 'scripts']) if (existsSync(join(from, item))) cpSync(join(from, item), at(root, `${core(name)}/${item}`), { recursive: true })

  const skills = isDirectory(join(from, 'skills')) ? readdirSync(join(from, 'skills')).filter(skill => isDirectory(join(from, 'skills', skill))) : []
  for (const skill of skills) if (!existsSync(join(from, 'skills', skill, 'README.md'))) write(root, `${core(name)}/skills/${skill}/README.md`, `# ${skill}\n`)
  // 読めない mcp.json でも、作者が公開を宣言していることは変わらない。ほかの検体と同じ名前を書いておく。
  const servers = Object.keys(parsed(join(from, 'mcp.json'))?.mcpServers ?? (existsSync(join(from, 'mcp.json')) ? { good: null } : {}))
  write(root, targetsFile(name), {
    formatVersion: 1, name, skills, mcpServers: servers, features: [], shared: [], dependencies: [],
    targets: { portable: { required: [...skills.map(skill => `skill:${skill}`), ...servers.map(server => `mcp:${server}`)] } }
  })
  write(root, `${adapter('portable', name)}/adapter.json`, { formatVersion: 1, target: 'portable', os: ['windows', 'linux'], host: { name: 'Agent Plugins v1.0.0 に対応したクライアント', minimumVersion: null }, runtimes: [{ name: 'Node.js', command: 'node', minimumVersion: '24', purpose: '検体の MCP サーバーに使う', check: 'node --version' }] })
  write(root, `${adapter('portable', name)}/readme.md`, 'ディレクトリを指定して読み込む。\n')
  return { root, name }
}

describe('V100-01(a) 読込器と共通の検体での、作者側の判定', { concurrency: 4 }, () => {
  for (const { id, title, author, reader } of cases) {
    const expected = author.conforms ? '合格' : author.violation === 'standard' ? '規格の区分で不合格' : '不合格。ただし規格の違反とは報告しない'
    test(`V100-01(a) ${title}（${id}）は、${expected}`, async t => {
      const { root, name } = sourceOf(t, id)
      const result = await cli(root, ['plan', '--name', name])
      const categories = categoriesOf(result)
      if (author.conforms) return assert.equal(result.code, 0, explain(result))
      assert.equal(result.code, 1, explain(result))
      assert.ok(result.errors.length, `理由コードが無い\n${explain(result)}`)
      assert.equal(categories.includes('standard'), author.violation === 'standard', explain(result))
      // 読込器が報告する場所（ファイル）と、同じ場所を挙げること。
      for (const file of new Set(reader.reports.map(([, , where]) => where.split('#')[0]))) assert.ok(result.errors.some(item => item.where.includes(file)), `${file} を挙げる\n${explain(result)}`)
      // 2.2 節の条件（版・説明・作者名・ライセンス・名前）は、リリース条件の区分で報告する。
      if (id.startsWith('release-')) assert.ok(categories.includes('release'), explain(result))
    })
  }
})
