// 1 つのプラグインの検証。正本、組み立てた結果、置いてある配布物、台帳を、区分ごとに判定する。
import { readdirSync } from 'node:fs'
import { adapterOf, compareVersions, coreOf, decode, exists, gitText, importOf, inside, isDirectory, json, ledgerOf, listFiles, mapOf, outputOf, parse, read, readBytes, sharedRoot, sourceOf, tryGit, treeSha } from './files.mjs'
import { listsOutput } from './catalog.mjs'
import { buildMap, emitTarget } from './emit.mjs'
import { expansions, filesAt } from './exposure.mjs'
import { inspectOutput } from './inspect.mjs'
import { checkAppendOnly, foldLedger, frozenDigest, readLedger } from './ledger.mjs'
import { loadPlugin } from './model.mjs'
import { pluginCategories } from './reasons.mjs'
import { outputRules } from './rules.mjs'
import { checkSecrets } from './secrets.mjs'

// 比べる基準。--base が無ければ、公開の枝（origin/main、main）との分かれ目を使う。取れなければ null。
export function resolveBase(root, given) {
  if (given) return tryGit(root, 'rev-parse', '--verify', '--quiet', `${given}^{commit}`) || null
  for (const branch of ['origin/main', 'main']) {
    const found = tryGit(root, 'merge-base', 'HEAD', branch)
    if (found) return found
  }
  return null
}

// 正本から組み立て、結果そのものを検査する。
export function build(root, name, report, { shared } = {}) {
  const model = loadPlugin(root, name, report, { shared })
  if (!model) return null
  checkHostVersions(root, model, report)
  checkSecrets(root, [sourceOf(name), ...Object.values(model.adapters).map(adapter => adapter.directory), ledgerOf(name), importOf(name)], report)
  checkSecrets(shared?.root ?? root, model.selection.shared.map(item => `${shared?.directory ?? sharedRoot}/${item}`), report)
  const outputs = Object.keys(model.classes).filter(target => model.adapters[target]).map(target => {
    const output = emitTarget(model, target, report)
    inspectOutput(target, name, output.files, report, model)
    return output
  })
  return { model, outputs, map: buildMap(model, outputs) }
}

function indexModes(root, directory) {
  const modes = new Map()
  const text = tryGit(root, 'ls-files', '-s', '-z', '--', directory + '/')
  for (const line of text?.split('\0') ?? []) {
    const found = /^(\d+) [0-9a-f]+ \d\t([\s\S]+)$/.exec(line)
    if (found) modes.set(found[2], found[1])
  }
  return modes
}

// 置いてある配布物と、組み立てた結果を、パス・内容・mode で比べる。
export function compareOutputs(root, name, built, report) {
  for (const output of built.outputs) {
    const directory = outputOf(output.target, name)
    if (!isDirectory(root, directory)) {
      report.add('OUTPUT_ABSENT', directory)
      continue
    }
    const problems = []
    const placed = listFiles(root, directory, problems)
    for (const { path } of problems) report.add('PATH_LINK', `${directory}/${path}`)
    const modes = indexModes(root, directory)
    for (const { path, executable } of placed) {
      const where = `${directory}/${path}`
      const mode = modes.get(where)
      if (executable || (mode !== undefined && mode !== '100644')) report.add('OUTPUT_MODE', where, mode ?? '実行属性')
      if (!output.files.has(path)) report.add('OUTPUT_STALE', where)
      else if (!readBytes(root, where).equals(output.files.get(path))) report.add('OUTPUT_CHANGED', where)
    }
    const known = new Set(placed.map(item => item.path))
    for (const path of output.files.keys()) if (!known.has(path)) report.add('OUTPUT_MISSING', `${directory}/${path}`)
    // 組み立てた結果と違うなら、置いてあるものそのものの配置と形も判定する。違いだけでは、何が混ざったかが分からない。
    const actual = new Map(placed.map(({ path }) => [path, readBytes(root, `${directory}/${path}`)]))
    if (treeSha(actual) !== output.tree) inspectOutput(output.target, name, actual, report)
  }
  for (const target of Object.keys(outputRules)) if (!built.model.classes[target] && isDirectory(root, outputOf(target, name))) report.add('OUTPUT_STALE', outputOf(target, name), 'targets.json に無い配布先')
  const map = exists(root, mapOf(name)) ? decode(readBytes(root, mapOf(name))) : null
  if (map !== json(built.map)) report.add('MAP_CHANGED', mapOf(name), map === null ? '無い' : '')
}

// 配布物の内容が変わったら、版が上がっていること。番号を、違う内容で使い回さないこと。
function checkVersion(root, base, name, built, ledger, report) {
  const where = `${coreOf(name)}/plugin.json`
  const version = built.model.manifest.version
  const manifestAt = path => { const text = gitText(root, base, path); try { return text && JSON.parse(text.replace(/^\uFEFF/, '')).version } catch { return null } }
  const before = manifestAt(where)
  try {
    if (before) {
      const changed = built.outputs.filter(output => {
        const files = filesAt(root, base, outputOf(output.target, name))
        return files.size && treeSha(files) !== output.tree
      })
      if (changed.length && compareVersions(version, before) <= 0) report.add('VERSION_NOT_RAISED', where, `${before} から ${version}。${changed.map(output => output.target).join('・')} が変わった`)
    } else {
      // 旧構成から作り替えた最初の版は、旧構成の版より上にする。
      const old = manifestAt(`plugins/${name}/.claude-plugin/plugin.json`) ?? manifestAt(`plugins/${name}/.codex-plugin/plugin.json`)
      if (old && compareVersions(version, old) <= 0) report.add('VERSION_NOT_RAISED', where, `旧構成の ${old} から ${version}`)
    }
  } catch { /* 版の書式の誤りは、manifest の検査が報告する */ }
  // 台帳にある版と同じ番号なら、内容も同じでなければならない。まだ掲載していない版の記録は、その後の版で置き換わる。
  const state = foldLedger(ledger)
  for (const release of state.releases) {
    if (release.version !== version || !state.published.has(version)) continue
    for (const output of built.outputs) if (release.outputs[output.target] && release.outputs[output.target].tree !== output.tree) report.add('VERSION_REUSED', where, `${version} の ${output.target}`)
  }
}

// 増えた公開範囲が、この変更で足した承認待ちに全て書かれていること。
function checkScope(root, base, name, built, ledger, known, report) {
  const grown = expansions(root, base, name, built.outputs)
  const declared = new Set((ledger?.events ?? []).slice(known).filter(event => event.type === 'pending').flatMap(event => event.items))
  for (const item of grown) report.add(declared.has(item) ? 'SCOPE_GROWN' : 'SCOPE_UNDECLARED', ledgerOf(name), item)
  return grown
}

// 既存の 2 ホストの実測。対応と表記した OS とホストの面の全てで、同じ内容（tree SHA）の合格が要る。
// 任意の機能は、影響と代わりの手順を承認待ちに書いた制限付き承認でもよい。掲載していなければ、足りないことを知らせるだけにする。
function checkEvidence(root, name, built, ledger, state, report) {
  const where = ledgerOf(name)
  const agreed = new Set(state.pending.filter(event => event.impact && event.alternative).flatMap(event => event.items))
  for (const target of ['claude-code', 'codex']) {
    const output = built.outputs.find(item => item.target === target)
    const settings = built.model.adapters[target]?.settings
    if (!output || !settings) continue
    const live = ledger !== null && listsOutput(root, target, name) && !state.urgent.has(built.model.manifest.version)
    const places = (settings.os ?? []).flatMap(os => (settings.host?.surfaces?.length ? settings.host.surfaces : [undefined]).map(surface => ({ os, surface })))
    for (const id of built.model.classes[target].enabled) {
      // 同じ組み合わせを試し直したときは、後の結果を使う。
      const last = new Map()
      for (const result of state.results) {
        if (result.stage === 'c' && result.target === target && result.feature === id && result.trees[target] === output.tree) last.set(JSON.stringify([result.id, result.os, result.surface, result.route]), result)
      }
      const found = [...last.values()]
      const optional = !built.model.classes[target].required.includes(id)
      const accepted = optional && agreed.has(`${target}/${id}`) ? ['pass', 'limited'] : ['pass']
      const failures = found.filter(result => result.verdict === 'fail')
      const missing = places.filter(({ os, surface }) => !found.some(result => accepted.includes(result.verdict) && result.os === os && (surface === undefined || result.surface === surface)))
      if (failures.length) report.add('EVIDENCE_FAILED', where, `${target} の ${id}: ${failures.map(result => `${result.id} ${result.os ?? ''} ${result.surface ?? ''}`.trim()).join('、')}`)
      else if (missing.length) report.add(live ? 'EVIDENCE_REQUIRED' : 'EVIDENCE_PENDING', where, `${target} の ${id}: ${missing.map(({ os, surface }) => [os, surface].filter(Boolean).join('・')).join('、')}`)
    }
  }
}

function checkState(root, name, state, report) {
  const legacy = isDirectory(root, `plugins/${name}`)
  const where = ledgerOf(name)
  if (state.state === 'switched' && legacy) report.add('LEDGER_STATE', where, `切替済みなのに plugins/${name} が残っている`)
  if (state.state === 'imported') {
    if (!legacy) report.add('LEDGER_STATE', where, `取り込み済みなのに plugins/${name} が無い`)
    else {
      const now = frozenDigest(root, 'HEAD', name)
      if (now && now.digest !== state.frozen.digest) report.add('FROZEN_CHANGED', `plugins/${name}`)
      const dirty = tryGit(root, 'status', '--porcelain', '--untracked-files=no', '--', `plugins/${name}`)
      if (dirty) report.add('FROZEN_CHANGED', `plugins/${name}`, 'コミットしていない変更')
    }
  }
}

// base は「--base の値」。取得できなければ、版と公開範囲を未検査にする。
export function validatePlugin(root, name, report, { shared, base, sourceOnly = false } = {}) {
  const built = build(root, name, report, { shared })
  if (!built) for (const category of Object.keys(pluginCategories)) report.unexamined.add(category)
  if (!built || sourceOnly) return built && { ...built, base: null, state: null, grown: [] }
  checkSourceModes(root, built.model, report)
  compareOutputs(root, name, built, report)
  const ledger = readLedger(root, name, report)
  if (!ledger) report.add('LEDGER_MISSING', ledgerOf(name))
  const state = foldLedger(ledger)
  checkState(root, name, state, report)
  const commit = resolveBase(root, base)
  let grown = []
  if (!commit) {
    report.add('BASE_UNAVAILABLE', name, base ? `--base ${base}` : '')
    report.add('SCOPE_UNCHECKED', name)
    if (ledger) report.add('LEDGER_UNCHECKED', ledgerOf(name))
  } else {
    const known = checkAppendOnly(root, commit, name, ledger, report)
    checkVersion(root, commit, name, built, ledger, report)
    grown = checkScope(root, commit, name, built, ledger, known, report)
  }
  checkEvidence(root, name, built, ledger, state, report)
  return { ...built, base: commit, state, grown }
}

export const sourceNames = root => isDirectory(root, 'sources') ? readdirSync(inside(root, 'sources'), { withFileTypes: true })
  .filter(entry => entry.isDirectory() && !entry.name.startsWith('_') && exists(root, `sources/${entry.name}/targets.json`)).map(entry => entry.name).sort() : []

// 同じホストの最低対応版は、全てのプラグインで同じ値にする（設計書 5.5 節）。
function checkHostVersions(root, model, report) {
  for (const [target, adapter] of Object.entries(model.adapters)) {
    const version = adapter.settings?.host?.minimumVersion
    for (const other of sourceNames(root)) {
      const path = `${adapterOf(target, other)}/adapter.json`
      let known
      try { known = other === model.name || !exists(root, path) ? null : parse(read(root, path), path).host } catch { continue /* そのプラグインの検査が報告する */ }
      if (known && known.minimumVersion !== version) report.add('HOST_VERSION', `${adapter.directory}/adapter.json`, `${model.name} は ${version}、${other} は ${known.minimumVersion}`)
    }
  }
}

// 実行属性は、Git の索引の mode を正とする。正本に付いていると、配布物へ写したときの mode が端末で変わる。
function checkSourceModes(root, model, report) {
  const places = [sourceOf(model.name), ...Object.values(model.adapters).map(adapter => adapter.directory), ...model.selection.shared.map(item => `${sharedRoot}/${item}`)]
  for (const place of places) for (const [path, mode] of indexModes(root, place)) if (mode !== '100644') report.add('MODE_EXECUTABLE', path, mode)
}
