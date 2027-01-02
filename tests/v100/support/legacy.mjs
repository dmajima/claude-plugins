// 旧構成（plugins/<名前>/）の検体と、それを載せたマーケットプレイス。現行の 14 プラグインの配置と書き方に合わせる。
import { assertPassed, cli, commit, editJson, git, initialize, readJson, write, placedTrees } from './repo.mjs'
import { adapter, core, placeShared, targetsFile } from './example.mjs'

const license = `MIT License

Copyright (c) 2026 Example Publisher

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.
`
const bom = '\ufeff'
const crlf = text => text.replaceAll('\n', '\r\n')
export const legacyRoot = name => `plugins/${name}`
const readme = name => `# ${name}\n\n検体のプラグイン。\n\n## 導入手順\n\n旧構成の導入の説明。\n\n## 使い方\n\n依頼して使う。\n\n## ライセンス\n\n[MIT License](LICENSE)\n`

function manifests(root, name, version, { claude = {}, codex = {} } = {}) {
  const shared = { name, version, license: 'MIT', author: { name: 'Example Publisher' } }
  write(root, `${legacyRoot(name)}/.claude-plugin/plugin.json`, { ...shared, description: `${name} の Claude Code 向けの説明`, category: 'documentation', keywords: [name], dependencies: [], ...claude })
  write(root, `${legacyRoot(name)}/.codex-plugin/plugin.json`, {
    ...shared, description: `${name} の Codex 向けの説明`, skills: './skills/', interface: { displayName: `検体 ${name}`, shortDescription: `${name} の Codex 向けの説明`, defaultPrompt: [`${name} を使ってください。`] }, ...codex
  })
}

// 最小の検体。manifest、Skill が 1 つ、README、LICENSE。
export function placeMini(root, name = 'mini', version = '1.2.0') {
  const at = legacyRoot(name)
  manifests(root, name, version)
  write(root, `${at}/README.md`, readme(name))
  write(root, `${at}/LICENSE`, license)
  write(root, `${at}/skills/${name}/SKILL.md`, `---\nname: ${name}\ndescription: ${name} の検体。試験のときに使う。\n---\n\n# ${name}\n\n## 手順\n\n1. 対象を確かめる。\n2. 結果を書く。\n3. 報告する。\n\n## 決まり\n\n- 対象を書き換えない。\n- 分からないことを推測で足さない。\n\n## 参照\n\n- 無し。\n`)
  write(root, `${at}/skills/${name}/README.md`, `# ${name}\n\n人向けの説明。\n`)
}

// 現行のプラグインにある要素をそろえた検体。
export const logo = Buffer.from([0x89, 0x50, 0x4e, 0x47, 0x0d, 0x0a, 0x1a, 0x0a, 0xef, 0xbb, 0xbf, 0x0d, 0x0a, 0x00, 0xff])
export function placeFull(root, name = 'full', version = '3.4.5') {
  const at = legacyRoot(name)
  // Codex には、compose だけを公開している。
  manifests(root, name, version, { claude: { hooks: './adapters/claude-code.json' }, codex: { hooks: './adapters/codex.json', skills: './skills/compose/' } })
  const hooks = (matcher, item) => ({ hooks: { PreToolUse: [{ matcher, hooks: [{ type: 'command', timeout: 15, ...item }] }] } })
  write(root, `${at}/adapters/claude-code.json`, hooks('Edit|Write', { shell: 'bash', command: '"$BASH" -p "${CLAUDE_PLUGIN_ROOT}/references/scripts/hooks/claude-pre.sh"' }))
  write(root, `${at}/adapters/codex.json`, hooks('apply_patch', { command: 'bash "${PLUGIN_ROOT}/references/scripts/hooks/codex-pre.sh"' }))
  write(root, `${at}/README.md`, bom + crlf(readme(name)))
  write(root, `${at}/LICENSE`, license)
  write(root, `${at}/commands/run-full.md`, `---\ndescription: 構成を頼む\nargument-hint: <対象>\n---\n\n\`${name}:compose\` スキルで進める: $ARGUMENTS\n`)
  write(root, `${at}/agents/reader.md`, '---\nname: reader\ndescription: 結果を読む担当\nmodel: sonnet\ntools: Read, Grep\nmemory_scope: project\n---\n\n# 読む担当\n\n結果を読む。\n')

  write(root, `${at}/skills/compose/SKILL.md`, crlf(`---\nname: compose\ndescription: "資料を構成する。「構成して」で使う。"\ntrigger:\n  - '構成の依頼'\nallowed-tools:\n  - Read\n  - Bash(node:*)\n---\n\n# 構成\n\n1. [共通の手順](../../references/work.md#進め方) を読む。\n2. [段取り](references/steps.md) に従い、[描画](references/scripts/output/render.mjs) を動かす。\n3. ホストの手順は [Claude Code](../../references/hosts/claude-code.md) を見る。\n\n![印](assets/logo.png)\n`))
  write(root, `${at}/skills/compose/README.md`, '# compose\n\n[Skill](SKILL.md) の説明。\n')
  write(root, `${at}/skills/compose/references/steps.md`, crlf('# 段取り\n\n[共通の決まり](../../../references/rules/rule.md) と [集計](../../../references/scripts/report/summary.mjs) を使う。\n'))
  write(root, `${at}/skills/compose/references/scripts/output/render.mjs`, `// 描画\nimport { readFileSync } from 'node:fs'\nimport { part } from '../../../../../references/scripts/lib/part.mjs'\n\nconst rule = readFileSync(new URL('../../../../../references/rules/rule.md', import.meta.url), 'utf8')\nconst steps = readFileSync(new URL('../../steps.md', import.meta.url), 'utf8')\nconst logo = readFileSync(new URL('../../../assets/logo.png', import.meta.url))\nconsole.log(JSON.stringify({ part: part(), rule: rule.split('\\n')[0], steps: steps.trim().split(/\\r?\\n/)[0], logo: logo.length }))\n`)
  write(root, `${at}/skills/compose/assets/logo.png`, logo)
  write(root, `${at}/skills/compose/evals/case-01_basic.md`, '# 評価\n\n- 入力: 構成の依頼\n')

  // リポジトリのルートからの綴り。実在するもの、無いもの、似ているが別のもの。
  write(root, `${at}/skills/compose/evals/case-02_paths.md`, `# 綴り\n\n- node plugins/${name}/references/scripts/report/summary.mjs\n- plugins/${name}/skills/compose/ を見る\n- plugins/${name}/commands/run-full.md。\n- plugins/${name}/references/hosts/claude-code.md\n- plugins/${name}/README.md.\n- plugins/${name}/references/new.md を足す\n- .agent/.local/plugins/${name}/settings.json\n- plugins/mini/skills/mini/SKILL.md\n- import './plugins/${name}/references/scripts/lib/part.mjs'\n- node plugins/mini/references/scripts/x.mjs\n- plugins/${name}/references/scripts/none.mjs\n- <リポジトリ>/plugins/${name}/README.md\n- https://example.com/tree/main/plugins/${name}\n- plugins/${name}-extra/README.md\n`)

  write(root, `${at}/skills/keeper/SKILL.md`, '---\nname: keeper\ndescription: 内部用の Skill。compose だけが使う。\nuser-invocable: false\ndisallowed-tools: Write, Edit\n---\n\n# 保管\n\n[決まり](../../references/rules/rule.md) を読む。\n')
  write(root, `${at}/skills/keeper/README.md`, '# keeper\n')

  write(root, `${at}/skills/helper/SKILL.md`, '---\nname: helper\ndescription: Claude Code だけに公開している、制限の無い Skill。\n---\n\n# 補助\n\n[決まり](../../references/rules/rule.md) を読む。\n')
  write(root, `${at}/skills/helper/README.md`, '# helper\n')

  write(root, `${at}/references/work.md`, `${bom}# 共通の手順\n\n## 進め方\n\n- [決まり](rules/rule.md)\n- [段取り](../skills/compose/references/steps.md)\n- [準備](scripts/setup/requirements.txt)\n- [読む担当](../agents/reader.md)\n- [集計のフォルダ](scripts/report/)\n- [外の資料](https://example.com/guide)\n`)
  write(root, `${at}/references/rules/rule.md`, '決まりの 1 行目\n\n2 行目。\n')
  write(root, `${at}/references/hosts/claude-code.md`, '# Claude Code の補足\n\n- [共通の手順](../work.md)\n- 質問は選択画面で行う。\n')
  write(root, `${at}/references/hosts/codex.md`, '# Codex の補足\n\n- [共通の手順](../work.md)\n')
  write(root, `${at}/references/scripts/setup/requirements.txt`, 'pyyaml==6.0.2\n')
  write(root, `${at}/references/scripts/lib/part.mjs`, "export const part = () => 'part-ok'\n")
  // 相対パスの書き方を並べた、置き場の変わるスクリプト。
  write(root, `${at}/references/scripts/report/summary.mjs`, crlf(`// 集計\nimport { existsSync, readFileSync } from 'node:fs'\nimport { dirname, join } from 'node:path'\nimport { fileURLToPath } from 'node:url'\nimport { part } from '../lib/part.mjs'\n\nconst here = dirname(fileURLToPath(import.meta.url))\nconst rule = readFileSync(new URL('../../rules/rule.md', import.meta.url), 'utf8')\nconst guide = readFileSync(join(here, '../../work.md'), 'utf8')\nconst skill = existsSync(join(here, '../../../skills/compose/SKILL.md'))\nconst license = readFileSync(join(here, '../../../LICENSE'), 'utf8')\nconsole.log(JSON.stringify({ part: part(), rule: rule.split('\\n')[0], guide: guide.split('\\n')[0], skill, license: license.split('\\n')[0] }))\n`))
  write(root, `${at}/references/scripts/report/first-line.sh`, '#!/usr/bin/env bash\n# 決まりの 1 行目を出す\nset -eu\nhere="$(dirname "$0")"\nhead -n 1 "$here/../../rules/rule.md"\nhead -n 1 "$(dirname "$0")/../../rules/rule.md"\n')
  write(root, `${at}/references/scripts/report/count.py`, bom + "import sys\nfrom pathlib import Path\nsys.stdout.reconfigure(encoding='utf-8')\nroot = Path(__file__).resolve().parents[3]\nprint(len((root / 'references' / 'rules' / 'rule.md').read_text(encoding='utf-8').splitlines()))\n")
  write(root, `${at}/references/scripts/hooks/claude-pre.sh`, '#!/usr/bin/env bash\nexit 0\n')
  write(root, `${at}/references/scripts/hooks/codex-pre.sh`, '#!/usr/bin/env bash\nexit 0\n')
}

const header = '| プラグイン | 説明 | バージョン | Codex CLI での導入 | Claude Code での導入 | 備考 |'
export const claudeCatalog = '.claude-plugin/marketplace.json'
export const codexCatalog = '.agents/plugins/marketplace.json'
export const copilotCatalog = '.github/plugin/marketplace.json'

// 2 つの既存カタログと、ルートの README の共通表。
export function placeMarket(root, plugins) {
  write(root, claudeCatalog, {
    name: 'market-claude-plugins', owner: { name: 'Example Publisher' }, description: '試験用のカタログ',
    plugins: plugins.map(([name]) => ({ name, source: `./plugins/${name}`, description: `${name} の Claude Code 向けの説明`, category: 'documentation', author: { name: 'Example Publisher' }, keywords: [name] }))
  })
  write(root, codexCatalog, {
    name: 'market-codex-plugins', interface: { displayName: 'Market' },
    plugins: plugins.map(([name]) => ({ name, source: { source: 'local', path: `./plugins/${name}` }, policy: { installation: 'AVAILABLE', authentication: 'ON_INSTALL' }, category: 'Productivity' }))
  })
  const rows = plugins.map(([name, version]) => `| \`${name}\` | ${name} の短い説明 | ${version} | \`codex plugin add ${name}@market-codex-plugins\` | \`/plugin install ${name}@market-claude-plugins\` | [説明](plugins/${name}/README.md) |`)
  write(root, 'README.md', ['# Market', '', '## プラグイン一覧', '', header, '|---|---|---|---|---|---|', ...rows, '', '## ほかの節', '', '変えない文章。', ''].join('\n'))
}

// 並びが保たれることを見分けられるように、名前の順には並べない。
export const legacyPlugins = [['other', '0.5.0'], ['mini', '1.2.0'], ['full', '3.4.5']]

// 旧構成だけのマーケットプレイス。main にコミットし、作業用の枝に移る。
export async function legacyRepository(root) {
  initialize(root)
  placeShared(root)
  placeFull(root)
  placeMini(root)
  placeMini(root, 'other', '0.5.0')
  placeMarket(root, legacyPlugins)
  commit(root, '旧構成')
  git(root, 'checkout', '-q', '-b', 'work')
}

export const importPlugin = (root, name, ...extra) => cli(root, ['import', '--name', name, '--apply', ...extra])

// main の旧構成を変え、作業用の枝に取り込む（構造変更ブランチが main を取り込むときと同じ形）。
export function changeLegacy(root, change, message = '旧構成の変更') {
  git(root, 'checkout', '-q', 'main')
  change()
  const id = commit(root, message)
  git(root, 'checkout', '-q', 'work')
  git(root, 'merge', '-q', '--no-edit', 'main')
  return id
}

// 取り込み、版を上げ、配布物を作り、承認待ちを書いた状態。
export async function importedRepository(root) {
  await legacyRepository(root)
  await prepareImport(root, 'mini', '1.2.1')
}
export async function prepareImport(root, name, version) {
  assertPassed(await importPlugin(root, name), `${name} の取り込み`)
  editJson(root, `${core(name)}/plugin.json`, data => { data.version = version })
  assertPassed(await cli(root, ['build', '--name', name, '--apply']), `${name} の生成`)
  assertPassed(await cli(root, ['record', '--name', name, '--type', 'pending', '--from-validate', '--reason', '試験', '--apply']), `${name} の承認待ち`)
  commit(root, `${name} の取り込み`)
}

// --- 実測の記録と、切り替えた状態 ----------------------------------------------------------------------------

const versions = { 'claude-code': '2.1.358', codex: '0.180.0' }
// 段 (c) の結果。既定では、対応と表記した OS と面の全てで、必須機能を合格にする（設計書 8.3 節・9.2 節）。
export function evidence(root, name, { targets = ['claude-code', 'codex'], os, surfaces, features, verdict = 'pass', stage = 'c' } = {}) {
  const selection = readJson(root, targetsFile(name))
  const results = targets.flatMap(target => {
    const settings = readJson(root, `${adapter(target, name)}/adapter.json`)
    return (features ?? selection.targets[target].required).flatMap(feature => (os ?? settings.os).flatMap(system => (surfaces?.[target] ?? settings.host.surfaces).map(surface => ({
      id: 'V100-09', stage, subject: name, target, feature, host: settings.host.name, hostVersion: versions[target], surface, os: system, route: 'github', verdict,
      ...(verdict === 'pass' ? { observed: '配布物に埋めた標識を確かめた' } : { reason: '試験のため' }), evidence: { retention: 'undecided' }
    }))))
  })
  // 代表の Skill は、発見から成果物までの通しを、実際のモデルで確かめる（設計書 9.2 節の証拠の段）。
  for (const target of targets) {
    const first = results.find(result => result.target === target && result.feature.startsWith('skill:') && result.stage === 'c')
    if (first && verdict === 'pass') first.proof = 'model'
  }
  // 試したときの版と内容を添える。
  return { by: 'tester', version: readJson(root, `${core(name)}/plugin.json`).version, trees: placedTrees(root, name), results }
}
export async function recordTest(root, name, input) {
  assertPassed(await cli(root, ['record', '--name', name, '--type', 'test', '--input', '-', '--apply'], { input: JSON.stringify(input) }), '実測の記録')
}

// 切り替えて、公開した状態。main も同じコミットにある（掲載中かどうかは、公開の枝のカタログで決まる）。
export async function switchedRepository(root) {
  await importedRepository(root)
  await recordTest(root, 'mini', evidence(root, 'mini'))
  assertPassed(await cli(root, ['switch', '--name', 'mini', '--apply']), '切替')
  commit(root, 'mini の切替')
  git(root, 'branch', '-f', 'main', 'HEAD')
}
