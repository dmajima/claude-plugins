// PR 用の作業ツリー。1 つのレビューの作業だけが使い、所有の記録は、PR の内容の外（隣の JSON）に置く。
import { execFileSync } from 'node:child_process'
import { createHash } from 'node:crypto'
import { lstatSync, mkdirSync, readFileSync, readdirSync, realpathSync, rmdirSync, unlinkSync, writeFileSync } from 'node:fs'
import { dirname, join, resolve } from 'node:path'
import { fileURLToPath } from 'node:url'
import { openProject } from '../_shared/work/repository.mjs'
import { readProgress } from '../progress-anchor.mjs'

// GIT_ で始まる変数は、別の作業ツリーや索引を指せるので外す。PR のブランチの取得に要る、利用者の接続と設定ファイルの指定だけを残す。
const connection = /^GIT_(?:SSH|SSL|ASKPASS|TERMINAL_PROMPT|ALLOW_PROTOCOL|PROXY|HTTP|CONFIG_(?:GLOBAL|SYSTEM|NOSYSTEM)$)/i
const environment = Object.fromEntries(Object.entries(process.env).filter(([name]) => !/^GIT_/i.test(name) || connection.test(name)))
// 開いたリポジトリに置かれた git.exe を動かさないよう、作業ディレクトリはこのファイルの場所にし、対象は -C で渡す。
const here = dirname(fileURLToPath(import.meta.url))
const timeLimit = 10 * 60 * 1000
const git = (directory, ...args) => execFileSync('git',
  ['--no-optional-locks', '-C', directory, '-c', 'core.hooksPath=/dev/null', '-c', 'core.fsmonitor=false', ...args],
  { cwd: here, env: environment, encoding: 'utf8', windowsHide: true, timeout: timeLimit, stdio: ['ignore', 'pipe', 'pipe'] }).trim()

function check(ok, reason = 'Unexpected path or review state') {
  if (!ok) throw Error(reason)
}

function checked(path, type = 'directory') {
  const st = lstatSync(path, { throwIfNoEntry: false })
  if (!st) return false
  check(!st.isSymbolicLink() && realpathSync.native(path) === path &&
    (type === 'file' ? st.isFile() && st.nlink === 1 : st.isDirectory()))
  return true
}

const hash = value => createHash('sha256').update(value).digest('hex')
const validBranch = name => /^[a-z0-9][a-z0-9._/-]*$/i.test(name) && !name.includes('..')

function run() {
  const [action, rootArg, target, remote = 'origin', ...extra] = process.argv.slice(2)
  const id = process.env.REVIEW_TASK_ID
  check(/^\d{8}_(?!00)\d{2}_[\p{L}\p{N}][\p{L}\p{N}._-]{0,79}$/u.test(id) && !id.endsWith('.'), 'Set REVIEW_TASK_ID')
  check(!extra.length && rootArg && ['setup', 'teardown', 'list', 'preview'].includes(action))
  const reading = action === 'list' || action === 'preview'
  if (reading) check(target === undefined, 'Specify only the task root for list or preview')
  function show(rows) {
    if (action === 'preview') console.log(JSON.stringify({ rows, sha256: hash(rows), ignored: project.ignored() }))
    else if (rows) console.log(rows)
  }
  // 除外の設定に入っていないだけなら止めない。標準出力の形を変えないよう、標準エラー出力で知らせる。尋ねるのは、呼び出した手順の側。
  function tell() {
    if (!project.ignored()) console.error('ignored: false（.agent/.local/ が Git の除外の設定に入っていない。尋ねるかは、作業 ID と進捗の手順の 3 節に従う）')
  }
  if (action === 'setup') check(target && validBranch(target) && /^[a-z0-9][a-z0-9._-]*$/i.test(remote))
  if (action === 'teardown') check(remote === '--apply' && target &&
    (target === '--all' || validBranch(target)), 'Specify a branch or --all and --apply')
  const root = resolve(rootArg)
  // ルートであること、経路のリンク、入れ子のリポジトリ、追跡済みのファイル。条件は、作業 ID の手順と同じ。
  const project = openProject(root, 'work')
  check(checked(root))
  let base = root
  for (const part of ['.agent', '.local', 'work', id]) {
    base = join(base, part)
    check(checked(base))
  }
  const file = join(base, 'progress.md')
  check(checked(file, 'file'))
  const branch = git(root, 'branch', '--show-current')
  readProgress(readFileSync(file), base, branch, (...args) => git(root, ...args))
  for (const part of ['workspace', 'deep-code-review', '_worktree']) {
    base = join(base, part)
    if (!checked(base)) {
      if (reading) return show('')
      check(action === 'setup')
      mkdirSync(base)
    }
  }
  const lock = join(base, '.review-lock')
  mkdirSync(lock)
  try {
    const key = name => 'pr-' + hash(name).slice(0, 20)
    const metaFile = slug => join(base, slug + '.json')
    const verify = slug => {
      check(/^pr-[a-f0-9]{20}$/.test(slug))
      const path = join(base, slug)
      check(checked(path) && checked(join(path, '.git'), 'file') && checked(metaFile(slug), 'file'))
      const item = JSON.parse(readFileSync(metaFile(slug), 'utf8'))
      check(validBranch(item.branch) && slug === key(item.branch) && item.task === id)
      const common = cwd => realpathSync.native(git(cwd, 'rev-parse', '--path-format=absolute', '--git-common-dir'))
      check(common(root) === common(path) && realpathSync.native(git(path, 'rev-parse', '--show-toplevel')) === path)
      check(!git(path, 'branch', '--show-current') && git(path, 'rev-parse', 'HEAD') === item.head,
        'Review checkout has changed')
      return { ...item, path, slug }
    }
    const clean = path => check(!git(path, 'status', '--porcelain', '--untracked-files=all', '--ignored'),
      'Preserving a worktree with local changes, ignored files or untracked files')
    if (action === 'setup') {
      git(root, 'check-ref-format', '--branch', target)
      check(git(root, 'remote').split(/\r?\n/).includes(remote))
      const slug = key(target)
      const path = join(base, slug)
      const existing = checked(path) ? verify(slug) : null
      if (existing) {
        check(existing.branch === target && existing.remote === remote)
        clean(path)
      } else check(!checked(metaFile(slug), 'file'))
      const ref = 'refs/heads/' + target
      const head = git(root, 'ls-remote', '--exit-code', '--refs', remote, ref).split('\t')[0]
      check(/^[0-9a-f]{40,64}$/.test(head) && head === process.env.REVIEW_HEAD, 'PR head mismatch')
      git(root, 'fetch', '--no-write-fetch-head', '--no-tags', '--no-recurse-submodules', remote, ref)
      git(root, 'cat-file', '-e', head + '^{commit}')
      if (existing) git(path, 'checkout', '--detach', head)
      else git(root, 'worktree', 'add', '--detach', path, head)
      const record = { branch: target, head, remote, task: id, timestamp: new Date().toISOString() }
      writeFileSync(metaFile(slug), JSON.stringify(record), { flag: existing ? 'w' : 'wx' })
      console.log(verify(slug).path)
      return tell()
    }
    const entries = readdirSync(base).filter(name => /^pr-[a-f0-9]{20}$/.test(name))
      .map(verify).sort((a, b) => a.timestamp.localeCompare(b.timestamp))
    const listing = entries.map(e => [e.branch, e.timestamp, e.path, e.head].join('\t')).join('\n')
    if (reading) return show(listing)
    check(listing && process.env.REVIEW_LIST_SHA === hash(listing), 'Review list changed or not confirmed')
    const chosen = entries.filter(e => target === '--all' || e.branch === target)
    check(chosen.length)
    for (const item of chosen) clean(item.path)
    for (const item of chosen) {
      verify(item.slug)
      clean(item.path)
      git(root, 'worktree', 'remove', item.path)
      unlinkSync(metaFile(item.slug))
      console.log('Removed:', item.branch)
    }
    tell()
  } finally {
    rmdirSync(lock)
  }
}

// 共有の検査が止めたときは、理由コードを付ける。作業 ID と進捗の手順の 5 節で引ける。
try { run() } catch (e) {
  console.error(e.reason ? `${e.reason}: ${e.message}` : e.code || e.status ? 'Cannot verify or change the requested review worktree' : e.message)
  process.exitCode = 1
}
