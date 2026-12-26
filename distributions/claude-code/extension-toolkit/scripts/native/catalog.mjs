// 3 つのカタログと、ルートの README の表。
import { catalogs, exists, isDirectory, json, outputOf, parse, read, sourceOf, targetTitles, targets } from './files.mjs'
import { foldLedger, readLedger } from './ledger.mjs'

export const hostOf = { 'claude-code': 'claude', codex: 'codex' }
export const legacySource = name => `./plugins/${name}`
export const newSource = (target, name) => `./${outputOf(target, name)}`

export function loadCatalog(root, target) {
  const file = catalogs[target]
  const text = read(root, file)
  return text === null ? null : { file, text, data: parse(text, file) }
}

export const sourceOfEntry = (target, entry) => target === 'codex' ? (entry.source?.source === 'local' ? entry.source.path : undefined) : typeof entry.source === 'string' ? entry.source : undefined

// 新しい配布物を指す項目。既にある項目の並びと、知らない項目は残す。
export function catalogEntry(target, model, existing = {}) {
  const adapter = model.adapters[target]
  const { name, author, keywords } = model.manifest
  const description = adapter.settings.display?.description ?? model.manifest.description
  const category = adapter.settings.display?.category
  const source = newSource(target, name)
  if (target === 'codex') return { ...existing, name, source: { source: 'local', path: source }, policy: existing.policy ?? { installation: 'AVAILABLE', authentication: 'ON_INSTALL' }, category }
  return { ...existing, name, source, description, ...(category && { category }), ...(author && { author }), ...(keywords && { keywords }) }
}

export function newCatalog(target, id, owner) {
  return target === 'codex' ? { name: id, interface: { displayName: id }, plugins: [] } : { name: id, owner: { name: owner }, plugins: [] }
}

export function putEntry(data, entry) {
  const plugins = data.plugins.filter(item => item.name !== entry.name)
  const at = data.plugins.findIndex(item => item.name === entry.name)
  // 指定した項目のほかは動かさない。名前の順に並んでいるカタログなら、その順に入れる。
  const order = (a, b) => a.name.localeCompare(b.name, 'en')
  const sorted = plugins.every((item, i) => !i || order(plugins[i - 1], item) <= 0)
  const next = sorted ? plugins.findIndex(item => order(item, entry) > 0) : -1
  plugins.splice(at >= 0 ? at : next >= 0 ? next : plugins.length, 0, entry)
  return { ...data, plugins }
}
export const dropEntry = (data, name) => ({ ...data, plugins: data.plugins.filter(item => item.name !== name) })

// 掲載を外すと、残りのプラグインの依存が切れないか。
export function dependents(data, name, dependenciesOf) {
  return data.plugins.filter(entry => entry.name !== name && dependenciesOf(entry.name).some(item => {
    const dependency = typeof item === 'string' ? { name: item } : item
    return dependency.name === name && (!dependency.marketplace || dependency.marketplace === data.name)
  })).map(entry => entry.name)
}

// カタログが、そのプラグインの新しい配布物を指しているか。
export function listsOutput(root, target, name) {
  try { return loadCatalog(root, target)?.data.plugins.some(entry => entry.name === name && sourceOfEntry(target, entry) === newSource(target, name)) ?? false } catch { return false }
}

// カタログの参照先を、プラグインの状態に照らす（設計書 5.4 節）。
export function checkCatalogSources(root, report) {
  for (const target of Object.keys(catalogs)) {
    let catalog
    try { catalog = loadCatalog(root, target) } catch (error) {
      report.add('CATALOG_FORM', catalogs[target], error.message)
      continue
    }
    if (!catalog) continue
    const { data, file } = catalog
    if (!Array.isArray(data.plugins) || typeof data.name !== 'string') {
      report.add('CATALOG_FORM', file)
      continue
    }
    const names = data.plugins.map(entry => entry.name)
    if (new Set(names).size !== names.length) report.add('CATALOG_FORM', file, '同じ名前の項目が 2 つある')
    for (const entry of data.plugins) {
      const where = `${file} の ${entry.name}`
      const source = sourceOfEntry(target, entry)
      let state = 'unknown'
      try { state = foldLedger(readLedger(root, entry.name)).state } catch { /* プラグインごとの検査が報告する */ }
      const legacy = isDirectory(root, `plugins/${entry.name}`)
      const fresh = exists(root, `${sourceOf(entry.name)}/targets.json`)
      const allowed = state === 'switched' || state === 'created' ? [newSource(target, entry.name)]
        : state === 'imported' ? [legacySource(entry.name)]
          : fresh ? [newSource(target, entry.name), ...(legacy ? [legacySource(entry.name)] : [])] : [legacySource(entry.name)]
      // Copilot 用のカタログは新設なので、どの状態でも新しい配布物だけを指す。
      const expected = target === 'copilot' ? [newSource(target, entry.name)] : allowed
      if (!expected.includes(source)) report.add('CATALOG_SOURCE', where, `${source ?? 'ローカルの相対パスでない'}。期待は ${expected.join(' か ') || '新しい配布物'}`)
      else if (!isDirectory(root, source.slice(2))) report.add('CATALOG_SOURCE', where, `${source} が無い`)
    }
  }
}

// --- ルートの README ------------------------------------------------------------------------------------------

export const installCommand = (target, name, market) => ({ codex: `codex plugin add ${name}@${market}`, 'claude-code': `/plugin install ${name}@${market}`, copilot: `copilot plugin install ${name}@${market}` })[target]
export const listingTitle = target => `## ${target === 'codex' ? 'Codex' : 'Claude Code'} プラグイン一覧`
export const listingHeader = '| プラグイン | 説明 | バージョン | インストール |'
export const sharedHeader = '| プラグイン | 説明 | バージョン | Codex CLI での導入 | Claude Code での導入 | 備考 |'
export const unlisted = '—'

// 導入コマンドの表を読む。共通表（6 列）と、ホスト別の表（4 列）の両方に対応する。
// 見出しだけがあって、知らない形の表が続くときは、別の表を足さずに止まる。
export function readmeListing(lines, target, market) {
  let active = false, common = false, found = false, header = -1, fence, first = false
  for (const [i, raw] of lines.entries()) {
    const line = raw.trim()
    if (fence) {
      if (fence.test(line)) fence = null
      continue
    }
    const opening = /^(`{3,}|~{3,})/.exec(line)?.[1]
    if (opening) {
      fence = new RegExp(`^${opening[0]}{${opening.length},}$`)
      continue
    }
    if (/^#{1,6}\s/.test(line)) {
      common = line === '## プラグイン一覧'
      first = common || line === listingTitle(target)
      active = line === listingTitle(target) || (target === 'claude-code' && common)
      if (active && found) throw Error(`README の一覧が 2 つある: ${target}`)
      found ||= active
    }
    if (first && line.startsWith('|')) {
      if (![listingHeader, sharedHeader].includes(line)) throw Error(`README の一覧の見出しの行が、決まった形と違う: ${line}`)
      first = false
    }
    if (common && line === sharedHeader && !active) {
      if (found) throw Error(`README の一覧が 2 つある: ${target}`)
      active = found = true
    }
    if ((active && line === listingHeader) || (common && line === sharedHeader)) {
      if (header !== -1) throw Error(`README の表が 2 つある: ${target}`)
      header = i
    }
  }
  if (!found) return null
  const shared = lines[header]?.trim() === sharedHeader
  if (!shared && !market) throw Error(`カタログが無い: ${target}`)
  const separator = lines[header + 1]?.trim().split('|')
  const width = shared ? 6 : 4
  if (header < 0 || separator?.length !== width + 2 || separator[0] || separator.at(-1) || !separator.slice(1, -1).every(cell => /^:?-{3,}:?$/.test(cell.trim()))) throw Error(`README の表の形が違う: ${target}`)
  const rows = new Map(), allRows = new Map()
  const column = shared && target === 'claude-code' ? 5 : 4
  const other = shared ? (column === 4 ? 5 : 4) : null
  let end = header + 2
  while (lines[end]?.trimStart().startsWith('|')) {
    const cells = lines[end].split(/(?<!\\)\|/)
    const [left, label, description, version] = cells.map(cell => cell.trim())
    const command = cells[column]?.trim()
    const absent = shared && command === unlisted
    const name = /^`([a-z0-9-]+)`$/.exec(label)?.[1]
    if (cells.length !== width + 2 || left || cells.at(-1).trim() || !name || !description || !/^\d+\.\d+\.\d+$/.test(version) ||
        (absent ? cells[other].trim() === unlisted : !market || command !== '`' + installCommand(target, name, market) + '`')) throw Error(`README の行を読めない: ${target} の ${end + 1} 行目`)
    if (allRows.has(name)) throw Error(`README の行が重なっている: ${name}`)
    const row = { index: end, cells, version }
    allRows.set(name, row)
    if (!absent) rows.set(name, row)
    end++
  }
  return { rows, allRows, end, column, other, shared }
}

// 1 つの行の版と導入コマンドを合わせる。無ければ足す。説明と備考は、明示の指定が無い限り残す。
export function syncRow(text, target, market, { name, version, description, replaceDescription = false }) {
  const lines = text.split('\n')
  const listing = readmeListing(lines, target, market)
  const command = '`' + installCommand(target, name, market) + '`'
  if (!listing) return `${text.trimEnd()}\n\n${listingTitle(target)}\n\n${listingHeader}\n|---|---|---|---|\n| \`${name}\` | ${description} | ${version} | ${command} |\n`
  const existing = listing.allRows.get(name)
  if (existing) {
    const { cells } = existing
    if (replaceDescription) cells[2] = ` ${description} `
    cells[3] = ` ${version} `
    cells[listing.column] = ` ${command} `
    lines[existing.index] = cells.join('|')
  } else {
    const tail = listing.shared ? [unlisted, unlisted, unlisted] : [command]
    if (listing.shared) tail[listing.column - 4] = command
    const later = [...listing.allRows.keys()].find(known => known.localeCompare(name, 'en') > 0)
    lines.splice(listing.allRows.get(later)?.index ?? listing.end, 0, `| \`${name}\` | ${description} | ${version} | ${tail.join(' | ')} |`)
  }
  return lines.join('\n')
}

export function removeRow(text, target, market, name) {
  const lines = text.split('\n')
  const listing = readmeListing(lines, target, market)
  const row = listing?.rows.get(name)
  if (!row) return text
  if (listing.shared && row.cells[listing.other].trim() !== unlisted) {
    row.cells[listing.column] = ` ${unlisted} `
    lines[row.index] = row.cells.join('|')
  } else lines.splice(row.index, 1)
  return lines.join('\n')
}

const supportBegin = '<!-- generated:support:begin -->'
const supportEnd = '<!-- generated:support:end -->'

// 配布先ごとの、最低対応版・動作を確認した版・制限。動作を確認した版は、今の配布物（同じ tree SHA）の結果だけを台帳から求める。
// items は { model, outputs, state, listed: 配布先 → カタログに載せているか }。
export function supportBlock(items) {
  const rows = []
  for (const { model, outputs, state, listed } of items) {
    for (const target of targets) {
      const adapter = model.adapters[target]
      if (!adapter) continue
      const { host } = adapter.settings
      const { tree } = outputs.find(output => output.target === target) ?? {}
      const passed = state.results.filter(result => result.target === target && result.stage === 'c' && result.verdict === 'pass' && result.hostVersion && result.trees[target] === tree)
      const verified = [...new Set(passed.map(result => `${result.hostVersion}（${result.os ?? 'OS の記録なし'}）`))].sort()
      const limits = Object.entries(model.classes[target].reasons).map(([id, reason]) => `\`${id}\`: ${reason}`)
      const place = target === 'portable' ? `ディレクトリ \`${outputOf(target, model.name)}\`` : !listed[target] ? '掲載していない' : target === 'copilot' ? `\`${installCommand(target, model.name, adapter.settings.catalog.id)}\`` : '上の表'
      rows.push(`| \`${model.name}\` | ${targetTitles[target]} | ${place} | ${host.name}${host.minimumVersion ? ` ${host.minimumVersion} 以上` : ''} | ${verified.join('、') || '未実測'} | ${limits.join('。') || 'なし'} |`)
    }
  }
  return [supportBegin, '## 配布先ごとの対応する版と制限', '', '最低対応版は機能上の下限で、その版での試験はしていない。動作を確認した版との間の版は未確認。macOS は対象外（未実測）。', '', '| プラグイン | 配布先 | 導入 | 最低対応版 | 動作を確認した版 | 使えない機能 |', '|---|---|---|---|---|---|', ...rows, supportEnd].join('\n')
}

// block が null なら、案内するものが無くなったので、区画ごと外す。
export function syncSupport(text, block) {
  const from = text.indexOf(supportBegin)
  const to = text.indexOf(supportEnd)
  if ((from < 0) !== (to < 0) || to < from) throw Error('README の生成区画の始まりと終わりが合わない')
  if (!block) return from < 0 ? text : `${text.slice(0, from).trimEnd()}\n${text.slice(to + supportEnd.length).replace(/^\s*\n/, '\n')}`.trimEnd() + '\n'
  return from < 0 ? `${text.trimEnd()}\n\n${block}\n` : text.slice(0, from) + block + text.slice(to + supportEnd.length)
}
export const hasSupport = text => text.includes(supportBegin)

export const catalogText = data => json(data)
