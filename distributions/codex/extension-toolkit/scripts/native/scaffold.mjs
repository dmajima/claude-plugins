// 操作の入口。既定はプレビューで、--apply を付けたときだけ書く。ネットワークと、Git への書き込みは使わない。
import { readFileSync } from 'node:fs'
import { parseArgs } from 'node:util'
import { applyChanges, recover, requireIdle } from './apply.mjs'
import { byteOrder, coreOf, ledgerOf, readBytes, rootPath, sha256 } from './files.mjs'
import { planImport } from './importer.mjs'
import { appendEvent, foldLedger, frozenDigest, ledgerText, readLedger } from './ledger.mjs'
import { addAgent, addCommand, addHook, addMcp, addSkill, create, newlineNote, Plan, placeOutputs, requireSource } from './operations.mjs'
import { record, register, switchPlugin, syncReadme, unregister, withdraw } from './publish.mjs'
import { pluginCategories, Report, shownLines, shownValue, verdictLabels } from './reasons.mjs'
import { build, sourceNames, validatePlugin } from './validate.mjs'

const usage = `使い方: node scaffold.mjs <操作> [--root <リポジトリ>] [--name <プラグイン>] [--apply] [--json]

作る      create --name --author --description [--skill] [--target 配布先,…] [--category] [--marketplace] [--year] [--copyright-holder]
足す      add-skill --name --skill --description [--target]          add-mcp --name --server [--command --arg … | --url] [--target]
          add-hook --name --feature --kind advice|context|guard|lifecycle --target 配布先,… --event [配布先/]イベント[:matcher] … --description [--timeout] [--marker 目印 …]
          add-agent --name --agent --description [--model --tools]   add-command --name --command --skill --description [--hint]
生成      plan --name | --all        build --name | --all [--apply]        validate --name | --all [--base コミット] [--verbose]
移行      import --name [--from コミット] [--keep-existing] [--ours パス …]     switch --name [--candidate]
掲載      register | sync-readme | unregister --name --target 配布先,…
          withdraw --name --reason [--mode remove] [--target 配布先,…]
          withdraw --name --reason --mode replace --from コミット --version x.y.z --due 実測の期限 [--with-shared] [--exception]
台帳      record --name --type test|pending|release|approved|listed|exception|correction|created [--input ファイル | -] [--from-validate --reason] [--with-frozen]
復元      recover [--confirmed] [--accept-current]

配布先は portable・codex・copilot・claude-code。旧構成の --host claude|codex|both も使える。
書く操作の既定はプレビュー。終了コードは、0 合格、1 不合格か失敗、2 未検査あり。`

const text = ['root', 'shared-root', 'name', 'skill', 'server', 'command', 'url', 'feature', 'kind', 'agent', 'model', 'tools', 'hint', 'author', 'description', 'category', 'marketplace', 'year', 'copyright-holder', 'target', 'host', 'timeout', 'base', 'from', 'mode', 'version', 'due', 'reason', 'type', 'input', 'at']
const list = ['arg', 'event', 'marker', 'ours']
const flag = ['apply', 'json', 'all', 'verbose', 'keep-existing', 'candidate', 'with-shared', 'exception', 'from-validate', 'with-frozen', 'confirmed', 'accept-current', 'help']

// 取り込む内容や設定の値が写ることがあるので、どちらの形でも、秘密値と制御文字を伏せてから出す。
function print(args, value, lines) { console.log(args.json ? JSON.stringify(shownValue(value)) : lines.map(shownLines).join('\n')) }

function finish(root, operation, plan, args, extra = {}) {
  const changes = plan.list.sort((a, b) => byteOrder(a.path, b.path)).filter(({ before, after }) => !(before && after && before.equals(after)))
  const describe = ({ path, before, after }) => ({ path, action: after === null ? 'delete' : before === null ? 'add' : 'change' })
  const marks = { add: '追加', change: '変更', delete: '削除' }
  let ignored = true, left = []
  if (args.apply) ({ ignored, left = [] } = applyChanges(root, operation, changes, { same: plan.same }))
  const files = changes.map(describe)
  const notes = [...plan.notes, ...left.map(place => `変更は全て書いた。作業域を片付けられなかった: ${place}。ほかのプログラムが使い終わったら、recover --apply で片付ける`), ...(ignored ? [] : ['.agent/.local/ が Git の除外の設定に入っていない。.gitignore に /.agent/.local/ を足すかを、利用者に確かめる'])]
  print(args, { ok: true, operation, applied: Boolean(args.apply && changes.length), files, notes, ...extra }, [
    ...files.map(({ path, action }) => `${args.apply ? '' : 'プレビュー '}${marks[action]} ${path}`),
    ...(files.length ? [`${files.length} 件${args.apply ? 'を書いた' : '。--apply を付けると書く'}`] : ['変更なし']), ...notes.map(note => `注意: ${note}`)
  ])
  return 0
}

function names(root, args) {
  if (args.all) {
    const found = sourceNames(root)
    if (!found.length) throw Error('新構成のプラグインが無い')
    return found
  }
  requireSource(root, args.name)
  return [args.name]
}

function runValidate(root, args, shared) {
  const results = names(root, args).map(name => {
    const report = new Report()
    return { name, report, result: validatePlugin(root, name, report, { shared, base: args.base }) }
  })
  const codes = results.map(({ report }) => report.exitCode)
  const code = codes.includes(1) ? 1 : codes.includes(2) ? 2 : 0
  print(args, {
    ok: code === 0, exitCode: code,
    plugins: results.map(({ name, report, result }) => ({ name, base: result?.base ?? null, verdicts: report.verdicts(), items: report.sorted(), outputs: Object.fromEntries((result?.outputs ?? []).map(({ target, tree, digest, files, bytes }) => [target, { tree, digest, files: files.size, bytes }])) }))
  }, results.flatMap(({ name, report, result }) => [
    `${name}（基準 ${result?.base?.slice(0, 12) ?? 'なし'}）: ${Object.entries(report.verdicts()).map(([category, verdict]) => `${pluginCategories[category]} ${verdictLabels[verdict]}`).join('、')}`,
    ...(result?.outputs ?? []).map(({ target, tree, files, bytes }) => `  ${target.padEnd(11)} ${files.size} 件 ${bytes} バイト tree ${tree}`),
    ...report.lines({ verbose: args.verbose }).map(line => `  ${line}`)
  ]).concat({ 0: '合格', 1: '不合格', 2: '未検査あり' }[code]))
  return code
}

function runBuild(root, args, shared, apply) {
  const plans = []
  let code = 0
  for (const name of names(root, args)) {
    const report = new Report()
    const built = build(root, name, report, { shared })
    if (!built || report.failed) {
      code = 1
      plans.push({ name, report, plan: new Plan(root) })
      continue
    }
    plans.push({ name, report, built, plan: placeOutputs(root, name, built) })
  }
  const all = new Plan(root)
  for (const { name, plan, report, built } of plans) {
    for (const change of plan.list) all.changes.set(change.path, change)
    for (const [path, digest] of plan.same) all.same.set(path, digest)
    for (const line of report.lines({ verbose: args.verbose })) all.notes.push(`${name} ${line}`)
    if (built) all.notes.push(`${name}: ${built.outputs.map(({ target, files, bytes }) => `${target} ${files.size} 件 ${bytes} バイト`).join('、')}`)
  }
  if (code) {
    print(args, { ok: false, exitCode: 1, items: plans.flatMap(({ report }) => report.sorted()) }, [...plans.flatMap(({ name, report }) => report.lines({ verbose: args.verbose }).map(line => `${name} ${line}`)), '正本に誤りがあるので、生成しない'])
    return 1
  }
  return finish(root, 'build', all, { ...args, apply }, { outputs: Object.fromEntries(plans.map(({ name, built }) => [name, Object.fromEntries(built.outputs.map(({ target, tree, digest, files, bytes, excluded }) => [target, { tree, digest, files: files.size, bytes, excluded }]))])) })
}

function runImport(root, args) {
  const { name } = args
  const { state } = foldLedger(readLedger(root, name))
  if (['switched', 'created'].includes(state)) throw Error(`${name} は${state === 'switched' ? '切替済み' : '新構成で作ったもの'}なので、旧構成から取り込まない。旧構成へは戻さない`)
  const result = planImport(root, name, { from: args.from, keepExisting: args['keep-existing'], ours: args.ours })
  const summary = { again: result.again, source: result.source, kept: result.kept, merged: result.merged, conflicts: result.conflicts, review: result.review }
  if (result.conflicts.length) {
    print(args, { ok: false, reason: 'IMPORT_CONFLICT', ...summary }, [
      ...result.conflicts.flatMap(({ path, reason, preview }) => [`衝突 ${path}: ${reason}`, ...(preview && args.verbose ? [preview] : [])]),
      `${result.conflicts.length} 件の衝突があるので、何も書かない。旧構成の変更を正本に反映してから、そのファイルを --ours で指定してやり直す。衝突した箇所だけ今の内容を残し、同じファイルのほかの変更は取り込む`
    ])
    return 1
  }
  const plan = new Plan(root)
  for (const change of [...result.changes, result.record]) if (!(change.before && change.after && change.before.equals(change.after))) plan.changes.set(change.path, change)
  const written = readBytes(root, ledgerOf(name))
  const ledger = readLedger(root, name)
  for (const [path, digest] of [...result.seen, [ledgerOf(name), written && sha256(written)]]) if (!plan.changes.has(path)) plan.same.set(path, digest)
  const { source } = result
  const last = [...(ledger?.events ?? [])].reverse().find(event => event.type === 'imported')
  if (last?.source.tree !== source.tree || last?.source.commit !== source.commit) {
    const frozen = frozenDigest(root, source.commit, name)
    const event = { type: 'imported', at: args.at ?? new Date().toISOString().replace(/\.\d+Z$/, 'Z'), source: { commit: source.commit, tree: source.tree, version: source.version }, frozen, ...(result.again && { again: true }) }
    plan.same.delete(ledgerOf(name))
    plan.changes.set(ledgerOf(name), { path: ledgerOf(name), before: readBytes(root, ledgerOf(name)), after: Buffer.from(ledgerText(appendEvent(ledger, name, event))) })
  }
  plan.notes.push(`${result.again ? '取り込み直し' : '取り込み'}: ${source.revision} の ${source.commit.slice(0, 12)}、plugins/${name} の tree ${source.tree}`, ...result.notes)
  if (!result.again) plan.notes.push(...newlineNote(root, `${coreOf(name)}/plugin.json`))
  if (result.kept.length) plan.notes.push(`手を入れた内容を残したファイル ${result.kept.length} 件`)
  if (result.merged.length) plan.notes.push(`併合したファイル: ${result.merged.join('、')}`)
  const listed = items => items.map(({ path, line, reason }) => `  ${path}${line ? `:${line}` : ''} ${reason}`).join('\n')
  // 前回から変わったものは、多くの既知の箇所に埋もれるので、いつも示す。
  const fresh = result.review.filter(item => item.fresh)
  if (fresh.length) plan.notes.push(`前回の取り込みから変わった、人が確かめる箇所 ${fresh.length} 件:\n${listed(fresh.slice(0, args.verbose ? undefined : 30))}${!args.verbose && fresh.length > 30 ? '\n  （残りは --verbose か、--json の review で示す）' : ''}`)
  if (result.review.length) plan.notes.push(`人が確かめる箇所${fresh.length ? '（変わっていないものを含む）' : ''} ${result.review.length} 件${args.verbose ? `:\n${listed(result.review)}` : '（--verbose か、--json の review で示す）'}`)
  return finish(root, 'import', plan, args, summary)
}

function main() {
  const { positionals, values: args } = parseArgs({
    allowPositionals: true, options: {
      ...Object.fromEntries(text.map(key => [key, { type: 'string' }])), ...Object.fromEntries(list.map(key => [key, { type: 'string', multiple: true }])), ...Object.fromEntries(flag.map(key => [key, { type: 'boolean' }]))
    }
  })
  const [operation, ...rest] = positionals
  if (args.help || !operation) return console.log(usage) ?? 0
  if (rest.length) throw Error(`余分な引数: ${rest.join(' ')}`)
  const root = rootPath(args.root)
  const shared = args['shared-root'] ? { root: rootPath(args['shared-root']), directory: 'sources/_shared' } : undefined
  if (args.apply && operation !== 'recover') requireIdle(root)
  const simple = { create, 'add-skill': addSkill, 'add-mcp': addMcp, 'add-hook': addHook, 'add-agent': addAgent, 'add-command': addCommand, register, 'sync-readme': syncReadme, unregister, switch: switchPlugin, withdraw }
  if (simple[operation]) return finish(root, operation, simple[operation](root, args, { shared }), args)
  if (operation === 'plan') return runBuild(root, args, shared, false)
  if (operation === 'build') return runBuild(root, args, shared, args.apply)
  if (operation === 'validate') return runValidate(root, args, shared)
  if (operation === 'import') return runImport(root, args)
  if (operation === 'record') {
    const input = args.input === undefined ? undefined : JSON.parse(readFileSync(args.input === '-' ? 0 : args.input, 'utf8'))
    return finish(root, 'record', record(root, args, input, { shared }), args)
  }
  if (operation === 'recover') {
    const result = recover(root, { apply: args.apply, confirmed: args.confirmed, acceptCurrent: args['accept-current'] })
    if (result.completed) result.plan = []
    print(args, { ok: !result.conflicts?.length, ...result }, [...(result.completed ? ['前の操作は、全て書き終えている。戻すものは無く、作業域の片付けだけが残っている'] : []), ...result.plan.map(({ path, state }) => `${{ unchanged: 'そのまま', restore: '戻す', conflict: args['accept-current'] ? '今の内容を残す' : '後から変わっている' }[state]} ${path}`), result.plan.length ? (result.conflicts?.length ? '後から変わったファイルがあるので、片付けていない。前の内容に戻してからやり直すか、今の内容でよければ --accept-current を付ける' : result.applied ? '戻した' : '--apply を付けると戻す') : result.completed ? (result.applied ? '片付けた' : '--apply を付けると片付ける') : '残っている変更は無い'])
    return result.conflicts?.length ? 1 : 0
  }
  throw Error(`知らない操作: ${operation}\n\n${usage}`)
}

try { process.exitCode = main() } catch (error) {
  if (process.argv.includes('--json')) console.log(JSON.stringify({ ok: false, exitCode: 1, reason: error.code ?? 'FAILED', message: shownLines(error.message) }))
  else console.error(shownLines(error.message))
  process.exitCode = 1
}
