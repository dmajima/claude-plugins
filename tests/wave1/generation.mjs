import assert from 'node:assert/strict'
import { spawnSync } from 'node:child_process'
import { existsSync, mkdirSync, readFileSync, readdirSync, statSync, unlinkSync, writeFileSync } from 'node:fs'
import { join } from 'node:path'
import { repo, sandbox } from '../wave0/sandbox.mjs'

const workspace = sandbox('generation-')
const script = join(repo, 'plugins/extension-toolkit/references/scripts/native/scaffold.mjs')
const checker = join(repo, 'plugins/extension-toolkit/references/scripts/native/check.mjs')
const summary = ['--description', '仕様書を確認する', '--author', 'Example']
for (const target of ['both', 'claude', 'codex']) {
  const root = join(workspace, '試験 ' + target)
  mkdirSync(root)
  const has = path => existsSync(join(root, path))
  const read = path => readFileSync(join(root, path), 'utf8')
  function invoke(args, status = 0) {
    const result = spawnSync(process.execPath, [script, ...args, '--root', root], { encoding: 'utf8' })
    assert.equal(result.status, status, result.stderr + result.stdout)
    return result.stdout
  }
  function apply(args) {
    assert.match(invoke(args), /^preview /)
    assert.match(invoke([...args, '--apply']), /^write /)
    assert.equal(invoke([...args, '--apply']).trim(), 'No changes')
  }
  function check(error) {
    const result = spawnSync(process.execPath, [checker, '--root', root], { encoding: 'utf8' })
    assert.equal(result.status, error ? 1 : 0, result.stderr + result.stdout)
    if (error) assert.match(result.stderr, error)
  }

  const create = ['create', '--name', 'alpha', '--skill', 'audit', ...summary]
  if (target !== 'both') create.push('--host', target)
  invoke([...create, '--year', '20x0'], 1)
  invoke(create)
  assert.deepEqual(readdirSync(root), [])
  apply(create)
  assert.ok(!has('.agents') && !has('.claude-plugin'))
  const plugin = 'plugins/alpha/'
  assert.ok(read(plugin + 'skills/audit/SKILL.md').startsWith('---\nname: audit\n'))
  assert.match(read(plugin + 'skills/audit/README.md'), /\(\.\.\/\.\.\/references\/procedures.md\)/)
  assert.doesNotMatch(read(plugin + 'references/procedures.md'), /CLAUDE_|\.claude\/|\.codex\//)
  assert.match(read(plugin + 'LICENSE'), /Copyright \(c\) \d{4} Example/)
  assert.ok(read(plugin + 'README.md').includes('[MIT License](LICENSE)'))
  writeFileSync(join(root, plugin, 'LICENSE'), read(plugin + 'LICENSE').replace(/\d{4} Example/, '2020 Example'))
  assert.equal(invoke([...create, '--apply']).trim(), 'No changes')
  assert.ok(!has(plugin + 'hooks/hooks.json'))
  const add = ['add-skill', '--name', 'alpha', '--skill', 'second', ...summary]
  apply(add)
  for (const [file, skill] of [['README.md', 'audit'], ['skills/audit/README.md', 'audit'], ['skills/second/README.md', 'second']]) {
    const doc = read(plugin + file)
    assert.match(doc, /人間向け.*実行時.*参照しません/)
    assert.match(doc, /## 使い方[\s\S]+## 利用例/)
    assert.equal(doc.includes('/alpha:' + skill), target !== 'codex')
    assert.equal(doc.includes('$alpha:' + skill), target !== 'claude')
  }
  assert.ok(has(plugin + 'skills/second/references/procedures.md'))
  assert.match(read(plugin + 'skills/second/SKILL.md'), /## 参照\s+\[.+\]\(references\/procedures.md\)/)
  const sync = ['sync-readme', '--name', 'alpha', '--host', target]
  invoke([...sync, '--apply'], 1)
  assert.ok(!has('.agents') && !has('.claude-plugin'))
  invoke(['register', '--name', 'alpha', '--apply'], 1)
  if (target !== 'both') {
    invoke(['register', '--name', 'alpha', '--host', 'both', '--marketplace', 'example', '--apply'], 1)
    assert.ok(!has('.agents') && !has('.claude-plugin'))
    invoke(['create', '--name', 'alpha', '--skill', 'audit', ...summary, '--apply'], 1)
  }
  const register = ['register', '--name', 'alpha', '--host', target, '--marketplace', 'example']
  apply(register)
  check()
  const originalListing = read('README.md')
  if (target !== 'codex') {
    const syncDescription = ['sync-readme', '--name', 'alpha', '--host', 'claude', '--description', '仕様書を確認する']
    writeFileSync(join(root, 'README.md'), originalListing.replace('仕様書を確認する', '旧説明'))
    invoke([...syncDescription.slice(0, -1), '不一致', '--apply'], 1)
    apply(syncDescription)
    assert.equal(read('README.md'), originalListing)
  }
  assert.equal(originalListing.includes('extraKnownMarketplaces'), target !== 'codex')
  assert.equal(originalListing.includes('"autoUpdate": true'), target !== 'codex')
  const heading = originalListing.match(/^## .*プラグイン一覧$/m)[0]
  const row = originalListing.match(/^\| `alpha` .+$/m)[0]
  const malformed = [
    originalListing.replace(heading, '## その他'),
    originalListing.replace('バージョン', '余分な列 | バージョン'),
    originalListing.replace(row, row + '\n| `old` | old | 1.0.0 | N/A |'),
    originalListing.replace(row, row + '\n' + row.replaceAll('alpha', 'old')),
    originalListing.replace(row, row + '\n' + row),
    originalListing.replace('alpha@', 'alpha@wrong-'),
    originalListing + '\n' + heading + '\n'
  ]
  if (target === 'both') {
    malformed.push(originalListing.replace(/^## (Claude Code|Codex) /gm,
      (_, host) => host === 'Codex' ? '## Claude Code ' : '## Codex '))
  }
  for (const text of malformed) {
    writeFileSync(join(root, 'README.md'), text)
    check(/README/)
    invoke([...sync, '--apply'], 1)
    assert.equal(read('README.md'), text)
  }
  const example = '\n## その他の例\n\n| 実行例 | 用途 |\n|---|---|\n| ' + row.split('|')[4].trim() + ' | 説明 |\n' +
    '\n````md\n' + originalListing + '````\n'
  const versionInDescription = originalListing.replace('## Claude Code プラグイン一覧', '## プラグイン一覧')
    .replaceAll('仕様書を確認する', '1.0.0') + example
  writeFileSync(join(root, 'README.md'), versionInDescription.replace('0.1.0', '0.0.9'))
  check(/README mismatch/)
  apply(sync)
  assert.equal(read('README.md'), versionInDescription)
  check()
  writeFileSync(join(root, 'AGENTS.md'), '既存の指示\r\n')
  writeFileSync(join(root, '.gitignore'), '*.log\r\n')
  invoke(['init-project', '--host', target, '--apply'], 1)
  assert.equal(invoke([...sync, '--apply']).trim(), 'No changes')
  assert.equal(read('.gitignore'), '*.log\r\n')
  assert.equal(read('AGENTS.md'), '既存の指示\r\n')
  assert.ok(!has('CLAUDE.md') && !has('.agent'))
  for (const dir of ['references/', 'skills/second/references/']) {
    assert.match(read(plugin + dir + 'progress-template.md'), /基準コミット/)
    assert.match(read(plugin + dir + 'procedures.md'), /progress-template\.md/)
  }
  for (const host of ['codex', 'claude']) {
    const included = target === 'both' || target === host
    const manifest = plugin + '.' + host + '-plugin/plugin.json'
    const path = host === 'codex' ? '.agents/plugins/marketplace.json' : '.claude-plugin/marketplace.json'
    assert.equal(has(manifest), included)
    assert.equal(has(path), included)
    if (!included) continue
    const market = JSON.parse(read(path))
    assert.equal(market.plugins.length, 1)
    const { source } = market.plugins[0]
    assert.equal(host === 'codex' ? source.path : source, './plugins/alpha')
    assert.ok(read('README.md').includes('alpha@' + market.name))
    assert.equal(JSON.parse(read(manifest)).version, '0.1.0')
  }
  if (target === 'claude') {
    const entry = plugin + 'skills/audit/SKILL.md'
    const original = read(entry)
    writeFileSync(join(root, entry), original + '\n[missing](lost.md)\n')
    check(/lost\.md/)
    writeFileSync(join(root, entry), original)
  }
  apply([...create.map(arg => arg === 'alpha' ? 'beta' : arg), '--copyright-holder', 'Other', '--year', '2021'])
  assert.match(read('plugins/beta/LICENSE'), /Copyright \(c\) 2021 Other/)
  apply(register.map(arg => arg === 'alpha' ? 'beta' : arg))
  assert.ok(read('README.md').endsWith(example))
  check()
  const remove = ['unregister', '--name', 'alpha']
  const listing = read('README.md')
  const cc = '.claude-plugin/marketplace.json'
  const cx = '.agents/plugins/marketplace.json'
  const catalogs = () => [cc, cx, 'README.md'].map(file => has(file) ? read(file) : null)
  const bodies = () => readdirSync(join(root, 'plugins'), { recursive: true })
    .map(file => join('plugins', file)).filter(file => statSync(join(root, file)).isFile())
    .sort().map(file => [file, read(file)])
  const refuse = args => {
    const before = [catalogs(), bodies()]
    invoke([...args, '--apply'], 1)
    assert.deepEqual([catalogs(), bodies()], before)
  }
  refuse(remove)
  const unlist = [...remove, '--host', target]
  if (target === 'both') {
    const header = '## プラグイン一覧\n\n| プラグイン | 説明 | バージョン | Codex CLI での導入 | Claude Code での導入 | 備考 |\n|---|---|---|---|---|---|\n'
    const makeRow = id => '| `' + id + '` | 共通の説明 | 0.1.0 | `codex plugin add ' + id +
      '@example-codex-plugins` | `/plugin install ' + id + '@example-claude-plugins` | 備考 0.1.0 |\n'
    const shared = header + makeRow('alpha') + makeRow('beta') + example
    const save = text => writeFileSync(join(root, 'README.md'), text)
    save(shared.replace('0.1.0', '0.0.9'))
    check(/README mismatch/)
    apply(sync)
    assert.equal(read('README.md'), shared)
    check()
    for (const [host, command] of [['codex', '`codex plugin add alpha@example-codex-plugins`'],
                                   ['claude', '`/plugin install alpha@example-claude-plugins`']]) {
      const other = host === 'claude' ? 'codex' : 'claude'
      const single = ['sync-readme', '--name', 'alpha', '--host', other]
      const meta = plugin + '.' + host + '-plugin/plugin.json'
      const saved = read(meta)
      const catalog = host === 'claude' ? cc : cx
      const original = read(catalog)
      save(shared.replace('0.1.0', '0.0.9'))
      unlinkSync(join(root, meta))
      refuse(single)
      writeFileSync(join(root, meta), saved)
      writeFileSync(join(root, catalog), original.replace('./plugins/alpha', './plugins/beta'))
      refuse(single)
      writeFileSync(join(root, catalog), original)
      for (const invalid of [shared.replace(command, '—'), shared.replace(command, command.replace('alpha', 'beta')),
                             shared.replace(command, ''), shared.replace(makeRow('beta'), makeRow('alpha'))]) {
        save(invalid)
        check(/README/)
        refuse(single)
      }
      save(shared)
      invoke([...remove, '--host', host, '--apply'])
      assert.equal(read('README.md'), shared.replace(command, '—'))
      check()
      unlinkSync(join(root, meta))
      assert.equal(invoke([...single, '--apply']).trim(), 'No changes')
      writeFileSync(join(root, meta), saved)
      refuse(['sync-readme', '--name', 'alpha', '--host', host])
      apply(['register', '--name', 'alpha', '--host', host])
      assert.equal(read('README.md'), shared)
    }
    invoke([...unlist, '--apply'])
    assert.equal(read('README.md'), header + makeRow('beta') + example)
    check()
    apply(register)
    assert.equal(read('README.md'), shared.replace('共通の説明', '仕様書を確認する').replace('備考 0.1.0', '—'))
    check()
    save(listing)
  }
  refuse([...unlist, '--also-delete-files', '--confirm-destructive'])
  writeFileSync(join(root, 'README.md'), listing.replace(row.replace('仕様書を確認する', '1.0.0'), ''))
  refuse(unlist)
  writeFileSync(join(root, 'README.md'), listing)
  if (target === 'both') {
    const beta = 'plugins/beta/.claude-plugin/plugin.json'
    const original = read(beta)
    const depend = dep => writeFileSync(join(root, beta), JSON.stringify({ ...JSON.parse(original), dependencies: [dep] }))
    const catalog = read(cc)
    const { name: marketplace } = JSON.parse(catalog)
    for (const version of ['0.1.0', '^0.1.0', '~0.1.0', '>=0.1.0 <0.2.0']) {
      depend({ name: 'alpha', version, marketplace })
      check()
    }
    for (const version of ['>=2.0.0', '^0.0.9', '~0.0.9', '>=0.1.0 <0.1.0']) {
      depend({ name: 'alpha', version })
      check(/Dependency version mismatch/)
    }
    depend({ name: 'alpha', version: '0.x' })
    check(/要手動確認/)
    writeFileSync(join(root, cc), JSON.stringify({ ...JSON.parse(catalog), allowCrossMarketplaceDependenciesOn: ['extra'] }))
    depend({ name: 'alpha', marketplace: 'extra', version: '0.1.0' })
    check(/要手動確認/)
    writeFileSync(join(root, cc), catalog)
    for (const dep of ['alpha', { name: 'alpha' }, { name: 'alpha', marketplace }]) {
      depend(dep)
      refuse(unlist)
    }
    // A live Claude consumer must not prevent removal of the independent Codex listing.
    const before = bodies()
    const codex = [...remove, '--host', 'codex']
    invoke([...codex, '--apply'])
    check()
    assert.equal(read(cc), catalog)
    assert.deepEqual(bodies(), before)
    assert.equal(read('README.md'), listing.replace(/^\| .+codex plugin add alpha@.+\n/m, ''))
    refuse(unlist) // Codex is already absent. Do not change Claude either.
    writeFileSync(join(root, beta), original)
    refuse(unlist)
    invoke(['register', '--name', 'alpha', '--host', 'codex', '--apply'])
    writeFileSync(join(root, 'README.md'), listing)
    const codexCatalog = read(cx)
    writeFileSync(join(root, cc), JSON.stringify({ ...JSON.parse(catalog), allowCrossMarketplaceDependenciesOn: ['extra'] }))
    depend({ name: 'alpha', marketplace: 'extra' })
    const withExternal = bodies()
    invoke([...remove, '--host', 'claude', '--apply'])
    check()
    assert.equal(read(cx), codexCatalog)
    assert.deepEqual(bodies(), withExternal)
    assert.equal(read('README.md'), listing.replace(/^\| .+\/plugin install alpha@.+\n/m, ''))
    writeFileSync(join(root, beta), original)
    writeFileSync(join(root, cc), catalog)
    writeFileSync(join(root, 'README.md'), listing)
  }
  const before = [catalogs(), bodies()]
  assert.match(invoke(unlist), /^preview /)
  assert.deepEqual([catalogs(), bodies()], before)
  assert.match(invoke([...unlist, '--apply']), /^write /)
  assert.deepEqual(bodies(), before[1])
  assert.equal(read('README.md'), listing.slice(0, -example.length).replace(/^\| .+ alpha@.+\n/gm, '') + example)
  check()
  refuse(unlist)
  invoke(['unregister', '--name', 'beta', '--host', target, '--apply'])
  check()
  assert.deepEqual(bodies(), before[1])
  writeFileSync(join(root, plugin, 'README.md'), '編集済み')
  invoke([...create, '--apply'], 1)
  assert.equal(read(plugin + 'README.md'), '編集済み')
  for (const bad of ['../outside', 'a/b', 'a\\b', 'COM1', 'nul', '-a']) {
    invoke(['create', '--name', bad, ...summary, '--apply'], 1)
  }
  console.log('PASS preview, idempotence, registration, unlisting, dependencies, isolation and refusal cases', target)
}
