// Local generation only. No host CLI, network, implicit registration or Git writes.
import { existsSync, mkdirSync, renameSync, statSync, unlinkSync, writeFileSync } from 'node:fs'
import { randomUUID } from 'node:crypto'
import { dirname, join } from 'node:path'
import { fileURLToPath } from 'node:url'
import { parseArgs } from 'node:util'
import { catalogs, commandNames, hosts, identifier, inside, install, listingHeader, listingTitle,
  manifest, parse, parseVersion, read, readmeListing, rootPath, sharedHeader, unlisted } from './files.mjs'

const templates = rootPath(fileURLToPath(new URL('../../templates/', import.meta.url)))
const json = data => JSON.stringify(data, null, 2) + '\n'
function template(path, values = {}) {
  const text = read(templates, path)
  if (text === null) throw Error(`Missing template ${path}`)
  return text.replace(/\{\{([a-z]+)\}\}/g, (_, key) => {
    if (!Object.hasOwn(values, key)) throw Error(`Missing value ${key}`)
    return values[key]
  })
}

function field(value, option) {
  if (!value?.trim() || /[\x00-\x1f|<>]/.test(value)) throw Error(`Specify a single line for --${option}`)
  return value.trim()
}

function readmeRow(text, host, market, meta, firstRegistration, description) {
  const lines = text.split(/\r?\n/)
  const listing = readmeListing(lines, host, market.name)
  if (!listing && !firstRegistration) throw Error(`Missing README listing: ${host}`)
  const names = new Set(market.plugins.map(p => p.name))
  for (const name of listing?.rows.keys() ?? []) {
    if (!names.has(name)) throw Error(`Stale README entry: ${host}/${name}`)
  }
  const existing = listing?.allRows.get(meta.name)
  const cmd = '`' + install(meta.name, host, market.name) + '`'
  if (existing) {
    const { index, cells, version } = existing
    if (description !== undefined) cells[2] = ' ' + description + ' '
    cells[3] = cells[3].replace(version, meta.version)
    if (!listing.rows.has(meta.name)) cells[listing.column] = ' ' + cmd + ' '
    lines[index] = cells.join('|')
  } else {
    const tail = listing?.shared ? [unlisted, unlisted, unlisted] : [cmd]
    if (listing?.shared) tail[listing.column - 4] = cmd
    const row = `| \`${meta.name}\` | ${field(description ?? meta.description, 'description')} | ${meta.version} | ${tail.join(' | ')} |`
    if (!listing) return text.trimEnd() + `\n\n${listingTitle(host)}\n\n${listingHeader}\n|---|---|---|---|\n${row}\n`
    const later = [...listing.allRows.keys()].find(name => name.localeCompare(meta.name, 'en') > 0)
    lines.splice(listing.allRows.get(later)?.index ?? listing.end, 0, row)
  }
  return lines.join('\n')
}

function localSource(host, entry) {
  const path = './plugins/' + entry.name
  return host === 'claude' ? entry.source === path :
    entry.source?.source === 'local' && entry.source.path === path
}

// A shared row belongs to both catalogues. Validate the original files before
// planning a change, even when only one of its command columns will change.
function checkSharedListing(root, table, name) {
  const lines = table.split(/\r?\n/)
  if (!lines.some(line => line.trim() === sharedHeader)) return
  for (const host of hosts) {
    const file = catalogs[host]
    const raw = read(root, file)
    const catalog = raw === null ? null : parse(raw, file)
    const listing = readmeListing(lines, host, catalog?.name)
    if (!listing?.shared) continue
    const entries = catalog?.plugins ?? []
    const names = new Set(entries.map(p => identifier(p.name)))
    if (names.size !== entries.length || names.size !== listing.rows.size ||
        entries.some(p => !listing.rows.has(p.name) || !localSource(host, p))) {
      throw Error('Conflicting catalog or README: ' + host)
    }
    if (names.has(name) && read(root, manifest(name, host)) === null) {
      throw Error(`Missing ${host} manifest: ${name}`)
    }
  }
}

// Remove a listing only after checking the original table and the remaining consumers.
// No paths under plugins/ are ever scheduled for writing in this mode.
function unregister(root, table, host, market, name) {
  const lines = table.split(/\r?\n/)
  const listing = readmeListing(lines, host, identifier(market.name))
  const rows = listing?.rows
  if (!rows?.has(name)) throw Error(`Missing README entry: ${host}/${name}`)
  const names = new Set()
  for (const entry of market.plugins) {
    const key = identifier(entry.name)
    if (!localSource(host, entry) || names.has(key) || 'dependencies' in entry) throw Error(`Conflict: ${host}/${key}`)
    names.add(key)
    const file = manifest(key, host)
    const meta = parse(read(root, file), file)
    parseVersion(meta.version)
    if (meta.name !== key || rows.get(key)?.version !== meta.version) throw Error(`README mismatch: ${host}/${key}`)
    if (!Object.hasOwn(meta, 'dependencies')) continue
    if (host !== 'claude' || !Array.isArray(meta.dependencies)) throw Error('Invalid dependencies: ' + key)
    if (key === name) continue
    for (const dep of meta.dependencies) {
      const required = identifier(typeof dep === 'string' ? dep : dep?.name)
      if (dep.marketplace !== undefined && identifier(dep.marketplace) !== market.name) continue
      if (required === name) throw Error('Required by ' + key + ': ' + name)
    }
  }
  if ('dependencies' in market || rows.size !== names.size) throw Error('Conflicting catalog or README: ' + host)
  const { cells, index } = rows.get(name)
  if (listing.shared && cells[listing.other].trim() !== unlisted) {
    cells[listing.column] = ' ' + unlisted + ' '
    lines[index] = cells.join('|')
  } else lines.splice(index, 1)
  market.plugins = market.plugins.filter(entry => entry.name !== name)
  return lines.join('\n')
}

function run() {
  const { positionals, values: args } = parseArgs({
    allowPositionals: true,
    options: { ...Object.fromEntries(['root', 'host', 'name', 'skill', 'description', 'author', 'marketplace', 'copyright-holder', 'year']
      .map(key => [key, { type: 'string' }])), apply: { type: 'boolean' } }
  })
  const [action] = positionals
  if (positionals.length !== 1 || !['create', 'add-skill', 'register', 'unregister', 'sync-readme'].includes(action)) {
    throw Error('Expected create, add-skill, register, unregister or sync-readme')
  }
  if (['register', 'unregister', 'sync-readme'].includes(action) && !args.host) throw Error('Specify --host explicitly')
  if (action === 'unregister' && Object.keys(args).some(key => !['root', 'name', 'host', 'apply'].includes(key))) {
    throw Error('Only --root, --name, --host and --apply are supported for unregister')
  }
  if (action !== 'create' && (args.year !== undefined || args['copyright-holder'] !== undefined)) {
    throw Error('Copyright options require create')
  }
  if (args.year !== undefined && !/^[1-9]\d{3}$/.test(args.year)) throw Error('Expected a four-digit year')
  if (action === 'sync-readme' && args.description !== undefined && args.host !== 'claude') {
    throw Error('An explicit catalog description requires --host claude')
  }
  const target = args.host ?? 'both'
  const selected = target === 'both' ? hosts : [target]
  if (!selected.every(h => hosts.includes(h))) throw Error('Expected --host both|claude|codex')
  const root = rootPath(args.root)
  const changes = []
  function plan(file, text, update = false, old = read(root, file)) {
    if (old?.startsWith('\uFEFF') && !text.startsWith('\uFEFF')) text = '\uFEFF' + text
    if (old?.includes('\r\n')) text = text.replace(/\r?\n/g, '\r\n')
    if (old === text) return
    if (old !== null && !update) throw Error(`Conflict: ${file}`)
    changes.push({ file, old, text })
  }

  function instructions(name, skill, active) {
    return active.map(h => h === 'codex' ? '- Codex では `$' + name + ':' + skill + '` を選択する。' :
      '- Claude Code では `/' + name + ':' + skill + '` を実行する。').join('\n')
  }

  const audience = '## このドキュメントについて\n\n人間向けの利用ガイドです。AI エージェントは実行時にこの README を参照しません。'
  function planSkill(base, name, skill, description, procedure, active) {
    plan(base + '/SKILL.md', template('native/skill.md.tmpl', {
      skill, description, procedure, summary: JSON.stringify(description)
    }))
    plan(base + '/README.md', '# ' + skill + '\n\n' + description + '\n\n' + audience +
      '\n\n## 使い方\n\n' + instructions(name, skill, active) +
      '\n\n## 利用例\n\n「' + description + '」と依頼し、[スキル](SKILL.md) と [手順](' +
      procedure + ') に沿って対象と成果物を確認してください。\n')
  }

  if (action === 'add-skill') {
    const name = identifier(args.name)
    const skill = identifier(args.skill)
    const description = field(args.description, 'description')
    const active = hosts.filter(h => read(root, manifest(name, h)) !== null)
    if (!active.length || (args.host && active.join() !== selected.join())) {
      throw Error('Use the existing plugin hosts. Adding or removing a host requires separate review.')
    }
    for (const h of active) {
      const file = manifest(name, h)
      const m = parse(read(root, file), file)
      if (h === 'claude' && commandNames(inside(root, 'plugins/' + name), m).has(skill)) {
        throw Error('Command and skill collide: ' + skill)
      }
      if (m.name !== name || (m.skills && !['./skills', './skills/'].includes(m.skills))) {
        throw Error('Explicit skill selection requires separate review')
      }
    }
    const base = `plugins/${name}/skills/${skill}`
    planSkill(base, name, skill, description, 'references/procedures.md', active)
    plan(`${base}/references/procedures.md`, template('native/procedures.md'))
    plan(`${base}/references/progress-template.md`, template('native/progress.md'))
    if (changes.length && existsSync(inside(root, base))) throw Error(`Existing skill: ${skill}`)
  } else if (action === 'create') {
    const name = identifier(args.name)
    const skill = identifier(args.skill ?? name)
    const author = field(args.author, 'author')
    const description = field(args.description, 'description')
    const base = `plugins/${name}`
    const exists = existsSync(inside(root, base))
    const common = { name, version: '0.1.0', description, license: 'MIT', author: { name: author } }
    for (const h of selected) {
      const meta = h === 'codex' ? { ...common, skills: './skills/', interface: { displayName: name } } : common
      plan(manifest(name, h), json(meta))
    }
    planSkill(`${base}/skills/${skill}`, name, skill, description, '../../references/procedures.md', selected)
    plan(`${base}/references/procedures.md`, template('native/procedures.md'))
    plan(`${base}/references/progress-template.md`, template('native/progress.md'))
    plan(base + '/README.md', '# ' + name + '\n\n' + description + '\n\n' + audience +
      '\n\n## 使い方\n\n' + instructions(name, skill, selected) +
      '\n\n## 利用例\n\n「' + description + '」と依頼します。詳細は[共通スキルの使い方](skills/' +
      skill + '/README.md)を参照してください。\n\n## ライセンス\n\n[MIT License](LICENSE)\n')
    const year = read(root, `${base}/LICENSE`)?.match(/^Copyright \(c\) (\d{4}) /m)?.[1]
    const license = template('plugin/LICENSE').replace('{year}', args.year ?? year ?? String(new Date().getUTCFullYear()))
      .replace('{copyright_holder}', () => field(args['copyright-holder'] ?? author, 'copyright-holder'))
    plan(`${base}/LICENSE`, license)
    if (exists && (changes.length || hosts.some(h => !selected.includes(h) && read(root, manifest(name, h))))) {
      throw Error(`Existing plugin: ${name}. Refusing to modify or add a host.`)
    }
  } else {
    const name = identifier(args.name)
    let version
    const original = read(root, 'README.md')
    let table = original ?? '# Plugins\n'
    checkSharedListing(root, table, name)
    for (const h of hosts) {
      const file = manifest(name, h)
      const raw = read(root, file)
      if (raw === null && !selected.includes(h)) continue
      const m = parse(raw, file)
      parseVersion(m.version)
      if (m.name !== name || m.license !== 'MIT') throw Error(file)
      if (version !== undefined && version !== m.version) throw Error('Manifest version mismatch: ' + name)
      version = m.version
      if (!selected.includes(h)) continue
      const path = './plugins/' + name
      const catalog = catalogs[h]
      const old = read(root, catalog)
      let market
      if (old === null) {
        if (action !== 'register') throw Error(`Missing ${catalog}`)
        const prefix = identifier(args.marketplace)
        const owner = field(m.author?.name, 'author')
        market = h === 'claude' ? { name: prefix + '-claude-plugins', owner: { name: owner }, plugins: [] } :
          { name: prefix + '-codex-plugins', interface: { displayName: prefix }, plugins: [] }
      } else market = parse(old, catalog)
      identifier(market.name)
      const entries = market.plugins.filter(p => p.name === name)
      const source = h === 'codex' ? { source: 'local', path } : path
      if (entries.length > 1 || entries.some(p => !localSource(h, p))) throw Error(`Conflict: ${catalog}`)
      if (!entries.length && action !== 'register') throw Error(`Not registered: ${h}/${name}`)
      if (action === 'unregister') {
        table = unregister(root, table, h, market, name)
        plan(catalog, json(market), true, old)
        continue
      }
      if (!entries.length) {
        market.plugins.push(h === 'claude' ? { name, source, description: m.description } :
          { name, source, policy: { installation: 'AVAILABLE', authentication: 'ON_INSTALL' }, category: 'Productivity' })
        market.plugins.sort((a, b) => a.name.localeCompare(b.name, 'en'))
        plan(catalog, json(market), true, old)
      }
      const requested = action === 'sync-readme' && args.description !== undefined
        ? field(args.description, 'description') : undefined
      if (requested !== undefined && entries[0]?.description !== requested) throw Error('Catalog description mismatch')
      if (old === null) {
        const cmd = h === 'claude' ? '/plugin marketplace add .' : 'codex plugin marketplace add .'
        const label = h === 'claude' ? 'Claude Code' : 'Codex CLI'
        table = table.trimEnd() + '\n\n' + label + ' の \x60' + market.name +
          '\x60 は、このリポジトリのルートで \x60' + cmd + '\x60 を実行して登録します。\n'
      }
      if (h === 'claude' && old === null) {
        const example = { extraKnownMarketplaces: {
          [market.name]: { source: { source: 'directory', path: './checkout' }, autoUpdate: true }
        } }
        table = table.trimEnd() + '\n\nリモートから追加する場合は \x60/plugin marketplace add <リポジトリのURL>\x60 の引数をこの市場の URL に置き換えてください。\n\n' +
          '## 自動更新の有効化\n\n' +
          '設定例の `./checkout` は手元のリポジトリのパスに置き換えてください。\n\n' +
          '```json\n' + JSON.stringify(example, null, 2) + '\n```\n'
      }
      table = readmeRow(table, h, market, m, !entries.length && market.plugins.length === 1, requested)
    }
    plan('README.md', table, true, original)
  }

  if (!args.apply) {
    for (const {file} of changes) console.log('preview ' + file)
  } else {
    const staged = [], written = []
    try {
      for (const change of changes) {
        const {file, old, text} = change
        const path = inside(root, file)
        mkdirSync(dirname(path), {recursive:true})
        const draft = path + '.' + randomUUID() + '.draft'
        const mode = old === null ? undefined : statSync(path).mode
        writeFileSync(draft, text, {flag:'wx', mode})
        staged.push({...change,path,draft,mode})
      }
      for (const {file,old} of staged) {
        if (read(root,file) !== old) throw Error('Changed before applying: ' + file)
      }
      for (const change of staged) {
        const {file,old,text,draft,path} = change
        if (read(root,file) !== old) throw Error('Changed while applying: ' + file)
        if (old === null) writeFileSync(path,text,{flag:'wx'})
        else renameSync(draft,path)
        written.push(change)
      }
      for (const {file} of written) console.log('write ' + file)
    } catch (failure) {
      // Only undo files that still contain exactly our own generated text.
      const conflicts = []
      for (const {file,old,text,path,mode} of written.reverse()) {
        try {
          if (read(root,file) !== text) throw Error('changed')
          if (old === null) unlinkSync(path)
          else {
            const recovery = path + '.' + randomUUID() + '.restore'
            writeFileSync(recovery,old,{flag:'wx',mode})
            if (read(root,file) !== text) throw Error('changed')
            renameSync(recovery,path)
          }
        } catch { conflicts.push(file) }
      }
      if (conflicts.length) throw Error(failure.message + '. Review before retrying: ' + conflicts.join(', '))
      throw failure
    } finally {
      for (const {draft} of staged) {
        try { unlinkSync(draft) } catch (err) { if (err.code !== 'ENOENT') console.error('Inspect draft: ' + draft) }
      }
    }
  }
  if (!changes.length) console.log('No changes')
}

try { run() } catch (error) {
  console.error(error.message)
  process.exitCode = 1
}
