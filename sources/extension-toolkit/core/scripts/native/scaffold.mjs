// 操作の入口。既定はプレビューで、--apply を付けたときだけ書く。ネットワークと、Git への書き込みは使わない。
import { readFileSync } from 'node:fs'
import { parseArgs } from 'node:util'
import { applyChanges, recover } from './apply.mjs'
import { byteOrder, ledgerOf, rootPath } from './files.mjs'
import { planImport } from './importer.mjs'
import { appendEvent, frozenDigest, ledgerText, readLedger } from './ledger.mjs'
import { addAgent, addCommand, addHook, addMcp, addSkill, create, Plan, placeOutputs, requireSource } from './operations.mjs'
import { record, register, sourceNames, switchPlugin, syncReadme, unregister, withdraw } from './publish.mjs'
import { Report } from './reasons.mjs'
import { build, validatePlugin } from './validate.mjs'

const usage = `使い方: node scaffold.mjs <操作> [--root <リポジトリ>] [--name <プラグイン>] [--apply] [--json]

作る      create --name --author --description [--skill] [--target 配布先,…] [--category] [--marketplace] [--year] [--copyright-holder]
足す      add-skill --name --skill --description [--target]          add-mcp --name --server [--command --arg … | --url] [--target]
          add-hook --name --feature --kind advice|context|guard|lifecycle --target 配布先,… --event イベント[:matcher] … --description [--timeout]
          add-agent --name --agent --description [--model --tools]   add-command --name --command --skill --description [--hint]
生成      plan --name | --all        build --name | --all [--apply]        validate --name | --all [--base コミット] [--verbose]
移行      import --name [--from コミット] [--keep-existing] [--ours パス …]     switch --name [--candidate]
掲載      register | sync-readme | unregister --name --target 配布先,…
          withdraw --name --reason [--mode remove|replace] [--target] [--from コミット --version x.y.z] [--with-shared]
台帳      record --name --type test|pending|release|approved|listed|exception|correction|created [--input ファイル | -] [--from-validate --reason]
復元      recover [--confirmed]

配布先は portable・codex・copilot・claude-code。旧構成の --host claude|codex|both も使える。
書く操作の既定はプレビュー。終了コードは、0 合格、1 不合格か失敗、2 未検査あり。`

const text = ['root', 'shared-root', 'name', 'skill', 'server', 'command', 'url', 'feature', 'kind', 'agent', 'model', 'tools', 'hint', 'author', 'description', 'category', 'marketplace', 'year', 'copyright-holder', 'target', 'host', 'timeout', 'base', 'from', 'mode', 'version', 'reason', 'type', 'input', 'at']
const list = ['arg', 'event', 'ours']
const flag = ['apply', 'json', 'all', 'verbose', 'keep-existing', 'candidate', 'with-shared', 'from-validate', 'confirmed', 'help']

function print(args, value, lines) { console.log(args.json ? JSON.stringify(value) : lines.join('\n')) }

function finish(root, operation, plan, args, extra = {}) {
  const changes = plan.list.sort((a, b) => byteOrder(a.path, b.path)).filter(({ before, after }) => !(before && after && before.equals(after)))
  const describe = ({ path, before, after }) => ({ path, action: after === null ? 'delete' : before === null ? 'add' : 'change' })
  const marks = { add: '追加', change: '変更', delete: '削除' }
  let ignored = true
  if (args.apply && changes.length) ({ ignored } = applyChanges(root, operation, changes))
  const files = changes.map(describe)
  const notes = [...plan.notes, ...(ignored ? [] : ['.agent/.local/ が Git の除外の設定に入っていない。.gitignore に /.agent/.local/ を足すかを、利用者に確かめる'])]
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
  const results = []
  let code = 0
  const minimum = {}
  for (const name of names(root, args)) {
    const report = new Report()
    const result = validatePlugin(root, name, report, { shared, base: args.base })
    for (const [target, adapter] of Object.entries(result?.model.adapters ?? {})) {
      const { host } = adapter.settings
      const known = minimum[target] ??= { version: host.minimumVersion, name }
      if (known.version !== host.minimumVersion) report.add('HOST_VERSION', `${adapter.directory}/adapter.json`, `${known.name} は ${known.version}、${name} は ${host.minimumVersion}`)
    }
    code = report.exitCode === 1 || code === 1 ? 1 : Math.max(code, report.exitCode)
    results.push({ name, report, result })
  }
  const labels = { pass: '合格', fail: '不合格', 'not-checked': '未検査' }
  const titles = { standard: '規格', release: 'リリース条件', layout: '配置', semantic: '意味', native: '固有形式', safety: '安全', generated: '生成差分', version: '版', scope: '公開範囲', evidence: '証跡', ledger: '台帳', catalog: 'カタログ' }
  print(args, {
    ok: code === 0, exitCode: code,
    plugins: results.map(({ name, report, result }) => ({ name, base: result?.base ?? null, verdicts: report.verdicts(), items: report.sorted(), outputs: Object.fromEntries((result?.outputs ?? []).map(({ target, tree, digest, files, bytes }) => [target, { tree, digest, files: files.size, bytes }])) }))
  }, results.flatMap(({ name, report, result }) => [
    `${name}（基準 ${result?.base?.slice(0, 12) ?? 'なし'}）: ${Object.entries(report.verdicts()).map(([category, verdict]) => `${titles[category]} ${labels[verdict]}`).join('、')}`,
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
  const result = planImport(root, name, { from: args.from, keepExisting: args['keep-existing'], ours: args.ours })
  const summary = { again: result.again, source: result.source, kept: result.kept, merged: result.merged, conflicts: result.conflicts.map(({ path, reason }) => ({ path, reason })), review: result.review }
  if (result.conflicts.length) {
    print(args, { ok: false, reason: 'IMPORT_CONFLICT', ...summary }, [
      ...result.conflicts.flatMap(({ path, reason, preview }) => [`衝突 ${path}: ${reason}`, ...(preview && args.verbose ? [preview] : [])]),
      `${result.conflicts.length} 件の衝突があるので、何も書かない。正本を直してから、直したファイルを --ours で指定してやり直す`
    ])
    return 1
  }
  const plan = new Plan(root)
  for (const change of [...result.changes, result.record]) if (!(change.before && change.after && change.before.equals(change.after))) plan.changes.set(change.path, change)
  const ledger = readLedger(root, name)
  const { source } = result
  const last = [...(ledger?.events ?? [])].reverse().find(event => event.type === 'imported')
  if (last?.source.tree !== source.tree || last?.source.commit !== source.commit) {
    const frozen = frozenDigest(root, source.commit, name)
    const event = { type: 'imported', at: args.at ?? new Date().toISOString().replace(/\.\d+Z$/, 'Z'), source: { commit: source.commit, tree: source.tree, version: source.version }, frozen, ...(result.again && { again: true }) }
    const before = ledger ? Buffer.from(ledgerText(ledger)) : null
    plan.changes.set(ledgerOf(name), { path: ledgerOf(name), before, after: Buffer.from(ledgerText(appendEvent(ledger, name, event))) })
  }
  plan.notes.push(`${result.again ? '取り込み直し' : '取り込み'}: main の ${source.commit.slice(0, 12)}、plugins/${name} の tree ${source.tree}`)
  if (result.kept.length) plan.notes.push(`手を入れた内容を残したファイル ${result.kept.length} 件`)
  if (result.merged.length) plan.notes.push(`併合したファイル: ${result.merged.join('、')}`)
  if (result.review.length) plan.notes.push(`人が確かめる箇所 ${result.review.length} 件（--json の review）`)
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
    const result = recover(root, { apply: args.apply, confirmed: args.confirmed })
    print(args, { ok: !result.conflicts?.length, ...result }, [...result.plan.map(({ path, state }) => `${{ unchanged: 'そのまま', restore: '戻す', conflict: '後から変わっている' }[state]} ${path}`), result.plan.length ? (result.applied ? '戻した' : '--apply を付けると戻す') : '残っている変更は無い'])
    return result.conflicts?.length ? 1 : 0
  }
  throw Error(`知らない操作: ${operation}\n\n${usage}`)
}

try { process.exitCode = main() } catch (error) {
  if (process.argv.includes('--json')) console.log(JSON.stringify({ ok: false, reason: error.code ?? 'FAILED', message: error.message }))
  else console.error(error.message)
  process.exitCode = 1
}
