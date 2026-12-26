// 対象の Git リポジトリ。Git の呼び出しは、全てこのファイルを通す。
import { spawnSync } from 'node:child_process'
import { lstatSync, realpathSync } from 'node:fs'
import { dirname, join, resolve } from 'node:path'
import { fileURLToPath } from 'node:url'
import { Refusal, check } from './report.mjs'
import { digest, openStore } from './storage.mjs'

export const area = '.agent/.local'
const ignoreLine = '/.agent/.local/'
// 索引にあると、領域の中のファイルになり得る名前。綴り（大文字と小文字）の違う名前は、区別しない場所では同じディレクトリに
// なる。Windows では、短い名前（.agent なら AGENT~1）で追跡したファイルも、領域の中に取り出される。.agent そのものが
// 索引にあれば、サブモジュールかリンクである。
const inArea = /^\.agent$|^(?:\.agent|ag[^/]*~\d+)\/(?:\.local|lo[^/]*~\d+)(?:\/|$)/i
const windows = process.platform === 'win32'
const timeLimit = 30_000

// Windows は、場所を書かない命令の名前を、PATH より先に作業ディレクトリから探す。それを止め、git の作業ディレクトリも
// このファイルの場所にして、案件は -C で渡す。案件に置かれた git.exe を、代わりに動かさないため。
const here = dirname(fileURLToPath(import.meta.url))
process.env.NoDefaultCurrentDirectoryInExePath = '1'

// GIT_ で始まる変数は、別の作業ツリーや索引を指せるので、呼び出し元の分を全て外す。部分的な複製に足りないものを、案件の
// 設定が決める取得先（命令のこともある）へ取りに行かせない。
const environment = Object.fromEntries(Object.entries(process.env).filter(([name]) => !/^GIT_/i.test(name)))
Object.assign(environment, { GIT_ALLOW_PROTOCOL: 'none', GIT_NO_LAZY_FETCH: '1', GIT_TERMINAL_PROMPT: '0' })

function gitAt(directory) {
  return (...args) => {
    // fsmonitor は、案件の設定が決める命令を動かせる。
    const { error, signal, status, stdout, stderr } = spawnSync('git',
      ['--no-optional-locks', '-C', directory, '-c', 'core.fsmonitor=false', ...args],
      { cwd: here, env: environment, encoding: 'utf8', windowsHide: true, stdio: ['ignore', 'pipe', 'pipe'],
        timeout: timeLimit, killSignal: 'SIGKILL', maxBuffer: 16 * 1024 * 1024 })
    const failure = error?.code ?? signal
    check(!failure, 'GIT_FAILED', { ENOENT: 'git が見つからない', ETIMEDOUT: '時間切れ' }[failure] ?? failure)
    return { status, text: stdout.replace(/\r?\n$/, ''), error: stderr.trim().split(/\r?\n/)[0] || `終了コード ${status}` }
  }
}

function actual(path) {
  try { return realpathSync.native(path) } catch { throw new Refusal('NOT_GIT_ROOT', `${path} が無い`) }
}

// unit は、この操作が使う領域（work か plugins）。確かめるのはその経路だけで、領域の全体は調べない。
export function openProject(given, unit) {
  const asked = resolve(given ?? process.cwd())
  const real = actual(asked)
  const spell = path => (windows ? path.toLowerCase() : path)
  check(given === undefined || spell(real) === spell(asked), 'LINKED_PATH', `--root には実際のパス（${real}）を渡す`)
  const top = gitAt(real)('rev-parse', '--show-toplevel')
  check(top.status === 0, 'NOT_GIT_ROOT', top.error)
  const root = actual(top.text)
  check(given === undefined || root === real, 'NOT_GIT_ROOT', `ルートは ${root}`)
  // 案件の設定（core.worktree）は、作業ツリーを別の場所に向けられる。
  check(lstatSync(join(root, '.git'), { throwIfNoEntry: false }), 'NOT_GIT_ROOT', `${root} に .git が無い`)

  const files = openStore(root)
  for (const folder of ['.agent', area, `${area}/${unit}`]) {
    check(!files.stat(`${folder}/.git`), 'NESTED_REPOSITORY', folder)
  }
  // 追跡済みのファイルは、受け取ったリポジトリに第三者が入れたものかもしれない。名前も第三者が決めたものなので、出さない。
  const git = gitAt(root)
  const patterns = [':(icase).agent', ':(icase)ag*~*']
  const index = git('ls-files', '-z', '--', ...patterns)
  check(index.status === 0, 'GIT_FAILED', index.error)
  const tracked = index.text.split('\0').filter(name => inArea.test(name)).length
  check(!tracked, 'TRACKED_FILES', `${tracked} 件。git ls-files -- '${patterns.join("' '")}' で確かめる`)

  function ignored() {
    const { status, error } = git('check-ignore', '--no-index', '-q', '--', area + '/')
    check(status === 0 || status === 1, 'GIT_FAILED', error)
    return status === 0
  }

  function position() {
    const head = git('rev-parse', '--verify', '-q', 'HEAD')
    check(head.status !== 1, 'NO_COMMIT')
    check(head.status === 0, 'GIT_FAILED', head.error)
    const branch = git('branch', '--show-current')
    check(branch.status === 0, 'GIT_FAILED', branch.error)
    check(branch.text, 'DETACHED_HEAD')
    return { branch: branch.text, head: head.text }
  }

  // 省略形でも、ただ 1 つのコミットに決まり、HEAD かその祖先であること。
  function ancestor(prefix) {
    const { text: commit } = git('rev-parse', `--disambiguate=${prefix}`)
    check(/^(?:[a-f0-9]{40}|[a-f0-9]{64})$/.test(commit) && commit.startsWith(prefix) &&
      git('cat-file', '-t', commit).text === 'commit' && git('merge-base', '--is-ancestor', commit, 'HEAD').status === 0,
    'BASE_MISMATCH', prefix)
    return commit
  }

  // ルートの .gitignore に足す行。同じ行が既にあれば null。apply が偽なら、足さずに答えだけを返す。
  // 足した結果は誰が書いても同じなので、ロックは取らない。書く直前に変わっていたら、読み直す。
  function addIgnoreLine(apply) {
    for (let tries = 1; tries <= 5; tries++) {
      const old = files.read('.gitignore')
      const next = withIgnoreLine(old)
      if (!next) return null
      if (!apply || files.replace('.gitignore', digest(old), next)) return ignoreLine
    }
    throw new Refusal('GITIGNORE_FAILED', '書く前に変わることが続いた')
  }

  return { files, ignored, position, ancestor, addIgnoreLine }
}

// 既存の改行コード・BOM・末尾の改行の有無を保って、1 行を足す。文字コードが分からなくても壊さないよう、バイトのまま扱う。
function withIgnoreLine(old) {
  const text = old?.toString('latin1') ?? ''
  check(!text.includes('\0'), 'GITIGNORE_FAILED', '文字コードが UTF-16 など、git の読めないものになっている')
  const body = text.replace(/^\xef\xbb\xbf/, '')
  const same = line => line.startsWith(ignoreLine) && /^ *\r?$/.test(line.slice(ignoreLine.length))
  if (body.split('\n').some(same)) return null
  const end = /\r\n[^\n]*$/.test(body) ? '\r\n' : '\n'
  return Buffer.from(text + (!body || body.endsWith('\n') ? ignoreLine + end : end + ignoreLine), 'latin1')
}
