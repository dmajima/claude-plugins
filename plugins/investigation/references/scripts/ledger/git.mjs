// Ask git about a repository that may be hostile. No hooks, filters, fsmonitor, pager or network.
import { spawnSync } from 'node:child_process'
import { randomUUID } from 'node:crypto'
import { existsSync, realpathSync, statSync } from 'node:fs'
import { delimiter, dirname, isAbsolute, join, relative, resolve } from 'node:path'
import { fileURLToPath } from 'node:url'
import { decode, InputError, need, unify } from './files.mjs'

const here = dirname(fileURLToPath(import.meta.url))
const outside = (root, path) => {
  const inner = relative(root, path)
  return isAbsolute(inner) || inner.startsWith('..')
}

// Windows looks in the current directory before PATH. Resolve the program first and run it from here.
function findGit(root) {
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
  // A change must look the same on every machine, because the ledger points to its rows.
  'diff.algorithm=myers', 'diff.indentHeuristic=true', 'diff.interHunkContext=0', 'diff.suppressBlankEmpty=false', 'diff.noprefix=false', 'diff.mnemonicPrefix=false'].flatMap(item => ['-c', item])

export function openRepository(input) {
  need(statSync(resolve(input), { throwIfNoEntry: false })?.isDirectory(), 'root is not a folder: ' + input)
  const root = realpathSync.native(resolve(input))
  const env = Object.fromEntries(Object.entries(process.env).filter(([key]) => !/^GIT_/i.test(key)))
  // The repository can allow a transport in its own settings, but not over this variable. A name that nobody can guess allows none.
  Object.assign(env, { GIT_ALLOW_PROTOCOL: randomUUID(), GIT_NO_LAZY_FETCH: '1', GIT_TERMINAL_PROMPT: '0', GIT_OPTIONAL_LOCKS: '0' })
  let program
  // check-ignore is the one command here that rejects literal pathspecs.
  const run = args => spawnSync(program, ['--no-pager', '--no-optional-locks', ...(args[0] === 'check-ignore' ? [] : ['--literal-pathspecs']), ...fixed, '-C', root, ...args],
    { cwd: here, env, maxBuffer: Infinity, timeout: 60000, windowsHide: true, stdio: ['ignore', 'pipe', 'pipe'] })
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
  if (!marked) return { root, git: false, head: null, branch: null, authors: () => [], hasCommit: () => false, paths: () => [], holds: path => !path.includes('..') && existsSync(join(root, slashed(path))), privateNames: () => usable([root.split(/[\\/]/).at(-1)]) }
  program = findGit(root)
  need(program, 'git was not found on PATH')
  const top = text('rev-parse', '--show-toplevel')
  need(realpathSync.native(top) === root, 'root must be the top of the Git worktree: ' + top)

  const cache = new Map()
  let present, joined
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
    commitOf(name) {
      need(typeof name === 'string' && /^[\w][\w./@^~+-]{0,199}$/.test(name), 'invalid revision name')
      const id = text('rev-parse', '--verify', '--quiet', '--end-of-options', name + '^{commit}')
      need(id, 'unknown revision: ' + name)
      return id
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
      return wanted.includes('/') && (joined.includes('/' + wanted + '\n') || joined.endsWith('/' + wanted) || joined.includes('/' + wanted + '/'))
    },
    // The folder, private hosts and repository owners.
    privateNames() {
      const names = new Set([root.split(/[\\/]/).at(-1)])
      for (const line of (text('config', '--get-regexp', '^remote\\..*\\.url$') ?? '').split('\n')) {
        const url = line.split(' ').slice(1).join(' ')
        const match = /^(?:[a-z+]+:\/\/)?(?:[^@/]+@)?([^/:]+)[/:](.+?)(?:\.git)?\/?$/i.exec(url)
        if (!match) continue
        if (!/^(?:www\.|ssh\.)?(?:github\.com|gitlab\.com|bitbucket\.org|dev\.azure\.com|codeberg\.org)$/i.test(match[1])) names.add(match[1])
        for (const part of match[2].split('/')) names.add(part)
      }
      return usable(names)
    },
    // People who appear in the history. Names of one letter say nothing.
    authors() {
      return this.head ? [...new Set(text('log', '-2000', '--format=%an').split('\n').map(name => name.trim()))].filter(name => name.length >= 2) : []
    }
  }
}

function findUp(start) {
  for (let dir = start; ; dir = dirname(dir)) {
    if (existsSync(join(dir, '.git'))) return dir
    if (dirname(dir) === dir) return null
  }
}
