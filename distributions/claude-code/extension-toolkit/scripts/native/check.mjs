// リポジトリ全体の静的検査。読むだけで、フックも配布物も動かさない。
// 新旧の構成が混在していても、プラグインごとの状態（台帳。無ければ配置）に合わせて検査を選ぶ。
import { readdirSync } from 'node:fs'
import { parseArgs } from 'node:util'
import { catalogEntry, checkCatalogSources, hasSupport, loadCatalog, readmeListing, sourceOfEntry } from './catalog.mjs'
import { catalogs, compareVersions, exists, identifier, inside, isDirectory, parseVersion, read, readGit, rootPath, targets, trackedInWorkArea, tryGit } from './files.mjs'
import { foldLedger, readLedger } from './ledger.mjs'
import { checkCodexDependencies, checkLegacyPackage, checkLegacyVersions, hosts, targetOf } from './legacy.mjs'
import { supportText } from './publish.mjs'
import { Report, repositoryCategories, shownLines, verdictLabels } from './reasons.mjs'
import { checkChangedSecrets } from './secrets.mjs'
import { resolveBase, sourceNames, validatePlugin } from './validate.mjs'

const usage = '使い方: node check.mjs [--root <リポジトリ>] [--base <コミット>] [--shared-root <共有の正本を持つリポジトリ>] [--json] [--verbose]'

// 依存の版。数値だけの式を確かめる。ほかの書き方と、別のカタログの版は、人が確かめる。
export function dependencyProblem(dependency, actual) {
  if (dependency.version === undefined) return null
  if (!actual || /\d{16}/.test(actual)) return '版を確かめられない。人が確かめる'
  const current = parseVersion(actual)
  for (const term of dependency.version.trim().split(/\s+/)) {
    const [, op = '=', value] = /^(>=|<=|>|<|=|~|\^)?((?:0|[1-9]\d{0,14})(?:\.(?:0|[1-9]\d{0,14})){2})$/.exec(term) ?? []
    if (!value) return `版の書き方を読めない: ${term}。人が確かめる`
    const bound = parseVersion(value)
    const first = current.findIndex((part, i) => part !== bound[i])
    const order = compareVersions(actual, value)
    // ^ は、左から最初の 0 でない要素までを固定する（0.0.x を含む）。
    const fixed = op === '~' ? 2 : bound[0] ? 1 : bound[1] ? 2 : 3
    const matches = { '=': order === 0, '>': order > 0, '<': order < 0, '>=': order >= 0, '<=': order <= 0 }
    if (!(matches[op] ?? (order === 0 || (order > 0 && first >= fixed)))) return `${actual} は ${term} に合わない`
  }
  return null
}

function checkForm(target, { data, file }, report) {
  const wrong = message => report.add('CATALOG_FORM', file, message)
  try { identifier(data.name) } catch (error) { wrong(error.message) }
  if ('version' in data || data.metadata?.version !== undefined) wrong('版はカタログに書かない')
  const nodes = [[data, file], ...data.plugins.map(entry => [entry, `${file} / ${entry?.name}`])]
  for (const [node, label] of nodes) {
    if (target === 'claude-code') { if (Object.hasOwn(node, 'dependencies')) wrong(`${label}: 依存は、カタログでなくプラグインの側に書く`) } else {
      try { checkCodexDependencies(node, label) } catch (error) { wrong(error.message) }
    }
  }
  for (const entry of data.plugins) {
    try { identifier(entry?.name) } catch (error) { wrong(error.message) }
    if ('version' in entry) wrong(`${entry.name}: 版はカタログに書かない`)
    if (target !== 'codex' && !(typeof entry.description === 'string' && entry.description.trim())) wrong(`${entry.name}: 説明が無い`)
    if (target === 'claude-code' && 'allowCrossMarketplaceDependenciesOn' in entry) wrong(`${entry.name}: 別のカタログへの依存の許可は、カタログの最上位に書く`)
    if (target === 'codex' && !(entry.policy?.installation === 'AVAILABLE' && entry.policy.authentication === 'ON_INSTALL' && entry.category)) wrong(`${entry.name}: policy か category が正しくない`)
  }
}

// 掲載している内容（plugins.get(name)）と、カタログの項目・ルートの README を突き合わせる。
function checkListing(target, { data, file }, plugins, lines, report) {
  const published = entry => {
    const plugin = plugins.get(entry.name)
    return sourceOfEntry(target, entry)?.startsWith('./plugins/') ? plugin?.old?.[hosts.find(host => targetOf[host] === target)] : plugin?.model?.manifest
  }
  for (const entry of data.plugins) {
    const plugin = plugins.get(entry.name)
    const where = `${file} の ${entry.name}`
    if (!published(entry)) {
      report.add('CATALOG_FORM', where, '参照先に、このホスト向けの manifest が無い')
      continue
    }
    const fresh = !sourceOfEntry(target, entry).startsWith('./plugins/')
    if (fresh && plugin.model.adapters[target] && JSON.stringify(catalogEntry(target, plugin.model, entry)) !== JSON.stringify(entry)) report.add('CATALOG_FORM', where, '正本から作る内容と違う。register で合わせる')
    if (target !== 'claude-code') continue
    for (const item of (fresh ? plugin.model.selection.dependencies : published(entry).dependencies) ?? []) {
      const dependency = typeof item === 'string' ? { name: item } : item
      if (dependency.marketplace && dependency.marketplace !== data.name) {
        const allowed = data.allowCrossMarketplaceDependenciesOn
        if (!Array.isArray(allowed) || !allowed.includes(dependency.marketplace)) report.add('DEPENDENCY_UNRESOLVED', where, `${dependency.name}: カタログ ${dependency.marketplace} への依存を許可していない`)
        else if (dependency.version !== undefined) report.add('DEPENDENCY_UNRESOLVED', where, `${dependency.name}: 別のカタログの版は、人が確かめる`)
        continue
      }
      const found = data.plugins.find(other => other.name === dependency.name && other.name !== entry.name)
      if (!found) report.add('DEPENDENCY_UNRESOLVED', where, dependency.name)
      else {
        const problem = dependencyProblem(dependency, published(found)?.version)
        if (problem) report.add('DEPENDENCY_UNRESOLVED', where, `${dependency.name}: ${problem}`)
      }
    }
  }
  if (target === 'copilot') return
  let listing
  try { listing = readmeListing(lines, target, data.name) } catch (error) { return report.add('CATALOG_README', 'README.md', error.message) }
  if (!listing) return report.add('CATALOG_README', 'README.md', `${file} の一覧が無い`)
  const names = new Set(data.plugins.map(entry => entry.name))
  for (const entry of data.plugins) if (published(entry) && listing.rows.get(entry.name)?.version !== published(entry).version) report.add('CATALOG_README', 'README.md', `${target} の ${entry.name}: 表は ${listing.rows.get(entry.name)?.version ?? 'なし'}、実際は ${published(entry).version}`)
  for (const name of listing.rows.keys()) if (!names.has(name)) report.add('CATALOG_README', 'README.md', `${target} に無い ${name} の行が残っている`)
}

// 検査は何も置かないので、除外の設定に入っていないだけなら知らせて続ける。追跡済みのファイルは誤りにする。
function checkWorkArea(root, report) {
  const tracked = path => readGit(root, 'ls-files', '--', path)
  const ignored = path => tryGit(root, 'check-ignore', '-q', '--no-index', '--', path) !== null
  if (trackedInWorkArea(root).length) report.add('WORK_TRACKED', '.agent/.local/')
  const whole = (read(root, '.gitignore')?.split(/\r?\n/) ?? []).includes('/.agent/')
  if (whole && tracked('.agent/')) report.add('WORK_TRACKED', '.agent/')
  if (!exists(root, '.agent')) return
  if (!ignored('.agent/.local/')) report.add('WORK_UNIGNORED', '.agent/.local/')
  if (!whole && exists(root, '.agent/project.md') && readGit(root, 'ls-files', '-i', '-c', '-o', '--exclude-standard', '--', '.agent/project.md', '.agent/references/')) report.add('WORK_IGNORED', '.agent/')
}

const folders = (root, directory) => isDirectory(root, directory) ? readdirSync(inside(root, directory), { withFileTypes: true }).filter(entry => entry.isDirectory() || entry.isSymbolicLink()).map(entry => entry.name) : []

function main() {
  const { values: args } = parseArgs({ options: { root: { type: 'string' }, base: { type: 'string' }, 'shared-root': { type: 'string' }, json: { type: 'boolean' }, verbose: { type: 'boolean' }, help: { type: 'boolean' } } })
  if (args.help) return console.log(usage) ?? 0
  const root = rootPath(args.root)
  const shared = args['shared-root'] ? { root: rootPath(args['shared-root']), directory: 'sources/_shared' } : undefined
  const report = new Report()
  const plugins = new Map()
  // 読めない台帳は、プラグインごとの検査が報告する。
  const stateOf = name => { try { return foldLedger(readLedger(root, name)).state } catch { return 'unknown' } }
  const entry = name => plugins.get(name) ?? plugins.set(name, { state: stateOf(name) }).get(name)

  for (const name of folders(root, 'plugins')) {
    const plugin = entry(name)
    try { plugin.old = checkLegacyPackage(root, identifier(name)) } catch (error) { report.add('LEGACY_PACKAGE', `plugins/${name}`, error.message) }
  }
  const git = tryGit(root, 'rev-parse', '--show-toplevel') !== null
  for (const name of sourceNames(root)) {
    const result = validatePlugin(root, identifier(name), report, { shared, base: args.base })
    Object.assign(entry(name), { model: result?.model, outputs: result?.outputs })
  }
  if (!plugins.size) throw Error('プラグインが無い')
  for (const top of ['client-adapters', 'distributions']) {
    for (const target of folders(root, top)) {
      if (!targets.includes(target)) report.add('LAYOUT_ENTRY', `${top}/${target}`, `配布先は ${targets.join('・')}`)
      else for (const name of folders(root, `${top}/${target}`)) if (!plugins.get(name)?.model) report.add('LAYOUT_ENTRY', `${top}/${target}/${name}`, `正本 sources/${name} が無い`)
    }
  }

  checkCatalogSources(root, report)
  const lines = (read(root, 'README.md') ?? '').split(/\r?\n/)
  const markets = new Set()
  const counts = {}
  for (const target of Object.keys(catalogs)) {
    let catalog
    try { catalog = loadCatalog(root, target) } catch { continue /* 形の誤りは checkCatalogSources が報告する */ }
    if (!catalog || !Array.isArray(catalog.data.plugins)) {
      if (!catalog && target !== 'copilot') {
        // カタログが無いのに一覧だけが残っていないか。共通表は、もう一方のカタログの検査で見る。
        try { if (readmeListing(lines, target, undefined)?.rows.size) report.add('CATALOG_README', 'README.md', `${catalogs[target]} が無いのに、一覧がある`) } catch { /* 共通表 */ }
      }
      continue
    }
    if (markets.has(catalog.data.name)) report.add('CATALOG_FORM', catalog.file, `カタログの名前が重なっている: ${catalog.data.name}`)
    markets.add(catalog.data.name)
    checkForm(target, catalog, report)
    checkListing(target, catalog, plugins, lines, report)
    counts[target] = catalog.data.plugins.length
  }
  // 読めない台帳は、プラグインごとの検査が報告している。表は作れないので、比べたことにせず、ほかの検査を続ける。
  try {
    const support = supportText(root, shared)
    if (support ? !lines.join('\n').includes(support) : hasSupport(lines.join('\n'))) report.add('CATALOG_SUPPORT', 'README.md')
  } catch (error) {
    if (error.code !== 'LEDGER_SCHEMA') throw error
    report.unexamined.add('catalog')
  }

  const retired = []
  if (git && readGit(root, 'rev-parse', '--show-prefix') === '') checkWorkArea(root, report)
  const base = git ? resolveBase(root, args.base) : null
  if (!base) {
    report.add('BASE_UNAVAILABLE', '.', args.base ? `--base ${args.base}` : '')
    // 変えたファイルの機密と、旧構成の版は、基準が無いと見られない。
    for (const category of ['safety', 'legacy']) report.unexamined.add(category)
  } else {
    const old = new Map([...plugins].filter(([, plugin]) => plugin.old).map(([name, plugin]) => [name, plugin.old]))
    const switched = new Set([...plugins].filter(([, plugin]) => plugin.state === 'switched').map(([name]) => name))
    retired.push(...checkLegacyVersions(root, base, old, switched, (name, message) => report.add('LEGACY_VERSION', `plugins/${name}`, message)))
    // 台帳は追記だけ。基準にあった台帳が無くなっていれば、プラグインを消していても不合格にする（ADR 0004）。
    const recorded = (tryGit(root, 'ls-tree', '--name-only', '-z', base, '--', 'docs/releases/') ?? '').split('\0').filter(path => /^docs\/releases\/[^/]+\.json$/.test(path))
    for (const path of recorded) if (!exists(root, path)) report.add('LEDGER_REWRITTEN', path, '台帳が無くなっている')
    checkChangedSecrets(root, base, report)
  }

  const states = { old: '旧のみ', created: '新規', imported: '取り込み済み', switched: '切替済み', unknown: '台帳を読めない' }
  const summary = Object.fromEntries([...plugins].map(([name, plugin]) => [name, { state: plugin.state === 'old' && plugin.model ? 'created' : plugin.state, old: plugin.old?.claude?.version ?? plugin.old?.codex?.version ?? null, new: plugin.model?.manifest.version ?? null }]))
  const verdicts = report.verdicts(repositoryCategories)
  const code = report.exitCode
  if (args.json) console.log(JSON.stringify({ ok: code === 0, exitCode: code, base, plugins: summary, catalogs: counts, retired, verdicts, items: report.sorted() }))
  else {
    for (const [name, { state, old, new: fresh }] of Object.entries(summary)) if (args.verbose || state !== 'old') console.log(`${name}: ${states[state]}（旧 ${old ?? 'なし'}、新 ${fresh ?? 'なし'}）`)
    for (const [target, count] of Object.entries(counts)) console.log(`${catalogs[target]}: ${count} 件`)
    for (const move of retired) console.log(`確認済みの廃止: ${move}（ADR-036）`)
    for (const line of report.lines({ verbose: args.verbose })) (line.startsWith('不合格') ? console.error : console.log)(line)
    console.log(Object.entries(verdicts).map(([category, verdict]) => `${repositoryCategories[category]} ${verdictLabels[verdict]}`).join('、'))
    console.log(`${{ 0: '合格', 1: '不合格', 2: '未検査あり' }[code]}: ${plugins.size} 件（静的な検査だけ。基準 ${base?.slice(0, 12) ?? 'なし'}）`)
  }
  return code
}

try { process.exitCode = main() } catch (error) {
  if (process.argv.includes('--json')) console.log(JSON.stringify({ ok: false, exitCode: 1, reason: error.code ?? 'FAILED', message: shownLines(error.message) }))
  else console.error(shownLines(error.message))
  process.exitCode = 1
}
