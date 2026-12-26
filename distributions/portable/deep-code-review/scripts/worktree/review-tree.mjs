// PR 用の作業ツリー。1 つのレビューの作業だけが使い、所有の記録は、PR の内容の外（隣の JSON）に置く。
import { execFileSync } from 'node:child_process'
import { lstatSync, mkdirSync, readFileSync, readdirSync, realpathSync, rmSync, rmdirSync, unlinkSync } from 'node:fs'
import { dirname, join, resolve } from 'node:path'
import { fileURLToPath } from 'node:url'
import { openProject } from '../_shared/work/repository.mjs'
import { digest } from '../_shared/work/storage.mjs'
import { readProgress } from '../progress-anchor.mjs'

// GIT_ で始まる変数は、別の作業ツリーや索引を指せるので外す。PR のブランチの取得と取り出しに要る、利用者の接続・LFS・設定の指定だけを残す。
// 設定の組（GIT_CONFIG_COUNT）には、所有者の違うリポジトリを使うための指定（safe.directory）も入る。下の -c は、どの設定よりも優先される。
const given = /^GIT_(?:SSH|SSL|ASKPASS|TERMINAL_PROMPT|ALLOW_PROTOCOL|PROXY|HTTP|LFS_|CONFIG_(?:GLOBAL|SYSTEM|NOSYSTEM|COUNT|KEY_\d+|VALUE_\d+)$)/i
const environment = Object.fromEntries(Object.entries(process.env).filter(([name]) => !/^GIT_/i.test(name) || given.test(name)))
// 開いたリポジトリに置かれた git.exe を動かさないよう、作業ディレクトリはこのファイルの場所にし、対象は -C で渡す。
const here = dirname(fileURLToPath(import.meta.url))
// フックを止めるために渡す、何も置けない場所（通常のファイルの下）。/dev/null では、Windows の git-lfs が相対パスと読み、取り出した
// 作業ツリーの中に自分のフックを書く。
const nowhere = join(fileURLToPath(import.meta.url), 'none')
const timeLimit = 10 * 60 * 1000
function git(directory, ...args) {
  try {
    return execFileSync('git',
      ['--no-optional-locks', '-C', directory, '-c', `core.hooksPath=${nowhere}`, '-c', 'core.fsmonitor=false', ...args],
      { cwd: here, env: environment, encoding: 'utf8', windowsHide: true, timeout: timeLimit, stdio: ['ignore', 'pipe', 'pipe'] }).trim()
  } catch (error) {
    if (error.code !== 'ETIMEDOUT') throw error
    throw Error(`時間切れ: git ${args[0]} が ${timeLimit / 60_000} 分で終わらなかった`)
  }
}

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

const validBranch = name => /^[a-z0-9][a-z0-9._/-]*$/i.test(name) && !name.includes('..')

function run() {
  const [action, rootArg, target, remote = 'origin', ...extra] = process.argv.slice(2)
  const id = process.env.REVIEW_TASK_ID
  check(/^\d{8}_(?!00)\d{2}_[\p{L}\p{N}][\p{L}\p{N}._-]{0,79}$/u.test(id) && !id.endsWith('.'), 'Set REVIEW_TASK_ID')
  check(!extra.length && rootArg && ['setup', 'teardown', 'list', 'preview'].includes(action))
  const reading = action === 'list' || action === 'preview'
  if (reading) check(target === undefined, 'Specify only the task root for list or preview')
  // 作業領域の一部だけ除外を取り消した案件があるので、この作業のフォルダと、その中に書くものの両方を尋ねる。
  const ignored = () => project.ignored(`.agent/.local/work/${id}/`, `.agent/.local/work/${id}/workspace/x`)
  function show(rows) {
    if (action === 'preview') console.log(JSON.stringify({ rows, sha256: digest(rows), ignored: ignored() }))
    else if (rows) console.log(rows)
  }
  // 除外の設定に入っていないだけなら止めない。標準出力の形を変えないよう、標準エラー出力で知らせる。尋ねるのは、呼び出した手順の側。
  function tell() {
    if (!ignored()) console.error('ignored: false（.agent/.local/ が Git の除外の設定に入っていない。尋ねるかは、作業 ID と進捗の手順の 3 節に従う）')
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
    const key = name => 'pr-' + digest(name).slice(0, 20)
    const metaFile = slug => join(base, slug + '.json')
    // 隣の JSON の記録。unfinished は、作りかけか消しかけの印。その中身は使えず、続きから消してよい。
    // 書けなかったときに前の記録を失わないよう、共有の部品で置き換える。
    function save({ branch, head, remote, task, timestamp }, unfinished) {
      const file = `.agent/.local/work/${id}/workspace/deep-code-review/_worktree/${key(branch)}.json`
      const data = JSON.stringify({ branch, head, remote, task, timestamp, ...(unfinished && { unfinished }) })
      check(project.files.replace(file, digest(project.files.read(file)), data))
    }
    const recorded = slug => {
      check(/^pr-[a-f0-9]{20}$/.test(slug))
      if (!checked(metaFile(slug), 'file')) return null
      const item = JSON.parse(readFileSync(metaFile(slug), 'utf8'))
      check(validBranch(item.branch) && slug === key(item.branch) && item.task === id)
      return { ...item, path: join(base, slug), slug }
    }
    const verify = slug => {
      const item = recorded(slug), path = join(base, slug)
      check(item && checked(path))
      if (item.unfinished) return item
      check(checked(join(path, '.git'), 'file'))
      const common = cwd => realpathSync.native(git(cwd, 'rev-parse', '--path-format=absolute', '--git-common-dir'))
      check(common(root) === common(path) && realpathSync.native(git(path, 'rev-parse', '--show-toplevel')) === path)
      check(!git(path, 'branch', '--show-current') && git(path, 'rev-parse', 'HEAD') === item.head,
        'Review checkout has changed')
      return item
    }
    const clean = path => check(!git(path, 'status', '--porcelain', '--untracked-files=all', '--ignored'),
      'Preserving a worktree with local changes, ignored files or untracked files')
    // 記録の無い、空のフォルダ。取り出しに失敗したときに、まだ掴まれていて消せなかった跡なので、無いものとして扱う。
    const vacant = slug => !checked(metaFile(slug), 'file') && checked(join(base, slug)) && !readdirSync(join(base, slug)).length
    // 印の付いた作業ツリーを消し、消しきれたら記録も消す。フォルダを手で消した後でも、登録だけは残っていることがある。
    function discard(slug) {
      const path = join(base, slug)
      for (const step of [() => git(root, 'worktree', 'remove', '--force', '--force', path), () => rmSync(path, { recursive: true, force: true })]) {
        try { step() } catch { /* 登録が無いか、まだ使われている */ }
      }
      if (checked(path) && readdirSync(path).length) return false
      rmSync(metaFile(slug), { force: true })
      return true
    }
    const stuck = path => `消せないもの（ほかのアプリが使っているファイルや、書き込めないフォルダ）があり、途中の状態で残っている。中身を使わず、原因を除いてからもう一度動かす: ${path}`
    function removed(item) {
      verify(item.slug)
      clean(item.path)
      try { git(root, 'worktree', 'remove', item.path) } catch (error) {
        // 128 は、変更などのために断った印で、何も消えていない。ほかは、使われているファイルなどのために、途中まで消して止まった。
        if (error.status === 128) throw error
        save(item, true)
        return discard(item.slug)
      }
      unlinkSync(metaFile(item.slug))
      return true
    }
    if (action === 'setup') {
      git(root, 'check-ref-format', '--branch', target)
      check(git(root, 'remote').split(/\r?\n/).includes(remote))
      const slug = key(target)
      const path = join(base, slug)
      const left = recorded(slug), there = checked(path)
      if (left && (left.unfinished || !there)) check(discard(slug), stuck(path))
      const existing = checked(path) && !vacant(slug) ? verify(slug) : null
      if (existing) {
        check(existing.branch === target && existing.remote === remote)
        clean(path)
      } else check(!checked(metaFile(slug), 'file'))
      const ref = 'refs/heads/' + target
      const head = git(root, 'ls-remote', '--exit-code', '--refs', remote, ref).split('\t')[0]
      check(/^[0-9a-f]{40,64}$/.test(head) && head === process.env.REVIEW_HEAD, 'PR head mismatch')
      git(root, 'fetch', '--no-write-fetch-head', '--no-tags', '--no-recurse-submodules', remote, ref)
      git(root, 'cat-file', '-e', head + '^{commit}')
      // 取得の間に置かれたファイルを失わないよう、取り出す直前にもう一度確かめる。
      if (existing) clean(path)
      // 直前まで無かったか、変更が無いことを確かめたばかりの場所なので、ここからは消してよい。印は、始める前に付ける。
      const record = { branch: target, head, remote, task: id, timestamp: new Date().toISOString() }
      save(record, true)
      try {
        // 時間切れで止まるのは、直に起こした git だけ。登録と取り出しを 1 回で起こすと、孫の git が、片付けた後も書き続ける。
        if (!existing) git(root, 'worktree', 'add', '--detach', '--no-checkout', path, head)
        // checkout は、書けなかったファイルがあっても、成功として終わる。reset も、消せなかったファイルは警告で済ませる。始める前は何も
        // 無かったので、追跡していないものと、コミットの合わないサブモジュールがあれば、前の中身が残っている。
        git(path, 'reset', '--hard', '--quiet', '--no-recurse-submodules', head)
        if (existing) check(!/^(?:[?!]|1 \S+ S)/m.test(git(path, 'status', '--porcelain=v2', '--untracked-files=all', '--ignored', '--ignore-submodules=none')),
          '更新の前の中身が残った')
      } catch (error) {
        if (!discard(slug)) error.note = stuck(path)
        else if (existing) error.note = '更新の途中で止まったので、前の作業ツリーも片付けた。次の setup は、新しく作る'
        throw error
      }
      save(record)
      console.log(verify(slug).path)
      return tell()
    }
    const entries = readdirSync(base).filter(name => /^pr-[a-f0-9]{20}$/.test(name) && !vacant(name))
      .map(verify).sort((a, b) => a.timestamp.localeCompare(b.timestamp))
    const listing = entries.map(e => [e.branch, e.timestamp, e.path, e.head].join('\t')).join('\n')
    if (reading) for (const item of entries) if (item.unfinished) console.error(`途中の状態の作業ツリー。中身を使わず、setup でやり直すか、整理で消す: ${item.path}`)
    if (reading) return show(listing)
    check(listing && process.env.REVIEW_LIST_SHA === digest(listing), 'Review list changed or not confirmed')
    const chosen = entries.filter(e => target === '--all' || e.branch === target)
    check(chosen.length)
    for (const item of chosen) if (!item.unfinished) clean(item.path)
    for (const item of chosen) {
      check(item.unfinished ? discard(item.slug) : removed(item), stuck(item.path))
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
  if (e.note) console.error(e.note)
  process.exitCode = 1
}
