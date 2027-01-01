// 読み込んだ正本から、配布先ごとのファイル一式を組み立てる。書き出しはしない。
import { posix } from 'node:path'
import { byteOrder, decode, json, listDigest, sha256, targetTitles, treeSha } from './files.mjs'
import { agentOverlayFields, guideMarker, handler, hostNotes, launchLines, launchList, mcpSchemaUri, outputRules, pluginSchemaUri, requirementsMarker } from './rules.mjs'
import { bundledTest, testPath } from './model.mjs'
import { overlayFrontmatter } from './text.mjs'

const pick = (source, keys) => Object.fromEntries(keys.filter(key => source[key] !== undefined).map(key => [key, source[key]]))
// 縦線は、コードの中でも列の区切りになる（依存の版の「^1.0.0 || ^2.0.0」など）。
const table = rows => rows.map(row => `| ${row.map(cell => cell.replace(/(?<!\\)\|/g, '\\|')).join(' | ')} |`).join('\n')

class Output {
  constructor(target, name, report) {
    Object.assign(this, { target, name, report, files: new Map(), origins: new Map(), excluded: [] })
  }

  add(path, data, from, how, features = []) {
    const lower = path.toLowerCase()
    if ([...this.files.keys()].some(known => known.toLowerCase() === lower)) {
      this.report.add('PATH_DUPLICATE', `distributions/${this.target}/${this.name}/${path}`, `${this.origins.get(path)?.from ?? ''} と ${from}`)
      return
    }
    this.files.set(path, Buffer.isBuffer(data) ? data : Buffer.from(data))
    this.origins.set(path, { from, how, ...(features.length && { features }) })
  }
}

const descriptionOf = (model, adapter) => adapter.settings?.display?.description ?? model.manifest.description

function standardManifest(model, target, adapter, hasHooks) {
  const base = pick(model.manifest, ['name', 'version', 'description', 'author', 'homepage', 'repository', 'license', 'keywords'])
  const manifest = { $schema: pluginSchemaUri, ...base, description: descriptionOf(model, adapter) }
  if (target !== 'codex') return manifest
  // interface を置くと、Codex は標準項目からの導出をやめて丸ごと置き換える。だから導出される項目を全て書く。
  const display = adapter.settings?.display ?? {}
  const extension = {
    interface: {
      displayName: display.displayName ?? model.name,
      shortDescription: manifest.description,
      longDescription: manifest.description,
      developerName: model.manifest.author?.name,
      category: display.category,
      ...(model.manifest.homepage && { websiteUrl: model.manifest.homepage }),
      ...display.interface
    },
    ...(hasHooks && { hooks: `./${outputRules.codex.hooks}/hooks.json` }),
    ...adapter.settings?.manifest
  }
  return { ...manifest, extensions: { 'com.openai': extension } }
}

function claudeManifest(model, adapter) {
  const dependencies = model.selection.dependencies
  return {
    ...pick(model.manifest, ['name', 'version']), description: descriptionOf(model, adapter),
    ...pick(model.manifest, ['author', 'homepage', 'repository', 'license', 'keywords']),
    ...(dependencies.length && { dependencies }), ...adapter.settings?.manifest
  }
}

// cwd は、展開した後も、基準のディレクトリの中に収まること（規格 7.2.1）。
const escapes = cwd => posix.normalize(cwd.replace(/^(?:\$\{PLUGIN_(?:ROOT|DATA)\}|\.)(?:\/|$)/, '').replaceAll('\\', '/') || '.').split('/')[0] === '..'

const loopback = host => host === 'localhost' || /^127(?:\.\d{1,3}){3}$/.test(host) || host === '[::1]'
function checkRemote(server, where, report) {
  let url = null
  try { url = new URL(server.url) } catch { /* 下で断る */ }
  if (!url || !/^https?:\/\/[^/]/i.test(server.url)) return report.add('MCP_URL', where, '絶対 URL でない')
  if (url.username || url.password || server.url.includes('#') || (url.protocol === 'http:' && !loopback(url.hostname))) report.add('MCP_URL', where)
  const names = Object.keys(server.headers ?? {})
  const values = Object.values(server.headers ?? {})
  // 値は、制御文字（タブを除く）を含まず、前後に空白を持たない（RFC 9110 の 5.5 節）。
  if (names.some(name => !/^[!#$%&'*+.^_`|~0-9A-Za-z-]+$/.test(name)) || new Set(names.map(name => name.toLowerCase())).size !== names.length ||
      values.some(value => /[\x00-\x08\x0a-\x1f\x7f]|^[ \t]|[ \t]$/.test(value))) report.add('MCP_HEADERS', where)
  if ([server.url, ...names, ...values].some(text => text.includes('${'))) report.add('MCP_NOT_EXPANDED', where)
}

// 標準のサーバー定義を、Claude Code の .mcp.json の形に変える。変換を確かめられていない定義は使わない。
function claudeServer(server, where, report) {
  const swap = value => {
    const rest = value.replaceAll('${PLUGIN_ROOT}', '').replaceAll('${PLUGIN_DATA}', '')
    if (rest.includes('${')) report.add('MCP_CLAUDE_VARIABLE', where, value)
    return value.replaceAll('${PLUGIN_ROOT}', '${CLAUDE_PLUGIN_ROOT}').replaceAll('${PLUGIN_DATA}', '${CLAUDE_PLUGIN_DATA}')
  }
  const map = record => Object.fromEntries(Object.entries(record).map(([key, value]) => [key, swap(value)]))
  if (server.type !== 'stdio') {
    // 規格は URL とヘッダーを文字のまま送るが、Claude Code は ${…} を展開する。2 つの変数を含めて、同じ意味に変換できない。
    for (const text of [server.url, ...Object.entries(server.headers ?? {}).flat()]) if (text.includes('${')) report.add('MCP_CLAUDE_VARIABLE', where, text)
    return { type: 'http', url: server.url, ...(server.headers && { headers: server.headers }) }
  }
  if (server.cwd !== undefined && server.cwd !== '${PLUGIN_ROOT}') report.add('MCP_CLAUDE_CWD', where, server.cwd)
  return {
    type: 'stdio', command: server.command, ...(server.args && { args: server.args.map(swap) }),
    env: { ...map(server.env ?? {}), PLUGIN_ROOT: '${CLAUDE_PLUGIN_ROOT}', PLUGIN_DATA: '${CLAUDE_PLUGIN_DATA}' }
  }
}

function emitMcp(model, target, out) {
  const selected = model.selection.mcpServers.filter(id => model.classes[target].has('mcp', id) && model.mcp?.mcpServers?.[id])
  if (!selected.length) return
  const where = `${model.core}/mcp.json`
  const standard = { $schema: mcpSchemaUri, mcpServers: Object.fromEntries(selected.map(id => [id, model.mcp.mcpServers[id]])) }
  // 書式は loadPlugin が見ている。ここでは、Schema に書けない意味の決まりを見る。
  for (const id of selected) {
    const server = standard.mcpServers[id]
    if (server?.type === 'sse') out.report.add('MCP_SSE', where, id)
    if (typeof server?.command === 'string' && server.command.startsWith('./')) out.report.add('MCP_COMMAND', where, id)
    if (typeof server?.command === 'string' && !/^[A-Za-z0-9_][A-Za-z0-9._+-]*$/.test(server.command) && !server.command.startsWith('./')) out.report.add('MCP_SCHEMA', where, `${id} の command は実行名 1 つ`)
    if (typeof server?.cwd === 'string' && escapes(server.cwd)) out.report.add('MCP_CWD', where, `${id} の ${server.cwd}`)
    // Windows の環境変数は、大小文字を区別しない。
    for (const key of Object.keys(server?.env ?? {})) if (/^plugin_(root|data)$/i.test(key)) out.report.add('MCP_SCHEMA', where, `${id} の env に予約名 ${key}`)
    for (const arg of server?.args ?? []) {
      const path = /^\$\{PLUGIN_ROOT\}\/([^$]+)$/.exec(arg)?.[1]
      if (path && !out.files.has(posix.normalize(path)) && ![...out.files.keys()].some(known => known.startsWith(posix.normalize(path).replace(/\/?$/, '/')))) out.report.add('MCP_FILE', where, `${id} の ${path}`)
    }
    if (typeof server?.url === 'string') checkRemote(server, `${where} の ${id}`, out.report)
  }
  if (out.report.items.some(item => item.where.startsWith(where) && item.severity === 'error')) return
  const content = target === 'claude-code' ? { mcpServers: Object.fromEntries(selected.map(id => [id, claudeServer(standard.mcpServers[id], `${where} の ${id}`, out.report)])) } : standard
  out.add(outputRules[target].mcp, json(content), where, target === 'claude-code' ? 'convert' : 'select')
}

function emitHooks(model, target, adapter, out) {
  const enabled = model.selection.features.filter(id => model.classes[target].has('hook', id) && model.features[id] && adapter.hooks[id])
  if (!enabled.length) return
  const events = {}
  for (const id of enabled) {
    for (const [event, entries] of Object.entries(adapter.hooks[id])) {
      const build = item => handler(target, id, model.features[id], event, item)
      events[event] = [...(events[event] ?? []), ...entries.map(entry => target === 'copilot' ? build(entry) : { ...pick(entry, ['matcher']), hooks: (entry.hooks ?? []).map(build) })]
    }
  }
  const folder = outputRules[target].hooks
  out.add(`${folder}/hooks.json`, json(target === 'copilot' ? { version: 1, hooks: events } : { hooks: events }), `${adapter.directory}/hooks.json`, 'compose', enabled)
  const registered = Object.fromEntries(enabled.map(id => [id, Object.keys(adapter.hooks[id])]))
  out.add(`${folder}/${launchList}`, launchLines(model.name, model.features, registered), `${model.core}/features.json と ${adapter.directory}/hooks.json`, 'compose', enabled)
  if (adapter.files.has('run.mjs')) out.add(`${folder}/run.mjs`, adapter.files.get('run.mjs'), `${adapter.directory}/run.mjs`, 'copy', enabled)
}

const osNames = { windows: 'Windows', linux: 'Linux' }
function requirements(model, target, adapter) {
  const { host, os = [], runtimes = [] } = adapter.settings ?? {}
  const rows = [['項目', '内容'], ['---', '---'], ['配布先', targetTitles[target]]]
  if (host) {
    const surfaces = host.surfaces?.length ? `（${host.surfaces.join('、')}）` : ''
    rows.push(['ホスト', host.minimumVersion ? `${host.name}${surfaces} ${host.minimumVersion} 以上。機能上の下限で、この版での試験はしていない` : `${host.name}${surfaces}`])
    if (host.minimumVersion) rows.push(['確かめた版', 'マーケットプレイスの README に書く。下限との間の版は未確認'])
    for (const item of host.requirements ?? []) rows.push(['前提', item])
  }
  rows.push(['OS', `${os.map(item => osNames[item]).join('、')}（macOS は対象外。未実測）`])
  for (const item of runtimes) rows.push([item.name, `${item.minimumVersion} 以上。${item.purpose}。確かめ方: \`${item.check}\``])
  const dependencies = model.selection.dependencies.map(item => typeof item === 'string' ? `\`${item}\`` : `\`${item.name}\`${item.version ? `（${item.version}）` : ''}${item.marketplace ? `（カタログ ${item.marketplace}）` : ''}`)
  rows.push(['依存するプラグイン', dependencies.length ? dependencies.join('、') + (target === 'claude-code' ? '' : '。このホストは自動で導入しないので、先に導入する') : 'なし'])
  const missing = Object.entries(model.classes[target].reasons)
  const labels = { skill: 'スキル', mcp: 'MCP サーバー', hook: 'フック' }
  const limits = missing.length ? `\n\nこの配布先で使えない機能:\n\n${table([['機能', '理由'], ['---', '---'], ...missing.map(([id, reason]) => [`${labels[id.split(':')[0]]} \`${id.split(':')[1]}\``, reason])])}` : ''
  return table(rows) + limits
}

function emitReadme(model, target, adapter, out) {
  const where = `${model.core}/README.md`
  const source = model.files.get('README.md')
  let lines, guide
  // 文字として読めないことは、正本の検査が報告する。
  try {
    if (!source) return
    lines = decode(source).split('\n')
    guide = adapter.files.get('readme.md') ? decode(adapter.files.get('readme.md')).trim() : ''
  } catch { return }
  for (const marker of [requirementsMarker, guideMarker]) if (lines.filter(line => line.trim() === marker).length !== 1) out.report.add('README_MARKER', where, marker)
  const text = lines.map(line => line.trim() === requirementsMarker ? requirements(model, target, adapter) : line.trim() === guideMarker ? guide : line).join('\n')
  out.add('README.md', text, where, 'compose')
}

// 配布しないと決めている種類。理由を対応表に残す。
const withheld = {
  evals: '評価は配布しない',
  tests: '試験は配布しない。導入先の自己診断に使うものだけを bundle.tests に書く'
}

// 有効にした機能の実体が、出力にそろっていること。配布しない種類として除いたものの中に、実体が無いかを見る。
function checkComplete(model, target, out) {
  const need = (path, id) => { if (model.files.has(path) && !out.files.has(path)) out.report.add('OUTPUT_INCOMPLETE', `distributions/${target}/${model.name}/${path}`, id) }
  for (const id of model.selection.skills) if (model.classes[target].has('skill', id)) need(`skills/${id}/SKILL.md`, `skill:${id}`)
  for (const id of model.selection.features) {
    const feature = model.classes[target].has('hook', id) ? model.features[id] : null
    for (const path of feature ? [feature.module, ...(feature.requires ?? [])] : []) need(path, `hook:${id}`)
  }
}

// 1 つの配布先を組み立てる。{ files, origins, excluded, tree, digest, bytes } を返す。
export function emitTarget(model, target, report) {
  const adapter = model.adapters[target]
  const groups = model.classes[target]
  const out = new Output(target, model.name, report)
  for (const [id, reason] of Object.entries(groups.reasons)) out.excluded.push({ id, reason })
  const kinds = new Set()

  for (const [path, data] of model.files) {
    const from = `${model.core}/${path}`
    const parts = path.split('/')
    if (['plugin.json', 'features.json', 'mcp.json', 'README.md'].includes(path)) continue
    const kind = parts[0] === 'evals' || (parts[0] === 'skills' && parts[2] === 'evals') ? 'evals' : testPath(path) && !bundledTest(model.selection, path) ? 'tests' : null
    if (kind) {
      kinds.add(kind)
      continue
    }
    if (parts[0] === 'skills') {
      if (!groups.has('skill', parts[1])) continue
      if (parts.length === 3 && parts[2] === 'SKILL.md') {
        const extra = adapter?.skills[parts[1]]
        let text = data
        if (extra && Object.keys(extra).length) {
          try { text = overlayFrontmatter(decode(data), extra) } catch { continue /* 読めない frontmatter は正本の検査が報告する */ }
        }
        out.add(path, text, from, extra ? 'overlay' : 'copy')
        continue
      }
    }
    if (parts[0] === 'agents' && target === 'claude-code') {
      const extra = pick(adapter?.agents[parts[1]?.slice(0, -3)] ?? {}, agentOverlayFields)
      let text = data
      if (Object.keys(extra).length) {
        try { text = overlayFrontmatter(decode(data), extra) } catch { continue }
      }
      out.add(path, text, from, Object.keys(extra).length ? 'overlay' : 'copy')
      continue
    }
    out.add(path, data, from, testPath(path) ? 'bundle' : 'copy')
  }
  for (const kind of Object.keys(withheld)) if (kinds.has(kind)) out.excluded.push({ id: `files:${kind}`, reason: withheld[kind] })
  for (const { from, to } of model.selection.bundle?.references ?? []) {
    if (model.files.has(from) && groups.has('skill', to.split('/')[1])) out.add(to, model.files.get(from), `${model.core}/${from}`, 'bundle')
  }
  // 固有機能だけが使う共有スクリプトは、その機能を出力する対象にだけ複製する。
  for (const [item, content] of Object.entries(model.shared)) {
    const users = model.selection.features.filter(id => model.features[id]?.shared?.includes(item))
    const active = users.filter(id => groups.has('hook', id))
    if (users.length && !active.length) {
      out.excluded.push({ id: `shared:${item}`, reason: '使う機能を、この配布先に出力しない' })
      continue
    }
    for (const [path, data] of content) out.add(`scripts/_shared/${item}/${path}`, data, `sources/_shared/${item}/${path}`, 'share', active)
  }
  checkComplete(model, target, out)
  if (!adapter) return finish(out)
  if (adapter.files.has('host.md')) out.add(hostNotes, adapter.files.get('host.md'), `${adapter.directory}/host.md`, 'copy')
  if (target === 'claude-code') for (const path of adapter.commands) out.add(path, adapter.files.get(path), `${adapter.directory}/${path}`, 'copy')
  if (outputRules[target].hooks) emitHooks(model, target, adapter, out)
  emitMcp(model, target, out)
  emitReadme(model, target, adapter, out)
  const manifest = target === 'claude-code' ? claudeManifest(model, adapter) : standardManifest(model, target, adapter, out.files.has(`${outputRules[target].hooks}/hooks.json`))
  out.add(outputRules[target].manifest, json(manifest), `${model.core}/plugin.json と ${adapter.directory}/adapter.json`, 'compose')
  return finish(out)
}

function finish(out) {
  const files = new Map([...out.files].sort(([a], [b]) => byteOrder(a, b)))
  return { target: out.target, files, origins: out.origins, excluded: out.excluded, tree: files.size ? treeSha(files) : null, digest: listDigest(files), bytes: [...files.values()].reduce((sum, data) => sum + data.length, 0) }
}

// 正本と派生先の対応表。同じ内容を持つ配布先は 1 件にまとめる。
export function buildMap(model, outputs) {
  const rows = new Map()
  for (const output of outputs) {
    for (const [path, data] of output.files) {
      const { from, how, features } = output.origins.get(path)
      const row = { path, sha256: sha256(data), mode: '100644', from, how, ...(features && { features }) }
      const key = JSON.stringify(row)
      if (!rows.has(key)) rows.set(key, { ...row, targets: [] })
      rows.get(key).targets.push(output.target)
    }
  }
  return {
    formatVersion: 1, plugin: model.name, version: model.manifest.version, dependencies: model.selection.dependencies,
    outputs: Object.fromEntries(outputs.map(({ target, tree, digest, files, bytes, excluded }) => [target, { tree, digest, files: files.size, bytes, features: model.classes[target].enabled, excluded }])),
    files: [...rows.values()].sort((a, b) => byteOrder(a.path, b.path) || byteOrder(a.targets[0], b.targets[0]))
  }
}

