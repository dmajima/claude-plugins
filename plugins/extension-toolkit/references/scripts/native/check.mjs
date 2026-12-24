// Read-only. Check local packages without loading them or executing their hooks.
import { existsSync, readFileSync, readdirSync, statSync } from 'node:fs'
import { posix } from 'node:path'
import { parseArgs } from 'node:util'
import { catalogs, commandNames, hosts, identifier, inside, install, manifest, parse, parseVersion as version, read, readGit, readmeListing, rootPath } from './files.mjs'

function requireThat(condition, message) {
  if (!condition) throw Error(message)
}

const knownEvents = JSON.parse(readFileSync(new URL('./hook-events.json', import.meta.url), 'utf8'))

function checkHooks(root, host, file) {
  const events = parse(read(root, file), file).hooks
  requireThat(events && Object.keys(events).length, `No hooks: ${file}`)
  for (const [event, groups] of Object.entries(events)) {
    requireThat(/^[A-Z]\w+$/.test(event) && Array.isArray(groups) && groups.length, `Invalid event: ${file}`)
    requireThat(knownEvents[host].includes(event), `Unverified ${host} hook event: ${event} (${file})`)
    for (const group of groups) {
      requireThat(Array.isArray(group.hooks) && group.hooks.length, `Missing handlers: ${file}`)
      if (group.matcher) new RegExp(group.matcher)
      for (const hook of group.hooks) {
        const match = /^(bash|"\$BASH"(?: -p)?) "\$\{(CLAUDE_PLUGIN_ROOT|PLUGIN_ROOT)\}\/(references\/scripts\/hooks\/[a-zA-Z0-9_./-]+\.sh)"$/.exec(hook.command)
        // "$BASH" is the bash that Claude Code started for a bash hook, so no PATH lookup.
        // One "-p" also keeps the environment's options and functions out of the first stage (ADR-035).
        requireThat(hook.type === 'command' && match &&
          match[2] === (host === 'claude' ? 'CLAUDE_PLUGIN_ROOT' : 'PLUGIN_ROOT') &&
          (host !== 'claude' || hook.shell === 'bash') &&
          (match[1] === 'bash' || (host === 'claude' && hook.shell === 'bash')), `Invalid ${host} hook: ${file}`)
        requireThat(Number.isFinite(hook.timeout) && hook.timeout > 0, `Invalid hook timeout: ${file}`)
        requireThat(read(root, match[3])?.trim(), `Missing script: ${match[3]}`)
      }
    }
  }
}

function checkSkills(root, selection, portable = true) {
  const single = /^\.\/skills\/([a-z0-9-]+)\/?$/.exec(selection)
  requireThat(single || selection === './skills/' || selection === './skills', 'Explicit skill directory required')
  const skills = single ? [single[1]] : readdirSync(inside(root, 'skills'), { withFileTypes: true })
    .filter(entry => entry.isDirectory() || entry.isSymbolicLink()).map(entry => entry.name)
  requireThat(skills.length, 'No skills')
  const seen = new Set()
  function visit(file) {
    if (seen.has(file)) return
    seen.add(file)
    const text = read(root, file)
    requireThat(text?.trim(), `Empty or missing reference: ${file}`)
    if (!file.endsWith('.md')) return
    requireThat(!portable || !/CLAUDE_(PLUGIN|SKILL|CONFIG_DIR)|\b(CODEX_HOME|PLUGIN_ROOT)\b|\.(claude|codex)[\\/]|AskUserQuestion|Skill\(skill:/.test(text),
      `Host-specific dependency: ${file}`)
    // Markdown examples inside inline code are literals, not file references.
    const links = text.replace(/(`+)[^`\r\n]*?\1/g, '')
    for (const [, raw] of links.matchAll(/\]\(([^)]+)\)/g)) {
      if (/^(https?:|#|mailto:)/i.test(raw)) continue
      const ref = decodeURIComponent(raw.split('#')[0])
      requireThat(!/^(\/|~)|[:\\]/.test(ref), `Non-relative reference: ${ref}`)
      const directory = ref.endsWith('/')
      const target = posix.join(posix.dirname(file), ref).replace(/\/$/, '')
      const path = inside(root, target)
      if (directory) {
        requireThat(statSync(path).isDirectory(), `Missing directory: ${target}`)
        continue
      }
      requireThat(statSync(path).isFile(), `Missing reference: ${target}`)
      // Only designated host references may use host-specific variables.
      const companion = ['references/hosts/claude-code.md', 'references/hosts/codex.md'].includes(target) ||
        /^skills\/[a-z0-9-]+\/references\/claude-(store|design)\.md$/.test(target)
      if (target.endsWith('.md') && !companion) visit(target)
    }
  }
  for (const skill of skills) {
    const file = `skills/${identifier(skill)}/SKILL.md`
    visit(file)
    const fm = /^---\r?\n([\s\S]+?)\r?\n---\r?\n/.exec(read(root, file))?.[1]
    requireThat(fm?.match(/^name:\s*(\S+)/m)?.[1] === skill && /^description:[ \t]+\S/m.test(fm),
      `Invalid frontmatter: ${file}`)
  }
}

// This marketplace keeps Claude dependency resolution out of Codex metadata.
// Inspect declaration sites only. Descriptions and unrelated JSON are not declarations.
function checkCodexDependencies(data, file) {
  for (const key of ['dependencies', 'allowCrossMarketplaceDependenciesOn']) {
    requireThat(!Object.hasOwn(data, key), 'Claude dependency field in Codex: ' + file + ' (' + key + ')')
  }
}

// Numeric releases only. Unknown syntax and external versions need a separate review.
function checkDependencyVersion(name, dep, actual) {
  if (dep.version === undefined) return
  const label = name + ' -> ' + dep.name
  const manual = '要手動確認 (dependency version): ' + label
  requireThat(actual && !/\d{16}/.test(actual), manual)
  const current = version(actual)
  for (const term of dep.version.trim().split(/\s+/)) {
    const match = /^(>=|<=|>|<|=|~|\^)?((?:0|[1-9]\d{0,14})(?:\.(?:0|[1-9]\d{0,14})){2})$/.exec(term)
    requireThat(match, manual)
    const [, op = '=', value] = match
    const bound = version(value)
    const first = current.findIndex((v, i) => v !== bound[i])
    const cmp = first < 0 ? 0 : current[first] < bound[first] ? -1 : 1
    // A caret fixes all components through the leftmost nonzero one, including 0.0.x.
    const fixed = op === '~' ? 2 : bound[0] ? 1 : bound[1] ? 2 : 3
    const matches = { '=': cmp === 0, '>': cmp > 0, '<': cmp < 0, '>=': cmp >= 0, '<=': cmp <= 0 }
    requireThat(matches[op] ?? (cmp === 0 || (cmp > 0 && first >= fixed)),
      'Dependency version mismatch: ' + label + ' (' + actual + ' vs ' + term + ')')
  }
}

function checkPackage(root, name) {
  const dir = inside(root, `plugins/${name}`)
  const manifests = {}
  for (const h of hosts) {
    const file = manifest(name, h)
    const text = read(root, file)
    const hooks = `adapters/${h === 'claude' ? 'claude-code' : 'codex'}.json`
    const adapter = existsSync(inside(dir, hooks))
    if (adapter) requireThat(text !== null, `Unregistered adapter: ${hooks}`)
    if (text === null) continue
    const m = parse(text, file)
    requireThat(m.name === name && m.license === 'MIT', `Name/license mismatch: ${file}`)
    version(m.version)
    if (adapter || m.hooks !== undefined) {
      requireThat(m.hooks === './' + hooks, `Unexpected hook path: ${file}`)
      checkHooks(dir, h, hooks)
    }
    manifests[h] = m
  }
  const { claude, codex } = manifests
  requireThat(claude || codex, `Missing manifest: ${name}`)
  requireThat(!claude || !codex || claude.version === codex.version, `Version mismatch: ${name}`)
  requireThat(/^MIT License/m.test(read(dir, 'LICENSE') || ''), `Missing MIT LICENSE: ${name}`)
  requireThat(/\]\((?:\.\/)?LICENSE\)/.test(read(dir, 'README.md') || ''), `Missing LICENSE link: ${name}`)
  if (claude) {
    requireThat(!('allowCrossMarketplaceDependenciesOn' in claude), 'Set dependency permissions in marketplace.json')
    if (Object.hasOwn(claude, 'dependencies')) {
      const nonempty = value => typeof value === 'string' && value.trim().length > 0
      requireThat(Array.isArray(claude.dependencies), 'Invalid dependencies: ' + name)
      for (const dep of claude.dependencies) {
        const valid = typeof dep === 'string' ? nonempty(dep) :
          dep && typeof dep === 'object' && !Array.isArray(dep) && nonempty(dep.name) &&
          ['marketplace', 'version'].every(key => !Object.hasOwn(dep, key) || nonempty(dep[key]))
        requireThat(valid, 'Invalid dependency entry: ' + name)
      }
    }
    if (claude.skills !== undefined) {
      const entries = Array.isArray(claude.skills) ? claude.skills : [claude.skills]
      requireThat(entries.length, 'Empty Claude skills')
      for (const entry of entries) {
        requireThat(typeof entry === 'string' && /^\.\/skills(?:\/[a-z0-9-]+)?\/?$/.test(entry),
          'Unexpected Claude skills path')
        checkSkills(dir, entry, false)
      }
    }
    if (existsSync(inside(dir, 'skills')) && codex?.skills !== './skills/' && codex?.skills !== './skills') {
      checkSkills(dir, './skills/', false)
    }
    for (const cmd of commandNames(dir, claude)) {
      requireThat(!existsSync(inside(dir, 'skills/' + cmd + '/SKILL.md')), 'Command and skill collide: ' + cmd)
    }
  }
  if (codex) {
    checkCodexDependencies(codex, manifest(name, 'codex'))
    requireThat(!existsSync(inside(dir, 'plugin.json')), `Conflicting root plugin.json: ${name}`)
    checkSkills(dir, codex.skills)
  }
  if (existsSync(inside(dir, 'hooks/hooks.json'))) {
    requireThat(!codex && !claude.hooks, `Ambiguous implicit hooks: ${name}`)
    checkHooks(dir, 'claude', 'hooks/hooks.json')
  }
  return manifests
}

// Reviewed retirements (ADR-036): the skills of the old package moved into another one. Any other deletion stops.
const retirements = new Map([
  ['design-bridge', { into: 'project-harness', skills: ['bridge-mock', 'local-design', 'mock-capture'] }]
])

// Return the package that took over, or stop and name what is missing. check() has already refused a leftover
// folder, catalogue entry or README row, and verifyGit compares the versions of the package that took over.
function checkRetirement(root, git, commit, plugins, name) {
  const { into, skills } = retirements.get(name) ?? {}
  requireThat(into, `Review deletion: ${name}`)
  const need = (condition, reason) => requireThat(condition, `Review deletion: ${name} (${reason})`)
  // A plain file with the old name is not a package folder, so check() does not see it.
  need(!existsSync(inside(root, 'plugins/' + name)), 'still in plugins/')
  const [before, after] = [name, into].map(plugin => `plugins/${plugin}/`)
  const base = git('ls-tree', '-r', '--name-only', '-z', commit, '--', before, after).split('\0')
  const lists = (catalog, text, plugin) => parse(text, catalog).plugins.some(entry => entry.name === plugin)
  for (const host of hosts) {
    for (const file of [manifest(name, host), manifest(into, host)]) need(base.includes(file), `not in base: ${file}`)
    const catalog = catalogs[host]
    need(lists(catalog, git('show', commit + ':' + catalog), name), `not registered in base: ${catalog}`)
    need(lists(catalog, read(root, catalog), into), `${into} not registered: ${catalog}`)
    const { skills: shown = './skills/' } = plugins.get(into)[host]
    need(['./skills', './skills/'].includes(shown), `${into} limits its skills: ${manifest(into, host)}`)
  }
  const old = base.filter(path => path.startsWith(before)).map(path => path.slice(before.length))
  const had = old.flatMap(path => /^skills\/([^/]+)\/SKILL\.md$/.exec(path)?.[1] ?? []).sort()
  need(had.join() === [...skills].sort().join(), `skills in base differ from the review: ${had.join(', ')}`)
  // Scripts call each other by relative path, so a file keeps its place. Not compared by path: a README that was
  // merged, references (checkSkills follows the links to them) and evals (counted below, they may be renamed).
  const free = /(^|\/)(README\.md|references\/.+\.md)$|^skills\/[^/]+\/evals\//
  const lost = old.filter(path => !free.test(path) && !statSync(inside(root, after + path), { throwIfNoEntry: false })?.isFile())
  need(!lost.length, `not moved to ${into}: ${lost.join(', ')}`)
  const fewer = skills.filter(skill => {
    const folder = inside(root, `${after}skills/${skill}/evals`)
    const kept = existsSync(folder) ? readdirSync(folder, { recursive: true, withFileTypes: true }).filter(e => e.isFile()) : []
    return kept.length < old.filter(path => path.startsWith(`skills/${skill}/evals/`)).length
  })
  need(!fewer.length, `fewer evals in ${into}: ${fewer.join(', ')}`)
  const lines = read(root, after + 'README.md').split('\n').map(line => line.match(/[a-z0-9-]+:[a-z0-9-]+/g) ?? [])
  const silent = skills.filter(skill => !lines.some(line => [name, into].every(plugin => line.includes(`${plugin}:${skill}`))))
  need(!silent.length, `no old and new name on one line of ${after}README.md: ${silent.join(', ')}`)
  return into
}

function verifyGit(root, base, plugins) {
  const git = (...args) => readGit(root, ...args)
  requireThat(rootPath(git('rev-parse', '--show-toplevel')) === root, 'Expected repository root')
  requireThat(!git('ls-files', '--', '.agent/.local/'), 'Tracked .agent/.local/ files')
  const rules = read(root, '.gitignore')?.split(/\r?\n/) ?? []
  // A distribution may keep an entirely local harness. Never exempt tracked project files.
  if (rules.includes('/.agent/')) {
    git('check-ignore', '-q', '--no-index', '--', '.agent/')
    requireThat(!git('ls-files', '--', '.agent/'), 'Tracked files in ignored .agent/')
  } else if (existsSync(inside(root, '.agent/project.md'))) {
    requireThat(rules.includes('/.agent/.local/'), 'Missing /.agent/.local/ rule')
    git('check-ignore', '-q', '--no-index', '--', '.agent/.local/')
    requireThat(!git('ls-files', '-i', '-c', '-o', '--exclude-standard', '--', '.agent/project.md', '.agent/references/'),
      'Ignored harness')
  }
  if (base === undefined) return
  requireThat(/^[0-9a-f]{7,40}$/i.test(base), 'Expected a base commit SHA')
  const commit = git('rev-parse', '--verify', base + '^{commit}')
  const paths = [
    git('diff', '--no-ext-diff', '--no-textconv', '--no-renames', '--name-only', '-z', commit, '--', 'plugins'),
    git('ls-files', '--others', '--exclude-standard', '-z', '--', 'plugins')
  ].flatMap(s => s.split('\0'))
  const changed = new Set(paths.filter(Boolean).map(p => p.split('/')[1]))
  const retired = []
  for (const name of changed) {
    const current = plugins.get(name)
    if (!current) {
      const into = checkRetirement(root, git, commit, plugins, name)
      // Its version must rise even when nothing else in it changed. The loop also visits an added name.
      changed.add(into)
      retired.push(`${name} -> ${into}`)
      continue
    }
    for (const host of hosts) {
      const file = manifest(name, host)
      if (!git('ls-tree', '--name-only', commit, '--', file)) continue
      requireThat(current[host], `Removed manifest: ${file}`)
      const old = version(parse(git('show', commit + ':' + file), file).version)
      const next = version(current[host].version)
      const i = next.findIndex((v, i) => v !== old[i])
      requireThat(i >= 0 && next[i] > old[i], `Version did not increase: ${file}`)
    }
  }
  for (const move of retired) console.log(`Accepted retirement: ${move} (ADR-036)`)
}

function check() {
  const { values } = parseArgs({ options: { root: { type: 'string' }, base: { type: 'string' } } })
  const root = rootPath(values.root)
  const plugins = new Map()
  for (const d of readdirSync(inside(root, 'plugins'), { withFileTypes: true })) {
    if (d.isDirectory() || d.isSymbolicLink()) plugins.set(d.name, checkPackage(root, identifier(d.name)))
  }
  requireThat(plugins.size, 'No plugins')
  const lines = (read(root, 'README.md') || '').split(/\r?\n/)
  const markets = new Set()
  for (const host of hosts) {
    const text = read(root, catalogs[host])
    const market = text === null ? null : parse(text, catalogs[host])
    const listing = readmeListing(lines, host, market?.name)
    if (text === null) continue
    requireThat(listing, `Missing README listing: ${host}`)
    requireThat(!('version' in market) && market.metadata?.version === undefined, 'Catalog version belongs in plugin.json')
    requireThat(!markets.has(identifier(market.name)), 'Duplicate marketplace name')
    markets.add(market.name)
    requireThat(Array.isArray(market.plugins), `Invalid catalog: ${host}`)
    if (host === 'codex') checkCodexDependencies(market, catalogs[host])
    else requireThat(!Object.hasOwn(market, 'dependencies'), 'Declare dependencies in plugin.json')
    const names = new Set()
    for (const p of market.plugins) {
      if (host === 'codex') checkCodexDependencies(p, catalogs[host] + ' / ' + p.name)
      const name = identifier(p.name)
      requireThat(!names.has(name) && !('version' in p), `Duplicate or versioned entry: ${name}`)
      if (host === 'claude') requireThat(typeof p.description === 'string' && p.description.trim(), 'Missing catalog description: ' + name)
      names.add(name)
      const meta = plugins.get(name)?.[host]
      requireThat(meta, `Missing ${host} manifest: ${name}`)
      if (host === 'claude') {
        requireThat(!Object.hasOwn(p, 'dependencies'), 'Declare dependencies in plugin.json')
        requireThat(!('allowCrossMarketplaceDependenciesOn' in p), 'Set dependency permissions at catalog root')
        for (const dep of meta.dependencies ?? []) {
          if (!dep?.marketplace || dep.marketplace === market.name) {
            const required = identifier(typeof dep === 'string' ? dep : dep?.name)
            requireThat(required !== name && market.plugins.some(entry => entry?.name === required),
              'Unresolved local dependency: ' + name + ' -> ' + required)
            checkDependencyVersion(name, dep, plugins.get(required)?.claude?.version)
            continue
          }
          const allowed = market.allowCrossMarketplaceDependenciesOn
          requireThat(Array.isArray(allowed) && allowed.includes(dep.marketplace), 'Missing allowed marketplace: ' + dep.marketplace)
          checkDependencyVersion(name, dep)
        }
      }
      const path = './plugins/' + name
      requireThat(host === 'claude' ? p.source === path : p.source?.source === 'local' && p.source.path === path &&
        p.policy?.installation === 'AVAILABLE' && p.policy.authentication === 'ON_INSTALL' && p.category,
      `Invalid source/policy: ${host}/${name}`)
      const cmd = install(name, host, market.name)
      requireThat(listing.rows.get(name)?.version === meta.version, `README mismatch: ${cmd}`)
    }
    requireThat(names.size === listing.rows.size, `Stale README rows: ${host}`)
    console.log(`${host}: ${names.size} local entries`)
  }
  if (existsSync(inside(root, '.git')) || values.base !== undefined) verifyGit(root, values.base, plugins)
  console.log(`PASS ${plugins.size} packages (static checks only)`)
}

try { check() } catch (error) {
  console.error(error.message)
  process.exitCode = 1
}
