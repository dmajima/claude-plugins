// 旧構成（plugins/<名前>/）の検査。規則と文面は、旧構成の check.mjs と layout.mjs から変えていない。
// 旧構成のプラグインが無くなったら、このファイルごと消せる。
import { existsSync, lstatSync, readdirSync, statSync } from 'node:fs'
import { posix } from 'node:path'
import { catalogs, identifier, inside, parse, parseVersion as version, read, readGit } from './files.mjs'
import { hookEvents } from './rules.mjs'

export const hosts = ['claude', 'codex']
export const targetOf = { claude: 'claude-code', codex: 'codex' }
export const manifest = (name, host) => `plugins/${name}/.${host}-plugin/plugin.json`

function requireThat(condition, message) {
  if (!condition) throw Error(message)
}

// manifest が示す公開コマンドの名前。
export function commandNames(dir, meta) {
  const names = new Set()
  for (const entry of [meta.commands ?? './commands/'].flat()) {
    if (typeof entry !== 'string' || !entry.startsWith('./')) throw Error('Invalid command path')
    const rel = entry.slice(2).replace(/\/$/, '')
    const folder = inside(dir, rel)
    const stat = lstatSync(folder, { throwIfNoEntry: false })
    if (!stat && meta.commands === undefined) continue
    if (!stat) throw Error('Missing command path: ' + rel)
    const paths = stat.isDirectory() ? readdirSync(folder).filter(x => x.endsWith('.md')).map(x => rel + '/' + x) : [rel]
    for (const file of paths) {
      if (!file.endsWith('.md') || !read(dir, file)?.trim()) throw Error('Invalid command: ' + file)
      const name = identifier(file.split('/').pop().slice(0, -3))
      if (names.has(name)) throw Error('Duplicate command: ' + name)
      names.add(name)
    }
  }
  return names
}

function checkHooks(root, host, file) {
  const events = parse(read(root, file), file).hooks
  requireThat(events && Object.keys(events).length, `No hooks: ${file}`)
  for (const [event, groups] of Object.entries(events)) {
    requireThat(/^[A-Z]\w+$/.test(event) && Array.isArray(groups) && groups.length, `Invalid event: ${file}`)
    requireThat(hookEvents[targetOf[host]].includes(event), `Unverified ${host} hook event: ${event} (${file})`)
    for (const group of groups) {
      requireThat(Array.isArray(group.hooks) && group.hooks.length, `Missing handlers: ${file}`)
      if (group.matcher) new RegExp(group.matcher)
      for (const hook of group.hooks) {
        const match = /^(bash|"\$BASH"(?: -p)?) "\$\{(CLAUDE_PLUGIN_ROOT|PLUGIN_ROOT)\}\/(references\/scripts\/hooks\/[a-zA-Z0-9_./-]+\.sh)"$/.exec(hook.command)
        // "$BASH" は、Claude Code が bash のフックのために起こした bash 自身。-p は 1 つだけ（ADR-035）。
        requireThat(hook.type === 'command' && match && match[2] === (host === 'claude' ? 'CLAUDE_PLUGIN_ROOT' : 'PLUGIN_ROOT') &&
          (host !== 'claude' || hook.shell === 'bash') && (match[1] === 'bash' || (host === 'claude' && hook.shell === 'bash')), `Invalid ${host} hook: ${file}`)
        requireThat(Number.isFinite(hook.timeout) && hook.timeout > 0, `Invalid hook timeout: ${file}`)
        requireThat(read(root, match[3])?.trim(), `Missing script: ${match[3]}`)
      }
    }
  }
}

function checkSkills(root, selection, portable = true) {
  const single = /^\.\/skills\/([a-z0-9-]+)\/?$/.exec(selection)
  requireThat(single || selection === './skills/' || selection === './skills', 'Explicit skill directory required')
  const skills = single ? [single[1]] : readdirSync(inside(root, 'skills'), { withFileTypes: true }).filter(entry => entry.isDirectory() || entry.isSymbolicLink()).map(entry => entry.name)
  requireThat(skills.length, 'No skills')
  const seen = new Set()
  function visit(file) {
    if (seen.has(file)) return
    seen.add(file)
    const text = read(root, file)
    requireThat(text?.trim(), `Empty or missing reference: ${file}`)
    if (!file.endsWith('.md')) return
    requireThat(!portable || !/CLAUDE_(PLUGIN|SKILL|CONFIG_DIR)|\b(CODEX_HOME|PLUGIN_ROOT)\b|\.(claude|codex)[\\/]|AskUserQuestion|Skill\(skill:/.test(text), `Host-specific dependency: ${file}`)
    // インラインコードの中の Markdown の例は、参照ではない。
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
      // ホストの変数を書いてよいのは、決められた補足だけ。
      const companion = ['references/hosts/claude-code.md', 'references/hosts/codex.md'].includes(target) || /^skills\/[a-z0-9-]+\/references\/claude-(store|design)\.md$/.test(target)
      if (target.endsWith('.md') && !companion) visit(target)
    }
  }
  for (const skill of skills) {
    const file = `skills/${identifier(skill)}/SKILL.md`
    visit(file)
    const fm = /^---\r?\n([\s\S]+?)\r?\n---\r?\n/.exec(read(root, file))?.[1]
    requireThat(fm?.match(/^name:\s*(\S+)/m)?.[1] === skill && /^description:[ \t]+\S/m.test(fm), `Invalid frontmatter: ${file}`)
  }
}

export function checkCodexDependencies(data, file) {
  for (const key of ['dependencies', 'allowCrossMarketplaceDependenciesOn']) requireThat(!Object.hasOwn(data, key), 'Claude dependency field in Codex: ' + file + ' (' + key + ')')
}

export function checkLegacyPackage(root, name) {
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
        const valid = typeof dep === 'string' ? nonempty(dep) : dep && typeof dep === 'object' && !Array.isArray(dep) && nonempty(dep.name) &&
          ['marketplace', 'version'].every(key => !Object.hasOwn(dep, key) || nonempty(dep[key]))
        requireThat(valid, 'Invalid dependency entry: ' + name)
      }
    }
    if (claude.skills !== undefined) {
      const entries = Array.isArray(claude.skills) ? claude.skills : [claude.skills]
      requireThat(entries.length, 'Empty Claude skills')
      for (const entry of entries) {
        requireThat(typeof entry === 'string' && /^\.\/skills(?:\/[a-z0-9-]+)?\/?$/.test(entry), 'Unexpected Claude skills path')
        checkSkills(dir, entry, false)
      }
    }
    if (existsSync(inside(dir, 'skills')) && codex?.skills !== './skills/' && codex?.skills !== './skills') checkSkills(dir, './skills/', false)
    for (const cmd of commandNames(dir, claude)) requireThat(!existsSync(inside(dir, 'skills/' + cmd + '/SKILL.md')), 'Command and skill collide: ' + cmd)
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

// 別のプラグインへ統合した、確認済みの廃止（ADR-036）。ほかの削除は止める。
const retirements = new Map([['design-bridge', { into: 'project-harness', skills: ['bridge-mock', 'local-design', 'mock-capture'] }]])

function checkRetirement(root, git, commit, plugins, name) {
  const { into, skills } = retirements.get(name) ?? {}
  requireThat(into, `Review deletion: ${name}`)
  const need = (condition, reason) => requireThat(condition, `Review deletion: ${name} (${reason})`)
  need(!existsSync(inside(root, 'plugins/' + name)), 'still in plugins/')
  const [before, after] = [name, into].map(plugin => `plugins/${plugin}/`)
  const base = git('ls-tree', '-r', '--name-only', '-z', commit, '--', before, after).split('\0')
  const lists = (catalog, text, plugin) => parse(text, catalog).plugins.some(entry => entry.name === plugin)
  for (const host of hosts) {
    for (const file of [manifest(name, host), manifest(into, host)]) need(base.includes(file), `not in base: ${file}`)
    const catalog = catalogs[targetOf[host]]
    need(lists(catalog, git('show', commit + ':' + catalog), name), `not registered in base: ${catalog}`)
    need(lists(catalog, read(root, catalog), into), `${into} not registered: ${catalog}`)
    const { skills: shown = './skills/' } = plugins.get(into)[host]
    need(['./skills', './skills/'].includes(shown), `${into} limits its skills: ${manifest(into, host)}`)
  }
  const old = base.filter(path => path.startsWith(before)).map(path => path.slice(before.length))
  const had = old.flatMap(path => /^skills\/([^/]+)\/SKILL\.md$/.exec(path)?.[1] ?? []).sort()
  need(had.join() === [...skills].sort().join(), `skills in base differ from the review: ${had.join(', ')}`)
  // スクリプトは相対パスで呼び合うので、置き場を保つ。README・資料・評価は、パスでは比べない。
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

// 基準のコミットから変わった旧構成の版が、上がっていること。plugins は Map(名前 → manifest)。
// 切り替えたプラグイン（switched）の旧構成は、無くなっているのが正しい。
export function checkLegacyVersions(root, commit, plugins, switched, fail) {
  const git = (...args) => readGit(root, ...args)
  const paths = [
    git('diff', '--no-ext-diff', '--no-textconv', '--no-renames', '--name-only', '-z', '--relative', commit, '--', 'plugins'),
    git('ls-files', '--others', '--exclude-standard', '-z', '--', 'plugins')
  ].flatMap(s => s.split('\0'))
  const changed = new Set(paths.filter(Boolean).map(p => p.split('/')[1]))
  const retired = []
  for (const name of changed) {
    if (switched.has(name)) continue
    try {
      const current = plugins.get(name)
      if (!current) {
        const into = checkRetirement(root, git, commit, plugins, name)
        // 引き継いだ側は、ほかに変更が無くても版を上げる。足した名前も、この繰り返しで見る。
        changed.add(into)
        retired.push(`${name} -> ${into}`)
        continue
      }
      for (const host of hosts) {
        const file = manifest(name, host)
        if (!git('ls-tree', '--name-only', commit, '--', file)) continue
        requireThat(current[host], `Removed manifest: ${file}`)
        const old = version(parse(git('show', `${commit}:./${file}`), file).version)
        const next = version(current[host].version)
        const i = next.findIndex((v, i) => v !== old[i])
        requireThat(i >= 0 && next[i] > old[i], `Version did not increase: ${file}`)
      }
    } catch (error) { fail(name, error.message) }
  }
  return retired
}

// 旧構成の配置の許可リスト。
export function legacyLayout(dir) {
  const found = []
  const validate = (folder, label, allowed) => {
    for (const name of readdirSync(folder)) if (!allowed.includes(name)) found.push(`Unexpected entry ${label}${name}`)
    const scripts = posix.join(folder, 'references/scripts')
    if (existsSync(scripts)) for (const name of ['knowledge', 'lib', 'bin', 'py', 'sh']) if (existsSync(posix.join(scripts, name))) found.push(`Use a task name ${label}references/scripts/${name}`)
  }
  const base = dir.replaceAll('\\', '/')
  validate(base, '', '.claude-plugin .codex-plugin adapters commands skills agents hooks mcp references assets evals README.md LICENSE'.split(' '))
  const skills = posix.join(base, 'skills')
  if (existsSync(skills)) for (const name of readdirSync(skills)) validate(posix.join(skills, name), `skills/${name}/`, 'SKILL.md README.md references agents evals assets'.split(' '))
  return found
}
