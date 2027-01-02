// The programs of the package, and what each of them may import and start. Everything that is allowed is listed, so a
// wanted change to a script has to be made here too. Which items, skills, manifests and hooks a package has is checked by
// the generator, and the registration of the hook in notice.test.mjs.
import { readFileSync, readdirSync } from 'node:fs'
import { join } from 'node:path'

export const designSkills = ['bridge-mock', 'local-design', 'mock-capture']
export const captureScripts = 'skills/mock-capture/scripts/capture/'
// capture.py is checked by capture_static.py, the others line by line or call by call in package.test.mjs.
export const designPrograms = ['scripts/local-design.mjs', 'scripts/git-boundary.mjs', 'scripts/setup/check-workspace.mjs',
  'scripts/setup/setup_venv.sh', 'scripts/setup/teardown_venv.sh',
  captureScripts + 'capture.py', captureScripts + 'launch.mjs', captureScripts + 'run_via_job.sh']
// Copies of files that other tests look at. package.test.mjs compares them with the originals.
export const isShared = file => file.startsWith('scripts/_shared/')
export const isEntry = file => /^(?:hooks|com\.openai\/hooks)\/run\.mjs$/.test(file)

// The other scripts. When one changes, take over what the findings call unexpected and drop what they call missing.
// imports: the modules of a Node script, in any order. Names do not count, except those of node:child_process.
// processes: of a Node script every call that starts a program, and every call of a function whose name starts
//   with git, or of a method of one, since that is what the wrappers around git are called. Of a shell script
//   every line that starts git, node or another interpreter. Spaces and line breaks count as one space.
export const harnessScripts = {
  'scripts/harness.mjs': {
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
      `git.ask('', 'ls-files', '--', '.agent/.local/')`,
      `git('ls-files', '-i', '-c', '-o', '--exclude-standard', '--', refs)`,
      `git('rev-parse', 'HEAD')`,
      'gitAt(process.cwd())',
      'gitAt(root)',
      `git.ask('', 'check-ignore', '--no-index', '--', ...paths)`,
      `git.ask('', 'check-ignore', ...more, '--no-index', '--', ...places.map(place => '.agent/.local/' + place))`,
      "git.ask('', 'config', '--get-regexp', '^remote\\\\..*\\\\.promisor$')",
      'gitAt(root, Date.now() + patience)'
    ]
  },
  'scripts/legacy-preview.mjs': {
    imports: ['node:child_process', 'node:fs', 'node:path', 'node:util', './_shared/work/repository.mjs'],
    processes: [
      'gitEnvironment()',
      `git('rev-parse', '--show-toplevel')`,
      `git('branch', '--show-current')`,
      `git('rev-parse', '--verify', 'HEAD^{commit}')`,
      `git('ls-files', '--', '.claude/.local', '.agent/.local')`,
      `git('status', '--porcelain=v1', '-z', '--untracked-files=all', '--', ':(exclude).agent/.local', ':(exclude).claude/.local')`,
      `git('cat-file', '-t', sha)`,
      `git('merge-base', '--is-ancestor', sha, head)`,
      `gitAsk('check-ignore', '--no-index', '--', ...places.map(place => folder + place))`,
      `git('ls-files', '-z', '--', '.claude/CLAUDE.md', refs)`,
      `git('ls-files', '-i', '-c', '-o', '--exclude-standard', '--', refs, '.agent/references', '.agent/project.md', '.claude/CLAUDE.md')`,
      `git('rev-parse', 'HEAD')`,
      `spawnSync('git', ['-C', root, '-c', 'core.fsmonitor=false', ...params], { cwd: import.meta.dirname, encoding: 'utf8', env, windowsHide: true, maxBuffer: 64 * 1024 * 1024 })`,
      'gitAsk(...params)',
      `gitAsk('check-ignore', '--no-index', '--', ...report.files.map(f => f.to))`
    ]
  },
  'scripts/project-files.mjs': {
    imports: ['node:child_process', 'node:crypto', 'node:fs', 'node:path', 'node:url'],
    processes: [
      `execFileSync('git', ['-C', dir, '-c', 'core.fsmonitor=false', ...args], { ...settings(until), encoding: 'utf8', stdio: ['ignore', 'pipe', 'pipe'] })`,
      `execFileSync('git', ['-C', dir, '-c', 'core.fsmonitor=false', ...args], { ...settings(until), input: Buffer.from(input), stdio: ['pipe', 'pipe', 'pipe'] })`,
      `spawnSync('git', ['-C', dir, '-c', 'core.fsmonitor=false', ...args], { ...settings(until), encoding: 'utf8', input, stdio: ['pipe', 'pipe', 'pipe'] })`
    ]
  },
  'scripts/sync-state.mjs': {
    imports: ['./project-files.mjs'],
    processes: [`git.ask('', 'merge-base', '--is-ancestor', baseline, head)`]
  },
  'scripts/screens/drift.mjs': {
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
  'scripts/screens/inspect.mjs': {
    imports: ['node:fs', 'node:path', '../project-files.mjs', '../sync-state.mjs', './links.mjs', './registry.mjs'],
    processes: ["git.ask(paths.join('\\0') + '\\0', 'check-ignore', '-z', '--stdin')"]
  },
  'scripts/screens/links.mjs': {
    imports: ['node:path', './registry.mjs'],
    processes: []
  },
  'scripts/screens/registry.mjs': {
    imports: ['../project-files.mjs'],
    processes: []
  },
  'scripts/screens.mjs': {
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
  'scripts/hooks/sync-notice.mjs': {
    imports: ['node:fs', 'node:path', 'node:url', '../_shared/launch/entry.mjs', '../project-files.mjs', '../screens/drift.mjs'],
    processes: ['gitAt(path, until)', "git.ask('', ...args)", 'gitAt(root, until)']
  },
  'scripts/validate/validate_harness.sh': {
    processes: [
      'elif problem=$(node "$(dirname "${BASH_SOURCE[0]}")/check-state.mjs" < "$state_file" 2>/dev/null); then',
      'screens=$(node "$(dirname "${BASH_SOURCE[0]}")/../screens.mjs" check --root "$target" --lines 2>/dev/null) || :'
    ]
  },
  'scripts/validate/check-state.mjs': {
    imports: ['node:fs', '../sync-state.mjs'],
    processes: []
  }
}

// A package in memory, path by path, so that a control changes a copy without touching the disk.
export function load(dir) {
  const tree = new Map()
  for (const entry of readdirSync(dir, { recursive: true, withFileTypes: true })) if (entry.isFile()) {
    const path = join(entry.parentPath, entry.name)
    tree.set(path.slice(dir.length + 1).replaceAll('\\', '/'), readFileSync(path))
  }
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

// What the programs of a package have against these lists.
export function programs(tree) {
  const found = []
  const flag = (kind, detail) => found.push(kind + ': ' + detail)
  const listed = [...designPrograms, ...Object.keys(harnessScripts)]
  for (const file of listed) if (!tree.has(file)) flag('missing', file)
  for (const [file, body] of tree) {
    if (isShared(file) || isEntry(file)) continue
    const head = body.subarray(0, 4)
    const runs = programPattern.test(file) || head.subarray(0, 2).toString() === '#!' || binaryHeader.test(head.toString('hex'))
    if (runs && !listed.includes(file)) flag('executable', file)
    if (designPrograms.includes(file)) continue
    // A script that is not listed is read as well, so that the findings hold what its entry needs.
    const rule = harnessScripts[file] ?? { imports: [], processes: [] }
    if (/\.[cm]?[jt]s$/i.test(file)) checkNode(file, source(tree, file), rule, flag)
    else if (/\.(?:ba)?sh$/i.test(file)) checkShell(file, source(tree, file), rule, flag)
  }
  return found
}
