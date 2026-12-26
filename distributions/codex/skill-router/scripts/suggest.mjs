// Read local metadata only. Never echo the query or untrusted skill descriptions.
import { lstatSync, readFileSync, readdirSync, realpathSync } from 'node:fs'
import { join, resolve } from 'node:path'
import { parseArgs } from 'node:util'

function requireThat(ok) {
  if (!ok) throw Error('Invalid input')
}

const decoder = new TextDecoder('utf-8', { fatal: true })
function name(value) {
  requireThat(typeof value === 'string' && /^[a-z][a-z0-9]*(?:-[a-z0-9]+)*$/.test(value) &&
    !/^(con|prn|aux|nul|com\d|lpt\d)$/.test(value))
  return value
}

function read(root, file, directory = false) {
  let path = root
  let stat
  for (const part of file.split('/')) {
    path = join(path, part)
    stat = lstatSync(path)
    requireThat(!stat.isSymbolicLink() && realpathSync.native(path) === path)
  }
  if (directory) {
    requireThat(stat.isDirectory())
    return readdirSync(path, { withFileTypes: true }).filter(entry => {
      requireThat(!entry.isSymbolicLink())
      return entry.isDirectory()
    }).map(entry => name(entry.name))
  }
  requireThat(stat.isFile() && stat.nlink === 1 && stat.size <= 1024 * 1024)
  return decoder.decode(readFileSync(path))
}

// Only the two qualified names are data. Ignore arguments and never traverse
// another host's command directories. The selected manifest is authoritative.
function aliases(root) {
  const result = new Map()
  let table = ''
  for (const file of ['docs/commands.md', '.agent/references/commands.md']) {
    try {
      table = read(root, file)
      break
    } catch (err) {
      if (err.code !== 'ENOENT') throw err
    }
  }
  for (const [, id, command, target, item] of table.matchAll(
    /^\| `\/([\w-]+):([\w-]+)` \| `\$([\w-]+):([\w-]+)(?: [^`\r\n]+)?` \|$/gm)) {
    requireThat(id === target)
    const key = name(id) + ':' + name(item)
    if (!result.has(key)) result.set(key, new Set())
    result.get(key).add(name(command))
  }
  return result
}

// Read the scalar, block and list forms used by these manifests. In
// particular a '#' inside quotes is literal, while a plain comment is not.
function scalar(value) {
  const raw = value.trim()
  const quoted = /^("(?:\\.|[^"\\])*"|'(?:''|[^'])*')(?:\s+#.*)?$/.exec(raw)?.[1]
  if (quoted?.startsWith('"')) return JSON.parse(quoted)
  if (quoted) return quoted.slice(1, -1).replaceAll("''", "'")
  return raw.replace(/(?:^|\s+)#.*$/, '').trim()
}

function metadata(header) {
  const block = /^description:[ \t]*([^\n]*(?:\n[ \t]+[^\n]*)*)/m.exec(header)?.[1]
  requireThat(block?.trim())
  const lines = block.split('\n')
  const description = /^[>|][-+]?$/.test(lines[0].trim())
    ? lines.slice(1).map(s => s.trim()).join(' ') : scalar(block)
  requireThat(description)
  const raw = /^trigger:[ \t]*([^\n]*(?:\n[ \t]+[^\n]*)*)/m.exec(header)?.[1] || ''
  const triggers = raw.trim().startsWith('[')
    ? (raw.trim().slice(1, -1).match(/"(?:\\.|[^"\\])*"|'(?:''|[^'])*'|[^,\s][^,]*/g) || []).map(scalar)
    : raw.split('\n').map(s => scalar(s.replace(/^\s*-\s+/, '')))
  const positive = description.split(/\bskip\s+(?:when|if|for)\b/i)[0]
  return [positive, ...triggers].join(' ').normalize('NFKC').toLowerCase()
}

const standard = 'https://agent-plugins.org/schemas/'
function manifest(root, file) {
  try { return JSON.parse(read(root, file)) } catch (err) {
    if (err.code === 'ENOENT') return null
    throw err
  }
}

// The value that selects the published skills. A package in the standard layout (Agent Plugins v1.0.0, a plugin.json
// at the root) always publishes skills/, and its manifest does not say so. The earlier Codex layout names the
// selection. A package with both is limited to what the earlier manifest selects, whichever of the two the host reads.
function selected(root, base, id, codex) {
  const native = manifest(root, base + (codex ? '/.codex-plugin' : '/.claude-plugin') + '/plugin.json')
  let common = codex ? manifest(root, base + '/plugin.json') : null
  // Another tool may keep its own plugin.json at the root. Only one that declares the standard is a manifest.
  if (!String(common?.$schema).startsWith(standard)) common = null
  requireThat((native || common) && [native, common].every(meta => !meta || meta.name === id))
  requireThat(!common || common.$schema === standard + '1.0.0/plugin.schema.json')
  return !native || (!codex && native.skills === undefined) ? './skills/' : native.skills
}

function *skills(root, codex) {
  const catalog = codex ? '.agents/plugins/marketplace.json' : '.claude-plugin/marketplace.json'
  const { plugins } = JSON.parse(read(root, catalog))
  const seen = new Set()
  requireThat(Array.isArray(plugins))
  for (const entry of plugins) {
    const id = name(entry.name)
    requireThat(!seen.has(id))
    seen.add(id)
    // A catalogue can list both places while its plugins move from one to the other.
    const source = codex ? entry.source.source === 'local' && entry.source.path : entry.source
    const base = ['plugins/' + id, 'distributions/' + (codex ? 'codex' : 'claude-code') + '/' + id].find(place => source === './' + place)
    requireThat(base)
    const selection = selected(root, base, id, codex)
    const single = /^\.\/skills\/([a-z0-9-]+)\/?$/.exec(selection)
    requireThat(typeof selection === 'string' && (single || /^\.\/skills\/?$/.test(selection)))
    const items = single ? [name(single[1])] : read(root, base + '/skills', true)
    for (const item of items) {
      const text = read(root, `${base}/skills/${item}/SKILL.md`).replaceAll('\r\n', '\n')
      const header = /^---\n([\s\S]+?)\n---\n/.exec(text)?.[1]
      requireThat(header && /^name:[ \t]*(\S+)/m.exec(header)?.[1] === item)
      yield { id: id + ':' + item, description: metadata(header) }
    }
  }
}

async function main() {
  const { values } = parseArgs({ options: { root: { type: 'string' }, host: { type: 'string' } } })
  requireThat(values.root?.trim() && ['codex', 'claude'].includes(values.host))
  const root = resolve(values.root)
  requireThat(realpathSync.native(root) === root)
  let input = Buffer.alloc(0)
  for await (const chunk of process.stdin) {
    requireThat(input.length + chunk.length <= 512)
    input = Buffer.concat([input, chunk])
  }
  const query = decoder.decode(input).normalize('NFKC').trim().toLowerCase()
  requireThat(!/[\r\n]/.test(query))
  const terms = [...new Set(query.split(/\s+/))]
  requireThat(terms.length <= 6 && terms.every(t => /^[\p{L}\p{N}#+-]{2,30}$/u.test(t)))
  const candidates = []
  const commands = aliases(root)
  for (const { id, description } of skills(root, values.host === 'codex')) {
    const byName = terms.filter(t => id.includes(t)).length
    const byDescription = terms.filter(t => !id.includes(t) && description.includes(t)).length
    const byAlias = terms.filter(t => commands.get(id)?.has(t)).length
    if (byAlias || byName || byDescription) candidates.push({ id, byName, byDescription, ...(byAlias && { byAlias }) })
  }
  const score = c => 2 * c.byName + c.byDescription
  candidates.sort((a, b) => (b.byAlias || 0) - (a.byAlias || 0) ||
    score(b) - score(a) || a.id.localeCompare(b.id, 'en'))
  console.log(JSON.stringify({ host: values.host, candidates: candidates.slice(0, 5) }))
}

try { await main() } catch {
  console.error('Check host, local catalog, selected skills and short keywords.')
  process.exitCode = 1
}
