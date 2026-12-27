// PR 用の作業ツリー。1 つのレビューの作業だけが使い、所有の記録は、PR の内容の外（隣の JSON）に置く。
import { execFileSync } from 'node:child_process'
import { randomUUID } from 'node:crypto'
import { existsSync, lstatSync, mkdirSync, readFileSync, readdirSync, realpathSync, renameSync, rmSync, rmdirSync } from 'node:fs'
import { dirname, join, relative, resolve } from 'node:path'
import { fileURLToPath } from 'node:url'
import { toJson } from '../_shared/work/report.mjs'
import { openProject } from '../_shared/work/repository.mjs'
import { digest } from '../_shared/work/storage.mjs'
import { readProgress } from '../progress-anchor.mjs'
import { erase, measure, strangers, survey } from './tree-contents.mjs'

// GIT_ で始まる変数は、別の作業ツリーや索引を指せるので外す。PR のブランチの取得と取り出しに要る、利用者の接続・LFS・設定の指定だけを残す。
// 設定の組（GIT_CONFIG_COUNT）には、所有者の違うリポジトリを使うための指定（safe.directory）も入る。下の -c は、どの設定よりも優先される。
const given = /^GIT_(?:SSH|SSL|ASKPASS|TERMINAL_PROMPT|ALLOW_PROTOCOL|PROXY|HTTP|LFS_|CONFIG_(?:GLOBAL|SYSTEM|NOSYSTEM|COUNT|KEY_\d+|VALUE_\d+)$)/i
const environment = Object.fromEntries(Object.entries(process.env).filter(([name]) => !/^GIT_/i.test(name) || given.test(name)))
// 片付けで、ファイルを並べて調べるため。git とフィルターには渡さない。
process.env.UV_THREADPOOL_SIZE ??= '16'
// 開いたリポジトリに置かれた git.exe を動かさないよう、作業ディレクトリはこのファイルの場所にし、対象は -C で渡す。
const here = dirname(fileURLToPath(import.meta.url))
// フックを止めるために渡す、何も置けない場所（通常のファイルの下）。/dev/null では、Windows の git-lfs が相対パスと読み、取り出した
// 作業ツリーの中に自分のフックを書く。
const nowhere = join(fileURLToPath(import.meta.url), 'none')
const timeLimit = 10 * 60 * 1000
function ask(directory, args, more, encoding = 'utf8') {
  try {
    return execFileSync('git',
      ['--no-optional-locks', '-C', directory, '-c', `core.hooksPath=${nowhere}`, '-c', 'core.fsmonitor=false', '-c', 'core.ignoreStat=false', ...args],
      { cwd: here, env: { ...environment, ...more }, encoding, windowsHide: true, timeout: timeLimit, maxBuffer: 1 << 30, stdio: ['ignore', 'pipe', 'pipe'] })
  } catch (error) {
    if (error.code !== 'ETIMEDOUT') throw error
    throw Error(`時間切れ: git ${args[0]} が ${timeLimit / 60_000} 分で終わらなかった`)
  }
}
const git = (directory, ...args) => ask(directory, args).trim()
// -z を付けて尋ねた答えの並び。
const items = (...given) => ask(...given).split('\0').filter(Boolean)

function check(ok, reason = 'Unexpected path or review state') {
  if (!ok) throw Error(reason)
}

// 失敗したら otherwise とする。
function attempt(action, otherwise) {
  try { return action() } catch { return otherwise }
}

function checked(path, type = 'directory') {
  const st = lstatSync(path, { throwIfNoEntry: false })
  if (!st) return false
  check(!st.isSymbolicLink() && realpathSync.native(path) === path &&
    (type === 'file' ? st.isFile() && st.nlink === 1 : st.isDirectory()))
  return true
}

const commit = /^[0-9a-f]{40,64}$/
const validBranch = name => /^[a-z0-9][a-z0-9._/-]*$/i.test(name) && !name.includes('..')

async function run() {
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
  // Windows では、だれかの作業ディレクトリになっているフォルダを消せない。作業ツリーの中から動かされても、自分は掴まないようにする。
  process.chdir(here)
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
    const common = directory => realpathSync.native(git(directory, 'rev-parse', '--path-format=absolute', '--git-common-dir'))
    const repository = common(root)
    // 隣の JSON の記録。unfinished は、作りかけか消しかけの印。head のほかに、中身が残っているかもしれない版を並べる。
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
      check(validBranch(item.branch) && slug === key(item.branch) && item.task === id && commit.test(item.head))
      return { ...item, path: join(base, slug), slug }
    }
    const verify = slug => {
      const item = recorded(slug), path = join(base, slug)
      check(item && checked(path))
      if (item.unfinished) return item
      check(checked(join(path, '.git'), 'file'))
      check(repository === common(path) && realpathSync.native(git(path, 'rev-parse', '--show-toplevel')) === path)
      check(!git(path, 'branch', '--show-current') && git(path, 'rev-parse', 'HEAD') === item.head,
        'Review checkout has changed')
      return item
    }
    // 索引にあるものの、名前と種類。assume-unchanged と skip-worktree の印が付いたものは、変更が git の状態に出ないので、入れない。
    const indexed = (path, options = [], more) => new Map(items(path, [...options, 'ls-files', '-v', '-s', '-z'], more)
      .map(line => /^H (\d+) \S+ 0\t([^]+)$/.exec(line)).filter(Boolean).map(([, kind, name]) => [name, kind]))
    // そのうち、作業ツリーの中身も同じもの。
    function unchanged(path, options = [], more, ...version) {
      const changed = new Set(items(path, [...options, 'diff', '--name-only', '-z', '--ignore-submodules=none', ...version], more))
      return [...indexed(path, options, more)].filter(([name]) => !changed.has(name))
    }
    const some = names => toJson(names.slice(0, 5)) + (names.length > 5 ? ` ほか ${names.length - 5} 件` : '')
    // 変更があれば止まる。git の状態に出ないもの（ジャンクション、空のサブモジュールの場所に置かれたファイルなど）も数える。
    function clean(path) {
      const none = names => check(!names.length, `Preserving a worktree with local changes, ignored files or untracked files（${some(names)}）: ${path}`)
      none(items(path, ['status', '--porcelain', '-z', '--no-renames', '--untracked-files=all', '--ignored', '--ignore-submodules=none']).map(line => line.slice(3)))
      const found = survey(path, false), known = indexed(path)
      none([...strangers(found, known), ...found.repositories.filter(name => known.get(name) !== '160000')])
      return found
    }
    // 記録の無い、空のフォルダは、無いものとして扱う。
    const vacant = slug => !checked(metaFile(slug), 'file') && checked(join(base, slug)) && !readdirSync(join(base, slug)).length
    const versions = item => [item.head, ...[item.unfinished].flat()].filter(value => commit.test(value))
    // PR の版のどれかと、名前も中身も同じもの。使い捨ての索引と見比べるので、登録や索引が壊れていても分かる。
    function published(item) {
      const index = join(base, `${randomUUID()}.index`), more = { GIT_INDEX_FILE: index }
      const options = [`--git-dir=${repository}`, `--work-tree=${item.path}`, '-c', 'core.sparseCheckout=false', '-c', 'core.splitIndex=false']
      const same = version => {
        ask(item.path, [...options, 'read-tree', version], more)
        return unchanged(item.path, options, more)
      }
      // 使われていて読めないか、この OS では使えない名前のある版には、同じものは無いとする。
      try { return versions(item).flatMap(version => attempt(() => same(version), [])) } finally { rmSync(index, { force: true }) }
    }
    // .git/worktrees の中の、この場所の登録。フォルダを手で消した後でも分かる。
    function registration(path) {
      const home = join(repository, 'worktrees')
      return existsSync(home) ? readdirSync(home).map(name => join(home, name)).find(place => {
        const file = join(place, 'gitdir')
        return existsSync(file) && resolve(place, readFileSync(file, 'utf8').trim()) === join(path, '.git')
      }) : undefined
    }
    // 登録の中の、消してはいけないもの。鍵と、取り出したサブモジュールのリポジトリ。
    const sealed = place => ['locked', 'modules'].map(name => join(place, name)).filter(path => existsSync(path))
    // 同じく、作業ツリーの中でしたコミットと、git add したもの。
    function staged(place, item) {
      const inside = (...args) => git(root, `--git-dir=${place}`, ...args), known = versions(item)
      return [!known.includes(inside('rev-parse', 'HEAD')) && 'HEAD',
        !known.some(version => !inside('diff', '--cached', '--name-only', '--diff-filter=d', '--ignore-submodules=none', version)) && 'index']
        .filter(Boolean).map(name => join(place, name))
    }
    // 途中で止められた取り出しが、書きかけで残したファイル。PR の版の先頭と同じなら、失うものは無い。
    const torn = (item, name) => versions(item).some(version => attempt(() => {
      const file = join(item.path, name), info = lstatSync(file)
      const whole = info.isFile() && ask(item.path, [`--git-dir=${repository}`, `--work-tree=${item.path}`, 'cat-file', '--filters', `${version}:${name}`], {}, 'buffer')
      return whole && info.size < whole.length && readFileSync(file).equals(whole.subarray(0, info.size))
    }, false))
    // 消してよいと確かめられないものの名前。読めなければ、確かめられないとする。
    function doubts(item, place, found) {
      const kept = place ? [...sealed(place), ...attempt(() => staged(place, item), [place])] : []
      const known = found && attempt(() => item.unfinished ? published(item) : unchanged(item.path, [], {}, 'HEAD'), [])
      const odd = found ? strangers(found, new Map(known)) : []
      // 1 件ごとに git を起こすので、書きかけでないものが見つかったら、そこでやめる。
      const cut = item.unfinished && odd.every(name => torn(item, name))
      return [...kept.map(path => relative(root, path).replaceAll('\\', '/')), ...(cut ? [] : odd), ...(found ? found.repositories : [])]
    }
    // 消さずに、隣の空いている名前へ移し、その場所を返す。使われているか、鍵が掛かっているか、サブモジュールを取り出してあれば、移せない。
    function setAside(path, place) {
      const there = path => lstatSync(path, { throwIfNoEntry: false })
      let to
      for (let n = 1; there(to = `${path}.${n}`); n++);
      // 登録ごと移すので、移した先でも、git で変更を見られる。登録の無い .git は、次に作る登録と取り違えるので、移さない。
      if (place) attempt(() => git(root, 'worktree', 'move', path, to))
      else if (!there(join(path, '.git'))) attempt(() => renameSync(path, to))
      return !there(path) && there(to) && to
    }
    // 作業ツリーを片付ける。消すのは、PR の版と同じだと確かめたファイルだけ。確かめられないものが 1 つでもあれば、何も消さない。
    // 中にあるものを調べてから中身を確かめ、調べたときのままのものを消すので、その間に変えられたものは残る。
    // vacate は、場所を空けるだけでよいとき（作り直し）。確かめられなければ隣へ移し、使われている空のフォルダは残す。
    async function retire(item, vacate) {
      const { path, slug } = item, place = registration(path), found = checked(path) && await measure(survey(path, false))
      const forget = () => rmSync(metaFile(slug), { force: true }), odd = doubts(item, place, found)
      if (odd.length) {
        const reason = `PR の版と同じだと確かめられないもの（${some(odd)}）があるので、消さずに`
        const to = vacate && found && setAside(path, place)
        check(to, `${reason}残した。使っているアプリや端末を閉じて、もう一度動かす。それでも残るときは、要るものを移してから、手で消す: ${path}`)
        forget()
        return `${reason}隣へ移した。要るものを取り出したら、消してよい: ${to}`
      }
      save(item, item.unfinished ?? [])
      if (found) await erase(found)
      if (checked(path)) return check(vacate && !readdirSync(path).length, `消せないもの（ほかのアプリが使っているファイルや、書き込めないフォルダ）があり、途中の状態で残っている。中身を使わず、原因を除いてからもう一度動かす: ${path}`)
      // フォルダが残っているうちに使うと、Windows では、中のジャンクションの先まで消える。
      if (place) git(root, 'worktree', 'remove', path)
      forget()
    }
    if (action === 'setup') {
      git(root, 'check-ref-format', '--branch', target)
      check(git(root, 'remote').split(/\r?\n/).includes(remote))
      const slug = key(target), path = join(base, slug), left = recorded(slug)
      // 途中の状態の続きと、フォルダを手で消した跡。
      if (left && (left.unfinished || !checked(path))) {
        const moved = await retire(left, true)
        if (moved) console.error(moved)
      }
      const existing = left && !left.unfinished && checked(path) ? verify(slug) : null
      if (existing) {
        check(existing.branch === target && existing.remote === remote)
        clean(path)
      } else {
        check(!checked(path) || !readdirSync(path).length)
        const size = Buffer.byteLength(path)
        check(process.platform !== 'win32' || size <= 215, `作業ツリーのパスが長すぎて、Windows の git では作れない（${size} バイト。上限は 215）。短い作業内容の作業 ID にするか、リポジトリを浅い場所に置く: ${path}`)
      }
      const ref = 'refs/heads/' + target
      const head = git(root, 'ls-remote', '--exit-code', '--refs', remote, ref).split('\t')[0]
      check(commit.test(head) && head === process.env.REVIEW_HEAD, 'PR head mismatch')
      git(root, 'fetch', '--no-write-fetch-head', '--no-tags', '--no-recurse-submodules', remote, ref)
      git(root, 'cat-file', '-e', head + '^{commit}')
      if (existing) {
        // 取得の間に置かれたファイルを失わないよう、取り出す直前にもう一度確かめる。
        const modules = clean(path).repositories.map(name => `:(literal)${name}`)
        check(!modules.length || !git(path, 'diff-tree', '-r', '--name-only', '--ignore-submodules=none', existing.head, head, '--', ...modules),
          `取り出してあるサブモジュールを PR が変えるので、更新を始めずに残した。要るものを移してから、手で消す: ${path}`)
        // 時刻だけが変わったファイルで、次の reset が止まらないように。
        git(path, 'update-index', '-q', '--refresh')
      } else {
        // 記録があれば、片付けのときに確かめてある。
        check(left || !registration(path), `記録の無い登録が残っている。要るもの（中でしたコミットなど）が無いことを確かめ、git worktree remove で外してから、もう一度動かす: ${path}`)
      }
      // 印は、始める前に付ける。途中で止められても、次に続きから片付けられる。
      const record = { branch: target, head, remote, task: id, timestamp: new Date().toISOString() }
      save(record, existing ? [existing.head] : [])
      try {
        if (existing) {
          // --keep は、確かめた後に利用者が変えたものを上書きせずに止まる。checkout は、書けなかったファイルがあっても、成功として終わる。
          git(path, 'reset', '--keep', '--quiet', '--no-recurse-submodules', head)
          // 消せなかったファイルは、警告だけで済む。
          const before = new Set(items(path, ['ls-tree', '-r', '-z', '--name-only', existing.head]))
          check(!strangers(survey(path, false), indexed(path)).some(name => before.has(name)), '更新の前の中身が残った')
        } else {
          // 時間切れで止まるのは、直に起こした git だけ。登録と取り出しを 1 回で起こすと、孫の git が、片付けた後も書き続ける。
          // --force は、使われていて消せなかった空のフォルダに、前の登録が残っているときのため。
          git(root, 'worktree', 'add', '--force', '--detach', '--no-checkout', path, head)
          git(path, 'reset', '--hard', '--quiet', '--no-recurse-submodules', head)
        }
      } catch (error) {
        try {
          error.note = await retire(recorded(slug), true) ?? (existing && '更新の途中で止まったので、前の作業ツリーも片付けた。次の setup は、新しく作る')
        } catch (kept) { error.note = kept.message }
        throw error
      }
      save(record)
      console.log(verify(slug).path)
      return tell()
    }
    const folders = readdirSync(base)
    const entries = folders.filter(name => /^pr-[a-f0-9]{20}$/.test(name) && !vacant(name))
      .map(verify).sort((a, b) => a.timestamp.localeCompare(b.timestamp))
    const listing = entries.map(e => [e.branch, e.timestamp, e.path, e.head].join('\t')).join('\n')
    if (reading) {
      for (const item of entries) if (item.unfinished) console.error(`途中の状態の作業ツリー。中身を使わず、setup でやり直すか、整理で消す: ${item.path}`)
      for (const name of folders) if (/^pr-[a-f0-9]{20}\.\d+$/.test(name)) console.error(`前に、消さずに移した作業ツリー。要るものを取り出したら、消してよい: ${join(base, name)}`)
      return show(listing)
    }
    check(listing && process.env.REVIEW_LIST_SHA === digest(listing), 'Review list changed or not confirmed')
    const chosen = entries.filter(e => target === '--all' || e.branch === target)
    check(chosen.length)
    for (const item of chosen) if (!item.unfinished) clean(item.path)
    for (const item of chosen) {
      if (!item.unfinished) {
        verify(item.slug)
        clean(item.path)
      }
      await retire(item)
      console.log('Removed:', item.branch)
    }
    tell()
  } finally {
    rmdirSync(lock)
  }
}

// 共有の検査が止めたときは、理由コードを付ける。作業 ID と進捗の手順の 5 節で引ける。
try { await run() } catch (e) {
  console.error(e.reason ? `${e.reason}: ${e.message}` : e.code || e.status ? 'Cannot verify or change the requested review worktree' : e.message)
  if (e.note) console.error(e.note)
  process.exitCode = 1
}
