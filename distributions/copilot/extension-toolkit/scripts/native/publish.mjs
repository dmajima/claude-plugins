// カタログ・台帳・ルートの README にまたがる操作。どれも計画だけを返す。
import { execFileSync } from 'node:child_process'
import { mkdirSync, mkdtempSync, realpathSync, rmSync, writeFileSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { dirname, join } from 'node:path'
import { catalogEntry, catalogText, dependents, dropEntry, hasSupport, hostOf, legacySource, listsOutput, loadCatalog, newCatalog, putEntry, removeRow, sourceOfEntry, supportBlock, syncRow, syncSupport } from './catalog.mjs'
import { adapterOf, catalogs, commitOf, coreOf, decode, exists, gitBlobs, gitTree, importOf, isDirectory, ledgerOf, listDigest, listFiles, mapOf, outputOf, parse, parseVersion, read, readBytes, sourceOf, targetTitles, targets, treeSha, tryGit, uncommitted } from './files.mjs'
import { appendEvent, correctable, foldLedger, frozenDigest, ledgerText, readLedger, treesOf } from './ledger.mjs'
import { line, Plan, placeOutputs, requireSource, selectTargets, templateRoot } from './operations.mjs'
import { Report } from './reasons.mjs'
import { findPersonal, findSecrets } from './secrets.mjs'
import { filesAt } from './exposure.mjs'
import { build, evidenceGaps, listedAt, publicCommit, resolveBase, sourceNames, validatePlugin } from './validate.mjs'

const readme = 'README.md'
const toolkitName = 'extension-toolkit'
const now = args => args.at ?? new Date().toISOString().replace(/\.\d+Z$/, 'Z')
const failed = report => report.lines().filter(text => /^(?:不合格|未検査)/.test(text)).slice(0, 12).join('\n')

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
    return plan.list.some(({ path }) => path.startsWith(`${generatorOf}/`)) ? buildByPlanned(copy, name) : requireBuilt(copy, name)
  } finally { rmSync(copy, { recursive: true, force: true }) }
}

// 生成器そのものを戻すときは、戻した生成器で作る。動いている生成器で作ると、直後に、置いた配布物と正本が合わなくなる。
const generatorOf = `${coreOf(toolkitName)}/scripts/native`
function buildByPlanned(copy, name) {
  try { execFileSync(process.execPath, [join(copy, generatorOf, 'scaffold.mjs'), 'build', '--apply', '--name', name, '--root', copy], { cwd: copy, windowsHide: true, timeout: 120000, stdio: ['ignore', 'pipe', 'pipe'] }) } catch (error) {
    const said = [error.stderr, error.stdout].map(text => text?.toString('utf8').trim()).filter(Boolean).join('\n')
    throw Error(`戻した生成器で、配布物を作れない:\n${said.split('\n').slice(0, 12).join('\n') || error.code}`)
  }
  const { model } = requireBuilt(copy, name)
  const outputs = Object.keys(model.classes).filter(target => isDirectory(copy, outputOf(target, name))).map(target => {
    const files = new Map(listFiles(copy, outputOf(target, name)).map(({ path }) => [path, readBytes(copy, `${outputOf(target, name)}/${path}`)]))
    return { target, files, tree: treeSha(files), digest: listDigest(files), bytes: [...files.values()].reduce((sum, data) => sum + data.length, 0) }
  })
  return { model, outputs, map: parse(read(copy, mapOf(name)), mapOf(name)) }
}

// 消すか上書きする場所に、コミットしていない内容があれば止まる。控えは成功すると消えるので、後から戻せない。
function requireCommitted(root, places, operation, advice) {
  const found = uncommitted(root, places, { ignored: true })
  if (found === null) throw Error(`Git で管理していない場所では、${operation} を使えない。消す内容を戻せないため`)
  if (found.length) throw Object.assign(Error(`コミットしていない内容があるので、止めた。${advice}:\n${found.slice(0, 10).map(path => `- ${path}`).join('\n')}${found.length > 10 ? `\n…ほか ${found.length - 10} 件` : ''}`), { code: 'UNCOMMITTED' })
}

// 実測の期限は、記録する日以後。過ぎた期限では、後から行う約束にならない。
function requireDue(due, at) {
  if (typeof due === 'string' && due.slice(0, 10) < at.slice(0, 10)) throw Error(`実測の期限（due）${due} が、記録する日（${at.slice(0, 10)}）より前`)
}

function updateReadme(plan, root, change) {
  const text = plan.current(readme) ? decode(plan.current(readme)) : '# Plugins\n'
  plan.write(readme, change(text), { update: true })
}

// 新しい配布物を掲載しているか、掲載したことのあるプラグインだけを表に入れる。作ったばかりのものと、取り込んだだけのものは、まだ配っていない。
// catalogOf・stateOf・builtOf は、書く前の計画の内容を渡すためのもの。省けば、置いてある内容を見る。
export function supportText(root, shared, { catalogOf = target => { try { return loadCatalog(root, target)?.data } catch { return null } }, stateOf = name => foldLedger(readLedger(root, name)), builtOf = () => null } = {}) {
  const items = []
  for (const name of sourceNames(root)) {
    const listed = Object.fromEntries(Object.keys(catalogs).map(target => [target, (catalogOf(target)?.plugins ?? []).some(entry => entry.name === name && sourceOfEntry(target, entry) === `./${outputOf(target, name)}`)]))
    const state = stateOf(name)
    if (!Object.values(listed).some(Boolean) && !Object.keys(state.listings).length) continue
    const built = builtOf(name) ?? build(root, name, new Report(), { shared })
    if (built) items.push({ model: built.model, outputs: built.outputs, state, listed })
  }
  return items.length ? supportBlock(items) : null
}

// states と builds は、この操作で変わるプラグインの、変えた後の状態と組み立て結果。
function refreshSupport(plan, root, shared, states = {}, builds = {}) {
  const block = supportText(root, shared, {
    catalogOf: target => plan.current(catalogs[target]) ? parse(decode(plan.current(catalogs[target])), catalogs[target]) : null,
    stateOf: name => states[name] ?? foldLedger(readLedger(root, name)), builtOf: name => builds[name] ?? null
  })
  if (block || hasSupport(plan.current(readme)?.toString('utf8') ?? '')) updateReadme(plan, root, text => syncSupport(text, block))
}

// 掲載中のプラグインが依存するもの。新構成は targets.json、旧構成は Claude Code の manifest に宣言がある。
const dependenciesIn = (root, target, data) => name => {
  const entry = data.plugins.find(item => item.name === name)
  const path = sourceOfEntry(target, entry) === legacySource(name) ? `plugins/${name}/.claude-plugin/plugin.json` : `${sourceOf(name)}/targets.json`
  const text = exists(root, path) ? read(root, path) : null
  return text ? parse(text, path).dependencies ?? [] : []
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

// カタログに対する操作の配布先。
function selectListed(args) {
  const chosen = selectTargets(args)
  if (chosen.includes('portable')) throw Error('標準版は、どのカタログにも載せない')
  return chosen
}

export function register(root, args, { shared } = {}) {
  const { name } = args
  requireSource(root, name)
  const chosen = selectListed(args)
  const state = foldLedger(readLedger(root, name))
  if (isDirectory(root, `plugins/${name}`) && chosen.some(target => target !== 'copilot')) throw Error('旧構成が残っている。既存のカタログの参照先を変えるのは switch')
  const { model, outputs } = requireBuilt(root, name, shared)
  for (const { target, tree } of outputs) if (chosen.includes(target) && state.listings[target]?.status === 'withdrawn' && state.listings[target].tree === tree) throw Error(`${target} は、同じ内容を取り下げている。直して、新しい版にしてから載せる`)
  const plan = new Plan(root)
  for (const target of chosen) putCatalog(plan, root, target, model, args)
  refreshSupport(plan, root, shared, { [name]: state })
  if (chosen.some(target => target !== 'copilot') && state.state !== 'old') plan.notes.push('既存の 2 ホストへの掲載には、必須機能の実測合格が要る。台帳に無ければ、検査は不合格になる')
  if (chosen.includes('copilot') && state.state !== 'old') plan.notes.push('実測の前の Copilot CLI 版は、全ての機能の影響（impact）と代わりの手順（alternative）を、承認待ち（record --type pending）に書いてから載せる')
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
  const users = dependents(catalog.data, name, dependenciesIn(root, target, catalog.data))
  if (users.length) throw Error(`依存するプラグインが、${target} のカタログに掲載されている: ${users.join('、')}`)
  plan.write(catalogs[target], catalogText(dropEntry(catalog.data, name)), { update: true })
  if (target !== 'copilot' && plan.current(readme)) updateReadme(plan, root, text => removeRow(text, target, catalog.data.name, name))
}

export function unregister(root, args, { shared } = {}) {
  const plan = new Plan(root)
  const { listings } = foldLedger(readLedger(root, args.name))
  const chosen = selectListed(args)
  const recorded = chosen.filter(target => listings[target]?.status === 'listed')
  if (recorded.length) throw Error(`台帳に掲載の記録がある（${recorded.join('・')}）。掲載を止めて台帳に書くのは withdraw`)
  for (const target of chosen) dropCatalog(plan, root, target, args.name)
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
  // main では旧構成の開発が続いている。取り込んだ後に進んでいれば、切り替えると、その変更が利用者に届かない。
  // 違っていても、main の最後の変更がこの枝に入っていれば、進んでいるのは枝のほうである。
  const branch = ['origin/main', 'main'].find(item => commitOf(root, item))
  const newest = branch && tryGit(root, 'rev-parse', '--verify', '--quiet', `${branch}:./plugins/${name}`)
  const included = () => { const last = tryGit(root, 'log', '-1', '--format=%H', branch, '--', `plugins/${name}`); return Boolean(last) && tryGit(root, 'merge-base', '--is-ancestor', last, 'HEAD') !== null }
  const behind = newest && newest !== state.source.tree && !included() ? `${branch} の plugins/${name} が、取り込んだときから変わっている。先に取り込み直す` : null
  if (behind && !args.candidate) throw Error(behind)
  const report = new Report()
  const result = validatePlugin(root, name, report, { shared, base: args.base })
  // 未検査があれば、合格ではない。戻せない操作なので、確かめられるまで進めない。
  if (!result || report.exitCode !== 0) throw Error(`検査に合格していない:\n${failed(report)}`)
  const missing = report.items.filter(item => item.code === 'EVIDENCE_PENDING').map(item => item.detail)
  if (missing.length && !args.candidate) throw Error(`実測合格が台帳に無い: ${missing.join('、')}。候補として試すときだけ --candidate を付ける`)
  // 凍結した旧構成にコミットすると、取り込んだときと違う内容になるので、移すことだけを案内する。
  requireCommitted(root, [`plugins/${name}`], 'switch', '別の場所へ移してから、やり直す。旧構成に入れる内容なら、取り込み元の枝で直して、取り込み直す')
  const { model } = result
  const plan = new Plan(root)
  const listed = []
  for (const target of ['claude-code', 'codex']) {
    // 取り下げていたものは、直した内容で載せ直す。
    const placed = loadCatalog(root, target)?.data.plugins.some(entry => entry.name === name)
    if (!placed && state.listings[target]?.status !== 'withdrawn') continue
    if (!model.classes[target]) {
      if (placed) throw Error(`${target} のカタログに載っているのに、targets.json に ${target} が無い。先に withdraw --target ${target} で取り下げる`)
      continue
    }
    putCatalog(plan, root, target, model)
    listed.push({ catalog: target, source: catalogEntry(target, model).source.path ?? catalogEntry(target, model).source })
  }
  if (!listed.length) throw Error(`どのカタログにも載っていない: ${name}`)
  if (loadCatalog(root, 'copilot')?.data.plugins.some(entry => entry.name === name) && !model.classes.copilot) throw Error('copilot のカタログに載っているのに、targets.json に copilot が無い。先に withdraw --target copilot で取り下げる')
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
  const event = { type: 'switched', at: now(args), version: model.manifest.version, trees: treesOf(result.outputs), catalogs: listed, removed: state.frozen, ...(args.candidate && { note: `候補としての切替。実測合格の無い組み合わせ: ${missing.join('、') || 'なし'}` }) }
  const next = appendEvent(ledger, name, event)
  plan.write(ledgerOf(name), ledgerText(next), { update: true })
  refreshSupport(plan, root, shared, { [name]: foldLedger(next) })
  if (behind) plan.notes.push(`${behind}（候補として続ける）`)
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
  const chosen = args.target || args.host ? selectListed(args) : listed
  if (!chosen.length) throw Error(`どのカタログにも載っていない: ${name}`)
  let event, replaced
  const extra = []
  if ((args.mode ?? 'remove') === 'remove') {
    for (const target of chosen) dropCatalog(plan, root, target, name)
    // 外した内容を残しておき、同じものを載せ直したときに見つける。
    const trees = Object.fromEntries(chosen.filter(target => isDirectory(root, outputOf(target, name)) && listsOutput(root, target, name)).map(target => [target, placedTree(root, target, name)]))
    event = { type: 'withdrawn', at: now(args), mode: 'removed', catalogs: chosen, reason, ...(Object.keys(trees).length && { trees }) }
  } else if (args.mode === 'replace') {
    if (foldLedger(ledger).state === 'imported') throw Error('差し替えられるのは、新しい配布物を掲載しているプラグインだけ。取り込み済みのプラグインは、旧構成の側を直して版を上げる')
    if (chosen.length !== listed.length) throw Error('差し替えは、載っている全てのカタログで同時に行う')
    const commit = commitOf(root, args.from)
    if (!commit) throw Error('--from で、正常だったコミットを指定する')
    parseVersion(args.version)
    // 戻した内容は、版が変わるので tree SHA も変わり、記録済みの実測には結び付かない。期限を決めて、後から実測する（設計書 11.4 節）。
    if (!args.due) throw Error('--due で、差し替えた後に行う実測の期限（yyyy-MM-dd）を指定する')
    requireDue(args.due, now(args))
    const manifest = `${coreOf(name)}/plugin.json`
    const highest = [parse(read(root, manifest), manifest).version, ...ledger.events.map(item => item.version).filter(Boolean)].sort((a, b) => { const [x, y] = [parseVersion(a), parseVersion(b)]; const at = x.findIndex((part, i) => part !== y[i]); return at < 0 ? 0 : x[at] > y[at] ? -1 : 1 })[0]
    const [next, top] = [parseVersion(args.version), parseVersion(highest)]
    const at = next.findIndex((part, i) => part !== top[i])
    if (at < 0 || next[at] < top[at]) throw Error(`版は、使ったことのある ${highest} より上にする`)
    const folders = [sourceOf(name), ...targets.map(target => adapterOf(target, name)), ...(args['with-shared'] ? ['sources/_shared'] : [])]
    requireCommitted(root, [...folders, ...targets.map(target => outputOf(target, name))], 'withdraw --mode replace', 'コミットするか、別の場所へ移してから、やり直す')
    for (const folder of folders) {
      const tree = gitTree(root, commit, folder)
      const blobs = gitBlobs(root, tree.map(entry => entry.oid))
      if (!tree.length && folder === sourceOf(name)) throw Error(`${args.from} に ${folder} が無い`)
      const kept = new Set(tree.map(entry => entry.path))
      if (isDirectory(root, folder)) for (const { path } of listFiles(root, folder)) if (!kept.has(path)) plan.remove(`${folder}/${path}`)
      for (const entry of tree) plan.write(`${folder}/${entry.path}`, blobs.get(entry.oid), { update: true })
    }
    // 戻し先は、実測合格の記録がある内容に限る。配布物は、戻した正本と、今の共有の正本・生成器から作り直すので、そのときの版の番号で
    // 組み立てて、戻し先のコミットにある配布物と同じになるかを確かめる。同じにならなければ、実測した内容ではない。
    const again = buildPlanned(root, name, plan, args['with-shared'] ? undefined : shared)
    const basis = {}, unlike = {}
    for (const { target, tree, files } of again.outputs) {
      const then = tryGit(root, 'rev-parse', '--verify', '--quiet', `${commit}:./${outputOf(target, name)}`)
      if (then === tree) basis[target] = then
      else if (then) {
        const old = filesAt(root, commit, outputOf(target, name))
        unlike[target] = [...new Set([...old.keys(), ...files.keys()])].filter(path => !(old.get(path) && files.get(path)?.equals(old.get(path)))).sort()
      }
    }
    plan.edit(manifest, data => ({ ...data, version: args.version }))
    const built = buildPlanned(root, name, plan, args['with-shared'] ? undefined : shared)
    replaced = { [name]: built }
    // 実測した内容と違うものへ急いで替えるのは例外なので、理由と期限を別の記録に残す。
    const untested = chosen.filter(target => target !== 'copilot' && (!basis[target] || evidenceGaps(built.model, target, basis[target], foldLedger(ledger)).length))
    const why = untested.map(target => unlike[target] ? `${target}（作り直すと、${args.from} の配布物と違う: ${unlike[target].slice(0, 3).join('、')}${unlike[target].length > 3 ? ` ほか ${unlike[target].length - 3} 件` : ''}）` : target).join('・')
    if (untested.length && !args.exception) throw Error(`${args.from} の内容に、実測合格の記録がそろっていない（${why}）。記録のあるコミットを選ぶ。共有の正本だけが違うなら --with-shared を付ける。無い内容へ急いで替えるなら、例外として --exception を付ける`)
    if (untested.length) extra.push({ type: 'exception', at: now(args), reason, version: args.version, due: args.due, trees: treesOf(built.outputs), followUp: line(`実測合格の記録の無い内容への差し替え: ${why}`, 'followUp', 1000) })
    for (const { path, after } of placeOutputs(root, name, built).list) after === null ? plan.remove(path) : plan.write(path, after, { update: true })
    for (const target of chosen) putCatalog(plan, root, target, built.model)
    event = { type: 'withdrawn', at: now(args), mode: 'replaced', catalogs: chosen, reason, version: args.version, restored: commit, trees: treesOf(built.outputs), ...(Object.keys(basis).length && { basis }), due: args.due }
    const place = publicCommit(root, resolveBase(root, args.base))
    if (place && !chosen.some(target => listedAt(root, place, target, name))) plan.notes.push('公開の枝のカタログに載っていないので、実測を後に回せない。検査は EVIDENCE_REQUIRED になる。まだ届いていないものは、直して測り直す')
    const others = sourceNames(root).filter(other => other !== name)
    if (name === toolkitName && others.length) plan.notes.push(`生成器の正本も戻る。ほかのプラグインの配布物も変わり得るので、適用の後に plan --all で確かめる。変わるものは版を上げて build し、掲載しているものは期限つきの例外を記録する（${others.join('・')}）`)
    else plan.notes.push('生成器が原因の不具合なら、extension-toolkit の正本も戻してから、もう一度 build する')
    const users = args['with-shared'] ? others.filter(other => (parse(read(root, `${sourceOf(other)}/targets.json`), 'targets.json').shared ?? []).length) : []
    if (users.length) plan.notes.push(`共有の正本も戻る。使っているプラグインは、配布物が変わるので、版を上げて build し、掲載しているものは期限つきの例外を記録する: ${users.join('・')}`)
  } else throw Error('--mode は remove か replace')
  const next = [event, ...extra].reduce((known, item) => appendEvent(known, name, item), ledger)
  plan.write(ledgerOf(name), ledgerText(next), { update: true })
  if (plan.current(readme)) refreshSupport(plan, root, shared, { [name]: foldLedger(next) }, replaced)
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
  const reserved = ['seq', 'type', 'at'].filter(key => Object.hasOwn(input ?? {}, key))
  if (reserved.length) throw Error(`入力に書けない項目: ${reserved.join('・')}。種類は --type、時刻は --at で指定する`)
  const notes = []
  if (!ledger && !['created', 'release', 'test', 'pending'].includes(type)) throw Error(`台帳が無い: ${ledgerOf(name)}`)
  let body = input ?? {}
  if (type === 'release') {
    const { model, outputs } = requireBuilt(root, name, shared)
    // 正本のコミットは、作業中の変更が無いときだけ書ける。
    const places = [sourceOf(name), ...targets.map(target => adapterOf(target, name)), ...(shared ? [] : ['sources/_shared'])]
    const clean = uncommitted(root, places, { ignored: false })
    const head = clean && !clean.length && !tryGit(root, 'ls-files', '--others', '--exclude-standard', '--', ...places) ? commitOf(root, 'HEAD') : null
    if (clean !== null && !head) notes.push('正本に、コミットしていない変更があるので、正本のコミット（sourceCommit）を書いていない')
    body = {
      version: model.manifest.version, ...(head && { sourceCommit: head }), generator: { digest: generatorDigest(), node: process.versions.node },
      ...(model.selection.dependencies.length && { dependencies: model.selection.dependencies }),
      outputs: Object.fromEntries(outputs.map(({ target, tree, digest, files, bytes }) => [target, { tree, digest, files: files.size, bytes }])), ...body
    }
  }
  if (type === 'pending' && args['from-validate']) {
    const report = new Report()
    validatePlugin(root, name, report, { shared, base: args.base })
    if (report.items.some(item => ['BASE_UNAVAILABLE', 'SCOPE_UNCHECKED'].includes(item.code))) throw Error('比較の基準を読めないので、増えた公開範囲を求められない。公開の枝が無ければ、--base で、公開中の状態のコミットを指定する')
    const items = report.items.filter(item => item.code === 'SCOPE_UNDECLARED').map(item => item.detail)
    if (!items.length) return new Plan(root)
    body = { reason: line(args.reason, 'reason', 1000), items, ...body }
  }
  if (type === 'test' || (type === 'exception' && body.version !== undefined && !body.trees)) body = bindTrees(root, name, type, body, shared, notes)
  // 凍結した旧構成を直した例外には、新しい要約値を添える（設計書 11.4 節）。例外と決めた人が、--with-frozen で明示する。
  if (type === 'exception' && body.frozen === undefined) {
    const frozen = isDirectory(root, `plugins/${name}`) ? frozenDigest(root, 'HEAD', name) : null
    if (args['with-frozen'] && !frozen) throw Error(`凍結した旧構成が無い: plugins/${name}`)
    if (args['with-frozen']) {
      body = { ...body, frozen }
      notes.push(`コミット済みの plugins/${name}（${frozen.files} 件）の要約値を添えた`)
    } else if (frozen && foldLedger(ledger).frozen && frozen.digest !== foldLedger(ledger).frozen.digest) notes.push(`凍結した plugins/${name} が変わっている。安全上の修正として認めるなら、コミットしてから --with-frozen を付ける`)
  }
  if (['imported', 'switched', 'withdrawn'].includes(type)) throw Error(`${type} は、その操作が書く。record では足せない`)
  checkTargets(type, body, ledger)
  requireDue(body.due, now(args))
  // 台帳は公開される。検査で見つかる前に、書かずに止める。
  const text = JSON.stringify(body)
  const kinds = [...new Set([...findSecrets(text), ...findPersonal(text)].map(({ rule }) => rule))]
  if (kinds.length) throw Error(`入力に、秘密値か個人の値の形をした文字列がある（${kinds.join('・')}）。台帳は公開されるので、書いていない`)
  const plan = new Plan(root)
  const next = appendEvent(ledger, name, { type, at: now(args), ...body })
  // 例外の対象は、凍結した旧構成と、掲載中の配布物だけ（設計書 11.4 節）。掲載中かどうかは、台帳の記録でなく、公開の枝のカタログで決める。
  if (type === 'exception' && body.version !== undefined) {
    const place = publicCommit(root, resolveBase(root, args.base))
    if (!place) throw Error('公開の枝が無いので、掲載中かを確かめられない。--base で、公開中の状態のコミットを指定する')
    if (!Object.keys(catalogs).some(target => body.trees[target] && listedAt(root, place, target, name))) throw Error('例外で実測を後に回せるのは、掲載中の配布物だけ。公開の枝のカタログに、この配布物が載っていない。まだ掲載していないものは、実測してから載せる')
  }
  plan.notes.push(...notes)
  plan.write(ledgerOf(name), ledgerText(next), { update: true })
  return plan
}

// 番号で前の記録を指す種類は、指す先があり、種類が合うこと。
function checkTargets(type, body, ledger) {
  const kindOf = seq => ledger?.events.find(event => event.seq === seq)?.type
  if (type === 'approved') for (const seq of body.approves ?? []) if (kindOf(seq) !== 'pending') throw Error(`承認待ち（pending）の記録が無い番号: ${seq}`)
  if (type === 'correction' && !correctable.includes(kindOf(body.corrects))) throw Error(`訂正できる記録（${correctable.join('・')}）が無い番号: ${body.corrects}`)
}

const placedTree = (root, target, name) => treeSha(new Map(listFiles(root, outputOf(target, name)).map(({ path }) => [path, readBytes(root, `${outputOf(target, name)}/${path}`)])))

// 数えられない結果を受け付けない。配布先は trees にあり、機能は、今の配布物なら、その配布先（書いていなければ、どれか）で有効なこと。
function checkResults(model, results, trees, built) {
  for (const { target, feature } of results ?? []) {
    if (target !== undefined && trees[target] === undefined) throw Error(`trees に ${target} の tree SHA が無い`)
    const places = (target === undefined ? Object.keys(trees) : [target]).filter(item => trees[item] === built[item] && model.classes[item])
    if (feature !== undefined && places.length && !places.some(item => model.classes[item].enabled.includes(feature))) throw Error(`${places.join('・')} で有効にしていない機能: ${feature}`)
  }
}

// 試験の結果を、試した配布物の内容に結び付ける。実機の結果（段 c）は、試したときの tree SHA を入力に書く。
// 省けるのは、置いてある配布物そのものを調べた結果だけ。正本からの組み立てと違えば、何を試したのか分からないので止まる。
function bindTrees(root, name, type, body, shared, notes) {
  const { model, outputs } = requireBuilt(root, name, shared)
  const built = treesOf(outputs), version = model.manifest.version
  if (!body.trees) {
    if ((body.results ?? []).some(result => result.stage === 'c')) throw Error('実機の結果（段 c）には、試した配布物の版（version）と tree SHA（trees）を書く。試験の道具の出力か、試したときの validate の表示にある')
    const stale = outputs.filter(({ target, tree }) => !isDirectory(root, outputOf(target, name)) || placedTree(root, target, name) !== tree).map(({ target }) => target)
    if (stale.length) throw Error(`置いてある配布物が、正本と合わない（${stale.join('・')}）。build --apply で作り直してから記録する`)
    if (body.version !== undefined && body.version !== version) throw Error(`入力の版 ${body.version} は、今の版 ${version} と違う。別の版の結果なら、trees も書く`)
    checkResults(model, body.results, built, built)
    notes.push(...outputs.map(({ target, tree }) => `結び付けた配布物: ${target} ${version} tree ${tree}`))
    return { version, trees: built, ...body }
  }
  // 今の配布物の結果なら、機能の名前も確かめられる。前の版の結果は、その版の機能で書く。
  checkResults(model, body.results, body.trees, built)
  const same = Object.entries(body.trees).filter(([target, tree]) => built[target] === tree).map(([target]) => target)
  const other = Object.keys(body.trees).filter(target => !same.includes(target))
  if (body.version === undefined) throw Error('trees を書くときは、version も書く')
  if (same.length && body.version !== version) throw Error(`${same.join('・')} は今の版 ${version} の内容なのに、入力の版は ${body.version}`)
  if (other.length) notes.push(`今の配布物とは違う内容の結果として記録する（${other.join('・')}）。今の版の合格には数えない`)
  return body
}

