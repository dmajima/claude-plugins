// 正本に対する操作。どれも変更の計画（changes）を返すだけで、書くのは scaffold.mjs が applyChanges で行う。
import { realpathSync } from 'node:fs'
import { dirname, join } from 'node:path'
import { fileURLToPath } from 'node:url'
import { adapterOf, catalogs, coreOf, decode, exists, identifier, isDirectory, json, ledgerOf, listFiles, mapOf, outputOf, parse, read, readBytes, sha256, sharedRoot, sourceOf, targets, tryGit } from './files.mjs'
import { genericNotes, installGuide } from './convert.mjs'
import { hookEvents, hosts, mcpSchemaUri, pluginSchemaUri, schemas } from './rules.mjs'
import { validateSchema } from './schema.mjs'

// このスクリプトは、正本でも配布物でも <ルート>/scripts/native/ にある。
export const templateRoot = realpathSync.native(join(dirname(fileURLToPath(import.meta.url)), '../..'))

const template = (name, values) => {
  const text = read(templateRoot, `references/templates/source/${name}`)
  if (text === null) throw Error(`雛形が無い: ${name}`)
  return text.replace(/\{\{([a-z]+)\}\}/g, (_, key) => {
    if (!Object.hasOwn(values, key)) throw Error(`雛形の値が無い: ${key}`)
    return values[key]
  })
}

export function line(value, option, limit = 1024) {
  const text = value?.trim()
  if (!text || /[\x00-\x1f|<>\u2028\u2029]/.test(text) || [...text].length > limit) throw Error(`--${option} に、記号（| < >）と改行の無い 1 行を指定する（${limit} 文字まで）`)
  return text
}

// 計画。既にあるファイルは、明示した更新のときだけ変える。
export class Plan {
  changes = new Map()
  same = new Map() // 変えなくてよいとみなしたもの（パス → 要約値。無いファイルは null）。書く前に、変わっていないことを確かめ直す
  notes = []

  constructor(root) { this.root = root }

  current(path) { return this.changes.has(path) ? this.changes.get(path).after : readBytes(this.root, path) }

  write(path, content, { update = false } = {}) {
    const after = Buffer.isBuffer(content) ? content : Buffer.from(typeof content === 'string' ? content : json(content))
    const before = readBytes(this.root, path)
    if (before && before.equals(after)) {
      this.changes.delete(path) // 同じ計画の中で変えたものを、元に戻した場合
      this.same.set(path, sha256(before))
      return
    }
    if (before && !update) throw Error(`既に別の内容がある: ${path}`)
    this.same.delete(path)
    this.changes.set(path, { path, before, after })
  }

  remove(path) {
    const before = readBytes(this.root, path)
    if (before) this.changes.set(path, { path, before, after: null })
    before ? this.same.delete(path) : this.same.set(path, null)
  }

  edit(path, change) {
    const data = this.current(path)
    if (!data) throw Error(`ファイルが無い: ${path}`)
    this.write(path, change(parse(decode(data), path)), { update: true })
  }

  get list() { return [...this.changes.values()] }
}

export const hostNames = { claude: 'claude-code', codex: 'codex', copilot: 'copilot' }
// 旧構成の引数（--host claude・codex・both）も受ける。
export function selectTargets({ target, host }, fallback) {
  if (host !== undefined && target !== undefined) throw Error('--target と --host は、どちらか一方だけ')
  const names = target !== undefined ? target.split(',').map(item => item.trim()) : host === undefined ? fallback : host === 'both' ? ['claude-code', 'codex'] : [hostNames[host] ?? host]
  if (!names) throw Error('--target で配布先を指定する')
  for (const name of names) if (!targets.includes(name)) throw Error(`配布先が正しくない: ${name}`)
  return [...new Set(names)]
}

const nodeRuntime = purpose => ({ name: 'Node.js', command: 'node', minimumVersion: '24', purpose, check: 'node --version' })
const marketOf = (root, target, prefix) => {
  const text = catalogs[target] && exists(root, catalogs[target]) ? read(root, catalogs[target]) : null
  return text ? parse(text, catalogs[target]).name : `${prefix}-${target === 'claude-code' ? 'claude' : target}-plugins`
}

export function requireSource(root, name) {
  identifier(name)
  if (exists(root, `${sourceOf(name)}/targets.json`)) return
  if (isDirectory(root, `plugins/${name}`)) throw Error(`${name} は旧構成（plugins/${name}）。先に import で取り込む`)
  throw Error(`正本が無い: ${sourceOf(name)}`)
}

// 改行の設定が無いリポジトリでは、Windows の既定（core.autocrlf）で取り出すと全てのファイルが CRLF になり、検査に落ちる。
export function newlineNote(root, path) {
  const text = tryGit(root, 'check-attr', 'eol', '--', path)
  return text === null || /: eol: lf$/.test(text) ? [] : ['.gitattributes に「* text=auto eol=lf」を書いてコミットする。無いと、Windows の Git の既定（core.autocrlf）で取り出したときに改行が変わり、検査が TEXT_NEWLINE で落ちる']
}

function writeSkill(plan, name, skill, description) {
  const folder = `${coreOf(name)}/skills/${skill}`
  if (isDirectory(plan.root, folder)) throw Error(`既にある Skill: ${skill}`)
  const values = { skill, description, summary: JSON.stringify(description), compatibility: JSON.stringify('追加のランタイムは要らない。') }
  plan.write(`${folder}/SKILL.md`, template('skill.md.tmpl', values))
  plan.write(`${folder}/README.md`, template('skill-readme.md.tmpl', values))
  plan.write(`${folder}/references/procedures.md`, template('procedures.md.tmpl', values))
  plan.write(`${folder}/evals/case-01_basic.md`, template('eval.md.tmpl', values))
}

export function create(root, args) {
  const name = identifier(args.name)
  const skill = identifier(args.skill ?? name)
  const author = line(args.author, 'author', 200)
  const description = line(args.description, 'description')
  const category = line(args.category ?? 'Productivity', 'category', 60)
  const holder = line(args['copyright-holder'] ?? author, 'copyright-holder', 200)
  if (isDirectory(root, sourceOf(name)) || isDirectory(root, `plugins/${name}`)) throw Error(`既にあるプラグイン: ${name}`)
  if (exists(root, ledgerOf(name))) throw Error(`前にあったプラグインの台帳が残っている名前は、使えない: ${ledgerOf(name)}`)
  // 既定は、既存の 2 ホストと標準版。Copilot CLI は明示したときだけ。標準版は、いつも併せて作る。
  const chosen = [...new Set(['portable', ...selectTargets(args, ['claude-code', 'codex'])])]
  if (args.year !== undefined && !/^[1-9]\d{3}$/.test(args.year)) throw Error('--year は 4 桁の年')
  const plan = new Plan(root)
  plan.write(`${coreOf(name)}/plugin.json`, { $schema: pluginSchemaUri, name, version: '0.1.0', description, author: { name: author }, license: 'MIT' })
  plan.write(`${coreOf(name)}/README.md`, template('plugin-readme.md.tmpl', { name, skill, description }))
  const license = read(templateRoot, 'references/templates/plugin/LICENSE')
  plan.write(`${coreOf(name)}/LICENSE`, license.replace('{year}', args.year ?? String(new Date().getUTCFullYear())).replace('{copyright_holder}', () => holder))
  writeSkill(plan, name, skill, description)
  plan.write(`${sourceOf(name)}/targets.json`, {
    formatVersion: 1, name, skills: [skill], mcpServers: [], features: [], shared: [], dependencies: [],
    targets: Object.fromEntries(targets.filter(target => chosen.includes(target)).map(target => [target, { required: [`skill:${skill}`] }]))
  })
  const prefix = identifier(args.marketplace ?? 'example')
  for (const target of chosen) {
    const folder = adapterOf(target, name)
    const market = marketOf(root, target, prefix)
    plan.write(`${folder}/adapter.json`, {
      formatVersion: 1, target, os: ['windows', 'linux'], host: hosts[target], runtimes: [],
      ...(target !== 'portable' && { catalog: { file: catalogs[target], id: market }, display: { category } })
    })
    plan.write(`${folder}/readme.md`, installGuide(target, name, market))
    plan.write(`${folder}/host.md`, genericNotes(target))
  }
  plan.notes.push(...newlineNote(root, `${coreOf(name)}/plugin.json`))
  plan.notes.push('新しいプラグインの Skill は、全て公開範囲の拡大に当たる。公開する前に、台帳の承認待ち（record --type pending --from-validate）に書く')
  plan.notes.push(`次に build --name ${name} --apply で配布物を作る。カタログへの登録は register で別に行う`)
  return plan
}

const classify = (entry, id, supported, reason) => supported ? { ...entry, required: [...entry.required, id] } : { ...entry, unsupported: { ...entry.unsupported, [id]: reason } }

export function addSkill(root, args) {
  const { name } = args
  requireSource(root, name)
  const skill = identifier(args.skill)
  const description = line(args.description, 'description')
  const plan = new Plan(root)
  if (exists(root, `${adapterOf('claude-code', name)}/commands/${skill}.md`)) throw Error(`コマンドと名前が重なる: ${skill}`)
  writeSkill(plan, name, skill, description)
  plan.edit(`${sourceOf(name)}/targets.json`, data => {
    const chosen = selectTargets(args, Object.keys(data.targets))
    for (const target of chosen) if (!data.targets[target]) throw Error(`このプラグインの配布先に無い: ${target}`)
    return { ...data, skills: [...data.skills, skill], targets: Object.fromEntries(Object.entries(data.targets).map(([target, entry]) => [target, classify(entry, `skill:${skill}`, chosen.includes(target), '公開の対象に指定していない')])) }
  })
  plan.notes.push('公開する Skill が増える。台帳の承認待ち（record --type pending）に書く')
  return plan
}

export function addMcp(root, args) {
  const { name } = args
  requireSource(root, name)
  if (!/^[A-Za-z0-9_-]{1,64}$/.test(args.server ?? '')) throw Error('--server は英数字・_・- の 64 文字まで')
  const plan = new Plan(root)
  if (args.url && args.command) throw Error('--url と --command は、どちらか一方だけ')
  if (args.command !== undefined && !/^[^\s/\\$]+$/.test(args.command)) throw Error('--command は、実行名 1 つだけ。引数は --arg で渡し、同梱の実行ファイル（./ で始まる形）は使わない')
  const server = args.url ? { type: 'streamable-http', url: args.url } : { type: 'stdio', command: args.command ?? 'node', args: args.arg ?? [`\${PLUGIN_ROOT}/scripts/${args.server}/serve.mjs`] }
  const path = `${coreOf(name)}/mcp.json`
  const current = read(root, path)
  const data = current ? parse(current, path) : { $schema: mcpSchemaUri, mcpServers: {} }
  if (data.mcpServers[args.server]) throw Error(`既にある MCP サーバー: ${args.server}`)
  const next = { ...data, mcpServers: { ...data.mcpServers, [args.server]: server } }
  const problems = validateSchema(schemas.mcp, next)
  if (problems.length) throw Error(`MCP の定義が正しくない: ${problems[0].path} ${problems[0].message}`)
  plan.write(path, next, { update: true })
  // 実装を指定しなければ、応答だけをする雛形を置く。定義だけがあって、実体の無い状態を作らない。
  if (server.type === 'stdio' && args.command === undefined && args.arg === undefined) {
    plan.write(`${coreOf(name)}/scripts/${identifier(args.server)}/serve.mjs`, template('serve.mjs.tmpl', { server: args.server }))
    needNode(plan, name, '同梱の MCP サーバーに使う。無いと、サーバーは起動しない')
  }
  plan.edit(`${sourceOf(name)}/targets.json`, value => {
    const chosen = selectTargets(args, Object.keys(value.targets))
    return { ...value, mcpServers: [...value.mcpServers, args.server], targets: Object.fromEntries(Object.entries(value.targets).map(([target, entry]) => [target, classify(entry, `mcp:${args.server}`, chosen.includes(target), '公開の対象に指定していない')])) }
  })
  plan.notes.push('サーバーの実装は、Git などの外部の命令を起動しない。MCP 2026-07-28 版に対応させる。公開する範囲が増えるので、台帳の承認待ちに書く')
  return plan
}

// Node.js が要ることを、全ての配布先の動作要件に書く。
function needNode(plan, name, purpose, chosen = targets) {
  for (const target of chosen) {
    const path = `${adapterOf(target, name)}/adapter.json`
    if (plan.current(path)) plan.edit(path, value => value.runtimes.some(item => item.command === 'node') ? value : { ...value, runtimes: [...value.runtimes, nodeRuntime(purpose)] })
  }
}

// 共有のランチャーを、対象のリポジトリの正本へ置く。既にあれば、内容が違っても変えない。
function placeShared(plan, item) {
  const from = isDirectory(templateRoot, `scripts/_shared/${item}`) ? [templateRoot, `scripts/_shared/${item}`] : [realpathSync.native(join(templateRoot, '../../_shared')), item]
  for (const { path } of listFiles(...from)) {
    const target = `${sharedRoot}/${item}/${path}`
    const data = readBytes(from[0], `${from[1]}/${path}`)
    const now = readBytes(plan.root, target)
    if (!now) plan.write(target, data)
    else if (!now.equals(data)) plan.notes.push(`${target} は、この生成器が持つ版と違う。中身を見比べる`)
  }
}

export function addHook(root, args) {
  const { name } = args
  requireSource(root, name)
  const feature = identifier(args.feature)
  if (!Object.hasOwn(hookEvents.kinds, args.kind)) throw Error(`--kind は ${Object.keys(hookEvents.kinds).join('・')} のどれか`)
  if (!args.target && !args.host) throw Error('--target で、フックを出す配布先を明示する')
  const chosen = selectTargets(args)
  if (chosen.includes('portable')) throw Error('標準版はフックを持たない')
  if (args.kind === 'guard' && chosen.includes('copilot')) throw Error('Copilot CLI では拒否を保証できないので、守りを出さない')
  if (!args.event?.length) throw Error('--event で、イベント（必要なら イベント:matcher）を指定する')
  const summary = line(args.description, 'description', 300)
  const timeout = Number(args.timeout ?? 15)
  if (!Number.isInteger(timeout) || timeout < 2) throw Error('--timeout は 2 以上の整数（秒）')
  const plan = new Plan(root)
  const definitions = `${coreOf(name)}/features.json`
  const current = read(root, definitions)
  const data = current ? parse(current, definitions) : { formatVersion: 1, features: {} }
  if (data.features[feature]) throw Error(`既にある機能: ${feature}`)
  const module = `scripts/hooks/${feature}.mjs`
  // 配布先ごとに道具の名前が違うので、「配布先/イベント:matcher」の形で分けて指定できる。
  const specs = target => args.event.flatMap(spec => { const [, only, rest] = /^(portable|codex|copilot|claude-code)\/(.+)$/.exec(spec) ?? [null, null, spec]; return only === null || only === target ? [rest] : [] })
  for (const target of chosen) if (!specs(target).length) throw Error(`${target} のイベントが指定されていない`)
  if (args.marker && args.kind !== 'guard') throw Error('--marker は、守り（guard）だけに使う')
  // 場所を間違えた目印は、いつも見つからず、守りが働かないまま気付けない。
  const wrong = (args.marker ?? []).find(item => !new RegExp(schemas.features.$defs.marker.pattern).test(item))
  if (wrong !== undefined) throw Error(`--marker は、利用者単位の領域（~/.agent/.local/plugins/${name}/）からの相対で指定する（例: window.json、control/*/window.json）: ${wrong}`)
  const watched = [...new Set(chosen.flatMap(specs).map(spec => spec.split(':')[0]))]
  // 雛形の入口は、文脈の追加と開始・終了では、利用者の入力か、始まり方・終わる理由を読む。それを持たないイベントでは、いつも失敗する。
  const readable = hookEvents.templateEvents[args.kind]
  const silent = chosen.filter(target => target !== 'copilot').flatMap(specs).map(spec => spec.split(':')[0]).find(event => readable && !readable.includes(event))
  if (silent) throw Error(`${silent} の入力には、${args.kind} の判定に使う項目が無い。${args.kind} は ${readable.join('・')} に登録する。ほかのイベントなら、種類を advice か guard にする`)
  const entry = { kind: args.kind, summary, module, shared: ['launch'], ...(args.kind === 'guard' && { markers: args.marker ? Object.fromEntries(watched.map(event => [event, args.marker])) : 'always' }) }
  plan.write(definitions, { ...data, features: { ...data.features, [feature]: entry } }, { update: true })
  plan.write(`${coreOf(name)}/${module}`, template('feature.mjs.tmpl', { summary, feature, plugin: name, states: { guard: 'allow・deny・error（deny と error には、理由コードを付ける）', context: '追加する文脈（context）・skipped・error', lifecycle: 'ok・skipped・error', advice: 'ok・finding・skipped・error' }[args.kind] }))
  placeShared(plan, 'launch')
  for (const target of chosen) {
    const folder = adapterOf(target, name)
    if (!exists(root, `${folder}/adapter.json`)) throw Error(`アダプターが無い: ${folder}`)
    const path = `${folder}/hooks.json`
    const registered = read(root, path)
    const hooks = registered ? parse(registered, path) : { formatVersion: 1, features: {} }
    const events = {}
    for (const spec of specs(target)) {
      const [event, ...rest] = spec.split(':')
      const spelled = target === 'copilot' ? event[0].toLowerCase() + event.slice(1) : event
      if (!hookEvents[target].includes(spelled)) throw Error(`${target} に無いイベント: ${spelled}`)
      const matcher = rest.join(':')
      events[spelled] = [...(events[spelled] ?? []), target === 'copilot' ? { type: 'command', timeoutSec: timeout, ...(matcher && { matcher }) } : { ...(matcher && { matcher }), hooks: [{ type: 'command', timeout }] }]
    }
    plan.write(path, { ...hooks, features: { ...hooks.features, [feature]: events } }, { update: true })
    const run = `${folder}/run.mjs`
    const root_ = target === 'claude-code' ? '..' : '../..'
    const row = `  '${feature}': { load: () => import('${root_}/${module}'), limitMs: ${Math.max(1000, timeout * 1000 - 3000)} }`
    if (read(root, run) === null) plan.write(run, template('run.mjs.tmpl', { host: hosts[target].name, root: root_, features: row }))
    else {
      // 雛形から作った入口なら、処理の一覧に足す。書き方を変えてある入口は、人が足す。
      const before = decode(plan.current(run))
      const after = before.replace(/^const features = \{\n((?: {2}'[a-z0-9-]+': \{ load: \(\) => import\('[^'\n]+'\), limitMs: \d+ \},?\n)+)\}$/m, (_, rows) => `const features = {\n${rows.trimEnd().replace(/,?$/, ',')}\n${row}\n}`)
      if (after !== before) plan.write(run, after, { update: true })
      else plan.notes.push(`${run} に、${feature} の読み込みと、自分で終える上限を足す:${row.slice(1)}`)
    }
  }
  needNode(plan, name, args.kind === 'guard' ? 'フックに使う。無いと、守りの対象があるときの操作は止まる' : 'フックに使う。無いと、調べずに通す', chosen)
  plan.edit(`${sourceOf(name)}/targets.json`, value => ({
    ...value, features: [...value.features, feature], shared: [...new Set([...value.shared, 'launch'])],
    targets: Object.fromEntries(Object.entries(value.targets).map(([target, item]) => [target, classify(item, `hook:${feature}`, chosen.includes(target), target === 'portable' ? '標準版は固有機能を持たない' : args.kind === 'guard' ? '拒否を保証できない' : '登録していない')]))
  }))
  // 守りを出さない配布先の補足に、保護が無いことを書く。Skill は、操作の前にこれを示す。
  if (args.kind === 'guard') {
    for (const target of Object.keys(parse(decode(plan.current(`${sourceOf(name)}/targets.json`)), 'targets.json').targets)) {
      const notes = `${adapterOf(target, name)}/host.md`
      if (chosen.includes(target) || !plan.current(notes)) continue
      plan.write(notes, `${decode(plan.current(notes)).trimEnd()}\n\n## 保護が無いこと\n\nこの配布物は、守り \`${feature}\`（${summary}）を含まない。保護は無い。守りを前提にする操作の前に、このことを利用者に示す。\n`, { update: true })
    }
  }
  if (args.kind === 'guard' && !args.marker) plan.notes.push('目印が無いので、いつも守る。Node.js の無い端末では、対象の道具が全て止まる。守る対象があるときだけ働かせるには、--marker で、利用者単位の領域からの相対の目印を指定する')
  plan.notes.push('共通処理は雛形のまま。判定を書き、run.mjs の入出力を確かめる。フックが増えるので、台帳の承認待ちに書く')
  return plan
}

export function addAgent(root, args) {
  const { name } = args
  requireSource(root, name)
  const agent = identifier(args.agent)
  const description = line(args.description, 'description')
  const plan = new Plan(root)
  plan.write(`${coreOf(name)}/agents/${agent}.md`, template('agent.md.tmpl', { agent, description, summary: JSON.stringify(description) }))
  if (exists(root, `${adapterOf('claude-code', name)}/adapter.json`)) {
    plan.write(`${adapterOf('claude-code', name)}/agents/${agent}.json`, { formatVersion: 1, frontmatter: { model: args.model ?? 'sonnet', tools: args.tools ?? 'Read, Grep, Glob' } })
  }
  return plan
}

export function addCommand(root, args) {
  const { name } = args
  requireSource(root, name)
  const command = identifier(args.command)
  const skill = identifier(args.skill)
  if (!exists(root, `${coreOf(name)}/skills/${skill}/SKILL.md`)) throw Error(`呼び出す Skill が無い: ${skill}`)
  if (isDirectory(root, `${coreOf(name)}/skills/${command}`)) throw Error(`Skill と名前が重なる: ${command}`)
  if (!exists(root, `${adapterOf('claude-code', name)}/adapter.json`)) throw Error('コマンドは Claude Code だけの機能。Claude Code のアダプターが無い')
  const plan = new Plan(root)
  plan.write(`${adapterOf('claude-code', name)}/commands/${command}.md`, template('command.md.tmpl', { plugin: name, skill, summary: JSON.stringify(line(args.description, 'description', 60)), hint: JSON.stringify(args.hint ?? '<対象>') }))
  plan.notes.push('ほかのホストでは、同じ入口を Skill で用意する')
  return plan
}

// 組み立てた結果で、配布物と対応表を置き換える。
export function placeOutputs(root, name, built) {
  const plan = new Plan(root)
  for (const target of targets) {
    const directory = outputOf(target, name)
    const output = built.outputs.find(item => item.target === target)
    if (isDirectory(root, directory)) {
      const problems = []
      for (const { path } of listFiles(root, directory, problems)) if (!output?.files.has(path)) plan.remove(`${directory}/${path}`)
      if (problems.length) throw Error(`配布物の中に、リンクか通常でないファイルがある。中身を確かめて取り除く: ${problems.map(({ path }) => `${directory}/${path}`).join('、')}`)
    }
    if (output) for (const [path, data] of output.files) plan.write(`${directory}/${path}`, data, { update: true })
  }
  plan.write(mapOf(name), built.map, { update: true })
  return plan
}
