// Ask git about a repository that may be hostile. No hooks, filters, fsmonitor, pager or network.
import { spawnSync } from 'node:child_process'
import { randomUUID } from 'node:crypto'
import { lstatSync, readdirSync, readFileSync, realpathSync, statSync } from 'node:fs'
import { delimiter, dirname, isAbsolute, join, relative, resolve } from 'node:path'
import { fileURLToPath } from 'node:url'
import { computerIn, decode, InputError, isNear, locate, need, serverOf, unify } from './files.mjs'

const here = dirname(fileURLToPath(import.meta.url))
const outside = (root, path) => {
  const inner = relative(root, path)
  return isAbsolute(inner) || inner.startsWith('..')
}

// While Git keeps a record of its own (trace2), it sometimes ends well on Windows without having said a word, and nothing found is what that looks like. So whoever has switched that on does without it here.
export const SILENT = { GIT_TRACE2: '0', GIT_TRACE2_EVENT: '0', GIT_TRACE2_PERF: '0' }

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

// A name in the index that a checkout puts into the work area. This is the same test as in _shared/work/repository.mjs: a disk that knows no upper and
// lower case takes another spelling for the same folder, Windows takes a short name for it (AGENT~1), and .agent itself is a submodule or a link there.
const inArea = /^\.agent$|^(?:\.agent|ag[^/]*~\d+)\/(?:\.local|lo[^/]*~\d+)(?:\/|$)/i

// The settings of a repository can name another computer, and git opens such a path on its own: an included file, the ignore rules,
// borrowed objects. So look at all of them before git does.
function refuseShares(top, program, env) {
  const own = serverOf(top)
  const refuse = (server, place, path) => need(!server || server === own, `${place} of this repository points to another computer (${path.slice(0, 80)}). Git would connect to it. Ask the user who wrote that setting, and investigate a copy without it`)
  // "%(prefix)/" and ":(optional)" are no part of the path that follows them.
  const check = (text, place) => { const path = text.trim().replace(/^:\(optional\)/, '').replace(/^%\(prefix\)\//, ''); refuse(computerIn(path), place, path); return path }
  const open = (file, place) => { refuse(serverOf(file), place, file); try { return readFileSync(file, 'utf8') } catch { return '' } }
  const seen = new Set()
  const settings = (file, place) => {
    if (seen.has(file)) return
    need(seen.add(file).size <= 100, 'the Git settings of this repository include more than 100 files')
    // Only such a value can lead away, and most settings have none. Git reads them out, because it knows more ways to write them than anybody here.
    if (!/=[\s"]*(?:[\\/]|[:%]\()|include/i.test(open(file, place))) return
    const { status, stdout, stderr } = spawnSync(program, ['config', '--file', file, '--no-includes', '--null', '--list'], { cwd: here, env: { ...env, GIT_DIR: join(here, '.none') }, encoding: 'utf8', timeout: 60000, windowsHide: true })
    need(status === 0, `git cannot read ${place} of this repository: ${stderr?.trim().split('\n')[0]}`)
    for (const [key, ...value] of stdout.split('\0').map(entry => entry.split('\n'))) {
      // The address of a remote is only used by commands that go to the network.
      if (/^branch\..*\.(?:push)?remote$|\.(?:push)?(?:url|insteadof)$/i.test(key)) continue
      const path = check(value.join('\n'), `"${key.split('.').at(-1)}" in the Git settings`)
      // What lies in the user's own folder is read for every repository.
      if (/^include(?:if\..*)?\.path$/i.test(key) && !path.startsWith('~')) settings(resolve(dirname(file), path), 'an included file')
    }
  }
  const borrow = (folder, steps) => {
    for (const line of open(join(folder, 'info/alternates'), 'the list of borrowed objects').split('\n')) {
      if (!line.trim() || line.startsWith('#')) continue
      need(!line.trim().startsWith('"'), 'the list of borrowed objects of this repository is written in quotation marks, which can hide where it leads. Ask the user who wrote it')
      const next = resolve(folder, check(line, 'the list of borrowed objects'))
      if (steps) borrow(next, steps - 1)
    }
  }
  const links = (folder, passed = []) => {
    for (const entry of readdirSync(folder, { withFileTypes: true })) {
      const path = join(folder, entry.name)
      if (entry.isSymbolicLink()) refuse(serverOf(path), `"${entry.name}" in ".git"`, path)
      else if (entry.isDirectory() && !passed.includes(entry.name)) links(path)
    }
  }
  const mark = join(top, '.git'), found = open(mark, '".git"'), dir = found ? resolve(top, check(found.replace(/^gitdir:/, ''), '".git"')) : mark
  const common = open(join(dir, 'commondir'), '"commondir"'), shared = common ? resolve(dir, check(common, '"commondir"')) : dir
  for (const folder of new Set([dir, shared])) {
    for (const name of ['config', 'config.worktree']) settings(join(folder, name), `".git/${name}"`)
    // The repositories of submodules and the store of Git LFS are not opened here.
    if (statSync(folder, { throwIfNoEntry: false })) links(folder, ['modules', 'lfs'])
  }
  borrow(join(shared, 'objects'), 6)
}

const PARTIAL = 'this repository is a partial clone: what is asked for lies only on its server. Take a copy of that server with fetch.mjs'
// `anywhere`: the user has named this folder for a command that may leave the machine.
export function openRepository(input, { anywhere = false } = {}) {
  need(anywhere || isNear(input), `${input} lies on another computer, and Windows would sign in there with the name of the user. Open the session in that folder, or take a copy of it with fetch.mjs and --from`)
  need(statSync(resolve(input), { throwIfNoEntry: false })?.isDirectory(), 'root is not a folder: ' + input)
  const root = realpathSync.native(resolve(input))
  // The settings of the user may come with the environment, as in a cloud session. Everything else there could lead Git to another folder or program.
  const env = Object.fromEntries(Object.entries(process.env).filter(([key]) => !/^GIT_(?!CONFIG_)/i.test(key)))
  // The repository can allow a transport in its own settings, but not over this variable. A name that nobody can guess allows none.
  Object.assign(env, SILENT, { GIT_ALLOW_PROTOCOL: randomUUID(), GIT_NO_LAZY_FETCH: '1', GIT_TERMINAL_PROMPT: '0', GIT_OPTIONAL_LOCKS: '0' })
  let program
  // check-ignore is the one command here that rejects literal pathspecs. `patterns`: the paths are patterns, and stand in this file.
  // `inEnglish`: what Git says decides something, so it must not come in the language of the user.
  const ask = (args, input, { patterns = args[0] === 'check-ignore', inEnglish = false } = {}) => spawnSync(program, ['--no-pager', '--no-optional-locks', ...(patterns ? [] : ['--literal-pathspecs']), ...fixed, '-C', root, ...args],
    // Looking for a word in a long history takes a while.
    { cwd: here, env: inEnglish ? { ...env, LC_ALL: 'C' } : env, maxBuffer: Infinity, timeout: args[0] === 'log' ? 300000 : 60000, windowsHide: true, ...(input === undefined ? { stdio: ['ignore', 'pipe', 'pipe'] } : { input }) })
  // On Windows a program sometimes does not even start while the machine is busy. It ends with a number of the system then, and says nothing. Git only reads here, so ask it once more.
  const run = (args, input, how) => { const answer = ask(args, input, how); return answer.status > 255 ? ask(args, input, how) : answer }
  const isPartial = () => run(['config', '--get-regexp', '^(extensions\\.partialclone|remote\\..*\\.promisor)$']).status === 0
  // Status 1 is an ordinary "no". Anything else is a failure that must not look like one.
  const finish = (args, { status, signal, stdout, stderr, error }) => {
    if (status === 0 && !error) return stdout
    if (status === 1 && !error) return null
    // Every version of Git says it in other words.
    need(!(/not allowed|lazy fetch|promisor|bad file|missing|unable to read|not a valid object/i.test(stderr?.toString('utf8') ?? '') && isPartial()), PARTIAL)
    need(!/dubious ownership/.test(stderr?.toString('utf8') ?? ''), `this folder belongs to another user of this machine, so Git does not read it. If the user trusts it, they run in a terminal of their own: git config --global --add safe.directory "${root.replaceAll('\\', '/')}"`)
    need(false, `git ${args[0]} failed: ` + (stderr?.toString('utf8').trim().split('\n')[0] || error?.code || `it ended with ${signal ?? status} and said nothing`))
  }
  const raw = (...args) => finish(args, run(args))
  const attempt = (...args) => {
    try { return raw(...args) } catch (error) { if (error instanceof InputError) return null; throw error }
  }
  const text = (...args) => raw(...args)?.toString('utf8').replace(/\r?\n$/, '') ?? null

  const marked = findUp(root)
  if (!marked) return { root, git: false, head: null, branch: null, authors: () => [], remotes: () => [], origin: () => null, address: () => null, hasCommit: () => false, paths: () => [], holds: path => isThere(root, slashed(path)), privateNames: () => usable([root.split(/[\\/]/).at(-1)]) }
  program = findGit(root)
  need(program, 'git was not found on PATH, and this folder is a Git repository. Ask the user to install Git, or answer without the ledger')
  if (process.platform === 'win32') refuseShares(marked, program, env)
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
  // Many files of one version, read by two processes instead of two for each file. What the server alone holds is left to `blob`, which says so.
  const gather = (revision, paths) => {
    const wanted = [...new Set(paths)].filter(path => !cache.has(revision + ':' + path))
    if (wanted.length < 4) return
    const listed = new Map(raw('ls-tree', '-r', '-z', revision).toString('utf8').split('\0').flatMap(entry => { const [, mode, type, id, path] = /^(\d{6}) (\w+) ([0-9a-f]+)\t([\s\S]+)$/.exec(entry) ?? []; return path ? [[path, type === 'blob' && mode !== '120000' ? id : null]] : [] }))
    for (const path of wanted) if (!listed.get(path)) cache.set(revision + ':' + path, null)
    const there = wanted.filter(path => listed.get(path)), { status, stdout } = run(['cat-file', '--batch'], there.map(path => listed.get(path) + '\n').join(''))
    if (status !== 0) return
    let at = 0
    for (const path of there) {
      const end = stdout.indexOf(10, at), size = / blob (\d+)$/.exec(stdout.toString('latin1', at, end))?.[1]
      if (size) cache.set(revision + ':' + path, stdout.subarray(end + 1, end + 1 + Number(size)))
      at = end + 1 + (size ? Number(size) + 1 : 0)
    }
  }
  const commits = new Map()
  return {
    root,
    git: true,
    head: text('rev-parse', '--verify', '--quiet', 'HEAD'),
    branch: text('branch', '--show-current') || null,
    raw,
    // Git lists what it can and only warns about folders it could not open.
    list(...args) {
      const result = run(args, undefined, { inEnglish: true })
      return { names: finish(args, result).toString('utf8').split('\0').filter(Boolean), warnings: result.stderr.toString('utf8').split('\n').filter(line => /^(?:warning|error):/.test(line)) }
    },
    // How many files of the work area the index names. Their names were chosen by somebody else, so they stay out of every message.
    // An index that Git cannot read to its end gives a short list and no failure. That is no answer.
    tracksArea() {
      const args = ['ls-files', '-z', '--', ':(icase).agent', ':(icase)ag*~*'], result = run(args, undefined, { patterns: true, inEnglish: true }), names = finish(args, result).toString('utf8').split('\0'), [broken] = /^(?:error|fatal|BUG): .*/m.exec(result.stderr.toString('utf8')) ?? []
      need(!broken || !isPartial(), PARTIAL)
      need(!broken, `Git cannot read its list of files to the end, so nobody can tell whether it tracks files under .agent/.local/ (${broken?.slice(0, 200)}). Ask the user`)
      return names.filter(name => inArea.test(name)).length
    },
    attempt,
    text,
    blob,
    gather,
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
    hasCommit(name) { if (!commits.has(name)) commits.set(name, attempt('cat-file', '-e', name + '^{commit}') !== null); return commits.get(name) },
    // A file that is not committed yet belongs to the project as well.
    paths() { return present ??= this.list('ls-files', '-z', '-c', '-o', '--exclude-standard').names },
    // A path counts from any folder of the repository, so "Order/Shipping.cs" is found as well.
    holds(path) {
      const wanted = slashed(path)
      joined ??= '/' + this.paths().join('\n/')
      // A file that Git ignores is not in the list.
      return wanted.includes('/') && (joined.includes('/' + wanted + '\n') || joined.endsWith('/' + wanted) || joined.includes('/' + wanted + '/') || isThere(root, wanted))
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
    // The address of a server that is known to hold this commit too. A link to what was never pushed leads nowhere.
    address(commit) {
      if (!reached.has(commit)) {
        const refs = attempt('for-each-ref', '--format=%(refname)', '--contains', commit, 'refs/remotes')?.toString('utf8').split('\n').filter(Boolean) ?? []
        const places = (text('config', '--get-regexp', '^remote\\..*\\.url$') ?? '').split(/\r?\n/).flatMap(line => { const [, name, url] = /^remote\.(.+)\.url (.+)$/.exec(line) ?? []; return name && refs.some(ref => ref.startsWith(`refs/remotes/${name}/`)) ? [{ name, url }] : [] })
        reached.set(commit, !refs.length ? null : (places.find(place => place.name === 'origin') ?? places[0])?.url ?? this.origin())
      }
      return reached.get(commit)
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

// Without following a link out of the repository
function isThere(root, path) {
  try { return Boolean(locate(root, path)) } catch (error) { if (error instanceof InputError) return false; throw error }
}

function findUp(start) {
  for (let dir = start; ; dir = dirname(dir)) {
    if (lstatSync(join(dir, '.git'), { throwIfNoEntry: false })) return dir
    if (dirname(dir) === dir) return null
  }
}
