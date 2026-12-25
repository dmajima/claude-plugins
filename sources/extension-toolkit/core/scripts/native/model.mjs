// 1 つのプラグインの正本を読み、意味の食い違いを見つける。ここでは何も書かない。
import { adapterEntries, adapterRequired, agentOverlayFields, allowedManifestFields, assetPlugins, coreEntries, coreRequired, forbiddenScriptFolders,
  handlerFields, hookEvents, managedManifestFields, restrictionFields, schemas, skillEntries, skillLineLimit, skillOverlayFields, skillRequired } from './rules.mjs'
import { adapterOf, catalogs, coreOf, decode, identifier, listFiles, parseVersion, portableName, readBytes, sourceOf, targets } from './files.mjs'
import { validateSchema } from './schema.mjs'
import { findExpansion, isText, parseFrontmatter } from './text.mjs'

export const testPath = path => /(^|\/)(tests?|__tests__)\//.test(path) || /(^|\/)(test_[^/]+\.(py|sh)|[^/]+\.test\.(mjs|js|cjs|ts))$/.test(path)
const top = path => path.split('/')[0]
const nonempty = value => typeof value === 'string' && value.trim() !== ''

// ディレクトリの中身を Map(パス → 内容) で読む。文字コード・改行・リンク・名前の決まりも見る。
export function readFolder(root, directory, report) {
  const files = new Map()
  const problems = []
  for (const { path, executable } of listFiles(root, directory, problems)) {
    const where = `${directory}/${path}`
    if (!portableName(path)) report.add('PATH_NAME', where)
    if (executable) report.add('MODE_EXECUTABLE', where)
    files.set(path, readBytes(root, where))
  }
  for (const { path } of problems) report.add('PATH_LINK', `${directory}/${path}`)
  checkTexts(files, directory, report)
  return files
}

export function checkTexts(files, directory, report) {
  const spelled = new Map()
  for (const [path, data] of files) {
    const where = `${directory}/${path}`
    // 途中のディレクトリの大小文字の違いも、Windows では 1 つに重なる。
    for (let at = path.indexOf('/'); ; at = path.indexOf('/', at + 1)) {
      const part = at < 0 ? path : path.slice(0, at)
      const known = spelled.get(part.toLowerCase())
      if (known !== undefined && (known !== part || at < 0)) report.add('PATH_CASE', where, known)
      if (known === undefined) spelled.set(part.toLowerCase(), part)
      if (at < 0) break
    }
    if (!isText(path)) continue
    let text
    try { text = decode(data) } catch {
      report.add('TEXT_ENCODING', where)
      continue
    }
    if (text.startsWith('\uFEFF')) report.add('TEXT_BOM', where)
    if (text.includes('\r')) report.add('TEXT_NEWLINE', where)
    if (path.endsWith('.ps1') && /[^\x00-\x7f]/.test(text)) report.add('TEXT_ASCII', where)
  }
}

function readJson(files, path, directory, report, schemaName, code) {
  const data = files.get(path)
  if (!data) return null
  const where = `${directory}/${path}`
  let value
  try { value = JSON.parse(decode(data)) } catch {
    report.add('SOURCE_JSON', where)
    return null
  }
  if (schemaName) for (const problem of validateSchema(schemas[schemaName], value)) report.add(code, where, `${problem.path} ${problem.message}`)
  return value
}

function checkLayout(files, directory, allowed, required, report) {
  const seen = new Set([...files.keys()].map(top))
  for (const entry of seen) if (!allowed.includes(entry)) report.add('LAYOUT_ENTRY', `${directory}/${entry}`)
  for (const entry of required) if (!files.has(entry)) report.add('LAYOUT_REQUIRED', `${directory}/${entry}`)
}

export function checkScriptFolders(files, directory, report) {
  for (const path of files.keys()) {
    const place = /^(?:skills\/[^/]+\/)?scripts\/([^/]+)\//.exec(path)
    if (place && forbiddenScriptFolders.includes(place[1])) report.add('LAYOUT_SCRIPTS', `${directory}/${path}`, `scripts/${place[1]}/ は業務の名前でない`)
    if (/^(?:skills\/[^/]+\/)?references\/scripts\//.test(path)) report.add('LAYOUT_SCRIPTS', `${directory}/${path}`, 'references/ の中にスクリプトを置かない')
    if (/^skills\/[^/]+\/scripts\/setup\//.test(path) || /^skills\/.*\/requirements[^/]*\.txt$/.test(path)) {
      report.add('LAYOUT_SCRIPTS', `${directory}/${path}`, '実行環境の構築は、プラグイン直下の scripts/setup/ に 1 組だけ置く')
    }
  }
}

function checkManifest(manifest, name, directory, report) {
  const where = `${directory}/plugin.json`
  for (const problem of validateSchema(schemas.plugin, manifest)) report.add('MANIFEST_SCHEMA', where, `${problem.path} ${problem.message}`)
  // 名前空間は逆ドメイン名（規格 8 章）。Schema は値の型しか見ない。
  for (const key of Object.keys(manifest?.extensions ?? {})) if (!/^[a-z0-9](?:[a-z0-9-]*[a-z0-9])?(?:\.[a-z0-9](?:[a-z0-9-]*[a-z0-9])?)+$/i.test(key)) report.add('MANIFEST_SCHEMA', where, `extensions の ${key} は逆ドメイン名でない`)
  if (manifest?.name !== name) report.add('NAME_MISMATCH', where, `${manifest?.name} と ${name}`)
  try { identifier(manifest?.name) } catch { report.add('RELEASE_NAME', where, String(manifest?.name)) }
  if (!nonempty(manifest?.description)) report.add('RELEASE_FIELD', where, 'description')
  if (!nonempty(manifest?.author?.name)) report.add('RELEASE_FIELD', where, 'author.name')
  try { parseVersion(manifest?.version) } catch { report.add('RELEASE_FIELD', where, 'version は数値 3 要素') }
  if (!nonempty(manifest?.license)) report.add('RELEASE_FIELD', where, 'license')
  else if (manifest.license !== 'MIT') report.add('RELEASE_LICENSE', where, `license は MIT（${manifest.license}）`)
}

function checkLicense(files, directory, report) {
  const license = files.get('LICENSE')?.toString('utf8') ?? ''
  if (license && (!/^MIT License\n/.test(license) || !/^Copyright \(c\) \S.* \S.*$/m.test(license) || /\{[a-z_]+\}/.test(license) ||
      !license.includes('THE SOFTWARE IS PROVIDED "AS IS"'))) report.add('RELEASE_LICENSE', `${directory}/LICENSE`)
  const notices = files.has('THIRD_PARTY_NOTICES.md')
  const texts = [...files.keys()].some(path => path.startsWith('licenses/'))
  if (notices !== texts) report.add('RELEASE_NOTICES', directory)
}

const standardFields = ['name', 'description', 'license', 'compatibility', 'metadata']
export function checkSkillText(name, text, where, report, { source }) {
  let parsed
  try { parsed = parseFrontmatter(text) } catch (error) {
    report.add('SKILL_FRONTMATTER', where, error.message)
    return null
  }
  const { fields, others } = parsed
  if (source) for (const key of Object.keys(fields)) if (!standardFields.includes(key)) report.add('SKILL_FIELD', where, key)
  const length = value => typeof value === 'string' ? [...value].length : 0
  if (fields.name !== name || others.includes('name') || !/^[a-z0-9]+(?:-[a-z0-9]+)*$/.test(name) || length(name) > 64) report.add('SKILL_NAME', where, String(fields.name))
  if (others.includes('description') || length(fields.description) < 1 || length(fields.description) > 1024) report.add('SKILL_DESCRIPTION', where, `${length(fields.description)} 文字`)
  if (fields.compatibility !== undefined && (length(fields.compatibility) < 1 || length(fields.compatibility) > 500)) report.add('SKILL_COMPATIBILITY', where, `${length(fields.compatibility)} 文字`)
  const loose = others.filter(key => key.startsWith('metadata.'))
  if (fields.metadata !== undefined && (typeof fields.metadata !== 'object' || Array.isArray(fields.metadata) || loose.length)) report.add('SKILL_METADATA', where, loose.length ? `${loose.join('・')} は、引用符で囲む` : '')
  const lines = text.split('\n').length - (text.endsWith('\n') ? 1 : 0)
  if (lines > skillLineLimit) report.add('SKILL_LINES', where, `${lines} 行`)
  return parsed
}

function checkClassification(selection, directory, report) {
  const where = `${directory}/targets.json`
  const ids = [...(selection.skills ?? []).map(id => `skill:${id}`), ...(selection.mcpServers ?? []).map(id => `mcp:${id}`), ...(selection.features ?? []).map(id => `hook:${id}`)]
  const classes = {}
  for (const target of targets) {
    const entry = selection.targets?.[target]
    if (!entry) continue
    const groups = { required: entry.required ?? [], optional: entry.optional ?? [], unsupported: Object.keys(entry.unsupported ?? {}) }
    const all = Object.values(groups).flat()
    for (const id of ids) {
      const count = all.filter(item => item === id).length
      if (count === 0) report.add('ID_UNCLASSIFIED', where, `${target} の ${id}`)
      if (count > 1) report.add('ID_DUPLICATED', where, `${target} の ${id}`)
    }
    for (const id of all) if (!ids.includes(id)) report.add('ID_UNKNOWN', where, `${target} の ${id}`)
    const enabled = [...groups.required, ...groups.optional]
    classes[target] = { ...groups, enabled, has: (kind, id) => enabled.includes(`${kind}:${id}`), reasons: entry.unsupported ?? {} }
  }
  return classes
}

function loadAdapter(root, target, name, report) {
  const directory = adapterOf(target, name)
  const files = readFolder(root, directory, report)
  if (!files.size) {
    report.add('ADAPTER_MISSING', directory)
    return null
  }
  checkLayout(files, directory, adapterEntries[target], adapterRequired, report)
  const settings = readJson(files, 'adapter.json', directory, report, 'adapter', 'ADAPTER_SCHEMA')
  if (settings) {
    if (settings.target !== target) report.add('ADAPTER_MISSING', `${directory}/adapter.json`, `target が ${settings.target}`)
    if (settings.catalog && settings.catalog.file !== catalogs[target]) report.add('ADAPTER_SCHEMA', `${directory}/adapter.json`, `掲載先は ${catalogs[target]}`)
    if (['codex', 'claude-code'].includes(target) && !nonempty(settings.display?.category)) report.add('ADAPTER_SCHEMA', `${directory}/adapter.json`, 'display.category が要る')
    const managed = managedManifestFields[target] ?? []
    for (const key of Object.keys(settings.manifest ?? {})) {
      if (managed.includes(key) || (allowedManifestFields[target] && !allowedManifestFields[target].includes(key))) report.add('MANIFEST_FIELD', `${directory}/adapter.json`, key)
    }
  }
  const overlays = (folder, allowed) => {
    const result = {}
    for (const path of files.keys()) {
      if (top(path) !== folder) continue
      const id = /^[^/]+\/([a-z0-9-]+)\.json$/.exec(path)?.[1]
      if (!id) {
        report.add('LAYOUT_ENTRY', `${directory}/${path}`)
        continue
      }
      const value = readJson(files, path, directory, report, 'overlay', 'OVERLAY_SCHEMA')
      for (const key of Object.keys(value?.frontmatter ?? {})) if (!allowed.includes(key)) report.add('OVERLAY_FIELD', `${directory}/${path}`, key)
      result[id] = value?.frontmatter ?? {}
    }
    return result
  }
  return {
    directory, files, settings,
    skills: overlays('skills', skillOverlayFields[target]),
    agents: overlays('agents', agentOverlayFields),
    hooks: readJson(files, 'hooks.json', directory, report, 'hooks', 'HOOKS_SCHEMA')?.features ?? {},
    commands: [...files.keys()].filter(path => top(path) === 'commands')
  }
}

function checkHooks(model, target, adapter, report) {
  const where = `${adapter.directory}/hooks.json`
  const groups = model.classes[target]
  const enabled = model.selection.features.filter(id => groups.has('hook', id))
  for (const id of enabled) if (!adapter.hooks[id]) report.add('FEATURE_UNREGISTERED', where, id)
  if (enabled.length && !adapter.files.has('run.mjs')) report.add('FEATURE_FILE', `${adapter.directory}/run.mjs`)
  for (const [id, events] of Object.entries(adapter.hooks)) {
    const feature = model.features[id]
    // 登録があっても、出力するかは targets.json だけで決める。分類の無い機能だけを誤りとする。
    if (!feature || !model.selection.features.includes(id)) {
      report.add('FEATURE_UNEXPECTED', where, id)
      continue
    }
    if (feature.kind === 'guard' && groups.has('hook', id) && !hookEvents.guardEvents[target]) report.add('GUARD_UNSUPPORTED', where, id)
    for (const [event, entries] of Object.entries(events ?? {})) {
      const place = `${id} の ${event}`
      if (!hookEvents[target].includes(event)) report.add('HOOK_EVENT', where, place)
      if (feature.kind === 'guard' && hookEvents.guardEvents[target] && !hookEvents.guardEvents[target].includes(event)) report.add('GUARD_UNSUPPORTED', where, place)
      if (feature.markers && feature.markers !== 'always' && !feature.markers[event] && target !== 'copilot') report.add('HOOK_HANDLER', where, `${place} の目印が features.json に無い`)
      const handlers = target === 'copilot' ? entries : entries.flatMap(group => {
        const extra = Object.keys(group).filter(key => !['matcher', 'hooks'].includes(key))
        if (extra.length || !Array.isArray(group.hooks) || !group.hooks.length) report.add('HOOK_HANDLER', where, `${place} の形`)
        return Array.isArray(group.hooks) ? group.hooks : []
      })
      for (const entry of entries) {
        if (entry.matcher === undefined) continue
        try { new RegExp(entry.matcher) } catch { report.add('HOOK_HANDLER', where, `${place} の matcher`) }
      }
      for (const item of handlers) {
        const unknown = Object.keys(item ?? {}).filter(key => !handlerFields[target].includes(key))
        const limit = target === 'copilot' ? item?.timeoutSec : item?.timeout
        if (unknown.length) report.add('HOOK_HANDLER', where, `${place} に ${unknown.join('・')} は書けない`)
        if (item?.type !== 'command') report.add('HOOK_HANDLER', where, `${place} の type は command`)
        if (!Number.isInteger(limit) || limit <= 0) report.add('HOOK_HANDLER', where, `${place} に打ち切りの秒数が要る`)
      }
    }
  }
}

function checkRestrictions(model, report) {
  const declared = model.selection.restrictions ?? {}
  for (const skill of Object.keys(declared)) if (!model.selection.skills.includes(skill)) report.add('ID_UNKNOWN', `${model.source}/targets.json`, `restrictions の ${skill}`)
  for (const target of Object.keys(model.classes)) {
    const adapter = model.adapters[target]
    if (!adapter) continue
    for (const skill of model.selection.skills) {
      const overlay = adapter.skills[skill] ?? {}
      const where = `${adapter.directory}/skills/${skill}.json`
      for (const [kind, fields] of Object.entries(restrictionFields)) {
        const field = fields[target]
        const wanted = declared[skill]?.includes(kind)
        const present = field && Object.hasOwn(overlay, field[0]) && field[1](overlay[field[0]])
        if (wanted && model.classes[target].has('skill', skill) && !present) report.add('RESTRICTION_UNEXPRESSED', where, `${kind}${field ? `。${field[0]} が要る` : '。この配布先では表せないので、未対応に分類する'}`)
        if (present && !wanted) report.add('RESTRICTION_UNDECLARED', where, `${field[0]} は ${kind}`)
      }
    }
  }
}

// 正本の全体を読む。shared は共有の正本の置き場（省略時は同じリポジトリの sources/_shared）。
export function loadPlugin(root, name, report, { shared = { root, directory: 'sources/_shared' } } = {}) {
  identifier(name)
  const source = sourceOf(name)
  const core = coreOf(name)
  const files = readFolder(root, core, report)
  checkLayout(files, core, coreEntries, coreRequired, report)
  const selection = readJson(readTop(root, source, report), 'targets.json', source, report, 'targets', 'TARGETS_SCHEMA')
  if (!selection || report.failed && !Array.isArray(selection.skills)) {
    if (!selection) report.add('LAYOUT_REQUIRED', `${source}/targets.json`)
    return null
  }
  for (const key of ['skills', 'mcpServers', 'features', 'shared', 'dependencies']) if (!Array.isArray(selection[key])) return null
  const manifest = readJson(files, 'plugin.json', core, report)
  const definitions = readJson(files, 'features.json', core, report, 'features', 'FEATURES_SCHEMA')
  const mcp = readJson(files, 'mcp.json', core, report, 'mcp', 'MCP_SCHEMA')
  if (!manifest) return null
  checkManifest(manifest, name, core, report)
  checkLicense(files, core, report)
  checkScriptFolders(files, core, report)
  if (selection.name !== name) report.add('NAME_MISMATCH', `${source}/targets.json`, `${selection.name} と ${name}`)
  if ([...files.keys()].some(path => top(path) === 'assets') && !assetPlugins.includes(name)) report.add('LAYOUT_ENTRY', `${core}/assets`, 'ルートの assets/ は使わない')
  for (const path of ['references/host.md', 'scripts/_shared']) if ([...files.keys()].some(file => file === path || file.startsWith(path + '/'))) report.add('LAYOUT_ENTRY', `${core}/${path}`, '生成されるので、正本に置かない')

  const model = { root, name, source, core, files, selection, manifest, mcp, features: definitions?.features ?? {}, adapters: {}, shared: {}, classes: checkClassification(selection, source, report) }
  for (const target of Object.keys(model.classes)) {
    const adapter = loadAdapter(root, target, name, report)
    if (adapter) model.adapters[target] = adapter
  }

  const present = new Set([...files.keys()].map(path => /^skills\/([^/]+)\//.exec(path)?.[1]).filter(Boolean))
  for (const path of files.keys()) if (/^skills\/[^/]+$/.test(path)) report.add('LAYOUT_ENTRY', `${core}/${path}`)
  for (const skill of selection.skills) if (!files.has(`skills/${skill}/SKILL.md`)) report.add('SKILL_MISSING', `${core}/skills/${skill}`)
  for (const skill of present) {
    const directory = `${core}/skills/${skill}`
    const inside = new Map([...files].filter(([path]) => path.startsWith(`skills/${skill}/`)).map(([path, data]) => [path.slice(`skills/${skill}/`.length), data]))
    checkLayout(inside, directory, skillEntries, skillRequired, report)
    if (inside.has('SKILL.md')) checkSkillText(skill, inside.get('SKILL.md').toString('utf8'), `${directory}/SKILL.md`, report, { source: true })
    if (!selection.skills.includes(skill)) report.add('SKILL_UNLISTED', directory)
  }
  for (const [path, data] of files) {
    if (!/^agents\/[^/]+\.md$/.test(path)) {
      if (top(path) === 'agents') report.add('LAYOUT_ENTRY', `${core}/${path}`)
      continue
    }
    try {
      const { fields } = parseFrontmatter(data.toString('utf8'))
      const extra = Object.keys(fields).filter(key => !['name', 'description'].includes(key))
      if (extra.length || fields.name !== path.slice(7, -3) || !nonempty(fields.description)) report.add('SKILL_FIELD', `${core}/${path}`, '役割定義は name（ファイル名と一致）と description だけ')
    } catch (error) { report.add('SKILL_FRONTMATTER', `${core}/${path}`, error.message) }
  }
  for (const server of selection.mcpServers) if ((!files.has('mcp.json') || mcp?.mcpServers) && !mcp?.mcpServers?.[server]) report.add('MCP_MISSING', `${core}/mcp.json`, server)

  const sharedNames = new Set(selection.shared)
  for (const id of selection.features) {
    const feature = model.features[id]
    if (!feature) {
      report.add('FEATURE_UNDEFINED', `${core}/features.json`, id)
      continue
    }
    for (const path of [feature.module, ...(feature.requires ?? [])]) if (!files.has(path)) report.add('FEATURE_FILE', `${core}/${path}`, id)
    for (const item of feature.shared ?? []) if (!sharedNames.has(item)) report.add('SHARED_MISSING', `${source}/targets.json`, `${id} が使う ${item}`)
    if (!sharedNames.has('launch')) report.add('SHARED_MISSING', `${source}/targets.json`, `${id} を起こす launch`)
  }
  for (const item of sharedNames) {
    const content = readFolder(shared.root, `${shared.directory}/${item}`, report)
    for (const path of [...content.keys()]) if (testPath(path)) content.delete(path)
    if (!content.size) report.add('SHARED_MISSING', `${shared.directory}/${item}`)
    model.shared[item] = content
  }
  for (const [target, adapter] of Object.entries(model.adapters)) if (target !== 'portable') checkHooks(model, target, adapter, report)
  checkRestrictions(model, report)
  for (const path of model.adapters['claude-code']?.commands ?? []) {
    const id = /^commands\/([a-z0-9-]+)\.md$/.exec(path)?.[1]
    if (!id) report.add('LAYOUT_ENTRY', `${model.adapters['claude-code'].directory}/${path}`)
    else if (present.has(id)) report.add('COMMAND_COLLISION', `${model.adapters['claude-code'].directory}/${path}`, id)
  }
  for (const [target, adapter] of Object.entries(model.adapters)) {
    for (const id of Object.keys(adapter.skills)) if (!selection.skills.includes(id)) report.add('ID_UNKNOWN', `${adapter.directory}/skills/${id}.json`)
    // 名前つきの引数（$名前）も、Claude Code が本文で置き換える。
    for (const [id, overlay] of Object.entries(adapter.skills)) {
      const names = [overlay.arguments ?? []].flat().flatMap(item => String(item).split(/\s+/)).filter(item => /^\w+$/.test(item))
      const text = files.get(`skills/${id}/SKILL.md`)?.toString('utf8')
      const hit = names.length && text ? findExpansion(text, names) : null
      if (hit) report.add('HOST_EXPANSION', `${core}/skills/${id}/SKILL.md`, `${hit.line} 行目の ${hit.form}`)
    }
    for (const id of Object.keys(adapter.agents)) if (!files.has(`agents/${id}.md`)) report.add('ID_UNKNOWN', `${adapter.directory}/agents/${id}.json`)
    if (target !== 'claude-code' && adapter.commands.length) report.add('LAYOUT_ENTRY', `${adapter.directory}/commands`)
  }
  for (const path of selection.bundle?.tests ?? []) if (!files.has(path) || !testPath(path)) report.add('BUNDLE_INVALID', `${source}/targets.json`, path)
  for (const { from, to } of selection.bundle?.references ?? []) if (!files.has(from) || !/^skills\/[^/]+\/references\//.test(to) || files.has(to)) report.add('BUNDLE_INVALID', `${source}/targets.json`, `${from} → ${to}`)
  return model
}

// sources/<名前>/ の直下は targets.json と core/ だけ。
function readTop(root, source, report) {
  const files = new Map()
  const problems = []
  const found = listFiles(root, source, problems)
  for (const { path } of problems) if (!path.startsWith('core/')) report.add('PATH_LINK', `${source}/${path}`)
  for (const { path } of found) {
    if (path.startsWith('core/')) continue
    if (path !== 'targets.json') report.add('LAYOUT_ENTRY', `${source}/${path}`)
    else files.set(path, readBytes(root, `${source}/${path}`))
  }
  checkTexts(files, source, report)
  return files
}
