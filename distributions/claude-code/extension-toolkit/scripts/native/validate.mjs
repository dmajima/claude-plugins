// 1 つのプラグインの検証。正本、組み立てた結果、置いてある配布物、台帳を、区分ごとに判定する。
import { readdirSync } from 'node:fs'
import { adapterOf, catalogs, commitOf, compareVersions, coreOf, decode, exists, gitText, importOf, inside, isDirectory, json, ledgerOf, listFiles, mapOf, outputOf, parse, read, readBytes, sharedRoot, sourceOf, treeSha, tryGit, uncommitted } from './files.mjs'
import { listsOutput, newSource, sourceOfEntry } from './catalog.mjs'
import { buildMap, emitTarget } from './emit.mjs'
import { expansions, filesAt } from './exposure.mjs'
import { inspectOutput } from './inspect.mjs'
import { checkAppendOnly, foldLedger, frozenDigest, readLedger } from './ledger.mjs'
import { loadPlugin } from './model.mjs'
import { pluginCategories } from './reasons.mjs'
import { evidenceTests, outputRules } from './rules.mjs'
import { checkSecrets } from './secrets.mjs'

// 比べる基準。--base が無ければ、公開の枝（origin/main、main）との分かれ目を使う。取れなければ null。
export function resolveBase(root, given) {
  if (given) return commitOf(root, given)
  if (!commitOf(root, 'HEAD')) return null
  for (const branch of ['origin/main', 'main']) {
    const found = commitOf(root, branch) && tryGit(root, 'merge-base', 'HEAD', branch)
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
    const problems = [], turned = []
    let other = false
    const placed = listFiles(root, directory, problems)
    for (const { path } of problems) report.add('PATH_LINK', `${directory}/${path}`)
    const modes = indexModes(root, directory)
    for (const { path, executable } of placed) {
      const where = `${directory}/${path}`
      const mode = modes.get(where)
      if (executable || (mode !== undefined && mode !== '100644')) report.add('OUTPUT_MODE', where, mode ?? '実行属性')
      const wanted = output.files.get(path)
      const data = readBytes(root, where)
      if (wanted?.equals(data)) continue
      if (wanted && data.includes(13) && data.toString('latin1').replaceAll('\r\n', '\n') === wanted.toString('latin1')) turned.push(path)
      else {
        other = true
        report.add(wanted ? 'OUTPUT_CHANGED' : 'OUTPUT_STALE', where)
      }
    }
    // 取り出すときの設定で、全てのファイルの改行が変わることがある。1 件ずつ並べずに、まとめて示す。
    if (turned.length) report.add('TEXT_NEWLINE', directory, `${turned.length} 件が、改行だけ違う。例: ${turned[0]}`)
    const known = new Set(placed.map(item => item.path))
    for (const path of output.files.keys()) if (!known.has(path)) {
      other = true
      report.add('OUTPUT_MISSING', `${directory}/${path}`)
    }
    // 組み立てた結果と違うなら、置いてあるものそのものの配置と形も判定する。違いだけでは、何が混ざったかが分からない。
    if (other) inspectOutput(output.target, name, new Map(placed.map(({ path }) => [path, readBytes(root, `${directory}/${path}`)])), report, built.model)
  }
  for (const target of Object.keys(outputRules)) if (!built.model.classes[target] && isDirectory(root, outputOf(target, name))) report.add('OUTPUT_STALE', outputOf(target, name), 'targets.json に無い配布先')
  const map = exists(root, mapOf(name)) ? decode(readBytes(root, mapOf(name))) : null
  if (map !== json(built.map)) report.add('MAP_CHANGED', mapOf(name), map === null ? '無い' : '')
}

// そのコミットのカタログが、新しい配布物を指しているか。カタログを読めなければ null。
export function listedAt(root, commit, target, name) {
  const text = gitText(root, commit, catalogs[target])
  if (text === null) return false
  try { return JSON.parse(text.replace(/^\uFEFF/, '')).plugins.some(entry => entry.name === name && sourceOfEntry(target, entry) === newSource(target, name)) } catch { return null }
}

// 掲載中かどうかを見るコミット。公開の枝があれば、--base によらず、その先頭。無ければ、比べる基準。
export const publicCommit = (root, base) => ['origin/main', 'main'].map(branch => commitOf(root, branch)).find(Boolean) ?? base

// 基準のコミットの版が、利用者に届いているか。公開の枝に入っているか、そこのカタログが新しい配布物を指しているかで決める。
// 公開の枝が無いか、カタログを読めなければ、届いているとみなす。
function isDelivered(root, commit, name) {
  const branch = ['origin/main', 'main'].find(item => commitOf(root, item))
  return !branch || tryGit(root, 'merge-base', '--is-ancestor', commit, branch) !== null || Object.keys(catalogs).some(target => listedAt(root, commit, target, name) !== false)
}

// 配布物の内容が、掲載版から変わったら、版が上がっていること（設計書 11.2 節）。番号を、違う内容で使い回さないこと。
function checkVersion(root, base, name, built, ledger, report) {
  const where = `${coreOf(name)}/plugin.json`
  const version = built.model.manifest.version
  const manifestAt = path => { const text = gitText(root, base, path); try { return text && JSON.parse(text.replace(/^\uFEFF/, '')).version } catch { return null } }
  // 版の書式の誤りは、manifest の検査が報告する。
  const order = (a, b) => { try { return compareVersions(a, b) } catch { return 1 } }
  const before = manifestAt(where)
  if (before && isDelivered(root, base, name)) {
    const changed = built.outputs.filter(output => {
      const files = filesAt(root, base, outputOf(output.target, name))
      return files.size && treeSha(files) !== output.tree
    })
    if (changed.length && order(version, before) <= 0) report.add('VERSION_NOT_RAISED', where, `${before} から ${version}。${changed.map(output => output.target).join('・')} が変わった`)
  } else {
    // まだ届いていない版（公開の前の枝の上の版）は、内容が変わっても上げなくてよい。下げることはしない。
    if (before && order(version, before) < 0) report.add('VERSION_NOT_RAISED', where, `${before} から ${version} へ下がった`)
    // 旧構成から作り替えた最初の版は、旧構成の版より上にする。
    const old = manifestAt(`plugins/${name}/.claude-plugin/plugin.json`) ?? manifestAt(`plugins/${name}/.codex-plugin/plugin.json`)
    if (old && order(version, old) <= 0) report.add('VERSION_NOT_RAISED', where, `旧構成の ${old} から ${version}`)
  }
  // 掲載したことのある一番上の版より下げない。同じ番号なら、内容も同じでなければならない。
  const { published } = foldLedger(ledger)
  const highest = [...published.keys()].reduce((top, item) => top !== null && order(top, item) >= 0 ? top : item, null)
  if (highest !== null && order(version, highest) < 0) report.add('VERSION_NOT_RAISED', where, `掲載したことのある ${highest} から ${version}`)
  const trees = published.get(version)
  for (const output of built.outputs) if (trees?.[output.target] && trees[output.target] !== output.tree) report.add('VERSION_REUSED', where, `${version} の ${output.target}`)
}

// 増えた公開範囲が、この変更で足した承認待ち（known 番より後）に全て書かれていること。訂正した承認待ちは、書いていないのと同じ。
function checkScope(root, base, name, built, state, known, report) {
  const grown = expansions(root, base, name, built.outputs)
  const declared = new Set(state.pending.filter(event => event.seq > known).flatMap(event => event.items))
  for (const item of grown) report.add(declared.has(item) ? 'SCOPE_GROWN' : 'SCOPE_UNDECLARED', ledgerOf(name), item)
  return grown
}

const agreedIn = state => new Set(state.pending.filter(event => event.impact && event.alternative).flatMap(event => event.items))

// 1 つの内容（tree SHA）の 1 つの機能についての、組み合わせごとの今の結果。試し直したときは、後の結果を使う。
// 配布先か機能の書かれていない結果（不合格の記録には書かなくてよい）は、その全てにかかる。不合格を取り消すのは、同じ組み合わせの合格だけ。
function standing(state, target, tree, id) {
  const last = new Map()
  for (const result of state.results) {
    if (result.trees[target] !== tree || (result.target ?? target) !== target || (result.feature ?? id) !== id || ['not-run', 'not-applicable'].includes(result.verdict)) continue
    const key = JSON.stringify([result.id, result.stage, result.subject, result.os, result.surface, result.route, result.proof ?? 'cli'])
    if (last.get(key)?.verdict !== 'fail' || result.verdict === 'pass') last.set(key, result)
  }
  return [...last.values()]
}
const said = result => [result.id, result.stage !== 'c' && `段 ${result.stage}`, result.os, result.surface].filter(Boolean).join(' ')
// 実機での結果のうち、この配布先のこの機能と、はっきり書いてあるもの。
const measured = (results, target, id) => results.filter(result => result.stage === 'c' && result.target === target && result.feature === id)

// 1 つの配布先の 1 つの内容（tree SHA）について、足りない実測と不合格を求める。[{ id, absent, failures }]
// 対応と表記した OS とホストの面の全てで、機能の種類ごとに決めた試験の合格が要る（設計書 8.3・9.2 節）。
// 導入経路は、利用者が実際に通る GitHub のカタログで、機能ごとに 1 回は合格していること（11.1 節、V100-09）。
// 任意の機能は、影響と代わりの手順を承認待ちに書いた制限付き承認でもよい。
// Skill は、発見から成果物までの通しを、実際のモデルで、代表の 1 件以上で確かめていること（9.2 節の証拠の段）。
// 不合格は、段を問わず、掲載を止める（9.2 節の判定の区分）。
export function evidenceGaps(model, target, tree, state) {
  const { settings } = model.adapters[target]
  const { enabled } = model.classes[target]
  // 機能を含まない配布物には、確かめるものが無い。載せる理由と確かめ方を、対象外の結果として書く（9.2 節）。
  if (!enabled.length) {
    const failures = standing(state, target, tree, null).filter(result => result.verdict === 'fail').map(said)
    const told = state.results.some(result => result.target === target && result.trees[target] === tree && result.verdict === 'not-applicable')
    return told && !failures.length ? [] : [{ id: '配布先の全体', absent: told ? [] : ['使える機能が 1 つも無い。配布先から外すか、載せる理由と確かめ方を、対象外（not-applicable）の結果として書く'], failures }]
  }
  const agreed = agreedIn(state)
  const places = (settings.os ?? []).flatMap(os => (settings.host?.surfaces?.length ? settings.host.surfaces : [undefined]).map(surface => ({ os, surface })))
  const gaps = []
  const whole = new Set() // 機能の書かれていない不合格
  for (const id of enabled) {
    const [kind, key] = id.split(/:(.*)/s)
    const tests = evidenceTests[kind === 'hook' && model.features[key]?.kind === 'guard' ? 'guard' : kind]
    const results = standing(state, target, tree, id)
    const accepted = !model.classes[target].required.includes(id) && agreed.has(`${target}/${id}`) ? ['pass', 'limited'] : ['pass']
    const passed = measured(results, target, id).filter(result => accepted.includes(result.verdict))
    const absent = places.filter(({ os, surface }) => !passed.some(result => tests.includes(result.id) && result.os === os && (surface === undefined || result.surface === surface)))
      .map(({ os, surface }) => [os, surface].filter(Boolean).join('・'))
    if (!passed.some(result => [...tests, 'V100-09'].includes(result.id) && result.route === 'github')) absent.push('GitHub から導入した場合')
    const failures = []
    for (const result of results.filter(item => item.verdict === 'fail')) result.feature === undefined ? whole.add(said(result)) : failures.push(said(result))
    if (absent.length || failures.length) gaps.push({ id, absent: absent.length ? [`${tests.join('・')} の合格: ${absent.join('、')}`] : [], failures })
  }
  if (whole.size) gaps.push({ id: '配布先の全体', absent: [], failures: [...whole] })
  const skills = enabled.filter(id => id.startsWith('skill:'))
  if (skills.length && !skills.some(id => measured(standing(state, target, tree, id), target, id).some(result => result.verdict === 'pass' && result.proof === 'model'))) {
    gaps.push({ id: '代表の Skill', absent: ['実際のモデルでの、発見から成果物までの通し'], failures: [] })
  }
  return gaps
}

const dueText = due => due === undefined ? '期限の記録なし' : `期限 ${due}${due.slice(0, 10) < new Date().toISOString().slice(0, 10) ? ' を過ぎている。実測して、台帳に足す' : ''}`

// 既存の 2 ホストの実測。掲載していなければ、足りないことを知らせるだけにする。base は、比べる基準のコミットか null。
function checkEvidence(root, name, built, ledger, state, base, report) {
  const where = ledgerOf(name)
  for (const target of ['claude-code', 'codex']) {
    const output = built.outputs.find(item => item.target === target)
    if (!output || !built.model.adapters[target]?.settings) continue
    const live = ledger !== null && listsOutput(root, target, name)
    // 例外と緊急の差し替えは、その内容に限って、実測を後に回せる。差し替えは、戻し先の内容（basis）に実測合格がそろっている場合だけ。
    let urgent = state.urgent.findLast(item => item.version === built.model.manifest.version && item.trees?.[target] === output.tree &&
      (item.basis === undefined || (item.basis[target] !== undefined && !evidenceGaps(built.model, target, item.basis[target], state).length)))
    // どちらも、掲載中の配布物を急いで直すためのもの（11.4 節）。公開の枝のカタログに載っていなければ、最初の掲載なので、実測が先。
    const place = urgent && publicCommit(root, base)
    try { if (place && !listedAt(root, place, target, name)) urgent = undefined } catch (error) {
      if (error.code !== 'GIT_UNREADABLE') throw error
      report.unexamined.add('evidence') // 一部だけを取得した複製。載っているかを確かめられない
    }
    for (const { id, absent, failures } of evidenceGaps(built.model, target, output.tree, state)) {
      if (failures.length) report.add('EVIDENCE_FAILED', where, `${target} の ${id}: ${failures.join('、')}`)
      else report.add(!live ? 'EVIDENCE_PENDING' : urgent ? 'EVIDENCE_DEFERRED' : 'EVIDENCE_REQUIRED', where, `${target} の ${id}: ${absent.join('、')}${live && urgent ? `。${dueText(urgent.due)}` : ''}`)
    }
  }
  // 標準版と Copilot CLI 版は、実機を使わない検査（段 a・b）の合格で出す。その不合格は、リリース全体を止める（9.2・11.2 節）。
  for (const target of ['portable', 'copilot']) {
    const output = built.outputs.find(item => item.target === target)
    const failures = output ? [null, ...built.model.classes[target].enabled].flatMap(id => standing(state, target, output.tree, id)).filter(result => result.verdict === 'fail' && result.stage !== 'c') : []
    if (failures.length) report.add('EVIDENCE_FAILED', where, `${target}: ${[...new Set(failures.map(said))].join('、')}`)
  }
  checkLimited(root, name, built, state, agreedIn(state), where, report)
}

// Copilot CLI 版は、実測の前に、制限付き承認で掲載できる（設計書 9.2 節）。全ての機能の影響と代わりの手順を、承認待ちに書く。
// 掲載の後の実測の不合格では、既存の 2 ホストへのリリースを止めない。
function checkLimited(root, name, built, state, agreed, where, report) {
  const output = built.outputs.find(item => item.target === 'copilot')
  if (!output || !listsOutput(root, 'copilot', name)) return
  const absent = [], failed = []
  for (const id of built.model.classes.copilot.enabled) {
    const results = standing(state, 'copilot', output.tree, id)
    if (results.some(result => result.verdict === 'fail' && result.stage === 'c')) failed.push(id)
    else if (!measured(results, 'copilot', id).some(result => result.verdict === 'pass') && !agreed.has(`copilot/${id}`)) absent.push(id)
  }
  if (absent.length) report.add('LIMITED_UNDECLARED', where, `copilot の ${absent.join('、')}`)
  if (failed.length) report.add('LIMITED_FAILED', where, `copilot の ${failed.join('、')}`)
}

function checkState(root, name, built, state, report) {
  const legacy = isDirectory(root, `plugins/${name}`)
  const where = ledgerOf(name)
  for (const problem of state.problems) report.add('LEDGER_STATE', where, problem)
  // カタログごとの掲載の状態と、実際のカタログ。
  for (const [target, { status, tree }] of Object.entries(state.listings)) {
    const listed = listsOutput(root, target, name)
    if (status === 'listed' && !listed) report.add('LEDGER_STATE', where, `台帳では掲載中なのに、${target} のカタログが新しい配布物を指していない。掲載を止めるのは withdraw`)
    if (status === 'withdrawn' && listed && tree && tree === built.outputs.find(output => output.target === target)?.tree) report.add('LEDGER_STATE', where, `取り下げた内容を、そのまま ${target} のカタログに載せている`)
  }
  if (state.state === 'switched' && legacy) report.add('LEDGER_STATE', where, `切替済みなのに plugins/${name} が残っている`)
  if (state.state === 'imported') {
    if (!legacy) report.add('LEDGER_STATE', where, `取り込み済みなのに plugins/${name} が無い`)
    else {
      const now = frozenDigest(root, 'HEAD', name)
      if (now && now.digest !== state.frozen.digest) report.add('FROZEN_CHANGED', `plugins/${name}`)
      if (uncommitted(root, [`plugins/${name}`])?.length) report.add('FROZEN_CHANGED', `plugins/${name}`, 'コミットしていない変更')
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
  checkState(root, name, built, state, report)
  const commit = resolveBase(root, base)
  let grown = []
  if (!commit) {
    report.add('BASE_UNAVAILABLE', name, base ? `--base ${base}` : '')
    report.add('SCOPE_UNCHECKED', name)
    if (ledger) report.add('LEDGER_UNCHECKED', ledgerOf(name))
  } else {
    // 基準の内容を読めない（一部だけを取得した複製）なら、比べたことにしない。
    const compared = (code, where, work) => {
      try { return work() } catch (error) {
        if (error.code !== 'GIT_UNREADABLE') throw error
        report.add(code, where, error.message)
        return null
      }
    }
    const known = compared('LEDGER_UNCHECKED', ledgerOf(name), () => checkAppendOnly(root, commit, name, ledger, report))
    compared('BASE_UNAVAILABLE', name, () => checkVersion(root, commit, name, built, ledger, report))
    if (known === null) report.add('SCOPE_UNCHECKED', name)
    else grown = compared('SCOPE_UNCHECKED', name, () => checkScope(root, commit, name, built, state, known, report)) ?? []
  }
  checkEvidence(root, name, built, ledger, state, commit, report)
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
