// Ask git about a repository that may be hostile. No hooks, filters, fsmonitor, pager or network.
import { spawnSync } from 'node:child_process'
import { randomUUID } from 'node:crypto'
import { existsSync, lstatSync, readFileSync, readlinkSync, realpathSync, statSync } from 'node:fs'
import { delimiter, dirname, isAbsolute, join, relative, resolve } from 'node:path'
import { fileURLToPath } from 'node:url'
import { decode, InputError, need, unify } from './files.mjs'

const here = dirname(fileURLToPath(import.meta.url))
const outside = (root, path) => {
  const inner = relative(root, path)
  return isAbsolute(inner) || inner.startsWith('..')
}

// Windows looks in the current directory before PATH. Resolve the program first and run it from here.
export function findGit(root) {
  const name = process.platform === 'win32' ? 'git.exe' : 'git'
  for (const entry of (process.env.PATH ?? '').split(delimiter)) {
    const dir = entry.replace(/^"|"$/g, '')
    if (!isAbsolute(dir) || !outside(root, dir)) continue
    const file = join(dir, name)
    if (statSync(file, { throwIfNoEntry: false })?.isFile()) return file
  }
  return null
}

// Words too common to identify a private project.
const common = new Set(('main master repo repos project projects default defaultcollection collection team teams group code source sources ' +
  'application apps web site website server client frontend backend service services shop store core common shared library libs ' +
  'docs test tests demo sample example examples tool tools plugin plugins api lib src bin dev web www git doc new old tmp').split(' '))

const usable = names => [...names].filter(name => name.length >= 2 && !/^(?:_git|v\d+)$/i.test(name) && !common.has(name.toLowerCase()))
const slashed = path => path.replaceAll('\\', '/').replace(/^\.\//, '').replace(/\/$/, '')

const fixed = ['core.fsmonitor=false', 'core.hooksPath=/dev/null', 'protocol.allow=never', 'log.showSignature=false',
  'core.quotePath=false', 'core.longPaths=true', 'core.pager=', 'diff.external=',
  // A submodule is another repository, with programs of its own in its settings.
  'diff.submodule=short', 'submodule.recurse=false',
  // A change must look the same on every machine, because the ledger points to its rows.
  'diff.algorithm=myers', 'diff.indentHeuristic=true', 'diff.interHunkContext=0', 'diff.suppressBlankEmpty=false', 'diff.noprefix=false', 'diff.mnemonicPrefix=false'].flatMap(item => ['-c', item])

// Windows sends the name of the user and a hash of the password to a computer that a path names. The settings of a repository can name one,
// and git opens such a path on its own: an included file, the ignore rules, borrowed objects. So look at them before git does.
const share = /^(?:\\\\|\/\/)([^\\/]+)/, serverOf = path => share.exec(path)?.[1].toLowerCase() ?? null
function refuseShares(top) {
  const own = serverOf(top), read = file => { try { return readFileSync(file, 'utf8') } catch { return '' } }
  const check = (path, place) => { const server = serverOf(path.trim()); need(!server || server === own, `${place} of this repository points to another computer (${path.trim().slice(0, 80)}). Git would connect to it. Ask the user who wrote that setting, and investigate a copy without it`); return path.trim() }
  const open = (file, place) => { const info = lstatSync(file, { throwIfNoEntry: false }); if (info?.isSymbolicLink()) check(readlinkSync(file), place); return info?.isDirectory() ? '' : read(file) }
  const seen = new Set()
  const settings = (file, place) => {
    if (seen.has(file) || seen.size > 100) return
    seen.add(file)
    for (const line of open(file, place).split(/\r?\n/)) {
      const [, key, value] = /^\s*(?:\[[^\]]*\]\s*)?([a-z][\w.-]*)\s*=\s*(.*)$/i.exec(line) ?? []
      // The address of a remote is only used by commands that go to the network.
      if (!key || /^(?:push)?(?:url|insteadof)$/i.test(key)) continue
      const path = check(value.replace(/^"/, '').replace(/"?\s*(?:[#;].*)?$/, '').replaceAll('\\\\', '\\'), `"${key}" in the Git settings`)
      const next = key.toLowerCase() === 'path' && resolve(dirname(file), path)
      if (next && !outside(top, next)) settings(next, 'an included file')
    }
  }
  const mark = join(top, '.git'), pointer = lstatSync(mark).isFile() ? /^gitdir:(.*)$/m.exec(read(mark))?.[1] ?? '' : ''
  if (!pointer) open(mark, '".git"')
  const dir = pointer ? resolve(top, check(pointer, '".git"')) : mark, common = check(open(join(dir, 'commondir'), '"commondir"'), '"commondir"'), shared = common ? resolve(dir, common) : dir
  for (const folder of new Set([dir, shared])) for (const name of ['config', 'config.worktree']) settings(join(folder, name), `".git/${name}"`)
  for (const line of open(join(shared, 'objects/info/alternates'), '"alternates"').split('\n')) check(line, 'the list of borrowed objects')
}

export function openRepository(input) {
  need(statSync(resolve(input), { throwIfNoEntry: false })?.isDirectory(), 'root is not a folder: ' + input)
  const root = realpathSync.native(resolve(input))
  // The settings of the user may come with the environment, as in a cloud session. Everything else there could lead Git to another folder or program.
  const env = Object.fromEntries(Object.entries(process.env).filter(([key]) => !/^GIT_(?!CONFIG_)/i.test(key)))
  // The repository can allow a transport in its own settings, but not over this variable. A name that nobody can guess allows none.
  Object.assign(env, { GIT_ALLOW_PROTOCOL: randomUUID(), GIT_NO_LAZY_FETCH: '1', GIT_TERMINAL_PROMPT: '0', GIT_OPTIONAL_LOCKS: '0' })
  let program
  // check-ignore is the one command here that rejects literal pathspecs.
  const run = args => spawnSync(program, ['--no-pager', '--no-optional-locks', ...(args[0] === 'check-ignore' ? [] : ['--literal-pathspecs']), ...fixed, '-C', root, ...args],
    // Looking for a word in a long history takes a while.
    { cwd: here, env, maxBuffer: Infinity, timeout: args[0] === 'log' ? 300000 : 60000, windowsHide: true, stdio: ['ignore', 'pipe', 'pipe'] })
  // Status 1 is an ordinary "no". Anything else is a failure that must not look like one.
  const finish = (args, { status, stdout, stderr, error }) => {
    if (status === 0 && !error) return stdout
    if (status === 1 && !error) return null
    need(false, `git ${args[0]} failed: ` + (stderr?.toString('utf8').trim().split('\n')[0] || error?.code || 'no message'))
  }
  const raw = (...args) => finish(args, run(args))
  const attempt = (...args) => {
    try { return raw(...args) } catch (error) { if (error instanceof InputError) return null; throw error }
  }
  const text = (...args) => raw(...args)?.toString('utf8').replace(/\r?\n$/, '') ?? null

  const marked = findUp(root)
  if (!marked) return { root, git: false, head: null, branch: null, authors: () => [], remotes: () => [], origin: () => null, address: () => null, hasCommit: () => false, paths: () => [], holds: path => !path.includes('..') && existsSync(join(root, slashed(path))), privateNames: () => usable([root.split(/[\\/]/).at(-1)]) }
  if (process.platform === 'win32') refuseShares(marked)
  program = findGit(root)
  need(program, 'git was not found on PATH')
  const [top, shallow, ends] = text('rev-parse', '--show-toplevel', '--is-shallow-repository', '--git-path', 'shallow').split(/\r?\n/)
  need(realpathSync.native(top) === root, 'root must be the top of the Git worktree: ' + top)
  // A branch may exist on the server only.
  const find = name => ['', 'refs/remotes/origin/'].map(place => attempt('rev-parse', '--verify', '--quiet', '--end-of-options', `${place}${name}^{commit}`)?.toString('utf8').trim()).find(Boolean) ?? null

  const cache = new Map()
  let present, joined, edges, server
  const reached = new Map()
  const blob = (revision, path) => {
    const key = revision + ':' + path
    if (!cache.has(key)) {
      const entry = raw('ls-tree', '-z', revision, '--', path)?.toString('utf8').split('\0')[0]
      const match = /^(\d{6}) (\w+) ([0-9a-f]+)\t/.exec(entry ?? '')
      cache.set(key, match && match[2] === 'blob' && match[1] !== '120000' ? raw('cat-file', 'blob', match[3]) : null)
    }
    return cache.get(key)
  }
  return {
    root,
    git: true,
    head: text('rev-parse', '--verify', '--quiet', 'HEAD'),
    branch: text('branch', '--show-current') || null,
    raw,
    // Git lists what it can and only warns about folders it could not open.
    list(...args) {
      const result = run(args)
      return { names: finish(args, result).toString('utf8').split('\0').filter(Boolean), warnings: result.stderr.toString('utf8').split('\n').filter(line => /^(?:warning|error):/.test(line)) }
    },
    attempt,
    text,
    blob,
    find,
    commitOf(name) {
      need(typeof name === 'string' && /^[\p{L}\p{N}_][\p{L}\p{N}_./@^~+#%=,-]{0,199}$/u.test(name), 'invalid revision name')
      const id = find(name)
      need(id, 'unknown revision: ' + name + (shallow === 'true' ? '. This copy holds only a part of the history' : ''))
      return id
    },
    // Where a shallow clone was cut off, a commit seems to have added every line of every file.
    shallow: shallow === 'true',
    isEdge(commit) {
      edges ??= new Set(shallow === 'true' ? readFileSync(resolve(root, ends), 'utf8').split(/\r?\n/) : [])
      return edges.has(commit)
    },
    // Compare decoded text, because autocrlf and working-tree encodings change the bytes only.
    isCommitted(path, content, encoding) {
      const stored = this.head && blob(this.head, path)
      if (!stored) return false
      if (!stored.length) return !content
      return [undefined, encoding].some(name => { try { return unify(decode(stored, name)?.text ?? '') === unify(content) } catch { return false } })
    },
    hasCommit: name => attempt('cat-file', '-e', name + '^{commit}') !== null,
    // A file that is not committed yet belongs to the project as well.
    paths() { return present ??= this.list('ls-files', '-z', '-c', '-o', '--exclude-standard').names },
    // A path counts from any folder of the repository, so "Order/Shipping.cs" is found as well.
    holds(path) {
      const wanted = slashed(path)
      joined ??= '/' + this.paths().join('\n/')
      // A file that Git ignores is not in the list.
      return wanted.includes('/') && (joined.includes('/' + wanted + '\n') || joined.endsWith('/' + wanted) || joined.includes('/' + wanted + '/') || (!wanted.includes('..') && existsSync(join(root, wanted))))
    },
    // The folder, private hosts and repository owners.
    privateNames() {
      const names = new Set([root.split(/[\\/]/).at(-1)])
      for (const { host, path } of this.remotes()) {
        if (!/^(?:www\.|ssh\.)?(?:github\.com|gitlab\.com|bitbucket\.org|dev\.azure\.com|codeberg\.org)$/i.test(host)) names.add(host)
        for (const part of path.split('/')) names.add(part)
      }
      return usable(names)
    },
    origin: () => server ??= text('config', '--get', 'remote.origin.url') || (text('config', '--get-regexp', '^remote\\..*\\.url$') ?? '').split(/\r?\n/)[0].replace(/^\S+ /, ''),
    // The address of the server, when it is known to hold this commit too. A link to what was never pushed leads nowhere.
    address(commit) {
      if (!reached.has(commit)) reached.set(commit, Boolean(attempt('for-each-ref', '--count=1', '--format=x', '--contains', commit, 'refs/remotes')?.length))
      return reached.get(commit) ? this.origin() : null
    },
    // Names outside ASCII are written as %E5%8F%97 in an address.
    remotes() {
      const plain = path => path.split('/').map(part => { try { return decodeURIComponent(part) } catch { return part } }).join('/')
      return (text('config', '--get-regexp', '^remote\\..*\\.url$') ?? '').split('\n').flatMap(line => {
        const [, host, path] = /^(?:[a-z][a-z0-9+.-]*:\/\/)?(?:[^@/]+@)?([^/:]+)(?::\d+(?=\/))?[/:]\/?(.+?)(?:\.git)?\/?$/i.exec(line.split(' ').slice(1).join(' ')) ?? []
        return host ? [{ host: host.toLowerCase(), path: plain(path) }] : []
      })
    },
    // People who appear in the history. Names of one letter say nothing.
    authors() {
      return this.head ? [...new Set(text('log', '-50000', '--format=%an').split('\n').map(name => name.trim()))].filter(name => name.length >= 2) : []
    }
  }
}

function findUp(start) {
  for (let dir = start; ; dir = dirname(dir)) {
    if (existsSync(join(dir, '.git'))) return dir
    if (dirname(dir) === dir) return null
  }
}
