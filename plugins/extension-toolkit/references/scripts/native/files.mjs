import { execFileSync } from 'node:child_process'
import { lstatSync, readdirSync, readFileSync, realpathSync } from 'node:fs'
import { join, resolve } from 'node:path'

export function parseVersion(s) {
  if (typeof s !== 'string' || !/^(0|[1-9]\d*)\.(0|[1-9]\d*)\.(0|[1-9]\d*)$/.test(s)) {
    throw Error('Invalid version: ' + s)
  }
  return s.split('.').map(BigInt)
}

export const catalogs = {
  claude: '.claude-plugin/marketplace.json',
  codex: '.agents/plugins/marketplace.json'
}
export const hosts = Object.keys(catalogs)
export const manifest = (name, host) => `plugins/${name}/.${host}-plugin/plugin.json`
export const install = (name, host, market) =>
  `${host === 'codex' ? 'codex plugin add' : '/plugin install'} ${name}@${market}`

export const listingTitle = host => `## ${host === 'codex' ? 'Codex' : 'Claude Code'} プラグイン一覧`
export const listingHeader = '| プラグイン | 説明 | バージョン | インストール |'
export const sharedHeader = '| プラグイン | 説明 | バージョン | Codex CLI での導入 | Claude Code での導入 | 備考 |'
export const unlisted = '—'

// The unqualified heading can also be a legacy Claude-only four-column table.
// Use the header to distinguish them and ignore fenced examples.
export function readmeListing(lines, host, market) {
  let active = false, common = false, found = false, header = -1, fence
  for (const [i, raw] of lines.entries()) {
    const line = raw.trim()
    if (fence) {
      if (fence.test(line)) fence = null
      continue
    }
    const opening = /^(`{3,}|~{3,})/.exec(line)?.[1]
    if (opening) {
      fence = new RegExp(`^${opening[0]}{${opening.length},}$`)
      continue
    }
    if (/^#{1,6}\s/.test(line)) {
      common = line === '## プラグイン一覧'
      active = line === listingTitle(host) || (host === 'claude' && common)
      if (active && found) throw Error(`Duplicate README listing: ${host}`)
      found ||= active
    }
    if (common && line === sharedHeader && !active) {
      if (found) throw Error(`Duplicate README listing: ${host}`)
      active = found = true
    }
    if ((active && line === listingHeader) || (common && line === sharedHeader)) {
      if (header !== -1) throw Error(`Duplicate README table: ${host}`)
      header = i
    }
  }
  if (!found) return null
  const shared = lines[header]?.trim() === sharedHeader
  if (!shared && !market) throw Error(`Missing catalog: ${host}`)
  const separator = lines[header + 1]?.trim().split('|')
  const width = shared ? 6 : 4
  if (header < 0 || separator?.length !== width + 2 || separator[0] || separator.at(-1) ||
      !separator.slice(1, -1).every(cell => /^:?-{3,}:?$/.test(cell.trim()))) {
    throw Error(`Invalid README table: ${host}`)
  }
  const rows = new Map(), allRows = new Map()
  const column = shared && host === 'claude' ? 5 : 4
  const other = shared ? (column === 4 ? 5 : 4) : null
  let end = header + 2
  while (lines[end]?.trimStart().startsWith('|')) {
    const cells = lines[end].split(/(?<!\\)\|/)
    const [left, label, description, version] = cells.map(cell => cell.trim())
    const command = cells[column]?.trim()
    const absent = shared && command === unlisted
    const name = /^`([a-z0-9-]+)`$/.exec(label)?.[1]
    if (cells.length !== width + 2 || left || cells.at(-1).trim() || !name || !description || !/^\d+\.\d+\.\d+$/.test(version) ||
        (absent ? cells[other].trim() === unlisted : !market || command !== '`' + install(name, host, market) + '`')) {
      throw Error(`Unexpected README row: ${host} line ${end + 1}`)
    }
    if (allRows.has(name)) throw Error(`Duplicate README entry: ${host}/${name}`)
    const row = { index: end, cells, version }
    allRows.set(name, row)
    if (!absent) rows.set(name, row)
    end++
  }
  return { rows, allRows, end, column, other, shared }
}

export function identifier(value) {
  if (!/^[a-z][a-z0-9]*(?:-[a-z0-9]+)*$/.test(value ?? '') ||
      /^(con|prn|aux|nul|com\d|lpt\d)$/.test(value)) {
    throw Error(`Invalid name: ${value}`)
  }
  return value
}

// Scope discovery and comparison to the selected worktree, including in a Git hook.
export function readGit(cwd, ...args) {
  const env = Object.fromEntries(Object.entries(process.env).filter(([k]) => !/^GIT_/i.test(k)))
  return execFileSync('git', ['--no-optional-locks', '-c', 'core.fsmonitor=false', ...args],
    { cwd, env, encoding: 'utf8', timeout: 30000 }).trim()
}

export function rootPath(input) {
  const root = input ?? readGit(process.cwd(), 'rev-parse', '--show-toplevel')
  if (!root) throw Error('Specify --root')
  const path = resolve(root)
  if (path !== realpathSync.native(path)) throw Error('Unexpected root link or alias')
  return path
}

// All catalogue, template and output paths use plugin-relative POSIX spelling.
export function inside(root, relative) {
  let current = root
  for (const part of relative.split('/')) {
    if (!part || part === '.' || part === '..' || /[:\\\0]/.test(part)) throw Error(`Invalid path: ${relative}`)
    current = join(current, part)
    const stat = lstatSync(current, { throwIfNoEntry: false })
    if (stat && (stat.isSymbolicLink() || realpathSync.native(current) !== current)) {
      throw Error(`Unexpected link or path alias: ${relative}`)
    }
  }
  return current
}

export function read(root, file) {
  const path = inside(root, file)
  if (!lstatSync(path, { throwIfNoEntry: false })) return null
  return new TextDecoder('utf-8', { fatal: true, ignoreBOM: true }).decode(readFileSync(path))
}

export function parse(text, file) {
  if (text === null) throw Error(`Missing ${file}`)
  try { return JSON.parse(text.replace(/^\uFEFF/, '')) }
  catch { throw Error(`Invalid JSON: ${file}`) }
}

// Use the manifest's public command locations, including an explicit directory.
export function commandNames(dir, meta) {
  const names = new Set()
  for (const entry of [meta.commands ?? './commands/'].flat()) {
    if (typeof entry !== 'string' || !entry.startsWith('./')) throw Error('Invalid command path')
    const rel = entry.slice(2).replace(/\/$/, '')
    const folder = inside(dir, rel)
    const s = lstatSync(folder, { throwIfNoEntry: false })
    if (!s && meta.commands === undefined) continue
    if (!s) throw Error('Missing command path: ' + rel)
    const paths = s.isDirectory()
      ? readdirSync(folder).filter(x => x.endsWith('.md')).map(x => rel + '/' + x)
      : [rel]
    for (const file of paths) {
      if (!file.endsWith('.md') || !read(dir, file)?.trim()) throw Error('Invalid command: ' + file)
      const name = identifier(file.split('/').pop().slice(0, -3))
      if (names.has(name)) throw Error('Duplicate command: ' + name)
      names.add(name)
    }
  }
  return names
}
