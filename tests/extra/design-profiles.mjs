// What the package with the design skills holds. Everything that is allowed is listed, so a wanted change to the
// package has to be made here too. The findings say which list it concerns:
// - harnessScripts: a script of project-harness is added or removed, or it imports or starts something else
// - profiles: any other top-level item, skill, command or hook. Keys of manifests and catalogs have lists of their own
// The contents of the design files are listed in design.mjs.
import assert from 'node:assert/strict'
import { readFileSync, readdirSync } from 'node:fs'
import { join } from 'node:path'
import { isDeepStrictEqual } from 'node:util'

export const designSkills = ['bridge-mock', 'local-design', 'mock-capture']
const harnessSkills = ['harness-define', 'harness-init', 'harness-project', 'harness-update']
const skillLevel = ['SKILL.md', 'README.md', 'references', 'evals']
export const captureScripts = 'skills/mock-capture/references/scripts/capture/'
// capture.py is checked by capture_static.py, the others line by line or call by call in design.mjs.
const designPrograms = ['references/scripts/local-design.mjs', 'references/scripts/git-boundary.mjs', 'references/scripts/setup/check-workspace.mjs',
  'references/scripts/setup/setup_venv.sh', 'references/scripts/setup/teardown_venv.sh',
  captureScripts + 'capture.py', captureScripts + 'launch.mjs', captureScripts + 'run_via_job.sh']
// The other files that the skills and the checks of design.mjs read.
const designFiles = ['references/local-design.md', 'references/git-check.md', 'references/capture-environment.md',
  'references/scripts/setup/requirements.txt', 'references/scripts/setup/browsers.json',
  'skills/bridge-mock/references/generation-rules.md', 'skills/mock-capture/references/procedures.md',
  'skills/mock-capture/references/setup.md']

// The scripts of project-harness itself. When one changes, take over what the findings call unexpected and drop
// what they call missing.
// imports: the modules of a Node script, in any order. Names do not count, except those of node:child_process.
// processes: of a Node script every call that starts a program, and every call of a function whose name starts
//   with git, or of a method of one, since that is what the wrappers around git are called. Of a shell script
//   every line that starts git, node or another interpreter. Spaces and line breaks count as one space.
const harnessScripts = {
  'references/scripts/harness.mjs': {
    imports: [
      'node:fs',
      'node:path',
      'node:util',
      './project-files.mjs',
      './screens/drift.mjs',
      './screens/inspect.mjs',
      './screens/registry.mjs',
      './sync-state.mjs'
    ],
    processes: [
      `git('rev-parse', '--show-toplevel')`,
      `git('rev-parse', '--verify', 'HEAD^{commit}')`,
      `git('ls-files', '--', '.agent/.local/')`,
      `git('ls-files', '-i', '-c', '-o', '--exclude-standard', '--', refs)`,
      `git('rev-parse', 'HEAD')`,
      'gitAt(process.cwd())',
      'gitAt(root)',
      `git.ask('', 'check-ignore', '--no-index', '--', ...paths)`,
      "git.ask('', 'config', '--get-regexp', '^remote\\\\..*\\\\.promisor$')",
      'gitAt(root, Date.now() + patience)'
    ]
  },
  'references/scripts/work.mjs': {
    imports: ['node:crypto', 'node:fs', 'node:path', 'node:util', './progress-anchor.mjs', './project-files.mjs'],
    processes: [
      `git('rev-parse', '--show-toplevel')`,
      `git('branch', '--show-current')`,
      `git('ls-files', '--', '.agent/.local/')`,
      `git('rev-parse', '--verify', 'HEAD')`,
      `git('check-ignore', '--no-index', '-q', '--', '.agent/.local/')`,
      'gitAt(process.cwd())',
      'gitAt(root)'
    ]
  },
  'references/scripts/progress-anchor.mjs': {
    imports: ['node:fs', 'node:path'],
    processes: [
      `git('rev-parse', '--disambiguate=' + prefix)`,
      `git('cat-file', '-t', oid)`,
      `git('merge-base', '--is-ancestor', oid, 'HEAD')`
    ]
  },
  'references/scripts/legacy-preview.mjs': {
    imports: ['node:child_process', 'node:fs', 'node:path', 'node:util'],
    processes: [
      `git('rev-parse', '--show-toplevel')`,
      `git('branch', '--show-current')`,
      `git('rev-parse', '--verify', 'HEAD^{commit}')`,
      `git('ls-files', '--', '.claude/.local', '.agent/.local')`,
      `git('status', '--porcelain=v1', '-z')`,
      `git('cat-file', '-t', sha)`,
      `git('merge-base', '--is-ancestor', sha, head)`,
      `git('check-ignore', '--no-index', '-q', '--', '.agent/.local/')`,
      `git('check-ignore', '--no-index', '-q', '--', '.claude/.local/')`,
      `git('ls-files', '-z', '--', '.claude/CLAUDE.md', refs)`,
      `git('ls-files', '-i', '-c', '-o', '--exclude-standard', '--', refs, '.agent/references', '.agent/project.md', '.claude/CLAUDE.md')`,
      `git('rev-parse', 'HEAD')`,
      `spawnSync('git', ['-C', root, '-c', 'core.fsmonitor=false', ...params], { cwd: import.meta.dirname, encoding: 'utf8', env, windowsHide: true })`,
      'gitAsk(...params)',
      `gitAsk('check-ignore', '--no-index', '--', ...report.files.map(f => f.to))`
    ]
  },
  'references/scripts/project-files.mjs': {
    imports: ['node:child_process', 'node:crypto', 'node:fs', 'node:path', 'node:url'],
    processes: [
      `execFileSync('git', ['-C', dir, '-c', 'core.fsmonitor=false', ...args], { ...settings(until), encoding: 'utf8', stdio: ['ignore', 'pipe', 'pipe'] })`,
      `execFileSync('git', ['-C', dir, '-c', 'core.fsmonitor=false', ...args], { ...settings(until), input: Buffer.from(input), stdio: ['pipe', 'pipe', 'pipe'] })`,
      `spawnSync('git', ['-C', dir, '-c', 'core.fsmonitor=false', ...args], { ...settings(until), encoding: 'utf8', input, stdio: ['pipe', 'pipe', 'pipe'] })`
    ]
  },
  'references/scripts/sync-state.mjs': {
    imports: ['./project-files.mjs'],
    processes: [`git.ask('', 'merge-base', '--is-ancestor', baseline, head)`]
  },
  'references/scripts/screens/drift.mjs': {
    imports: ['./registry.mjs', 'node:path', '../project-files.mjs'],
    processes: [
      `git('rev-list', '--count', '--max-count=' + threshold, range, ...pathspec)`,
      `git('rev-list', '--max-count=' + size, '--skip=' + skip, range, ...pathspec)`,
      `git('rev-list', '--full-history', '--max-count=1', range, '--', registryFile)`,
      `git('rev-list', '--count', range, ...pathspec)`,
      `git('rev-list', range, ...pathspec)`,
      `git('rev-list', range, ...pathspec)`,
      `git.feed(lines(names), 'cat-file', '--batch-check=%(objectname) %(objecttype) %(objectsize)')`,
      `git.feed(lines(pairs.map(pair => pair.join(' '))), 'diff-tree', '--stdin', '-z', '--no-renames', '--ignore-submodules=none', '--', ...paths)`,
      `git.feed(lines(wanted), 'rev-list', '--objects', '--no-object-names', '--missing=print', '--ignore-missing', '--stdin')`,
      `git.feed(lines(part.map(item => item.name)), 'cat-file', '--batch')`,
      `git.feed(lines(commits), 'rev-list', '--no-walk=unsorted', '--parents', '--stdin')`,
      `git('ls-tree', head, '--', registryFile)`,
      `git.feed('', 'diff-tree', '-r', '-z', renames, '--ignore-submodules=none', '--name-status', baseline, head)`,
      `git('rev-parse', '--verify', commit + '^{tree}')`,
      `git('rev-list', '--merges', '--max-count=1', baseline + '..' + head)`,
      `git('rev-parse', '--verify', commit + '^{tree}')`,
      'git.inTime()'
    ]
  },
  'references/scripts/screens/inspect.mjs': {
    imports: ['node:fs', 'node:path', '../project-files.mjs', '../sync-state.mjs', './links.mjs', './registry.mjs'],
    processes: ["git.ask(paths.join('\\0') + '\\0', 'check-ignore', '-z', '--stdin')"]
  },
  'references/scripts/screens/links.mjs': {
    imports: ['node:path', './registry.mjs'],
    processes: []
  },
  'references/scripts/screens/registry.mjs': {
    imports: ['../project-files.mjs'],
    processes: []
  },
  'references/scripts/screens.mjs': {
    imports: [
      'node:fs',
      'node:path',
      'node:util',
      './project-files.mjs',
      './screens/inspect.mjs',
      './screens/links.mjs',
      './screens/registry.mjs',
      './sync-state.mjs'
    ],
    processes: [
      'gitAt(root)',
      `git('rev-parse', '--show-toplevel')`,
      `git('rev-parse', '--verify', 'HEAD^{commit}')`,
      `git.ask('', 'check-ignore', '--no-index', '--', registryFile, indexFile)`
    ]
  },
  'references/scripts/hooks/read-state.mjs': {
    imports: ['node:fs'],
    processes: []
  },
  'references/scripts/hooks/codex_freshness.sh': {
    processes: ['bash "$(dirname -- "${BASH_SOURCE[0]}")/freshness_check.sh" codex || exit 0']
  },
  'references/scripts/hooks/freshness_check.sh': {
    processes: [
      'repo_root=$(git -C "$base_dir" rev-parse --show-toplevel 2>/dev/null) || {',
      'state_pair=$(node "$(dirname "${BASH_SOURCE[0]}")/read-state.mjs" < "$state_file" 2>/dev/null) || {',
      'git -C "$repo_root" merge-base --is-ancestor "$last_synced" HEAD 2>/dev/null || {',
      'answer=$(node "$(dirname "${BASH_SOURCE[0]}")/count-drift.mjs" "$repo_root" "$last_synced" "$threshold" 2>/dev/null) || {'
    ]
  },
  'references/scripts/hooks/count-drift.mjs': {
    imports: ['../project-files.mjs', '../screens/drift.mjs'],
    processes: ['gitAt(root, Date.now() + 10000)']
  },
  'references/scripts/validate/validate_harness.sh': {
    processes: [
      'elif problem=$(node "$(dirname "${BASH_SOURCE[0]}")/check-state.mjs" < "$state_file" 2>/dev/null); then',
      'screens=$(node "$(dirname "${BASH_SOURCE[0]}")/../screens.mjs" check --root "$target" --lines 2>/dev/null) || :'
    ]
  },
  'references/scripts/validate/check-state.mjs': {
    imports: ['node:fs', '../sync-state.mjs'],
    processes: []
  }
}

// The repository layout rules allow agents/ and assets/, but they are refused here on purpose: an agent
// definition can grant tools that reach outside, and an asset can carry scripts or remote references.
// Admit them only together with checks for their contents.
const topLevel = ['.claude-plugin', '.codex-plugin', 'adapters', 'commands', 'skills', 'references', 'README.md', 'LICENSE']
// Folders that hold the files listed here, all of them and no other.
const manifestFolders = { '.claude-plugin': ['plugin.json'], '.codex-plugin': ['plugin.json'] }
// The key hooks is allowed where the configuration names an adapter for the manifest.
export const manifestKeys = {
  '.claude-plugin/plugin.json': ['name', 'version', 'description', 'author', 'homepage', 'repository', 'license',
    'category', 'keywords', 'dependencies'],
  '.codex-plugin/plugin.json': ['name', 'version', 'description', 'license', 'author', 'skills', 'interface']
}
const interfaceKeys = ['displayName', 'shortDescription', 'defaultPrompt']
// The keys of the entry of a plugin in the catalog of each host.
export const catalogKeys = {
  '.claude-plugin/marketplace.json': ['name', 'source', 'description', 'author', 'category', 'keywords'],
  '.agents/plugins/marketplace.json': ['name', 'source', 'policy', 'category']
}
// A whole adapter. Another event, matcher, command, timeout or handler makes it another hook.
const sessionStart = handler => ({ hooks: { SessionStart: [{ matcher: 'startup|resume', hooks: [handler] }] } })

// What README.md tells the users: the installation, the files that old versions left behind, and what replaces
// each of the old entry points, which projects still use.
const guide = [
  ['the installation from a clone', /git clone https:\/\/github\.com\/dmajima\/claude-plugins/],
  ['the folder of the old browser', /ms-playwright/],
  ...['design-init', 'design-mock', 'design-status', 'design-push', 'design-pull',
    'bridge-init', 'bridge-status', 'bridge-push', 'bridge-pull'].map(name => ['the old entry point ' + name, new RegExp('`' + name + '`')])
]

export const profiles = {
  'project-harness': {
    topLevel,
    closed: { ...manifestFolders, adapters: ['claude-code.json', 'codex.json'], commands: ['define.md', 'init.md', 'update.md'] },
    skills: [...harnessSkills, ...designSkills],
    // Not bound to the refusal of external routes, which is worded for the design skills.
    exempt: harnessSkills,
    hooks: {
      '.claude-plugin/plugin.json': { file: 'adapters/claude-code.json', content: sessionStart({ type: 'command',
        command: 'bash "${CLAUDE_PLUGIN_ROOT}/references/scripts/hooks/freshness_check.sh"', shell: 'bash', timeout: 15 }) },
      '.codex-plugin/plugin.json': { file: 'adapters/codex.json', content: sessionStart({ type: 'command',
        command: 'bash "${PLUGIN_ROOT}/references/scripts/hooks/codex_freshness.sh"', timeout: 15 }) }
    },
    scripts: harnessScripts,
    // Declared as none, or not declared at all.
    dependencies: ['[]', undefined],
    // Also the old and the new name of each design skill, in one line.
    guide: [...guide, ...designSkills.map(name => ['design-bridge:' + name + ' beside project-harness:' + name,
      new RegExp('^(?=.*\\bdesign-bridge:' + name + '\\b)(?=.*\\bproject-harness:' + name + '\\b)', 'm')])],
    // The template shows where a local server answers.
    addresses: { 'references/templates/environment.md': /^http:\/\/localhost(?:[:/]|$)/ },
    // The package that the design skills came from. No catalog lists it any more, and only these documents may
    // still show how it was called.
    former: { name: 'design-bridge', files: ['README.md', 'references/local-design.md'] }
  }
}

// The configuration for the package in this folder. Both manifests have to give its name.
export function profileOf(dir) {
  const [name, ...others] = Object.keys(manifestKeys).map(file => JSON.parse(readFileSync(join(dir, file), 'utf8')).name)
  assert.deepEqual(others, [name], 'The manifests give different names')
  assert.ok(Object.hasOwn(profiles, name), 'No configuration for ' + name + ' among ' + Object.keys(profiles).join(', ') +
    ' (profiles in tests/extra/design-profiles.mjs)')
  return { name, ...profiles[name] }
}

// A package in memory, path by path, so that a control changes a copy without touching the disk. An empty folder
// stands as a path with a slash at its end.
export function load(dir) {
  const tree = new Map()
  const walk = folder => {
    const entries = readdirSync(join(dir, folder), { withFileTypes: true })
    if (!entries.length) tree.set(folder, Buffer.alloc(0))
    for (const entry of entries) {
      if (entry.isDirectory()) walk(folder + entry.name + '/')
      else tree.set(folder + entry.name, readFileSync(join(dir, folder + entry.name)))
    }
  }
  walk('')
  return tree
}
export const source = (tree, file) => tree.get(file).toString('utf8').replaceAll('\r\n', '\n')

const programPattern = /\.(?:[cm]?[jt]sx?|pyw?c?|pyz|sh|bash|zsh|ksh|fish|ps1|psm1|bat|cmd|exe|com|msi|dll|so|dylib|node|wasm|jar|zip|rb|pl|php|lua|vbs|wsf)$/i
// ELF, PE and Mach-O (thin and universal) start with fixed bytes, whatever the file is called.
const binaryHeader = /^(?:7f454c46|4d5a|feedfac[ef]|c[ef]faedfe|cafebab[ef]|b[ef]bafeca)/
export const banned = [/\bfetch\b/, /\bWebSocket\b/, /\bEventSource\b/, /\bimport\s*\(/, /\bcreateRequire\b/,
  /\bworker_threads\b/, /\bgetBuiltinModule\b/, /\bglobalThis\s*\[/, /\bglobal\s*\[/, /\bprocess\s*\[/,
  /\bReflect\s*\./, /\beval\s*\(/, /\bFunction\s*\(/, /\bprocess\s*\.\s*binding\b/,
  /\bprocess\s*\.\s*dlopen\b/, /\bprocess\s*\.\s*execve\b/]
// None of these modules opens a connection or loads other code. A script may import no other, whatever its list says.
const safeModules = ['node:child_process', 'node:crypto', 'node:fs', 'node:os', 'node:path', 'node:url', 'node:util']
// All that a script may take from node:child_process. Neither starts a shell unless it is told to.
const starters = ['execFileSync', 'spawnSync']
const starts = /(?<!\bfunction )\b(?:execFileSync|spawnSync|git\w*(?:\.\w+)?)\(/g
// Git commands that talk to another repository, as an argument in a Node script.
const remoteGit = /(['"`])(push|fetch|pull|clone|ls-remote|remote|submodule|fetch-pack|send-pack|send-email)\1/g
// In a shell script: git or an interpreter in the place of a command, and what reaches other machines.
const shellStarts = new RegExp(
  String.raw`(?:^|[(|&;!{]|\b(?:if|elif|then|else|do|while|until|exec|command|env|xargs)\b)\s*` +
  String.raw`(?:git|node|(?:ba|da|k|z)?sh|"?\$\{?BASH\}?"?|python\d?|perl|ruby|pwsh|powershell|eval|source)\s`)
const shellNetwork = [
  /\b(?:curl|wget|ssh|scp|sftp|ftp|rsync|nc|ncat|netcat|socat|telnet|npx|uvx|pipx|npm|pip3?|gh\s+api|Invoke-WebRequest|Invoke-RestMethod)\b/gi,
  /\/dev\/(?:tcp|udp)\b/g,
  /\bgit\b[^\n|;&]*?\s(?:push|fetch|pull|clone|ls-remote|remote|submodule)\b/g,
  /(['"`])(?:node:)?(?:https?|http2|net|tls|dgram|dns|dns\/promises)\1/g
]

// The whole expression of every call, however many lines it takes. Brackets inside strings and comments
// do not count.
export function expressions(code, pattern) {
  return [...code.matchAll(pattern)].map(match => {
    let depth = 0
    let i = match.index + match[0].length - 1
    for (; i < code.length; i++) {
      const c = code[i]
      if (c === "'" || c === '"' || c === '`') {
        for (i++; i < code.length && code[i] !== c; i++) if (code[i] === '\\') i++
      } else if (code.startsWith('//', i)) {
        i = (code + '\n').indexOf('\n', i)
      } else if (code.startsWith('/*', i)) {
        i = (code + '*/').indexOf('*/', i + 2) + 1
      } else if ('([{'.includes(c)) {
        depth++
      } else if (')]}'.includes(c) && --depth === 0) break
    }
    return code.slice(match.index, i + 1).replace(/\s+/g, ' ')
  })
}

// What only one of two lists has. An item that occurs twice has to be listed twice.
function differences(actual, listed) {
  const left = [...listed]
  const extra = actual.filter(item => {
    const i = left.indexOf(item)
    if (i >= 0) left.splice(i, 1)
    return i < 0
  })
  return [...extra.map(item => 'unexpected ' + item), ...left.map(item => 'missing ' + item)]
}

function checkNode(file, code, rule, flag) {
  const count = pattern => code.match(pattern)?.length ?? 0
  const statements = [...code.matchAll(/\b(import|export)\b([^'"`;()]*?\bfrom)?\s*(['"])([^'"]+)\3/g)]
    .map(([, kind, clause = '', , name]) => ({ kind, clause, name }))
  // Each import and each from of the code belongs to a statement that was read, whatever its spelling.
  if (count(/\bimport\s*(?:[{*'"`/]|[\w$]+\s*(?:,|from\b))/g) !== statements.filter(one => one.kind === 'import').length ||
      count(/\bfrom\s*(?:['"`]|\/[*/])/g) !== statements.filter(one => one.clause).length) {
    flag('code', file + ' has an import that cannot be read')
  }
  const modules = [...new Set(statements.map(one => one.name))]
  for (const difference of differences(modules, rule.imports ?? [])) flag('import', file + ' ' + difference)
  for (const name of modules) if (!name.startsWith('.') && !safeModules.includes(name)) flag('network', file + ' ' + name)
  // Under their own names only, or a call could look like any other.
  for (const { clause } of statements.filter(one => /^(?:node:)?child_process$/.test(one.name))) {
    const names = /^\s*\{([^}]*)\}\s*from$/.exec(clause)?.[1].split(',').map(name => name.trim()).filter(Boolean)
    if (!names?.every(name => starters.includes(name))) {
      flag('code', file + ' takes more than ' + starters.join(' and ') + ' from node:child_process')
    }
  }
  for (const pattern of [...banned, /\brequire\s*\(/]) if (pattern.test(code)) flag('code', file + ' ' + pattern.source)
  for (const [, , command] of code.matchAll(remoteGit)) flag('network', file + ' git ' + command)
  const calls = expressions(code, starts)
  for (const difference of differences(calls, rule.processes)) flag('process', file + ' ' + difference)
  // Each function appears once in its import and once in each call of it, so no alias can slip in.
  for (const name of starters) {
    const used = calls.filter(call => call.startsWith(name + '(')).length
    if (count(new RegExp('\\b' + name + '\\b', 'g')) !== (used ? used + 1 : 0)) {
      flag('code', file + ' names ' + name + ' outside its import and its calls')
    }
  }
}

function checkShell(file, code, rule, flag) {
  const lines = code.split('\n').map(line => line.trim()).filter(line => !line.startsWith('#'))
  const started = lines.filter(line => shellStarts.test(line)).map(line => line.replace(/\s+/g, ' '))
  for (const difference of differences(started, rule.processes)) flag('process', file + ' ' + difference)
  // Such a script can hold a Node program as well.
  for (const pattern of banned) if (pattern.test(code)) flag('code', file + ' ' + pattern.source)
  for (const pattern of shellNetwork) {
    for (const [match] of lines.join('\n').matchAll(pattern)) flag('network', file + ' ' + match)
  }
}

// What a package holds against its configuration: items, manifests, hooks, programs and the guide in README.md.
export function structure(tree, profile, executable = []) {
  const found = []
  const flag = (kind, detail) => found.push(kind + ': ' + detail)
  const files = [...tree.keys()]
  const names = folder => new Set(files.filter(file => file.startsWith(folder) && file !== folder)
    .map(file => file.slice(folder.length).split('/')[0]))

  for (const name of names('')) if (!profile.topLevel.includes(name)) flag('layout', name)
  for (const name of names('skills/')) {
    const base = 'skills/' + name
    if (tree.has(base) || !profile.skills.includes(name)) flag('layout', base)
    else for (const inner of names(base + '/')) if (!skillLevel.includes(inner)) flag('layout', base + '/' + inner)
  }
  for (const name of profile.skills) if (!tree.has('skills/' + name + '/SKILL.md')) flag('skill', name + ' is missing')
  for (const [folder, listed] of Object.entries(profile.closed)) {
    for (const name of names(folder + '/')) if (!listed.includes(name)) flag('layout', folder + '/' + name)
    for (const name of listed) if (!tree.has(folder + '/' + name)) flag('missing', folder + '/' + name)
  }
  const programs = [...designPrograms, ...Object.keys(profile.scripts)]
  for (const file of ['README.md', 'LICENSE', ...designFiles, ...programs]) if (!tree.has(file)) flag('missing', file)

  for (const [file, keys] of Object.entries(manifestKeys).filter(([file]) => tree.has(file))) {
    const data = JSON.parse(source(tree, file))
    const hook = profile.hooks[file]
    for (const key of Object.keys(data)) if (!keys.includes(key) && !(hook && key === 'hooks')) flag('manifest', file + ' ' + key)
    for (const key of Object.keys(data.interface ?? {})) if (!interfaceKeys.includes(key)) flag('manifest', file + ' interface.' + key)
    if (data.name !== profile.name) flag('manifest', file + ' name ' + data.name)
    if (hook && data.hooks !== './' + hook.file) flag('manifest', file + ' hooks ' + JSON.stringify(data.hooks))
    if (keys.includes('dependencies') && !profile.dependencies.includes(JSON.stringify(data.dependencies))) {
      flag('manifest', 'dependencies must be an empty array')
    }
  }
  for (const { file, content } of Object.values(profile.hooks).filter(hook => tree.has(hook.file))) {
    const adapter = JSON.parse(source(tree, file))
    if (!isDeepStrictEqual(adapter, content)) flag('hook', file + ' ' + JSON.stringify(adapter))
  }

  for (const file of files) {
    const head = tree.get(file).subarray(0, 4)
    const runs = programPattern.test(file) || head.subarray(0, 2).toString() === '#!' ||
      binaryHeader.test(head.toString('hex')) || executable.includes(file)
    if (runs && !programs.includes(file)) flag('executable', file)
  }
  // A script that is not listed is read as well, so that the findings hold what its entry needs.
  for (const file of files.filter(file => !designPrograms.includes(file))) {
    const rule = profile.scripts[file] ?? { imports: [], processes: [] }
    if (/\.[cm]?[jt]s$/i.test(file)) checkNode(file, source(tree, file), rule, flag)
    else if (/\.(?:ba)?sh$/i.test(file)) checkShell(file, source(tree, file), rule, flag)
    else if (profile.scripts[file]) flag('code', file + ' is listed, but only Node and shell scripts are read')
  }

  if (tree.has('README.md')) {
    for (const [what, pattern] of profile.guide) if (!pattern.test(source(tree, 'README.md'))) flag('guide', 'README.md lacks ' + what)
  }
  return found
}

// What the catalogs say of a package: an entry in each, with the listed keys, and none of the package it replaced.
// The lists are the parsed catalogs, in the order of catalogKeys.
export function registration(lists, profile) {
  return Object.entries(catalogKeys).flatMap(([file, keys], i) => {
    const { plugins } = lists[i]
    const entry = plugins.find(one => one.name === profile.name)
    return [
      ...(entry ? Object.keys(entry).filter(key => !keys.includes(key)) : ['has no entry for ' + profile.name]),
      ...(plugins.some(one => one.name === profile.former?.name) ? ['still lists ' + profile.former.name] : [])
    ].map(detail => 'catalog: ' + file + ' ' + detail)
  })
}

// What to correct for each kind of finding, when the change to the package was wanted. For any other kind only the
// package can be corrected.
const remedies = {
  layout: 'topLevel, closed or skills in profiles',
  skill: 'skills in profiles',
  missing: 'the list that still names the file: closed in profiles, harnessScripts, designPrograms or designFiles',
  manifest: 'manifestKeys, or hooks in profiles',
  hook: 'hooks in profiles',
  catalog: 'the catalog, or catalogKeys for a new key of the entry',
  executable: 'harnessScripts: add an entry for the script. What is called unexpected of it here are its imports and processes',
  import: 'imports in harnessScripts (of a design script: nodeScripts of design.mjs). Take over what is unexpected, drop what is missing',
  process: 'processes in harnessScripts (of a design script: nodeScripts of design.mjs). Take over what is unexpected, drop what is missing',
  network: 'the script. No list allows it to reach other machines (a module that cannot do that may join safeModules)',
  code: 'the script. No list allows it to load other code or to hide what it starts',
  shell: 'shellScripts of design.mjs',
  requirements: 'requirements of design.mjs',
  browsers: 'browsers of design.mjs',
  words: 'the document, or captureWordFiles of design.mjs',
  url: 'the document, or addresses in profiles',
  guide: 'README.md of the package, or guide'
}
export function explain(found, name) {
  const kinds = [...new Set(found.map(line => line.split(': ')[0]))].filter(kind => remedies[kind])
  return ['The package does not match the configuration of ' + name + ' in tests/extra/design-profiles.mjs:',
    ...found.map(line => '  ' + line), ...(kinds.length ? ['What to correct if the change was wanted:'] : []),
    ...kinds.map(kind => '  ' + kind + ': ' + remedies[kind])].join('\n')
}
