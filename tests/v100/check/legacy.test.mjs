// 旧構成のリポジトリに対して、新しい check.mjs が、旧 check.mjs と同じ規則で判定すること（V100-16、V100-10）。
// 入力と期待は、旧 check.mjs の回帰試験（tests/wave1/checks.mjs）の変異と同じ。文面でなく理由コードで見る。
import assert from 'node:assert/strict'
import { spawnSync } from 'node:child_process'
import { mkdirSync, mkdtempSync, readFileSync, realpathSync, rmSync, unlinkSync, writeFileSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { dirname, join } from 'node:path'
import { after, before, test } from 'node:test'
import { fileURLToPath } from 'node:url'

const repo = realpathSync.native(join(dirname(fileURLToPath(import.meta.url)), '../../..'))
const checker = join(repo, 'sources/extension-toolkit/core/scripts/native/check.mjs')
let root
const load = file => readFileSync(join(root, file), 'utf8')
const save = (file, text) => {
  mkdirSync(dirname(join(root, file)), { recursive: true })
  writeFileSync(join(root, file), text)
}
const git = (...args) => {
  const run = spawnSync('git', ['-c', 'core.hooksPath=disabled', '-c', 'user.name=Example', '-c', 'user.email=example@example.invalid', '-c', 'core.autocrlf=false', ...args], { cwd: root, encoding: 'utf8' })
  assert.equal(run.status, 0, run.stderr)
  return run.stdout.trim()
}
function check(...args) {
  const run = spawnSync(process.execPath, [checker, '--root', root, '--json', ...args], { cwd: root, encoding: 'utf8' })
  const result = JSON.parse(run.stdout)
  assert.equal(result.exitCode, run.status)
  return result
}
const errors = result => (result.items ?? []).filter(item => item.severity === 'error')
function rejects(code, detail, ...args) {
  const result = check(...args)
  assert.equal(result.exitCode, 1, JSON.stringify(result))
  assert.ok(errors(result).some(item => item.code === code && (!detail || detail.test(item.detail))), `${code} が無い: ${JSON.stringify(errors(result))}`)
}
const passes = (...args) => {
  const result = check(...args)
  assert.equal(result.exitCode, 0, JSON.stringify(result.items ?? result))
  return result
}
// 版を上げていない変更なので、版の指摘だけは出る（設計書 11.2 節。旧 check.mjs は、--base が無いと比べなかった）。
const accepts = () => assert.deepEqual(errors(check()).filter(item => item.code !== 'LEGACY_VERSION'), [])
// 変えて、確かめて、元に戻す。
function mutate(file, change, verify) {
  const prior = load(file)
  save(file, change(prior))
  try { verify() } finally { save(file, prior) }
}
const edit = change => text => { const data = JSON.parse(text); change(data); return JSON.stringify(data) }

const dir = 'plugins/demo/'
const cx = dir + '.codex-plugin/plugin.json'
const cc = dir + '.claude-plugin/plugin.json'
const skill = dir + 'skills/demo/SKILL.md'
const claude = '.claude-plugin/marketplace.json'
const codex = '.agents/plugins/marketplace.json'

before(() => {
  root = realpathSync.native(mkdtempSync(join(tmpdir(), 'check-legacy-')))
  const manifest = extra => JSON.stringify({ name: 'demo', version: '0.1.0', description: 'デモ', author: { name: 'Example' }, license: 'MIT', ...extra })
  save(cc, manifest())
  save(cx, manifest({ skills: './skills/' }))
  save(dir + 'LICENSE', 'MIT License\n\nCopyright (c) 2026 Example\n')
  save(dir + 'README.md', '# demo\n\n[MIT](LICENSE)\n')
  save(skill, '---\nname: demo\ndescription: デモを行う\n---\n\n# demo\n\n[手順](../../references/procedures.md)\n')
  save(dir + 'references/procedures.md', '# 手順\n')
  save(claude, JSON.stringify({ name: 'example-claude-plugins', owner: { name: 'Example' }, plugins: [{ name: 'demo', source: './plugins/demo', description: 'デモ' }] }))
  save(codex, JSON.stringify({ name: 'example-codex-plugins', plugins: [{ name: 'demo', source: { source: 'local', path: './plugins/demo' }, policy: { installation: 'AVAILABLE', authentication: 'ON_INSTALL' }, category: 'Productivity' }] }))
  save('README.md', '# 例\n\n## プラグイン一覧\n\n| プラグイン | 説明 | バージョン | Codex CLI での導入 | Claude Code での導入 | 備考 |\n|---|---|---|---|---|---|\n| `demo` | デモ | 0.1.0 | `codex plugin add demo@example-codex-plugins` | `/plugin install demo@example-claude-plugins` | — |\n')
  save('.gitignore', '/.agent/.local/\n')
  save('.agent/project.md', '案件の仕様\n')
  save('.agent/references/README.md', '案件の資料\n')
  git('init', '--quiet', '-b', 'main')
  git('add', '.')
  git('commit', '-qm', 'baseline')
})
after(() => rmSync(root, { recursive: true, force: true }))

test('V100-16 旧構成だけのリポジトリは合格し、状態を「旧のみ」と数える', () => {
  const result = passes()
  assert.equal(result.plugins.demo.state, 'old')
  assert.deepEqual(result.catalogs, { 'claude-code': 1, codex: 1 })
})

test('V100-10 作業領域: 追跡済みは不合格、未除外は警告だけ', () => {
  mutate('.gitignore', () => '/.agent/\n', () => rejects('WORK_TRACKED'))
  mutate('.gitignore', text => text + '/.agent/references/README.md\n', () => rejects('WORK_IGNORED'))
  // Git は、CRLF の空行と空白だけの行を、空の規則として読む。末尾が / の場所だけを尋ねると、それに当たって「除外」と答える。
  for (const rule of ['', '/.agent/.local/\n!/.agent/.local/\nprogress.md\n', 'a/\r\n\r\nb/\r\n', 'a/\n  \nb/\n']) {
    mutate('.gitignore', () => rule, () => assert.ok(passes().items.some(item => item.code === 'WORK_UNIGNORED' && item.severity === 'warning')))
  }
  save('.agent/.local/work/sample/progress.md', 'local')
  git('add', '-f', '--', '.agent/.local/work/sample/progress.md')
  rejects('WORK_TRACKED')
  git('rm', '--cached', '-q', '--', '.agent/.local/work/sample/progress.md')
})

test('V100-16 カタログの書式と参照先の誤り', () => {
  for (const key of ['dependencies', 'allowCrossMarketplaceDependenciesOn']) {
    mutate(codex, edit(data => { data[key] = ['extra'] }), () => rejects('CATALOG_FORM', /Claude dependency field/))
    mutate(codex, edit(data => { data.plugins[0][key] = [] }), () => rejects('CATALOG_FORM', /Claude dependency field/))
    mutate(cx, edit(data => { data[key] = ['extra'] }), () => rejects('LEGACY_PACKAGE', /Claude dependency field/))
  }
  mutate(codex, edit(data => { data.version = '1.0.0' }), () => rejects('CATALOG_FORM', /版/))
  mutate(claude, edit(data => { delete data.plugins[0].description }), () => rejects('CATALOG_FORM', /説明/))
  for (const node of [data => data, data => data.plugins[0]]) mutate(claude, edit(data => { node(data).dependencies = ['unknown'] }), () => rejects('CATALOG_FORM', /依存/))
  mutate(codex, text => text.replace('plugins/demo', 'plugins/other'), () => rejects('CATALOG_SOURCE'))
  mutate(codex, text => text.replace('"local"', '"url"'), () => rejects('CATALOG_SOURCE'))
  mutate(codex, text => text.replace('"AVAILABLE"', '"INSTALLED_BY_DEFAULT"'), () => rejects('CATALOG_FORM', /policy/))
  mutate(codex, edit(data => { data.plugins.push(data.plugins[0]) }), () => rejects('CATALOG_FORM', /同じ名前/))
  mutate(codex, edit(data => { data.name = 'example-claude-plugins' }), () => rejects('CATALOG_FORM', /重なって/))
  mutate('README.md', text => text.replace('0.1.0', '9.1.0'), () => rejects('CATALOG_README'))
})

test('V100-16 旧構成のプラグイン本体の誤り', () => {
  const cases = [
    [cx, text => text.replace('0.1.0', '0.1.1'), /Version mismatch/],
    [cc, edit(data => { data.skills = './missing/' }), /Unexpected Claude skills path/],
    [cc, edit(data => { data.skills = ['./skills/demo', './skills/missing'] }), /missing|Missing|ENOENT/],
    [cc, edit(data => { data.skills = [] }), /Empty Claude skills/],
    [cc, edit(data => { data.allowCrossMarketplaceDependenciesOn = ['extra'] }), /Set dependency permissions/],
    ...[null, 'tool', {}, true].map(value => [cc, edit(data => { data.dependencies = value }), /Invalid dependencies/]),
    ...[null, '', ' ', 12, [], { marketplace: 'other' }, { name: ' ', marketplace: 'other' }, { name: 'sample', marketplace: null }, { name: 'sample', marketplace: ' ' }, { name: 'sample', version: 1 }]
      .map(value => [cc, edit(data => { data.dependencies = [value] }), /Invalid dependency entry/]),
    [cc, text => text.replace('MIT', 'other'), /license mismatch/],
    [cx, text => text.replace('"demo"', '"other"'), /Name/],
    [skill, text => text + '\nCLAUDE_PLUGIN_ROOT', /Host-specific/],
    ...['$CODEX_HOME', '${PLUGIN_ROOT}', '.codex/settings', 'CLAUDE_CONFIG_DIR'].map(word => [dir + 'references/procedures.md', text => text + '\n' + word, /Host-specific/]),
    [skill, text => text + '\n[escape](../../../other.md)', /正しくない相対パス/],
    [skill, text => text + '\n[missing](missing.md)', /ENOENT/],
    [cc, edit(data => { data.hooks = './adapters/codex.json' }), /Unexpected hook/]
  ]
  for (const [file, change, detail] of cases) mutate(file, change, () => rejects('LEGACY_PACKAGE', detail))
  mutate(skill, text => text + '\n例: `![image](placeholder)`\n', accepts)
  save(dir + 'plugin.json', '{}')
  rejects('LEGACY_PACKAGE', /Conflicting root/)
  unlinkSync(join(root, dir + 'plugin.json'))
})

test('V100-16 依存の解決', () => {
  mutate(cc, edit(data => { data.dependencies = [{ name: 'demo', marketplace: 'extra' }] }), () => rejects('DEPENDENCY_UNRESOLVED', /許可/))
  for (const value of ['other', { name: 'other' }, { name: 'other', marketplace: 'example-claude-plugins' }, 'demo']) mutate(cc, edit(data => { data.dependencies = [value] }), () => rejects('DEPENDENCY_UNRESOLVED'))
})

test('V100-10 版: 旧構成の変更には、版を上げることを求める', () => {
  const base = git('rev-parse', 'HEAD')
  // --base を省いても、公開の枝（main）との分かれ目と比べる。
  mutate(skill, text => text + '\n追記\n', () => rejects('LEGACY_VERSION', /did not increase/))
  save(dir + 'untracked.md', 'new')
  rejects('LEGACY_VERSION', /did not increase/, '--base', base)
  unlinkSync(join(root, dir + 'untracked.md'))
  mutate(skill, text => text + '\n追記\n', () => {
    rejects('LEGACY_VERSION', /did not increase/, '--base', base)
    for (const [next, passed] of [['0.0.9', false], ['0.2.0', true]]) {
      const files = [cx, cc, 'README.md'].map(file => [file, load(file)])
      for (const [file, text] of files) save(file, text.replace('0.1.0', next))
      if (passed) passes('--base', base)
      else rejects('LEGACY_VERSION', /did not increase/, '--base', base)
      for (const [file, text] of files) save(file, text)
    }
  })
  const missing = check('--base', '0'.repeat(40))
  assert.equal(missing.exitCode, 2, '基準が取れなければ未検査')
  assert.ok(missing.items.some(item => item.code === 'BASE_UNAVAILABLE'))
})

test('V100-16 旧構成のコマンドとフックの決まり', () => {
  for (const folder of ['commands', 'adapters/claude-commands']) {
    mutate(cc, edit(data => { data.commands = `./${folder}/` }), () => {
      save(dir + folder + '/demo.md', 'example')
      rejects('LEGACY_PACKAGE', /collide/)
      unlinkSync(join(root, dir + folder + '/demo.md'))
    })
  }
  const adapter = dir + 'adapters/claude-code.json'
  const hook = extra => JSON.stringify({ hooks: { Stop: [{ hooks: [{ type: 'command', command: 'bash "${CLAUDE_PLUGIN_ROOT}/references/scripts/hooks/example.sh"', ...extra }] }] } })
  save(adapter, hook())
  rejects('LEGACY_PACKAGE', /Unexpected hook/)
  mutate(cc, edit(data => { data.hooks = './adapters/claude-code.json' }), () => {
    rejects('LEGACY_PACKAGE', /Invalid claude hook/)
    save(adapter, hook({ shell: 'bash' }))
    rejects('LEGACY_PACKAGE', /Invalid hook timeout/)
    save(adapter, hook({ shell: 'bash', timeout: 10 }))
    rejects('LEGACY_PACKAGE', /Missing script/)
    save(dir + 'references/scripts/hooks/example.sh', 'exit 0\n')
    accepts()
    const tail = ' "${CLAUDE_PLUGIN_ROOT}/references/scripts/hooks/example.sh"'
    for (const [command, shell, passed] of [
      ['"$BASH"' + tail, 'bash', true], ['"$BASH" -p' + tail, 'bash', true], ['"${BASH}"' + tail, 'bash', false], ['$BASH' + tail, 'bash', false], ['"$BASH" -p -p' + tail, 'bash', false],
      ['"$BASH" -x -p' + tail, 'bash', false], ['"$BASH" -p' + tail + ' extra', 'bash', false], ['"$BASH"' + tail, 'powershell', false], ['"$BASH" -p' + tail, undefined, false]
    ]) {
      save(adapter, hook({ timeout: 10, command, shell }))
      if (passed) accepts()
      else rejects('LEGACY_PACKAGE', /Invalid claude hook/)
    }
    save(adapter, hook({ shell: 'bash', timeout: 10 }).replace('Stop', 'SessionStrat'))
    rejects('LEGACY_PACKAGE', /Unverified claude hook event/)
    save(adapter, hook({ shell: 'bash', timeout: 10 }))
    save(dir + 'hooks/hooks.json', hook({ shell: 'bash', timeout: 10 }))
    rejects('LEGACY_PACKAGE', /Ambiguous implicit/)
    rmSync(join(root, dir + 'hooks'), { recursive: true })
  })
  rmSync(join(root, dir + 'adapters'), { recursive: true })
  rmSync(join(root, dir + 'references/scripts'), { recursive: true })
})
