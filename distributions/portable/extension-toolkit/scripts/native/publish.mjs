// カタログ・台帳・ルートの README にまたがる操作。どれも計画だけを返す。
import { mkdirSync, mkdtempSync, realpathSync, rmSync, writeFileSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { dirname, join } from 'node:path'
import { catalogEntry, catalogText, dependents, dropEntry, hasSupport, hostOf, legacySource, loadCatalog, newCatalog, putEntry, removeRow, sourceOfEntry, supportBlock, syncRow, syncSupport } from './catalog.mjs'
import { adapterOf, catalogs, coreOf, decode, gitBlobs, gitTree, importOf, isDirectory, ledgerOf, listDigest, listFiles, outputOf, parse, parseVersion, read, readBytes, sourceOf, targetTitles, targets, tryGit } from './files.mjs'
import { appendEvent, foldLedger, frozenDigest, ledgerText, readLedger } from './ledger.mjs'
import { line, Plan, placeOutputs, requireSource, selectTargets, templateRoot } from './operations.mjs'
import { Report } from './reasons.mjs'
import { build, sourceNames, validatePlugin } from './validate.mjs'

const readme = 'README.md'
const now = args => args.at ?? new Date().toISOString().replace(/\.\d+Z$/, 'Z')
const failed = report => report.lines().filter(text => text.startsWith('不合格')).slice(0, 12).join('\n')

function requireBuilt(root, name, shared) {
  const report = new Report()
  const built = build(root, name, report, { shared })
  if (!built || report.failed) throw Error(`正本に誤りがある:\n${failed(report)}`)
  return built
}

// 計画した正本から、配布物を組み立てる。置いてある正本には触れず、写しの上で行う。
export function buildPlanned(root, name, plan, shared) {
  const copy = realpathSync.native(mkdtempSync(join(tmpdir(), 'build-')))
  try {
    const files = new Map()
    const place = (from, directory) => { for (const { path } of listFiles(from.root, `${from.directory}`)) files.set(`${directory}/${path}`, readBytes(from.root, `${from.directory}/${path}`)) }
    place({ root, directory: sourceOf(name) }, sourceOf(name))
    for (const target of targets) if (isDirectory(root, adapterOf(target, name))) place({ root, directory: adapterOf(target, name) }, adapterOf(target, name))
    place(shared ?? { root, directory: 'sources/_shared' }, 'sources/_shared')
    for (const { path, after } of plan.list) {
      if (after === null) files.delete(path)
      else files.set(path, after)
    }
    for (const [path, data] of files) {
      if (!/^(sources|client-adapters)\//.test(path)) continue
      mkdirSync(dirname(join(copy, path)), { recursive: true })
      writeFileSync(join(copy, path), data)
    }
    return requireBuilt(copy, name)
  } finally { rmSync(copy, { recursive: true, force: true }) }
}

function updateReadme(plan, root, change) {
  const text = plan.current(readme) ? decode(plan.current(readme)) : '# Plugins\n'
  plan.write(readme, change(text), { update: true })
}

// 新しい配布物を案内するプラグインだけを表に入れる。取り込んだだけのものは、まだ旧構成を配っている。
// catalogOf と stateOf は、書く前の計画の内容を渡すためのもの。省けば、置いてある内容を見る。
export function supportText(root, shared, { catalogOf = target => { try { return loadCatalog(root, target)?.data } catch { return null } }, stateOf = name => foldLedger(readLedger(root, name)) } = {}) {
  const items = []
  for (const name of sourceNames(root)) {
    const listed = Object.fromEntries(Object.keys(catalogs).map(target => [target, (catalogOf(target)?.plugins ?? []).some(entry => entry.name === name && sourceOfEntry(target, entry) === `./${outputOf(target, name)}`)]))
    const state = stateOf(name)
    if (!Object.values(listed).some(Boolean) && state.state !== 'switched' && isDirectory(root, `plugins/${name}`)) continue
    const built = build(root, name, new Report(), { shared })
    if (built) items.push({ model: built.model, outputs: built.outputs, state, listed })
  }
  return items.length ? supportBlock(items) : null
}

function refreshSupport(plan, root, shared, states = {}) {
  const block = supportText(root, shared, {
    catalogOf: target => plan.current(catalogs[target]) ? parse(decode(plan.current(catalogs[target])), catalogs[target]) : null,
    stateOf: name => states[name] ?? foldLedger(readLedger(root, name))
  })
  if (block || hasSupport(plan.current(readme)?.toString('utf8') ?? '')) updateReadme(plan, root, text => syncSupport(text, block))
}

const claudeDependencies = (root, data) => name => {
  const entry = data.plugins.find(item => item.name === name)
  const folder = typeof entry?.source === 'string' ? entry.source.slice(2) : null
  const text = folder && isDirectory(root, folder) ? read(root, `${folder}/.claude-plugin/plugin.json`) : null
  return text ? parse(text, folder).dependencies ?? [] : []
}

function putCatalog(plan, root, target, model, { marketplace } = {}) {
  const adapter = model.adapters[target]
  if (!adapter?.settings.catalog) throw Error(`${targetTitles[target]}は、このプラグインの掲載先に無い`)
  const catalog = plan.current(catalogs[target]) ? { data: parse(decode(plan.current(catalogs[target])), catalogs[target]) } : null
  const { id } = adapter.settings.catalog
  // --marketplace は、名前の先頭（example → example-claude-plugins）か、カタログの名前そのもの。
  if (marketplace !== undefined && ![marketplace, `${marketplace}-${hostOf[target] ?? target}-plugins`].includes(id)) throw Error(`--marketplace ${marketplace} が、adapter.json の掲載先 ${id} と違う`)
  if (!catalog && marketplace === undefined && target !== 'copilot') throw Error(`カタログが無い: ${catalogs[target]}。--marketplace を指定すると、新しく作る`)
  const data = catalog?.data ?? newCatalog(target, id, model.manifest.author?.name ?? id)
  if (data.name !== id) throw Error(`カタログの名前 ${data.name} が、adapter.json の ${id} と違う`)
  const existing = data.plugins.find(entry => entry.name === model.name)
  plan.write(catalogs[target], catalogText(putEntry(data, catalogEntry(target, model, existing))), { update: true })
  if (target !== 'copilot') updateReadme(plan, root, text => syncRow(text, target, data.name, { name: model.name, version: model.manifest.version, description: line(adapter.settings.display?.description ?? model.manifest.description, 'description') }))
}

export function register(root, args, { shared } = {}) {
  const { name } = args
  requireSource(root, name)
  const chosen = selectTargets(args)
  if (chosen.includes('portable')) throw Error('標準版は、どのカタログにも載せない')
  const state = foldLedger(readLedger(root, name))
  if (isDirectory(root, `plugins/${name}`) && chosen.some(target => target !== 'copilot')) throw Error('旧構成が残っている。既存のカタログの参照先を変えるのは switch')
  const { model } = requireBuilt(root, name, shared)
  const plan = new Plan(root)
  for (const target of chosen) putCatalog(plan, root, target, model, args)
  refreshSupport(plan, root, shared, { [name]: state })
  if (chosen.some(target => target !== 'copilot') && state.state !== 'old') plan.notes.push('既存の 2 ホストへの掲載には、必須機能の実測合格が要る。台帳に無ければ、検査は不合格になる')
  return plan
}

export function syncReadme(root, args, { shared } = {}) {
  const { name } = args
  requireSource(root, name)
  const { model } = requireBuilt(root, name, shared)
  const plan = new Plan(root)
  for (const target of selectTargets(args)) {
    if (target === 'portable' || target === 'copilot') continue
    const catalog = loadCatalog(root, target)
    const entry = catalog?.data.plugins.find(item => item.name === name)
    if (!entry) throw Error(`掲載していない: ${target} の ${name}`)
    // 切り替える前は、旧構成を配っている。README には、配っているほうの版を書く。
    const old = `plugins/${name}/.${hostOf[target]}-plugin/plugin.json`
    const version = sourceOfEntry(target, entry) === legacySource(name) ? parse(read(root, old), old).version : model.manifest.version
    updateReadme(plan, root, text => syncRow(text, target, catalog.data.name, { name, version, description: line(args.description ?? model.adapters[target].settings.display?.description ?? model.manifest.description, 'description'), replaceDescription: args.description !== undefined }))
  }
  refreshSupport(plan, root, shared)
  return plan
}

function dropCatalog(plan, root, target, name) {
  const catalog = loadCatalog(root, target)
  if (!catalog?.data.plugins.some(entry => entry.name === name)) throw Error(`掲載していない: ${target} の ${name}`)
  if (target === 'claude-code') {
    const users = dependents(catalog.data, name, claudeDependencies(root, catalog.data))
    if (users.length) throw Error(`依存するプラグインが掲載されている: ${users.join('、')}`)
  }
  plan.write(catalogs[target], catalogText(dropEntry(catalog.data, name)), { update: true })
  if (target !== 'copilot' && plan.current(readme)) updateReadme(plan, root, text => removeRow(text, target, catalog.data.name, name))
}

export function unregister(root, args, { shared } = {}) {
  const plan = new Plan(root)
  for (const target of selectTargets(args)) dropCatalog(plan, root, target, args.name)
  refreshSupport(plan, root, shared)
  return plan
}

// 1 つのプラグインの、既存 2 ホストのカタログを新しい配布物へ向け、旧構成を撤去する。
export function switchPlugin(root, args, { shared } = {}) {
  const { name } = args
  requireSource(root, name)
  const ledger = readLedger(root, name)
  const state = foldLedger(ledger)
  if (state.state !== 'imported') throw Error(`switch できるのは取り込み済みのプラグインだけ（今は ${state.state}）`)
  const now_ = frozenDigest(root, 'HEAD', name)
  if (now_?.digest !== state.frozen.digest) throw Error(`凍結した plugins/${name} が変わっている。import で取り込み直す`)
  const report = new Report()
  const result = validatePlugin(root, name, report, { shared, base: args.base })
  if (!result || report.failed) throw Error(`検査に合格していない:\n${failed(report)}`)
  const missing = report.items.filter(item => item.code === 'EVIDENCE_PENDING').map(item => item.detail)
  if (missing.length && !args.candidate) throw Error(`実測合格が台帳に無い: ${missing.join('、')}。候補として試すときだけ --candidate を付ける`)
  const { model } = result
  const plan = new Plan(root)
  const listed = []
  for (const target of ['claude-code', 'codex']) {
    const catalog = loadCatalog(root, target)
    if (!model.classes[target] || !catalog?.data.plugins.some(entry => entry.name === name)) continue
    putCatalog(plan, root, target, model)
    listed.push({ catalog: target, source: catalogEntry(target, model).source.path ?? catalogEntry(target, model).source })
  }
  if (!listed.length) throw Error(`どのカタログにも載っていない: ${name}`)
  for (const { path } of listFiles(root, `plugins/${name}`)) plan.remove(`plugins/${name}/${path}`)
  plan.remove(importOf(name))
  if (plan.current(readme)) {
    // 旧構成への説明のリンクを、Claude Code 版の同じ文書へ向け直す。
    const output = result.outputs.find(item => item.target === 'claude-code') ?? result.outputs[0]
    updateReadme(plan, root, text => text.replace(new RegExp(`\\]\\(plugins/${name}/([^)#]*)(#[^)]*)?\\)`, 'g'), (whole, path, anchor = '') => {
      const next = path.replace(/^references\/scripts\//, 'scripts/')
      if (!output.files.has(next)) plan.notes.push(`README のリンク先を決められない: plugins/${name}/${path}`)
      return output.files.has(next) ? `](distributions/${output.target}/${name}/${next}${anchor})` : whole
    }))
  }
  const event = { type: 'switched', at: now(args), version: model.manifest.version, catalogs: listed, removed: state.frozen, ...(args.candidate && { note: `候補としての切替。実測合格の無い組み合わせ: ${missing.join('、') || 'なし'}` }) }
  const next = appendEvent(ledger, name, event)
  plan.write(ledgerOf(name), ledgerText(next), { update: true })
  refreshSupport(plan, root, shared, { [name]: foldLedger(next) })
  plan.notes.push('skill-router など、カタログの参照先を読む道具が、新しい参照先に対応していることを確かめる')
  return plan
}

// 掲載を止める。removed はカタログから外す。replaced は、正常だったコミットの正本に新しい版を付けて差し替える。
export function withdraw(root, args, { shared } = {}) {
  const { name } = args
  requireSource(root, name)
  const reason = line(args.reason, 'reason', 500)
  const ledger = readLedger(root, name)
  if (!ledger) throw Error(`台帳が無い: ${ledgerOf(name)}`)
  const plan = new Plan(root)
  const listed = Object.keys(catalogs).filter(target => loadCatalog(root, target)?.data.plugins.some(entry => entry.name === name))
  const chosen = args.target || args.host ? selectTargets(args) : listed
  if (!chosen.length) throw Error(`どのカタログにも載っていない: ${name}`)
  let event
  if ((args.mode ?? 'remove') === 'remove') {
    for (const target of chosen) dropCatalog(plan, root, target, name)
    event = { type: 'withdrawn', at: now(args), mode: 'removed', catalogs: chosen, reason }
  } else if (args.mode === 'replace') {
    if (foldLedger(ledger).state === 'imported') throw Error('差し替えられるのは、新しい配布物を掲載しているプラグインだけ。取り込み済みのプラグインは、旧構成の側を直して版を上げる')
    if (chosen.length !== listed.length) throw Error('差し替えは、載っている全てのカタログで同時に行う')
    const commit = tryGit(root, 'rev-parse', '--verify', '--quiet', `${args.from}^{commit}`)
    if (!commit) throw Error('--from で、正常だったコミットを指定する')
    parseVersion(args.version)
    const manifest = `${coreOf(name)}/plugin.json`
    const highest = [parse(read(root, manifest), manifest).version, ...ledger.events.map(item => item.version).filter(Boolean)].sort((a, b) => { const [x, y] = [parseVersion(a), parseVersion(b)]; const at = x.findIndex((part, i) => part !== y[i]); return at < 0 ? 0 : x[at] > y[at] ? -1 : 1 })[0]
    const [next, top] = [parseVersion(args.version), parseVersion(highest)]
    const at = next.findIndex((part, i) => part !== top[i])
    if (at < 0 || next[at] < top[at]) throw Error(`版は、使ったことのある ${highest} より上にする`)
    const folders = [sourceOf(name), ...targets.map(target => adapterOf(target, name)), ...(args['with-shared'] ? ['sources/_shared'] : [])]
    for (const folder of folders) {
      const tree = gitTree(root, commit, folder)
      const blobs = gitBlobs(root, tree.map(entry => entry.oid))
      if (!tree.length && folder === sourceOf(name)) throw Error(`${args.from} に ${folder} が無い`)
      const kept = new Set(tree.map(entry => entry.path))
      if (isDirectory(root, folder)) for (const { path } of listFiles(root, folder)) if (!kept.has(path)) plan.remove(`${folder}/${path}`)
      for (const entry of tree) plan.write(`${folder}/${entry.path}`, blobs.get(entry.oid), { update: true })
    }
    plan.edit(manifest, data => ({ ...data, version: args.version }))
    const built = buildPlanned(root, name, plan, args['with-shared'] ? undefined : shared)
    for (const { path, after } of placeOutputs(root, name, built).list) after === null ? plan.remove(path) : plan.write(path, after, { update: true })
    for (const target of chosen) putCatalog(plan, root, target, built.model)
    event = { type: 'withdrawn', at: now(args), mode: 'replaced', catalogs: chosen, reason, version: args.version, restored: commit }
    plan.notes.push('生成器が原因の不具合なら、生成器の正本も戻してから、もう一度 build する')
  } else throw Error('--mode は remove か replace')
  const next = appendEvent(ledger, name, event)
  plan.write(ledgerOf(name), ledgerText(next), { update: true })
  if (plan.current(readme)) refreshSupport(plan, root, shared, { [name]: foldLedger(next) })
  return plan
}

export function generatorDigest() {
  return listDigest(new Map(listFiles(templateRoot, 'scripts/native').map(({ path }) => [path, readBytes(templateRoot, `scripts/native/${path}`)])))
}

// 台帳へ 1 件足す。release と、validate から集める pending は、内容をここで求める。
export function record(root, args, input, { shared } = {}) {
  const { name, type } = args
  requireSource(root, name)
  const ledger = readLedger(root, name)
  if (!ledger && !['created', 'release', 'test', 'pending'].includes(type)) throw Error(`台帳が無い: ${ledgerOf(name)}`)
  let body = input ?? {}
  if (type === 'release') {
    const { model, outputs } = requireBuilt(root, name, shared)
    body = {
      version: model.manifest.version, generator: { digest: generatorDigest(), node: process.versions.node },
      outputs: Object.fromEntries(outputs.map(({ target, tree, digest, files, bytes }) => [target, { tree, digest, files: files.size, bytes }])), ...body
    }
  }
  if (type === 'pending' && args['from-validate']) {
    const report = new Report()
    validatePlugin(root, name, report, { shared, base: args.base })
    const items = report.items.filter(item => item.code === 'SCOPE_UNDECLARED').map(item => item.detail)
    if (!items.length) return new Plan(root)
    body = { reason: line(args.reason, 'reason', 1000), items, ...body }
  }
  if (type === 'test' && !body.trees) {
    const { model, outputs } = requireBuilt(root, name, shared)
    body = { version: model.manifest.version, trees: Object.fromEntries(outputs.map(({ target, tree }) => [target, tree])), ...body }
  }
  if (['imported', 'switched', 'withdrawn'].includes(type)) throw Error(`${type} は、その操作が書く。record では足せない`)
  const plan = new Plan(root)
  const { seq: _, ...rest } = body
  plan.write(ledgerOf(name), ledgerText(appendEvent(ledger, name, { type, at: now(args), ...rest })), { update: true })
  return plan
}

